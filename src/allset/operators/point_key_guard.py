# SPDX-License-Identifier: GPL-3.0-or-later
"""Vertex keys and meshes whose vertices changed (#798).

Blender stores a vertex key by the vertex's number (``vertices[12].co``). Deleting, merging, extruding, separating or
combining renumbers the vertices, and the next frame change would write each key's position to another vertex, for good.
Maya's vertex keys stay with their points. So every keyed vertex carries a number of its own (``IDS``, a hidden point
attribute, 0 on the others), and the mesh remembers which curves belong to it (``KEYED``) and how many vertices it had
(``COUNT``). Once the count is another one:

* a number that is gone: its curves are muted and set aside (a vertex number from ``ASIDE`` up) until undo
  brings the vertex back or the file is opened again; all others move to their vertices' new numbers;
* a number several vertices have (extruded, split, duplicated): each gets a copy of the curves and a number of its own;
* an unknown number (Blender averages the numbers of the vertices a new one is made from: merge, subdivide, bevel): the
  new vertex gets curves from the motion it holds (``point_key_motion``).

A new vertex is usually still being moved (the drag of an extrusion). Where it ends up is its place at that frame, so
its curves move there as a whole (``settle``) when the frame changes, it is keyed or Edit Mode ends.

When the numbers don't help (too many keys, a mesh without the numbers) all vertex curves are muted and the Command Line
says so. Curves that aren't this mesh's alone (another mesh plays the same slot, an action of another file) stay as they
are: the mesh lets go of the slot (``OFF`` = ``SLOT``) and remembers it (``LEFT``). It plays those curves again as soon
as its vertices' own numbers are the ones the curves are for (``fits``), however that came about: after every undo, when
a file is opened, when Maya mode comes on, or when the other mesh changed the same way (``every_mesh``). A key set on it
before that goes into an Action of its own, made by the command that keys (``ready``). Another slot of the same Action,
like the object's own keys, is nobody else's. What follows a change of the mesh comes after its undo step, so nothing
there makes a data-block: an undo would leave the mesh with one that is gone. Only a command, inside its own step, makes
or copies an action (``ready``, ``own_action``).

While the kit is switched to Blender nothing is watched. When Maya mode comes on, the meshes whose vertices changed
meanwhile are looked at the same way (``maya_mode_on``), and the curves of vertices that are gone wait for an undo.

Undo brings the old vertices back, and with them the curves the kit muted (``OFF``). It can bring back the mesh and
leave the Action (the curves), or the other way round, and in Edit Mode it brings back the vertices only. So the notes
about the curves (``NOTES``) are kept on the Action as well (``COPY``), where they always fit the curves, and after an
undo the mesh takes them from there (``_take_notes``). A version of the kit that doesn't know the copy writes the notes
of the mesh only: then they don't fit their ``SEAL``, and the mesh is right. Whether the keys are on their vertices is
told by the vertices' own numbers (``in_place``), not by how many vertices there are. An equal number reached any other
way doesn't bring muted curves back: the vertices may be others. A file from before the count was noted is looked at
when it is opened, before its keys play (``renumbered``). Keying vertices again after that starts anew, without the
curves of the old numbers.
"""

import random
import re
import zlib

import bmesh
import bpy
from bpy.app.handlers import persistent
from mathutils.kdtree import KDTree

from .. import compat, i18n, update_summary
from . import graph_buffers, graph_weights, maya_tangents, point_key_motion

COUNT = "allset_point_key_count"     # on the mesh: its number of vertices when they were keyed
OFF = "allset_point_key_off"         # on the mesh: the curves the kit muted, "data path|index" one per line
IDS = ".allset_point_key"            # point attribute: the own number of a keyed vertex, 0 = not keyed
SHIFT = ".allset_point_key_shift"    # point attribute: how far ``settle`` moved its curves (undo takes it back)
KEYED = "allset_point_key_records"   # on the mesh: the whole numbers of every ``Record`` ...
SHIFTS = "allset_point_key_shifts"   # ... and their shifts
POSE = "allset_point_key_pose"       # on the mesh: the frame at which its vertices last changed
NOTES = (COUNT, OFF, KEYED, SHIFTS)  # what the mesh says about its curves
COPY = "allset_point_key_notes"      # on the Action, with the slot's handle behind it: the same notes in one
SEAL = "allset_point_key_seal"       # on the mesh: a checksum of its notes as this version wrote them
SLOT = "slot"                        # OFF: the mesh let go of its slot
LEFT = "allset_point_key_left"       # on the mesh: the curves it can go back to, {"0": Action, slot, its notes}
ASIDE = 1_000_000_000                # vertex numbers from here up: the curves of vertices that are gone
VERT_PATH = re.compile(r"^vertices\[(\d+)\]\.co$")


def vertex_count(me):
    """The number of vertices, in Edit Mode of the edit copy."""
    if me.is_editmode:
        try:
            return len(bmesh.from_edit_mesh(me).verts)
        except (ValueError, RuntimeError):
            pass
    return len(me.vertices)


def vertex_number(fc):
    return int(VERT_PATH.match(fc.data_path).group(1))


def all_curves(me):
    """The vertex curves with the ones set aside."""
    return [fc for fc in compat.id_fcurves(me) if VERT_PATH.match(fc.data_path)]


def vertex_curves(me):
    return [fc for fc in all_curves(me) if vertex_number(fc) < ASIDE]


# --- the vertices' own numbers --------------------------------------------------------------------------------------

def _edit_bm(me):
    if me.is_editmode:
        try:
            return bmesh.from_edit_mesh(me)
        except (ValueError, RuntimeError):
            pass
    return None


def _read_ids(me):
    """The own number of every vertex; None without the attribute."""
    bm = _edit_bm(me)
    if bm is not None:
        layer = bm.verts.layers.int.get(IDS)
        return None if layer is None else [v[layer] for v in bm.verts]
    attr = me.attributes.get(IDS)
    if attr is None or attr.domain != 'POINT' or attr.data_type != 'INT':
        return None
    ids = [0] * len(attr.data)
    attr.data.foreach_get("value", ids)
    return ids


def _write_ids(me, numbers, clear=False):
    """Give vertices their own numbers: ``numbers`` = {vertex number: own number}."""
    bm = _edit_bm(me)
    if bm is not None:
        layers = bm.verts.layers.int
        layer = layers.get(IDS) or layers.new(IDS)
        if clear:
            for v in bm.verts:
                v[layer] = 0
        bm.verts.ensure_lookup_table()
        for i, own in numbers.items():
            bm.verts[i][layer] = own
        return
    attr = me.attributes.get(IDS) or me.attributes.new(IDS, 'INT', 'POINT')
    if clear:
        attr.data.foreach_set("value", [0] * len(attr.data))
    for i, own in numbers.items():
        attr.data[i].value = own


def _read_shifts(me):
    """How far the curves of every vertex were moved, as the vertices have it; None = none was."""
    bm = _edit_bm(me)
    if bm is not None:
        layer = bm.verts.layers.float_vector.get(SHIFT)
        return None if layer is None else [tuple(v[layer]) for v in bm.verts]
    attr = me.attributes.get(SHIFT)
    return None if attr is None else [tuple(d.vector) for d in attr.data]


def _write_shifts(me, shifts):
    """``shifts`` = {vertex number: shift}."""
    bm = _edit_bm(me)
    if bm is not None:
        layers = bm.verts.layers.float_vector
        layer = layers.get(SHIFT) or layers.new(SHIFT)
        bm.verts.ensure_lookup_table()
        for i, shift in shifts.items():
            bm.verts[i][layer] = shift
        return
    attr = me.attributes.get(SHIFT) or me.attributes.new(SHIFT, 'FLOAT_VECTOR', 'POINT')
    for i, shift in shifts.items():
        attr.data[i].vector = shift


NEW = 1             # Record.state: the vertex may still be moving to its place
BUILT = 2           # it is part of what the last change of the mesh made
LATER = 4           # keyed on the mesh as it is, after the polygon nodes it has


class Record:
    """A keyed vertex: the number in its curves' paths, its own number, its muted axes (while set aside), whether the
    kit made its curves, NEW / BUILT / LATER, and how far ``settle`` moved the curves."""
    __slots__ = ("number", "own", "muted", "made", "state", "shift")

    def __init__(self, number, own, muted=0, made=0, state=0, shift=(0.0, 0.0, 0.0)):
        self.number, self.own, self.muted, self.made, self.state = number, own, muted, made, state
        self.shift = tuple(shift)


def _records(me):
    flat, shifts = list(me.get(KEYED, ())), list(me.get(SHIFTS, ()))
    return [Record(*flat[5 * i:5 * i + 5], shifts[3 * i:3 * i + 3]) for i in range(len(flat) // 5)]


def _keep_records(me, records):
    if records:
        me[KEYED] = [x for r in records for x in (r.number, r.own, r.muted, r.made, r.state)]
        me[SHIFTS] = [float(x) for r in records for x in r.shift]
    else:
        for name in (KEYED, SHIFTS):
            if name in me:
                del me[name]


def _slot_of(me):
    """(the Action of ``me``, the ending of its notes about ``me``'s curves), or (None, "")."""
    ad = me.animation_data
    if ad is None or ad.action is None or ad.action_slot is None:
        return None, ""
    return ad.action, f".{ad.action_slot.handle}"


def _plain(value):
    """A note to write: a list, a number or a text (an array of one data-block can't be given to another)."""
    return list(value) if hasattr(value, "to_list") else value


def _notes(me):
    return {name: _plain(me[name]) for name in NOTES if name in me}


def _seal(notes):
    return zlib.crc32(repr(sorted(notes.items())).encode()) & 0x7fffffff


def _close(me):
    """Seal the notes of ``me`` and return them."""
    notes = _notes(me)
    if notes:
        me[SEAL] = _seal(notes)
    elif SEAL in me:
        del me[SEAL]
    return notes


def give_notes(me):
    """The Action gets the notes of ``me`` about its curves: called after every change of them."""
    notes = _close(me)
    action, end = _slot_of(me)
    if action is None or action.library is not None:
        return
    if notes:
        action[COPY + end] = notes
    elif COPY + end in action:
        del action[COPY + end]


def _take_notes(me):
    """After an undo ``me`` may have the notes of another moment than its curves: it takes the Action's."""
    action, end = _slot_of(me)
    copy = action.get(COPY + end) if action is not None else None
    if copy is None:
        return                              # curves of an older file
    mine = _notes(me)
    if SEAL in me and me[SEAL] != _seal(mine):
        give_notes(me)                     # an older version changed the mesh and its curves since
        return
    theirs = _read(copy)
    if mine == theirs:
        return
    own, others = set(mine.get(KEYED, ())[1::5]), set(theirs.get(KEYED, ())[1::5])
    if own and others:
        same = not own.isdisjoint(others)
    elif COUNT in mine:
        same = mine[COUNT] == theirs.get(COUNT)
    else:
        same = OFF in theirs
    if not same:
        return                              # the Action was made for another mesh
    _put_notes(me, theirs)


def _read(notes):
    return {name: _plain(value) for name, value in notes.items()}


def _put_notes(me, notes):
    for name in NOTES:
        if name in notes:
            me[name] = notes[name]
        elif name in me:
            del me[name]
    _close(me)


def _own_numbers(count, used):
    """``count`` new own numbers, far apart: an average of two is no third one."""
    out = []
    while len(out) < count:
        own = random.randrange(1 << 24, 1 << 31)
        if own not in used:
            used.add(own)
            out.append(own)
    return out


def number_vertices(me, anew=False):
    """Give every vertex of ``me`` that has curves and no own number yet one (its vertices are the keyed ones).
    ``anew``: all of them get other numbers (a copy has those of the mesh it was made from)."""
    records = [] if anew else _records(me)
    known = {r.number for r in records}
    count = vertex_count(me)
    new = sorted({n for n in map(vertex_number, vertex_curves(me)) if n not in known and n < count})
    if not new:
        return
    numbers = dict(zip(new, _own_numbers(len(new), {r.own for r in records})))
    _write_ids(me, numbers, clear=not records)
    if _read_shifts(me) is not None:
        _write_shifts(me, dict.fromkeys(new, (0.0, 0.0, 0.0)))
    _keep_records(me, records + [Record(n, own, state=LATER) for n, own in numbers.items()])


def _look(me):
    """({own number: its first vertex}, [(further vertex, own number)], [vertices with a mixed number]); the first is
    None when ``me`` has no numbers."""
    records = _records(me)
    ids = _read_ids(me) if records else None
    if ids is None:
        return None, [], []
    known = {r.own for r in records}
    places, more, mixed = {}, [], []
    for i, own in enumerate(ids):
        if not own:
            continue
        if own not in known:
            mixed.append(i)
        elif own in places:
            more.append((i, own))
        else:
            places[own] = i
    return places, more, mixed


def in_place(me, look):
    """The curves of every keyed vertex have its present number (``look`` = ``_look``)."""
    places, more, mixed = look
    return places is not None and not more and not mixed and all(
        places.get(r.own) == (r.number if r.number < ASIDE else None) for r in _records(me))


def find_vertices(me):
    """{own number: vertex number} of the keyed vertices ``me`` still has; None when it can't be told."""
    places, more, mixed = _look(me)
    return None if places is None or more or mixed else places


# --- the vertices' motion -------------------------------------------------------------------------------------------

_dirty = set()          # session uids of the meshes whose vertex keys changed since their motion was stored


def _by_vertex(me):
    out = {}
    for fc in vertex_curves(me):
        out.setdefault(vertex_number(fc), []).append(fc)
    return out


def store_motion(me):
    """Keep the motion of the keyed vertices on them."""
    count = vertex_count(me)
    point_key_motion.store(me, _edit_bm(me), {i: fcs for i, fcs in _by_vertex(me).items() if i < count})
    _dirty.discard(me.session_uid)


def curve_key(fc):
    return f"{fc.data_path}|{fc.array_index}"


TANGENTS = (maya_tangents.PROP, maya_tangents.INF_PROP, graph_weights.PROP)


def _copy_tangents(action, pairs):
    """[(curve, new curve)]: the notes about the tangents of the first hold for the second too."""
    for prop in TANGENTS:
        data = action.get(prop)
        if data is None:
            continue
        notes = {}
        for old, new in pairs:
            key = curve_key(old)
            if key not in notes:
                entry = data.get(key)
                notes[key] = entry.to_dict() if hasattr(entry, "to_dict") else entry
            if notes[key] is not None:
                data[curve_key(new)] = notes[key]
            elif curve_key(new) in data:
                del data[curve_key(new)]


def _move_tangents(source, target, renamed):
    """The kit's notes on an Action about a curve (Maya tangents, buffer curve) go by the curve's path: {old: new}."""
    for prop in (*TANGENTS, graph_buffers.PROP):
        data = source.get(prop)
        if data is None:
            continue
        taken = {}
        for old, new in renamed.items():
            if old in data:
                entry = data[old]
                taken[new] = entry.to_dict() if hasattr(entry, "to_dict") else entry
        if source is target:
            for old in renamed:
                if old in data:
                    del data[old]
        if prop not in target:
            target[prop] = {}
        for new, entry in taken.items():
            target[prop][new] = entry


def hand_over(me, lead, collection):
    """The vertex curves of ``me`` also go to the mesh ``lead``, set aside until its vertices are joined in.
    ``collection(mesh)`` gives a mesh's F-curves, making them when there are none."""
    if stale(lead) or lead.library is not None:
        return
    if lead.animation_data is not None and lead.animation_data.action is not None and not own_action(lead):
        return
    number_vertices(lead)
    records = _records(lead)
    aside = max([ASIDE - 1, *(r.number for r in records)]) + 1
    curves = {}
    for fc in vertex_curves(me):
        curves.setdefault(vertex_number(fc), []).append(fc)
    target = collection(lead)
    renamed = {}
    for r in _records(me):
        mine = curves.get(r.number, ())
        if r.number >= ASIDE or not mine:
            continue
        for fc in mine:
            new = point_key_motion.copy_curve(fc, target, f"vertices[{aside}].co")
            new.mute = True
            renamed[curve_key(fc)] = curve_key(new)
        records.append(Record(aside, r.own, sum(1 << fc.array_index for fc in mine if fc.mute), shift=r.shift))
        aside += 1
    _move_tangents(me.animation_data.action, lead.animation_data.action, renamed)
    _keep_records(lead, records)
    lead[COUNT] = vertex_count(lead)
    give_notes(lead)


def follow(me, places):
    """Write the vertex curves for the vertices' present numbers (``places`` = ``find_vertices``)."""
    curves = {}
    for fc in all_curves(me):
        curves.setdefault(vertex_number(fc), []).append(fc)
    shifts = _read_shifts(me)
    records = []
    renamed = {}
    gone = []
    aside = ASIDE
    for r in _records(me):
        mine = curves.get(r.number, ())
        new = places.get(r.own)
        if new is None and r.made:          # what it was made from makes it again
            gone += mine
            continue
        if new is None:
            if r.number < ASIDE:
                r.muted = sum(1 << fc.array_index for fc in mine if fc.mute)
            new, aside = aside, aside + 1
            for fc in mine:
                fc.mute = True
        else:
            if r.number >= ASIDE:
                for fc in mine:
                    fc.mute = bool(r.muted >> fc.array_index & 1)
                r.muted = 0
            _shift_to(r, mine, shifts[new] if shifts is not None else (0.0, 0.0, 0.0))
        if new != r.number:
            for fc in mine:
                old = curve_key(fc)
                fc.data_path = f"vertices[{new}].co"
                renamed[old] = curve_key(fc)
            r.number = new
        records.append(r)
    if gone:
        collection = compat.id_fcurve_collection(me)
        for fc in gone:
            collection.remove(fc)
    if renamed:
        _move_tangents(me.animation_data.action, me.animation_data.action, renamed)
    _keep_records(me, records)
    me[COUNT] = vertex_count(me)
    give_notes(me)


def _shift_to(r, curves, shift):
    """The curves of the vertex of ``r`` were moved by ``r.shift``; now they are by ``shift``."""
    for fc in curves:
        offset = shift[fc.array_index] - r.shift[fc.array_index]
        if abs(offset) > 1e-7:
            point_key_motion.shift_curve(fc, offset)
    r.shift = tuple(shift)


def _first_ones(me, look, frame):
    """``look`` with the vertex nearest to where the keys put it at ``frame`` as the one that was there before, of those
    that have one number: a new vertex can come before the one it was made from."""
    places, more, mixed = look
    if not more:
        return look
    points, curves = _vertices(me), {}
    for fc in all_curves(me):
        curves.setdefault(vertex_number(fc), []).append(fc)
    number = {r.own: r.number for r in _records(me)}
    groups = {}
    for i, own in more:
        groups.setdefault(own, [places[own]]).append(i)
    places, rest = dict(places), []
    for own, group in groups.items():
        mine = [(fc.array_index, fc.evaluate(frame)) for fc in curves.get(number[own], ())]
        first = min(group, key=lambda i: sum((points[i].co[k] - value) ** 2 for k, value in mine))
        places[own] = first
        rest += [(i, own) for i in group if i != first]
    return places, rest, mixed


def _grow(me, look, frame, again):
    """New vertices came from keyed ones (``look`` = ``_look``): they get curves. False when that can't be told.
    ``frame``: the one the vertices' places are for. ``again``: as in ``check``; the motion came back with the mesh."""
    places, more, mixed = _first_ones(me, look, frame) if again else look
    if mixed and (point_key_motion.TIMES not in me or me.session_uid in _dirty and not again):
        return False
    follow(me, places)
    collection = compat.id_fcurve_collection(me)
    records = _records(me)
    by_own = {r.own: r for r in records}
    numbers = dict(zip([i for i, _own in more] + mixed, _own_numbers(len(more) + len(mixed), set(by_own))))
    curves = _by_vertex(me)
    sources = all_curves(me)
    pairs = []
    made = []
    for i, own in more:
        r = by_own[own]
        for fc in curves.get(r.number, ()):
            pairs.append((fc, point_key_motion.copy_curve(fc, collection, f"vertices[{i}].co")))
        made.append(Record(i, numbers[i], made=1, state=NEW | BUILT, shift=r.shift))
    if mixed:
        for i, new in point_key_motion.make_curves(me, _edit_bm(me), mixed, sources, collection).items():
            pairs += [(like, fc) for fc, like in new if like is not None]
            made.append(Record(i, numbers[i], made=1, state=NEW | BUILT))
        _write_shifts(me, dict.fromkeys(mixed, (0.0, 0.0, 0.0)))
    _copy_tangents(me.animation_data.action, pairs)
    _write_ids(me, numbers)
    bm = _edit_bm(me)
    if bm is not None:
        bm.verts.ensure_lookup_table()
    for r in records:                       # the inside of an extruded region keeps its vertices, and moves too
        if again and r.state & LATER:
            continue
        built = r.number < ASIDE and (bm is None or bm.verts[r.number].select)
        r.state = NEW | BUILT if built else 0
    _keep_records(me, records + made)
    me[POSE] = float(frame)
    give_notes(me)
    settle(me, done=bm is None)
    return True


def _vertices(me):
    """The vertices of ``me``, of its edit copy in Edit Mode."""
    bm = _edit_bm(me)
    if bm is None:
        return me.vertices
    bm.verts.ensure_lookup_table()
    return bm.verts


def _offset(r, curves, co, frame):
    """The shift of the vertex of ``r`` with which its ``curves`` put it at ``co`` at ``frame``."""
    shift = list(r.shift)
    for fc in curves:
        offset = co[fc.array_index] - fc.evaluate(frame)
        if abs(offset) > 1e-6:
            shift[fc.array_index] += offset
    return tuple(shift)


_moving = set()         # session uids of the meshes with vertices that are NEW


def settle(me, done=True):
    """The NEW vertices' places now are their places at the frame the mesh changed: their curves move there. ``done``:
    from here on they are keyed vertices like any other."""
    _moving.discard(me.session_uid)
    if POSE not in me or me.library is not None or stale(me):
        return
    records = _records(me)
    new = [r for r in records if r.state & NEW and r.number < ASIDE]
    if not new:
        return
    if not done:
        _moving.add(me.session_uid)
    curves = _by_vertex(me)
    points = _vertices(me)
    frame = me[POSE]
    shifts = {}
    for r in new:
        shift = _offset(r, curves.get(r.number, ()), points[r.number].co, frame)
        if shift != r.shift:
            _shift_to(r, curves[r.number], shift)
            shifts[r.number] = shift
        if done:
            r.state &= ~NEW
    if shifts:
        _write_shifts(me, shifts)
    if shifts or done:
        _keep_records(me, records)
        give_notes(me)


def remade(me):
    """A polygon node built ``me`` again with other values, from the mesh it had at the frame ``POSE``. Vertices keyed
    after the node stay keyed (LATER): a node's values change only while the mesh is the node's result, so how far such
    a vertex is from its curves at the current frame is what the new values do, at every frame."""
    if me.library is not None or me.animation_data is None or KEYED not in me or OFF in me:
        return
    alone = not shared(me)
    if me.get(COUNT) != vertex_count(me):
        if alone:
            _find_by_place(me)
        check(me, again=True)
        return
    if not alone:
        return
    records = _records(me)                  # as many vertices: the same ones
    here = [r for r in records if r.number < ASIDE]
    _write_ids(me, {r.number: r.own for r in here}, clear=True)
    _write_shifts(me, {r.number: r.shift for r in here})
    for r in here:
        if r.state & BUILT:
            r.state |= NEW
    curves, points = _by_vertex(me), _vertices(me)
    frame = bpy.context.scene.frame_current_final
    shifts = {}
    for r in here:
        if r.state & LATER:
            shift = _offset(r, curves.get(r.number, ()), points[r.number].co, frame)
            if shift != r.shift:
                _shift_to(r, curves[r.number], shift)
                shifts[r.number] = shift
    if shifts:
        _write_shifts(me, shifts)
    _keep_records(me, records)
    give_notes(me)
    settle(me)
    store_motion(me)


def _find_by_place(me):
    """``me`` was built again with another number of vertices: those keyed after the node have no own numbers in it. The
    vertex where the keys put one at the current frame is that one."""
    ids = _read_ids(me)
    there = set(ids or ())
    lost = [r for r in _records(me) if r.state & LATER and r.number < ASIDE and r.own not in there]
    if not lost:
        return
    points = _vertices(me)
    free = [i for i in range(len(points)) if ids is None or not ids[i]]
    tree = KDTree(len(free))
    for i in free:
        tree.insert(points[i].co, i)
    tree.balance()
    near = 1e-5 * max((abs(x) for i in free for x in points[i].co), default=0.0) + 1e-6
    frame = bpy.context.scene.frame_current_final
    curves = _by_vertex(me)
    found = {}
    for r in lost:
        place = {fc.array_index: fc.evaluate(frame) for fc in curves.get(r.number, ())}
        if len(place) == 3:
            i = next((i for _co, i, _d in tree.find_range([place[k] for k in range(3)], near) if i not in found), None)
            if i is not None:
                found[i] = r.own
    if found:
        _write_ids(me, found)


def shared(me):
    """The vertex curves of ``me`` can't be changed for it alone: another mesh plays the same slot of the action, or the
    action is of another file."""
    action, end = _slot_of(me)
    if action is None:
        return False
    if action.library is not None:
        return True
    return action.users - action.use_fake_user > 1 and any(
        other != me and _slot_of(other) == (action, end) for other in bpy.data.meshes)


def own_action(me):
    """For a command, inside its undo step: ``me`` gets a copy of an action whose curves aren't its alone (``shared``).
    False for an action of another file."""
    if not shared(me):
        return True
    ad = me.animation_data
    action, slot = ad.action, ad.action_slot
    if action.library is not None:
        return False
    name = slot.identifier
    ad.action = action.copy()
    if ad.action_slot is None or ad.action_slot.identifier != name:
        ad.action_slot = ad.action.slots[name]
    return True


# --- switching off and on -------------------------------------------------------------------------------------------


def stale(me):
    """The vertex keys of ``me`` belong to other vertices than it has now."""
    return OFF in me or (COUNT in me and me[COUNT] != vertex_count(me))


def ready(me):
    """Anything of the mesh ``me`` is about to be keyed, by a command inside its undo step: when it let go of its slot
    the new keys go into an Action of its own (left to itself, Blender takes the slot of that name again: the other
    mesh's). True when one was made."""
    if not isinstance(me, bpy.types.Mesh) or me.get(OFF) != SLOT or me.library is not None:
        return False
    action = bpy.data.actions.new(f"{me.name}Action")
    slot = action.slots.new('MESH', me.name)
    ad = me.animation_data
    ad.action = action
    ad.action_slot = slot
    _put_notes(me, {})
    return True


def before_keying(me):
    """Vertices of ``me`` are about to be keyed: curves of vertices it no longer has go."""
    settle(me)
    ready(me)
    if stale(me):
        curves = compat.id_fcurve_collection(me)
        for fc in all_curves(me):
            curves.remove(fc)
        _keep_records(me, [])
        if OFF in me:
            del me[OFF]
    me[COUNT] = vertex_count(me)


def after_keying(me):
    """Vertices of ``me`` were keyed: they get their own numbers."""
    number_vertices(me)
    give_notes(me)
    store_motion(me)


TEXT = i18n.mark("Vertex keys are off: vertices of {mesh} changed. Key them again or undo.")
_went_off = set()       # session uids of the meshes whose keys went off since the last ``_tell``


def _tell(quiet=False):
    """The Command Line says which meshes' keys just went off and still are. ``quiet``: an undo led there, the change of
    the mesh told it."""
    if not _went_off:
        return
    for me in bpy.data.meshes:
        if me.session_uid in _went_off and OFF in me and not quiet:
            from .. import command_line
            command_line.show_result(i18n.compose(TEXT, mesh=me.name), error=True)
    _went_off.clear()


def pasted(me):
    """Keys were pasted onto ``me``: vertices that had none get their own numbers."""
    if not isinstance(me, bpy.types.Mesh) or me.library is not None:
        return
    if COUNT in me:
        if not stale(me):           # some vertices were keyed before: the others get their numbers too
            after_keying(me)
        return
    numbers = [vertex_number(fc) for fc in vertex_curves(me)]
    if numbers and max(numbers) < vertex_count(me):
        before_keying(me)
        after_keying(me)


def _off_place(me, curves, frame):
    """({vertex number: where its ``curves`` put it at ``frame``}, the numbers of those that aren't there, how near
    counts as there)."""
    at = {}
    points = _vertices(me)
    count = len(points)
    for fc in curves:
        i = vertex_number(fc)
        if i < count and len(fc.keyframe_points):
            at.setdefault(i, points[i].co.copy())[fc.array_index] = fc.evaluate(frame)
    near = 1e-4 * max((v for v in (max(abs(x) for x in co) for co in at.values())), default=0.0) + 1e-6
    return at, [i for i, co in at.items() if (co - points[i].co).length > near], near


def _placed(me, curves):
    """The number of vertices ``curves`` were set with isn't known: every keyed vertex is there, where they put it."""
    curves = [fc for fc in curves if VERT_PATH.match(fc.data_path)]
    return max(map(vertex_number, curves), default=ASIDE) < vertex_count(me) and \
        not _off_place(me, curves, bpy.context.scene.frame_current_final)[1]


def renumbered(me, curves, frame):
    """A file from before the kit noted the number of vertices, just opened and not played yet: most of the keyed
    vertices not where their keys put them have another vertex there, so the keys were set with other numbers."""
    at, numbers, near = _off_place(me, [fc for fc in curves if not fc.mute], frame)
    off = [at[i] for i in numbers]
    if not off:
        return False
    points = _vertices(me)
    tree = KDTree(len(points))
    for i, v in enumerate(points):
        tree.insert(v.co, i)
    tree.balance()
    return 2 * sum(tree.find(co)[2] <= near for co in off) > len(off)


def check(me, loaded_at=None, again=False, exact=False):
    """The number of vertices of ``me`` changed: its vertex keys follow their vertices and new vertices get theirs, or
    all go off when that can't be told (True). ``loaded_at``: the frame of the file just opened. ``again``: the mesh is
    one it was before, at the frame ``POSE`` (undo, a polygon node with other values).
    ``exact``: an equal number of vertices isn't enough, their own numbers are looked at (``in_place``)."""
    if me.library is not None or OFF in me or me.animation_data is None or me.animation_data.action is None:
        return False
    equal = me.get(COUNT) == vertex_count(me)
    if equal and not exact:                     # asked on every update of a drag: the curves aren't read
        return False
    look = _look(me) if COUNT in me else (None, [], [])
    if equal and (look[0] is None or in_place(me, look)):
        return False
    others = shared(me)
    if look[0] is not None and not others:
        update_summary.wrote()
        if not look[1] and not look[2]:
            follow(me, look[0])
            return False
        frame = bpy.context.scene.frame_current_final
        if _grow(me, look, me[POSE] if again and POSE in me else frame, again):
            return False
    curves = vertex_curves(me)
    if not curves:
        return False
    if COUNT not in me:         # keyed by Blender's own commands, or in a file from before the kit noted it
        update_summary.wrote()
        used = 1 + max(map(vertex_number, curves))
        me[COUNT] = vertex_count(me)
        # keys of a vertex that is gone, or on vertices that moved up: the mesh was cut after they were set
        if used <= vertex_count(me) and (loaded_at is None or not renumbered(me, curves, loaded_at)):
            give_notes(me)
            return False
        me[COUNT] = -1          # the number they were set with isn't known: no undo brings them back
    update_summary.wrote()
    if others:
        _remember(me)
        me[OFF] = SLOT
        me.animation_data.action_slot = None
        give_notes(me)
    else:
        live = [fc for fc in curves if not fc.mute]
        me[OFF] = "\n".join(f"{fc.data_path}|{fc.array_index}" for fc in live)
        for fc in live:
            fc.mute = True
        give_notes(me)
    _went_off.add(me.session_uid)
    return True


def bring_back(me):
    """After an undo / redo: the vertices that were keyed are there again, so are their curves. True when they are."""
    if me.library is not None or OFF not in me:
        return False
    if me[OFF] == SLOT:
        return go_back(me)
    places = find_vertices(me)
    names = set(me[OFF].split("\n"))
    curves = [fc for fc in vertex_curves(me) if curve_key(fc) in names]
    if places is None and me.get(COUNT) != vertex_count(me):
        if me.get(COUNT) != -1 or not _placed(me, curves):
            return False
        me[COUNT] = vertex_count(me)
    for fc in curves:
        fc.mute = False
    del me[OFF]
    if places is not None:
        follow(me, places)
    give_notes(me)
    return True


def _remember(me):
    """``me`` is about to play other curves than now: it may come back to these."""
    ad = me.animation_data
    now = {"action": ad.action.name, "slot": ad.action_slot.handle, "notes": _notes(me),
           "library": ad.action.library.filepath if ad.action.library else ""}
    left = [entry for entry in _left(me) if _find_left(entry) not in (None, (ad.action, ad.action_slot))]
    me[LEFT] = {str(i): entry for i, entry in enumerate([*left, now])}


def _left(me):
    """The entries of ``LEFT``."""
    return [{**entry, "notes": _read(entry["notes"])} for entry in me[LEFT].to_dict().values()] if LEFT in me else []


def _find_left(entry):
    """(Action, slot) of an entry of ``LEFT``; None when it is gone. Slots of two Actions can have one handle."""
    for action in bpy.data.actions:
        if action.name == entry["action"] and (action.library.filepath if action.library else "") == entry["library"]:
            return next(((action, slot) for slot in action.slots if slot.handle == entry["slot"]), None)
    return None


def fits(me, notes, known=()):
    """The curves that ``notes`` are about are for the vertices ``me`` has now, told by the vertices' own numbers.
    ``known``: those ``me`` had when it played them; one that came later isn't on its vertex yet."""
    if OFF in notes or notes.get(COUNT) != vertex_count(me):
        return False
    flat = notes.get(KEYED, ())
    ids = _read_ids(me)
    if ids is None or not flat:
        return True                         # keyed without own numbers: the count is all there is
    want = {number: own for number, own in zip(flat[::5], flat[1::5]) if number < ASIDE}
    return all(own == want.get(i, 0) or not own and want[i] not in known for i, own in enumerate(ids)) and any(ids)


def go_back(me):
    """``me`` let go of curves, and maybe got an Action of its own since: it plays those it remembers again when they fit
    its vertices and the ones it plays now don't. True when it does."""
    if LEFT not in me or me.library is not None or me.animation_data is None:
        return False
    action, _end = _slot_of(me)
    if action is not None and fits(me, _notes(me)):
        return False
    for entry in _left(me):
        found = _find_left(entry)
        if found is None or found == (action, me.animation_data.action_slot):
            continue
        mine = entry["notes"]
        copy = found[0].get(f"{COPY}.{entry['slot']}") if found[0].library is None else None
        notes = mine if copy is None else _read(copy)       # they may have changed for the other mesh meanwhile
        if notes.get(COUNT) == -1 and _placed(me, compat.action_fcurves(*found)):
            notes[COUNT] = vertex_count(me)
        if not fits(me, notes, set(mine.get(KEYED, ())[1::5])):
            continue
        update_summary.wrote()
        if action is not None:
            _remember(me)                   # a redo leads there
        me.animation_data.action = found[0]
        me.animation_data.action_slot = found[1]
        _put_notes(me, notes)
        _number_again(me)
        _went_off.discard(me.session_uid)
        _dirty.add(me.session_uid)
        return True
    return False


def every_mesh(look):
    """``look(mesh)`` at every mesh. What one of two that share curves finds depends on the other's: those that let go of
    theirs come last, and go back to them once the others' curves are on their vertices again."""
    later = []
    for me in bpy.data.meshes:
        if LEFT in me:
            later.append(me)
        else:
            look(me)
    _all_back()
    for me in later:
        look(me)
    _all_back()


def _all_back():
    waiting = [me for me in bpy.data.meshes if LEFT in me]
    while any([go_back(me) for me in waiting]):
        waiting = [me for me in waiting if me.get(OFF) == SLOT]


def _number_again(me, placed=False):
    """Undoing Set Key in Edit Mode takes the vertices' own numbers away and leaves the curves: the vertices get them
    again. ``placed``: only those that are where their curves put them (another vertex may have come there)."""
    if me.get(COUNT) != vertex_count(me):
        return
    ids = _read_ids(me)
    there = set(ids or ())
    lost = {r.number: r.own for r in _records(me)
            if r.number < (vertex_count(me) if ids is None else len(ids)) and r.own not in there
            and (ids is None or not ids[r.number])}
    if lost and placed:
        for i in _off_place(me, vertex_curves(me), bpy.context.scene.frame_current_final)[1]:
            lost.pop(i, None)
    if lost:
        _write_ids(me, lost)


def _after_undo(me):
    """The vertices are those of another moment, and maybe the curves too: these go with the vertices."""
    if me.library is not None or me.animation_data is None or me.animation_data.action is None:
        return
    _take_notes(me)
    if OFF in me:
        bring_back(me)
        return
    if KEYED not in me:
        if COUNT in me:
            check(me)
        return
    _number_again(me)
    look = _look(me)
    if in_place(me, look) and (_read_shifts(me) is not None or any(any(r.shift) for r in _records(me))):
        follow(me, look[0])                 # as far as the vertices say their curves were moved
    else:
        check(me, again=True, exact=True)
    _dirty.add(me.session_uid)


def _drop_aside(me):
    """No undo reaches behind opening a file: the curves of vertices that are gone go."""
    curves = compat.id_fcurve_collection(me)
    if me.library is None and me.animation_data.action.library is None and KEYED in me and curves is not None:
        for fc in [fc for fc in all_curves(me) if vertex_number(fc) >= ASIDE]:
            curves.remove(fc)
        _keep_records(me, [r for r in _records(me) if r.number < ASIDE])


@persistent
def _on_depsgraph(_scene, depsgraph):
    actions, meshes = set(), []
    for upd in update_summary.updates(depsgraph, _on_depsgraph):
        if isinstance(upd.id, bpy.types.Action):
            actions.add(upd.id.original)
        elif upd.is_updated_geometry and isinstance(upd.id, bpy.types.Mesh):
            me = upd.id.original
            if me.animation_data is not None:
                meshes.append(me)
    cut = False
    for me in meshes:
        count = me.get(COUNT)
        check(me)
        cut = cut or me.get(COUNT) != count or me.get(OFF) == SLOT
        if me.session_uid in _moving and not me.is_editmode:
            update_summary.wrote()
            settle(me)
        if me.session_uid in _dirty and me.animation_data.action not in actions and KEYED in me and not stale(me):
            update_summary.wrote()
            store_motion(me)
    if cut:
        _all_back()                         # two meshes that share curves changed the same way
    _tell()
    if actions:
        for me in bpy.data.meshes:
            if KEYED in me and me.animation_data is not None and me.animation_data.action in actions:
                _dirty.add(me.session_uid)


@persistent
def _on_undo(*_args):
    every_mesh(_after_undo)
    _tell(quiet=True)


@persistent
def _before_frame(*_args):
    if _moving:             # new vertices: the frame they were made at ends here
        for me in bpy.data.meshes:
            if me.session_uid in _moving:
                settle(me)
        _moving.clear()


def _changed_unseen(me, frame):
    """``me`` may have changed while nothing was watched (the kit switched to Blender, maybe in a file saved so)."""
    if me.library is None:
        _take_notes(me)
        if KEYED in me and OFF not in me:
            _number_again(me, placed=True)
    check(me, frame, exact=True)


@persistent
def _on_load(*_args):
    frame = bpy.context.scene.frame_current_final
    _dirty.clear()
    _moving.clear()
    every_mesh(lambda me: _playing(me) and _changed_unseen(me, frame))
    for me in bpy.data.meshes:
        if _playing(me) and not stale(me) and me.library is None:
            if LEFT in me:
                del me[LEFT]                # no undo leads back there
            _drop_aside(me)
            number_vertices(me)             # keyed by a version that gave the vertices no numbers
            settle(me)
            give_notes(me)
            if KEYED in me and point_key_motion.TIMES not in me:
                store_motion(me)
    _tell()


def _playing(me):
    return me.animation_data is not None and me.animation_data.action is not None


def maya_mode_on():
    """Maya mode came on in an open file: its meshes may have changed without the kit. A mesh whose keys are on their
    vertices, or that has none, stays as it is."""
    frame = bpy.context.scene.frame_current_final

    def look(me):
        if me.library is not None or not _playing(me):
            return
        curves = vertex_curves(me)
        if COUNT in me or curves and (max(map(vertex_number, curves)) >= vertex_count(me)
                                      or renumbered(me, curves, frame)):
            _changed_unseen(me, frame)
    every_mesh(look)
    _tell()


def _store_changed():
    """Nothing is watched from here on: the vertices take the motion of their present keys with them."""
    for me in bpy.data.meshes if _dirty else ():
        if me.session_uid in _dirty and KEYED in me and me.library is None and me.animation_data is not None and \
                me.animation_data.action is not None and not stale(me):
            store_motion(me)
    _dirty.clear()


_HANDLERS = (("depsgraph_update_post", _on_depsgraph), ("frame_change_pre", _before_frame),
             ("undo_post", _on_undo), ("redo_post", _on_undo), ("load_post", _on_load))


def register_handlers():
    for name, fn in _HANDLERS:
        lst = getattr(bpy.app.handlers, name)
        if fn not in lst:
            lst.append(fn)


def unregister_handlers():
    _before_frame()
    _store_changed()
    for name, fn in _HANDLERS:
        lst = getattr(bpy.app.handlers, name)
        while fn in lst:
            lst.remove(fn)
