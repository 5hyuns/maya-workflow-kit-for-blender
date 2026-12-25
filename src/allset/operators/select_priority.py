# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya selection priority for object-mode clicks.

Like Maya's animation selection priority, the overlapping candidate of the highest type wins (IK handle first,
then joint, then curve, then everything else), occluded or not. Blender's ``view3d.select`` picks by
depth, so a control curve or a joint in front of (or behind) a mesh can lose to the mesh.

``allset.select_priority`` sits in front of viewport click selection. Individual joint hits enter
Pose mode directly; clicks away from a skeleton release Pose/Edit mode for native object picking.
In Object mode, ordinary candidates still use Blender's native pick and cycling. With the Selection Priority
preference off, an Object-mode click is only taken when it hits a joint.
"""

import math

import bpy
import numpy as np

from .. import compat
from . import control_shapes
from .preselect import project, segment_distance

# selection priority (like Maya) for the kit's object kinds; anything else is 2.
IK_HANDLE, JOINT, CURVE, DEFAULT = 10, 9, 4, 2
RADIUS_PX = 5.0     # a click box of half-width 4: half diagonal ~5.7
BONE_WIDTH = 0.1    # octahedral bone: widest at 0.1 x length (Blender's bone shape)


# --- pure helpers (tests/test_step76_select_priority.py) -----------------------------------------------

def priority(kind):
    """Maya priority of a kit object kind: 'IK_HANDLE', 'ARMATURE', 'CURVE' or anything else."""
    return {'IK_HANDLE': IK_HANDLE, 'ARMATURE': JOINT, 'CURVE': CURVE}.get(kind, DEFAULT)


def rank(hits, radius):
    """The winning ``(name, priority, distance)`` of ``hits`` within ``radius`` that beats priority 2:
    highest priority, then nearest on screen, then name; None when nothing qualifies."""
    ok = [h for h in hits if h[2] <= radius and h[1] > DEFAULT]
    return min(ok, key=lambda h: (-h[1], h[2], h[0])) if ok else None


def bone_width(t, width):
    """Half thickness of an octahedral bone at parameter ``t`` (0 head .. 1 tail): ``width`` at 0.1,
    tapering to 0 at both ends."""
    return np.where(t < BONE_WIDTH, width * t / BONE_WIDTH, width * (1.0 - t) / (1.0 - BONE_WIDTH))


def segments_hit(mouse, a, b, front, width=None):
    """Smallest screen distance from ``mouse`` to the segments a[i]-b[i] with both ends in front of the
    view, less the bone thickness when ``width`` (per segment, at its widest) is given; inf when none."""
    if len(a) == 0:
        return float("inf")
    dist, t = segment_distance(mouse, a, b)
    if width is not None:
        dist = dist - bone_width(t, width)
    dist = np.where(front, dist, np.inf)
    return float(dist.min())


def shape_hit(mouse, xa, xb, front):
    """Screen distance from ``mouse`` to a Custom Shape's projected wire (segments xa-xb, both ends in front)."""
    return segments_hit(mouse, xa, xb, front)


def pick_joint(context, ob, mouse, radius):
    """``joint_selection.pick`` for pose / object mode with Custom Shapes: a bone that has one is hit on its drawn
    wire (projected evaluated shape segments), not on the octahedron Blender doesn't draw for it."""
    from . import joint_selection
    from ..ui import maya_joints
    if maya_joints.is_maya_view(context.space_data, getattr(getattr(context, "window", None), "workspace", None)):
        return maya_joints.pick(context, ob, mouse, radius)    # joints drawn like Maya's: a click hits the wire
    shaped = any(pb.custom_shape is not None for pb in ob.pose.bones)
    if ob.mode == 'EDIT' or not shaped or not control_shapes.shows_custom_shapes(ob):
        return joint_selection.pick(context, ob, mouse, radius)
    depsgraph = context.evaluated_depsgraph_get()
    persp = np.asarray(context.region_data.perspective_matrix, dtype=np.float64)
    region = context.region
    from ..ui import layer_joints
    layered = layer_joints.state(ob)       # hidden / Template / Reference by a display layer: not picked
    candidates = []
    for pb in ob.pose.bones:
        bone = pb.bone
        if (compat.bone_hidden(pb) or bone.hide_select or pb.name in layered or (bone.collections and
                not any(c.is_visible_effectively for c in bone.collections))):
            continue
        if pb.custom_shape is not None:
            a, b = control_shapes.shape_segments(ob, pb, depsgraph)
            if len(a) == 0:
                continue
            xa, fa = project(a, persp, region.width, region.height)
            xb, fb = project(b, persp, region.width, region.height)
            d = shape_hit(mouse, xa, xb, fa & fb)
            if d <= radius:
                candidates.append((False, d, pb.name))      # the drawn wire is an exact hit, like a joint head
            continue
        points = np.asarray([ob.matrix_world @ pb.head, ob.matrix_world @ pb.tail])
        screen, front = project(points, persp, region.width, region.height)
        if not all(front):
            continue
        distance, t = segment_distance(mouse, screen[:1], screen[1:])
        width = BONE_WIDTH * np.linalg.norm(screen[1] - screen[0]) if ob.data.display_type == 'OCTAHEDRAL' else 0
        shaft = max(0.0, float(distance[0] - bone_width(t, width)[0]))
        head = float(np.linalg.norm(screen[0] - mouse))
        if min(head, shaft) <= radius:
            candidates.append((head > radius, head if head <= radius else shaft, pb.name))
    return min(candidates)[2] if candidates else None


# --- scene -------------------------------------------------------------------------------------------------

def ik_targets(scene, armatures=None):
    """Objects that are an IK constraint's target (Maya ikHandle; kit ``ikHandleN``). ``armatures``: the scene's
    armature objects when the caller has them already."""
    out = set()
    for ob in (armatures if armatures is not None else scene.objects):
        if ob.type != 'ARMATURE' or ob.pose is None:
            continue
        for pb in ob.pose.bones:
            for con in pb.constraints:
                if con.type == 'IK' and con.target is not None and con.target.type != 'ARMATURE':
                    out.add(con.target.name)
    return out


_RANKED_TYPES = frozenset({'ARMATURE', 'CURVE'})     # object types whose kind ranks above 2 (``priority``)


def kind_of(ob, targets):
    if ob.name in targets:
        return 'IK_HANDLE'
    return ob.type if ob.type in ('ARMATURE', 'CURVE') else 'OTHER'


def _selectable(ob, space, view_layer):
    viewport = {"viewport": space} if isinstance(space, bpy.types.SpaceView3D) else {}   # tests: no view
    if ob.hide_select or not ob.visible_get(view_layer=view_layer, **viewport):
        return False
    key = ob.type.lower()
    return (getattr(space, "show_object_viewport_" + key, True)
            and getattr(space, "show_object_select_" + key, True))


def _segments(ob, kind, depsgraph):
    """World-space segments (a, b, reach) of what is drawn for ``ob``; reach = widest half thickness
    per unit of length (bones)."""
    mw = ob.matrix_world
    if kind == 'ARMATURE':
        # a bone with a Custom Shape is drawn as that shape's wire, not the octahedron
        a, b, reach = [], [], []
        shapes = control_shapes.shows_custom_shapes(ob)
        from ..ui import layer_joints
        layered = layer_joints.state(ob)   # a joint a display layer hides or makes Template / Reference is no hit
        for pb in ob.pose.bones:
            bone = pb.bone
            if compat.bone_hidden(pb) or pb.name in layered or (
                    len(bone.collections) and not any(c.is_visible_effectively for c in bone.collections)):
                continue
            if shapes and pb.custom_shape is not None:
                sa, sb = control_shapes.shape_segments(ob, pb, depsgraph)
                a.extend(sa)
                b.extend(sb)
                reach.extend([0.0] * len(sa))
                continue
            a.append(mw @ pb.head)
            b.append(mw @ pb.tail)
            reach.append(BONE_WIDTH)
        return a, b, np.asarray(reach, dtype=np.float64)
    if kind == 'CURVE':
        ev = ob.evaluated_get(depsgraph)
        me = ev.to_mesh()
        if me is None:
            # no splines, or Geometry Nodes that leave no curve or mesh (only instances): no curve is drawn
            ev.to_mesh_clear()
            return [], [], 0.0
        try:
            co = np.empty(len(me.vertices) * 3)
            me.vertices.foreach_get("co", co)
            co = co.reshape(-1, 3)
            ed = np.empty(len(me.edges) * 2, dtype=np.int64)
            me.edges.foreach_get("vertices", ed)
            ed = ed.reshape(-1, 2)
        finally:
            ev.to_mesh_clear()
        if len(co):
            m = np.array(mw, dtype=np.float64)
            co = co @ m[:3, :3].T + m[:3, 3]
        return co[ed[:, 0]], co[ed[:, 1]], 0.0
    # IK handle empty: the plain axes it draws (other empty shapes approximated by their axes)
    size = ob.empty_display_size if ob.type == 'EMPTY' else 0.0
    o = mw.translation
    a, b = [], []
    for axis in range(3):
        d = mw.col[axis].xyz * size
        a.append(o - d)
        b.append(o + d)
    return a, b, 0.0


def hits(context, region, rv3d, mouse):
    """``(name, priority, screen distance)`` for every selectable object above priority 2."""
    space, view_layer = context.space_data, context.view_layer
    depsgraph = context.evaluated_depsgraph_get()
    objects = context.scene.objects    # view_layer.objects can yield None after removals
    # only skeletons, curves and IK handles rank above 2: the rest of the scene is passed over by its type alone
    typed = [ob for ob in objects if ob.type in _RANKED_TYPES]
    targets = ik_targets(context.scene, [ob for ob in typed if ob.type == 'ARMATURE'])
    if targets:                        # an IK handle can be any kind of object
        typed = [ob for ob in objects if ob.type in _RANKED_TYPES or ob.name in targets]
    persp = np.array(rv3d.perspective_matrix, dtype=np.float64)
    from ..ui import maya_joints
    maya_view = maya_joints.is_maya_view(space, getattr(getattr(context, "window", None), "workspace", None))
    out = []
    thin = []      # (row in out, start points, end points) of lines without thickness (curves, IK handles)
    for ob in typed:
        kind = kind_of(ob, targets)
        pri = priority(kind)
        if pri <= DEFAULT or not _selectable(ob, space, view_layer):
            continue
        if kind == 'ARMATURE' and maya_view:
            d = min(maya_joints.screen_distance(context, ob, mouse).values(), default=float("inf"))
            out.append((ob.name, pri, d))
            continue
        a, b, reach = _segments(ob, kind, depsgraph)
        if len(a) == 0:
            continue
        if not np.any(reach):
            # its distance is found below with the others in one pass (many curve controls: one projection)
            thin.append((len(out), np.asarray(a, dtype=np.float64).reshape(-1, 3),
                         np.asarray(b, dtype=np.float64).reshape(-1, 3)))
            out.append((ob.name, pri, None))
            continue
        xa, fa = project(np.asarray(a, dtype=np.float64), persp, region.width, region.height)
        xb, fb = project(np.asarray(b, dtype=np.float64), persp, region.width, region.height)
        width = reach * np.hypot(*(xb - xa).T)
        d = segments_hit(mouse, xa, xb, fa & fb, width)
        out.append((ob.name, pri, max(d, 0.0)))
    if thin:
        owner = np.repeat(np.arange(len(thin)), [len(t[1]) for t in thin])
        xa, fa = project(np.concatenate([t[1] for t in thin]), persp, region.width, region.height)
        xb, fb = project(np.concatenate([t[2] for t in thin]), persp, region.width, region.height)
        dist, _t = segment_distance(mouse, xa, xb)
        near = np.full(len(thin), np.inf)
        np.minimum.at(near, owner, np.where(fa & fb, dist, np.inf))   # each object's nearest line in front
        for (row, _a, _b), d in zip(thin, near):
            name, pri, _none = out[row]
            out[row] = (name, pri, max(float(d), 0.0))
    # a distance dimension is picked on its drawn dimension line (#370), like a curve
    from ..ui import distance_dimensions
    out += [(name, CURVE, d) for name, d in distance_dimensions.hits(context, region, rv3d, mouse)]
    return out


def apply(context, ob, shift, ctrl):
    """Maya click modifiers: none = replace, Shift = toggle,
    Ctrl = deselect, Ctrl+Shift = add. Selecting makes ``ob`` the lead (active). A Shift / Ctrl click keeps the nodes
    picked by name (``cb_nodes.keep_through_click``: select cameraShape1, then Shift+click = [cameraShape1, ob])."""
    if shift or ctrl:
        from ..ui import cb_nodes
        cb_nodes.keep_through_click(context, lambda: _apply(context, ob, shift, ctrl))
        return
    _apply(context, ob, shift, ctrl)


def _apply(context, ob, shift, ctrl):
    view_layer = context.view_layer
    if ctrl and not shift:
        ob.select_set(False)
        return
    if shift and not ctrl and ob.select_get():
        ob.select_set(False)
        return
    if not shift and not ctrl:
        for other in context.selected_objects:
            if other != ob:
                other.select_set(False)
    ob.select_set(True)
    view_layer.objects.active = ob


def _view_click(context):
    """A click in a 3D View's main region outside the Tool Box column (where Blender's object pick runs)."""
    from ..ui import toolbox
    space, region = getattr(context, "space_data", None), getattr(context, "region", None)
    return (space is not None and space.type == 'VIEW_3D' and region is not None and region.type == 'WINDOW'
            and getattr(context, "region_data", None) is not None and not toolbox.is_toolbox(space))


def native_pick(context, mouse, shift, ctrl):
    """Blender's object pick at ``mouse`` with Maya's click modifiers (Shift = toggle, Ctrl = deselect,
    Ctrl+Shift = add)."""
    return bpy.ops.view3d.select(location=tuple(map(int, mouse)), deselect_all=not (shift or ctrl),
                                 toggle=shift and not ctrl, deselect=ctrl and not shift, extend=shift and ctrl)


def _enabled(context):
    from .. import preferences
    return preferences.get(context).select_priority


def face_edge_pick(context, region, event):
    """#546: in edge mode Shift+click on an edge that is selected only as part of a selected face picks that edge
    (active, still selected), like Maya, where the faces stay selected in edge mode and the edge is added to them
    (Edit Mesh > Wedge turns the faces about it); a second Shift+click on it takes the edge off and keeps the faces.
    Blender's toggle would drop the edge and so the face. True when it handled the click. Multi-Component mode (F7)
    too, where a vertex near the mouse wins over the edge."""
    if not event.shift or event.ctrl or event.alt:
        return False
    mode = tuple(context.tool_settings.mesh_select_mode)
    if mode not in {(False, True, False), (True, True, True)} or context.region_data is None:
        return False
    from . import multi_cut, preselect
    tool = preselect.tool_id(context)
    if tool not in {"builtin.select", "builtin.select_box", "builtin.select_circle", "builtin.select_lasso"}             and tool not in preselect.TRANSFORM_TOOLS:
        return False        # another tool's own Shift+click (Quad Draw) keeps it
    import bmesh
    hit = multi_cut.pick(context, region, context.region_data, (event.mouse_region_x, event.mouse_region_y),
                         edges_only=not mode[0])
    if hit is None or hit[1][0] != 'EDGE':
        return False
    ob = bpy.data.objects.get(hit[0])
    if ob is None or ob.type != 'MESH' or ob.mode != 'EDIT':
        return False
    bm = bmesh.from_edit_mesh(ob.data)
    bm.edges.ensure_lookup_table()
    edge = bm.edges[hit[1][1]]
    if not edge.select or not any(f.select for f in edge.link_faces):
        return False
    # Shift+click on the picked edge again takes only the edge off (Maya keeps the faces): the edge goes back to
    # being part of the selected faces, no longer the picked edge
    was_picked = bm.select_history.active is edge
    bm.select_history.discard(edge)
    if not was_picked:
        bm.select_history.add(edge)
    bmesh.update_edit_mesh(ob.data, loop_triangles=False, destructive=False)
    return True


def xray_face_pick(context, region, event):
    """#780: in face mode with X-ray (wireframe) a click picks the face the preselection highlight shows: the
    nearest one under the mouse, like Maya. Blender picks by face centre dot, and two faces whose dots fall on the
    same pixel (the caps of a cylinder seen down its axis in an orthographic view) go to either one. Maya's click
    modifiers: none = replace, Shift = toggle, Ctrl = deselect, Ctrl+Shift = add; Symmetry, UV Shell and the Angle
    constraint go with the pick (``pick_finish``). True when it handled the click; a click on no face (or on the
    manipulator) stays Blender's."""
    if event.alt or tuple(context.tool_settings.mesh_select_mode) != (False, False, True):
        return False
    rv3d = context.region_data
    from . import preselect
    if rv3d is None or not preselect._xray(context.space_data):
        return False
    tool = preselect.tool_id(context)
    if tool not in {"builtin.select", "builtin.select_box", "builtin.select_circle", "builtin.select_lasso"} \
            and tool not in preselect.TRANSFORM_TOOLS:
        return False
    target = preselect.pick(context, region, rv3d, (event.mouse_region_x, event.mouse_region_y))
    if target is None or target[1] != 'FACE':
        return False
    ob = next((o for o in context.objects_in_mode_unique_data if o.as_pointer() == target[0]), None)
    if ob is None or ob.type != 'MESH':
        return False
    import bmesh
    bm = bmesh.from_edit_mesh(ob.data)
    bm.faces.ensure_lookup_table()
    if target[2] >= len(bm.faces):
        return False
    face = bm.faces[target[2]]
    shift, ctrl = event.shift, event.ctrl
    from . import pick_finish
    constrain = event.value != 'PRESS'         # the Tweak tool's press: Symmetry only
    if pick_finish.needed(context, constrain):
        from . import symmetry_select
        pick_finish.finish(context, 'FACE', symmetry_select.snapshot(context, 'FACE'), {ob.name: {target[2]}},
                           symmetry_select.pick_mode(shift, ctrl), {ob.name: face}, constrain=constrain)
        if face.is_valid and face.select and context.view_layer.objects.active != ob:
            context.view_layer.objects.active = ob
        return True
    if not shift and not ctrl:
        for other in context.objects_in_mode_unique_data:
            if other.type != 'MESH':
                continue
            obm = bm if other == ob else bmesh.from_edit_mesh(other.data)
            if other != ob and not other.data.total_face_sel and not other.data.total_vert_sel:
                continue
            for seq in (obm.faces, obm.edges, obm.verts):
                for el in seq:
                    el.select = False
            obm.select_history.clear()
            if other != ob:
                bmesh.update_edit_mesh(other.data, loop_triangles=False, destructive=False)
    on = (not face.select) if shift and not ctrl else not (ctrl and not shift)
    face.select_set(on)
    bm.select_history.discard(face)
    if on:
        bm.select_history.add(face)
    if not on:
        for f in bm.faces:                  # a deselected face's shared edges / vertices stay for its selected neighbours
            if f.select:
                f.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data, loop_triangles=False, destructive=False)
    if on and context.view_layer.objects.active != ob:
        context.view_layer.objects.active = ob
    return True


_cleared = {}       # view layer pointer -> (view layer, name of the active object cleared for a pick)


def _put_back_active():
    for view_layer, name in list(_cleared.values()):
        try:
            if view_layer.objects.active is None and name in view_layer.objects:
                view_layer.objects.active = view_layer.objects[name]
        except ReferenceError:
            pass
    _cleared.clear()


class ALLSET_OT_select_priority(bpy.types.Operator):
    """Click selection with Maya's priority: IK handles, joints and curves win over meshes"""
    bl_idname = "allset.select_priority"
    bl_label = "Select (Maya Priority)"
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    skinned_only: bpy.props.BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        from . import joint_selection
        from ..ui import maya_joints
        if getattr(self, 'skinned_only', False) and not joint_selection.moving_skinned(context):
            return {'PASS_THROUGH'}
        from . import cull_pick
        cull_pick.begin(context)               # #802: a click picks back faces with Backface Culling on, like Maya
        with maya_joints.pick_memo():          # the coarse test and the joint pick read each skeleton once
            return ALLSET_OT_select_priority._invoke(self, context, event)

    def _invoke(self, context, event):
        if getattr(context, "mode", None) == 'OBJECT' and (event.shift or event.ctrl) and _view_click(context):
            from ..ui import cb_nodes
            if cb_nodes.picked_nodes(context):
                # nodes picked by name (select cameraShape1, select ffd1) stay picked through the click, like Maya
                return cb_nodes.keep_through_click(context, lambda: ALLSET_OT_select_priority._kept_click(
                    self, context, event))
        return ALLSET_OT_select_priority._click(self, context, event)

    def _kept_click(self, context, event):
        """A Shift / Ctrl click with nodes picked by name: the kit's pick, else Blender's object pick run here (not
        passed through) so the picked nodes can be kept after it."""
        res = ALLSET_OT_select_priority._click(self, context, event)
        if 'PASS_THROUGH' not in res:
            return res
        native_pick(context, (event.mouse_region_x, event.mouse_region_y), event.shift, event.ctrl)
        active = context.view_layer.objects.active
        return ALLSET_OT_select_priority._finish_pick(self, context, event,
                                                      active is not None and active.select_get())

    def _click(self, context, event):
        from ..ui import maya_joints, toolbox
        space, region = context.space_data, context.region
        if context.mode == 'EDIT_LATTICE' and space is not None and not toolbox.is_toolbox(space):
            from . import lattice_pick       # #274: lattice points picked where a deformer draws them
            if lattice_pick.click(context, event):
                return self._finish_pick(context, event, True)
            return {'PASS_THROUGH'}
        if context.mode == 'EDIT_MESH' and space is not None and not toolbox.is_toolbox(space):
            if region is not None and region.type == 'WINDOW' and face_edge_pick(context, region, event):
                return self._finish_pick(context, event, True)
            if region is not None and region.type == 'WINDOW' and xray_face_pick(context, region, event):
                return self._finish_pick(context, event, True)
            # Symmetry (#445) or the Angle constraint (#435) on; a UV Shell click is ``allset.uv_shell_pick``'s
            from . import pick_finish, uv_shell_select
            constrain = event.value != 'PRESS'       # the Tweak tool's press: Symmetry only
            if (region is not None and region.type == 'WINDOW' and not uv_shell_select.active(context)
                    and pick_finish.needed(context, constrain)):
                changed = pick_finish.click(context, event, constrain)
                if event.value == 'PRESS':           # Tweak tool: a drag from here moves the selection
                    return self._finish_pick(context, event, True)
                return {'FINISHED'} if changed else {'CANCELLED'}
            return {'PASS_THROUGH'}
        if (context.mode not in {'OBJECT', 'POSE', 'EDIT_ARMATURE'} or space is None or space.type != 'VIEW_3D' or region is None
                or region.type != 'WINDOW' or toolbox.is_toolbox(space)):
            return {'PASS_THROUGH'}
        rv3d = context.region_data
        if rv3d is None:
            return {'PASS_THROUGH'}
        if context.mode == 'OBJECT' and not (event.shift or event.ctrl):
            from .dag import drop_hidden_picks
            drop_hidden_picks(context)
        scale = context.preferences.system.ui_scale or 1.0
        from . import joint_selection
        mouse = (event.mouse_region_x, event.mouse_region_y)
        radius = RADIUS_PX * scale
        if context.mode != 'EDIT_ARMATURE' or joint_selection.joint_mode(context.active_object) == 'EDIT':
            from ..ui import selection_handles
            handle = selection_handles.pick(context, mouse)
            if handle is not None:             # a selection handle wins over everything under the mouse (#774)
                ob, name = handle
                if name is not None:
                    selected = joint_selection.select(context, ob, name, event.shift, event.ctrl)
                else:
                    joint_selection.leave(context, clear_selection=not (event.shift or event.ctrl))
                    apply(context, ob, event.shift, event.ctrl)
                    selected = ob.select_get()
                return self._finish_pick(context, event, selected)
        # In component mode native bone picking keeps endpoint and connected-bone semantics.
        # A click away from the skeleton releases the edit-mode lock.
        if context.mode == 'EDIT_ARMATURE':
            ob = context.active_object
            if joint_selection.moving_skinned(context) and not maya_joints.is_maya_view(space, context.workspace):
                if event.value == 'PRESS':
                    return {'PASS_THROUGH'}  # Let the Tweak tool handle drags from the press.
                # Native picking includes the width of B-Bones. With deselect_all off, even
                # an already-selected bone counts as a hit, and a miss leaves selection alone.
                result = bpy.ops.view3d.select(location=mouse, toggle=event.shift and not event.ctrl,
                                               deselect=event.ctrl and not event.shift,
                                               extend=event.shift and event.ctrl)
                if 'FINISHED' not in result:
                    joint_selection.select_object_at(context, mouse, event.shift, event.ctrl)
                return {'FINISHED'}
            name = pick_joint(context, ob, mouse, radius)
            if name is not None:
                if joint_selection.joint_mode(ob) == 'EDIT':
                    # #156: a joint of a skeleton shown in Edit mode is picked like a Maya joint (its
                    # subtree moves with it), not as Blender's head / tail point
                    selected = joint_selection.select(context, ob, name, event.shift, event.ctrl)
                    return self._finish_pick(context, event, selected)
                return {'PASS_THROUGH'}
            joint_selection.select_object_at(context, mouse, event.shift, event.ctrl)
            active = context.active_object
            return self._finish_pick(context, event, active is not None and active.select_get())
        enabled = _enabled(context)
        best = rank(hits(context, region, rv3d, mouse), radius) if enabled else None
        if best is None:
            if not enabled and context.mode == 'OBJECT':
                # Selection Priority off: only a click on a joint is the kit's (a Maya
                # joint is its own node: pick it, not the whole armature); every other click is Blender's own pick.
                for ob in context.visible_objects:
                    if ob.type != 'ARMATURE' or ob.hide_select:
                        continue
                    name = pick_joint(context, ob, mouse, radius)
                    if name is not None:
                        selected = joint_selection.select(context, ob, name, event.shift, event.ctrl)
                        return self._finish_pick(context, event, selected)
                return ALLSET_OT_select_priority._toggle_pick(self, context, event, mouse)
            if context.mode == 'POSE':
                # Priority can be disabled without disabling direct joint selection in the rig.
                ob = context.active_object
                name = pick_joint(context, ob, mouse, radius)
                if name is not None:
                    selected = joint_selection.select(context, ob, name, event.shift, event.ctrl)
                    return self._finish_pick(context, event, selected)
                return self._pose_miss(context, event, ob, mouse)
            return ALLSET_OT_select_priority._toggle_pick(self, context, event, mouse)
        ob = context.scene.objects[best[0]]
        if ob.type == 'ARMATURE':
            name = pick_joint(context, ob, mouse, radius)
            if name is None:
                # The coarse armature hit includes unselectable bones; let native picking decide.
                if context.mode == 'POSE':
                    return self._pose_miss(context, event, context.active_object, mouse)
                return {'PASS_THROUGH'}
            selected = joint_selection.select(context, ob, name, event.shift, event.ctrl)
        else:
            joint_selection.leave(context, clear_selection=not (event.shift or event.ctrl))
            apply(context, ob, event.shift, event.ctrl)
            selected = ob.select_get()
        return self._finish_pick(context, event, selected)

    def _toggle_pick(self, context, event, mouse):
        """An Object-mode Shift+click that no kit pick took: Blender's pick with Maya's toggle. Blender's toggle
        first makes a selected object that is not the active one active and keeps it; Maya takes it out of the
        selection at once (the lead stays). A plain click: ``_nearest_pick``; any other click passes through to
        Blender's own pick."""
        if context.mode == 'OBJECT' and not event.shift and not event.ctrl:
            return ALLSET_OT_select_priority._nearest_pick(self, context, event, mouse)
        if context.mode != 'OBJECT' or not event.shift or event.ctrl:
            return {'PASS_THROUGH'}
        view_layer = context.view_layer
        before = {o.name for o in context.selected_objects}
        lead = view_layer.objects.active
        res = native_pick(context, mouse, True, False)
        if 'FINISHED' not in res:
            return {'PASS_THROUGH'} if 'PASS_THROUGH' in res else {'CANCELLED'}
        active = view_layer.objects.active
        if ({o.name for o in context.selected_objects} == before and active is not None and active != lead
                and active.name in before):
            active.select_set(False)
            view_layer.objects.active = lead if lead is not None and lead.select_get() else None
        active = view_layer.objects.active
        return ALLSET_OT_select_priority._finish_pick(self, context, event, active is not None and active.select_get())

    def _nearest_pick(self, context, event, mouse):
        """An Object-mode click that no kit pick took passes through to Blender's pick of the object under the mouse.
        Maya picks the front one again on every click there; Blender's pick goes on to the one behind when the active
        object is under the mouse, so the active object is cleared for the pick and put back when the pick made no
        other one active (``_put_back_active``, a timer: after the event, before anything is drawn)."""
        view_layer = context.view_layer
        lead = view_layer.objects.active
        if lead is not None and getattr(context, "window", None) is not None:
            _cleared[view_layer.as_pointer()] = (view_layer, lead.name)
            view_layer.objects.active = None
            if not bpy.app.timers.is_registered(_put_back_active):
                bpy.app.timers.register(_put_back_active, first_interval=0.0)
        return {'PASS_THROUGH'}

    def _pose_miss(self, context, event, ob, mouse):
        """A Pose-mode click that hit no control (#171). Maya has no selection mode to leave: a click whose
        click box holds no curve / joint picks the object under it, else clears the selection
        (a click on empty space selects nothing). So: another object under the click ->
        leave Pose and select it (Blender can't pick another object from Pose); nothing -> stay in Pose, bones
        deselected (Shift / Ctrl: nothing changes)."""
        from ..ui import toolbox
        from . import joint_selection
        other = toolbox._other_object_under_click(context, ob, *mouse) if ob is not None else None
        if other is not None:
            joint_selection.select_object_at(context, mouse, event.shift, event.ctrl)
            active = context.active_object
            return self._finish_pick(context, event, active is not None and active.select_get())
        if not (event.shift or event.ctrl):
            joint_selection.clear(context)
            for area in context.screen.areas if context.screen else ():
                area.tag_redraw()
        return {'FINISHED'}

    def _finish_pick(self, context, event, selected):
        if event.value == 'PRESS' and selected:
            # Tweak tool: this press is consumed, so Blender makes no CLICK_DRAG from it — start the
            # tweak's move ourselves once the mouse leaves the drag threshold
            self._start = (event.mouse_x, event.mouse_y)
            self._threshold = context.preferences.inputs.drag_threshold_mouse * (context.preferences.system.ui_scale or 1.0)
            context.window_manager.modal_handler_add(self)
            return {'RUNNING_MODAL'}
        return {'FINISHED'}

    def modal(self, context, event):
        if event.type == 'MOUSEMOVE':
            if math.hypot(event.mouse_x - self._start[0], event.mouse_y - self._start[1]) >= self._threshold:
                bpy.ops.transform.translate('INVOKE_DEFAULT', release_confirm=True)
                return {'FINISHED'}
            return {'RUNNING_MODAL'}
        if event.type in {'LEFTMOUSE', 'ESC', 'RIGHTMOUSE'} and event.value in {'RELEASE', 'PRESS'}:
            return {'FINISHED'}
        return {'RUNNING_MODAL'}


# the joint pick's one-call mode switches (``joint_selection._one_switch``) go with the click that uses them
from . import joint_selection as _joint_selection  # noqa: E402

classes = (ALLSET_OT_select_priority, *_joint_selection.classes)
