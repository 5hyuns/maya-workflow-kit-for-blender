"""Auto Key when one entry writes several channels: every written channel that has keys gets a key at the current
frame, whichever entry wrote them and however many nodes are picked. The cube pCube1 (or the joints) has keys at frame
1, the current frame is 10; the values must still be there after the frame went to 9 and back.

A channel without keys, a locked channel, a channel with a driver and a channel whose value was changed earlier with
Auto Key off get none, also when another entry follows on a channel that has no keys.

Every test is listed once: in ``BY_THE_RULE`` or, with a word on what it is about, in ``KIT_RULE``.

Hard scenes in here: several objects, a locked channel, quaternion rotation, joints in Pose mode, an animation layer.
Left out, because the entry settles them before Auto Key gets the node and its channels: a hidden object, the active
object out of the selection (which nodes are written), a moved pivot, a parent, another length unit (which value is
written). Left out for other reasons: a constraint (``test_issue329_autokey_weights`` and the constraint tests have
the keys of constrained nodes), a skeleton in Edit mode (its fields move the joint itself, not a keyed channel)."""

import math
from importlib import import_module
from types import SimpleNamespace

import bpy

import hard_scenes as hs
import kit

cb = hs.cb
cmds = hs.cmds
cb_drag = import_module(kit.MODULE + ".ui.cb_drag")
cb_slider = import_module(kit.MODULE + ".ui.cb_slider")
fields = import_module(kit.MODULE + ".ui.attribute_fields")
input_line = import_module(kit.MODULE + ".ui.input_line")
auto_key = import_module(kit.MODULE + ".operators.auto_key")

BY_THE_RULE = {
    "test_one_channel_keys_only_that_channel",
    "test_auto_key_off_keys_nothing",
}
_SEVERAL = "one entry writes several channels"
_JOINT = "a joint's channel and the bone curve it is kept on"
_NOT_ASKED = "a value nobody keyed stays without a key after the next entry"
_DRIVEN = "a value given to a channel that has keys and a driver"
KIT_RULE = {
    "test_every_written_channel_of_a_cube_is_keyed": _SEVERAL,
    "test_every_written_channel_of_several_cubes_is_keyed": _SEVERAL,
    "test_channels_of_different_kinds_written_together": _SEVERAL,
    "test_a_channel_without_keys_gets_none": _SEVERAL,
    "test_a_locked_channel_gets_none": _SEVERAL,
    "test_quaternion_rotation_is_keyed_whole": _SEVERAL,
    "test_every_written_channel_of_a_joint_is_keyed": _SEVERAL,
    "test_every_picked_joint_is_keyed": _SEVERAL,
    "test_creation_node_rows_written_together": _SEVERAL,
    "test_deformer_rows_written_together": _SEVERAL,
    "test_custom_attributes_written_together": _SEVERAL,
    "test_shape_rows_written_together": _SEVERAL,
    "test_layered_channels_written_together": _SEVERAL,
    "test_one_channel_of_a_joint_keys_only_its_curve": _JOINT,
    "test_a_value_set_before_auto_key_came_on_gets_no_key": _NOT_ASKED,
    "test_an_entry_on_a_channel_without_keys_keys_nothing_else": _NOT_ASKED,
    "test_an_entry_on_one_joint_keys_no_other_joint": _NOT_ASKED,
    "test_a_channel_held_by_a_time_slider_drag_gets_no_key": _NOT_ASKED,
    "test_a_layered_channel_changed_before_gets_no_key": _NOT_ASKED,
    "test_a_channel_with_a_driver_gets_no_key": _NOT_ASKED,
    "test_a_layered_channel_with_a_driver_gets_no_key": _NOT_ASKED,
    "test_a_value_given_to_a_channel_with_a_driver_is_keyed": _DRIVEN,
    "test_entries_that_name_a_channel_with_a_working_driver": _DRIVEN,
}

THREE = ("tx", "ty", "tz")
BOTH = [1, 10]      # a key at frame 1 (the scene's) and one at frame 10 (Auto Key's)


def test_every_test_is_listed_once():
    tests = {name for name in globals() if name.startswith("test_")} - {"test_every_test_is_listed_once"}
    assert tests == BY_THE_RULE | set(KIT_RULE), tests ^ (BY_THE_RULE | set(KIT_RULE))
    assert not BY_THE_RULE & set(KIT_RULE)


# --- the entries: each gives the channels ``keys`` of every picked node the value ``value`` (display units) ----------

def typed(keys, value):
    cb.set_selected_channels(list(keys))
    assert cb.apply_entry(keys[0], str(value))


def typed_relative(keys, value):
    """+= in one of the picked fields: the channels hold 0 before."""
    cb.set_selected_channels(list(keys))
    assert cb.apply_entry(keys[0], f"+={value}")


def _raw(key, value):
    return math.radians(value) if key in ("rx", "ry", "rz") else value


def _drag(keys, value):
    """{(node, channel): start value} of the picked nodes, the channels written like a drag writes them."""
    starts = {(ob, key): cb.get_value(ob, key) for key in keys for ob in cb.targets(bpy.context)}
    for ob, key in starts:
        cb.set_value(ob, key, _raw(key, value))
    return starts


def field_drag(keys, value):
    """A left drag across a value field, let go."""
    scene = bpy.context.scene
    op = SimpleNamespace(_held={}, _scene=scene, _frame=scene.frame_current, _restore=lambda: None,
                         _starts={pair: (start, None) for pair, start in _drag(keys, value).items()})
    assert cb_drag.ALLSET_OT_cb_field_drag._confirm(op, bpy.context) == {'FINISHED'}


def view_drag(keys, value):
    """A middle drag in the view with the channels picked (the virtual slider), let go."""
    op = SimpleNamespace(_finished=False, _held={}, _nodes={}, _node_starts={}, _starts=_drag(keys, value),
                         _header=lambda *_a: None, _window=bpy.context.window)
    cb_slider.ALLSET_OT_cb_virtual_slider._finish(op, bpy.context)


def paste_values(keys, value):
    """Copy / Paste Selected Attribute Values."""
    menus = import_module(kit.MODULE + ".ui.cb_menus")
    menus._values_clipboard.clear()
    menus._values_clipboard.update({key: _raw(key, value) for key in keys})
    assert bpy.ops.allset.cb_paste_attr_values('EXEC_DEFAULT', True) == {'FINISHED'}


def status_line(keys, value):
    """The Status Line's X / Y / Z fields, Absolute Transform (the Move tool)."""
    assert input_line.transform(bpy.context, [str(value)] * 3, False)


def attribute_editor(keys, value):
    """The Attribute Editor's vector field, its three numbers changed and let go together."""
    for ob in cb.targets(bpy.context):
        three = [fields.NumericField(ob, cb.channel_path(key)[0], cb.channel_path(key)[1]) for key in keys]
        for field, key in zip(three, keys):
            field.write(_raw(key, value))
        for field in three:
            field.confirm(bpy.context)


def _names():
    return [ob.name for ob in cb.targets(bpy.context)]


def set_attr_each(keys, value):
    for name in _names():
        for key in keys:
            cmds.setAttr(f"{name}.{key}", value)


def set_attr_compound(keys, value):
    for name in _names():
        cmds.setAttr(f"{name}.{keys[0][0]}", value, value, value)


def transform_command(keys, value):
    """move / rotate / scale -absolute on every picked node at once."""
    {"t": cmds.move, "r": cmds.rotate, "s": cmds.scale}[keys[0][0]](value, value, value, *_names(), a=True)


def xform(keys, value):
    flag = {"t": "t", "r": "ro", "s": "s"}[keys[0][0]]
    cmds.xform(*_names(), **{flag: (value, value, value)})


CHANNEL_BOX = (typed, typed_relative, field_drag, view_drag, paste_values)
ALL = CHANNEL_BOX + (status_line, attribute_editor, set_attr_each, set_attr_compound, transform_command, xform)


# --- the scenes ------------------------------------------------------------------------------------------------------

def at_ten(auto=True):
    scene = bpy.context.scene
    scene.frame_set(10)
    scene.allset_auto_key = auto


def cubes(names=("pCube1",), keyed=THREE):
    """Cubes at 0 0 0 with ``keyed`` keyed at frame 1, all picked; frame 10, Auto Key on."""
    hs.reset()
    obs = [hs.cube(name, t=(0, 0, 0), r=(0, 0, 0)) for name in names]
    for ob in obs:
        for key in keyed:
            assert cb.keyframe(ob, key)
    hs.pick(*obs)
    at_ten()
    return obs


def settle():
    """What runs after an entry in the UI: the update, then Auto Key's own look at the changed nodes."""
    bpy.context.view_layer.update()
    auto_key._flush()


def times(ident):
    """{(data path, index): key frames} of every curve of ``ident``."""
    return {(fc.data_path, fc.array_index): [round(k.co.x) for k in fc.keyframe_points]
            for fc in kit.fcurves(ident) or ()}


def back():
    scene = bpy.context.scene
    scene.frame_set(9)
    scene.frame_set(10)


def shown(ob, keys):
    """Channel values in display units."""
    return tuple(round(math.degrees(cb.get_value(ob, k)) if k[0] == "r" else cb.get_value(ob, k), 3) for k in keys)


# --- objects ---------------------------------------------------------------------------------------------------------

def test_every_written_channel_of_a_cube_is_keyed():
    for entry in ALL:
        ob, = cubes()
        entry(THREE, 5)
        settle()
        got = times(ob)
        assert got == {("location", 0): BOTH, ("location", 1): BOTH, ("location", 2): BOTH}, (entry.__name__, got)
        back()
        assert shown(ob, THREE) == (5.0, 5.0, 5.0), (entry.__name__, shown(ob, THREE))


def test_every_written_channel_of_several_cubes_is_keyed():
    for entry in ALL:
        obs = cubes(("pCube1", "pCube2"))
        entry(THREE, 5)
        settle()
        back()
        for ob in obs:
            got = times(ob)
            assert got == {("location", 0): BOTH, ("location", 1): BOTH, ("location", 2): BOTH}, (
                entry.__name__, ob.name, got)
            assert shown(ob, THREE) == (5.0, 5.0, 5.0), (entry.__name__, ob.name, shown(ob, THREE))


def test_one_channel_keys_only_that_channel():
    for entry in CHANNEL_BOX + (set_attr_each,):
        obs = cubes(("pCube1", "pCube2"))
        entry(("ty",), 5)
        settle()
        for ob in obs:
            got = times(ob)
            assert got == {("location", 0): [1], ("location", 1): BOTH, ("location", 2): [1]}, (
                entry.__name__, ob.name, got)
        back()
        assert [shown(ob, THREE) for ob in obs] == [(0.0, 5.0, 0.0)] * 2, entry.__name__


def test_channels_of_different_kinds_written_together():
    keys = ("ty", "rx", "rz", "sx")
    for entry in (typed, field_drag, view_drag, paste_values, set_attr_each):
        ob, = cubes(keyed=keys)
        entry(keys, 5)
        settle()
        got = times(ob)
        assert got == {("location", 1): BOTH, ("rotation_euler", 0): BOTH, ("rotation_euler", 2): BOTH,
                       ("scale", 0): BOTH}, (entry.__name__, got)
        back()
        assert shown(ob, keys) == (5.0, 5.0, 5.0, 5.0), (entry.__name__, shown(ob, keys))


def test_a_channel_without_keys_gets_none():
    for entry in ALL:
        ob, = cubes(keyed=("ty", "tz"))
        entry(THREE, 5)
        settle()
        got = times(ob)
        assert got == {("location", 1): BOTH, ("location", 2): BOTH}, (entry.__name__, got)


def test_a_locked_channel_gets_none():
    for entry in (typed, typed_relative, paste_values, status_line, transform_command, xform):
        ob, = cubes()
        cmds.setAttr("pCube1.ty", lock=True)
        entry(THREE, 5)
        settle()
        got = times(ob)
        assert got == {("location", 0): BOTH, ("location", 1): [1], ("location", 2): BOTH}, (entry.__name__, got)
        assert shown(ob, THREE) == (5.0, 0.0, 5.0), (entry.__name__, shown(ob, THREE))


def test_auto_key_off_keys_nothing():
    for entry in ALL:
        ob, = cubes()
        bpy.context.scene.allset_auto_key = False
        entry(THREE, 5)
        settle()
        got = times(ob)
        assert got == {("location", 0): [1], ("location", 1): [1], ("location", 2): [1]}, (entry.__name__, got)


def test_a_value_set_before_auto_key_came_on_gets_no_key():
    """Translate Z was moved to 7 with Auto Key off; X and Y are written with it on."""
    for entry in (typed, typed_relative, field_drag, view_drag, paste_values, set_attr_each):
        ob, = cubes()
        scene = bpy.context.scene
        scene.allset_auto_key = False
        cb.set_value(ob, "tz", 7.0)
        bpy.context.view_layer.update()
        scene.allset_auto_key = True
        entry(("tx", "ty"), 5)
        settle()
        got = times(ob)
        assert got == {("location", 0): BOTH, ("location", 1): BOTH, ("location", 2): [1]}, (entry.__name__, got)


def changed_with_auto_key_off(node, key, raw):
    """``key`` of ``node`` gets ``raw`` with Auto Key off, then Auto Key comes on."""
    scene = bpy.context.scene
    scene.allset_auto_key = False
    cb.set_value(node, key, raw)
    bpy.context.view_layer.update()
    scene.allset_auto_key = True


def settle_twice():
    settle()
    settle()


# an entry on channels of the cube that have no keys: (name, entry, channels)
UNKEYED = tuple((f"{entry.__name__} {' '.join(keys)}", entry, keys) for entry, keys in (
    (typed, ("sx",)), (typed, ("sx", "sy", "sz")), (typed, ("ry",)), (field_drag, ("sx",)), (view_drag, ("sx",)),
    (set_attr_each, ("sx",))))


def test_an_entry_on_a_channel_without_keys_keys_nothing_else():
    """Translate Y was moved to 7 with Auto Key off; Translate X is typed (keyed), then a channel without keys."""
    failed = []
    for name, entry, keys in UNKEYED:
        ob, = cubes()
        changed_with_auto_key_off(ob, "ty", 7.0)
        typed(("tx",), 5)
        settle_twice()
        entry(keys, 2)
        settle_twice()
        got = times(ob)
        if got != {("location", 0): BOTH, ("location", 1): [1], ("location", 2): [1]}:
            failed.append((name, got))
    assert not failed, failed


def test_a_channel_held_by_a_time_slider_drag_gets_no_key():
    """Translate Y goes 0 -> 9 from frame 1 to 19. A middle drag on the Time Slider from frame 1 to 10 holds it at 0
    (its curve gives another value there); Translate X typed, then Scale X (no keys)."""
    time_hold = import_module(kit.MODULE + ".operators.time_hold")
    ob, = cubes()
    scene = bpy.context.scene
    scene.allset_auto_key = False
    scene.frame_set(19)
    ob.location.y = 9.0
    assert cb.keyframe(ob, "ty")
    scene.frame_set(1)
    scene.allset_auto_key = True
    time_hold.move_time(scene, 10, time_hold.snapshot())
    settle_twice()
    assert shown(ob, ("ty",)) == (0.0,)
    for key in ("tx", "sx"):
        typed((key,), 5)
        settle_twice()
    got = times(ob)
    assert got == {("location", 0): BOTH, ("location", 1): [1, 19], ("location", 2): [1]}, got


def moved_in_view(axis):
    """The cube moved along ``axis`` (0 = X) to 4 by a transform in the view."""
    ob = bpy.data.objects["pCube1"]
    ob.location[axis] = 4.0
    ob.update_tag()


def drive_ty(ob, expression="3.0"):
    """A driver on the cube's Translate Y, evaluated once after a time change. Returns its curve."""
    drv = ob.driver_add("location", 1)
    drv.driver.expression = expression
    back()
    bpy.context.view_layer.update()
    return drv


# changes of the cube's Translate X or Scale X (Scale X has no keys)
OTHERS = (("Scale X typed", lambda: typed(("sx",), 2)), ("moved along X in the view", lambda: moved_in_view(0)))


def test_a_channel_with_a_driver_gets_no_key():
    """Translate Y has keys and a driver that gives 3; another channel changes."""
    failed = []
    for (name, change), x in zip(OTHERS, ([1], BOTH)):
        ob, = cubes()
        drive_ty(ob)
        assert shown(ob, ("ty",)) == (3.0,), shown(ob, ("ty",))
        change()
        settle_twice()
        got = times(ob)
        if got != {("location", 0): x, ("location", 1): [1], ("location", 2): [1]}:
            failed.append((name, got))
    assert not failed, failed


def test_a_layered_channel_with_a_driver_gets_no_key():
    """The same in AnimLayer1, with keys on Translate X and Y there."""
    failed = []
    for (name, change), x in zip(OTHERS, ([1], BOTH)):
        hs.build(hs.layer)
        ob = bpy.data.objects["pCube1"]
        for key in ("tx", "ty"):
            assert cb.keyframe(ob, key)
        at_ten()
        drive_ty(ob)
        assert shown(ob, ("ty",)) == (3.0,), shown(ob, ("ty",))
        change()
        settle_twice()
        got = {n: [k[0] for k in keys] for n, keys in hs.curves(handles=False).items()}
        if got != {"AnimLayer1_pCube1|location[0]": x, "AnimLayer1_pCube1|location[1]": [1],
                   "pCube1Action|location[0]": BOTH}:
            failed.append((name, got))
    assert not failed, failed


def test_a_value_given_to_a_channel_with_a_driver_is_keyed():
    """Translate Y with keys and a driver. A muted driver, or one that fails, gives no value: the channel is keyed like
    one without a driver. A working driver: 5 typed on the channel itself is keyed too (the entry named it). setAttr
    refuses a channel with a driver."""
    def ty_typed():
        typed(("ty",), 5)

    def ty_moved():
        moved_in_view(1)
    failed = []
    for driver, changes in (("muted", ((ty_typed, 5.0), (ty_moved, 4.0))),
                            ("failing", ((ty_typed, 5.0), (ty_moved, 4.0))),
                            ("working", ((ty_typed, 5.0),))):
        for change, value in changes:
            ob, = cubes()
            drv = drive_ty(ob, "no_such_name" if driver == "failing" else "3.0")
            if driver == "muted":
                drv.mute = True
                back()
            assert drv.driver.is_valid == (driver != "failing"), driver
            change()
            settle_twice()
            curve = next(fc for fc in kit.fcurves(ob) if fc.array_index == 1)
            got = [(round(k.co.x), round(k.co.y, 3)) for k in curve.keyframe_points]
            if got != [(1, 0.0), (10, value)]:
                failed.append((driver, change.__name__, got))
    assert not failed, failed


# Known difference from 0.35.1, which set a key here: these entries hand Auto Key the node without naming the channel, so
# a channel with a working driver counts as not moved. The key held 5 from the Attribute Editor and the driver's own 3
# from the other three.
DRIVEN_NOT_NAMED = (attribute_editor, paste_values, transform_command, xform)


def test_entries_that_name_a_channel_with_a_working_driver():
    """Translate Y has keys and a driver that gives 3; 5 is given to Translate Y (``+=5`` gives 8)."""
    failed = []
    for entry, want in [(typed, [(1, 0.0), (10, 5.0)]), (typed_relative, [(1, 0.0), (10, 8.0)]),
                        (field_drag, [(1, 0.0), (10, 5.0)]), (view_drag, [(1, 0.0), (10, 5.0)]),
                        (status_line, [(1, 0.0), (10, 5.0)])] + [(e, [(1, 0.0)]) for e in DRIVEN_NOT_NAMED]:
        ob, = cubes()
        drive_ty(ob)
        entry(("ty",), 5)
        settle_twice()
        curve = next(fc for fc in kit.fcurves(ob) if fc.array_index == 1)
        got = [(round(k.co.x), round(k.co.y, 3)) for k in curve.keyframe_points]
        if got != want:
            failed.append((entry.__name__, got))
    assert not failed, failed


# --- a quaternion cube -----------------------------------------------------------------------------------------------

def test_quaternion_rotation_is_keyed_whole():
    for entry in (typed, field_drag, view_drag, paste_values, set_attr_compound):
        hs.reset()
        ob = hs.cube("pCube1", t=(0, 0, 0), r=(0, 0, 0))
        ob.rotation_mode = 'QUATERNION'
        assert cb.keyframe(ob, "rx") and cb.keyframe(ob, "ty")
        hs.pick(ob)
        at_ten()
        entry(("rx", "ry", "rz"), 30)
        settle()
        got = times(ob)
        assert got == {**{("rotation_quaternion", i): BOTH for i in range(4)}, ("location", 1): [1]}, (
            entry.__name__, got)
        back()
        assert shown(ob, ("rx", "ry", "rz")) == (30.0, 30.0, 30.0), (entry.__name__, shown(ob, ("rx", "ry", "rz")))


# --- joints: the curves of every joint of a skeleton are on one node ----------------------------------------------------

def joints(names, keys):
    """joint1 > joint2 > joint3 with ``keys`` of ``names`` keyed at frame 1 and ``names`` picked; frame 10."""
    hs.reset()
    arm = hs.chain()
    hs.pick_joint(arm, names[0])
    picked = [arm.pose.bones[n] for n in names]
    for pb in arm.pose.bones:
        cb.set_bone_selected(pb, pb in picked)
    for pb in picked:
        for key in keys:
            assert cb.keyframe(pb, key)
    at_ten()
    return arm, [arm.pose.bones[n] for n in names]


def joint_keyed(arm, pb, prop):
    got = times(arm)
    return [got.get((f'pose.bones["{pb.name}"].{prop}', i)) for i in range(3)]


def test_every_written_channel_of_a_joint_is_keyed():
    for prop, keys in (("location", THREE), ("rotation_euler", ("rx", "ry", "rz")), ("scale", ("sx", "sy", "sz"))):
        for entry in (typed, field_drag, view_drag, paste_values, set_attr_compound):
            arm, (pb,) = joints(("joint2",), keys)
            entry(keys, 5)
            settle()
            got = joint_keyed(arm, pb, prop)
            assert got == [BOTH] * 3, (entry.__name__, prop, got)
            back()
            assert shown(pb, keys) == (5.0, 5.0, 5.0), (entry.__name__, prop, shown(pb, keys))


def test_an_entry_on_one_joint_keys_no_other_joint():
    """joint2's Rotate Z was turned with Auto Key off; joint1's Rotate X is typed (keyed), then its Scale X (no
    keys)."""
    arm, (a, b) = joints(("joint1", "joint2"), ("rx", "ry", "rz"))
    settle()
    changed_with_auto_key_off(b, "rz", math.radians(40.0))
    hs.pick_joint(arm, "joint1")
    for key in ("rx", "sx"):
        typed((key,), 5)
        settle_twice()
    got = joint_keyed(arm, a, "rotation_euler"), joint_keyed(arm, b, "rotation_euler")
    assert got == ([BOTH, [1], [1]], [[1], [1], [1]]), got


def test_one_channel_of_a_joint_keys_only_its_curve():
    """joint1 turned by 10 20 30, all nine channels keyed: one written channel keys the bone curve it is kept on
    (joint1's axes are its bone's: X Y Z = 0 1 2) and leaves the other eight unkeyed."""
    nine = THREE + ("rx", "ry", "rz", "sx", "sy", "sz")
    for key, prop, index in (("tx", "location", 0), ("ry", "rotation_euler", 1), ("sz", "scale", 2)):
        for entry in (typed, field_drag, view_drag, paste_values, set_attr_each):
            arm, (pb,) = joints(("joint1",), ())
            for turn, value in (("rx", 10), ("ry", 20), ("rz", 30)):
                cb.set_value(pb, turn, math.radians(value))
            bpy.context.scene.frame_set(1)
            for k in nine:
                assert cb.keyframe(pb, k)
            at_ten()
            entry((key,), 5)
            settle()
            got = {p: joint_keyed(arm, pb, p) for p in ("location", "rotation_euler", "scale")}
            want = {p: [BOTH if (p, i) == (prop, index) else [1] for i in range(3)] for p in got}
            assert got == want, (entry.__name__, key, got)


def test_every_picked_joint_is_keyed():
    """One channel, or three, written on two joints of one skeleton."""
    for keys in (("rx",), ("rx", "ry", "rz")):
        entries = (typed, field_drag, view_drag, paste_values) + ((transform_command,) if len(keys) == 3 else ())
        for entry in entries:
            arm, (a, b) = joints(("joint1", "joint2"), ("rx", "ry", "rz"))
            entry(keys, 5)
            settle()
            back()
            want = (5.0, 0.0, 0.0) if len(keys) == 1 else (5.0, 5.0, 5.0)
            for pb in (a, b):
                got = shown(pb, ("rx", "ry", "rz"))
                assert got == want, (entry.__name__, keys, pb.name, got)


# --- other nodes -----------------------------------------------------------------------------------------------------

def test_creation_node_rows_written_together():
    """polyCube1 Width and Height keyed, Depth not."""
    rows = tuple(cb.HISTORY_PREFIX + n for n in ("width", "height", "depth"))
    for entry in (typed, field_drag, view_drag):
        hs.reset()
        ob = bpy.data.objects[cmds.polyCube()[0]]
        hs.pick(ob)
        assert bpy.ops.allset.cb_node_toggle(node="node:polyCube1") == {'FINISHED'}
        cmds.setKeyframe("polyCube1.width", t=1)
        cmds.setKeyframe("polyCube1.height", t=1)
        at_ten()
        entry(rows, 5)
        settle()
        got = sorted((path.split('"')[-2], t) for (path, _i), t in times(ob.data).items())
        assert got == [("height", BOTH), ("width", BOTH)], (entry.__name__, got)


def test_deformer_rows_written_together():
    """deltaMush1 Smoothing Iterations and Smoothing Step."""
    cb_inputs = import_module(kit.MODULE + ".ui.cb_inputs")
    for entry in (typed, field_drag, view_drag):
        hs.reset()
        ob = hs.cube("pCube1")
        hs.pick(ob)
        assert bpy.ops.allset.deformer(kind='DELTA_MUSH') == {'FINISHED'}
        found, md = cb_inputs.input_node("deltaMush1")
        rows = tuple(cb_inputs.input_channel(found, md, a) for a in ("smoothingIterations", "smoothingStep"))
        for key in rows:
            assert cb.keyframe(ob, key)
        at_ten()
        entry(rows, 1)
        settle()
        got = times(ob)
        assert sorted(got.values()) == [BOTH, BOTH], (entry.__name__, got)
        back()
        assert (md.iterations, round(md.factor, 3)) == (1, 1.0), (entry.__name__, md.iterations, md.factor)


def test_custom_attributes_written_together():
    for entry in (typed, field_drag, view_drag, paste_values):
        hs.reset()
        ob = hs.cube("pCube1")
        for name in ("a", "b", "c"):
            cmds.addAttr("pCube1", longName=name, attributeType="double", keyable=True)
        rows = tuple(cb.CUSTOM_PREFIX + n for n in "abc")
        for key in rows[:2]:
            assert cb.keyframe(ob, key)
        hs.pick(ob)
        at_ten()
        entry(rows, 5)
        settle()
        got = times(ob)
        assert got == {('["a"]', 0): BOTH, ('["b"]', 0): BOTH}, (entry.__name__, got)
        back()
        assert (ob["a"], ob["b"]) == (5.0, 5.0), entry.__name__


def test_shape_rows_written_together():
    """A point light's Power and Light Radius."""
    rows = tuple(cb.SHAPE_PREFIX + n for n in ("energy", "maya:lightRadius"))
    for entry in (typed, field_drag, view_drag):
        hs.reset()
        bpy.ops.object.light_add(type='POINT')
        ob = bpy.context.active_object
        hs.pick(ob)
        for key in rows:
            assert cb.has_channel(ob, key) and cb.keyframe(ob, key)
        at_ten()
        entry(rows, 5)
        settle()
        got = times(ob.data)
        assert got == {("energy", 0): BOTH, ("shadow_soft_size", 0): BOTH}, (entry.__name__, got)


# --- animation layers ------------------------------------------------------------------------------------------------

def test_layered_channels_written_together():
    """AnimLayer1 selected with keys on Translate X, Y and Z."""
    for entry in (typed, field_drag, view_drag, set_attr_compound):
        hs.build(hs.layer)
        ob = bpy.data.objects["pCube1"]
        for key in THREE:
            assert cb.keyframe(ob, key)
        at_ten()
        entry(THREE, 5)
        settle()
        got = {name: [(k[0], k[1]) for k in keys] for name, keys in hs.curves(handles=False).items()}
        assert got == {"AnimLayer1_pCube1|location[0]": [(1, 0.0), (10, -6.0)],       # over the base layer's 11
                       "AnimLayer1_pCube1|location[1]": [(1, 2.0), (10, 5.0)],
                       "AnimLayer1_pCube1|location[2]": [(1, 3.0), (10, 5.0)],
                       "pCube1Action|location[0]": [(1, 1.0), (10, 11.0)]}, (entry.__name__, got)
        back()
        assert shown(ob, THREE) == (5.0, 5.0, 5.0), (entry.__name__, shown(ob, THREE))


def test_a_layered_channel_changed_before_gets_no_key():
    """Translate Y changed with Auto Key off, AnimLayer1 with keys on Translate X and Y; X is typed, then Scale X."""
    hs.build(hs.layer)
    ob = bpy.data.objects["pCube1"]
    for key in ("tx", "ty"):
        assert cb.keyframe(ob, key)
    at_ten()
    changed_with_auto_key_off(ob, "ty", 7.0)
    for key in ("tx", "sx"):
        typed((key,), 5)
        settle_twice()
    got = {name: [k[0] for k in keys] for name, keys in hs.curves(handles=False).items()}
    assert got == {"AnimLayer1_pCube1|location[0]": BOTH, "AnimLayer1_pCube1|location[1]": [1],
                   "pCube1Action|location[0]": BOTH}, got
