"""A joint's Translate reads the same in the Channel Box (Pose and Edit mode), the Attribute Editor and maya.cmds,
like Maya: a root joint's position; a child joint's offset in its parent's frame (cb_nodes.joint_translate)."""
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")


def _chain():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    cmds.select(clear=True)
    cmds.joint(p=(1, 2, 3))
    cmds.joint(p=(1, 5, 3))
    cmds.joint(p=(1, 8, 5))
    arm = bpy.context.object
    assert arm is not None and arm.type == 'ARMATURE', arm
    if bpy.context.mode != 'POSE':
        bpy.ops.object.mode_set(mode='POSE')
    return arm


def _cb_translate(pb):
    return [round(cb.get_value(pb, k), 4) for k in ("tx", "ty", "tz")]


def _cmds_translate(name):
    return [round(v, 4) for v in cmds.getAttr(name + ".translate")[0]]


def test_root_and_child_translate_agree_everywhere():
    arm = _chain()
    names = [pb.name for pb in arm.pose.bones]
    for pb in arm.pose.bones:
        assert _cb_translate(pb) == _cmds_translate(pb.name), (pb.name, _cb_translate(pb), _cmds_translate(pb.name))
    root, child = arm.pose.bones[names[0]], arm.pose.bones[names[1]]
    assert _cb_translate(root) == [1.0, 2.0, 3.0], _cb_translate(root)
    assert sorted(abs(v) for v in _cb_translate(child)) == [0.0, 0.0, 3.0], _cb_translate(child)


def test_typing_a_child_translate_moves_it_and_reads_back():
    arm = _chain()
    child = arm.pose.bones[1]
    t = _cb_translate(child)
    i = max(range(3), key=lambda k: abs(t[k]))
    want = list(t)
    want[i] = t[i] * 2
    cb.set_value(child, ("tx", "ty", "tz")[i], want[i])
    assert _cb_translate(child) == [round(v, 4) for v in want], (_cb_translate(child), want)
    assert _cmds_translate(child.name) == _cb_translate(child)


def test_edit_mode_reads_the_same():
    arm = _chain()
    pose = {pb.name: _cb_translate(pb) for pb in arm.pose.bones}
    joint_edit = import_module(kit.MODULE + ".operators.joint_edit")
    bpy.ops.object.mode_set(mode='EDIT')
    try:
        for eb in arm.data.edit_bones:
            got = [round(v, 4) for v in joint_edit.joint_translate(eb, arm)]
            assert got == pose[eb.name], (eb.name, got, pose[eb.name])
    finally:
        bpy.ops.object.mode_set(mode='POSE')
