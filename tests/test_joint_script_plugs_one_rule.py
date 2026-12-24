"""The script commands reach a joint's attributes the way they reach an object's, like Maya, where a joint is a
transform node: getAttr / setAttr (values, -lock, -keyable, -channelBox), setKeyframe, keyframe and cutKey take
``joint2.tx`` and ``joint2`` with -at, and read and write the numbers the Channel Box shows for the joint (its
Translate, its lock, its keys on the bone location curves that Translate reads). One resolver
(``cmds_shim.channel_node``) gives them the joint's Channel Box node; key values at a time come from
``cb_values.joint_value_at`` / ``joint_location_at``. Checked on a root joint, a straight child joint and a child
joint of a chain along X (its Translate X is not the bone's X)."""
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
cb_nodes = import_module(kit.MODULE + ".ui.cb_nodes")
characters = import_module(kit.MODULE + ".operators.character_sets")

SCENES = {
    "root joint": ([(0, 0, 0), (0, 0, 2)], "joint1"),
    "straight child": ([(0, 0, 0), (0, 0, 2)], "joint2"),
    "chain along X": ([(0, 0, 0), (2, 0, 0)], "joint2"),
}
EPS = 1e-4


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
    for ks in list(bpy.context.scene.keying_sets):
        bpy.context.scene.keying_sets.remove(ks)
    bpy.context.scene.frame_set(1)


def _joint(scene):
    _clean()
    points, name = SCENES[scene]
    cmds.select(clear=True)
    for p in points:
        cmds.joint(p=p)
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    return arm.pose.bones[name]


def _cb_tx(pb):
    """The Channel Box's Translate X of ``pb`` in Maya units."""
    return cmds._from_bu(cb.get_value(pb, "tx"))


def _curves(pb):
    from bl_ext.user_default.allset import compat
    fcs = compat.id_fcurve_collection(pb.id_data) or []
    path = pb.path_from_id("location")
    return sorted(fc.array_index for fc in fcs if fc.data_path == path)


def _close(a, b):
    return abs(a - b) < EPS


def test_get_attr_reads_the_channel_box_translate():
    for scene in SCENES:
        pb = _joint(scene)
        cb.set_value(pb, "tx", cb.get_value(pb, "tx") + 0.5)
        want = [cmds._from_bu(cb.get_value(pb, k)) for k in ("tx", "ty", "tz")]
        got = [cmds.getAttr(f"{pb.name}.{a}") for a in ("tx", "ty", "tz")]
        assert all(_close(a, b) for a, b in zip(got, want)), (scene, got, want)
        assert all(_close(a, b) for a, b in zip(cmds.getAttr(pb.name + ".translate")[0], want)), scene
        assert cmds.getAttr(pb.name + ".visibility") is True, scene
    _clean()


def test_set_attr_writes_like_the_channel_box():
    """setAttr joint.tx = the Channel Box's typed Translate X: the same bone location."""
    for scene in SCENES:
        pb = _joint(scene)
        cb.enter_value(pb, "tx", cmds._to_bu(3.0))
        by_cb = tuple(pb.location)
        pb = _joint(scene)
        cmds.setAttr(pb.name + ".tx", 3)
        assert all(_close(a, b) for a, b in zip(pb.location, by_cb)), (scene, tuple(pb.location), by_cb)
        assert _close(cmds.getAttr(pb.name + ".tx"), 3.0) and _close(_cb_tx(pb), 3.0), scene
        cmds.setAttr(pb.name + ".translate", 1, 2, 3)
        assert [round(v, 4) for v in cmds.getAttr(pb.name + ".translate")[0]] == [1, 2, 3], scene
        cmds.setAttr(pb.name + ".visibility", False)
        assert cb.get_value(pb, "v") is False and cmds.getAttr(pb.name + ".v") is False, scene
    _clean()


def test_lock_keyable_and_channel_box_flags():
    for scene in SCENES:
        pb = _joint(scene)
        cmds.setAttr(pb.name + ".tx", lock=True)
        assert cb.is_locked(pb, "tx") and not cb.is_locked(pb, "ty"), scene
        lock_axis = cb_nodes.joint_lock_index(pb, 0)
        assert [i for i in range(3) if pb.lock_location[i]] == [lock_axis], (scene, tuple(pb.lock_location))
        assert cmds.getAttr(pb.name + ".tx", lock=True) is True, scene
        assert cmds.getAttr(pb.name + ".ty", lock=True) is False, scene
        try:
            cmds.setAttr(pb.name + ".tx", 5)
        except RuntimeError as e:
            assert "locked" in str(e), (scene, e)
        else:
            raise AssertionError((scene, "setAttr on a locked joint Translate X did not raise"))
        cmds.setAttr(pb.name + ".tx", lock=False)
        assert not cb.is_locked(pb, "tx") and cmds.getAttr(pb.name + ".tx", lock=True) is False, scene
        # the Channel Box's Lock and the script's lock are one flag
        cb.set_locked(pb, "ty", True)
        assert cmds.getAttr(pb.name + ".ty", l=True) is True, scene
        cmds.setAttr(pb.name + ".tz", keyable=False)
        assert not cb.is_keyable(pb, "tz") and cmds.getAttr(pb.name + ".tz", k=True) is False, scene
        assert cmds.getAttr(pb.name + ".tx", k=True) is True, scene
    _clean()


def test_rotate_order_is_the_channel_box_one():
    pb = _joint("chain along X")
    cmds.setAttr(pb.name + ".rotateOrder", 2)
    assert cb_nodes.rotate_order(pb) == 'ZXY' and cmds.getAttr(pb.name + ".ro") == 2, pb.rotation_mode
    _clean()


KEYS = {
    "setKeyframe joint.tx": lambda n: cmds.setKeyframe(n + ".tx"),
    "setKeyframe joint -at translateX": lambda n: cmds.setKeyframe(n, at="translateX"),
    "setKeyframe joint -at tx": lambda n: cmds.setKeyframe(n, attribute="tx"),
    "Channel Box keyframe": lambda n: cb.keyframe(_pb(n), "tx"),
}


def _pb(name):
    return next(o for o in bpy.data.objects if o.type == 'ARMATURE').pose.bones[name]


def test_keys_go_on_the_curve_the_channel_reads():
    for scene in SCENES:
        for how, entry in KEYS.items():
            pb = _joint(scene)
            want = list(cb_nodes.joint_location_indices(pb, 0))
            assert entry(pb.name), (scene, how)
            assert _curves(pb) == want, (scene, how, _curves(pb), want)
    _clean()


def test_key_values_are_the_channel_box_translate():
    """keyframe -q -vc and getAttr -time read a joint's key in Translate terms: what the Channel Box shows at that
    time."""
    for scene in SCENES:
        pb = _joint(scene)
        cmds.setAttr(pb.name + ".tx", 3)
        cmds.setKeyframe(pb.name + ".tx")
        bpy.context.scene.frame_set(10)
        cmds.setAttr(pb.name + ".tx", 5)
        cmds.setKeyframe(pb.name, at="translateX")
        vals = cmds.keyframe(pb.name, q=True, at="translateX", vc=True)
        assert [round(v, 4) for v in vals] == [3.0, 5.0], (scene, vals)
        assert cmds.keyframe(pb.name + ".tx", q=True, vc=True) == vals, scene
        assert _close(cmds.getAttr(pb.name + ".tx", time=1), 3.0), (scene, cmds.getAttr(pb.name + ".tx", time=1))
        bpy.context.scene.frame_set(1)
        assert _close(_cb_tx(pb), 3.0) and _close(cmds.getAttr(pb.name + ".tx"), 3.0), (scene, _cb_tx(pb))
        # a key at another time with a value, and an edited key value: the Translate the Channel Box then shows
        cmds.setKeyframe(pb.name + ".tx", t=20, v=7)
        assert _curves(pb) == list(cb_nodes.joint_location_indices(pb, 0)), (scene, _curves(pb))
        bpy.context.scene.frame_set(20)
        assert _close(_cb_tx(pb), 7.0), (scene, _cb_tx(pb))
        cmds.keyframe(pb.name, e=True, at="translateX", t=(10, 10), vc=4)
        bpy.context.scene.frame_set(10)
        assert _close(_cb_tx(pb), 4.0), (scene, _cb_tx(pb))
        cmds.keyframe(pb.name + ".tx", e=True, t=(10, 10), r=True, vc=1)
        bpy.context.scene.frame_set(10)
        assert _close(_cb_tx(pb), 5.0), (scene, _cb_tx(pb))
    _clean()


def test_cut_key_takes_the_channel_curve_only():
    for scene in SCENES:
        for how, cut in (("cutKey joint.tx", lambda n: cmds.cutKey(n + ".tx", clear=True)),
                         ("cutKey joint -at", lambda n: cmds.cutKey(n, at="translateX", clear=True))):
            pb = _joint(scene)
            cmds.setKeyframe(pb.name, at="translate")
            assert _curves(pb) == [0, 1, 2], (scene, how, _curves(pb))
            cut(pb.name)
            want = sorted({0, 1, 2} - set(cb_nodes.joint_location_indices(pb, 0)))
            assert _curves(pb) == want, (scene, how, _curves(pb), want)
    _clean()


def test_character_set_holds_the_curve_the_channel_reads():
    """A character set with a joint's Translate X keys the same bone location curve as the Channel Box."""
    for scene in SCENES:
        pb = _joint(scene)
        paths = list(characters.node_paths(pb, ["tx"]))
        assert [i for _id, _p, i in paths] == list(cb_nodes.joint_location_indices(pb, 0)), (scene, paths)
    _clean()


def test_attribute_query_on_a_joint():
    """attributeQuery -node joint2 answers from the joint's Channel Box channels, like an object's."""
    for scene in SCENES:
        pb = _joint(scene)
        assert cmds.attributeQuery("translateX", node=pb.name, exists=True) is True, scene
        assert cmds.attributeQuery("tx", node=pb.name, keyable=True) is True, scene
        cmds.setAttr(pb.name + ".tx", keyable=False)
        assert cmds.attributeQuery("tx", node=pb.name, keyable=True) is False, scene
        assert cmds.attributeQuery("nothing", node=pb.name, exists=True) is False, scene
    _clean()
