# SPDX-License-Identifier: GPL-3.0-or-later
"""A Maya joint's frame on a Blender bone: the axis mapping (``JOINT_AXES``, ``MAYA_WORLD``), the Maya frame a bone
can't take (``MAYA_FRAME``: ``maya_frame``, ``set_maya_frame``, ``maya_frames``, ``fix_frames``), writing oriented
frames onto edit bones (``orient_bones``, ``set_bone_frame``), the Joint Tool's finishing orientation (``orient_new``)
the joint radius (``RADIUS``, ``set_radius``) and
the degrees of freedom (``joint_dof``, ``set_joint_dof``). Orientation math: joint_orient.py; ``joints`` re-exports these names.
"""

import bpy
from mathutils import Matrix, Vector

from . import units
from .joint_common import _InEditMode


# A Maya joint's axes in its bone's axes: X = bone Y (down the chain), Y = bone Z, Z = bone X (rig_tools.local_axis);
# the kit's FBX writer uses the same mapping (file_io export_args primary 'X' / secondary 'Z').
JOINT_AXES = Matrix(((0.0, 0.0, 1.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)))
# Maya's world axes in Blender world coordinates (Maya X -> X, Y -> Z, Z -> -Y)
MAYA_WORLD = Matrix(((1.0, 0.0, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0)))
# A Maya joint frame a bone can't take: a Blender bone always points its Y at the child, a Maya joint's X need not.
# Such joints store their Maya frame relative to the bone's joint frame (``MAYA_FRAME``, quaternion in joint axes) and
# the FBX writer turns the joint by it (fbx_rig.rewrite). Two cases:
# - Orient Joint / Joint Tool (oj xyz, any sao) leave an END joint (no child joint) lined up with the world: joint3
#   jointOrient (0, 7.31, 0) after joint1 (0, 7.01, 0) and joint2 (0, -14.32, 0);
# - Mirror Joints Behavior: the copy's frame is -(reflection x source frame) — its X points back up the chain
#   (joint4 (-180, -7.01, 0), joint5 (0, -14.32, 0) with translate X -8.06), Orientation: the source's frame.
MAYA_FRAME = "allset_maya_frame"
# A joint made by the script command joint keeps its own frame (jointOrient, radians, in the kit's Z-up world numbers):
# the axes its children's Translate reads in (``translate_frame``); same name as cmds_rig_common.JOINT_ORIENT.
SCRIPT_FRAME = "allset_joint_orient"


def joint_frame(ob, eb):
    """World rotation of a Maya joint's axes for edit bone ``eb`` (as the bone allows)."""
    return (ob.matrix_world.to_3x3().normalized() @ eb.matrix.to_3x3().normalized()) @ JOINT_AXES


def maya_frame(ob, eb):
    """The joint's Maya frame (world rotation): the bone's joint frame turned by ``MAYA_FRAME``."""
    from mathutils import Quaternion
    q = eb.get(MAYA_FRAME)
    f = joint_frame(ob, eb)
    return f @ Quaternion(q).to_matrix() if q is not None and len(q) == 4 else f


def set_maya_frame(ob, eb, frame):
    """Store ``frame`` (world rotation) as the joint's Maya frame; nothing stored when the bone has it."""
    q = (joint_frame(ob, eb).inverted() @ frame).to_quaternion()
    if q.angle < 1e-7:
        if MAYA_FRAME in eb:
            del eb[MAYA_FRAME]
    else:
        eb[MAYA_FRAME] = list(q)


def store_end_orient(ob, ebs, names):
    """After an orient: joints with a child joint take the bone's frame, end joints Maya's world-aligned one."""
    for name in names:
        eb = ebs.get(name)
        if eb is not None:
            set_maya_frame(ob, eb, joint_frame(ob, eb) if eb.children else MAYA_WORLD)


def maya_frames(ob):
    """{bone name: rotation Matrix in joint axes} of the joints whose Maya frame differs from the bone's."""
    from mathutils import Quaternion
    out = {}
    for b in ob.data.bones:
        q = b.get(MAYA_FRAME)
        if q is not None and len(q) == 4:
            out[b.name] = Quaternion(q).to_matrix()
    return out


def orient_new(ob, names, secondary="Y", world="Y", sign="+", aos=True, to_world=False):
    """Orient the new joints the way Maya's Joint Tool does on finish (Joint Tool default: orientation xyz, secondary
    axis yup, auto orient secondary on): primary X, ``secondary`` Y /
    Z toward the Maya world axis ``world`` / ``sign`` (bend normal with ``aos``), "NONE" = Maya's traditional orient (no
    secondary axis), ``to_world`` = Orient Joint to World. Also writes Maya's variable bone radius. Returns the number of
    joints oriented."""
    if secondary == "X":
        raise RuntimeError("Secondary axis must differ from the primary axis (X)")
    oj = "none" if to_world else ("xzy" if secondary == "Z" else "xyz")
    sao = None if secondary == "NONE" else world.lower() + ("up" if sign == "+" else "down")
    done = {}
    with _InEditMode(ob) as ebs:
        n = orient_bones(ob, ebs, [nm for nm in names if nm in ebs], oj, sao, aos, result=done, fresh=True)
        set_radius(ebs, [nm for nm in names if nm in ebs])
    fix_frames(ob, done)
    return n


def maya_bone_frame(bone):
    """A bone's (Bone or EditBone) Maya frame in armature space: columns Maya X, Y, Z (bone axes, turned by
    ``MAYA_FRAME``)."""
    from mathutils import Quaternion
    m = bone.matrix if isinstance(bone, bpy.types.EditBone) else bone.matrix_local
    f = m.to_3x3().normalized() @ JOINT_AXES
    q = bone.get(MAYA_FRAME)
    return f @ Quaternion(q).to_matrix() if q is not None and len(q) == 4 else f


def translate_frame(bone, ob=None):
    """The frame a child of ``bone`` (Bone or EditBone) reads its Maya Translate in, in armature space (columns
    X, Y, Z): a joint made by maya.cmds ``joint`` carries a jointOrient (the world axes, in the kit's Z-up numbers
    like every script position, turned by it: an unoriented Maya joint, so a child made at 0 5 0 reads 0 5 0); any
    other joint its Maya frame (``maya_bone_frame``)."""
    jo = bone.get(SCRIPT_FRAME)
    if jo is None or len(jo) != 3:
        return maya_bone_frame(bone)
    from mathutils import Euler, Matrix
    if ob is None:
        ob = next((o for o in bpy.data.objects if o.data == bone.id_data), None)
    world = ob.matrix_world.to_3x3().normalized().inverted() if ob is not None else Matrix.Identity(3)
    return world @ Euler([float(x) for x in jo], 'XYZ').to_matrix()


def armature_world(ob):
    """Maya's world axes in the armature's own space."""
    return ob.matrix_world.to_3x3().normalized().inverted() @ MAYA_WORLD


def joint_orient(ob, bone):
    """Maya jointOrient (radians, xyz) of ``bone`` (Bone or EditBone) of armature object ``ob``: its Maya frame in its
    parent joint's (a top joint: in Maya's world axes). The one reading the Attribute Editor and the script command
    getAttr ``.jointOrient`` share; float noise under 1e-6 reads 0."""
    frame = maya_bone_frame(bone)
    parent = maya_bone_frame(bone.parent) if bone.parent is not None else armature_world(ob)
    return tuple(0.0 if abs(v) < 1e-6 else v for v in (parent.transposed() @ frame).to_euler('XYZ'))


def _first_child(eb):
    kids = list(eb.children)
    return kids[0] if kids else None


def _rotated(ob, name):
    """Maya skips joints whose rotate isn't zero (1e-10)."""
    pb = ob.pose.bones.get(name) if ob.pose is not None else None
    return pb is not None and pb.matrix_basis.to_quaternion().angle > 1e-9


def fix_frames(ob, frames):
    """After edit mode: Blender rebuilds each bone's matrix through its parent chain in float32 (a few 1e-6 off on
    short bones); store the remainder against the intended Maya ``frames`` {name: frame} in ``MAYA_FRAME``
    of the Bone."""
    if ob.mode == 'EDIT':
        return
    for name, frame in frames.items():
        bone = ob.data.bones.get(name)
        if bone is None:
            continue
        base = bone.matrix_local.to_3x3().normalized() @ JOINT_AXES
        from .joint_edit import FRAME_TOL
        if max((base.col[i] - frame.col[i]).length for i in range(3)) < FRAME_TOL:   # not q.angle (float32)
            if MAYA_FRAME in bone:
                del bone[MAYA_FRAME]
        else:
            from .joint_edit import quat_between
            bone[MAYA_FRAME] = quat_between(base, frame)


def orient_bones(ob, ebs, names, oj="xyz", sao="yup", aos=True, skipped=None, result=None, fresh=False):
    """Write Maya orientJoint frames (operators/joint_orient.py) onto edit bones ``names``: the roll puts the bone's Z
    on Maya Y, and a frame the bone can't take (primary axis not X, an end joint) goes into ``MAYA_FRAME``. Rotated
    joints are skipped (``skipped`` gets (name, reason)). ``fresh``: ``names`` are new joints, which start lined up
    with the world like a new Maya joint. Returns the number oriented."""
    from . import joint_orient
    # Skin-bound joints are oriented too, without a warning. Maya then moves the skinned mesh (bindPreMatrix
    # kept); Blender's skin follows the new rest, so the kit's mesh stays (a kit difference).
    depth = {eb.name: len(eb.parent_recursive) for eb in ebs}
    order = sorted(names, key=lambda nm: depth.get(nm, 0))
    todo = []
    for nm in order:
        if _rotated(ob, nm):
            if skipped is not None:
                skipped.append((nm, "It has non-zero rotations."))
        else:
            todo.append(nm)
    pos = {eb.name: eb.head.copy() for eb in ebs}
    parent_of = {eb.name: (eb.parent.name if eb.parent is not None else None) for eb in ebs}
    first = {eb.name: (c.name if (c := _first_child(eb)) is not None else None) for eb in ebs}
    frames = {eb.name: maya_bone_frame(eb) for eb in ebs}
    old = {k: v.copy() for k, v in frames.items()}
    origin = ob.matrix_world.inverted() @ Vector((0.0, 0.0, 0.0))
    world = armature_world(ob)
    if fresh:
        for nm in todo:
            frames[nm] = world.copy()
    out = joint_orient.orient_frames(todo, pos, parent_of, first, frames, world, oj, sao, aos, origin)
    for nm, f in out.items():
        set_bone_frame(ebs[nm], f)
    # a skipped rotated joint keeps its jointOrient (Maya: jo / rotate unchanged), so it turns with a re-oriented parent
    for nm in order:
        par = parent_of.get(nm)
        if nm in out or par not in out:
            continue
        f = out[par] @ (old[par].transposed() @ old[nm])
        frames[nm] = out[nm] = f
        set_bone_frame(ebs[nm], f)
    # a script-made joint's own frame (``SCRIPT_FRAME``): an oriented joint now reads its children in its Maya frame
    # like a Joint Tool joint (Maya: child Translate (length, 0, 0) after the orient); a skipped one turns with its
    # parent
    for nm, f in out.items():
        if nm in todo:
            ebs[nm].pop(SCRIPT_FRAME, None)
        else:
            turn_script_frame(ob, ebs[nm], f @ old[nm].transposed())
    if result is not None:
        result.update(out)
    return sum(1 for nm in out if nm in todo)


def turn_script_frame(ob, bone, turn):
    """Turn a script-made joint's own frame (``SCRIPT_FRAME``, kept on Bone / EditBone ``bone``) by ``turn``
    (armature-space rotation), the turn its rest frame took."""
    jo = bone.get(SCRIPT_FRAME)
    if jo is None or len(jo) != 3:
        return
    from mathutils import Euler
    world = ob.matrix_world.to_3x3().normalized()
    own = world.inverted() @ Euler([float(x) for x in jo], 'XYZ').to_matrix()
    bone[SCRIPT_FRAME] = tuple((world @ turn @ own).to_euler('XYZ'))


def fit_roll(eb, frame):
    """Roll edit bone ``eb`` so Maya frame ``frame`` (armature space, columns X, Y, Z) lies on its axes the same way
    round: with the Maya axis k nearest the bone pointing down it, the bone's Z goes on Maya axis k + 1 (Maya X down
    the bone: Z on Maya Y), so every Maya axis is a bone axis in its own direction and each Rotate X / Y / Z curve
    holds the joint's Rotate value itself (``ui/cb_nodes.joint_axis_map``). With axis k pointing up the bone (a joint
    whose X points away from its child) only that axis can't: Z goes on Maya axis k + 2. The one roll rule of every
    joint made or oriented with a Maya frame."""
    y = (eb.tail - eb.head).normalized()
    dots = [y.dot(frame.col[i]) for i in range(3)]
    k = max(range(3), key=lambda i: abs(dots[i]))
    eb.align_roll(frame.col[(k + 1) % 3] if dots[k] >= 0.0 else frame.col[(k + 2) % 3])


def set_bone_frame(eb, frame):
    """Give edit bone ``eb`` the Maya frame ``frame`` (armature space): its roll (``fit_roll``), the rest into
    ``MAYA_FRAME``."""
    fit_roll(eb, frame)
    from .joint_edit import _set_local_frame
    _set_local_frame(eb, frame)


def set_radius(ebs, names, unit=None):
    """Maya Joint Tool variable bone radius (``allset_radius``, Maya units): from the distance to the first child,
    an end joint copies its parent's."""
    from . import joint_orient
    k = unit or units.maya_unit(bpy.context.scene)
    for nm in names:
        eb = ebs.get(nm)
        if eb is None:
            continue
        child = _first_child(eb)
        if child is not None:
            eb[RADIUS] = joint_orient.radius((child.head - eb.head).length / k)
        elif eb.parent is not None and RADIUS in eb.parent:
            eb[RADIUS] = eb.parent[RADIUS]
        else:
            eb[RADIUS] = 0.5


RADIUS = "allset_radius"


def _maya_axes(bone):
    """Maya joint axes in the bone's own coordinates (JOINT_AXES turned by ``MAYA_FRAME``)."""
    from mathutils import Quaternion
    q = bone.get(MAYA_FRAME)
    return JOINT_AXES @ Quaternion(q).to_matrix() if q is not None and len(q) == 4 else JOINT_AXES.copy()


def _dof_bone_axes(bone):
    """{Maya joint axis 'x' / 'y' / 'z': the bone axis (0, 1, 2) it lies along} (``_maya_axes``)."""
    from itertools import permutations
    m = _maya_axes(bone)
    best = max(permutations(range(3)), key=lambda p: sum(abs(m[p[i]][i]) for i in range(3)))
    return dict(zip("xyz", best))


def joint_dof(arm, bone):
    """Maya's degrees of freedom (``jointType``) of joint ``bone`` of skeleton ``arm``: the Maya axes the joint
    turns about in IK, in x, y, z order ('xyz' = free, '' = none). Blender keeps them as the pose bone's IK locks
    (the IK solver skips a locked axis). The one reading of the script commands ``joint -q -dof`` and getAttr
    ``.jointType``."""
    pb = arm.pose.bones[bone.name]
    axes = _dof_bone_axes(bone)
    return "".join(a for a in "xyz" if not getattr(pb, "lock_ik_" + "xyz"[axes[a]]))


def set_joint_dof(arm, bone, dof):
    """Set joint ``bone``'s degrees of freedom to the Maya axes in ``dof`` ('xz' = no Y turn in IK, '' = none):
    the one writer of the script command ``joint -dof``."""
    dof = str(dof).lower()
    bad = [c for c in dof if c not in "xyz"]
    if bad:
        raise ValueError(f"joint: invalid degree of freedom '{dof}' (use x, y and z)")
    pb = arm.pose.bones[bone.name]
    for a, r in _dof_bone_axes(bone).items():
        setattr(pb, "lock_ik_" + "xyz"[r], a not in dof)
