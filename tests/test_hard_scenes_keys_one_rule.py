"""Set Key gives one result from every entry in the hard scenes, like Maya: the S key (over the view, from any
editor, over a Channel Box field), Key > Set Key, the shelf button, the Channel Box's Key All Keyable and the script
command setKeyframe key the same channels of the same nodes with the same values and tangents; Key Selected and
setKeyframe -attribute key one channel alike; a key that comes with -time or -value gets the tangents of the S key's
key. The differences that are still open are listed in ``OPEN`` with their reason and checked as they are."""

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
    "skeleton_edit": (10, {"skeleton1Action|location[0]": 1.0, "skeleton1Action|location[2]": 3.0}),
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
        if make.__name__ in ("layer", "layer_base"):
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
    for make in (hs.plain, hs.several, hs.joint_child, hs.layer):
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


# --- open differences --------------------------------------------------------------------------------------------------

def _raises(run):
    try:
        run()
    except RuntimeError as ex:
        return str(ex)
    return None


def _open_layer_time_value():
    """setKeyframe with another time or a value on a node in animation layers is refused (the S key's key at the
    current time is the only one the layers take). Which layer Maya keys then, and whether -value is the layer's
    own value or the result, is not known for a call without -animLayer."""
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
    three. Whether Maya's Set Key on Translate keys a nonkeyable Translate channel is not known."""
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


def _open_translate_key_step_names():
    """The operator Shift+W / E / R register in Blender's undo history is labelled Set Key, their menu items' step
    is named after the item. The name the kit's Undo line shows for the key is the item's
    (``test_key_after_steps_one_rule``)."""
    out = []
    for key, channels, item in (("W", 'TRANSLATE', "Set Key on Translate"), ("E", 'ROTATE', "Set Key on Rotate"),
                                ("R", 'SCALE', "Set Key on Scale")):
        hs.build(hs.plain)
        with hs.Steps() as by_key:
            bpy.ops.allset.set_key('INVOKE_DEFAULT', True, channels=channels, global_key=True)
        hs.build(hs.plain)
        with hs.Steps() as by_menu:
            bpy.ops.allset.menu_item(item="Key/" + item)
        out.append((by_key.names, by_menu.names) == (["Set Key"], [item]))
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


def _open_quaternion_key_with_a_value():
    """Rotate Z keyed with -value keys the same rotation as Key Selected but as a unit quaternion (Key Selected keys
    the four numbers the curves give at that time, which are shorter than 1). Maya has no such node."""
    got, w_x = _quaternion_between()
    return (hs.groups(got) == [["Channel Box Key Selected", "setKeyframe -at"],
                               ["setKeyframe -at -value", "setKeyframe -at -time 5 -value",
                                "setKeyframe -at -time 5 -value from time 1"]]
            and w_x("setKeyframe -at") == (0.5386, 0.6401) and w_x("setKeyframe -at -value") == (0.6438, 0.7652))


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


OPEN = {
    "setKeyframe -time / -value on a node in animation layers is refused": _open_layer_time_value,
    "Set Key on Translate and a nonkeyable Translate channel": _open_translate_keys_and_a_nonkeyable_channel,
    "Shift+W / E / R are labelled Set Key in Blender's undo history, not after their menu items": _open_translate_key_step_names,
    "a quaternion node's Rotate key set with -value is a unit quaternion": _open_quaternion_key_with_a_value,
}


def test_the_open_differences_are_as_listed():
    """Each open difference is still exactly as its entry in ``OPEN`` says; a change (a fix or a new difference)
    fails here: update the entry, or remove it and add the scene to the tests above."""
    changed = [name for name, check in OPEN.items() if not check()]
    hs.reset()
    assert not changed, changed
