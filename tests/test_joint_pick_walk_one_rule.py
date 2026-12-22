"""Pick walk on joints, like Maya, from every key (Pose Mode, and Object Mode for the skeleton):
- Ctrl+Page Up / Ctrl+Page Down (walk in / out) clear the selection on any joint, like on objects; pressed with
  nothing selected, either picks the root joint (joint1);
- arrows on joint1 > joint2 > joint3: Up = parent, Down = child, Left / Right = the siblings (none: stay); with a
  second child jointB under joint1, Left / Right from joint2 go to jointB.
Walk in / out goes through ``pickwalk.walk`` (objects) and ``joint_pick_walk.walk_bone`` (joints)."""
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")


def _skeleton(branch=False):
    """joint1 > joint2 > joint3 (y 0 / 2 / 4); ``branch``: jointB under joint1 too. Returns the armature."""
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    cmds.select(cl=True)
    names = [cmds.joint(p=(0, y, 0)) for y in (0, 2, 4)]
    assert names == ["joint1", "joint2", "joint3"], names
    if branch:
        cmds.select("joint1")
        BRANCH[0] = cmds.joint(p=(2, 2, 0))
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    assert "joint1" in arm.data.bones
    if branch:
        assert arm.data.bones[BRANCH[0]].parent.name == "joint1"
    return arm


BRANCH = ["jointB"]          # the name the second child of joint1 got


def _pose_pick(arm, names):
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for o in bpy.context.view_layer.objects:
        o.select_set(o is arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='POSE')
    for pb in arm.pose.bones:
        pb.select = pb.name in names
    if names:
        arm.data.bones.active = arm.data.bones[names[-1]]


def _picked_bones(arm):
    return sorted(pb.name for pb in arm.pose.bones if pb.select)


def _key(km_name, key, ctrl=False):
    km = kit.maya_kc().keymaps[km_name]
    for k in km.keymap_items:
        if (k.active and k.type == key and k.value in ('PRESS', 'CLICK') and bool(k.ctrl) == ctrl
                and not k.shift and not k.alt and not k.oskey):
            props = {p: getattr(k.properties, p) for p in ("direction",)}
            group, name = k.idname.split(".")
            return getattr(getattr(bpy.ops, group), name)('EXEC_DEFAULT', **props)
    raise AssertionError(f"no {km_name} key {key} ctrl={ctrl}")


def test_walk_in_out_on_joints_clears_then_picks_the_root():
    bad = []
    for key in ('PAGE_UP', 'PAGE_DOWN'):
        for start in ("joint1", "joint2", "joint3"):
            arm = _skeleton()
            _pose_pick(arm, [start])
            _key("Pose", key, ctrl=True)
            first = _picked_bones(arm)
            _key("Pose", key, ctrl=True)
            second = _picked_bones(arm)
            if (first, second) != ([], ["joint1"]):
                bad.append(("Pose", key, start, first, second))
            if arm.data.bones.active is None or arm.data.bones.active.name != "joint1":
                bad.append(("Pose active", key, start, arm.data.bones.active))
    assert not bad, bad


def test_walk_in_out_on_the_skeleton_in_object_mode():
    bad = []
    for key in ('PAGE_UP', 'PAGE_DOWN'):
        arm = _skeleton()
        for o in bpy.context.view_layer.objects:
            o.select_set(o is arm)
        bpy.context.view_layer.objects.active = arm
        _key("Object Mode", key, ctrl=True)
        first = [o.name for o in bpy.context.selected_objects]
        _key("Object Mode", key, ctrl=True)
        second = [o.name for o in bpy.context.selected_objects]
        if (first, second) != ([], [arm.name]):
            bad.append((key, first, second))
    assert not bad, bad


ARROWS = [
    (False, "joint2", 'UP_ARROW', ["joint1"]),
    (False, "joint2", 'DOWN_ARROW', ["joint3"]),
    (False, "joint2", 'LEFT_ARROW', ["joint2"]),
    (False, "joint2", 'RIGHT_ARROW', ["joint2"]),
    (False, "joint1", 'UP_ARROW', ["joint1"]),
    (False, "joint1", 'DOWN_ARROW', ["joint2"]),
    (False, "joint3", 'UP_ARROW', ["joint2"]),
    (False, "joint3", 'DOWN_ARROW', ["joint3"]),
    (True, "joint2", 'LEFT_ARROW', ["jointB"]),
    (True, "joint2", 'RIGHT_ARROW', ["jointB"]),
    (True, "jointB", 'DOWN_ARROW', ["jointB"]),
    (True, "jointB", 'UP_ARROW', ["joint1"]),
]


def test_arrows_on_joints():
    bad = []
    for branch, start, key, want in ARROWS:
        arm = _skeleton(branch)
        b = BRANCH[0]
        _pose_pick(arm, [b if start == "jointB" else start])
        _key("Pose", key)
        got = ["jointB" if n == b else n for n in _picked_bones(arm)]
        if got != want:
            bad.append((branch, start, key, got, want))
    assert not bad, bad
