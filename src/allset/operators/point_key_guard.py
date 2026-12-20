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

When the numbers don't help (an action of another file, too many keys, a mesh without the numbers) all vertex curves are
muted and the Command Line says so. An action other meshes play too is copied for this mesh.

Undo brings the old vertices back, and with them the curves the kit muted (``OFF``). An equal number reached any other
way doesn't: the vertices may be others. A file from before the count was noted is looked at when it is opened, before
its keys play (``renumbered``). Keying vertices again after that starts anew, without the curves of the old numbers.
"""

import random
import re

import bmesh
import bpy
from bpy.app.handlers import persistent
from mathutils.kdtree import KDTree

from .. import compat, update_summary
from . import graph_buffers, graph_weights, maya_tangents, point_key_motion

COUNT = "allset_point_key_count"     # on the mesh: its number of vertices when they were keyed
OFF = "allset_point_key_off"         # on the mesh: the curves the kit muted, "data path|index" one per line
IDS = ".allset_point_key"            # point attribute: the own number of a keyed vertex, 0 = not keyed
SHIFT = ".allset_point_key_shift"    # point attribute: how far ``settle`` moved its curves (undo takes it back)
KEYED = "allset_point_key_records"   # on the mesh: the whole numbers of every ``Record`` ...
SHIFTS = "allset_point_key_shifts"   # ... and their shifts
POSE = "allset_point_key_pose"       # on the mesh: the frame at which its vertices last changed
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


def _shift_to(r, curves, shift):
    """The curves of the vertex of ``r`` were moved by ``r.shift``; now they are by ``shift``."""
    for fc in curves:
        offset = shift[fc.array_index] - r.shift[fc.array_index]
        if abs(offset) > 1e-7:
            point_key_motion.shift_curve(fc, offset)
    r.shift = tuple(shift)


def _grow(me, look, frame, again):
    """New vertices came from keyed ones (``look`` = ``_look``): they get curves. False when that can't be told.
    ``frame``: the one the vertices' places are for. ``again``: as in ``check``; the motion came back with the mesh."""
    places, more, mixed = look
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


def remade(me):
    """A polygon node built ``me`` again with other values, from the mesh it had at the frame ``POSE``. Vertices keyed
    after the node stay keyed (LATER): a node's values change only while the mesh is the node's result, so how far such
    a vertex is from its curves at the current frame is what the new values do, at every frame."""
    if me.library is not None or me.animation_data is None or KEYED not in me or OFF in me:
        return
    if me.get(COUNT) != vertex_count(me):
        if own_action(me):
            _find_by_place(me)
        check(me, again=True)
        return
    if not own_action(me):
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


def own_action(me):
    """Other meshes play the action of ``me`` too: give ``me`` a copy. False for an action of another file."""
    ad = me.animation_data
    action, slot = ad.action, ad.action_slot
    if action.library is not None:
        return False
    if action.users - action.use_fake_user > 1:
        name = slot.identifier if slot is not None else None
        ad.action = action.copy()
        if name is not None and (ad.action_slot is None or ad.action_slot.identifier != name):
            ad.action_slot = ad.action.slots[name]
    return True


# --- switching off and on -------------------------------------------------------------------------------------------


def stale(me):
    """The vertex keys of ``me`` belong to other vertices than it has now."""
    return OFF in me or (COUNT in me and me[COUNT] != vertex_count(me))


def before_keying(me):
    """Vertices of ``me`` are about to be keyed: curves of vertices it no longer has go."""
    settle(me)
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
    store_motion(me)


def _say(me):
    from .. import command_line
    command_line.show_result(f"{me.name}: its vertices changed, so its vertex keys are off (they would move other "
                             "vertices). Key the vertices again, or undo.", error=True)


def renumbered(me, curves, frame):
    """A file from before the kit noted the number of vertices, just opened and not played yet: most of the keyed
    vertices not where their keys put them have another vertex there, so the keys were set with other numbers."""
    at = {}
    count = len(me.vertices)
    for fc in curves:
        i = vertex_number(fc)
        if i < count and not fc.mute and len(fc.keyframe_points):
            at.setdefault(i, me.vertices[i].co.copy())[fc.array_index] = fc.evaluate(frame)
    near = 1e-4 * max((v for v in (max(abs(x) for x in co) for co in at.values())), default=0.0) + 1e-6
    off = [co for i, co in at.items() if (co - me.vertices[i].co).length > near]
    if not off:
        return False
    tree = KDTree(count)
    for v in me.vertices:
        tree.insert(v.co, v.index)
    tree.balance()
    return 2 * sum(tree.find(co)[2] <= near for co in off) > len(off)


def check(me, loaded_at=None, again=False):
    """The number of vertices of ``me`` changed: its vertex keys follow their vertices and new vertices get theirs, or
    all go off when that can't be told (True). ``loaded_at``: the frame of the file just opened. ``again``: the mesh is
    one it was before, at the frame ``POSE`` (undo, a polygon node with other values)."""
    if me.library is not None or OFF in me or me.animation_data is None or me.animation_data.action is None:
        return False
    if me.get(COUNT) == vertex_count(me):       # asked on every update of a drag: the curves aren't read
        return False
    look = _look(me) if COUNT in me else (None, [], [])
    if look[0] is not None:
        update_summary.wrote()
        if own_action(me):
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
            return False
        me[COUNT] = -1          # the number they were set with isn't known: no undo brings them back
    update_summary.wrote()
    action = me.animation_data.action
    if action.users - action.use_fake_user > 1 or action.library is not None:
        me.animation_data.action = None
        del me[COUNT]
    else:
        live = [fc for fc in curves if not fc.mute]
        me[OFF] = "\n".join(f"{fc.data_path}|{fc.array_index}" for fc in live)
        for fc in live:
            fc.mute = True
    _say(me)
    return True


def bring_back(me):
    """After an undo / redo: the vertices that were keyed are there again, so are their curves. True when they are."""
    if me.library is not None or OFF not in me:
        return False
    places = find_vertices(me)
    if places is None and me.get(COUNT) != vertex_count(me):
        return False
    names = set(me[OFF].split("\n"))
    for fc in vertex_curves(me):
        if f"{fc.data_path}|{fc.array_index}" in names:
            fc.mute = False
    del me[OFF]
    if places is not None:
        follow(me, places)
    return True


def _after_undo(me):
    """Undo in Edit Mode brings the vertices back and leaves the curves: these go with them."""
    if me.library is not None or me.animation_data is None or me.animation_data.action is None:
        return
    if me.get(COUNT) != vertex_count(me):
        check(me, again=True)
    else:
        places, more, mixed = _look(me)
        if places is None and _read_ids(me) is None:
            places = {}
        if places is None or more or mixed:
            return
        # undoing Set Key takes the vertices' own numbers away
        lost = {r.number: r.own for r in _records(me) if r.number < ASIDE and r.own not in places}
        if lost:
            _write_ids(me, lost)
        elif _read_shifts(me) is not None or any(any(r.shift) for r in _records(me)):
            follow(me, places)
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
    for me in meshes:
        check(me)
        if me.session_uid in _moving and not me.is_editmode:
            update_summary.wrote()
            settle(me)
        if me.session_uid in _dirty and me.animation_data.action not in actions and KEYED in me and not stale(me):
            update_summary.wrote()
            store_motion(me)
    if actions:
        for me in bpy.data.meshes:
            if KEYED in me and me.animation_data is not None and me.animation_data.action in actions:
                _dirty.add(me.session_uid)


@persistent
def _on_undo(*_args):
    for me in bpy.data.meshes:
        if OFF in me:
            bring_back(me)
        elif KEYED in me:
            _after_undo(me)


@persistent
def _before_frame(*_args):
    if _moving:             # new vertices: the frame they were made at ends here
        for me in bpy.data.meshes:
            if me.session_uid in _moving:
                settle(me)
        _moving.clear()


@persistent
def _on_load(*_args):
    frame = bpy.context.scene.frame_current_final
    _dirty.clear()
    _moving.clear()
    for me in bpy.data.meshes:
        if me.animation_data is not None and me.animation_data.action is not None:
            check(me, frame)
            if not stale(me) and me.library is None:
                _drop_aside(me)
                number_vertices(me)         # keyed by a version that gave the vertices no numbers
                settle(me)
                if KEYED in me and point_key_motion.TIMES not in me:
                    store_motion(me)


_HANDLERS = (("depsgraph_update_post", _on_depsgraph), ("frame_change_pre", _before_frame),
             ("undo_post", _on_undo), ("redo_post", _on_undo), ("load_post", _on_load))


def register_handlers():
    for name, fn in _HANDLERS:
        lst = getattr(bpy.app.handlers, name)
        if fn not in lst:
            lst.append(fn)


def unregister_handlers():
    _before_frame()
    for name, fn in _HANDLERS:
        lst = getattr(bpy.app.handlers, name)
        while fn in lst:
            lst.remove(fn)
