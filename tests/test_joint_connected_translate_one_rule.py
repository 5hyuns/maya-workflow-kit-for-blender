"""A child joint's Translate moves it, like Maya, where a joint's Translate is a plain channel: the script command
setAttr, the Channel Box field and keys on Translate all move a child joint of a chain made by the script command
joint (each new joint sits on its parent's end) the same way they move a root joint, and the joint's subtree comes
along. The Move tool on a child joint of a skinned skeleton (Pose) moves it too, and so does a Translate curve that
came another way (written straight onto the bone, as the Graph Editor or an import does). A chain whose joints get no
Translate stays as it was made.

A value typed in a field frees the joint from a one-shot timer once no tool runs (``joint_free.flush``, run here as
that timer would); a script command frees it before it returns."""
from importlib import import_module

import bpy
from mathutils import Vector

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
joint_free = import_module(kit.MODULE + ".operators.joint_free")

POINTS = [(0, 0, 0), (2, 0, 0), (4, 0, 0)]


def _clean():
    if bpy.context.object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.scene.allset_auto_key = False
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for coll in (bpy.data.actions, bpy.data.armatures, bpy.data.meshes):
        for d in list(coll):
            coll.remove(d)
    bpy.context.scene.frame_set(1)
    cb.set_selected_channels([])


def _chain():
    _clean()
    cmds.select(clear=True)
    for p in POINTS:
        cmds.joint(p=p)
    arm = bpy.context.object
    assert arm.data.bones["joint2"].parent is not None
    return arm


def _tick():
    """The one-shot timer ``joint_free.request`` starts (background Blender runs no timers inside a script)."""
    assert joint_free.flush(bpy.context)


def _connected(arm, name):
    return arm.data.bones[name].use_connect


def _ws(name):
    bpy.context.view_layer.update()
    return Vector(cmds.xform(name, q=True, ws=True, t=True))


def _pick(arm, name):
    if bpy.context.mode != 'POSE':
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode='POSE')
    pb = arm.pose.bones[name]
    for b in arm.pose.bones:
        cb.set_bone_selected(b, b == pb)
    arm.data.bones.active = pb.bone
    return arm.pose.bones[name]


def _moved(before, after, by, what):
    assert (after - before - Vector(by)).length < 1e-4, (what, tuple(before), tuple(after))


def test_setattr_moves_a_child_joint():
    _chain()
    j2, j3 = _ws("joint2"), _ws("joint3")
    cmds.setAttr("joint2.translateX", 3.0)
    assert abs(cmds.getAttr("joint2.translateX") - 3.0) < 1e-4
    _moved(j2, _ws("joint2"), (1, 0, 0), "joint2")
    _moved(j3, _ws("joint3"), (1, 0, 0), "joint3 follows")
    cmds.setAttr("joint2.translateY", 1.5)
    _moved(j2, _ws("joint2"), (1, 1.5, 0), "joint2 Y")


def test_channel_box_moves_a_child_joint():
    arm = _chain()
    j2 = _ws("joint2")
    pb = _pick(arm, "joint2")
    assert cb.enter_value(pb, "tx", cb.get_value(pb, "tx") + 1.0)
    _tick()
    _moved(j2, _ws("joint2"), (1, 0, 0), "Channel Box Translate X")


def test_keys_on_translate_move_a_child_joint():
    _chain()
    j2 = _ws("joint2")
    cmds.setKeyframe("joint2", at="translateX", t=1, v=2.0)
    cmds.setKeyframe("joint2", at="translateX", t=10, v=4.0)
    bpy.context.scene.frame_set(10)
    _moved(j2, _ws("joint2"), (2, 0, 0), "keyed Translate X at frame 10")
    bpy.context.scene.frame_set(1)
    _moved(j2, _ws("joint2"), (0, 0, 0), "keyed Translate X at frame 1")


def test_keys_set_from_typed_values_move_a_child_joint():
    arm = _chain()
    j2 = _ws("joint2")
    pb = _pick(arm, "joint2")
    cb.set_selected_channels(["tx"])
    bpy.ops.allset.cb_key_selected()
    bpy.context.scene.frame_set(10)
    cb.enter_value(pb, "tx", cb.get_value(pb, "tx") + 2.0)
    bpy.ops.allset.cb_key_selected()
    _tick()
    bpy.context.scene.frame_set(1)
    _moved(j2, _ws("joint2"), (0, 0, 0), "frame 1")
    bpy.context.scene.frame_set(10)
    _moved(j2, _ws("joint2"), (2, 0, 0), "frame 10")


def test_a_root_joint_moves_the_same_way():
    """The rule the child joint follows: a root joint's Translate moves it."""
    _chain()
    j1 = _ws("joint1")
    cmds.setAttr("joint1.translateX", 1.0)
    _moved(j1, _ws("joint1"), (1, 0, 0), "root joint")


def test_move_tool_moves_a_skinned_child_joint():
    js = import_module(kit.MODULE + ".operators.joint_selection")
    skin = import_module(kit.MODULE + ".operators.skin")
    arm = _chain()
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(2.0, 0.0, 0.0))
    mesh = bpy.context.active_object
    skin.bind_skin(bpy.context, arm, [mesh])
    for o in bpy.context.selected_objects:
        o.select_set(False)
    assert js.is_skinned(arm) and js.joint_mode(arm) == 'POSE'
    orig = js.move_tool_active
    js.move_tool_active = lambda context: True      # background Blender has no tool keymaps
    try:
        js.select(bpy.context, arm, "joint2")
        assert arm.mode == 'POSE'
        js.sync_tool_mode(bpy.context)              # the tool watch
    finally:
        js.move_tool_active = orig
    assert arm.mode == 'POSE' and cb.bone_selected(arm.pose.bones["joint2"])
    j2, j3 = _ws("joint2"), _ws("joint3")
    bpy.ops.transform.translate(value=(0.0, 0.0, 1.0))      # world Z, which xform reads as Z (the kit's Z-up axes)
    _moved(j2, _ws("joint2"), (0, 0, 1), "Move tool")
    _moved(j3, _ws("joint3"), (0, 0, 1), "Move tool, joint3 follows")


def test_a_curve_written_another_way_moves_a_child_joint():
    """A location curve put straight on the bone (Graph Editor, import): the action change frees the joint."""
    arm = _chain()
    j2 = _ws("joint2")
    pb = arm.pose.bones["joint2"]
    assert pb.keyframe_insert("location", index=1, frame=1)
    pb.location[1] = 1.0
    assert pb.keyframe_insert("location", index=1, frame=10)
    bpy.context.view_layer.update()
    assert "joint2" in joint_free.pending().get(arm.name, ()), joint_free.pending()     # the action change
    joint_free._on_load()          # file load and undo look the same way
    _tick()
    bpy.context.scene.frame_set(10)
    after = _ws("joint2")
    assert (after - j2).length > 0.5, ("curve", tuple(j2), tuple(after))


def test_a_chain_without_translate_stays_connected():
    arm = _chain()
    pb = _pick(arm, "joint2")
    cb.enter_value(pb, "rz", 30.0)
    _tick()
    assert _connected(arm, "joint2") and _connected(arm, "joint3")
    cmds.setAttr("joint2.translateX", 3.0)
    assert not _connected(arm, "joint2") and _connected(arm, "joint3")


def test_a_freed_joint_keeps_its_place_and_frames():
    """Freeing changes nothing but the Translate's effect: the rest, the Rotate and the other joints stay."""
    arm = _chain()
    rest = {b.name: b.matrix_local.copy() for b in arm.data.bones}
    cmds.setAttr("joint2.rotateZ", 20.0)
    r = cmds.getAttr("joint2.rotate")[0]
    cmds.setAttr("joint2.translateX", 2.5)
    for b in arm.data.bones:
        d = max(abs(x - y) for ra, rb in zip(rest[b.name], b.matrix_local) for x, y in zip(ra, rb))
        assert d < 1e-5, (b.name, d)
    assert max(abs(x - y) for x, y in zip(r, cmds.getAttr("joint2.rotate")[0])) < 1e-4
    assert abs(cmds.getAttr("joint2.translateX") - 2.5) < 1e-4
