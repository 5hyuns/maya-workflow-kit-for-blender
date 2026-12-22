"""Setting and deleting keys follow one rule from S, the menus and maya.cmds, like Maya: setKeyframe with no
attribute keys what S keys (the picked joint, a quaternion node's rotation); every Delete entry leaves the keys next
to the removed one with the same tangents; a locked channel keeps its keys."""
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
time_keys = import_module(kit.MODULE + ".operators.time_keys")
key_scope = import_module(kit.MODULE + ".operators.key_scope")
cb = import_module(kit.MODULE + ".ui.channel_box")


def _clean():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    bpy.context.scene.frame_set(1)


def _cube(name="pCube1", quaternion=False):
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.object
    ob.name = name
    if quaternion:
        ob.rotation_mode = 'QUATERNION'
    return ob


def _curves(node):
    from bl_ext.user_default.allset.operators import key_nodes
    return sorted((fc.data_path, fc.array_index) for fc in key_nodes.node_fcurves(node))


def test_set_keyframe_keys_what_s_keys():
    for quaternion in (False, True):
        _clean()
        b = _cube("a", quaternion)
        assert cmds.setKeyframe() > 0
        got = _curves(b)
        want = _curves_s(quaternion)
        assert got == want, (quaternion, got, want)


def _curves_s(quaternion):
    _clean()
    ob = _cube("a", quaternion)
    time_keys.set_key(bpy.context)
    got = _curves(ob)
    assert got, "S keyed nothing"
    return got


def test_set_keyframe_keys_the_picked_joint():
    _clean()
    cmds.select(clear=True)
    cmds.joint(p=(0, 0, 0))
    cmds.joint(p=(0, 0, 2))
    arm = bpy.context.object
    if bpy.context.mode != 'POSE':
        bpy.ops.object.mode_set(mode='POSE')
    second = arm.pose.bones[-1]
    for pb in arm.pose.bones:
        cb.set_bone_selected(pb, pb == second)
    arm.data.bones.active = second.bone
    assert cmds.setKeyframe() > 0
    assert _curves(second), "the picked joint is keyed"
    assert not _curves(arm.pose.bones[0]), "the other joint is not"


def _three_keys():
    _clean()
    ob = _cube()
    for f, v in ((1, 0.0), (10, 10.0), (20, 0.0)):
        cmds.setKeyframe("pCube1", at="tx", t=f, v=v)
    return ob


def _handles(ob):
    fc = cb.fcurve(ob, "tx")
    return [(round(kp.co.x, 3), round(kp.co.y, 4), kp.handle_left_type, kp.handle_right_type,
             tuple(round(c, 4) for c in kp.handle_left), tuple(round(c, 4) for c in kp.handle_right))
            for kp in fc.keyframe_points]


def test_every_delete_entry_leaves_the_same_neighbours():
    got = {}
    for entry in ("time slider", "edit keys", "cmds"):
        ob = _three_keys()
        for o in bpy.context.view_layer.objects:
            o.select_set(o == ob)
        bpy.context.view_layer.objects.active = ob
        if entry == "time slider":
            time_keys.delete_keys(bpy.context, 10, 10)
        elif entry == "edit keys":
            key_scope.delete_scope(bpy.context, key_scope.KeyScope(time_range="Start/End", start=10, end=10))
        else:
            cmds.cutKey("pCube1", t=(10, 10), at="tx")
        got[entry] = _handles(ob)
        assert len(got[entry]) == 2, (entry, got[entry])
    assert got["edit keys"] == got["time slider"] == got["cmds"], got


def test_cut_key_leaves_a_locked_channel():
    ob = _three_keys()
    cmds.setAttr("pCube1.tx", lock=True)
    cmds.cutKey("pCube1", t=(10, 10), at="tx")
    assert len(cb.fcurve(ob, "tx").keyframe_points) == 3
