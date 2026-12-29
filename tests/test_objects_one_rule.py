"""One rule per object command whichever entry runs it: what G repeats, a taken name, locked channels, a joint's
Visibility, Cut and Delete, the display kept by Bounding Box."""

from importlib import import_module

import bpy
from mathutils import Euler, Matrix

import kit

repeat = import_module(kit.MODULE + ".operators.repeat_maya")
naming = import_module(kit.MODULE + ".operators.naming")
clipboard = import_module(kit.MODULE + ".operators.attr_clipboard")
il = import_module(kit.MODULE + ".ui.input_line")
cb = import_module(kit.MODULE + ".ui.channel_box")
ae_rows = import_module(kit.MODULE + ".ui.ae_rows")
compat = import_module(kit.MODULE + ".compat")


def _clear():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)


def _empty(name):
    ob = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _select(*obs):
    for ob in bpy.context.scene.objects:
        ob.select_set(ob in obs)
    bpy.context.view_layer.objects.active = obs[0]
    bpy.context.view_layer.update()


def _skeleton():
    """joint1 > joint2 in Pose Mode, both picked, joint1 the lead."""
    _clear()
    arm = bpy.data.objects.new("rig", bpy.data.armatures.new("rig"))
    bpy.context.scene.collection.objects.link(arm)
    _select(arm)
    bpy.ops.object.mode_set(mode='EDIT')
    for i, name in enumerate(("joint1", "joint2")):
        eb = arm.data.edit_bones.new(name)
        eb.head, eb.tail = (0, 0, i), (0, 0, i + 1)
    arm.data.edit_bones["joint2"].parent = arm.data.edit_bones["joint1"]
    bpy.ops.object.mode_set(mode='POSE')
    for pb in arm.pose.bones:
        cb.set_bone_selected(pb, True)
    arm.data.bones.active = arm.data.bones["joint1"]
    bpy.context.view_layer.update()
    return arm


def _transform(kind, text, relative=False):
    kept = il.tool_kind
    il.tool_kind = lambda _c: kind
    try:
        return il.transform(bpy.context, text, relative)
    finally:
        il.tool_kind = kept


# --- G ----------------------------------------------------------------------------------------------------

def test_a_pick_is_never_repeated_in_any_editor():
    for name in ("outliner_tree_click", "outliner_tree_walk", "pick_walk", "pick_walk_component", "pick_walk_joint",
                 "ae_select", "layer_select", "anim_layer_select", "cb_select_connection", "cb_make_lead", "le_pick",
                 "mm_node", "mm_select_hierarchy", "loop_pick", "uv_loop_pick"):
        assert not repeat.repeatable(f"ALLSET_OT_{name}"), name
    for name in ("OBJECT_OT_select_all", "VIEW3D_OT_select", "MESH_OT_loop_select"):
        assert not repeat.repeatable(name), name


def test_commands_stay_repeatable():
    for name in ("ALLSET_OT_delete", "ALLSET_OT_outliner_tree_delete", "ALLSET_OT_duplicate", "ALLSET_OT_group",
                 "ALLSET_OT_create_quick_select_set"):
        assert repeat.repeatable(name), name


# --- names ------------------------------------------------------------------------------------------------

def test_a_taken_name_gives_the_next_number_by_every_entry():
    assert naming.free_name("pSphere1", {"pCube1"}) == "pSphere1"
    assert naming.free_name("pSphere1", {"pSphere1"}) == "pSphere2"
    assert naming.free_name("pSphere1", {"pSphere1", "pSphere2"}) == "pSphere3"
    _clear()
    _empty("pSphere1")
    ob = _empty("other")
    _select(ob)
    assert cb.rename_lead(ob, "pSphere1") == "pSphere2" and ob.name == "pSphere2"
    for ob in (_empty("a"), _empty("b")):
        ob.select_set(True)
    bpy.data.objects["pSphere2"].select_set(False)
    assert sorted(il.rename(bpy.context, "pSphere1")) == ["pSphere3", "pSphere4"]


def test_a_taken_joint_name_gives_the_next_number():
    arm = _skeleton()
    cb.rename_lead(arm.pose.bones["joint1"], "joint2")
    assert sorted(b.name for b in arm.data.bones) == ["joint2", "joint3"], [b.name for b in arm.data.bones]
    _clear()


# --- locked channels --------------------------------------------------------------------------------------

def test_status_line_skips_locked_channels():
    _clear()
    ob = _empty("node")
    _select(ob)
    ob.lock_location[1] = ob.lock_rotation[1] = ob.lock_scale[1] = True
    _transform('MOVE', ("1", "2", "3"))
    unit = ob.location.x
    assert unit > 0 and ob.location.y == 0 and abs(ob.location.z - 3 * unit) < 1e-5, ob.location
    _transform('ROTATE', ("10", "20", "30"))
    assert ob.rotation_euler.x > 0 and ob.rotation_euler.y == 0 and ob.rotation_euler.z > 0
    _transform('SCALE', ("2", "3", "4"))
    assert tuple(ob.scale) == (2, 1, 4)


def test_status_line_rotates_a_quaternion_node_like_the_channel_box():
    _clear()
    typed, proxy = _empty("typed"), _empty("proxy")
    for ob in (typed, proxy):
        ob.rotation_mode = 'QUATERNION'
    _select(typed)
    _transform('ROTATE', ("90", "", ""))
    cb.set_value(proxy, "rx", Euler((1.5707963, 0, 0)).x)
    assert abs(typed.rotation_quaternion.w) < 0.9, typed.rotation_quaternion
    assert typed.rotation_quaternion.rotation_difference(proxy.rotation_quaternion).angle < 1e-3


def test_status_line_moves_picked_joints_in_the_world():
    arm = _skeleton()
    _transform('MOVE', ("1", "", ""))
    bpy.context.view_layer.update()
    xs = [(arm.matrix_world @ pb.matrix).translation.x for pb in arm.pose.bones]
    assert xs[0] > 0 and abs(xs[0] - xs[1]) < 1e-5, xs
    _clear()


def test_transfer_attribute_values_keeps_locked_channels():
    _clear()
    src, dst = _empty("src"), _empty("dst")
    src.matrix_world = Matrix.Translation((1, 2, 3))
    src.rotation_euler, src.scale = (0.1, 0.2, 0.3), (2, 3, 4)
    dst.lock_location[0] = dst.lock_rotation[1] = dst.lock_scale[2] = True
    clipboard.transfer_values(src, dst)
    assert tuple(dst.location) == (0, 2, 3) and tuple(dst.scale) == (2, 3, 1)
    assert [round(v, 5) for v in dst.rotation_euler] == [0.1, 0, 0.3]


class _Layout:
    """Records each field with the enabled state of its cell."""

    def __init__(self, out):
        self.out, self.enabled, self.alert = out, True, False

    def _sub(self, **_k):
        return _Layout(self.out)

    row = column = split = _sub

    def label(self, **_k):
        pass

    def prop(self, _owner, name, index=-1, **_k):
        self.out[(name, index)] = (self.enabled, self.alert)


def test_attribute_editor_shows_locks_and_key_colours_with_several_objects_selected():
    _clear()
    ob, other = _empty("node"), _empty("other")
    _select(ob, other)
    ob.lock_location[0] = True
    ob.keyframe_insert("scale", index=2, frame=bpy.context.scene.frame_current)
    out = {}
    ae_rows.draw_transform_channels(_Layout(out), bpy.context, ob)
    field = ae_rows.NODE_FIELD.format
    assert not out[(field("tx"), -1)][0] and out[(field("ty"), -1)][0], out
    for key in ("sx", "sy", "sz"):
        assert out[(field(key), -1)][1] == cb.state_alert(cb.channel_state(ob, key)), key
    ob.rotation_mode = 'QUATERNION'
    out.clear()
    ae_rows.draw_transform_channels(_Layout(out), bpy.context, ob)
    # a quaternion node shows Rotate X / Y / Z like the Channel Box
    assert {name for name, _i in out} == {field(k) for k in ("tx", "ty", "tz", "rx", "ry", "rz", "sx", "sy", "sz")}


# --- joint Visibility, Cut, Bounding Box --------------------------------------------------------------------

def test_joint_visibility_field_is_the_channel_box_channel():
    arm = _skeleton()
    pb = arm.pose.bones["joint1"]
    assert bpy.context.scene.allset_cb.lead_visible
    bpy.context.scene.allset_cb.lead_visible = False
    assert compat.bone_hidden(pb) and not cb.get_value(pb, "v")
    assert not compat.bone_hidden(arm.pose.bones["joint2"]), "the lead only, not every picked joint"
    cb.set_value(pb, "v", True)
    assert not compat.bone_hidden(pb)
    _clear()


def test_cut_removes_what_delete_removes():
    left = []
    for command in (bpy.ops.allset.delete, bpy.ops.allset.cut):
        _clear()
        top, child, _other = _empty("top"), _empty("child"), _empty("other")
        child.parent = top
        _select(top)
        assert command() == {'FINISHED'}
        left.append(sorted(o.name for o in bpy.data.objects))
    assert left[0] == left[1] == ["other"], left


def test_bounding_box_gives_back_the_display_by_either_entry():
    for back in (lambda: bpy.ops.allset.object_display(kind='NO_BBOX'), bpy.ops.allset.mm_bounding_box):
        _clear()
        bpy.ops.mesh.primitive_cube_add()
        ob = bpy.context.active_object
        ob.display_type = 'WIRE'
        bpy.ops.allset.object_display(kind='BBOX')
        assert ob.display_type == 'BOUNDS'
        back()
        assert ob.display_type == 'WIRE'
