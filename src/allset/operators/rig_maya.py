# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya Skeleton / Skin / Deform commands with Maya's results.

Reroot, Preferred Angle, IK Spline Handle; Hammer, Add / Remove
Influence, Remove Unused Influences; Cluster, Soft Mod (Nonlinear lives in ``menu_items``). A Maya joint is a
bone head (or a chain end's tail), skin = Armature modifier + vertex groups
named after the joints.

Code: ik_spline_handle (Create IK Spline Handle), skin_influences (Edit Influences, Hammer Skin Weights),
cluster_soft_mod (Cluster, Soft Modification); this module keeps Reroot Skeleton, Set / Assume Preferred Angle, the
classes tuple and re-exports.
"""

import math

import bpy
from bpy.props import BoolProperty
from mathutils import Matrix, Vector

from .. import results
from .joints import _InEditMode
from .ik_spline_handle import (SPLINE_RESOLUTION, SPLINE_SAMPLES, SPLINE_STATUS,  # noqa: F401
                               ALLSET_OT_ik_spline_handle, create_spline_ik, fit_cubic, fit_spans)
from .skin_influences import (DROPOFF_PROP, MAX_INFLUENCES, MAX_INFLUENCES_PROP,  # noqa: F401
                              ALLSET_OT_add_influence, ALLSET_OT_hammer_weights, ALLSET_OT_smooth_skin_weights,
                              ALLSET_OT_remove_influence,
                              ALLSET_OT_remove_unused_influences, _influence_groups, _joint_segments, add_influence,
                              hammer, maya_add_weights, normalize, remove_influence, unused_influences)
from .cluster_soft_mod import (SOFT_MOD_RADIUS, ALLSET_OT_cluster, ALLSET_OT_soft_mod,  # noqa: F401
                               _point_selection, control_points, cosine_falloff)

PREFERRED_PROP = "allset_preferred_angle"
PREFERRED_NOTE = ("Preferred angle stored: RP handles on 3+ bones start their solve from it like Maya; "
                  "2-bone chains bend from the rest pose (Blender's IK).")


def _cb():
    from ..ui import channel_box
    return channel_box


def _selected_bones(arm):
    cb = _cb()
    return [pb for pb in arm.pose.bones if cb.bone_selected(pb)]


def _armature(context):
    ob = context.active_object
    return ob if ob is not None and ob.type == 'ARMATURE' else None


# --- Reroot Skeleton ---------------------------------------------------------------------------

def reroot(arm, name):
    """Maya Skeleton > Reroot Skeleton: make joint (bone) ``name`` the root of its skeleton. Only the hierarchy turns
    over: the joints on the way to the old root become children of the joint that was below them (other children stay
    with their joint). Like Maya, every joint keeps its world position and pose, its Rotate values and Rotate Order;
    the difference goes into the joints' rest (jointOrient and Translate), and no joint's axes are re-aimed along the
    reversed bones (a bone keeps its direction: the reversed joints' X runs away from their new child). Bone names
    stay. Returns False if ``name`` is already a root."""
    from . import joint_frames
    with _InEditMode(arm) as ebs:
        b = ebs[name]
        path, p = [], b.parent
        while p is not None:
            path.append(p)
            p = p.parent
        if not path:
            return False
        rest = {eb.name: eb.matrix.copy() for eb in ebs}
        frames = {eb.name: joint_frames.maya_bone_frame(eb) for eb in ebs}
        parent = {eb.name: (eb.parent.name if eb.parent is not None else None) for eb in ebs}
        basis = {pb.name: pb.matrix_basis.copy() for pb in arm.pose.bones if pb.name in rest}
        ident = Matrix.Identity(4)

        posed = {}

        def pose_of(nm):            # the joint's own posed matrix (its basis down the old hierarchy, no constraints)
            if nm not in posed:
                par = parent[nm]
                base = rest[nm] if par is None else pose_of(par) @ rest[par].inverted_safe() @ rest[nm]
                posed[nm] = base @ basis.get(nm, ident)
            return posed[nm]

        for nm in rest:
            pose_of(nm)
        # turn the path over: joint3 -> joint2 -> joint1 (each path joint under the one that was its child)
        new_parent = dict(parent)
        new_parent[name] = None
        below = name
        for eb in path:
            new_parent[eb.name] = below
            below = eb.name
        # new rest, parents first: the same posed matrix with the same basis under the new parent
        new_rest = {}

        def rest_of(nm):
            if nm not in new_rest:
                par = new_parent[nm]
                inv = basis.get(nm, ident).inverted_safe()
                if par is None:
                    new_rest[nm] = posed[nm] @ inv
                else:
                    new_rest[nm] = rest_of(par) @ posed[par].inverted_safe() @ posed[nm] @ inv
            return new_rest[nm]

        for nm in rest:
            rest_of(nm)
        moved = [nm for nm in rest
                 if max(abs(new_rest[nm][i][j] - rest[nm][i][j]) for i in range(3) for j in range(4)) > 1e-6]
        loose = {name, *(eb.name for eb in path)} | set(moved)
        for eb in ebs:
            if eb.name in loose or (eb.parent is not None and eb.parent.name in loose):
                eb.use_connect = False
        for eb in [b, *path]:
            eb.parent = None
        for eb in path:
            eb.parent = ebs[new_parent[eb.name]]
        for nm in moved:
            ebs[nm].matrix = new_rest[nm]
        out = {}
        for nm in moved:
            turn = new_rest[nm].to_3x3().normalized() @ rest[nm].to_3x3().normalized().inverted()
            out[nm] = turn @ frames[nm]
            joint_frames.turn_script_frame(arm, ebs[nm], turn)     # a script-made joint's own frame turns too
    joint_frames.fix_frames(arm, out)
    return True


class ALLSET_OT_reroot_skeleton(bpy.types.Operator):
    """Make the selected joint the root of its skeleton (Maya Skeleton > Reroot Skeleton)"""
    bl_idname = "allset.reroot_skeleton"
    bl_label = "Reroot Skeleton"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return _armature(context) is not None

    def execute(self, context):
        arm = _armature(context)
        act = arm.data.bones.active
        if act is None:
            self.report({'WARNING'}, "Select a joint")
            return {'CANCELLED'}
        if not reroot(arm, act.name):
            results.result(self, f"{act.name} is already a root")
        return {'FINISHED'}


# --- Set / Assume Preferred Angle -----------------------------------------------------------------

def _euler(pb):
    if pb.rotation_mode == 'QUATERNION':
        return pb.rotation_quaternion.to_euler()
    if pb.rotation_mode == 'AXIS_ANGLE':
        w, x, y, z = pb.rotation_axis_angle
        return Matrix.Rotation(w, 3, Vector((x, y, z))).to_euler()
    return pb.rotation_euler.copy()


def _set_euler(pb, e):
    if pb.rotation_mode == 'QUATERNION':
        pb.rotation_quaternion = e.to_quaternion()
    elif pb.rotation_mode == 'AXIS_ANGLE':
        axis, angle = e.to_quaternion().to_axis_angle()
        pb.rotation_axis_angle = (angle, *axis)
    else:
        pb.rotation_euler = e


def _with_children(bones):
    out = []
    for pb in bones:
        for b in (pb, *pb.children_recursive):
            if b not in out:
                out.append(b)
    return out


def set_preferred(bones, hierarchy=True):
    """Maya ``cmds.joint(edit=True, setPreferredAngles=True, children=True)``: preferredAngle = the current rotation, on
    the joints and their children (option window Options: Selected joint = ``hierarchy`` False, no ``children``)."""
    for pb in (_with_children(bones) if hierarchy else bones):
        pb[PREFERRED_PROP] = [math.degrees(a) for a in _euler(pb)]


def assume_preferred(bones, hierarchy=True):
    """Maya ``cmds.joint(edit=True, assumePreferredAngles=True, children=True)``: rotation = preferredAngle (joints
    without one keep their rotation)."""
    from mathutils import Euler
    for pb in (_with_children(bones) if hierarchy else bones):
        if PREFERRED_PROP in pb:
            d = pb[PREFERRED_PROP]
            _set_euler(pb, Euler([math.radians(a) for a in d], _euler(pb).order))


class _PoseBones:
    @classmethod
    def poll(cls, context):
        return _cb().pose_armature(context) is not None

    def bones(self, context):
        arm = _cb().pose_armature(context)
        bones = _selected_bones(arm) if arm else []
        if not bones and arm is not None:
            bones = [pb for pb in arm.pose.bones if pb.parent is None]   # Maya: the skeleton when no joint picked
        return bones


class ALLSET_OT_set_preferred_angle(_PoseBones, bpy.types.Operator):
    """Remember the selected joints' current rotation as their preferred angle (Maya Skeleton > Set Preferred
    Angle)"""
    bl_idname = "allset.set_preferred_angle"
    bl_label = "Set Preferred Angle"
    bl_options = {'REGISTER', 'UNDO'}

    hierarchy: BoolProperty(name="Hierarchy", default=True, options={'SKIP_SAVE', 'HIDDEN'})    # default like Maya

    def execute(self, context):
        set_preferred(self.bones(context), self.hierarchy)
        results.result(self, PREFERRED_NOTE)
        return {'FINISHED'}


class ALLSET_OT_assume_preferred_angle(_PoseBones, bpy.types.Operator):
    """Turn the selected joints back to their preferred angle (Maya Skeleton > Assume Preferred Angle)"""
    bl_idname = "allset.assume_preferred_angle"
    bl_label = "Assume Preferred Angle"
    bl_options = {'REGISTER', 'UNDO'}

    hierarchy: BoolProperty(name="Hierarchy", default=True, options={'SKIP_SAVE', 'HIDDEN'})

    def execute(self, context):
        assume_preferred(self.bones(context), self.hierarchy)
        return {'FINISHED'}


classes = (ALLSET_OT_reroot_skeleton, ALLSET_OT_set_preferred_angle, ALLSET_OT_assume_preferred_angle,
           ALLSET_OT_ik_spline_handle, ALLSET_OT_add_influence, ALLSET_OT_remove_influence,
           ALLSET_OT_remove_unused_influences, ALLSET_OT_hammer_weights, ALLSET_OT_smooth_skin_weights,
           ALLSET_OT_cluster, ALLSET_OT_soft_mod)
