"""Owner rows (see tests/test_owner_routes.py) for a child joint's Translate: every way to give a child joint a
Translate (a value, a key, the Move tool in Pose mode, a curve that came another way) asks the one owner
(operators/joint_free.request) to free it, so the Translate moves the joint like Maya."""

from importlib import import_module

import bpy

import kit
import test_owner_routes as orr
import test_joint_connected_translate_one_rule as jt

cb = import_module(kit.MODULE + ".ui.channel_box")
time_keys = import_module(kit.MODULE + ".operators.time_keys")
js = import_module(kit.MODULE + ".operators.joint_selection")
joint_free = import_module(kit.MODULE + ".operators.joint_free")


def _made():
    arm = jt._chain()
    pb = jt._pick(arm, "joint2")
    return pb


def _cb_field(pb):
    cb.enter_value(pb, "ty", cb.get_value(pb, "ty") + 1.0)


def _key_selected(pb):
    cb.set_selected_channels(["tx"])
    orr._ok(bpy.ops.allset.cb_key_selected())


def _s_key(pb):
    time_keys.set_key(bpy.context)


def _move_tool(pb):
    orig = js.move_tool_active
    js.move_tool_active = lambda context: True
    try:
        js.select(bpy.context, pb.id_data, "joint2")
        js.sync_tool_mode(bpy.context)
    finally:
        js.move_tool_active = orig


def _skinned():
    skin = import_module(kit.MODULE + ".operators.skin")
    arm = jt._chain()
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(2.0, 0.0, 0.0))
    skin.bind_skin(bpy.context, arm, [bpy.context.active_object])
    for o in bpy.context.selected_objects:
        o.select_set(False)
    return arm.pose.bones["joint2"]


def _curve(pb):
    pb.keyframe_insert("location", index=0, frame=1)
    bpy.context.view_layer.update()


def test_joint_translate_rows():
    entries = {
        "Channel Box Translate field": _cb_field,
        "script setAttr joint2.translateX": lambda pb: jt.cmds.setAttr("joint2.translateX", 3.0),
        "script setKeyframe -at translateX -v": lambda pb: jt.cmds.setKeyframe("joint2", at="translateX", t=5, v=4.0),
        "Channel Box Key Selected": _key_selected,
        "S key": _s_key,
        "a location curve written on the bone": _curve,
    }
    orr.run_rows([
        ("Child joint Translate: free the joint", "operators.joint_free.request", _made, entries),
        ("Child joint Translate: Move tool in Pose mode", "operators.joint_free.request", _skinned,
         {"Move tool pick (skinned skeleton)": _move_tool}),
    ])
    joint_free.flush(bpy.context)
    jt._clean()
