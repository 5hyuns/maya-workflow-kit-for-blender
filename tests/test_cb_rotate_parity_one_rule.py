"""Channel Box middle drag on a Rotate channel, like Maya's Rotate manipulator dragged with the middle button: the
change is 0.36 degrees per px along the drag's first direction, signed by the way the node turns on screen; the axis
is the one a plus change of the channel turns the node about (Euler order, parent, joint). The drag itself in a view
is tests/gui/gui_cb_rotate_parity.py."""

import math
from importlib import import_module

import bpy
from mathutils import Euler, Vector

import kit

cbs = import_module(kit.MODULE + ".ui.cb_slider")
cb = import_module(kit.MODULE + ".ui.channel_box")


def _fresh():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    ob = bpy.data.objects.new("rot", bpy.data.meshes.new("rot"))
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    return ob


def test_change_counts_along_the_first_direction():
    d = math.radians(0.36)
    t = (0.0, 50.0)                                       # the node turns up there for a plus change
    assert abs(cbs.rotate_delta(0, 120, t, (0.0, 1.0)) - 120 * d) < 1e-9
    assert abs(cbs.rotate_delta(0, -120, t, (0.0, -1.0)) + 120 * d) < 1e-9
    u = (120 / math.hypot(120, 60), 60 / math.hypot(120, 60))
    assert abs(cbs.rotate_delta(120, 60, t, u) - math.hypot(120, 60) * d) < 1e-9, "a diagonal counts its length"
    assert abs(cbs.rotate_delta(60, 60, t, (0.0, 1.0)) - 60 * d) < 1e-9, "a move across the direction doesn't count"
    assert cbs.rotate_delta(0, 0, t, (0.0, 1.0)) == 0.0, "back at the press point: no change"
    assert cbs.rotate_delta(40, 0, t, None) == 0.0, "no direction yet: no change"
    assert cbs.rotate_delta(40, 0, (0.0, 0.0), (1.0, 0.0)) == 0.0, "an axis facing the view at its centre"


def test_square_drag_counts_as_turned_clockwise():
    assert cbs.rotate_sign((0.0, -1.0), (1.0, 0.0)) == -1, "tangent down, drag right"
    assert cbs.rotate_sign((1.0, 0.0), (0.0, 1.0)) == -1, "tangent right, drag up"
    assert cbs.rotate_sign((1.0, 0.0), (0.0, -1.0)) == 1, "tangent right, drag down"
    assert cbs.rotate_sign((0.3, 1.0), (0.0, 1.0)) == 1 and cbs.rotate_sign((0.3, 1.0), (0.0, -1.0)) == -1


def test_old_two_argument_form_kept():
    assert abs(cbs.rotate_delta(120, 0) - math.radians(43.2)) < 1e-9


def _turned_about(ob, key, axis, start):
    before = ob.matrix_world.to_quaternion()
    cb.set_value(ob, key, start + 0.01)
    bpy.context.view_layer.update()
    turn = ob.matrix_world.to_quaternion() @ before.inverted()
    cb.set_value(ob, key, start)
    bpy.context.view_layer.update()
    a, angle = turn.to_axis_angle()
    if angle > math.pi:
        a, angle = -a, 2 * math.pi - angle
    return a.dot(axis) > 0.999 and abs(angle - 0.01) < 1e-4


def test_axis_follows_euler_order_and_parent():
    ob = _fresh()
    ob.rotation_euler = Euler((0.0, 0.0, math.pi / 2))
    bpy.context.view_layer.update()
    before = tuple(ob.rotation_euler)
    centre, axis = cbs.rotate_axis(ob, "rx")
    assert (axis - Vector((0.0, 1.0, 0.0))).length < 1e-4, f"Rotate X after Rotate Z 90 turns about world Y ({axis})"
    assert tuple(ob.rotation_euler) == before, "the probe puts the channel back"
    centre, axis = cbs.rotate_axis(ob, "rz")
    assert (axis - Vector((0.0, 0.0, 1.0))).length < 1e-4
    parent = bpy.data.objects.new("rot_parent", None)
    bpy.context.scene.collection.objects.link(parent)
    parent.rotation_euler = Euler((math.pi / 2, 0.0, 0.0))
    ob.parent = parent
    ob.rotation_euler = (0.0, 0.0, 0.0)
    bpy.context.view_layer.update()
    for key in ("rx", "ry", "rz"):
        centre, axis = cbs.rotate_axis(ob, key)
        assert _turned_about(ob, key, axis, cb.get_value(ob, key)), key
    assert (cbs.rotate_axis(ob, "rz")[1] - Vector((0.0, -1.0, 0.0))).length < 1e-4, "parent turned X 90: Z -> -Y"


def test_axis_of_a_joint():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    arm = bpy.data.armatures.new("rig")
    rig = bpy.data.objects.new("rig", arm)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode='EDIT')
    b = arm.edit_bones.new("j1")
    b.head, b.tail = (0, 0, 0), (0.3, 0.2, 1.0)
    bpy.ops.object.mode_set(mode='POSE')
    pb = rig.pose.bones["j1"]
    pb.rotation_mode = 'XYZ'
    pb.rotation_euler = (0.2, 0.1, 0.0)
    bpy.context.view_layer.update()
    before = tuple(pb.rotation_euler)
    axes = {key: cbs.rotate_axis(pb, key) for key in ("rx", "ry", "rz")}
    assert tuple(pb.rotation_euler) == before, "the probe puts the channel back"
    for key, found in axes.items():
        assert found is not None, key
        before = (rig.matrix_world @ pb.matrix).to_quaternion()
        start = cb.get_value(pb, key)
        cb.set_value(pb, key, start + 0.01)
        bpy.context.view_layer.update()
        turn = (rig.matrix_world @ pb.matrix).to_quaternion() @ before.inverted()
        cb.set_value(pb, key, start)
        bpy.context.view_layer.update()
        a, angle = turn.to_axis_angle()
        if angle > math.pi:
            a = -a
        assert a.dot(found[1]) > 0.999, (key, a, found[1])
    bpy.ops.object.mode_set(mode='OBJECT')
