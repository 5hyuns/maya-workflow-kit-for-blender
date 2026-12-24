"""A joint keeps its Rotate Order when an edit changes its rest axes. In Maya, rotateOrder is the joint's own
attribute: Orient Joint (any primary / secondary axis, Orient Joint to World), Mirror Joints, Insert / Remove /
Disconnect / Connect Joint, Reroot Skeleton, the script command joint adding a child, a move or a roll in Edit mode
all leave it as it was, and the Rotate values stay too. The kit keeps the order as the bone's Euler mode through the
joint's axes (``cb_nodes.euler_mode``), so an edit that puts the joint's axes on other bone axes would change the order
read back and the order the joint turns in. One owner (``joint_common.begin_rest_edit`` before the edit,
``end_rest_edit`` after it) gives each joint its order and Rotate values back; ``_InEditMode`` and every entry that
switches modes itself go through it, and the Edit-mode watch (joint_edit) does it for the user's own Edit-mode session.

Checked on a Joint Tool chain whose four joints have four different orders: after each edit every joint there before
reads its order (getAttr .rotateOrder), typed Rotate 10 20 30 turns it in that order about its own axes, and (posed
joints, every edit but Orient Joint, which skips rotated joints like Maya) its Rotate values are the ones it had."""
import json
import math
from importlib import import_module

import bpy
from mathutils import Euler, Vector

import kit
import test_joint_rotate_order_one_rule as ro
import test_joint_rotate_scale_one_rule as jr

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
cb_nodes = import_module(kit.MODULE + ".ui.cb_nodes")
joint_edit = import_module(kit.MODULE + ".operators.joint_edit")
skeleton_menu = import_module(kit.MODULE + ".operators.skeleton_menu")
units = import_module(kit.MODULE + ".operators.units")

ORDERS = ro.ORDERS
POINTS = ((0, 0, 0), (2, 0, 0), (4, 0, 0), (6, 0, 0))
ORDER = {"joint1": 'YZX', "joint2": 'ZXY', "joint3": 'XZY', "joint4": 'ZYX'}
POSE = (5.0, -12.0, 20.0)
R = (10.0, 20.0, 30.0)
TOL = 1e-4


def _chain(posed):
    """A Joint Tool chain along X in Pose Mode, each joint with its own rotate order (``ORDER``), Rotate ``POSE``
    when ``posed``."""
    jr._clean()
    k = units.maya_unit(bpy.context.scene)
    with ro._window():
        assert bpy.ops.allset.joint_tool(points=json.dumps([[c * k for c in p] for p in POINTS])) == {'FINISHED'}
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    if arm.mode != 'POSE':
        bpy.ops.object.mode_set(mode='POSE')
    for name, order in ORDER.items():
        cmds.setAttr(name + ".rotateOrder", ORDERS.index(order))
        if posed:
            for a, v in zip("XYZ", POSE):
                cmds.setAttr(f"{name}.rotate{a}", v)
    return arm


def _pick(arm, names):
    """Pick ``names`` in Pose Mode, the last one active (the Maya selection the Skeleton menu reads)."""
    for pb in arm.pose.bones:
        cb.set_bone_selected(pb, pb.name in names)
    arm.data.bones.active = arm.data.bones[names[-1]]


def _op(idname, **props):
    def run(arm, names):
        _pick(arm, names)
        mod, name = idname.split(".")
        with ro._window():
            assert getattr(getattr(bpy.ops, mod), name)('EXEC_DEFAULT', **props) == {'FINISHED'}, idname
    return run


def _insert(arm, _names):
    """Skeleton > Insert Joint Tool on joint2, dragged up off the chain: the tool's own Edit-mode switch and finish."""
    arm.data.bones.active = arm.data.bones["joint2"]
    skeleton_menu.joints.begin_rest_edit(arm)               # what the tool's press does before entering Edit mode
    bpy.ops.object.mode_set(mode='EDIT')
    new, frames = skeleton_menu.insert_joint(arm, "joint2")
    k = units.maya_unit(bpy.context.scene)
    skeleton_menu.place_inserted(arm, new, arm.data.edit_bones["joint2"].head + Vector((1.0 * k, 0.0, 3.0 * k)),
                                 frames)
    bpy.ops.object.mode_set(mode='POSE')
    skeleton_menu._done(arm, frames)
    skeleton_menu.joints.end_rest_edit(arm)                 # what the tool's finish does after leaving Edit mode


def _connect(arm, _names):
    _op("allset.disconnect_joint")(arm, ["joint3"])
    _op("allset.connect_joint", mode='PARENT')(arm, ["joint3", "joint1"])


def _script_child(arm, _names):
    _pick(arm, ["joint4"])
    cmds.joint(p=(6, 0, 4))


def _user_edit(change):
    """The user's own Edit-mode session (Tab): the watch sees Edit mode, ``change`` edits the bones, Tab back."""
    def run(arm, _names):
        bpy.ops.object.mode_set(mode='EDIT')
        joint_edit.process(bpy.context)
        change(arm.data.edit_bones)
        joint_edit.process(bpy.context)                     # a move keeps the Maya frames (W in Edit mode)
        bpy.ops.object.mode_set(mode='POSE')
        joint_edit._tick()                                  # the watch's tick after Edit mode ends
    return run


def _move(ebs):
    k = units.maya_unit(bpy.context.scene)
    eb = ebs["joint3"]
    eb.head = eb.head + Vector((0.0, 0.0, 3.0 * k))       # its parent's tail follows (connected)
    for c in eb.children:
        c.use_connect = False
    eb.tail = eb.tail + Vector((0.0, 0.0, 3.0 * k))


def _roll(ebs):
    ebs["joint2"].roll += 0.7


# entry -> (edit(arm, picked), picked joints, Maya keeps the posed Rotate values (False: Orient skips posed joints))
EDITS = {
    "Orient Joint xyz": (_op("allset.orient_joint", primary='X', secondary='Y', world='Z+'), ["joint1"], False),
    "Orient Joint xzy": (_op("allset.orient_joint", primary='X', secondary='Z', world='Y+'), ["joint1"], False),
    "Orient Joint yzx": (_op("allset.orient_joint", primary='Y', secondary='Z', world='Z+'), ["joint1"], False),
    "Orient Joint zxy, no world axis": (_op("allset.orient_joint", primary='Z', secondary='X', world='NONE'),
                                        ["joint1"], False),
    "Orient Joint to World": (_op("allset.orient_joint", to_world=True), ["joint1"], False),
    "Mirror Joints": (_op("allset.mirror_joints", plane='XZ'), ["joint1"], True),
    "Insert Joint Tool": (_insert, ["joint2"], True),
    "Remove Joint": (_op("allset.remove_joint"), ["joint3"], True),
    "Disconnect Joint": (_op("allset.disconnect_joint"), ["joint3"], True),
    "Connect Joint": (_connect, ["joint3", "joint1"], True),
    "Reroot Skeleton": (_op("allset.reroot_skeleton"), ["joint3"], True),
    "script joint adds a child": (_script_child, ["joint4"], True),
    "Edit mode move": (_user_edit(_move), [], True),
    "Edit mode roll": (_user_edit(_roll), [], True),
}


def _rotate(pb):
    return [round(math.degrees(x), 3) + 0.0 for x in cb_nodes.joint_rotate(pb)]


def _turn_error(pb, order):
    """How far typed Rotate ``R`` is from turning ``pb`` in ``order`` about its own Maya axes (its bone-space turn
    against Maya's composition, Euler about the joint's axes)."""
    cb.apply_entry("rx", str(R[0]), nodes=[pb])
    cb.apply_entry("ry", str(R[1]), nodes=[pb])
    cb.apply_entry("rz", str(R[2]), nodes=[pb])
    a = cb_nodes.joint_axes(pb)
    want = a @ Euler([math.radians(x) for x in R], order).to_matrix() @ a.transposed()
    got = pb.matrix_basis.to_3x3()
    return max(abs(want[i][j] - got[i][j]) for i in range(3) for j in range(3))


def test_rest_edits_keep_the_rotate_order():
    """Every edit of a joint's rest: each joint there before reads its order and turns in it; posed joints keep
    their Rotate values (Orient Joint runs on unposed joints, the ones it orients)."""
    bad = []
    for entry, (edit, names, posed) in EDITS.items():
        arm = _chain(posed)
        edit(arm, names)
        if arm.mode != 'POSE':
            bpy.ops.object.mode_set(mode='POSE')
        for name, order in ORDER.items():
            pb = arm.pose.bones.get(name)
            if pb is None:
                continue                                    # Remove Joint took it
            got = ORDERS[cmds.getAttr(name + ".rotateOrder")]
            if got != order:
                bad.append((entry, name, "order", order, got, pb.rotation_mode))
            if posed and _rotate(pb) != list(POSE):
                bad.append((entry, name, "rotate", list(POSE), _rotate(pb)))
        for name, order in ORDER.items():
            pb = arm.pose.bones.get(name)
            if pb is not None and pb.rotation_mode in ORDERS:
                err = _turn_error(pb, order)
                if err > TOL:
                    bad.append((entry, name, "turn", order, round(err, 4)))
    for b in bad:
        print("BAD", b)
    assert not bad, bad[:8]


def test_some_edits_move_the_axes_onto_other_bone_axes():
    """The check above is not empty: Orient Joint with primary axis Y and a move in Edit mode
    put a joint's axes on other bone axes, where the bone mode is re-mapped."""
    moved = {}
    for entry in ("Orient Joint yzx", "Edit mode move"):
        edit, names, posed = EDITS[entry]
        arm = _chain(posed)
        before = {pb.name: cb_nodes.joint_axis_map(pb)[0] for pb in arm.pose.bones}
        edit(arm, names)
        moved[entry] = [pb.name for pb in arm.pose.bones
                        if pb.name in before and cb_nodes.joint_axis_map(pb)[0] != before[pb.name]]
    print("re-mapped:", moved)
    assert all(moved.values()), moved
