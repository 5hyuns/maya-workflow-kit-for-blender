# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya P / Shift+P: parent to the last selected, unparent to the world.

Maya ``parentPreserve 1`` /
``unparentPreserve 1``: the world transform is kept and the child's local
values are recomputed relative to the new parent.
That is the default ("Maya" Parent Mode, parent inverse = identity); the
"Blender" mode keeps Blender's parent inverse (``object.parent_set``).
"""

import bpy
from mathutils import Matrix

from .. import results, undo_steps
from . import picked_nodes, saved_options

EPS = 1e-6


def is_ancestor(ob, other):
    """True if ``ob`` is ``other`` or one of its ancestors."""
    p = other
    while p is not None:
        if p is ob:
            return True
        p = p.parent
    return False


def set_parent_maya(child, parent):
    """Parent keeping the world matrix with the local values relative to the parent.

    The parent inverse stays identity unless the local matrix has shear (rotated
    child under a non-uniformly scaled parent): Maya stores that in ``shear``,
    Blender channels can't, so the residual goes into the parent inverse and the
    channels hold the closest translate/rotate/scale.
    """
    from .freeze import frame_inverse
    world = child.matrix_world.copy()
    frame = frame_inverse(parent)           # a frozen group's frame, like Maya (its pivot offset taken out)
    local = (parent.matrix_world @ frame).inverted_safe() @ world
    t, q, s = local.decompose()
    trs = Matrix.LocRotScale(t, q, s)
    residual = local @ trs.inverted_safe()
    exact = all(abs(residual[i][j] - (1.0 if i == j else 0.0)) < EPS
                for i in range(4) for j in range(4))
    child.parent = parent
    child.matrix_parent_inverse = frame if exact else frame @ residual
    child.matrix_world = world


def set_parent_relative(child, parent):
    """Maya Parent / Unparent with Preserve position off (``cmds.parent(relative=True)``): the child keeps its local
    values, so it moves with the new parent (t 1 2 3 under a parent at 10 0 0 stays t 1 2 3)."""
    from .freeze import frame_inverse
    basis = child.matrix_basis.copy()
    child.parent = parent
    child.matrix_parent_inverse = frame_inverse(parent) if parent is not None else Matrix.Identity(4)
    child.matrix_basis = basis


def parent_maya(children, parent, preserve=True):
    """Parent ``children`` under ``parent`` keeping their world matrices (``preserve`` off: their local values).
    Returns (parented, skipped cycles)."""
    done, cycles = [], []
    for ob in children:
        if ob is parent:
            continue
        if is_ancestor(ob, parent):
            cycles.append(ob)
            continue
        if preserve:
            set_parent_maya(ob, parent)
        else:
            set_parent_relative(ob, parent)
        done.append(ob)
    _to_end(done)
    return done, cycles


def _to_end(objects):
    """Maya lists a re-parented node last among its new siblings (Outliner order, ui/outliner_order.py)."""
    if objects and bpy.context.scene is not None:
        from ..ui import outliner_order
        outliner_order.to_end(objects, bpy.context.scene)


def unparent(objects, preserve=True):
    done = 0
    moved = [ob for ob in objects if ob.parent is not None]
    _to_end(moved)
    for ob in objects:
        if ob.parent is None:
            continue
        if not preserve:
            set_parent_relative(ob, None)
            done += 1
            continue
        world = ob.matrix_world.copy()
        ob.parent = None
        ob.matrix_parent_inverse = Matrix.Identity(4)
        ob.matrix_world = world
        done += 1
    return done


def _mode(context):
    from .. import preferences
    try:
        return preferences.get(context).parent_mode
    except KeyError:
        return 'MAYA'


def _moves_as_object(arm, names):
    """Joints ``names`` of ``arm`` stand for the whole skeleton: a kit skeleton with a root joint picked, any other
    armature picked in Object Mode."""
    from .joint_visibility import is_kit_skeleton
    if not is_kit_skeleton(arm):
        return arm.mode == 'OBJECT'
    return any(b.parent is None and b.name in names for b in arm.data.bones)


def _under_object(op, context, objects, parent, preserve):
    if _mode(context) == 'BLENDER':
        cycles = [ob for ob in objects if is_ancestor(ob, parent)]
        if cycles:
            op.report({'WARNING'}, f"Cannot parent {parent.name} under its own child")
            return {'CANCELLED'}
        if set(context.selected_objects) != {*objects, parent}:     # Blender's own command takes the selection only
            from . import outliner_drag
            return {'FINISHED'} if outliner_drag.reparent(objects, parent, 'BLENDER')[0] else {'CANCELLED'}
        if not preserve:
            return bpy.ops.object.parent_no_inverse_set(keep_transform=False)
        return bpy.ops.object.parent_set(type='OBJECT', keep_transform=True)
    context.view_layer.update()
    done, cycles = parent_maya(objects, parent, preserve)
    if cycles:
        op.report({'WARNING'}, "Skipped (parent is their descendant): " + ", ".join(ob.name for ob in cycles))
    return {'FINISHED'} if done else {'CANCELLED'}


def _objects_under_joint(context, objects, arm, joint, preserve):
    """Parent ``objects`` under ``joint``. A skeleton in Edit Mode leaves it meanwhile: its joints' places are up to
    date in the other modes only."""
    from ..ui.outliner_tree_edit import parent_to_bone
    editing = arm.mode == 'EDIT'
    if editing:
        bpy.ops.object.mode_set(mode='OBJECT')
    try:
        context.view_layer.update()
        local = {ob: ob.matrix_basis.copy() for ob in objects}
        done = parent_to_bone(objects, arm, joint)
        if not preserve:
            for ob in done:
                ob.matrix_world = arm.matrix_world @ arm.pose.bones[joint].matrix @ local[ob]
    finally:
        if editing:
            bpy.ops.object.mode_set(mode='EDIT')
    return done


def parent_picked(op, context, preserve=True):
    """Maya's Parent: every picked node goes under the one picked last, objects and joints alike, and stays where it is
    (``preserve`` off: objects keep their local values). ``op`` reports what can't go there: a joint can only be under
    a joint of its own skeleton, so under an object or another skeleton's joint the skeleton moves by its root joint."""
    from . import dag
    active = context.view_layer.objects.active
    hidden = dag.hidden_picks(context)
    nodes = [(ob, "") for ob in hidden] + picked_nodes.nodes(context)
    lead = (active, "") if active in hidden else picked_nodes.lead(context)
    children = [node for node in nodes if node != lead]
    if lead is None or not children or not (lead[1] or lead in nodes):
        op.report({'WARNING'}, "Select the child joints, then the parent joint last"
                  if picked_nodes.skeleton(context) is not None else "Select the children, then the parent last")
        return {'CANCELLED'}
    parent, joint = lead
    objects, picks = [], {}
    for ob, name in children:
        if name:
            picks.setdefault(ob, []).append(name)
        else:
            objects.append(ob)
    same = picks.pop(parent, []) if joint else []
    left = False
    for arm, names in picks.items():
        if _moves_as_object(arm, names):
            objects.append(arm)
        else:
            left = True
    if left:
        op.report({'WARNING'}, "Joints can only move under a joint of their own skeleton" if joint else
                  "A joint inside a skeleton can't go under an object: drop its root joint to move the skeleton")
    if not joint:
        res = _under_object(op, context, objects, parent, preserve) if objects else {'CANCELLED'}
        if res == {'FINISHED'} and _mode(context) != 'BLENDER':
            select_children(context, [ob for ob in objects if ob.parent == parent])
        return res
    if same:
        from .joints import parent_joints
        results.result(op, f"Parented {parent_joints(parent, same, joint)} joint(s) to {joint}")
    done = _objects_under_joint(context, objects, parent, joint, preserve) if objects else []
    if done and not same:
        select_children(context, done)
    return {'FINISHED'} if same or done else {'CANCELLED'}


def select_children(context, children):
    """After Parent the children are the selection, like Maya (P, Edit > Parent and maya.cmds parent alike)."""
    from . import dag
    if children:
        dag.set_picked(context, list(children))


def parent_under_joint(context, objects, arm, joint, preserve=True):
    """Objects under a joint (P with the joint picked last, or the script command parent): returns the parented ones,
    which become the selection."""
    done = _objects_under_joint(context, objects, arm, joint, preserve)
    select_children(context, done)
    return done


@undo_steps.no_redo_panel      # no Adjust Last Operation (Maya has none)
class ALLSET_OT_parent(bpy.types.Operator):
    """Parent the selected objects under the last selected one, keeping them in place
    (Maya Edit > Parent, P)"""
    bl_idname = "allset.parent"
    bl_label = "Parent"
    bl_options = {'REGISTER', 'UNDO'}

    preserve_position: bpy.props.BoolProperty(
        name="Preserve Position", default=True, options={'SKIP_SAVE'},
        description="Keep the children where they are (Maya Parent Options; off = keep their local values)")
    use_saved: saved_options.flag()

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' or picked_nodes.skeleton(context) is not None

    def invoke(self, context, event):
        return saved_options.invoke(self, context, "Edit/Parent")

    def execute(self, context):
        res = saved_options.execute(self, context, "Edit/Parent")
        if res is not None:
            return res
        return parent_picked(self, context, self.preserve_position)


@undo_steps.no_redo_panel      # no Adjust Last Operation (Maya has none)
class ALLSET_OT_unparent(bpy.types.Operator):
    """Move the selected objects to the world, keeping them in place
    (Maya Edit > Unparent, Shift+P)"""
    bl_idname = "allset.unparent"
    bl_label = "Unparent"
    bl_options = {'REGISTER', 'UNDO'}

    preserve_position: bpy.props.BoolProperty(
        name="Preserve Position", default=True, options={'SKIP_SAVE'},
        description="Keep the objects where they are (Maya Unparent Options; off = keep their local values)")
    use_saved: saved_options.flag()

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' or picked_nodes.skeleton(context) is not None

    def invoke(self, context, event):
        return saved_options.invoke(self, context, "Edit/Unparent")

    def execute(self, context):
        res = saved_options.execute(self, context, "Edit/Unparent")
        if res is not None:
            return res
        if picked_nodes.skeleton(context) is not None:
            from . import joints
            return joints.ALLSET_OT_unparent_joint.execute(self, context)     # joints picked: what Shift+P does there
        from . import dag
        context.view_layer.update()
        unparent(dag.picked(context), self.preserve_position)
        return {'FINISHED'}


classes = (ALLSET_OT_parent, ALLSET_OT_unparent)
