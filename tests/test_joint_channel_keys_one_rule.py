"""One joint Translate channel is keyed, cut, locked and made nonkeyable alone, like Maya, where each of a joint's
translateX / Y / Z has its own curve exactly like an object's: Key Selected, Breakdown Selected, setKeyframe -at,
S with Translate X nonkeyable or locked, cutKey -at and the Channel Box Delete Selected touch only the bone location
curve behind that channel (``cb_nodes.joint_location_indices``), and Lock Selected locks only the move along it.
Checked on a root joint, on a child joint of a chain along X (its Translate X is not the bone's X) and on a child of
a bent chain."""
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
cb_nodes = import_module(kit.MODULE + ".ui.cb_nodes")
time_keys = import_module(kit.MODULE + ".operators.time_keys")

SCENES = {
    "root": ([(0, 0, 0), (0, 0, 2)], 0),
    "chain along X": ([(0, 0, 0), (2, 0, 0)], 1),
    "bent chain": ([(1, 2, 3), (1, 5, 3), (1, 8, 5)], 2),
}


def _clean():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.scene.allset_auto_key = False
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    for a in list(bpy.data.armatures):
        bpy.data.armatures.remove(a)
    bpy.context.scene.frame_set(1)
    cb.set_selected_channels([])


def _joint(scene):
    """The scene's picked joint (Pose Mode), and the bone location index its Translate X reads."""
    _clean()
    points, nth = SCENES[scene]
    cmds.select(clear=True)
    for p in points:
        cmds.joint(p=p)
    arm = bpy.context.object
    if bpy.context.mode != 'POSE':
        bpy.ops.object.mode_set(mode='POSE')
    pb = arm.pose.bones[nth]
    for b in arm.pose.bones:
        cb.set_bone_selected(b, b == pb)
    arm.data.bones.active = pb.bone
    tx = cb_nodes.joint_location_indices(pb, 0)
    assert len(tx) == 1, (scene, tx)
    return pb, tx[0]


def _curves(pb):
    from bl_ext.user_default.allset import compat
    fcs = compat.id_fcurve_collection(pb.id_data) or []
    path = pb.path_from_id("location")
    return sorted(fc.array_index for fc in fcs if fc.data_path == path)


def _pick_tx():
    cb.set_selected_channels(["tx"])


ENTRIES = {
    "Channel Box Key Selected": lambda: (_pick_tx(), bpy.ops.allset.cb_key_selected()),
    "Channel Box Breakdown Selected": lambda: (_pick_tx(), bpy.ops.allset.cb_breakdown_selected()),
    "setKeyframe -at translateX": lambda: cmds.setKeyframe(at="translateX"),
}


def test_keying_translate_x_keys_its_curve_only():
    for scene in SCENES:
        for name, entry in ENTRIES.items():
            pb, tx = _joint(scene)
            entry()
            got = _curves(pb)
            assert got == [tx], (scene, name, got, tx)
            n = cmds.keyframe(pb.name, q=True, at="translateX", kc=True)
            assert n == 1, (scene, name, n)
            assert not cmds.keyframe(pb.name, q=True, at="translateY", kc=True), (scene, name)


def test_s_leaves_a_nonkeyable_or_locked_translate_x():
    for scene in SCENES:
        for how in ("nonkeyable", "locked"):
            pb, tx = _joint(scene)
            _pick_tx()
            if how == "nonkeyable":
                bpy.ops.allset.cb_keyable(keyable=False)
            else:
                bpy.ops.allset.cb_lock(lock=True)
            cb.set_selected_channels([])
            time_keys.set_key(bpy.context)
            got = _curves(pb)
            assert tx not in got and got, (scene, how, got, tx)


def test_lock_translate_x_locks_its_axis_only():
    for scene in SCENES:
        pb, tx = _joint(scene)
        _pick_tx()
        bpy.ops.allset.cb_lock(lock=True)
        assert [i for i in range(3) if pb.lock_location[i]] == [tx], (scene, tuple(pb.lock_location), tx)
        assert cb.is_locked(pb, "tx") and not cb.is_locked(pb, "ty") and not cb.is_locked(pb, "tz"), scene
        bpy.ops.allset.cb_lock(lock=False)
        assert not any(pb.lock_location) and not cb.is_locked(pb, "tx"), scene


def test_cutting_translate_x_leaves_y_and_z():
    for scene in SCENES:
        for how in ("cutKey -at", "Delete Selected"):
            pb, tx = _joint(scene)
            time_keys.set_key(bpy.context)
            assert _curves(pb) == [0, 1, 2], (scene, _curves(pb))
            if how == "cutKey -at":
                cmds.cutKey(pb.name, at="translateX", clear=True)
            else:
                _pick_tx()
                bpy.ops.allset.cb_delete_keys()
            got = _curves(pb)
            assert got == sorted({0, 1, 2} - {tx}), (scene, how, got, tx)


def test_key_on_animated_and_typed_values_stay_on_the_channel():
    """Set Key on Animated keys Translate X again when only it has a curve; with Auto Key, a typed Translate X keys
    its own curve."""
    for scene in SCENES:
        pb, tx = _joint(scene)
        cmds.setKeyframe(at="translateX")
        bpy.context.scene.frame_set(10)
        time_keys.set_key(bpy.context, animated_only=True)
        assert _curves(pb) == [tx], (scene, _curves(pb))
        assert cmds.keyframe(pb.name, q=True, at="translateX", kc=True) == 2, scene
        bpy.context.scene.allset_auto_key = True
        bpy.context.scene.frame_set(20)
        cb.enter_value(pb, "tx", cb.get_value(pb, "tx") + 1.0)
        assert _curves(pb) == [tx], (scene, "Auto Key", _curves(pb))
        assert cmds.keyframe(pb.name, q=True, at="translateX", kc=True) == 3, scene
    _clean()


def test_an_object_keys_the_same_way():
    """The same entries on a cube key Translate X alone too (the rule the joint follows)."""
    for name, entry in ENTRIES.items():
        _clean()
        bpy.ops.mesh.primitive_cube_add()
        ob = bpy.context.object
        ob.name = "pCube1"
        entry()
        got = [k for k in ("tx", "ty", "tz") if cb.channel_fcurves(ob, k)]
        assert got == ["tx"], (name, got)
    _clean()
