"""Set Key gives one result from every entry in the hard scenes, like Maya: the S key (over the view, from any
editor, over a Channel Box field), Key > Set Key, the shelf button, the Channel Box's Key All Keyable and the script
command setKeyframe key the same channels of the same nodes with the same values and tangents; Key Selected and
setKeyframe -attribute key one channel alike; a key that comes with -time or -value gets the tangents of the S key's
key. In skeleton Edit mode every entry keys the joints picked there, as in Pose mode. Two rules are the kit's own
(Maya has nothing to compare them with): the step Blender's undo history shows for Shift+W / E / R, and the numbers
of a Rotate key on a quaternion node. The differences from Maya that are still there are listed in ``OPEN`` with
what Maya does and checked as they are."""

import math

import bpy

import hard_scenes as hs

cmds, cb = hs.cmds, hs.cb
cb_drag = hs.mod("ui.cb_drag")


def _now():
    return bpy.context.scene.frame_current


SET_KEY = {
    "S": lambda: bpy.ops.allset.set_key('EXEC_DEFAULT', True),
    "S from any editor": lambda: bpy.ops.allset.set_key('INVOKE_DEFAULT', True, global_key=True),
    "S over a Channel Box field": lambda: cb_drag.ALLSET_OT_cb_channel_drag._set_key(None),
    "Key > Set Key": lambda: bpy.ops.allset.menu_item(item="Key/Set Key"),
    "shelf Set Key": lambda: hs.shelf("Set Key"),
    "Channel Box Key All Keyable": lambda: bpy.ops.allset.cb_key_all('EXEC_DEFAULT', True),
    "setKeyframe": lambda: cmds.setKeyframe(),
    "setKeyframe -time now": lambda: cmds.setKeyframe(t=_now()),
}


def _each_value(attr, **flags):
    """setKeyframe node -attribute attr -value (that node's value now), node by node."""
    def run():
        for node in hs.nodes():
            cmds.setKeyframe(node.name, at=attr, v=cmds.getAttr(f"{node.name}.{attr}"), **flags)
    return run


KEY_TX = {
    "Channel Box Key Selected": lambda: hs.picked_rows("cb_key_selected", ["tx"]),
    "setKeyframe -at tx": lambda: cmds.setKeyframe(at="tx"),
    "setKeyframe -at translateX -time now": lambda: cmds.setKeyframe(at="translateX", t=_now()),
    "setKeyframe -at tx -value": _each_value("tx"),
}

# scene -> (curves keyed by Set Key, {curve: value} of some of them); Blender units and radians
EXPECTED = {
    "plain": (10, {"pCube1Action|location[0]": 1.0, "pCube1Action|location[2]": 3.0,
                   "pCube1Action|rotation_euler[1]": 0.3491, "pCube1Action|hide_viewport[0]": 0.0}),
    # the hidden pCube1 is keyed too, its Visibility off (hide_viewport 1)
    "hidden": (20, {"pCube1Action|location[0]": 1.0, "pCube1Action|hide_viewport[0]": 1.0,
                    "pCube2Action|location[0]": 4.0, "pCube2Action|hide_viewport[0]": 0.0}),
    "active_out": (20, {"pCube1Action|location[0]": 1.0, "pCube2Action|location[0]": 4.0}),
    "several": (30, {"pCube1Action|location[0]": 1.0, "pCube2Action|location[1]": 5.0,
                     "pCube3Action|location[2]": 9.0}),
    "pivot": (10, {"pCube1Action|location[0]": 1.0, "pCube1Action|location[1]": 2.0}),
    "parent": (10, {"pCube2Action|location[0]": 2.8249}),
    "constraint": (10, {"pCube2Action|location[0]": 4.0}),
    "quaternion": (11, {"pCube1Action|rotation_quaternion[0]": 0.9239, "pCube1Action|rotation_quaternion[1]": 0.3827,
                        "pCube1Action|location[0]": 1.0}),
    "locked": (9, {"pCube1Action|location[1]": 2.0}),
    "nonkeyable": (8, {"pCube1Action|location[0]": 1.0}),
    "centimetres": (10, {"pCube1Action|location[0]": 0.01, "pCube1Action|location[2]": 0.03}),
    "centimetre_units": (10, {"pCube1Action|location[0]": 1.0, "pCube1Action|location[2]": 3.0}),
    # the key goes on the selected layer with the layer's own value (the result stays 1)
    "layer": (10, {"AnimLayer1_pCube1|location[0]": 0.0, "AnimLayer1_pCube1|location[1]": 2.0}),
    "layer_base": (9, {"pCube1Action|location[1]": 2.0}),
    "joint_root": (10, {'skeleton1Action|pose.bones["joint1"].location[0]': 0.0,
                        'skeleton1Action|pose.bones["joint1"].hide[0]': 0.0}),
    "joint_child": (10, {'skeleton1Action|pose.bones["joint2"].location[1]': 0.0,
                         'skeleton1Action|pose.bones["joint2"].scale[0]': 1.0}),
    "joint_posed": (10, {'skeleton1Action|pose.bones["joint3"].scale[2]': 1.0}),
    "skeleton_object": (10, {"skeleton1Action|location[0]": 1.0, "skeleton1Action|location[2]": 3.0}),
    # skeleton Edit mode: the picked joint2, as in Pose mode; the skeleton object gets no key
    "skeleton_edit": (10, {'skeleton1Action|pose.bones["joint2"].location[1]': 0.0,
                           'skeleton1Action|pose.bones["joint2"].scale[0]': 1.0,
                           'skeleton1Action|pose.bones["joint2"].hide[0]': 0.0}),
}


def _run(make, entries, before=None):
    """{entry: the curves it changed} on a fresh scene each."""
    out = {}
    for name, run in entries.items():
        hs.build(make)
        if before is not None:
            before()
        was = hs.curves()
        try:
            run()
        except Exception as ex:      # an entry that refuses is a result too
            out[name] = f"{type(ex).__name__}: {ex}"
            continue
        out[name] = {k: v for k, v in hs.curves().items() if was.get(k) != v}
    return out


def test_every_set_key_entry_keys_the_same_in_every_hard_scene():
    bad = []
    for make in hs.SCENES:
        got = _run(make, SET_KEY)
        if len(hs.groups(got)) != 1:
            bad.append((make.__name__, "entries differ", hs.groups(got)))
            continue
        res = got["S"]
        count, some = EXPECTED[make.__name__]
        if isinstance(res, str) or len(res) != count:
            bad.append((make.__name__, "curves", res if isinstance(res, str) else sorted(res), count))
            continue
        for curve, value in some.items():
            keys = res.get(curve)
            if keys is None or len(keys) != 1 or keys[0][0] != 1.0 or abs(keys[0][1] - value) > 1e-4:
                bad.append((make.__name__, curve, keys, value))
    hs.reset()
    assert not bad, bad


def test_key_selected_and_set_keyframe_attribute_key_translate_x_alike():
    bad = []
    for make in hs.SCENES:
        if make.__name__ in ("layer", "layer_base"):
            continue        # -value on a node in animation layers: OPEN below
        got = _run(make, KEY_TX)
        if len(hs.groups(got)) != 1:
            bad.append((make.__name__, hs.groups(got)))
            continue
        res = got["Channel Box Key Selected"]
        want = 0 if make.__name__ == "locked" else len(hs.nodes())      # one curve a node; a locked channel none
        if isinstance(res, str) or len(res) != want:
            bad.append((make.__name__, res if isinstance(res, str) else sorted(res), want))
    hs.reset()
    assert not bad, bad


# --- a key between two keys ------------------------------------------------------------------------------------------

def _two_keys():
    """Every node keyed at 1 and, moved 9 along Translate X and scaled by 4.5 more in X, at 10; then the time 5 and
    the two channels moved off their curves (not keyed)."""
    scene = bpy.context.scene
    hs.time_keys.set_key(bpy.context)
    scene.frame_set(10)
    unit = hs.mod("operators.units").maya_unit()
    for node in hs.nodes():
        for key, step in (("tx", 9.0 * unit), ("sx", 4.5)):
            if not cb.is_locked(node, key):
                cb.set_value(node, key, cb.get_value(node, key) + step)
    hs.time_keys.set_key(bpy.context)
    hs.joint_free.flush(bpy.context, script=True)
    scene.frame_set(5)
    for node in hs.nodes():
        for key, step in (("tx", 2.0 * unit), ("sx", 1.0)):
            if not cb.is_locked(node, key):
                cb.set_value(node, key, cb.get_value(node, key) + step)


def _from_frame_1(attr):
    def run():
        want = {n.name: cmds.getAttr(f"{n.name}.{attr}") for n in hs.nodes()}
        bpy.context.scene.frame_set(1)
        for name, v in want.items():
            cmds.setKeyframe(name, at=attr, t=5, v=v)
    return run


def _between(attr):
    return {
        "Channel Box Key Selected": lambda: hs.picked_rows("cb_key_selected", [attr]),
        "setKeyframe -at": lambda: cmds.setKeyframe(at=attr),
        "setKeyframe -at -value": _each_value(attr),
        "setKeyframe -at -time 5 -value": _each_value(attr, t=5),
        "setKeyframe -at -time 5 -value from time 1": _from_frame_1(attr),
    }


# The key's (value, in handle dy, out handle dy) at 5 in the plain scene: between 1 at 1 and 10 at 10, the slope of
# the line through the keys next to it (1 a frame; Scale X 0.5 a frame), the handles a third of the way to them.
PLAIN_BETWEEN = {"tx": ("pCube1Action|location[0]", 6.7531, -1.333, 1.667),
                 "sx": ("pCube1Action|scale[0]", 3.8765, -0.667, 0.833)}


def test_a_key_with_time_or_value_gets_the_s_keys_tangents():
    bad = []
    for make in hs.SCENES:
        if make.__name__ in ("layer", "layer_base", "skeleton_edit"):
            continue        # OPEN below
        for attr in ("tx", "sx"):
            if make.__name__ == "locked" and attr == "tx":
                continue
            got = _run(make, _between(attr), before=_two_keys)
            if len(hs.groups(got)) != 1:
                bad.append((make.__name__, attr, hs.groups(got)))
            if make.__name__ == "plain":
                curve, value, left, right = PLAIN_BETWEEN[attr]
                key = next((k for k in got["setKeyframe -at -time 5 -value"].get(curve, ()) if k[0] == 5.0), None)
                if key is None or abs(key[1] - value) > 1e-4 or key[6:] != (left, right) or key[3:6] != (
                        'BEZIER', 'AUTO_CLAMPED', 'AUTO_CLAMPED'):
                    bad.append(("plain", attr, key))
    hs.reset()
    assert not bad, bad


# --- the undo step ---------------------------------------------------------------------------------------------------

def test_every_set_key_entry_leaves_one_undo_step_named_set_key():
    bad = []
    for make in (hs.plain, hs.several, hs.joint_child, hs.skeleton_edit, hs.layer):
        for name, run in SET_KEY.items():
            if name.startswith("setKeyframe"):
                continue        # a script command: the Script Editor makes the step of the whole script
            hs.build(make)
            with hs.Steps() as steps:
                run()
            want = ["Key All Keyable"] if name == "Channel Box Key All Keyable" else ["Set Key"]
            if steps.names != want:
                bad.append((make.__name__, name, steps.names))
    hs.reset()
    assert not bad, bad


# --- skeleton Edit mode ----------------------------------------------------------------------------------------------

joint_selection = hs.mod("operators.joint_selection")
auto_key = hs.mod("operators.auto_key")


def _joints(mode, picks, locked=False):
    """The chain joint1 > joint2 > joint3 (joint2 and joint3 connected to their parents) with joints ``picks``
    picked, the last one the lead, in Pose mode or skeleton Edit mode; ``locked``: joint2's Translate X locked."""
    def make():
        arm = hs.chain()
        hs.pick_joint(arm, picks[-1])
        if locked:
            cmds.setAttr("joint2.tx", lock=True)
        if mode == 'EDIT':
            bpy.ops.object.mode_set(mode='EDIT')
            for i, name in enumerate(picks):
                joint_selection.select_edit(bpy.context, arm, name, shift=i > 0)
        else:
            for name in picks:
                cb.set_bone_selected(arm.pose.bones[name], True)
    return make


def _new_joint():
    """Skeleton Edit mode with joint4 just placed under joint3 and picked: it has no channels yet."""
    arm = hs.chain()
    hs.pick_joint(arm, "joint3")
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm.data.edit_bones.new("joint4")
    eb.head, eb.tail, eb.parent = (1.0, -5.0, 11.0), (1.0, -5.0, 12.0), arm.data.edit_bones["joint3"]
    joint_selection.select_edit(bpy.context, arm, "joint4")


def _nothing_picked():
    arm = hs.chain()
    hs.pick_joint(arm, "joint2")
    bpy.ops.object.mode_set(mode='EDIT')
    for eb in arm.data.edit_bones:
        eb.select = eb.select_head = eb.select_tail = False
    arm.data.edit_bones.active = None


JOINT_KEYS = dict(SET_KEY, **{
    "Shift+W": lambda: bpy.ops.allset.set_key('INVOKE_DEFAULT', True, channels='TRANSLATE', global_key=True),
    "Key > Set Key on Translate": lambda: bpy.ops.allset.menu_item(item="Key/Set Key on Translate"),
    "Shift+E": lambda: bpy.ops.allset.set_key('INVOKE_DEFAULT', True, channels='ROTATE', global_key=True),
    "Key > Set Key on Rotate": lambda: bpy.ops.allset.menu_item(item="Key/Set Key on Rotate"),
    "Shift+R": lambda: bpy.ops.allset.set_key('INVOKE_DEFAULT', True, channels='SCALE', global_key=True),
    "Key > Set Key on Scale": lambda: bpy.ops.allset.menu_item(item="Key/Set Key on Scale"),
    "Channel Box Key Selected": lambda: hs.picked_rows("cb_key_selected", ["tx"]),
    "setKeyframe -at tx": lambda: cmds.setKeyframe(at="tx"),
})
# case -> (picked joints, Translate X locked, {entries: curves keyed}); every curve is one of a picked joint's
JOINT_CASES = {
    "one joint, connected to its parent": (["joint2"], False, {"all": 10, "t": 3, "r": 3, "s": 3, "tx": 1}),
    "several joints": (["joint2", "joint3"], False, {"all": 20, "t": 6, "r": 6, "s": 6, "tx": 2}),
    "the root joint and its child": (["joint1", "joint2"], False, {"all": 20, "t": 6, "r": 6, "s": 6, "tx": 2}),
    "a locked channel": (["joint2"], True, {"all": 9, "t": 2, "r": 3, "s": 3, "tx": 0}),
}
KINDS = {"Shift+W": "t", "Key > Set Key on Translate": "t", "Shift+E": "r", "Key > Set Key on Rotate": "r",
         "Shift+R": "s", "Key > Set Key on Scale": "s", "Channel Box Key Selected": "tx", "setKeyframe -at tx": "tx"}


def _joint_of(curve):
    """The joint a curve name belongs to, "" for a curve of the skeleton object itself."""
    path = curve.split("|", 1)[1]
    return path.split('"')[1] if path.startswith("pose.bones[") else ""


def test_set_key_in_skeleton_edit_keys_the_picked_joints_as_in_pose_mode():
    """Every Set Key entry, the Translate / Rotate / Scale ones and the one-channel ones: the same curves with the
    same keys as with the same joints picked in Pose mode, none on the skeleton object or on another joint."""
    bad = []
    for case, (picks, locked, counts) in JOINT_CASES.items():
        in_edit = _run(_joints('EDIT', picks, locked), JOINT_KEYS)
        in_pose = _run(_joints('POSE', picks, locked), JOINT_KEYS)
        for name, res in in_edit.items():
            want = counts[KINDS.get(name, "all")]
            if isinstance(res, str) or len(res) != want:
                bad.append((case, name, "curves", res if isinstance(res, str) else sorted(res), want))
            elif {_joint_of(c) for c in res} - set(picks):
                bad.append((case, name, "keyed another node", sorted(res)))
            elif res != in_pose[name]:
                bad.append((case, name, "differs from Pose mode", res, in_pose[name]))
    hs.reset()
    assert not bad, bad


def test_set_key_on_a_joint_just_placed_in_skeleton_edit_keys_that_joint():
    """joint4 was placed in this Edit-mode session: Set Key gives it its channels (rotate order xyz) and keys the
    ten of them, Translate at its place (bone location 0), Scale 1; skeleton Edit mode stays on and no joint moves."""
    got = _run(_new_joint, JOINT_KEYS)
    assert len(hs.groups({n: got[n] for n in SET_KEY})) == 1, hs.groups(got)
    for name, res in got.items():
        want = {"all": 10, "t": 3, "r": 3, "s": 3, "tx": 1}[KINDS.get(name, "all")]
        assert not isinstance(res, str) and len(res) == want, (name, res)
        assert {_joint_of(c) for c in res} == {"joint4"}, (name, sorted(res))
    res = got["S"]
    head = 'skeleton1Action|pose.bones["joint4"].'
    for curve, value in ((head + "location[0]", 0.0), (head + "location[1]", 0.0), (head + "location[2]", 0.0),
                         (head + "rotation_euler[0]", 0.0), (head + "scale[0]", 1.0), (head + "scale[2]", 1.0),
                         (head + "hide[0]", 0.0)):
        keys = res.get(curve)
        assert keys is not None and len(keys) == 1 and keys[0][0] == 1.0 and abs(keys[0][1] - value) < 1e-4, (
            curve, keys)
    hs.build(_new_joint)
    arm = bpy.context.object
    heads = {eb.name: tuple(round(v, 4) for v in eb.head) for eb in arm.data.edit_bones}
    SET_KEY["S"]()
    assert bpy.context.mode == 'EDIT_ARMATURE'
    assert {eb.name: tuple(round(v, 4) for v in eb.head) for eb in arm.data.edit_bones} == heads
    assert heads["joint4"] == (1.0, -5.0, 11.0), heads
    assert joint_selection.edit_picks(arm) == ["joint4"]
    hs.reset()


def test_set_key_in_skeleton_edit_with_no_joint_picked_keys_nothing():
    """No joint picked: no entry keys anything (the skeleton object is not a node of that mode); the script command
    says that nothing is selected."""
    got = _run(_nothing_picked, JOINT_KEYS)
    hs.reset()
    for name, res in got.items():
        if name.startswith("setKeyframe"):
            assert res == "RuntimeError: Nothing selected", (name, res)
        else:
            assert res == {}, (name, res)


# --- a node in animation layers ----------------------------------------------------------------------------------------

def test_set_keyframe_leaves_the_value_of_a_node_in_animation_layers():
    """The key goes on the selected layer, solved so that the attribute keeps its value: Translate X still reads 1
    right after the script command, as after S."""
    for make in (hs.layer, hs.layer_base):
        for name in ("S", "setKeyframe", "setKeyframe -time now"):
            hs.build(make)
            SET_KEY[name]()
            got = [cmds.getAttr(f"pCube1.t{a}") for a in "xyz"]
            assert [round(v, 4) for v in got] == [1.0, 2.0, 3.0], (make.__name__, name, got)
    hs.reset()


# --- open differences (what Maya does is in each one's text) ------------------------------------------------------------

def _raises(run):
    try:
        run()
    except RuntimeError as ex:
        return str(ex)
    return None


def _open_layer_time_value():
    """setKeyframe with another time or a value on a node in animation layers is refused (the S key's key at the
    current time is the only one the layers take). Maya keys the selected layer there (the base curve when the base
    layer is the selected one), and -value is the value the attribute reads afterwards. The kit refuses the call, a
    known difference from Maya."""
    out = []
    for make in (hs.layer, hs.layer_base):
        for flags in ({"t": 5}, {"v": 2.0}, {"t": 5, "v": 2.0}):
            hs.build(make)
            was = hs.curves()
            msg = _raises(lambda: cmds.setKeyframe("pCube1", at="tx", **flags))
            out.append(msg is not None and "animation layer" in msg and hs.curves() == was)
    return out == [True] * 6


def _open_translate_keys_and_a_nonkeyable_channel():
    """Translate Y shown nonkeyable, Translate Z hidden: Shift+W, Key > Set Key on Translate and the shelf button
    key Translate X alone; Key Selected on the three rows keys X and the grey Y; setKeyframe -at tx ty tz keys all
    three. In Maya Shift+W and Key > Set Key on Translate key all three channels, the nonkeyable and the hidden one
    too. The kit keys only the keyable one there, a known difference from Maya."""
    entries = {
        "Shift+W": lambda: bpy.ops.allset.set_key('INVOKE_DEFAULT', True, channels='TRANSLATE', global_key=True),
        "Key > Set Key on Translate": lambda: bpy.ops.allset.menu_item(item="Key/Set Key on Translate"),
        "shelf": lambda: hs.shelf("Set Key on Translate"),
        "Key Selected": lambda: hs.picked_rows("cb_key_selected", ["tx", "ty", "tz"]),
        "setKeyframe": lambda: cmds.setKeyframe(at=["tx", "ty", "tz"]),
    }
    got = {name: sorted(k.split("|")[1] for k in res) for name, res in _run(hs.nonkeyable, entries).items()}
    x, y, z = "location[0]", "location[1]", "location[2]"
    return got == {"Shift+W": [x], "Key > Set Key on Translate": [x], "shelf": [x], "Key Selected": [x, y],
                   "setKeyframe": [x, y, z]}


def _translate_key_step_names():
    out = []
    for key, channels, item in (("W", 'TRANSLATE', "Set Key on Translate"), ("E", 'ROTATE', "Set Key on Rotate"),
                                ("R", 'SCALE', "Set Key on Scale")):
        hs.build(hs.plain)
        with hs.Steps() as by_key:
            bpy.ops.allset.set_key('INVOKE_DEFAULT', True, channels=channels, global_key=True)
        hs.build(hs.plain)
        with hs.Steps() as by_menu:
            bpy.ops.allset.menu_item(item="Key/" + item)
        out.append((key, by_key.names, by_menu.names))
    hs.reset()
    return out


def _open_skeleton_edit_moved_joint():
    """joint2 keyed at 1 in skeleton Edit mode, then Translate X set to 2 there at 5 with Auto Key on: the joint
    itself moves, so its keys go along (the curve keeps its one key, Translate X reads 2 at 1 and at 10) and Auto
    Key adds none; in Pose mode the same value is a pose that the key at 1 takes back. setKeyframe -value 2 on the
    joint moved in that Edit-mode session keys the value from the joint's place before the move: Translate X reads 4
    at 5 once the mode is left. Maya has no such mode: a keyed joint moved there goes back to its key's value when
    the time changes, and Auto Key sets a key at the time of the move, as in the kit's Pose mode. What the kit does
    in skeleton Edit mode is a known difference from Maya."""
    hs.build(hs.skeleton_edit)
    scene = bpy.context.scene
    SET_KEY["S"]()
    scene.allset_auto_key = True
    scene.frame_set(5)
    cmds.setAttr("joint2.translateX", 2.0)
    bpy.context.view_layer.update()
    auto_key._flush()
    curve = 'skeleton1Action|pose.bones["joint2"].location[0]'
    out = [[k[:2] for k in hs.curves()[curve]] == [(1.0, 0.0)], len(hs.curves()) == 10]
    for frame in (1, 10):
        scene.frame_set(frame)
        out.append(round(cmds.getAttr("joint2.translateX"), 4) == 2.0)
    scene.frame_set(5)
    cmds.setKeyframe("joint2", at="tx", v=2.0)
    out.append([k[:2] for k in hs.curves()[curve]] == [(1.0, 0.0), (5.0, 2.0)])
    bpy.ops.object.mode_set(mode='POSE')
    scene.frame_set(5)
    out.append(round(cmds.getAttr("joint2.translateX"), 4) == 4.0)
    scene.frame_set(1)
    out.append(round(cmds.getAttr("joint2.translateX"), 4) == 2.0)
    return all(out)


def _quaternion_between(run_extra=None):
    """A quaternion node between two rotation keys (45 degrees about X at 1, 180 degrees about X at 10), the time at 5: what
    each Rotate Z key entry leaves, and the (w, x) each keyed at 5."""
    def setup():
        _two_keys()
        ob = bpy.data.objects["pCube1"]
        bpy.context.scene.frame_set(10)
        ob.rotation_quaternion = (0.0, 1.0, 0.0, 0.0)          # 180 degrees about X at 10
        hs.time_keys.set_key(bpy.context)
        bpy.context.scene.frame_set(5)
    entries = dict(_between("rz"), **(run_extra or {}))
    got = _run(hs.quaternion, entries, setup)

    def w_x(name):
        res = got[name]
        return tuple(next(k[1] for k in res[f"pCube1Action|rotation_quaternion[{i}]"] if k[0] == 5.0) for i in (0, 1))
    return got, w_x


def test_a_quaternion_rotate_key_at_another_time_keeps_the_other_axes_of_that_time():
    """Rotate Z keyed with -time 5 from time 1, with -value and without: the other two axes are what the rotation's
    curves give at 5, not what the node has at time 1. Like Maya, where a key on one Rotate attribute leaves the
    other two curves alone. Without -value Rotate Z takes its value now."""
    def no_value():
        bpy.context.scene.frame_set(1)
        cmds.setKeyframe("pCube1", at="rz", t=5)
    got, w_x = _quaternion_between({"setKeyframe -at -time 5 from time 1": no_value})
    hs.reset()
    assert w_x("setKeyframe -at -time 5 -value from time 1") == (0.6438, 0.7652), got
    assert w_x("setKeyframe -at -time 5 from time 1") == (0.6438, 0.7652), got


# --- the kit's own rules (nothing in Maya to compare with) --------------------------------------------------------------

def test_shift_w_e_r_are_set_key_in_blenders_own_undo_history():
    """Shift+W / E / R run the Set Key operator on one group of channels, and Blender names a step in its own undo
    history after the operator that made it: Set Key. The step of the menu items Key > Set Key on Translate / Rotate
    / Scale is named after the item. What the kit shows for the key (its Undo line, Edit > Repeat, the echoed
    command) is the item's name, the same as for the menu item (``test_key_after_steps_one_rule``)."""
    assert _translate_key_step_names() == [
        ("W", ["Set Key"], ["Set Key on Translate"]),
        ("E", ["Set Key"], ["Set Key on Rotate"]),
        ("R", ["Set Key"], ["Set Key on Scale"])]


def _length(q):
    return math.sqrt(sum(v * v for v in q))


def test_a_quaternion_rotate_key_with_a_value_is_a_unit_quaternion_of_the_same_rotation():
    """A quaternion node between 45 degrees about X at 1 and 180 degrees about X at 10, Rotate Z keyed at 5 with the
    value it has there. Key Selected and setKeyframe -at key the numbers the rotation's curves give at 5 as they
    are: (w, x) = (0.5386, 0.6401), shorter than 1 (0.8366). A key that comes with -value is made from the three
    Rotate angles and is a quaternion of length 1: (0.6438, 0.7652). Both are one rotation (the first divided by its
    length is the second), so the node stands the same at the key."""
    got, w_x = _quaternion_between()
    hs.reset()
    assert hs.groups(got) == [["Channel Box Key Selected", "setKeyframe -at"],
                              ["setKeyframe -at -value", "setKeyframe -at -time 5 -value",
                               "setKeyframe -at -time 5 -value from time 1"]], hs.groups(got)
    as_it_is, unit = w_x("setKeyframe -at"), w_x("setKeyframe -at -value")
    assert as_it_is == (0.5386, 0.6401) and unit == (0.6438, 0.7652), (as_it_is, unit)
    assert abs(_length(as_it_is) - 0.8366) < 1e-4 and abs(_length(unit) - 1.0) < 1e-4
    assert all(abs(a / _length(as_it_is) - b) < 2e-4 for a, b in zip(as_it_is, unit)), (as_it_is, unit)


def _about_z(degrees):
    return (math.cos(math.radians(degrees) / 2), 0.0, 0.0, math.sin(math.radians(degrees) / 2))


def _past_half_turn(run):
    """A quaternion node keyed 170 degrees about Z at 1 and 250 degrees about Z at 10 (w goes below zero on the way),
    ``run`` at 5: the (w, x, y, z) keyed at 5 and the node's angle about Z (0 - 360) at 3, 5 and 7."""
    hs.build(hs.quaternion)
    ob, scene = bpy.data.objects["pCube1"], bpy.context.scene
    for frame, degrees in ((1, 170.0), (10, 250.0)):
        scene.frame_set(frame)
        ob.rotation_quaternion = _about_z(degrees)
        hs.time_keys.set_key(bpy.context)
    scene.frame_set(5)
    run()
    curves = hs.curves(handles=False)
    key = tuple(next(k[1] for k in curves[f"pCube1Action|rotation_quaternion[{i}]"] if k[0] == 5.0) for i in range(4))
    angles = []
    for frame in (3, 5, 7):
        scene.frame_set(frame)
        q = ob.rotation_quaternion.normalized()
        angles.append(round(math.degrees(2 * math.atan2(q.z, q.w)) % 360, 2))
    return key, angles


def test_a_quaternion_rotate_key_with_a_value_past_a_half_turn_stays_on_its_neighbours_side():
    """A quaternion and its negative are one rotation, but a key on the other side from the keys next to it would
    turn the node the long way round between them. Between 170 degrees (w 0.0872, z 0.9962) and 250 degrees
    (w -0.5736, z 0.8192) about Z the curves give w -0.1884, z 0.9224 at 5 (203.09 degrees; Rotate Z reads -156.914).
    Key Selected keys those numbers. A key with -value keeps their side: the value it has (-156.914) gives w
    -0.2001, z 0.9798, and 210, -150 and 570 degrees all give w -0.2588, z 0.9659; the node keeps turning one way
    (past 180 at 3, short of 250 at 7)."""
    def value(degrees):
        return lambda: cmds.setKeyframe("pCube1", at="rz", v=degrees)
    want = {
        "Key Selected": (lambda: hs.picked_rows("cb_key_selected", ["rz"]),
                         (-0.1884, 0.0, 0.0, 0.9224), [181.64, 203.09, 226.75]),
        "-value now": (lambda: cmds.setKeyframe("pCube1", at="rz", v=cmds.getAttr("pCube1.rz")),
                       (-0.2001, 0.0, 0.0, 0.9798), [182.28, 203.09, 225.61]),
        "-value 210": (value(210.0), (-0.2588, 0.0, 0.0, 0.9659), [185.68, 210.0, 230.29]),
        "-value -150": (value(-150.0), (-0.2588, 0.0, 0.0, 0.9659), [185.68, 210.0, 230.29]),
        "-value 570": (value(570.0), (-0.2588, 0.0, 0.0, 0.9659), [185.68, 210.0, 230.29]),
    }
    bad = []
    for name, (run, key, angles) in want.items():
        got_key, got_angles = _past_half_turn(run)
        if (any(abs(a - b) > 2e-4 for a, b in zip(got_key, key))
                or any(abs(a - b) > 0.02 for a, b in zip(got_angles, angles))):
            bad.append((name, got_key, got_angles))
    hs.reset()
    assert not bad, bad


OPEN = {
    "setKeyframe -time / -value on a node in animation layers is refused": _open_layer_time_value,
    "Set Key on Translate and a nonkeyable Translate channel": _open_translate_keys_and_a_nonkeyable_channel,
    "a keyed joint moved in skeleton Edit mode takes its keys along, and -value there": _open_skeleton_edit_moved_joint,
}


def test_the_open_differences_are_as_listed():
    """Each open difference is still exactly as its entry in ``OPEN`` says; a change (a fix or a new difference)
    fails here: update the entry, or remove it and add the scene to the tests above."""
    changed = [name for name, check in OPEN.items() if not check()]
    hs.reset()
    assert not changed, changed
