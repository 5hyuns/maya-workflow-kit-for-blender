"""A joint's Rotate Order turns it the Maya way in its own axes. In Maya, rotate order xyz turns a joint about its X
first, then Y, then Z, all about the joint's own axes (after its jointOrient). The kit keeps a joint's turn in its
bone's Euler mode, and the bone's axes are the joint's in another order (a Joint Tool joint's X runs down the bone =
bone Y), so one owner (``cb_nodes.joint_bone_rotation_mode``, inverse ``joint_rotate_order``; ``rotate_order`` /
``euler_mode`` for any node) maps a Maya order to the bone Euler mode through the joint's axes. Every entry goes
through it: the Channel Box and Attribute Editor Rotate Order menus, setAttr / getAttr .rotateOrder / .ro, Modify >
Reorder Rotation, new joints (rotate order xyz), Mirror Joints and rig FBX import.

Checked: for each of the six orders a joint typed Rotate 10 20 30 lands where Maya's composition puts it (the joint's
rest Maya axes turned by the Euler turn in that order), on a script chain along X, a Joint Tool chain along X, the
bent joint of a Joint Tool chain and a script chain off the world axes. A joint whose axes don't lie on the bone's
takes the nearest bone axes for its Euler mode; its Rotate values are still read and written about its own axes in
its Maya order, so the pose they give is exact there too. Changing the order keeps the Rotate values (the pose
changes), like Maya; Reorder Rotation keeps the pose instead. A joint saved with the bone Euler mode 'XYZ' (files
made before this rule) keeps its pose and Rotate values and reads the Maya order that mode turns it in."""
import math
from importlib import import_module

import bpy
from mathutils import Euler

import kit
import test_joint_rotate_scale_one_rule as jr

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
cb_nodes = import_module(kit.MODULE + ".ui.cb_nodes")
joint_frames = import_module(kit.MODULE + ".operators.joint_frames")
modify_maya = import_module(kit.MODULE + ".operators.modify_maya")

ORDERS = ('XYZ', 'YZX', 'ZXY', 'XZY', 'YXZ', 'ZYX')       # rotateOrder 0 - 5
R = (10.0, 20.0, 30.0)
TOL = 1e-4
SCENES = tuple(jr.SCENES) + ("script chain off the world axes",)


def _window():
    win = bpy.context.window_manager.windows[0]
    return bpy.context.temp_override(window=win, screen=win.screen)


def _joint(scene):
    """The scene's checked joint, picked alone in Pose Mode."""
    if scene in jr.SCENES:
        return jr._chain(scene)
    jr._clean()
    for p in ((0, 0, 0), (2, 0, 2), (4, 0, 2)):
        cmds.joint(p=p)
    arm = bpy.context.view_layer.objects.active
    bpy.ops.object.mode_set(mode='POSE')
    pb = arm.pose.bones["joint1"]
    for b in arm.pose.bones:
        cb.set_bone_selected(b, b == pb)
    arm.data.bones.active = pb.bone
    assert not cb_nodes.joint_axis_map(pb)[1], "the bone runs off the joint's axes"
    return pb


def _maya_frame(pb, order, r):
    """Maya's composition: the joint's rest axes (jointOrient in its parent) turned by Rotate ``r`` (degrees) in
    rotate order ``order`` (x first for xyz), as world columns."""
    arm = pb.id_data
    rest = arm.matrix_world.to_3x3().normalized() @ joint_frames.translate_frame(pb.bone, arm)
    return rest @ Euler([math.radians(x) for x in r], order).to_matrix()


def _kit_frame(pb):
    """The joint's rest Maya axes carried by its bone's pose, as world columns."""
    bpy.context.view_layer.update()
    arm = pb.id_data
    w = arm.matrix_world.to_3x3().normalized()
    posed = (w @ pb.matrix.to_3x3()).normalized()
    rest = (w @ pb.bone.matrix_local.to_3x3()).normalized()
    return posed @ rest.transposed() @ w @ joint_frames.translate_frame(pb.bone, arm)


def _err(a, b):
    return max(abs(a[i][j] - b[i][j]) for i in range(3) for j in range(3))


def _rotate(pb):
    return [round(x, 3) + 0.0 for x in cmds.getAttr(pb.name + ".rotate")[0]]


def _type_rotate(pb, r=R):
    for k, v in zip(("rx", "ry", "rz"), r):
        cb.apply_entry(k, str(v), nodes=[pb])


def _order_entries():
    """{entry: set rotate order ``order`` on picked joint ``pb``}."""
    def cb_menu(pb, order):
        with _window():
            assert bpy.ops.allset.cb_rotate_order(order=order) == {'FINISHED'}

    return {
        "Channel Box Rotate Order menu": cb_menu,
        "script setAttr .rotateOrder": lambda pb, order: cmds.setAttr(pb.name + ".rotateOrder", ORDERS.index(order)),
        "script setAttr .ro": lambda pb, order: cmds.setAttr(pb.name + ".ro", ORDERS.index(order)),
    }


def _readings(pb):
    """{entry: the Maya rotate order it shows} of joint ``pb``."""
    return {
        "getAttr .rotateOrder": ORDERS[cmds.getAttr(pb.name + ".rotateOrder")],
        "getAttr .ro": ORDERS[cmds.getAttr(pb.name + ".ro")],
        "Attribute Editor menu": _ae_text(pb).upper(),
    }


def _ae_text(pb):
    """The text of the Attribute Editor's Rotate Order menu for the lead joint ``pb``."""
    ae_rows = import_module(kit.MODULE + ".ui.ae_rows")
    shown = []

    class Row:
        def label(self, text=""):
            if text != "Rotate Order":
                shown.append(text)

        def operator_menu_enum(self, _op, _prop, text=""):
            shown.append(text)

        def prop(self, *_a, **_k):
            shown.append(None)

    class Layout:
        def row(self):
            return Row()

    with _window():
        ae_rows.draw_rotate_order(Layout(), bpy.context, pb)
    assert len(shown) == 1, shown
    return shown[0]


def test_every_order_turns_the_joint_like_maya():
    """Each order from each entry: Rotate 10 20 30 puts the joint where Maya's composition does, and every entry
    reads the order back."""
    bad = []
    for scene in SCENES:
        for entry, set_order in _order_entries().items():
            for order in ORDERS:
                pb = _joint(scene)
                set_order(pb, order)
                _type_rotate(pb)
                err = _err(_maya_frame(pb, order, R), _kit_frame(pb))
                if err > TOL or _rotate(pb) != list(R):
                    bad.append((scene, entry, order, pb.rotation_mode, round(err, 4), _rotate(pb)))
                for reader, got in _readings(pb).items():
                    if got != order:
                        bad.append((scene, entry, order, reader, got))
    for b in bad:
        print("BAD", b)
    assert not bad, bad[:6]


def test_the_bone_mode_names_the_bone_axes_in_the_maya_order():
    """A Joint Tool joint (X down the bone = bone Y, Y = bone Z, Z = bone X): Maya xyz is bone Euler 'YZX', and the
    inverse reads it back for all six orders. A joint off the bone's axes uses the nearest bone axes."""
    pb = _joint("Joint Tool chain along X")
    assert [j for j, _s in cb_nodes.joint_axis_map(pb)[0]] == [1, 2, 0]
    assert cb_nodes.joint_bone_rotation_mode(pb, 'XYZ') == 'YZX'
    for order in ORDERS:
        assert cb_nodes.joint_rotate_order(pb, cb_nodes.joint_bone_rotation_mode(pb, order)) == order
    pb = _joint("script chain off the world axes")
    pairs = cb_nodes.joint_axis_map(pb)[0]
    for order in ORDERS:
        mode = cb_nodes.joint_bone_rotation_mode(pb, order)
        assert mode == "".join("XYZ"[pairs["XYZ".index(c)][0]] for c in order), (order, mode)


def test_changing_the_order_keeps_the_rotate_values():
    """Like Maya's setAttr .rotateOrder: the Rotate values stay and the joint turns by them in the new order."""
    for scene in SCENES:
        for entry, set_order in _order_entries().items():
            pb = _joint(scene)
            _type_rotate(pb)
            set_order(pb, 'ZYX')
            assert _rotate(pb) == list(R), (scene, entry, _rotate(pb))
            assert _err(_maya_frame(pb, 'ZYX', R), _kit_frame(pb)) < TOL, (scene, entry)


def test_reorder_rotation_keeps_the_pose():
    """Modify > Reorder Rotation: the joint keeps its pose and reads the new order; its Rotate values are the same
    turn in that order."""
    for scene in SCENES:
        pb = _joint(scene)
        _type_rotate(pb)
        before = _kit_frame(pb)
        with _window():
            assert bpy.ops.allset.reorder_rotation(order='ZXY') == {'FINISHED'}
        assert _err(before, _kit_frame(pb)) < TOL, scene
        assert all(got == 'ZXY' for got in _readings(pb).values()), (scene, _readings(pb))
        assert _err(_maya_frame(pb, 'ZXY', _rotate(pb)), before) < 1e-3, (scene, _rotate(pb))


def test_new_joints_rotate_xyz():
    """A Joint Tool joint and a script joint start in rotate order xyz in their own axes; Mirror Joints keeps the
    source's order on the copy."""
    for scene in SCENES:
        pb = _joint(scene)
        for b in pb.id_data.pose.bones:
            assert cb_nodes.rotate_order(b) == 'XYZ', (scene, b.name, b.rotation_mode)
            assert cmds.getAttr(b.name + ".ro") == 0
    pb = _joint("Joint Tool chain along X")
    cmds.setAttr(pb.name + ".ro", ORDERS.index('YXZ'))
    joints = import_module(kit.MODULE + ".operators.joints")
    arm = pb.id_data
    joints.copy_rotate(arm, {pb.name: "joint3"})
    assert cb_nodes.rotate_order(arm.pose.bones["joint3"]) == 'YXZ'


def test_a_joint_saved_with_bone_mode_xyz_keeps_its_pose():
    """A joint whose bone Euler mode is 'XYZ' (files saved before this rule): its pose and Rotate values stay, and it
    reads the Maya order that mode turns it in (a Joint Tool joint and a script joint along X, whose bones are rolled
    onto their axes the same way: zxy)."""
    for scene, want in (("Joint Tool chain along X", 'ZXY'), ("script chain along X", 'ZXY')):
        pb = _joint(scene)
        pb.rotation_mode = 'XYZ'
        pb.rotation_euler = [math.radians(x) for x in (5.0, 15.0, 25.0)]
        before = _kit_frame(pb)
        assert cb_nodes.rotate_order(pb) == want, (scene, cb_nodes.rotate_order(pb))
        assert all(got == want for got in _readings(pb).values()), (scene, _readings(pb))
        assert _err(_maya_frame(pb, want, _rotate(pb)), before) < 1e-3, (scene, _rotate(pb))
