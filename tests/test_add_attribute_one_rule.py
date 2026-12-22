"""Add Attribute on a joint is one rule, like Maya: Modify > Add Attribute (also the Channel Box's and the
Attribute Editor's Add Attribute) and the script command addAttr, on the selection or on a joint's name, all put
the attribute on the joint itself (its Channel Box channel), not on the skeleton object."""
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")


def _picked_joint():
    """joint1 > joint2 > joint3 (the script command joint), joint2 picked in Pose Mode."""
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    cmds.select(cl=True)
    for z in (0, 2, 4):
        cmds.joint(p=(0, 0, z))
    arm = bpy.context.object
    if bpy.context.mode != 'POSE':
        bpy.ops.object.mode_set(mode='POSE')
    for pb in arm.pose.bones:
        pb.select = pb.name == "joint2"
    arm.data.bones.active = arm.data.bones["joint2"]
    return arm


ENTRIES = {
    "Modify > Add Attribute": lambda: bpy.ops.allset.add_attribute(long_name="foo"),
    "script addAttr (selection)": lambda: cmds.addAttr(ln="foo", at="double", k=True),
    "script addAttr joint2": lambda: cmds.addAttr("joint2", ln="foo", at="double", k=True),
}


def test_the_attribute_goes_on_the_joint():
    got = {}
    for name, entry in ENTRIES.items():
        arm = _picked_joint()
        entry()
        pb = arm.pose.bones["joint2"]
        got[name] = ("foo" in pb.keys(), "foo" in arm.keys(),
                     [p.name for p in arm.pose.bones if "foo" in p.keys()], cb.is_keyable(pb, cb.CUSTOM_PREFIX + "foo"))
    assert set(map(repr, got.values())) == {repr((True, False, ["joint2"], True))}, got
