"""Edit > Duplicate on joints follows one rule from every entry, like Maya: Ctrl+D, the menu item and the script
command duplicate (by joint name, or with no name while joints are picked) copy the joint with the joints below it
under the same parent, with the next free joint numbers, and leave the copies picked; the script command returns the
top copy first, then the joints below it."""
from importlib import import_module

import bpy
from mathutils import Vector

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
joints = import_module(kit.MODULE + ".operators.joints")
js = import_module(kit.MODULE + ".operators.joint_selection")
cb = import_module(kit.MODULE + ".ui.channel_box")


def _object_mode():
    if bpy.context.active_object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')


def _chain():
    """joint1 (0, 0, 0) > joint2 (0, 0, 2) > joint3 (1, 0, 4); Object Mode, nothing selected."""
    _object_mode()
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for a in list(bpy.data.armatures):
        bpy.data.armatures.remove(a)
    arm = joints.new_skeleton(bpy.context)
    made, parent = [], None
    for p in ((0, 0, 0), (0, 0, 2), (1, 0, 4)):
        parent = joints.add_joint(arm, Vector(p), parent, length=0.5)
        made.append(parent)
    joints.finish(bpy.context, arm, made)
    _object_mode()
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    assert made == ["joint1", "joint2", "joint3"], made
    return arm


def _pose_pick(arm, *names):
    _object_mode()
    js.clear(bpy.context)
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='POSE')
    for pb in arm.pose.bones:
        cb.set_bone_selected(pb, pb.name in names)
    arm.data.bones.active = arm.data.bones[names[-1]]


def _result(arm):
    """Skeletons in the scene, the joints with their parents and head positions, the picked joints."""
    skeletons = sorted(o.name for o in bpy.data.objects if o.type == 'ARMATURE')
    bones = {b.name: (b.parent.name if b.parent else None, tuple(round(c, 4) for c in b.head_local))
             for b in arm.data.bones}
    picked = sorted(pb.name for pb in arm.pose.bones if cb.bone_selected(pb))
    return skeletons, bones, picked


def _ctrl_d(arm):
    _pose_pick(arm, "joint2")
    assert bpy.ops.allset.duplicate() == {'FINISHED'}


def _menu(arm):
    _pose_pick(arm, "joint2")
    assert bpy.ops.allset.menu_item(item="Edit/Duplicate") == {'FINISHED'}


def _script_by_name(_arm):
    assert cmds.duplicate("joint2") == ["joint4", "joint5"]


def _script_picked(arm):
    _pose_pick(arm, "joint2")
    assert cmds.duplicate() == ["joint4", "joint5"]


def test_every_duplicate_entry_copies_the_same_joints():
    got = {}
    for entry in (_ctrl_d, _menu, _script_by_name, _script_picked):
        arm = _chain()
        entry(arm)
        got[entry.__name__] = _result(arm)
    first = got["_ctrl_d"]
    skeletons, bones, picked = first
    assert len(skeletons) == 1, skeletons
    assert bones["joint4"][0] == "joint1" and bones["joint5"][0] == "joint4", bones
    assert bones["joint4"][1] == bones["joint2"][1] and bones["joint5"][1] == bones["joint3"][1], bones
    assert picked == ["joint4"], picked
    for name, res in got.items():
        assert res == first, (name, res, first)


def test_script_duplicate_returns_roots_only_with_rr():
    arm = _chain()
    assert cmds.duplicate("joint2", rr=True) == ["joint4"]
    assert arm.data.bones["joint5"].parent.name == "joint4"


def test_script_duplicate_of_objects_is_unchanged():
    _object_mode()
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    name = cmds.polyCube()[0]
    out = cmds.duplicate(name)
    assert out == ["pCube2"], out
    assert sorted(cmds.ls(sl=True)) == ["pCube2"], cmds.ls(sl=True)
