"""One rule, one place: entries that reach the same Maya action give the same result.

- Status Line rename in Pose Mode renames the picked joints, like the Channel Box name field.
- ``cmds.move -os -r`` moves along the object's own axes in every rotation mode.
- ``cmds.setKeyframe`` on Rotate X / Y / Z of a quaternion / axis-angle node keys the rotation the S key keys.
- Set IK/FK Key gives its keys the Default In / Out Tangent like the S key."""

import math
from importlib import import_module

import bpy
from mathutils import Euler, Quaternion, Vector

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
input_line = import_module(kit.MODULE + ".ui.input_line")
channel_box = import_module(kit.MODULE + ".ui.channel_box")
cb_nodes = import_module(kit.MODULE + ".ui.cb_nodes")
ik_fk = import_module(kit.MODULE + ".operators.ik_fk")
preferences = import_module(kit.MODULE + ".preferences")


def _clear():
    if bpy.context.object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    bpy.context.scene.frame_set(1)


def _select(*obs):
    for ob in bpy.context.view_layer.objects:
        ob.select_set(False)
    for ob in obs:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = obs[-1] if obs else None


def _empty(name, mode='XYZ'):
    ob = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(ob)
    ob.rotation_mode = mode
    return ob


def _posed_armature(name="skeleton1"):
    arm = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    bpy.context.scene.collection.objects.link(arm)
    _select(arm)
    bpy.ops.object.mode_set(mode='EDIT')
    prev = None
    for i, bone in enumerate(("joint1", "joint2", "joint3")):
        eb = arm.data.edit_bones.new(bone)
        eb.head, eb.tail = (i * 2.0, 0, 0), (i * 2.0 + 2.0, 0, 0)
        if prev is not None:
            eb.parent = prev
        prev = eb
    bpy.ops.object.mode_set(mode='POSE')
    return arm


def _pick(arm, *names):
    for pb in arm.pose.bones:
        cb_nodes.set_bone_selected(pb, pb.name in names)
    arm.data.bones.active = arm.data.bones[names[0]]


# --- Status Line rename = Channel Box rename on joints ------------------------------------------------------------

def test_status_line_rename_renames_the_picked_joint():
    _clear()
    arm = _posed_armature()
    _pick(arm, "joint2")
    input_line.rename(bpy.context, "elbow")
    names = [pb.name for pb in arm.pose.bones]
    assert arm.name == "skeleton1", arm.name
    assert names == ["joint1", "elbow1", "joint3"], names       # (a joint below a joint: numbered, like Maya)
    _pick(arm, "joint3")
    channel_box.rename_lead(cb_nodes.lead(bpy.context), "wrist")
    names = [pb.name for pb in arm.pose.bones]
    assert names == ["joint1", "elbow1", "wrist"], names
    bpy.ops.object.mode_set(mode='OBJECT')


def test_status_line_rename_numbers_several_joints():
    _clear()
    arm = _posed_armature()
    _pick(arm, "joint3", "joint1")
    out = input_line.rename(bpy.context, "arm")
    assert out == ["arm", "arm1"], out
    # (joint3 is the lead: the joint before it takes the name, the lead the next number)
    assert arm.pose.bones[0].name == "arm" and arm.pose.bones[2].name == "arm1", [pb.name for pb in arm.pose.bones]
    assert arm.name == "skeleton1", arm.name
    bpy.ops.object.mode_set(mode='OBJECT')


# --- cmds.move -os -r: the object's own axes in every rotation mode ------------------------------------------------

def test_move_object_space_follows_every_rotation_mode():
    _clear()
    q = Quaternion((0, 0, 1), math.radians(90))
    moved = {}
    for mode in ('XYZ', 'QUATERNION', 'AXIS_ANGLE'):
        ob = _empty("n_" + mode, mode)
        if mode == 'XYZ':
            ob.rotation_euler = q.to_euler('XYZ')
        elif mode == 'QUATERNION':
            ob.rotation_quaternion = q
        else:
            axis, angle = q.to_axis_angle()
            ob.rotation_axis_angle = (angle, *axis)
        bpy.context.view_layer.update()
        cmds.move(1, 0, 0, ob.name, os=True, r=True)
        moved[mode] = Vector(ob.location)
    for mode, v in moved.items():
        assert (v - moved['XYZ']).length < 1e-5, (mode, tuple(v), tuple(moved['XYZ']))
    assert abs(moved['XYZ'].y - cmds.linear_factor()) < 1e-5 and abs(moved['XYZ'].x) < 1e-5, tuple(moved['XYZ'])


# --- setKeyframe on a quaternion / axis-angle node = the S key ---------------------------------------------------

def _rotation_paths(ob):
    ad = ob.animation_data
    if ad is None or ad.action is None:
        return set()
    return {fc.data_path for fc in kit.fcurves(ob)}


def test_set_keyframe_keys_the_rotation_the_s_key_keys():
    for mode, path in (('QUATERNION', "rotation_quaternion"), ('AXIS_ANGLE', "rotation_axis_angle")):
        _clear()
        by_s, by_cmd, by_time = _empty("s", mode), _empty("c", mode), _empty("t", mode)
        channel_box.keyframe(by_s, "rx")
        cmds.setKeyframe(by_cmd.name, at="rx")
        cmds.setKeyframe(by_time.name, at="rx", t=10, v=30)
        for ob in (by_s, by_cmd, by_time):
            paths = _rotation_paths(ob)
            assert paths == {path}, (mode, ob.name, paths)
        bpy.context.scene.frame_set(10)
        rot = getattr(by_time, path)
        q = Quaternion(rot) if mode == 'QUATERNION' else Quaternion(rot[1:], rot[0])
        want = Euler((math.radians(30), 0, 0)).to_quaternion()
        assert q.rotation_difference(want).angle < 1e-4, (mode, tuple(rot))
        bpy.context.scene.frame_set(1)


# --- Set IK/FK Key = the S key's Default In / Out Tangent --------------------------------------------------------

def test_ik_fk_keys_get_the_default_tangents():
    _clear()
    p = preferences.get()
    old = p.default_in_tangent, p.default_out_tangent
    p.default_in_tangent = p.default_out_tangent = 'LINEAR'
    try:
        by_s, by_ik = _empty("s"), _empty("ik")
        for frame, x in ((1, 0.0), (10, 5.0), (20, 1.0)):
            bpy.context.scene.frame_set(frame)
            by_s.location.x = by_ik.location.x = x
            channel_box.keyframe(by_s, "tx")
            ik_fk._key(by_ik, "location", frame, by_ik.name)
        bpy.context.scene.frame_set(1)

        def shape(ob):
            fc = next(fc for fc in kit.fcurves(ob) if fc.data_path == "location" and fc.array_index == 0)
            return [(kp.handle_left_type, kp.handle_right_type, kp.interpolation,
                     round(kp.handle_left.y, 5), round(kp.handle_right.y, 5)) for kp in fc.keyframe_points]
        assert shape(by_ik) == shape(by_s), (shape(by_ik), shape(by_s))
        assert shape(by_s)[1][0] == 'VECTOR', shape(by_s)
    finally:
        p.default_in_tangent, p.default_out_tangent = old
