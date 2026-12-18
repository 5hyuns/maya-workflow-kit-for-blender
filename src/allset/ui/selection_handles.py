# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya's selection handles (#774): a small cross on a joint or object that selects it, set off from it so a joint
inside a mesh can be picked outside of it.

Display > Transform Display > Selection Handles switches the handle of each selected joint / object, the Attribute
Editor's Display section has Display Handle and its place, Selection Handle (along the node's own axes, with its
rotation and scale). Like Maya:

- the cross has the same size on screen at every zoom and is drawn over the meshes; black, or the colour the node's
  wire has when it (or a joint above it) is selected;
- a click on it wins over everything else there, a mesh in front too; of two at one place the one nearer to the root;
- a marquee with a handle in it picks handles only: the one nearest to the root of each skeleton, and every object's;
- a hidden, Template or Reference node's handle can't be picked; the Status Line's Select by handle object type
  switches picking them off.

Handles are drawn and picked in the views where the kit draws the joints (``maya_joints.is_maya_view``). The nodes with
a handle are looked up again only when objects or bones came or went or a handle was switched (``_nodes``).
"""

import bpy
from bpy.props import BoolProperty, FloatVectorProperty
from mathutils import Vector

from .. import results

ARM_PX = 6.0          # the cross: this far from its centre each way
REACH_PX = 4.5        # a click this far from the centre, across or up, hits it
BLACK = (0.016, 0.016, 0.016)

_handle = []
_FOUND = {}           # view layer pointer -> (objects version, [(armature, bone count)], [(object, bone names or None)])
_pickable = [True]    # Select by handle object type: for the session, like Maya's masks


def _redraw():
    wm = bpy.context.window_manager
    for w in (wm.windows if wm is not None else ()):
        for a in w.screen.areas:
            if a.type == 'VIEW_3D':
                a.tag_redraw()


def _switched(_owner=None, _context=None):
    _FOUND.clear()
    _redraw()


def pickable():
    return _pickable[0]


def set_pickable(value):
    _pickable[0] = bool(value)


# --- which nodes ------------------------------------------------------------------------------------------------

def _nodes(view_layer):
    """[(object, None or the names of its joints with a handle)] of ``view_layer``; an object's own handle and its
    joints' are separate rows."""
    import numpy as np
    from .outliner import objects_version
    version, ptr = objects_version(), view_layer.as_pointer()
    got = _FOUND.get(ptr)
    if got is not None and got[0] == version and all(len(ob.data.bones) == n for ob, n in got[1]):
        return got[2]
    rigs, out = [], []
    for ob in view_layer.objects:
        if ob is None:
            continue
        if ob.allset_display_handle:
            out.append((ob, None))
        if ob.type == 'ARMATURE' and ob.pose is not None:
            rigs.append((ob, len(ob.data.bones)))
            pbs = ob.pose.bones
            on = np.zeros(len(pbs), bool)
            pbs.foreach_get("allset_display_handle", on)
            if on.any():
                names = pbs.keys()
                out.append((ob, [names[i] for i in np.flatnonzero(on)]))
    if len(_FOUND) > 8:
        _FOUND.clear()
    _FOUND[ptr] = (version, rigs, out)
    return out


def _joint_points(ob, names):
    """[(joint name, world point, display layer state)] of the shown joints ``names`` of ``ob``; None when one of
    them is gone (renamed)."""
    from ..operators import joints
    from ..operators.joint_edit import local_frame
    from . import layer_joints
    from .maya_joints_shapes import _coll_hidden, _maya_q, _shown
    pbs, layered, mw, out = ob.pose.bones, layer_joints.state(ob), ob.matrix_world, []
    edit = ob.data.edit_bones if ob.mode == 'EDIT' else None
    shown = _shown(ob) if edit is None else None
    for name in names:
        row = pbs.find(name)
        if row < 0:
            return None
        pb = pbs[row]
        state = layered.get(name)
        if state == layer_joints.HIDDEN:
            continue
        offset = Vector(pb.allset_select_handle)
        if edit is not None:
            eb = edit.get(name)
            if eb is None or eb.hide or _coll_hidden(eb):
                continue
            point = eb.head + local_frame(eb) @ offset
        else:
            if not shown[row]:
                continue
            frame = pb.matrix.to_3x3() @ joints.JOINT_AXES
            q = _maya_q(pb.bone)
            point = pb.head + (frame @ q if q is not None else frame) @ offset
        out.append((name, mw @ point, state))
    return out


def points(context):
    """[(object, joint name or None, world point, display layer state)] of the handles shown in the context's view."""
    space, layer = context.space_data, context.view_layer
    for _try in range(2):
        out, stale = [], False
        for ob, names in _nodes(layer):
            if not ob.visible_get(view_layer=layer, viewport=space):
                continue
            if names is None:
                out.append((ob, None, ob.matrix_world @ Vector(ob.allset_select_handle), None))
                continue
            got = _joint_points(ob, names)
            if got is None:
                stale = True
                break
            out += [(ob, name, p, state) for name, p, state in got]
        if not stale:
            return out
        _FOUND.clear()          # a joint was renamed: look again
    return out


def in_view(context):
    from . import maya_joints
    return maya_joints.is_maya_view(context.space_data, getattr(getattr(context, "window", None), "workspace", None))


def _on_screen(context, rows):
    """(``rows`` in front of the view, their region points)"""
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    region, rv3d = context.region, context.region_data
    out = []
    for row in rows:
        xy = location_3d_to_region_2d(region, rv3d, row[2])
        if xy is not None:
            out.append((row, xy))
    return out


# --- picking ------------------------------------------------------------------------------------------------------

def _depth(ob, name):
    return len(ob.data.bones[name].parent_recursive) if name is not None and name in ob.data.bones else 0


def _pick_rows(context):
    """The handles that can be picked in the context's view, with their region points."""
    if not _pickable[0] or context.region_data is None or not in_view(context):
        return []
    try:
        rows = points(context)
    except ReferenceError:           # an object removed before the next depsgraph update
        _FOUND.clear()
        rows = points(context)
    return _on_screen(context, [r for r in rows if r[3] is None and not r[0].hide_select
                                and not (r[1] is not None and r[1] in r[0].data.bones
                                         and r[0].data.bones[r[1]].hide_select)])


def pick(context, mouse):
    """(object, joint name or None) of the handle under ``mouse`` (region px), or None."""
    reach = REACH_PX * (context.preferences.system.ui_scale or 1.0)
    best = None
    for (ob, name, _p, _state), xy in _pick_rows(context):
        d = max(abs(xy[0] - mouse[0]), abs(xy[1] - mouse[1]))
        if d <= reach:
            key = (round(d), _depth(ob, name), ob.name, name or "")
            if best is None or key < best[0]:
                best = (key, ob, name)
    return best[1:] if best else None


def region_pick(context, poly):
    """The handles whose cross touches the closed polygon ``poly`` (region px): ([(object, joint name)], [object]);
    of each skeleton only the joint nearest to the root."""
    import numpy as np
    from .maya_joints_pick import _touching
    rows = _pick_rows(context)
    if not rows:
        return [], []
    arm = ARM_PX * (context.preferences.system.ui_scale or 1.0)
    c = np.array([tuple(xy) for _r, xy in rows], np.float64)
    across, up = np.array((arm, 0.0)), np.array((0.0, arm))
    hit = _touching(c - across, c + across, poly) | _touching(c - up, c + up, poly)
    joints, objects = {}, []
    for ((ob, name, _p, _state), _xy), on in zip(rows, hit):
        if not on:
            continue
        if name is None:
            objects.append(ob)
            continue
        key = (_depth(ob, name), ob.data.bones.find(name))
        if ob.name not in joints or key < joints[ob.name][0]:
            joints[ob.name] = (key, ob, name)
    return [(ob, name) for _k, ob, name in joints.values()], objects


def any_handles(context):
    try:
        return bool(_nodes(context.view_layer))
    except ReferenceError:
        _FOUND.clear()
        return bool(_nodes(context.view_layer))


# --- drawing ------------------------------------------------------------------------------------------------------

def _colours(context, rows):
    """The colour of each row's cross."""
    from .maya_joints_shapes import Joint, LEAD, SELECTED, UNSELECTED, colours, selection
    active = context.view_layer.objects.active
    rigs = {}
    for ob, name, _p, _state in rows:
        if name is not None and ob.name not in rigs:
            from . import layer_joints
            bones = ob.data.edit_bones if ob.mode == 'EDIT' else ob.data.bones
            layered, chain = layer_joints.state(ob), {}
            for o, n, _q, _s in rows:
                b = bones.get(n) if o == ob and n is not None else None
                while b is not None and b.name not in chain:
                    chain[b.name] = Joint(b.name, b.parent.name if b.parent else None, None, None, None,
                                          state=layered.get(b.name))
                    b = b.parent
            rigs[ob.name] = colours(chain, *selection(ob, chain))
    out = []
    for ob, name, _p, _state in rows:
        if name is not None:
            c = rigs[ob.name].get(name, UNSELECTED)
            out.append(BLACK if c == UNSELECTED else c)
        else:
            out.append((LEAD if ob == active else SELECTED) if ob.select_get() else BLACK)
    return out


def _draw():
    context = bpy.context
    try:
        if not in_view(context) or not any_handles(context):
            return
        shown = _on_screen(context, points(context))
        if not shown:
            return
        tints = _colours(context, [row for row, _xy in shown])
    except (ReferenceError, AttributeError, KeyError, ValueError, RuntimeError, TypeError):
        _FOUND.clear()
        return
    import gpu
    from gpu_extras.batch import batch_for_shader
    region, system = context.region, context.preferences.system
    arm = ARM_PX * (system.ui_scale or 1.0)
    pos, cols = [], []
    for (_row, xy), rgb in zip(shown, tints):
        x, y = int(xy[0]) + 0.5, int(xy[1]) + 0.5
        pos += [(x - arm, y, 0.0), (x + arm, y, 0.0), (x, y - arm, 0.0), (x, y + arm, 0.0)]
        cols += [(*rgb[:3], 1.0)] * 4
    sh = gpu.shader.from_builtin('POLYLINE_SMOOTH_COLOR')
    gpu.state.blend_set('ALPHA')
    try:
        sh.uniform_float("viewportSize", (region.width, region.height))
        sh.uniform_float("lineWidth", 1.0 * system.pixel_size)
        batch_for_shader(sh, 'LINES', {"pos": pos, "color": cols}).draw(sh)
    finally:
        gpu.state.blend_set('NONE')


# --- the command --------------------------------------------------------------------------------------------------

class ALLSET_OT_selection_handles(bpy.types.Operator):
    """Maya Display > Transform Display > Selection Handles: show / hide the selection handle of each selected joint or
    object. Click the handle to select it; its place is Selection Handle in the Attribute Editor (Display)"""
    bl_idname = "allset.selection_handles"
    bl_label = "Selection Handles"
    bl_options = {'UNDO'}

    def execute(self, context):
        from ..operators.joint_labels import selected_joints
        # (a skeleton selected in Object Mode is its root joints)
        nodes = [ob.pose.bones[n] for ob, n in selected_joints(context) if n in ob.pose.bones]
        nodes += [ob for ob in context.selected_objects if ob.type != 'ARMATURE']
        if not nodes:
            self.report({'WARNING'}, "Select objects or joints")
            return {'CANCELLED'}
        for node in nodes:
            node.allset_display_handle = not node.allset_display_handle
        on = sum(node.allset_display_handle for node in nodes)
        results.result(self, f"Selection handles: {on} on, {len(nodes) - on} off")
        return {'FINISHED'}


classes = (ALLSET_OT_selection_handles,)
OWNERS = ("Object", "PoseBone")


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    for owner in OWNERS:
        kind = getattr(bpy.types, owner)
        kind.allset_display_handle = BoolProperty(
            name="Display Handle", default=False, update=_switched,
            description="Show this node's selection handle: a small cross that selects it when clicked")
        kind.allset_select_handle = FloatVectorProperty(
            name="Selection Handle", size=3, subtype='TRANSLATION', unit='LENGTH', update=_switched,
            description="Where the selection handle is, from the node along its own axes")
    if not _handle:
        _handle.append(bpy.types.SpaceView3D.draw_handler_add(_draw, (), 'WINDOW', 'POST_PIXEL'))


def unregister():
    while _handle:
        bpy.types.SpaceView3D.draw_handler_remove(_handle.pop(), 'WINDOW')
    _FOUND.clear()
    _pickable[0] = True
    for owner in OWNERS:
        kind = getattr(bpy.types, owner)
        for name in ("allset_display_handle", "allset_select_handle"):
            if hasattr(kind, name):
                delattr(kind, name)
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
