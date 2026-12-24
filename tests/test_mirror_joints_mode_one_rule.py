"""Skeleton > Mirror Joints gives the same copies whatever mode the skeleton is in. In Maya the copies keep each
source joint's Rotate values and Rotate Order with either Mirror Function; the kit's run from Edit mode (Tab, or the
Move tool on joints) made Quaternion copies with Rotate 0 0 0 instead, because the copies' pose bones don't exist until
Edit mode ends. One owner (``joints.mirror``, which hands the rotate copy to ``joint_common.after_rest_edit``) gives
the copies their rotate now out of Edit mode, or when the Edit-mode session ends in it; the skeleton stays in the mode
it was run from.

Checked on a Joint Tool chain whose four joints have four different orders and a pose: Mirror Joints on joint1 from
Pose and Edit mode, Behavior and Orientation, read back by the copies' names, Rotate Order and Rotate."""
import math
from importlib import import_module

import bpy

import kit
import test_joint_rest_edit_order_one_rule as rest

cb_nodes = import_module(kit.MODULE + ".ui.cb_nodes")
joint_edit = import_module(kit.MODULE + ".operators.joint_edit")
joints = import_module(kit.MODULE + ".operators.joints")

FUNCTIONS = ("BEHAVIOR", "ORIENTATION")


def _rotate(pb):
    return [round(math.degrees(x), 3) + 0.0 for x in cb_nodes.joint_rotate(pb)]


def _mirror(arm, mode, function):
    """Mirror joint1's hierarchy across YZ from ``mode``; returns the mode the run left the skeleton in."""
    rest._pick(arm, ["joint1"])
    with rest.ro._window():
        if mode == 'EDIT':
            bpy.ops.object.mode_set(mode='EDIT')
            joint_edit.process(bpy.context)                 # the Edit-mode watch sees the session start
            for eb in arm.data.edit_bones:
                eb.select = eb.select_head = eb.select_tail = eb.name == "joint1"
            arm.data.edit_bones.active = arm.data.edit_bones["joint1"]
        assert bpy.ops.allset.mirror_joints('EXEC_DEFAULT', plane='YZ', function=function) == {'FINISHED'}
        left_in = arm.mode
        if arm.mode != 'POSE':
            bpy.ops.object.mode_set(mode='POSE')
        joint_edit._tick()                                  # the watch's tick after Edit mode ends
    return left_in


def _copies(arm, before):
    """{copy name: (Maya order, Rotate in degrees, rotation mode)} for the joints the run added."""
    return {pb.name: (cb_nodes.rotate_order(pb), _rotate(pb), pb.rotation_mode)
            for pb in arm.pose.bones if pb.name not in before}


def _run(mode, function):
    arm = rest._chain(True)
    before = {pb.name for pb in arm.pose.bones}
    left_in = _mirror(arm, mode, function)
    return left_in, _copies(arm, before)


def test_mirror_joints_copies_are_the_same_in_every_mode():
    """Pose and Edit mode give the same copies: names, Maya Rotate Order and Rotate."""
    bad = []
    for function in FUNCTIONS:
        _left, want = _run('POSE', function)
        assert len(want) == 4, want
        for mode in ('EDIT',):
            _left, got = _run(mode, function)
            if sorted(got) != sorted(want):
                bad.append((function, mode, "names", sorted(want), sorted(got)))
                continue
            for name, (order, r, _m) in want.items():
                g_order, g_r, g_mode = got[name]
                if g_order != order or any(abs(a - b) > 1e-3 for a, b in zip(g_r, r)):
                    bad.append((function, mode, name, (order, r), (g_order, g_r, g_mode)))
    for b in bad:
        print("BAD", b)
    assert not bad, bad[:6]


def test_mirror_joints_copies_keep_the_source_rotate():
    """Like Maya, each copy reads its source's Rotate Order and Rotate values (either Mirror Function), also from
    Edit mode."""
    bad = []
    for function in FUNCTIONS:
        for mode in ('POSE', 'EDIT'):
            _left, got = _run(mode, function)
            src = dict(zip(sorted(rest.ORDER), sorted(got, key=lambda n: int(n[5:]))))
            for s, c in src.items():
                order, r, rmode = got[c]
                if order != rest.ORDER[s] or any(abs(a - b) > 1e-3 for a, b in zip(r, rest.POSE)):
                    bad.append((function, mode, s, c, (rest.ORDER[s], list(rest.POSE)), (order, r, rmode)))
    for b in bad:
        print("BAD", b)
    assert not bad, bad[:6]


def test_mirror_joints_leaves_the_mode_it_ran_in():
    """A run from Edit mode leaves the skeleton in Edit mode (the copies get their rotate when the session ends); a
    run from Pose mode stays in Pose mode."""
    for mode in ('POSE', 'EDIT'):
        left_in, _got = _run(mode, "BEHAVIOR")
        assert left_in == mode, (mode, left_in)
    rest.jr._clean()
