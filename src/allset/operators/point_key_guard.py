# SPDX-License-Identifier: GPL-3.0-or-later
"""Vertex keys and meshes whose vertices changed (#798).

Blender stores a vertex key by the vertex's number (``vertices[12].co``). Deleting, merging, extruding, separating or
combining renumbers the vertices, and the next frame change would write each key's position to another vertex, for good.
Maya's vertex keys stay with their points. So every keyed vertex carries a number of its own (``IDS``, a hidden point
attribute, 0 on the others), and the mesh remembers which curves belong to it (``KEYED``) and how many vertices it had
(``COUNT``). Once the count is another one:

* every number is there once or gone: the curves move to their vertices' new numbers; those of a vertex that is gone are
  muted and set aside (a vertex number from ``ASIDE`` up) until undo brings the vertex back or the file is opened again;
* a number twice (the vertex was split or extruded) or a mixed one (Blender averages the numbers of merged vertices):
  the keys don't say where those points go, so all vertex curves are muted and the Command Line says so. An action other
  meshes play too is taken off this mesh instead. So are the curves of a mesh without the numbers.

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
from . import graph_buffers, graph_weights, maya_tangents

COUNT = "allset_point_key_count"     # on the mesh: its number of vertices when they were keyed
OFF = "allset_point_key_off"         # on the mesh: the curves the kit muted, "data path|index" one per line
IDS = ".allset_point_key"            # point attribute: the own number of a keyed vertex, 0 = not keyed
KEYED = "allset_point_key_ids"       # on the mesh: (vertex number in the curves' paths, own number, muted axes) ...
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


def _records(me):
    flat = list(me.get(KEYED, ()))
    return [tuple(flat[i:i + 3]) for i in range(0, len(flat), 3)]


def _keep_records(me, records):
    if records:
        me[KEYED] = [x for r in records for x in r]
    elif KEYED in me:
        del me[KEYED]


def number_vertices(me, anew=False):
    """Give every vertex of ``me`` that has curves and no own number yet one (its vertices are the keyed ones).
    ``anew``: all of them get other numbers (a copy has those of the mesh it was made from)."""
    records = [] if anew else _records(me)
    known = {r[0] for r in records}
    count = vertex_count(me)
    new = sorted({n for n in map(vertex_number, vertex_curves(me)) if n not in known and n < count})
    if not new:
        return
    used = {r[1] for r in records}
    numbers = {}
    for n in new:
        own = 0
        while not own or own in used:
            own = random.randrange(1 << 24, 1 << 31)     # far apart: an average of two is no third one
        used.add(own)
        numbers[n] = own
    _write_ids(me, numbers, clear=not records)
    _keep_records(me, records + [(n, own, 0) for n, own in numbers.items()])


def find_vertices(me):
    """{own number: vertex number} of the keyed vertices ``me`` still has; None when it can't be told."""
    records = _records(me)
    ids = _read_ids(me) if records else None
    if ids is None:
        return None
    known = {r[1] for r in records}
    out = {}
    for i, own in enumerate(ids):
        if own:
            if own not in known or own in out:
                return None
            out[own] = i
    return out


def curve_key(fc):
    return f"{fc.data_path}|{fc.array_index}"


def _move_tangents(source, target, renamed):
    """The kit's notes on an Action about a curve (Maya tangents, buffer curve) go by the curve's path: {old: new}."""
    for prop in (maya_tangents.PROP, maya_tangents.INF_PROP, graph_weights.PROP, graph_buffers.PROP):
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
    aside = max([ASIDE - 1, *(r[0] for r in records)]) + 1
    curves = {}
    for fc in vertex_curves(me):
        curves.setdefault(vertex_number(fc), []).append(fc)
    target = collection(lead)
    renamed = {}
    for number, own, _muted in _records(me):
        mine = curves.get(number, ())
        if number >= ASIDE or not mine:
            continue
        for fc in mine:
            new = target.new(f"vertices[{aside}].co", index=fc.array_index)
            new.extrapolation, new.lock, new.mute = fc.extrapolation, fc.lock, True
            new.color_mode, new.color = fc.color_mode, fc.color
            new.keyframe_points.add(len(fc.keyframe_points))
            for a, b in zip(fc.keyframe_points, new.keyframe_points):
                for name in ("co", "interpolation", "easing", "back", "amplitude", "period", "type",
                             "handle_left_type", "handle_right_type", "handle_left", "handle_right"):
                    setattr(b, name, getattr(a, name))
            new.update()
            renamed[curve_key(fc)] = curve_key(new)
        records.append((aside, own, sum(1 << fc.array_index for fc in mine if fc.mute)))
        aside += 1
    _move_tangents(me.animation_data.action, lead.animation_data.action, renamed)
    _keep_records(lead, records)
    lead[COUNT] = vertex_count(lead)


def follow(me, places):
    """Write the vertex curves for the vertices' present numbers (``places`` = ``find_vertices``)."""
    curves = {}
    for fc in all_curves(me):
        curves.setdefault(vertex_number(fc), []).append(fc)
    records = []
    renamed = {}
    aside = ASIDE
    for number, own, muted in _records(me):
        mine = curves.get(number, ())
        new = places.get(own)
        if new is None:
            if number < ASIDE:
                muted = sum(1 << fc.array_index for fc in mine if fc.mute)
            new, aside = aside, aside + 1
            for fc in mine:
                fc.mute = True
        elif number >= ASIDE:
            for fc in mine:
                fc.mute = bool(muted >> fc.array_index & 1)
            muted = 0
        if new != number:
            for fc in mine:
                old = curve_key(fc)
                fc.data_path = f"vertices[{new}].co"
                renamed[old] = curve_key(fc)
        records.append((new, own, muted))
    if renamed:
        _move_tangents(me.animation_data.action, me.animation_data.action, renamed)
    _keep_records(me, records)
    me[COUNT] = vertex_count(me)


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
    if stale(me):
        curves = compat.id_fcurve_collection(me)
        for fc in all_curves(me):
            curves.remove(fc)
        for name in (OFF, KEYED):
            if name in me:
                del me[name]
    me[COUNT] = vertex_count(me)


def after_keying(me):
    """Vertices of ``me`` were keyed: they get their own numbers."""
    number_vertices(me)


def _say(me):
    from .. import command_line
    command_line.show_result(f"{me.name}: its vertices changed, so its vertex keys are off (they would move other "
                             "vertices). Key the vertices again, or undo.", error=True)


def renumbered(me, curves, frame):
    """A file from before the kit noted the number of vertices, just opened and not played yet: most of the keyed
    vertices that aren't where their keys put them have another vertex there, so the keys were set with other numbers."""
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


def check(me, loaded_at=None):
    """The number of vertices of ``me`` changed: its vertex keys follow their vertices, or go off when that can't be
    told (True). ``loaded_at``: the frame of the file just opened."""
    if me.library is not None or OFF in me or me.animation_data is None or me.animation_data.action is None:
        return False
    if me.get(COUNT) == vertex_count(me):       # asked on every update of a drag: the curves aren't read
        return False
    places = find_vertices(me) if COUNT in me else None
    if places is not None:
        update_summary.wrote()
        if own_action(me):
            follow(me, places)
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


def _renumber_after_undo(me):
    """Undoing Set Key in Edit Mode takes the vertices' own numbers away and leaves the curves: they get them again."""
    if me.library is None and OFF not in me and KEYED in me and me.get(COUNT) == vertex_count(me):
        places = find_vertices(me)
        if places is None and _read_ids(me) is not None:
            return
        lost = {n: own for n, own, _muted in _records(me) if n < ASIDE and own not in (places or ())}
        if lost:
            _write_ids(me, lost)


def _drop_aside(me):
    """No undo reaches behind opening a file: the curves of vertices that are gone go."""
    curves = compat.id_fcurve_collection(me)
    if me.library is None and me.animation_data.action.library is None and KEYED in me and curves is not None:
        for fc in [fc for fc in all_curves(me) if vertex_number(fc) >= ASIDE]:
            curves.remove(fc)
        _keep_records(me, [r for r in _records(me) if r[0] < ASIDE])


@persistent
def _on_depsgraph(_scene, depsgraph):
    for upd in update_summary.updates(depsgraph, _on_depsgraph):
        if upd.is_updated_geometry and isinstance(upd.id, bpy.types.Mesh):
            me = upd.id.original
            if me.animation_data is not None:
                check(me)


@persistent
def _on_undo(*_args):
    for me in bpy.data.meshes:
        if OFF in me:
            bring_back(me)
        elif KEYED in me:
            _renumber_after_undo(me)


@persistent
def _on_load(*_args):
    frame = bpy.context.scene.frame_current_final
    for me in bpy.data.meshes:
        if me.animation_data is not None and me.animation_data.action is not None:
            check(me, frame)
            if not stale(me) and me.library is None:
                _drop_aside(me)
                number_vertices(me)         # keyed by a version that gave the vertices no numbers


_HANDLERS = (("depsgraph_update_post", _on_depsgraph), ("undo_post", _on_undo), ("redo_post", _on_undo),
             ("load_post", _on_load))


def register_handlers():
    for name, fn in _HANDLERS:
        lst = getattr(bpy.app.handlers, name)
        if fn not in lst:
            lst.append(fn)


def unregister_handlers():
    for name, fn in _HANDLERS:
        lst = getattr(bpy.app.handlers, name)
        while fn in lst:
            lst.remove(fn)
