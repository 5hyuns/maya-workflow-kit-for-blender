"""A joint's Rotate and Scale read the same numbers in the Channel Box, the Attribute Editor, getAttr, keyframe -q
-vc and Set Driven Key, like Maya, where a joint's rotate / scale live in the joint's own rest axes (after its
jointOrient), not in its parent's: a joint whose X runs down the bone turns about the bone with Rotate X and
stretches along it with Scale X, and a turn about the world up axis is Rotate Y on a joint whose Y points up. One
owner (``cb_nodes.joint_rotate`` / ``joint_scale``, inverse ``joint_rotation`` / ``joint_bone_scale``) gives every
entry its numbers; a typed value, setAttr and a key's value go back through it; Key Selected, setKeyframe and Lock
touch the one bone component a channel reads. Checked on a script chain along X (its axes are the world's), a Joint
Tool chain along X (X down the bone, Y up), the bent joint of a Joint Tool chain (X up the bone), a script chain bent
off the world axes (its Rotate mixes the bone's components) and a Quaternion joint. The Graph Editor names a joint's
curve by the channel that keys it."""
import json
import math
from importlib import import_module

import bpy
from mathutils import Matrix, Vector

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
cb_nodes = import_module(kit.MODULE + ".ui.cb_nodes")
ae_rows = import_module(kit.MODULE + ".ui.ae_rows")
dkc = import_module(kit.MODULE + ".operators.driven_key_channels")
units = import_module(kit.MODULE + ".operators.units")
graph_channels = import_module(kit.MODULE + ".ui.graph_channels")

TOL = 1e-3
# (how the chain is made, its points in Blender world numbers, the joint checked)
SCENES = {
    "script chain along X": ("script", ((0, 0, 0), (2, 0, 0), (4, 0, 0)), "joint2"),
    "Joint Tool chain along X": ("tool", ((0, 0, 0), (2, 0, 0), (4, 0, 0)), "joint2"),
    "Joint Tool bent chain": ("tool", ((0, 0, 0), (2, 0, 0), (2, 0, 2)), "joint2"),
}
# (turn: world axis in Blender numbers, degrees) -> Maya Rotate the joint shows, per scene. The script chain's axes
# are the world's (jointOrient 0); the Joint Tool chain along X has X down the bone (world X) and Y up (world Z), so Z
# is world -Y; the bent joint has X up the bone (world Z), Y on world -Y and Z on world X.
TURNS = {
    "script chain along X": {((1, 0, 0), 30): (30, 0, 0), ((0, 0, 1), 30): (0, 0, 30), ((0, 1, 0), -30): (0, -30, 0)},
    "Joint Tool chain along X": {((1, 0, 0), 30): (30, 0, 0), ((0, 0, 1), 30): (0, 30, 0),
                                 ((0, 1, 0), -30): (0, 0, 30)},
    "Joint Tool bent chain": {((0, 0, 1), 30): (30, 0, 0), ((0, 1, 0), -30): (0, 30, 0), ((1, 0, 0), 30): (0, 0, 30)},
}


def _clean():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.scene.allset_auto_key = False
    for coll in (bpy.data.objects, bpy.data.armatures, bpy.data.actions):
        for idb in list(coll):
            coll.remove(idb)
    bpy.context.scene.frame_set(1)
    cb.set_selected_channels([])
    cmds.select(clear=True)


def _chain(scene):
    """The scene's checked joint, picked alone in Pose Mode."""
    _clean()
    how, points, name = SCENES[scene]
    if how == "tool":
        k = units.maya_unit(bpy.context.scene)
        assert bpy.ops.allset.joint_tool(points=json.dumps([[c * k for c in p] for p in points])) == {'FINISHED'}
    else:
        for p in points:
            cmds.joint(p=p)
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    for o in bpy.context.scene.objects:
        o.select_set(o == arm)
    bpy.context.view_layer.objects.active = arm
    if bpy.context.mode != 'POSE':
        bpy.ops.object.mode_set(mode='POSE')
    pb = arm.pose.bones[name]
    for b in arm.pose.bones:
        cb.set_bone_selected(b, b == pb)
    arm.data.bones.active = pb.bone
    return pb


def _turn_world(pb, axis, deg):
    """Turn joint ``pb`` (parent at rest) about world ``axis`` by ``deg``: its bone Euler values."""
    rest = (pb.id_data.matrix_world.to_3x3() @ pb.bone.matrix_local.to_3x3()).normalized()
    r = Matrix.Rotation(math.radians(deg), 3, Vector(axis))
    pb.rotation_euler = (rest.transposed() @ r @ rest).to_euler(pb.rotation_mode)
    bpy.context.view_layer.update()


def _deg(v):
    return [round(math.degrees(x), 3) + 0.0 for x in v]


def _close(a, b, tol=TOL):
    return all(abs(x - y) < tol for x, y in zip(a, b))


def _readings(pb, kind):
    """{entry: Maya Rotate (degrees) / Scale} of joint ``pb`` from every entry that shows it."""
    keys = ("rx", "ry", "rz") if kind == "ROT" else ("sx", "sy", "sz")
    conv = (lambda v: math.degrees(v)) if kind == "ROT" else (lambda v: v)
    ae = "allset_ae_{}_text"
    out = {
        "Channel Box": [conv(cb.get_value(pb, k)) for k in keys],
        "Channel Box text": [float(getattr(bpy.context.scene.allset_cb, k + "_text")) for k in keys],
        "Attribute Editor": [float(getattr(pb, ae.format(k))) for k in keys],
        "getAttr compound": list(cmds.getAttr(pb.name + (".rotate" if kind == "ROT" else ".scale"))[0]),
        "getAttr each": [cmds.getAttr(f"{pb.name}.{k}") for k in keys],
        "Set Driven Key": [conv(dkc.chan(pb, k).get()) for k in keys],
    }
    return out


def _agree(scene, pb, kind, want):
    for entry, got in _readings(pb, kind).items():
        assert _close(got, want), (scene, entry, [round(v, 3) for v in got], want)


def test_every_entry_reads_rotate_in_the_joints_own_axes():
    for scene, turns in TURNS.items():
        for (axis, deg), want in turns.items():
            pb = _chain(scene)
            _turn_world(pb, axis, deg)
            _agree(scene, pb, "ROT", want)


def test_scale_x_stretches_along_the_bone():
    """Scale X of a joint whose X runs down the bone: every entry reads it, and the child moves along the bone."""
    for scene in SCENES:
        for how in ("setAttr", "Channel Box", "Attribute Editor"):
            pb = _chain(scene)
            child = pb.children[0]
            bone = (child.head - pb.head).normalized()
            before = child.head.copy()
            if how == "setAttr":
                cmds.setAttr(pb.name + ".scaleX", 1.5)
            elif how == "Channel Box":
                cb.apply_entry("sx", "1.5", nodes=[pb])
            else:
                setattr(pb, "allset_ae_sx_text", "1.5")
            bpy.context.view_layer.update()
            _agree(scene, pb, "SCALE", (1.5, 1.0, 1.0))
            moved = child.head - before
            assert _close(moved, bone * (moved.length)) and moved.length > 0.5, (scene, how, tuple(moved))


def test_typed_rotate_turns_about_the_joints_axis():
    """Rotate X typed in the Channel Box, the Attribute Editor or set by setAttr turns the joint about its own X (down
    the bone on a Joint Tool chain), and every entry reads the typed number back."""
    for scene in SCENES:
        for how in ("setAttr", "Channel Box", "Attribute Editor", "Set Driven Key"):
            pb = _chain(scene)
            frame = cb_nodes.joint_axes(pb)
            x_before = (pb.matrix.to_3x3().normalized() @ frame).col[0].copy()
            if how == "setAttr":
                cmds.setAttr(pb.name + ".rotateX", 40)
            elif how == "Channel Box":
                cb.apply_entry("rx", "40", nodes=[pb])
            elif how == "Attribute Editor":
                setattr(pb, "allset_ae_rx_text", "40")
            else:
                dkc.chan(pb, "rx").set(math.radians(40))
            bpy.context.view_layer.update()
            _agree(scene, pb, "ROT", (40, 0, 0))
            x_after = (pb.matrix.to_3x3().normalized() @ frame).col[0]
            assert _close(x_before, x_after, 1e-4), (scene, how, tuple(x_before), tuple(x_after))
            cmds.setAttr(pb.name + ".rotate", 10, 20, 30)
            _agree(scene, pb, "ROT", (10, 20, 30))


def _curves(pb, path):
    from bl_ext.user_default.allset import compat
    fcs = compat.id_fcurve_collection(pb.id_data) or []
    full = pb.path_from_id(path)
    return sorted(fc.array_index for fc in fcs if fc.data_path == full)


def test_keys_go_on_the_one_bone_component_and_read_back_in_maya_numbers():
    for scene in SCENES:
        pb = _chain(scene)
        rx = cb_nodes.joint_channel_index(pb, "ROT", 0)
        sx = cb_nodes.joint_channel_index(pb, "SCALE", 0)
        cb.set_selected_channels(["rx", "sx"])
        cmds.setAttr(pb.name + ".rx", 25)
        cmds.setAttr(pb.name + ".sx", 2)
        assert bpy.ops.allset.cb_key_selected() == {'FINISHED'}, scene
        assert _curves(pb, "rotation_euler") == [rx] and _curves(pb, "scale") == [sx], (
            scene, _curves(pb, "rotation_euler"), _curves(pb, "scale"), rx, sx)
        cmds.setKeyframe(pb.name, at="rotateX", t=10, v=60)
        assert _curves(pb, "rotation_euler") == [rx], scene
        assert _close(cmds.keyframe(pb.name, q=True, at="rotateX", vc=True), [25, 60]), (
            scene, cmds.keyframe(pb.name, q=True, at="rotateX", vc=True))
        assert _close(cmds.keyframe(pb.name, q=True, at="scaleX", vc=True), [2]), scene
        assert abs(cmds.getAttr(pb.name + ".rx", time=10) - 60) < TOL, scene
        bpy.context.scene.frame_set(10)
        _agree(scene, pb, "ROT", (60, 0, 0))
        cmds.keyframe(pb.name, e=True, at="rotateX", t=(10, 10), vc=45)
        bpy.context.scene.frame_set(10)
        assert abs(math.degrees(cb.get_value(pb, "rx")) - 45) < TOL, scene
        assert cb.channel_state(pb, "rx") == 'KEYED' and cb.channel_state(pb, "ry") is None, scene
        names = [graph_channels.attr_label(fc) for k in ("rx", "sx") for fc in cb.channel_fcurves(pb, k)]
        assert names == ["Rotate X", "Scale X"], (scene, "Graph Editor", names)


def test_lock_rotate_x_locks_its_component_only():
    for scene in SCENES:
        pb = _chain(scene)
        cb.set_selected_channels(["rx", "sx"])
        bpy.ops.allset.cb_lock(lock=True)
        rx = cb_nodes.joint_channel_index(pb, "ROT", 0)
        sx = cb_nodes.joint_channel_index(pb, "SCALE", 0)
        assert [i for i in range(3) if pb.lock_rotation[i]] == [rx], (scene, tuple(pb.lock_rotation), rx)
        assert [i for i in range(3) if pb.lock_scale[i]] == [sx], (scene, tuple(pb.lock_scale), sx)
        assert cb.is_locked(pb, "rx") and not cb.is_locked(pb, "ry") and not cb.is_locked(pb, "rz"), scene
        assert cmds.getAttr(pb.name + ".rx", lock=True) and not cmds.getAttr(pb.name + ".ry", lock=True), scene
        cmds.setAttr(pb.name + ".ry", 15)
        assert abs(cmds.getAttr(pb.name + ".ry") - 15) < TOL, scene
        try:
            cmds.setAttr(pb.name + ".rx", 15)
        except RuntimeError:
            pass
        assert abs(cmds.getAttr(pb.name + ".rx")) < TOL, scene


def test_a_joint_off_the_bone_axes_reads_its_turn_in_its_own_axes():
    """A script chain bent off the world axes keeps the world's axes (jointOrient 0) while its bone runs diagonally,
    so its Rotate mixes the bone's three rotation components: every entry still reads the turn about the world X as
    Rotate X, a typed Rotate X turns it about the world X, and its keys go on all three bone rotation curves (one
    Rotate channel is a turn about one Maya axis)."""
    _clean()
    for p in ((0, 0, 0), (2, 0, 2), (4, 0, 2)):
        cmds.joint(p=p)
    arm = bpy.context.view_layer.objects.active
    bpy.ops.object.mode_set(mode='POSE')
    pb = arm.pose.bones["joint1"]
    for b in arm.pose.bones:
        cb.set_bone_selected(b, b == pb)
    assert not cb_nodes.joint_axis_map(pb)[1], "the bone runs off the joint's axes"
    _turn_world(pb, (1, 0, 0), 30)
    for entry, got in _readings(pb, "ROT").items():
        if entry != "Set Driven Key":       # a driven key reads the bone component along the axis
            assert _close(got, (30, 0, 0)), (entry, got)
    cmds.setAttr("joint1.rotate", 0, 0, 0)
    cmds.setAttr("joint1.rotateX", 40)
    bpy.context.view_layer.update()
    world = (arm.matrix_world.to_3x3() @ pb.matrix.to_3x3() @ pb.bone.matrix_local.to_3x3().inverted()).normalized()
    want = Matrix.Rotation(math.radians(40), 3, 'X')
    assert all(_close(world.col[i], want.col[i], 1e-4) for i in range(3)), world
    assert cb.joint_curve_indices(pb, "rx") == (0, 1, 2), cb.joint_curve_indices(pb, "rx")
    cmds.setKeyframe("joint1", at="rotateX")
    assert _curves(pb, "rotation_euler") == [0, 1, 2]
    assert _close(cmds.keyframe("joint1", q=True, at="rotateX", vc=True), [40]), cmds.keyframe(
        "joint1", q=True, at="rotateX", vc=True)


def test_a_quaternion_joint_reads_the_same():
    for scene in ("Joint Tool chain along X", "Joint Tool bent chain"):
        pb = _chain(scene)
        pb.rotation_mode = 'QUATERNION'
        (axis, deg), want = next(iter(TURNS[scene].items()))
        rest = (pb.id_data.matrix_world.to_3x3() @ pb.bone.matrix_local.to_3x3()).normalized()
        pb.rotation_quaternion = (rest.transposed() @ Matrix.Rotation(math.radians(deg), 3, Vector(axis))
                                  @ rest).to_quaternion()
        bpy.context.view_layer.update()
        for entry, got in _readings(pb, "ROT").items():
            if entry != "Set Driven Key":
                assert _close(got, want), (scene, entry, got, want)
        cmds.setAttr(pb.name + ".rotateY", 20)
        got = [math.degrees(cb.get_value(pb, k)) for k in ("rx", "ry", "rz")]
        assert _close(got, (want[0], 20, want[2])), (scene, got)
        assert _close(cmds.getAttr(pb.name + ".rotate")[0], got), scene


def test_an_object_reads_the_same_way():
    """The rule the joint follows: a cube's Rotate in every entry is its own Euler values."""
    _clean()
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.object
    ob.name = "pCube1"
    ob.rotation_euler = [math.radians(v) for v in (10, 20, 30)]
    got = [math.degrees(cb.get_value(ob, k)) for k in ("rx", "ry", "rz")]
    assert _close(got, (10, 20, 30)) and _close(cmds.getAttr("pCube1.rotate")[0], got), got
    _clean()


def _sdk_key(drv, dk, drn, nk, pairs):
    """Set Driven Key window: driver drv.dk, driven drn.nk, Key at each (driver value, driven value)."""
    def pick(node):
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        for o in bpy.context.scene.objects:
            o.select_set(False)
        ob = node.id_data
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        if cb.is_bone(node):
            bpy.ops.object.mode_set(mode='POSE')
            for b in ob.pose.bones:
                cb.set_bone_selected(b, b == node)
            ob.data.bones.active = node.bone

    bpy.ops.allset.sdk_window()
    for node, key, which in ((drv, dk, 'DRIVER'), (drn, nk, 'DRIVEN')):
        pick(node)
        cb.set_selected_channels([key])
        assert bpy.ops.allset.sdk_load(which=which) == {'FINISHED'}
    for d, n in pairs:
        cb.set_value(drv, dk, d)
        cb.set_value(drn, nk, n)
        drv.id_data.update_tag()
        bpy.context.view_layer.update()
        assert bpy.ops.allset.sdk_key() == {'FINISHED'}
    bpy.ops.allset.sdk_close()


def test_set_driven_key_on_a_joint_rotate():
    """A joint's Rotate X (the turn about the bone on a Joint Tool chain) as a driver moves its driven channel when
    the joint turns about that axis; as driven, the joint turns about its own X to the keyed numbers."""
    for scene in ("Joint Tool chain along X", "Joint Tool bent chain"):
        pb = _chain(scene)
        bpy.ops.object.mode_set(mode='OBJECT')
        ctrl = bpy.data.objects.new("ctrl", None)
        bpy.context.scene.collection.objects.link(ctrl)
        _sdk_key(pb, "rx", ctrl, "ty", [(0.0, 0.0), (math.radians(30), 3.0)])
        cb.set_value(pb, "rx", math.radians(15))
        pb.id_data.update_tag()
        bpy.context.view_layer.update()
        assert abs(cb.get_value(ctrl, "ty") - 1.5) < TOL, (scene, "driver", cb.get_value(ctrl, "ty"))
        cb.set_value(pb, "rx", 0.0)
        _sdk_key(ctrl, "tx", pb, "rz", [(0.0, 0.0), (2.0, math.radians(40))])
        cb.set_value(ctrl, "tx", 1.0)
        bpy.context.view_layer.update()
        got = cmds.getAttr(pb.name + ".rotate")[0]
        assert _close(got, (0, 0, 20)), (scene, "driven", got)
        st = bpy.context.window_manager.allset_sdk
        st.driven.clear()
        st.driver.object = None
    _clean()
