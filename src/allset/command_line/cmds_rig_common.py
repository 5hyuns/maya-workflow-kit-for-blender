# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared lookups of the maya.cmds rig commands: the ID property names, the channels something other than a
constraint node drives (the nodes themselves: operators/constraint_nodes.py), channel values after constraints
(``constrained_values``, ``maya_euler``) and the joint lookup (``find_joint``, ``joint_world``, ``joint_local``). Used by cmds_constraints.py, cmds_joints.py, cmds_connections.py and cmds_rig.py."""

import math
import types

import bpy
from mathutils import Matrix, Vector

from .cmds_shim import _from_bu, _from_rad, _view_layer

JOINT_RADIUS = "allset_radius"       # bone ID property: Maya joint radius (default 1)
JOINT_ORIENT = "allset_joint_orient"  # bone ID property: Maya jointOrient in radians (cmds.joint makes 0 0 0)

CHANNELS = {"parentConstraint": "tr", "pointConstraint": "t", "orientConstraint": "r", "scaleConstraint": "s",
            "aimConstraint": "r"}
CONSTRAINT_TYPES = tuple(CHANNELS)
MAIN_KEYS = tuple(c + a for c in "trs" for a in "xyz")

# Maya attribute names <-> Connection Editor leaves (ui/connection_editor.SIMPLE / COMPOUNDS)
_LONG = {"tx": "translateX", "ty": "translateY", "tz": "translateZ", "rx": "rotateX", "ry": "rotateY",
         "rz": "rotateZ", "sx": "scaleX", "sy": "scaleY", "sz": "scaleZ", "v": "visibility", "t": "translate",
         "r": "rotate", "s": "scale"}
_KEY = {"translateX": "tx", "translateY": "ty", "translateZ": "tz", "rotateX": "rx", "rotateY": "ry",
        "rotateZ": "rz", "scaleX": "sx", "scaleY": "sy", "scaleZ": "sz", "visibility": "v"}


def _cb():
    from ..ui import channel_box
    return channel_box


# --- constraint nodes (operators/constraint_nodes.py: the one node model of the menu and the commands) -------------

def _nodes():
    from ..operators import constraint_nodes
    return constraint_nodes


def _target(con):
    return getattr(con, "target", None)


def _taken_names():
    names = {o.name for o in bpy.data.objects} | set(joint_names())
    return names | {n.name for n in _nodes().all_nodes()}


def _keys_of(cons):
    """Channel keys the Blender constraints ``cons`` drive (the Channel Box's rule)."""
    return set(_cb().constrained_keys(types.SimpleNamespace(constraints=list(cons))))


def _foreign_keys(ob, node=None):
    """Channels of ``ob`` that something other than ``node`` (a constraint_nodes.Node) drives: other constraints,
    connections / drivers."""
    own = {c.name for c in node.cons} if node is not None else set()
    keys = _keys_of(c for c in ob.constraints if c.name not in own)
    cb = _cb()
    keys |= {k for k in MAIN_KEYS + ("v",) if cb.driver(ob, k) is not None}
    return keys


def _raw_frame(ob):
    """World matrix of ``ob``'s parent space (the constraint stack works after it)."""
    if ob.parent is not None and ob.parent_type == 'OBJECT':
        return ob.parent.matrix_world @ ob.matrix_parent_inverse
    return Matrix.Identity(4)


def _own_world(ob):
    """``ob``'s world matrix without its constraints."""
    return _raw_frame(ob) @ ob.matrix_basis


def _no_scale(m):
    t, q, _s = m.decompose()
    return Matrix.LocRotScale(t, q, None)


def evaluated_local(ob):
    """Maya's local matrix of ``ob`` after its constraints (without the pivot offset): what Maya's channels read."""
    return Matrix.Translation(-Vector(ob.delta_location)) @ _raw_frame(ob).inverted_safe() @ ob.matrix_world


def maya_euler(m3, order='XYZ'):
    """Maya's Euler angles of a rotation: the middle axis within +-90 degrees (Maya: aim (0 1 0) / up (1 0 0) ->
    -180 0 135, where Blender's ``to_euler`` gives -0 180 -45, the smaller angle sum)."""
    e = list(m3.to_euler(order))
    mid = "XYZ".index(order[1])
    if abs(e[mid]) > math.pi / 2 + 1e-6:
        for i in range(3):
            if i == mid:
                e[i] = math.pi - e[i]
                e[i] = e[i] - 2 * math.pi if e[i] > math.pi else e[i] + 2 * math.pi if e[i] <= -math.pi else e[i]
            else:
                e[i] = e[i] - math.pi if e[i] >= 0 else e[i] + math.pi
    return e


def _channel_values(ob, m):
    """{key: Maya value} of the local matrix ``m`` (BU)."""
    t, _q, s = m.decompose()
    order = ob.rotation_mode if ob.rotation_mode in ('XYZ', 'YZX', 'ZXY', 'XZY', 'YXZ', 'ZYX') else 'XYZ'
    e = maya_euler(m.to_3x3().normalized(), order)
    out = {}
    for i, a in enumerate("xyz"):
        out["t" + a] = _from_bu(t[i])
        out["r" + a] = _from_rad(e[i])
        out["s" + a] = s[i]
    return out


def constrained_values(ob):
    """{key: Maya channel value} for the channels of ``ob`` its constraints drive (Maya's channels hold the
    constraint's output; Blender's keep the object's own values under the constraint)."""
    keys = _keys_of(ob.constraints) & set(MAIN_KEYS)
    if not keys:
        return {}
    _view_layer()
    vals = _channel_values(ob, evaluated_local(ob))
    return {k: vals[k] for k in keys}


# --- joints --------------------------------------------------------------------------------------------------------

def _skeletons():
    return [o for o in bpy.context.scene.objects if o is not None and o.type == 'ARMATURE']


def joint_names():
    return [b.name for arm in _skeletons() for b in arm.data.bones]


def find_joint(name):
    """(armature object, bone) of the Maya joint ``name``, else None."""
    short = str(name).rsplit("|", 1)[-1]
    for arm in _skeletons():
        b = arm.data.bones.get(short)
        if b is not None:
            return arm, b
    return None


def joint_world(arm, bone):
    """Maya world matrix of a joint: its position, the pose turn (jointOrient 0: the bone's rest axis is not Maya's)."""
    pb = arm.pose.bones[bone.name]
    turn = (pb.matrix @ bone.matrix_local.inverted()).to_3x3()
    m = turn.to_4x4()
    m.translation = pb.head
    return arm.matrix_world @ m


def _joint_parent_world(arm, bone):
    if bone.parent is not None:
        return joint_world(arm, bone.parent)
    from .cmds_shim import _frame
    return _frame(arm) @ Matrix.Translation(-Vector(arm.delta_location))


def joint_local(arm, bone):
    return _joint_parent_world(arm, bone).inverted_safe() @ joint_world(arm, bone)
