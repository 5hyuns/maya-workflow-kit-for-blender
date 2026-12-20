# SPDX-License-Identifier: GPL-3.0-or-later
"""Vertex keys and meshes whose vertices changed (#798).

Blender stores a vertex key by the vertex's number (``vertices[12].co``). Deleting, merging, extruding, separating or
combining renumbers the vertices, and the next frame change would write each key's position to another vertex, for good.
So the mesh remembers how many vertices it had when they were keyed (``COUNT``); once that number is another one, its
vertex curves are muted and the Command Line says so. An action other meshes play too is taken off this mesh instead.

Undo brings the old vertices back, and with them the curves the kit muted (``OFF``). An equal number reached any other
way doesn't: the vertices may be others. A file from before the number was noted is looked at when it is opened, before
its keys play (``renumbered``). Keying vertices again starts anew, without the curves of the old numbers.
"""

import re

import bmesh
import bpy
from bpy.app.handlers import persistent
from mathutils.kdtree import KDTree

from .. import compat, update_summary

COUNT = "allset_point_key_count"     # on the mesh: its number of vertices when they were keyed
OFF = "allset_point_key_off"         # on the mesh: the curves the kit muted, "data path|index" one per line
VERT_PATH = re.compile(r"^vertices\[(\d+)\]\.co$")


def vertex_count(me):
    """The number of vertices, in Edit Mode of the edit copy."""
    if me.is_editmode:
        try:
            return len(bmesh.from_edit_mesh(me).verts)
        except (ValueError, RuntimeError):
            pass
    return len(me.vertices)


def vertex_curves(me):
    return [fc for fc in compat.id_fcurves(me) if VERT_PATH.match(fc.data_path)]


def stale(me):
    """The vertex keys of ``me`` belong to other vertices than it has now."""
    return OFF in me or (COUNT in me and me[COUNT] != vertex_count(me))


def before_keying(me):
    """Vertices of ``me`` are about to be keyed: curves of vertices it no longer has go."""
    if stale(me):
        curves = compat.id_fcurve_collection(me)
        for fc in vertex_curves(me):
            curves.remove(fc)
        if OFF in me:
            del me[OFF]
    me[COUNT] = vertex_count(me)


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
        i = int(VERT_PATH.match(fc.data_path).group(1))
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
    """Switch the vertex keys of ``me`` off when its number of vertices changed. True when it did. ``loaded_at``: the
    frame of the file just opened."""
    if me.library is not None or OFF in me or me.animation_data is None or me.animation_data.action is None:
        return False
    if me.get(COUNT) == vertex_count(me):       # asked on every update of a drag: the curves aren't read
        return False
    curves = vertex_curves(me)
    if not curves:
        return False
    if COUNT not in me:         # keyed by Blender's own commands, or in a file from before the kit noted it
        update_summary.wrote()
        used = 1 + max(int(VERT_PATH.match(fc.data_path).group(1)) for fc in curves)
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
    if me.library is not None or OFF not in me or me.get(COUNT) != vertex_count(me):
        return False
    names = set(me[OFF].split("\n"))
    for fc in vertex_curves(me):
        if f"{fc.data_path}|{fc.array_index}" in names:
            fc.mute = False
    del me[OFF]
    return True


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


@persistent
def _on_load(*_args):
    frame = bpy.context.scene.frame_current_final
    for me in bpy.data.meshes:
        if me.animation_data is not None:
            check(me, frame)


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
