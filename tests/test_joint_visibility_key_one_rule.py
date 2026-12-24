"""One rule for a joint's Visibility channel: it is its pose bone's hide flag (``cb_nodes.channel_prop``, curve
``pose.bones["joint1"].hide`` on the armature object) and, like Maya, it is keyable. Every way to key a joint
(the S key, Key > Set Key, Channel Box Key Selected on the Visibility row, Key All Keyable, the script command
setKeyframe with and without -attribute) keys it the same way: one key on joint1's Visibility, the other nine
channels too where every keyable channel is keyed, none on the child joint. A Visibility key holds its value until
the next key (stepped), and 1 = shown. The readers agree: getAttr -keyable, keyframe -query, getAttr -time, the
Channel Box key state, the Graph Editor's attribute name, cutKey and Channel Box Delete Selected.

A hidden joint also hides the joints below it without changing their own Visibility, and the Joint Tool does not
pick a joint that is not drawn."""

from importlib import import_module
from types import SimpleNamespace

import bpy
from mathutils import Matrix, Vector

import kit


def _mod(name):
    return import_module(kit.MODULE + "." + name)


cmds = _mod("command_line.cmds_shim")
cb = _mod("ui.channel_box")
compat = _mod("compat")
gc = _mod("ui.graph_channels")
joints = _mod("operators.joints")
js = _mod("operators.joint_selection")
lj = _mod("ui.layer_joints")

PATH = 'pose.bones["joint1"].hide'


def _object_mode():
    if bpy.context.active_object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')


def _clear():
    _object_mode()
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for arm in list(bpy.data.armatures):
        bpy.data.armatures.remove(arm)
    for act in list(bpy.data.actions):
        bpy.data.actions.remove(act)


def _scene():
    """joint1 > joint2 (kit Create Joints and one more joint), Pose Mode, joint1 picked, time 1."""
    _clear()
    us = bpy.context.scene.unit_settings
    us.system, us.scale_length, us.length_unit, us.system_rotation = 'METRIC', 1.0, 'CENTIMETERS', 'DEGREES'
    assert bpy.ops.allset.create(kind='JOINT') == {'FINISHED'}
    arm = bpy.context.active_object
    bpy.ops.object.mode_set(mode='EDIT')
    prev = arm.data.edit_bones["joint1"]
    eb = arm.data.edit_bones.new("joint2")
    eb.head, eb.tail = prev.tail, prev.tail + (prev.tail - prev.head)
    eb.parent, eb.use_connect = prev, True
    bpy.ops.object.mode_set(mode='POSE')
    for pb in arm.pose.bones:
        pb.rotation_mode = 'XYZ'
        cb.set_bone_selected(pb, pb.name == "joint1")
    arm.data.bones.active = arm.data.bones["joint1"]
    cb.set_selected_channels(["v"])
    bpy.context.scene.frame_set(1)
    return arm


def _curves(arm):
    fcs = compat.id_fcurve_collection(arm)
    return [] if fcs is None else list(fcs)


def _ok(res):
    assert res & {'FINISHED', 'RUNNING_MODAL'}, res


def _s_key(_arm):
    km = kit.maya_kc().keymaps["Pose"]
    k = next(k for k in km.keymap_items if k.active and k.idname == "allset.set_key" and k.type == 'S'
             and not (k.ctrl or k.shift or k.alt or k.oskey))
    group, name = k.idname.split(".")
    _ok(getattr(getattr(bpy.ops, group), name)('EXEC_DEFAULT'))


# entry -> (run, Visibility only): Key Selected and setKeyframe -attribute v key the Visibility channel alone
ENTRIES = {
    "S": (_s_key, False),
    "Key > Set Key": (lambda _a: _ok(bpy.ops.allset.menu_item(item="Key/Set Key")), False),
    "Channel Box Key Selected (Visibility row)": (lambda _a: _ok(bpy.ops.allset.cb_key_selected()), True),
    "Channel Box Key All Keyable": (lambda _a: _ok(bpy.ops.allset.cb_key_all()), False),
    "script setKeyframe": (lambda _a: cmds.setKeyframe("joint1"), False),
    "script setKeyframe -attribute v": (lambda _a: cmds.setKeyframe("joint1", at="v"), True),
    "script setKeyframe joint1.visibility": (lambda _a: cmds.setKeyframe("joint1.visibility"), True),
}


def _result(arm):
    curves = _curves(arm)
    vis = [fc for fc in curves if fc.data_path == PATH]
    return SimpleNamespace(
        vis=[(round(kp.co.x, 3), kp.co.y, kp.interpolation) for fc in vis for kp in fc.keyframe_points],
        joint1=len([fc for fc in curves if fc.data_path.startswith('pose.bones["joint1"]')]),
        joint2=[fc.data_path for fc in curves if fc.data_path.startswith('pose.bones["joint2"]')])


def test_visibility_is_keyable():
    arm = _scene()
    pb = arm.pose.bones["joint1"]
    assert cb.is_keyable(pb, "v")
    assert cb.full_path(pb, "hide_viewport") == PATH
    assert cmds.getAttr("joint1.v", keyable=True) is True
    assert "v" in _mod("operators.time_keys").keyable_channels(pb)
    _clear()


def test_every_key_entry_keys_visibility_alike():
    bad = []
    for name, (run, alone) in ENTRIES.items():
        arm = _scene()
        run(arm)
        got = _result(arm)
        # one key at frame 1, joint1 shown (hide 0), stepped; joint1 = Visibility alone or all ten channels
        want = SimpleNamespace(vis=[(1.0, 0.0, 'CONSTANT')], joint1=1 if alone else 10, joint2=[])
        if vars(got) != vars(want):
            bad.append((name, vars(got)))
    _clear()
    for b in bad:
        print("DIFF", b)
    assert not bad, bad


def _two_keys():
    """joint1 Visibility keyed 0 at frame 1, 1 at frame 10 with the script command setKeyframe."""
    arm = _scene()
    assert cmds.setKeyframe("joint1", at="v", t=1, v=0) == 1
    assert cmds.setKeyframe("joint1", at="v", t=10, v=1) == 1
    return arm


def test_keys_step_and_one_is_shown():
    arm = _two_keys()
    pb = arm.pose.bones["joint1"]
    (fc,) = [c for c in _curves(arm) if c.data_path == PATH]
    assert [(kp.co.x, kp.co.y) for kp in fc.keyframe_points] == [(1.0, 1.0), (10.0, 0.0)]
    assert all(kp.interpolation == 'CONSTANT' for kp in fc.keyframe_points)
    assert [bool(v) for v in cmds.keyframe("joint1.v", q=True, vc=True)] == [False, True]
    for frame, shown in ((1, False), (5, False), (9, False), (10, True), (12, True)):
        assert cmds.getAttr("joint1.v", t=frame) is shown, frame
        bpy.context.scene.frame_set(frame)
        assert compat.bone_hidden(pb) is (not shown), frame
        assert cb.get_value(pb, "v") is shown and cmds.getAttr("joint1.v") is shown, frame
    bpy.context.scene.frame_set(10)
    assert cb.channel_state(pb, "v") == 'KEYED'
    bpy.context.scene.frame_set(5)
    assert cb.channel_state(pb, "v") == 'ANIMATED'
    assert gc.attr_label(fc) == "Visibility"
    # the Graph Editor lists it after Translate / Rotate / Scale, like Maya's attribute order
    assert cmds.setKeyframe("joint1", at="tx", t=1) == 1
    names = [gc.attr_label(c) for c in gc.maya_order(_curves(arm))]
    assert names == ["Translate X", "Visibility"], names
    _clear()


def test_cut_and_delete_selected_remove_the_curve():
    arm = _two_keys()
    assert cmds.cutKey("joint1.v")
    assert not [c for c in _curves(arm) if c.data_path == PATH]
    arm = _two_keys()
    bpy.context.scene.frame_set(10)         # joint1 shown (a hidden joint is no Channel Box node)
    _ok(bpy.ops.allset.cb_delete_keys())
    assert not [c for c in _curves(arm) if c.data_path == PATH]
    _clear()


# --- a hidden joint hides the joints below it ----------------------------------------------------------------------

def _front_view():
    """Front orthographic region 200 x 100: world (x, z) -> (100 + 20 x, 50 + 20 z) px."""
    view = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, -10), (0, 0, 0, 1)))
    proj = Matrix(((0.2, 0, 0, 0), (0, 0.4, 0, 0), (0, 0, -0.01, 0), (0, 0, 0, 1)))
    rv3d = SimpleNamespace(perspective_matrix=proj @ view, is_perspective=False, view_perspective='ORTHO',
                           view_rotation=Matrix.Identity(3).to_quaternion())
    region = SimpleNamespace(width=200, height=100, as_pointer=lambda: 1)
    return SimpleNamespace(region_data=rv3d, region=region, space_data=None, window=None, scene=bpy.context.scene,
                           evaluated_depsgraph_get=bpy.context.evaluated_depsgraph_get)


def _chain():
    """A kit skeleton joint1 (origin) > joint2 (0, 0, 2), Pose Mode, joint2 picked."""
    _clear()
    arm = joints.new_skeleton(bpy.context)
    j1 = joints.add_joint(arm, Vector((0.0, 0.0, 0.0)), None, length=0.5)
    j2 = joints.add_joint(arm, Vector((0.0, 0.0, 2.0)), j1, length=0.5)
    joints.finish(bpy.context, arm, [j1, j2])
    if bpy.context.mode != 'POSE':
        bpy.ops.object.mode_set(mode='POSE')
    for pb in arm.pose.bones:
        cb.set_bone_selected(pb, pb.name == j2)
    arm.data.bones.active = arm.data.bones[j2]
    bpy.context.view_layer.update()
    return arm, j1, j2


def _child_seen(arm, j2):
    """What each reader says of joint2: (drawn by the kit, picked in the view, picked by the Joint Tool)."""
    v = _front_view()
    found = joints.pick_branch_joint(v.region, v.region_data, [arm], (100, 90), 10)
    return (not lj.hidden(arm, j2), js.pick(v, arm, (100, 90), 6) == j2,
            found is not None and found[1] == j2)


def test_hidden_parent_hides_the_child_and_keeps_its_visibility():
    for how in ("Channel Box", "script setAttr"):
        arm, j1, j2 = _chain()
        assert _child_seen(arm, j2) == (True, True, True), how
        if how == "Channel Box":
            cb.set_value(arm.pose.bones[j1], "v", False)
        else:
            cmds.setAttr(j1 + ".v", 0)
        assert _child_seen(arm, j2) == (False, False, False), (how, _child_seen(arm, j2))
        # the child's own Visibility stays on, like Maya
        assert cmds.getAttr(j2 + ".v") is True and not compat.bone_hidden(arm.pose.bones[j2]), how
        cb.set_value(arm.pose.bones[j1], "v", True)
        assert _child_seen(arm, j2) == (True, True, True), how
    _clear()
