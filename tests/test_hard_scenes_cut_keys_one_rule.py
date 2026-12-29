"""Cutting and deleting keys gives one result from every entry in the hard scenes, like Maya: Key > Delete Keys and
Cut Keys, Edit > Keys > Delete Keys, the Time Slider's Delete and Cut, the Channel Box's Delete Selected and Cut
Selected and the script command cutKey remove the same keys of the same curves and leave the keys next to them with
the same tangents and the attributes with the same values. A locked channel keeps its keys from every entry; a node
in animation layers loses the selected layer's keys. Right after a cut the attribute reads what its curve now gives;
another channel of the node, changed with no key before the cut, keeps its value until the time changes.
The entries that name no channel (Key > Cut Keys, Delete Keys, Copy Keys, Scale Keys and Snap Keys, the Time Slider's
Cut, Delete, Copy and Snap, cutKey and keyframe on a node) take the keyable channels: a nonkeyable or hidden channel
keeps its keys there, is not copied, scaled, snapped, counted or changed, and is taken where the channel is named.
keyframe leaves a locked channel's keys out of what it counts, returns and changes, also with the channel named."""

import bpy

import hard_scenes as hs

cmds, cb = hs.cmds, hs.cb
option_windows = hs.mod("operators.option_windows")

# The rule for a nonkeyable and a hidden channel runs in one cube (NONKEYABLE, the paste and the snap tests below) and
# in the hard scenes of HARD. The hard scenes it does not run in, each with its reason:
SCENES_NOT_USED = {
    "active_out": "the nodes a key command takes there are checked by the three comparisons over hs.SCENES; the channel "
                  "flags are read per node after that",
    "pivot": "a moved pivot changes values, not which curves a key command takes",
    "parent": "a parent changes values, not which curves a key command takes",
    "constraint": "the constraint's own curves are not Time Slider curves; the node's channels are those of a plain cube",
    "quaternion": "the hard scene's channels are all keyable; a quaternion node with Rotate X grey runs in FLAGGED_MORE "
                  "and PICKS below (Scale Keys takes all four quaternion curves there, keyframe on the node leaves "
                  "Rotate X out)",
    "locked": "a lock is another rule, with its own test above (a locked channel keeps its keys from every entry)",
    "centimetres": "key times have no length unit",
    "centimetre_units": "key times have no length unit",
    "layer_base": "the layer scene already has curves outside the selected layer; with BaseAnimation selected the "
                  "node's curves are those of a plain cube",
    "joint_root": "joint_child is the joint scene: a joint's channels are flagged the same way on every joint",
    "joint_posed": "a pose changes values, not which curves a key command takes",
    "skeleton_object": "the skeleton object's own channels are those of a plain object",
    "skeleton_edit": "skeleton edit changes how joints are picked, not a joint's channel flags; joint_child has them",
}

# Rows whose expected values follow the kit's own rule: it applies the rule of the neighbouring rows there.
# (table -> rows; "*" = every row.)
KIT_RULE = {
    "NONKEYABLE": ("Delete Keys, Start/End 10 10", "Copy Keys, Start/End 10 10",
                   "Channel Box Cut Selected, the Translate Y row", "Channel Box Copy Selected, the Translate Y row"),
    # the clipboard cell only
    "NONKEYABLE clipboard": ("cutKey pCube1", "cutKey, the selection", "cutKey -at ty pCube1", "cutKey -at tz pCube1",
                             "cutKey -at translate pCube1"),
    # the times the keys land on
    "PASTES times": ("Key > Copy Keys, Key > Paste Keys", "Edit > Keys > Copy Keys, Edit > Keys > Paste Keys",
                     "Key > Cut Keys, Key > Paste Keys"),
    "SNAPS": ("Edit > Keys > Snap Keys", "Snap Keys, Start/End 1 12"),
    "SCALES": ("Edit > Keys > Scale Keys, Time scale 2", "Scale Keys, Start/End 1 10, Time scale 2",
               "Scale Keys, Start/End 1 10, keys outside move along", "Scale Keys, method Start/End, new times 1 39",
               "Scale Keys, Value scale 2"),
    "SCALES all keyable": "*",          # the second run of a row, with all three channels keyable
    "KEYFRAME_QUERIES": ("keyframe -q -kc, the selection", "keyframe -q -kc -time 10 pCube1",
                         "keyframe -q -kc -at ty pCube1", "keyframe -q -kc pCube1.tz"),
    # the other rows follow the count with pCube1 and with pCube1.tx
    "LOCKED_QUERIES": ("keyframe -q -kc -at tx pCube1", "keyframe -q -kc -at translate pCube1",
                       "keyframe -q -kc, the selection", "keyframe -q -kc -time 10 pCube1", "keyframe -q -tc pCube1",
                       "keyframe -q -vc pCube1", "keyframe -q -tc pCube1.tx", "keyframe -q -vc pCube1.tx"),
    # the numbers follow the rows of Translate Y
    "KEYFRAME_EDITS": ("keyframe -e -r -tc 5 -at tz pCube1", "keyframe -e -r -vc 1 pCube1.tz"),
    # the number the command returns in these rows
    "ONE_CHANNEL returns": ("nonkeyable, hidden", "locked and nonkeyable"),
    # the second run of a row, with all three channels keyable
    "SNAPS all keyable": ("Key > Snap Keys", "Edit > Keys > Snap Keys", "Snap Keys, Start/End 1 12",
                          "Time Slider Snap, range 9 to 12", "Time Slider Snap, range 10 to 11",
                          "Time Slider Snap at 10"),
    # entries that cut Translate X alone, with Translate Y changed without a key before
    "OTHER_CHANNEL": ("cutKey -at tx", "cutKey -at translateX -clear"),
    "BOTH_CHANNELS": ("Time Slider Cut", "cutKey -time 10 pCube1"),
    # the kept value in other scenes: the rule of OTHER_CHANNEL
    "KEPT_IN_HARD": ("several",),
    "KEPT_NONKEYABLE": "*",
    "NO_KEY_AT_10": ("cutKey -time 10", "cutKey -time 10 pCube1"),
    "STEP_NAMES": "*",      # the kit's names for its undo steps
    "HARD": "*",            # the one-cube rule in the hard scenes
    # a grey custom attribute and a quaternion node with Rotate X grey: the kit's own rule. The custom
    # attribute follows the rule of a grey Translate Y; in the quaternion node Scale Keys takes the four curves and
    # keyframe counts and returns Rotate Y and Z alone
    "FLAGGED_MORE": "*",
}


def _three_keys(make):
    """Scene ``make`` with every node keyed (S) at 1, 10 and 20, moved 1 along Translate X and scaled by 0.5 more in
    X before the second and the third key; the channel flags of the locked / nonkeyable scenes go on afterwards."""
    hs.build(make, late=True)
    scene = bpy.context.scene
    unit = hs.mod("operators.units").maya_unit()
    for frame in (1, 10, 20):
        scene.frame_set(frame)
        if frame > 1:
            for node in hs.nodes():
                cb.set_value(node, "tx", cb.get_value(node, "tx") + unit)
                cb.set_value(node, "sx", cb.get_value(node, "sx") + 0.5)
        hs.time_keys.set_key(bpy.context)
    hs.joint_free.flush(bpy.context, script=True)
    scene.frame_set(10)
    if make.__name__ in hs.LATE:
        hs.LATE[make.__name__]()


def _slider(action, start=None, end=None):
    def run():
        wm = bpy.context.window_manager
        if start is not None:
            wm.allset_time_range = (start, end)
            wm.allset_time_range_on = True
        return bpy.ops.allset.time_keys('EXEC_DEFAULT', True, action=action)
    return run


CUT_ALL = {
    "Key > Delete Keys": lambda: bpy.ops.allset.menu_item(item="Key/Delete Keys"),
    "Key > Cut Keys": lambda: bpy.ops.allset.menu_item(item="Key/Cut Keys"),
    "Edit > Keys > Delete Keys": lambda: bpy.ops.allset.menu_item(item="Edit/Keys/Delete Keys"),
    "Time Slider Delete, range 1 to 20": _slider("DELETE", 1, 20),
    "Time Slider Cut, range 1 to 20": _slider("CUT", 1, 20),
    "Channel Box Delete Selected, ten rows": lambda: hs.picked_rows("cb_delete_keys", hs.TEN),
    "Channel Box Cut Selected, ten rows": lambda: hs.picked_rows("cb_clipboard", hs.TEN, action="CUT"),
    "cutKey": lambda: cmds.cutKey(),
    "cutKey -clear": lambda: cmds.cutKey(cl=True),
}
CUT_TX = {
    "Channel Box Delete Selected": lambda: hs.picked_rows("cb_delete_keys", ["tx"]),
    "Channel Box Cut Selected": lambda: hs.picked_rows("cb_clipboard", ["tx"], action="CUT"),
    "cutKey -at tx": lambda: cmds.cutKey(at="tx"),
    "cutKey -at translateX -clear": lambda: cmds.cutKey(at="translateX", cl=True),
}
CUT_AT_10 = {
    "Time Slider Delete": _slider("DELETE"),
    "Time Slider Cut": _slider("CUT"),
    "Delete Keys, Start/End 10 10": lambda: hs.key_scope.delete_scope(
        bpy.context, hs.key_scope.KeyScope(time_range="Start/End", start=10, end=10)),
    "cutKey -time 10": lambda: cmds.cutKey(t=(10, 10)),
    "cutKey -time 10 -clear": lambda: cmds.cutKey(t=(10, 10), cl=True),
}

# scene -> curves left after (every key cut, Translate X cut), of 10 a node (a quaternion node 11)
LEFT = {
    "plain": (0, 9), "hidden": (0, 18), "active_out": (0, 18), "several": (0, 27), "pivot": (0, 9), "parent": (0, 9),
    "constraint": (0, 9), "quaternion": (0, 10),
    "locked": (1, 10),                  # Translate X is locked: its three keys stay
    "nonkeyable": (None, 9),            # every key: the Channel Box rows name the channels, see NONKEYABLE below
    "centimetres": (0, 9), "centimetre_units": (0, 9),
    "layer": (1, 10),                   # the selected layer's keys go; BaseAnimation keeps Translate X
    "layer_base": (0, 9),
    "joint_root": (0, 9), "joint_child": (0, 9), "joint_posed": (0, 9), "skeleton_object": (0, 9),
    "skeleton_edit": (0, 9),
}


def _run(make, entries):
    out = {}
    for name, run in entries.items():
        _three_keys(make)
        run()
        bpy.context.view_layer.update()
        out[name] = (hs.curves(), hs.values())
    return out


def _check(entries, which):
    bad = []
    for make in hs.SCENES:
        if make is hs.nonkeyable and which == 0:
            continue        # the ten picked rows name the grey and the hidden channel: NONKEYABLE below
        got = _run(make, entries)
        if len(hs.groups(got)) != 1:
            bad.append((make.__name__, hs.groups(got)))
            continue
        left = next(iter(got.values()))[0]
        if which < 2 and len(left) != LEFT[make.__name__][which]:
            bad.append((make.__name__, sorted(left), LEFT[make.__name__][which]))
        if which == 2 and any(10.0 in [k[0] for k in keys] for name, keys in left.items()
                              if not _kept_at_10(make.__name__, name)):
            bad.append((make.__name__, "a key is left at 10", left))
    hs.reset()
    assert not bad, bad


def _kept_at_10(scene, curve):
    """The curves that keep their key at 10: a locked Translate X; a nonkeyable Translate Y and a hidden Translate Z;
    BaseAnimation's while a layer is selected."""
    return ((scene == "locked" and curve.endswith("location[0]"))
            or (scene == "nonkeyable" and curve.endswith(("location[1]", "location[2]")))
            or (scene == "layer" and curve.startswith("pCube1Action")))


def test_every_entry_that_removes_all_keys_leaves_the_same():
    _check(CUT_ALL, 0)


def test_every_entry_that_removes_translate_x_keys_leaves_the_same():
    _check(CUT_TX, 1)


def test_every_entry_that_removes_the_keys_at_10_leaves_the_same():
    _check(CUT_AT_10, 2)


def test_a_locked_channel_keeps_its_three_keys_from_every_entry():
    for entries in (CUT_ALL, CUT_TX, CUT_AT_10):
        for name, (curves, _values) in _run(hs.locked, entries).items():
            keys = curves.get("pCube1Action|location[0]")
            assert keys is not None and [(k[0], k[1]) for k in keys] == [(1.0, 1.0), (10.0, 2.0), (20.0, 3.0)], (name, keys)
    hs.reset()


def test_the_keys_next_to_a_removed_key_take_the_same_tangents():
    """Translate X keyed 1 / 2 / 3 at 1 / 10 / 20: with the key at 10 gone the two keys left are flat (no slope at
    the first and the last key), from every entry."""
    for name, (curves, _values) in _run(hs.plain, CUT_AT_10).items():
        keys = curves["pCube1Action|location[0]"]
        assert [(k[0], k[1], k[6], k[7]) for k in keys] == [(1.0, 1.0, 0.0, 0.0), (20.0, 3.0, 0.0, 0.0)], (name, keys)
    hs.reset()


# --- the value right after a cut ---------------------------------------------------------------------------------------

def _translate_x_keyed():
    """pCube1 with Translate X keyed 1 / 2 / 3 at 1 / 10 / 20, at time 10 (Translate X reads 2)."""
    hs.reset()
    hs.pick(hs.cube("pCube1", t=(0.0, 0.0, 0.0), r=(0.0, 0.0, 0.0)))
    for frame, value in ((1, 1.0), (10, 2.0), (20, 3.0)):
        cmds.setKeyframe("pCube1", at="tx", t=frame, v=value)
    bpy.context.scene.frame_set(10)


def _reads():
    """Translate X as the node holds it, as the Channel Box row shows it and as getAttr returns it, in that order
    and with nothing run in between."""
    ob = bpy.data.objects["pCube1"]
    return [round(v, 4) for v in (ob.location.x, cb.get_value(ob, "tx"), cmds.getAttr("pCube1.tx"))]


def test_translate_x_reads_its_curve_right_after_the_key_at_10_went():
    """Like Maya, the attribute reads its curve at once after a cut, from every entry. With the key at 10 gone the
    curve through 1 at 1 and 3 at 20 gives 1.9211 at 10: the node, the Channel Box row and getAttr read that in the
    line after the cut."""
    entries = dict(CUT_AT_10)
    entries.update({
        "cutKey -time 10 -at tx pCube1": lambda: cmds.cutKey("pCube1", t=(10, 10), at="tx"),
        "cutKey -time 10 -at tx -clear pCube1": lambda: cmds.cutKey("pCube1", t=(10, 10), at="tx", cl=True),
        "cutKey -time 10 pCube1.tx": lambda: cmds.cutKey("pCube1.tx", t=(10, 10)),
        "Cut Keys, Start/End 10 10": lambda: hs.key_scope.delete_scope(
            bpy.context, hs.key_scope.KeyScope(time_range="Start/End", start=10, end=10), clipboard=True),
    })
    bad = []
    for name, run in entries.items():
        _translate_x_keyed()
        run()
        got = _reads()
        if got != [1.9211, 1.9211, 1.9211]:
            bad.append((name, got))
    hs.reset()
    assert not bad, bad


def test_translate_x_keeps_its_value_when_every_key_of_it_went():
    """The entries that remove every key of Translate X leave no curve to read: the attribute keeps the 2 it had
    (the kit's own rule)."""
    entries = dict(CUT_ALL)
    entries.update(CUT_TX)
    bad = []
    for name, run in entries.items():
        _translate_x_keyed()
        run()
        got = _reads()
        if got != [2.0, 2.0, 2.0] or hs.curves():
            bad.append((name, got, sorted(hs.curves())))
    hs.reset()
    assert not bad, bad


# --- another channel, changed without a key before the cut -----------------------------------------------------------------

def _translate_y_changed():
    """pCube1 with Translate X and Translate Y keyed 1 / 2 / 3 at 1 / 10 / 20, at time 10, and Translate Y then set
    to 5 with no key."""
    hs.reset()
    hs.pick(hs.cube("pCube1", t=(0.0, 0.0, 0.0), r=(0.0, 0.0, 0.0)))
    for frame, value in ((1, 1.0), (10, 2.0), (20, 3.0)):
        cmds.setKeyframe("pCube1", at="tx", t=frame, v=value)
        cmds.setKeyframe("pCube1", at="ty", t=frame, v=value)
    bpy.context.scene.frame_set(10)
    cmds.setAttr("pCube1.ty", 5)


def _reads_xy():
    """Translate X and Y as the node holds them, as the Channel Box rows show them and as getAttr returns them."""
    ob = bpy.data.objects["pCube1"]
    return [(round(x, 4), round(y, 4)) for x, y in ((ob.location.x, ob.location.y),
                                                    (cb.get_value(ob, "tx"), cb.get_value(ob, "ty")),
                                                    (cmds.getAttr("pCube1.tx"), cmds.getAttr("pCube1.ty")))]


# entry that cuts keys of Translate X alone -> Translate X right after
OTHER_CHANNEL = {
    "cutKey -time 10 -at tx pCube1": (lambda: cmds.cutKey("pCube1", t=(10, 10), at="tx"), 1.9211),
    "cutKey -at tx pCube1": (lambda: cmds.cutKey("pCube1", at="tx"), 2.0),
    "cutKey -time 10 -at tx -clear pCube1": (lambda: cmds.cutKey("pCube1", t=(10, 10), at="tx", cl=True), 1.9211),
    "cutKey -time 10 pCube1.tx": (lambda: cmds.cutKey("pCube1.tx", t=(10, 10)), 1.9211),
    "cutKey -at tx": (lambda: cmds.cutKey(at="tx"), 2.0),
    "cutKey -at translateX -clear": (lambda: cmds.cutKey(at="translateX", cl=True), 2.0),
}
# The Channel Box's own entries on the Translate X row: the whole curve goes, Translate X keeps its 2 and Translate Y
# the 5 set on it
CHANNEL_BOX_ROW = {
    "Channel Box Delete Selected, the Translate X row": lambda: hs.picked_rows("cb_delete_keys", ["tx"]),
    "Channel Box Cut Selected, the Translate X row": lambda: hs.picked_rows("cb_clipboard", ["tx"], action="CUT"),
}
# entry that cuts the key at 10 of both channels: Translate Y's own curve is cut, so it reads that curve like
# Translate X does
BOTH_CHANNELS = {
    "Time Slider Delete": _slider("DELETE"),
    "Time Slider Cut": _slider("CUT"),
    "Delete Keys, Start/End 10 10": CUT_AT_10["Delete Keys, Start/End 10 10"],
    "cutKey -time 10": CUT_AT_10["cutKey -time 10"],
    "cutKey -time 10 pCube1": lambda: cmds.cutKey("pCube1", t=(10, 10)),
}


def test_a_channel_changed_without_a_key_keeps_its_value_when_another_channel_s_keys_are_cut():
    """Like Maya, a cut of Translate X's keys leaves a Translate Y that was changed with no key as it is. Here Translate
    Y was set to 5: it is 5 in the line after the cut and after the scene updated. Only a change of time gives it its
    curve's 2 again. Translate X reads its own curve at once (1.9211 with the key at 10 gone; the 2 it had when its
    curve went)."""
    bad = []
    for name, (run, tx) in OTHER_CHANNEL.items():
        _translate_y_changed()
        run()
        got = [_reads_xy()]
        bpy.context.view_layer.update()
        got.append(_reads_xy())
        if got != [[(tx, 5.0)] * 3] * 2:
            bad.append((name, got))
        bpy.context.scene.frame_set(11)
        bpy.context.scene.frame_set(10)
        if [y for _x, y in _reads_xy()] != [2.0, 2.0, 2.0]:
            bad.append((name, "after the time changed", _reads_xy()))
    hs.reset()
    assert not bad, bad


def test_a_channel_changed_without_a_key_reads_its_curve_when_its_own_key_is_cut():
    """The entries that cut the key at 10 of every channel cut Translate Y's too, and both channels read their
    curves. The curves give 1.9211 here."""
    bad = []
    for name, run in BOTH_CHANNELS.items():
        _translate_y_changed()
        run()
        got = _reads_xy()
        if got != [(1.9211, 1.9211)] * 3:
            bad.append((name, got))
    hs.reset()
    assert not bad, bad


def test_the_channel_box_s_delete_and_cut_selected_leave_the_other_channel_s_value():
    """Delete Selected and Cut Selected on the Translate X row of the Channel Box: Translate Y, set to 5 with no key,
    still reads 5, as after the script command that cuts the same keys."""
    bad = []
    for name, run in CHANNEL_BOX_ROW.items():
        _translate_y_changed()
        run()
        got = _reads_xy()
        if got != [(2.0, 5.0)] * 3:
            bad.append((name, got))
    hs.reset()
    assert not bad, bad


# --- the kept value in other scenes: the rule of the rows above -------------------------------------------------------

# hard scene -> {node the entry takes: (Translate Y once it was moved 3 with no key, Translate Y its curve gives)}
KEPT_IN_HARD = {
    "several": {"pCube1": (5.0, 2.0), "pCube2": (8.0, 5.0), "pCube3": (11.0, 8.0)},
    "hidden": {"pCube1": (5.0, 2.0), "pCube2": (8.0, 5.0)},
    "layer": {"pCube1": (5.0, 2.0)},
    "joint_child": {"joint2": (6.0, 3.0)},
}
KEPT_ENTRIES = ("cutKey -at tx", "cutKey -at translateX -clear")        # of CUT_TX
# Entries that name no channel, in the nonkeyable scene: the grey Translate Y and the hidden Translate Z keep their
# keys there, so moved 3 with no key before the cut they keep their 5 and 6 until the time changes (then 2 and 3).
KEPT_NONKEYABLE = ("Key > Delete Keys", "Key > Cut Keys", "Edit > Keys > Delete Keys", "cutKey", "cutKey -clear",
                   "Delete Keys, Start/End 10 10", "cutKey -time 10", "cutKey -time 10 -clear")
# The cube of _translate_y_changed without a Translate Y key at 10 (its curve gives 1.9211 there), Translate Y set to
# 5 with no key. Entry that cuts the keys at 10 -> Translate Y right after: no entry takes a key of Translate Y's
# curve, so each leaves the 5.
NO_KEY_AT_10 = {
    "cutKey -time 10": 5.0, "cutKey -time 10 pCube1": 5.0, "Delete Keys, Start/End 10 10": 5.0,
    "Time Slider Delete": 5.0, "Time Slider Cut": 5.0,
}
# Lines the same rule reaches that no test here runs, by group.
KEPT_NOT_RUN = {
    "cutKey -at tx and cutKey -at translateX -clear in the hard scenes outside KEPT_IN_HARD":
        "the kit's own rule. The same call of the owner (key_scope.cut_channels) as in KEPT_IN_HARD; "
        "which nodes and curves the entries take in every hard scene is compared above",
    "a channel other than Translate Y changed with no key (Scale, Rotate, Visibility)":
        "the kit's own rule. The owner keeps every curve channel of the node that the cut does not take "
        "(time_hold.values_kept)",
}


def _translate_y():
    return {name: row[1] for name, row in hs.values().items()}


def test_in_hard_scenes_a_channel_changed_without_a_key_keeps_its_value_when_translate_x_is_cut():
    bad = []
    for scene, nodes in KEPT_IN_HARD.items():
        for name in KEPT_ENTRIES:
            _three_keys(getattr(hs, scene))
            others = {n: v for n, v in _translate_y().items() if n not in nodes}
            assert sorted(n.name for n in hs.nodes()) == sorted(nodes), (scene, [n.name for n in hs.nodes()])
            for node in hs.nodes():
                cb.set_value(node, "ty", cb.get_value(node, "ty") + 3.0)
            CUT_TX[name]()
            got = [_translate_y()]
            bpy.context.view_layer.update()
            got.append(_translate_y())
            bpy.context.scene.frame_set(11)
            bpy.context.scene.frame_set(10)
            got.append(_translate_y())
            want = [dict(others, **{n: v[0] for n, v in nodes.items()})] * 2 \
                + [dict(others, **{n: v[1] for n, v in nodes.items()})]
            if got != want:
                bad.append((scene, name, got))
    hs.reset()
    assert not bad, bad


def test_in_the_nonkeyable_scene_the_channels_that_keep_their_keys_keep_a_value_changed_without_a_key():
    entries = dict(CUT_ALL, **CUT_AT_10)
    bad = []
    for name in KEPT_NONKEYABLE:
        _three_keys(hs.nonkeyable)
        for node in hs.nodes():
            cb.set_value(node, "ty", cb.get_value(node, "ty") + 3.0)
            cb.set_value(node, "tz", cb.get_value(node, "tz") + 3.0)
        entries[name]()
        got = [tuple(hs.values()["pCube1"][1:3])]
        bpy.context.view_layer.update()
        got.append(tuple(hs.values()["pCube1"][1:3]))
        bpy.context.scene.frame_set(11)
        bpy.context.scene.frame_set(10)
        got.append(tuple(hs.values()["pCube1"][1:3]))
        if got != [(5.0, 6.0), (5.0, 6.0), (2.0, 3.0)]:
            bad.append((name, got))
    hs.reset()
    assert not bad, bad


def test_a_cut_at_10_where_the_changed_channel_has_no_key_at_10():
    entries = dict(BOTH_CHANNELS)
    bad = []
    for name, ty in NO_KEY_AT_10.items():
        hs.reset()
        hs.pick(hs.cube("pCube1", t=(0.0, 0.0, 0.0), r=(0.0, 0.0, 0.0)))
        for frame, value in ((1, 1.0), (10, 2.0), (20, 3.0)):
            cmds.setKeyframe("pCube1", at="tx", t=frame, v=value)
        for frame, value in ((1, 1.0), (20, 3.0)):
            cmds.setKeyframe("pCube1", at="ty", t=frame, v=value)
        bpy.context.scene.frame_set(10)
        cmds.setAttr("pCube1.ty", 5)
        entries[name]()
        got = [_reads_xy()]
        bpy.context.view_layer.update()
        got.append(_reads_xy())
        bpy.context.scene.frame_set(11)
        bpy.context.scene.frame_set(10)
        got.append(_reads_xy())
        if got != [[(1.9211, ty)] * 3] * 2 + [[(1.9211, 1.9211)] * 3]:
            bad.append((name, got))
    hs.reset()
    assert not bad, bad


# --- a nonkeyable and a hidden channel with keys -------------------------------------------------------------------------

def _translate_keyed_then_flagged():
    """pCube1 with Translate X, Y and Z keyed 1 at 1 and 2 at 10; then Translate Y is made nonkeyable (shown grey in
    the Channel Box) and Translate Z hidden. Time 10."""
    hs.reset()
    hs.pick(hs.cube("pCube1", t=(0.0, 0.0, 0.0), r=(0.0, 0.0, 0.0)))
    for axis in "xyz":
        for frame, value in ((1, 1.0), (10, 2.0)):
            cmds.setKeyframe("pCube1", at="t" + axis, t=frame, v=value)
    hs.grey_ty_hidden_tz()
    bpy.context.scene.frame_set(10)


BOTH, FIRST, GONE, AT_10 = [1.0, 10.0], [1.0], [], [10.0]
# entry -> (run, key times left on Translate X, Y, Z, key times of X, Y, Z on the clipboard or None = not looked at)
NONKEYABLE = {
    # no channel named: the keyable Translate X alone
    "cutKey pCube1": (lambda: cmds.cutKey("pCube1"), GONE, BOTH, BOTH, (BOTH, GONE, GONE)),
    "cutKey -clear pCube1": (lambda: cmds.cutKey("pCube1", cl=True), GONE, BOTH, BOTH, None),
    "cutKey, the selection": (lambda: cmds.cutKey(), GONE, BOTH, BOTH, (BOTH, GONE, GONE)),
    "cutKey -time 10 pCube1": (lambda: cmds.cutKey("pCube1", t=(10, 10)), FIRST, BOTH, BOTH, None),
    "Key > Cut Keys": (lambda: bpy.ops.allset.menu_item(item="Key/Cut Keys"), GONE, BOTH, BOTH, (BOTH, GONE, GONE)),
    "Key > Delete Keys": (lambda: bpy.ops.allset.menu_item(item="Key/Delete Keys"), GONE, BOTH, BOTH, None),
    "Edit > Keys > Cut Keys": (lambda: bpy.ops.allset.menu_item(item="Edit/Keys/Cut Keys"),
                               GONE, BOTH, BOTH, (BOTH, GONE, GONE)),
    "Edit > Keys > Delete Keys": (lambda: bpy.ops.allset.menu_item(item="Edit/Keys/Delete Keys"),
                                  GONE, BOTH, BOTH, None),
    "Delete Keys, Start/End 10 10": (lambda: hs.key_scope.delete_scope(
        bpy.context, hs.key_scope.KeyScope(time_range="Start/End", start=10, end=10)), FIRST, BOTH, BOTH, None),
    # the channel named: its keys go, grey or hidden
    "cutKey -at ty pCube1": (lambda: cmds.cutKey("pCube1", at="ty"), BOTH, GONE, BOTH, (GONE, BOTH, GONE)),
    "cutKey -at tz pCube1": (lambda: cmds.cutKey("pCube1", at="tz"), BOTH, BOTH, GONE, (GONE, GONE, BOTH)),
    "cutKey pCube1.ty": (lambda: cmds.cutKey("pCube1.ty"), BOTH, GONE, BOTH, None),
    "cutKey -at translate pCube1": (lambda: cmds.cutKey("pCube1", at="translate"), GONE, GONE, GONE,
                                    (BOTH, BOTH, BOTH)),
    "Channel Box Delete Selected, the Translate Y row": (lambda: hs.picked_rows("cb_delete_keys", ["ty"]),
                                                         BOTH, GONE, BOTH, None),
    "Channel Box Delete Selected, the Translate X and Y rows": (
        lambda: hs.picked_rows("cb_delete_keys", ["tx", "ty"]), GONE, GONE, BOTH, None),
    "Channel Box Cut Selected, the Translate Y row": (lambda: hs.picked_rows("cb_clipboard", ["ty"], action="CUT"),
                                                      BOTH, GONE, BOTH, (GONE, BOTH, GONE)),
    "Time Slider Delete, range 1 to 11": (_slider("DELETE", 1, 11), GONE, BOTH, BOTH, None),
    "Time Slider Delete, range 9 to 11": (_slider("DELETE", 9, 11), FIRST, BOTH, BOTH, None),
    "Time Slider Delete at 10": (_slider("DELETE"), FIRST, BOTH, BOTH, None),
    "Time Slider Cut, range 1 to 11": (_slider("CUT", 1, 11), GONE, BOTH, BOTH, (BOTH, GONE, GONE)),
    "Time Slider Cut, range 9 to 11": (_slider("CUT", 9, 11), FIRST, BOTH, BOTH, (AT_10, GONE, GONE)),
    "Time Slider Cut at 10": (_slider("CUT"), FIRST, BOTH, BOTH, (AT_10, GONE, GONE)),
    # a copy leaves every key and holds what its cut would take
    "Key > Copy Keys": (lambda: bpy.ops.allset.menu_item(item="Key/Copy Keys"), BOTH, BOTH, BOTH, (BOTH, GONE, GONE)),
    "Edit > Keys > Copy Keys": (lambda: bpy.ops.allset.menu_item(item="Edit/Keys/Copy Keys"),
                                BOTH, BOTH, BOTH, (BOTH, GONE, GONE)),
    "Copy Keys, Start/End 10 10": (lambda: hs.key_scope.copy_scope(
        bpy.context, hs.key_scope.KeyScope(time_range="Start/End", start=10, end=10)),
        BOTH, BOTH, BOTH, (AT_10, GONE, GONE)),
    "Time Slider Copy, range 1 to 11": (_slider("COPY", 1, 11), BOTH, BOTH, BOTH, (BOTH, GONE, GONE)),
    "Time Slider Copy at 10": (_slider("COPY"), BOTH, BOTH, BOTH, (AT_10, GONE, GONE)),
    "Channel Box Copy Selected, the Translate Y row": (lambda: hs.picked_rows("cb_clipboard", ["ty"], action="COPY"),
                                                       BOTH, BOTH, BOTH, (GONE, BOTH, GONE)),
}


def _clipboard_times():
    """Key times of Translate X, Y, Z on the animation clipboard (from its start)."""
    clip = hs.key_scope._CLIPBOARD
    held = {}
    for node in clip["nodes"]:
        for (_part, rel, index), recs in node.items():
            if rel == "location":
                held[index] = [round(clip["start"] + r[0], 3) for r in recs]
    return tuple(held.get(i, []) for i in range(3))


def test_a_nonkeyable_and_a_hidden_channel_keep_their_keys_unless_the_channel_is_named():
    bad = []
    for name, (run, x, y, z, clip) in NONKEYABLE.items():
        _translate_keyed_then_flagged()
        hs.key_scope._CLIPBOARD.update(nodes=[], span=0.0, start=0.0)
        run()
        left = hs.curves()
        got = tuple([k[0] for k in left.get(f"pCube1Action|location[{i}]", [])] for i in range(3))
        if got != (x, y, z):
            bad.append((name, "left", got))
        if clip is not None and _clipboard_times() != clip:
            bad.append((name, "clipboard", _clipboard_times()))
    hs.reset()
    assert not bad, bad


# entry name starts with -> the undo steps the entry leaves (a script command and a direct call of the owner leave the
# step to their caller)
STEP_NAMES = (
    ("Key > Cut Keys", ["Cut Keys"]), ("Edit > Keys > Cut Keys", ["Cut Keys"]),
    ("Key > Delete Keys", ["Delete Keys"]), ("Edit > Keys > Delete Keys", ["Delete Keys"]),
    ("Key > Copy Keys", ["Copy Keys"]), ("Edit > Keys > Copy Keys", ["Copy Keys"]),
    ("Time Slider ", ["Time Slider Keys"]),
    ("Channel Box Delete Selected", ["Delete Selected"]),
    ("Channel Box Cut Selected", ["Channel Clipboard"]), ("Channel Box Copy Selected", ["Channel Clipboard"]),
    ("cutKey", []), ("Delete Keys, Start/End", []), ("Copy Keys, Start/End", []),
)


def test_each_entry_leaves_its_one_undo_step_in_the_nonkeyable_scene():
    """With Translate Y grey and Translate Z hidden every entry still leaves the one undo step it leaves elsewhere,
    under the same name."""
    bad = []
    for name, (run, _x, _y, _z, _clip) in NONKEYABLE.items():
        _translate_keyed_then_flagged()
        with hs.Steps() as steps:
            run()
        want = next(names for start, names in STEP_NAMES if name.startswith(start))
        if steps.names != want:
            bad.append((name, steps.names, want))
    hs.reset()
    assert not bad, bad


# --- pasting what a copy took ------------------------------------------------------------------------------------------

def _pasted(copy, paste):
    """Key times of Translate X, Y, Z on a new cube pCube2 after ``copy`` on the flagged pCube1 and ``paste`` on
    pCube2 at time 20."""
    _translate_keyed_then_flagged()
    hs.key_scope._CLIPBOARD.update(nodes=[], span=0.0, start=0.0)
    copy()
    bpy.context.window_manager.allset_time_range_on = False
    hs.pick(hs.cube("pCube2", t=(0.0, 0.0, 0.0), r=(0.0, 0.0, 0.0)))
    bpy.context.scene.frame_set(20)
    paste()
    left = hs.curves()
    return tuple([k[0] for k in left.get(f"pCube2Action|location[{i}]", [])] for i in range(3))


def _menu_paste():
    return bpy.ops.allset.menu_item(item="Key/Paste Keys")


# entry -> (copy, paste, key times of Translate X on the new cube)
PASTES = {
    "Time Slider Copy 1 to 11, Time Slider Paste": (_slider("COPY", 1, 11), _slider("PASTE"), [20.0, 29.0]),
    "Time Slider Copy at 10, Time Slider Paste": (_slider("COPY"), _slider("PASTE"), [20.0]),
    "Time Slider Cut 1 to 11, Time Slider Paste": (_slider("CUT", 1, 11), _slider("PASTE"), [20.0, 29.0]),
    "Key > Copy Keys, Key > Paste Keys": (lambda: bpy.ops.allset.menu_item(item="Key/Copy Keys"), _menu_paste,
                                          [20.0, 29.0]),
    "Edit > Keys > Copy Keys, Edit > Keys > Paste Keys": (
        lambda: bpy.ops.allset.menu_item(item="Edit/Keys/Copy Keys"),
        lambda: bpy.ops.allset.menu_item(item="Edit/Keys/Paste Keys"), [20.0, 29.0]),
    "Key > Cut Keys, Key > Paste Keys": (lambda: bpy.ops.allset.menu_item(item="Key/Cut Keys"), _menu_paste,
                                         [20.0, 29.0]),
}


def test_a_paste_after_a_copy_brings_the_keyable_channel_alone():
    """Like Maya, only the keyable channel arrives: copy on pCube1 (Translate Y grey, Translate Z hidden), Paste on a
    new cube at 20. The Time Slider's copy of 1 to 11 lands on 20 and 29, its copy at 10 on 20."""
    bad = []
    for name, (copy, paste, x) in PASTES.items():
        got = _pasted(copy, paste)
        if got != (x, [], []):
            bad.append((name, got))
    hs.reset()
    assert not bad, bad


# --- snapping keys between frames ----------------------------------------------------------------------------------------

def _keys_off_frames(flagged=True):
    """The flagged pCube1 (``flagged`` False: all three channels keyable) with every key moved 0.4 later: 1.4 and
    10.4. Time 10."""
    _translate_keyed_then_flagged()
    if not flagged:
        for axis in "yz":
            cmds.setAttr("pCube1.t" + axis, k=True)
    for fc in hs.mod("compat").id_fcurves(bpy.data.objects["pCube1"]):
        for kp in fc.keyframe_points:
            kp.co.x += 0.4
            kp.handle_left.x += 0.4
            kp.handle_right.x += 0.4
        fc.update()


OFF, SNAPPED, LAST = [1.4, 10.4], [1.0, 10.0], [1.4, 10.0]
# entry -> (run, key times of Translate X afterwards); Translate Y and Z stay on 1.4 and 10.4
SNAPS = {
    "Key > Snap Keys": (lambda: bpy.ops.allset.menu_item(item="Key/Snap Keys"), SNAPPED),
    "Edit > Keys > Snap Keys": (lambda: bpy.ops.allset.menu_item(item="Edit/Keys/Snap Keys"), SNAPPED),
    "Snap Keys, Start/End 1 12": (lambda: hs.key_scope.snap_scope(
        bpy.context, hs.key_scope.KeyScope(time_range="Start/End", start=1, end=12)), SNAPPED),
    "Time Slider Snap, range 1 to 12": (_slider("SNAP", 1, 12), SNAPPED),
    "Time Slider Snap, range 9 to 12": (_slider("SNAP", 9, 12), LAST),
    "Time Slider Snap, range 10 to 11": (_slider("SNAP", 10, 11), LAST),
    "Time Slider Snap at 10": (_slider("SNAP"), LAST),
}


def _translate_times():
    left = hs.curves()
    return tuple([k[0] for k in left.get(f"pCube1Action|location[{i}]", [])] for i in range(3))


def test_a_snap_leaves_the_keys_of_a_nonkeyable_and_a_hidden_channel_between_frames():
    """Like Maya, a snap that names no channel moves the keyable Translate X to whole frames and leaves the grey
    Translate Y and the hidden Translate Z where they are. The keys are on 1.4 and 10.4. With all three keyable all
    three snap."""
    bad = []
    for name, (run, x) in SNAPS.items():
        _keys_off_frames()
        run()
        if _translate_times() != (x, OFF, OFF):
            bad.append((name, _translate_times()))
        _keys_off_frames(flagged=False)
        run()
        if _translate_times() != (x, x, x):
            bad.append((name, "all keyable", _translate_times()))
    hs.reset()
    assert not bad, bad


# --- scaling keys ----------------------------------------------------------------------------------------------------------

def _scale_window(path, **values):
    """Apply in the Scale Keys Options window of menu item ``path`` with ``values`` set."""
    def run():
        res = option_windows.run(option_windows.find_path(path), bpy.context, values)
        assert not isinstance(res, str), res
    return run


KEPT = [(1.0, 1.0), (10.0, 2.0)]
# entry -> (run, the keys (time, value) of Translate X afterwards); Translate Y and Z keep 1 at 1 and 2 at 10
SCALES = {
    "Key > Scale Keys, Time scale 2": (_scale_window("Key/Scale Keys", time_scale=2.0), [(2.0, 1.0), (20.0, 2.0)]),
    "Edit > Keys > Scale Keys, Time scale 2": (_scale_window("Edit/Keys/Scale Keys", time_scale=2.0),
                                               [(2.0, 1.0), (20.0, 2.0)]),
    "Scale Keys, Start/End 1 10, Time scale 2": (_scale_window(
        "Key/Scale Keys", time_range="Start/End", start=1.0, end=10.0, time_scale=2.0), [(2.0, 1.0), (20.0, 2.0)]),
    "Scale Keys, Start/End 1 10, keys outside move along": (_scale_window(
        "Key/Scale Keys", time_range="Start/End", start=1.0, end=10.0, time_scale=2.0, only_specified=False),
        [(2.0, 1.0), (20.0, 2.0)]),
    "Scale Keys, method Start/End, new times 1 39": (_scale_window(
        "Key/Scale Keys", method="Start/End", new_start=1.0, new_end=39.0), [(1.0, 1.0), (39.0, 2.0)]),
    "Scale Keys, Value scale 2": (_scale_window("Key/Scale Keys", value_scale=2.0), [(1.0, 2.0), (10.0, 4.0)]),
}


def _translate_keys(node="pCube1"):
    left = hs.curves()
    return tuple([(k[0], round(k[1], 4)) for k in left.get(f"{node}Action|location[{i}]", [])] for i in range(3))


def test_scale_keys_leaves_the_keys_of_a_nonkeyable_and_a_hidden_channel_as_they_are():
    """Like Maya, Key > Scale Keys leaves the keys of a nonkeyable and a hidden channel alone. With Time scale 2 on
    pCube1 (Translate Y grey, Translate Z hidden) the keys of the keyable Translate X go to 2 and 20, those of
    Translate Y and Z stay on 1 and 10. With all three keyable all three are scaled."""
    bad = []
    for name, (run, x) in SCALES.items():
        _translate_keyed_then_flagged()
        run()
        if _translate_keys() != (x, KEPT, KEPT):
            bad.append((name, _translate_keys()))
        _translate_keyed_then_flagged()
        for axis in "yz":
            cmds.setAttr("pCube1.t" + axis, k=True)
        run()
        if _translate_keys() != (x, x, x):
            bad.append((name, "all keyable", _translate_keys()))
    hs.reset()
    assert not bad, bad


# --- the script command keyframe -------------------------------------------------------------------------------------------

LATER, HIGHER = [(6.0, 1.0), (15.0, 2.0)], [(1.0, 2.0), (10.0, 3.0)]
# entry -> (run, the number returned, the keys (time, value) of Translate X, Y, Z afterwards)
KEYFRAME_EDITS = {
    # no channel named: the keyable Translate X alone
    "keyframe -e -r -tc 5 pCube1": (lambda: cmds.keyframe("pCube1", e=True, r=True, tc=5), 1, LATER, KEPT, KEPT),
    "keyframe -e -r -vc 1 pCube1": (lambda: cmds.keyframe("pCube1", e=True, r=True, vc=1), 1, HIGHER, KEPT, KEPT),
    "keyframe -e -a -vc 7 pCube1": (lambda: cmds.keyframe("pCube1", e=True, a=True, vc=7), 1,
                                    [(1.0, 7.0), (10.0, 7.0)], KEPT, KEPT),
    "keyframe -e -r -tc 5 -time 10 pCube1": (lambda: cmds.keyframe("pCube1", e=True, r=True, tc=5, t=(10, 10)), 1,
                                             [(1.0, 1.0), (15.0, 2.0)], KEPT, KEPT),
    "keyframe -e -r -tc 5 -vc 1 pCube1": (lambda: cmds.keyframe("pCube1", e=True, r=True, tc=5, vc=1), 1,
                                          [(6.0, 2.0), (15.0, 3.0)], KEPT, KEPT),
    "keyframe -e -r -tc 5, the selection": (lambda: cmds.keyframe(e=True, r=True, tc=5), 1, LATER, KEPT, KEPT),
    # the channel named: its keys change, grey or hidden
    "keyframe -e -r -tc 5 -at ty pCube1": (lambda: cmds.keyframe("pCube1", e=True, r=True, tc=5, at="ty"), 1,
                                           KEPT, LATER, KEPT),
    "keyframe -e -r -tc 5 pCube1.ty": (lambda: cmds.keyframe("pCube1.ty", e=True, r=True, tc=5), 1, KEPT, LATER, KEPT),
    "keyframe -e -r -tc 5 -at tz pCube1": (lambda: cmds.keyframe("pCube1", e=True, r=True, tc=5, at="tz"), 1,
                                           KEPT, KEPT, LATER),
    "keyframe -e -r -vc 1 pCube1.tz": (lambda: cmds.keyframe("pCube1.tz", e=True, r=True, vc=1), 1, KEPT, KEPT, HIGHER),
    "keyframe -e -r -tc 5 -at translate pCube1": (
        lambda: cmds.keyframe("pCube1", e=True, r=True, tc=5, at="translate"), 3, LATER, LATER, LATER),
    "keyframe -e -r -tc 5 -at tx -at ty -at tz pCube1": (
        lambda: cmds.keyframe("pCube1", e=True, r=True, tc=5, at=["tx", "ty", "tz"]), 3, LATER, LATER, LATER),
}
# entry -> (run, what it returns)
KEYFRAME_QUERIES = {
    "keyframe -q -tc pCube1": (lambda: cmds.keyframe("pCube1", q=True, tc=True), [1.0, 10.0]),
    "keyframe -q -vc pCube1": (lambda: cmds.keyframe("pCube1", q=True, vc=True), [1.0, 2.0]),
    "keyframe -q -kc pCube1": (lambda: cmds.keyframe("pCube1", q=True, kc=True), 2),
    "keyframe -q -kc, the selection": (lambda: cmds.keyframe(q=True, kc=True), 2),
    "keyframe -q -kc -time 10 pCube1": (lambda: cmds.keyframe("pCube1", q=True, kc=True, t=(10, 10)), 1),
    "keyframe -q -kc -at ty pCube1": (lambda: cmds.keyframe("pCube1", q=True, kc=True, at="ty"), 2),
    "keyframe -q -kc pCube1.tz": (lambda: cmds.keyframe("pCube1.tz", q=True, kc=True), 2),
}


def test_keyframe_on_a_node_changes_the_keyable_channel_alone_unless_the_channel_is_named():
    """Like Maya, keyframe -edit on a node changes the keyable channels alone, and a channel named is changed whatever
    its flags: on pCube1 (Translate Y grey, Translate Z hidden), or on the selection, it moves the keys of Translate X
    and returns 1."""
    bad = []
    for name, (run, count, x, y, z) in KEYFRAME_EDITS.items():
        _translate_keyed_then_flagged()
        got = run()
        if got != count or _translate_keys() != (x, y, z):
            bad.append((name, got, _translate_keys()))
    hs.reset()
    assert not bad, bad


def test_keyframe_query_on_a_node_reads_the_keyable_channel_alone():
    """Like Maya, keyframe -query on a node reads the keyable channels alone and changes nothing: on pCube1 (Translate Y
    grey, Translate Z hidden) it returns the keys of Translate X."""
    bad = []
    for name, (run, want) in KEYFRAME_QUERIES.items():
        _translate_keyed_then_flagged()
        got = run()
        if got != want or _translate_keys() != (KEPT, KEPT, KEPT):
            bad.append((name, got, _translate_keys()))
    hs.reset()
    assert not bad, bad


def _translate_x_in_a_state(flags):
    """pCube1 with Translate X keyed 1 at 1 and 2 at 10 and Translate Y keyed 1 at 1; then Translate X takes
    ``flags``. Time 10."""
    hs.reset()
    hs.pick(hs.cube("pCube1", t=(0.0, 0.0, 0.0), r=(0.0, 0.0, 0.0)))
    for frame, value in ((1, 1.0), (10, 2.0)):
        cmds.setKeyframe("pCube1", at="tx", t=frame, v=value)
    cmds.setKeyframe("pCube1", at="ty", t=1, v=1.0)
    for flag in flags:
        cmds.setAttr("pCube1.tx", **flag)
    bpy.context.scene.frame_set(10)


GREY, HIDDEN, LOCK = [{"k": False}, {"cb": True}], [{"k": False}, {"cb": False}], [{"l": True}]
# the state of Translate X -> (its flags,
#     what keyframe -e -r -tc 5 pCube1 returns, the keys of Translate X and of Translate Y after it,
#     the keys of Translate X and of Translate Y after keyframe -e -r -vc 1 pCube1,
#     what keyframe -q -kc pCube1 returns)
ONE_CHANNEL = {
    "keyable": ((), 2, LATER, [(6.0, 1.0)], HIGHER, [(1.0, 2.0)], 3),
    "nonkeyable, shown": (GREY, 1, KEPT, [(6.0, 1.0)], KEPT, [(1.0, 2.0)], 1),
    "nonkeyable, hidden": (HIDDEN, 1, KEPT, [(6.0, 1.0)], KEPT, [(1.0, 2.0)], 1),
    "locked": (LOCK, 1, KEPT, [(6.0, 1.0)], KEPT, [(1.0, 2.0)], 1),
    "locked and nonkeyable": (GREY + LOCK, 1, KEPT, [(6.0, 1.0)], KEPT, [(1.0, 2.0)], 1),
}


def test_keyframe_on_a_node_with_translate_x_keyable_nonkeyable_hidden_or_locked():
    """Translate X with two keys beside Translate Y with one: keyframe on the node moves, raises and counts the keys
    of Translate X only while it is keyable and not locked, like Maya; Translate Y's key always goes along."""
    bad = []
    for name, (flags, count, x, y, x_up, y_up, keys) in ONE_CHANNEL.items():
        _translate_x_in_a_state(flags)
        got = cmds.keyframe("pCube1", e=True, r=True, tc=5)
        if got != count or _translate_keys()[:2] != (x, y):
            bad.append((name, "-tc 5", got, _translate_keys()))
        _translate_x_in_a_state(flags)
        cmds.keyframe("pCube1", e=True, r=True, vc=1)
        if _translate_keys()[:2] != (x_up, y_up):
            bad.append((name, "-vc 1", _translate_keys()))
        _translate_x_in_a_state(flags)
        got = cmds.keyframe("pCube1", q=True, kc=True)
        if got != keys:
            bad.append((name, "-kc", got))
    hs.reset()
    assert not bad, bad


# entry -> (run, what it returns with Translate X, keyed at 1 and 10, locked beside a free Translate Y keyed at 1)
LOCKED_QUERIES = {
    "keyframe -q -kc pCube1": (lambda: cmds.keyframe("pCube1", q=True, kc=True), 1),
    "keyframe -q -kc pCube1.tx": (lambda: cmds.keyframe("pCube1.tx", q=True, kc=True), 0),
    "keyframe -q -kc -at tx pCube1": (lambda: cmds.keyframe("pCube1", q=True, kc=True, at="tx"), 0),
    "keyframe -q -kc -at translate pCube1": (lambda: cmds.keyframe("pCube1", q=True, kc=True, at="translate"), 1),
    "keyframe -q -kc, the selection": (lambda: cmds.keyframe(q=True, kc=True), 1),
    "keyframe -q -kc -time 10 pCube1": (lambda: cmds.keyframe("pCube1", q=True, kc=True, t=(10, 10)), 0),
    "keyframe -q -tc pCube1": (lambda: cmds.keyframe("pCube1", q=True, tc=True), [1.0]),
    "keyframe -q -vc pCube1": (lambda: cmds.keyframe("pCube1", q=True, vc=True), [1.0]),
    "keyframe -q -tc pCube1.tx": (lambda: cmds.keyframe("pCube1.tx", q=True, tc=True), None),
    "keyframe -q -vc pCube1.tx": (lambda: cmds.keyframe("pCube1.tx", q=True, vc=True), None),
}


def test_keyframe_query_leaves_a_locked_channel_out():
    """keyframe -query -keyframeCount leaves the keys of a locked Translate X out, with the node named and with the
    channel named, like Maya; the other queries follow it, and so does a joint (the kit's own rule). With the lock off
    they are counted again."""
    bad = []
    for name, (run, want) in LOCKED_QUERIES.items():
        _translate_x_in_a_state(LOCK)
        got = run()
        if got != want or _translate_keys()[:2] != (KEPT, [(1.0, 1.0)]):
            bad.append((name, got, _translate_keys()))
    _translate_x_in_a_state(LOCK)
    cmds.setAttr("pCube1.tx", l=False)
    got = (cmds.keyframe("pCube1", q=True, kc=True), cmds.keyframe("pCube1.tx", q=True, kc=True))
    if got != (3, 2):
        bad.append(("unlocked", got))
    hs.build(hs.joint_child, late=True)
    for frame in (1, 10):
        cmds.setKeyframe("joint2", at="translate", t=frame)
    before = cmds.keyframe("joint2", q=True, kc=True, at="translate")
    cmds.setAttr("joint2.tx", l=True)
    got = (before, cmds.keyframe("joint2", q=True, kc=True, at="translate"), cmds.keyframe("joint2.tx", q=True, kc=True))
    if got != (6, 4, 0):
        bad.append(("a joint", got))
    hs.reset()
    assert not bad, bad


# --- the same rule in the hard scenes ------------------------------------------------------------------------------------

def _grey_ty_hidden_tz_joint2():
    cmds.setAttr("joint2.ty", k=False)
    cmds.setAttr("joint2.ty", cb=True)
    cmds.setAttr("joint2.tz", k=False)
    cmds.setAttr("joint2.tz", cb=False)


# scene -> (scene, what makes Translate Y grey and Translate Z hidden on one node, the curves no entry may change,
#           curves in the file, curves of each node on the clipboard after a copy or a cut (sorted))
HARD = {
    # three cubes picked, pCube1 flagged
    "several": (hs.several, hs.grey_ty_hidden_tz, ("pCube1Action|location[1]", "pCube1Action|location[2]"), 30,
                [8, 10, 10]),
    # pCube1 hidden and flagged, picked with pCube2
    "hidden": (hs.hidden, hs.grey_ty_hidden_tz, ("pCube1Action|location[1]", "pCube1Action|location[2]"), 20, [8, 10]),
    # pCube1 in the selected AnimLayer1 and flagged; BaseAnimation's Translate X curve is not the selected layer's
    "layer": (hs.layer, hs.grey_ty_hidden_tz, ("AnimLayer1_pCube1|location[1]", "AnimLayer1_pCube1|location[2]",
                                               "pCube1Action|location[0]"), 11, [8]),
    # joint2 picked in Pose mode and flagged
    "joint_child": (hs.joint_child, _grey_ty_hidden_tz_joint2,
                    ('skeleton1Action|pose.bones["joint2"].location[1]',
                     'skeleton1Action|pose.bones["joint2"].location[2]'), 10, [8]),
}

ALL3, ENDS, LAST1, FIRST2 = [1.0, 10.0, 20.0], [1.0, 20.0], [20.0], [1.0, 10.0]
# entry -> (run, key times of every other curve afterwards, key times of each curve on the clipboard or None)
HARD_ENTRIES = {
    "Time Slider Delete at 10": (_slider("DELETE"), ENDS, None),
    "Time Slider Delete, range 1 to 11": (_slider("DELETE", 1, 11), LAST1, None),
    "Time Slider Cut at 10": (_slider("CUT"), ENDS, AT_10),
    "Time Slider Cut, range 1 to 11": (_slider("CUT", 1, 11), LAST1, FIRST2),
    "Time Slider Copy at 10": (_slider("COPY"), ALL3, AT_10),
    "Time Slider Copy, range 1 to 11": (_slider("COPY", 1, 11), ALL3, FIRST2),
    "Key > Copy Keys": (lambda: bpy.ops.allset.menu_item(item="Key/Copy Keys"), ALL3, ALL3),
}
# the same with every key moved 0.4 later first: the curves no entry may change stay on 1.4, 10.4 and 20.4
HARD_SNAPS = {
    "Time Slider Snap, range 1 to 21": (_slider("SNAP", 1, 21), ALL3),
    "Time Slider Snap at 10": (_slider("SNAP"), [1.4, 10.0, 20.4]),
    "Key > Snap Keys": (lambda: bpy.ops.allset.menu_item(item="Key/Snap Keys"), ALL3),
}


# entries that move the keys of every keyable channel: (run, key times of every other curve afterwards)
HARD_MOVES = {
    "Key > Scale Keys, Time scale 2": (_scale_window("Key/Scale Keys", time_scale=2.0), [2.0, 20.0, 40.0]),
    "keyframe -e -r -tc 5, the selection": (lambda: cmds.keyframe(e=True, r=True, tc=5), [6.0, 15.0, 25.0]),
}
# scene -> what keyframe -q -kc returns on the selection: three keys of each keyable channel
HARD_COUNTS = {"several": 84, "hidden": 54, "layer": 24, "joint_child": 24}


def _times():
    return {name: [k[0] for k in keys] for name, keys in hs.curves(handles=False).items()}


def _hard(make, flag, off_frames=False):
    """Scene ``make`` with every node keyed at 1, 10 and 20 and then flagged, at time 10; ``off_frames``: every key of
    the file moved 0.4 later. Returns the key times per curve."""
    _three_keys(make)
    flag()
    if off_frames:
        for act in bpy.data.actions:
            for lay in act.layers:
                for strip in lay.strips:
                    for bag in strip.channelbags:
                        for fc in bag.fcurves:
                            for kp in fc.keyframe_points:
                                kp.co.x += 0.4
                                kp.handle_left.x += 0.4
                                kp.handle_right.x += 0.4
                            fc.update()
    hs.key_scope._CLIPBOARD.update(nodes=[], span=0.0, start=0.0)
    return _times()


def _hard_check(bad, scene, name, before, kept, count, taken):
    after = _times()
    if len(after) != count:
        bad.append((scene, name, "curves", len(after)))
    for curve, times in after.items():
        want = before[curve] if curve in kept else taken
        if times != want:
            bad.append((scene, name, curve, times))
    if any(curve not in after for curve in kept):
        bad.append((scene, name, "a kept curve is gone"))


def test_in_the_hard_scenes_the_nonkeyable_and_the_hidden_channel_keep_their_keys_and_are_not_copied():
    """Several objects with one of them flagged, a hidden object in the selection, an object in the selected
    animation layer and a joint: the Time Slider's Delete, Cut and Copy and Key > Copy Keys take every keyable
    channel's keys of every picked node and leave the grey Translate Y and the hidden Translate Z of the flagged
    node out, of the removal and of the clipboard."""
    bad = []
    for scene, (make, flag, kept, count, held) in HARD.items():
        for name, (run, taken, clip) in HARD_ENTRIES.items():
            before = _hard(make, flag)
            run()
            _hard_check(bad, scene, name, before, kept, count, taken)
            if clip is None:
                continue
            board = hs.key_scope._CLIPBOARD
            if sorted(len(node) for node in board["nodes"]) != held:
                bad.append((scene, name, "clipboard curves", [len(node) for node in board["nodes"]]))
            for node in board["nodes"]:
                for key, recs in node.items():
                    if [round(board["start"] + r[0], 3) for r in recs] != clip:
                        bad.append((scene, name, "clipboard", key, [round(board["start"] + r[0], 3) for r in recs]))
    hs.reset()
    assert not bad, bad


def test_in_the_hard_scenes_a_snap_leaves_the_nonkeyable_and_the_hidden_channel_between_frames():
    bad = []
    for scene, (make, flag, kept, count, _held) in HARD.items():
        for name, (run, taken) in HARD_SNAPS.items():
            before = _hard(make, flag, off_frames=True)
            run()
            _hard_check(bad, scene, name, before, kept, count, taken)
    hs.reset()
    assert not bad, bad


def test_in_the_hard_scenes_scale_keys_and_keyframe_leave_the_nonkeyable_and_the_hidden_channel():
    bad = []
    for scene, (make, flag, kept, count, _held) in HARD.items():
        for name, (run, taken) in HARD_MOVES.items():
            before = _hard(make, flag)
            run()
            _hard_check(bad, scene, name, before, kept, count, taken)
        before = _hard(make, flag)
        got = cmds.keyframe(q=True, kc=True)
        if got != HARD_COUNTS[scene] or _times() != before:
            bad.append((scene, "keyframe -q -kc", got))
    hs.reset()
    assert not bad, bad


# --- a grey custom attribute, and a quaternion node with Rotate X grey ------------------------------------------------

def _custom_attribute_grey():
    """pCube1 with Translate X and a custom attribute extra keyed 1 at 1 and 2 at 10; then extra is made nonkeyable
    (shown grey in the Channel Box). Time 10."""
    hs.reset()
    hs.pick(hs.cube("pCube1", t=(0.0, 0.0, 0.0), r=(0.0, 0.0, 0.0)))
    cmds.addAttr("pCube1", ln="extra", at="double", k=True)
    for frame, value in ((1, 1.0), (10, 2.0)):
        cmds.setKeyframe("pCube1", at="tx", t=frame, v=value)
        cmds.setKeyframe("pCube1", at="extra", t=frame, v=value)
    cmds.setAttr("pCube1.extra", k=False)
    cmds.setAttr("pCube1.extra", cb=True)
    bpy.context.scene.frame_set(10)


def _quaternion_rotate_x_grey():
    """pCube1 in quaternion rotation with Rotate keyed at 1 and 10 (no turn); then Rotate X is made nonkeyable (shown
    grey in the Channel Box). Time 10."""
    hs.reset()
    a = hs.cube("pCube1", t=(0.0, 0.0, 0.0), r=(0.0, 0.0, 0.0))
    a.rotation_mode = 'QUATERNION'
    hs.pick(a)
    for frame in (1, 10):
        bpy.context.scene.frame_set(frame)
        cmds.setKeyframe("pCube1", at="rotate")
    cmds.setAttr("pCube1.rx", k=False)
    cmds.setAttr("pCube1.rx", cb=True)
    bpy.context.scene.frame_set(10)


def _node_keys():
    """{curve: [(time, value)]} of pCube1's own curves."""
    return {name.split("|", 1)[1]: [(k[0], round(k[1], 4)) for k in keys]
            for name, keys in hs.curves(handles=False).items() if name.startswith("pCube1Action|")}


QUAT = ("rotation_quaternion[0]", "rotation_quaternion[1]", "rotation_quaternion[2]", "rotation_quaternion[3]")
# scene -> (make it, {entry: (run, what it returns, the keys (time, value) of the node's curves afterwards)})
FLAGGED_MORE = {
    "custom attribute grey": (_custom_attribute_grey, {
        "Key > Scale Keys, Time scale 2": (_scale_window("Key/Scale Keys", time_scale=2.0), None, {
            "location[0]": [(2.0, 1.0), (20.0, 2.0)], '["extra"][0]': [(1.0, 1.0), (10.0, 2.0)]}),
        "keyframe -q -kc pCube1": (lambda: cmds.keyframe("pCube1", q=True, kc=True), 2, {
            "location[0]": [(1.0, 1.0), (10.0, 2.0)], '["extra"][0]': [(1.0, 1.0), (10.0, 2.0)]}),
        "keyframe -e -r -tc 5 pCube1": (lambda: cmds.keyframe("pCube1", e=True, r=True, tc=5), 1, {
            "location[0]": [(6.0, 1.0), (15.0, 2.0)], '["extra"][0]': [(1.0, 1.0), (10.0, 2.0)]}),
    }),
    # the four quaternion curves are read by Rotate X, Y and Z together: Scale Keys takes them all (Rotate Y and Z
    # are keyable), keyframe on the node counts and changes Rotate Y and Z, two keys each, and leaves Rotate X out.
    # keyframe -edit moves the keys of all four curves, once.
    "quaternion, Rotate X grey": (_quaternion_rotate_x_grey, {
        "Key > Scale Keys, Time scale 2": (_scale_window("Key/Scale Keys", time_scale=2.0), None, {
            QUAT[0]: [(2.0, 1.0), (20.0, 1.0)], QUAT[1]: [(2.0, 0.0), (20.0, 0.0)],
            QUAT[2]: [(2.0, 0.0), (20.0, 0.0)], QUAT[3]: [(2.0, 0.0), (20.0, 0.0)]}),
        "keyframe -q -kc pCube1": (lambda: cmds.keyframe("pCube1", q=True, kc=True), 4, {
            QUAT[0]: [(1.0, 1.0), (10.0, 1.0)], QUAT[1]: [(1.0, 0.0), (10.0, 0.0)],
            QUAT[2]: [(1.0, 0.0), (10.0, 0.0)], QUAT[3]: [(1.0, 0.0), (10.0, 0.0)]}),
        "keyframe -e -r -tc 5 pCube1": (lambda: cmds.keyframe("pCube1", e=True, r=True, tc=5), 2, {
            QUAT[0]: [(6.0, 1.0), (15.0, 1.0)], QUAT[1]: [(6.0, 0.0), (15.0, 0.0)],
            QUAT[2]: [(6.0, 0.0), (15.0, 0.0)], QUAT[3]: [(6.0, 0.0), (15.0, 0.0)]}),
    }),
}


def test_scale_keys_and_keyframe_with_a_grey_custom_attribute_or_a_grey_quaternion_rotate_x():
    bad = []
    for scene, (make, entries) in FLAGGED_MORE.items():
        for name, (run, want, keys) in entries.items():
            make()
            got = run()
            if got != want or _node_keys() != keys:
                bad.append((scene, name, got, _node_keys()))
    hs.reset()
    assert not bad, bad


# --- which channels the two forms of the rule pick ------------------------------------------------------------------------

def _channel_keys(node):
    """The node's channels with a curve (Translate .. Visibility and its custom attributes)."""
    keys = [c[0] for c in cb.MAIN if cb.has_channel(node, c[0])] + [cb.CUSTOM_PREFIX + k for k in cb.custom_keys(node)]
    return [k for k in keys if cb.has_curve(node, k)]


def _curve_name(fc):
    return f"{fc.id_data.name}|{fc.data_path}[{fc.array_index}]"


def _picks():
    """{node: (channels keyable_channels takes, channels all of whose curves keyable_curves takes)} of the picked
    nodes."""
    scope = hs.key_scope.KeyScope()
    kept = {_curve_name(ref.fc) for ref in hs.key_scope.keyable_curves(scope, hs.key_scope.scope_curves(
        bpy.context, scope)) if ref.part == "node"}
    out = {}
    for node in hs.nodes():
        keys = _channel_keys(node)
        by_curves = [k for k in keys if all(_curve_name(fc) in kept for fc in cb.channel_fcurves(node, k))]
        out[node.name] = (hs.key_scope.keyable_channels(node, keys), by_curves)
    return out


TRS = ["tx", "ty", "tz", "rx", "ry", "rz", "sx", "sy", "sz"]
ALL_TEN, NO_TY_TZ = TRS + ["v"], ["tx"] + TRS[3:] + ["v"]
# scene -> (make it, {node: the channels keyable_channels takes})
PICKS = {
    "nonkeyable": (_translate_keyed_then_flagged, {"pCube1": ["tx"]}),
    "custom attribute grey": (_custom_attribute_grey, {"pCube1": ["tx"]}),
    "quaternion, Rotate X grey": (_quaternion_rotate_x_grey, {"pCube1": ["ry", "rz"]}),
    "several": (lambda: _hard(hs.several, hs.grey_ty_hidden_tz),
                {"pCube1": NO_TY_TZ, "pCube2": ALL_TEN, "pCube3": ALL_TEN}),
    "hidden": (lambda: _hard(hs.hidden, hs.grey_ty_hidden_tz), {"pCube1": NO_TY_TZ, "pCube2": ALL_TEN}),
    "layer": (lambda: _hard(hs.layer, hs.grey_ty_hidden_tz), {"pCube1": NO_TY_TZ}),
    "joint_child": (lambda: _hard(hs.joint_child, _grey_ty_hidden_tz_joint2), {"joint2": NO_TY_TZ}),
}
# Where the two forms differ, each with what each does. Rotate X of a quaternion node reads the four curves Rotate Y
# and Z read too: keyable_curves keeps those curves (Rotate Y and Z are keyable), keyable_channels leaves Rotate X out.
PICKS_DIFFER = {"quaternion, Rotate X grey": {"pCube1": ["rx", "ry", "rz"]}}


def test_keyable_curves_and_keyable_channels_pick_the_same_channels_except_where_named():
    """In each scene keyable_channels takes the channels of PICKS, and keyable_curves keeps every curve of those
    channels and no curve of another channel, except in PICKS_DIFFER."""
    bad = []
    for scene, (make, want) in PICKS.items():
        make()
        got = _picks()
        if {n: v[0] for n, v in got.items()} != want:
            bad.append((scene, "keyable_channels", got))
        by_curves = dict(want, **PICKS_DIFFER.get(scene, {}))
        if {n: v[1] for n, v in got.items()} != by_curves:
            bad.append((scene, "keyable_curves", got))
    hs.reset()
    assert not bad, bad
    assert set(PICKS_DIFFER) <= set(PICKS)


def test_the_lists_of_scenes_and_of_the_kit_s_own_rows_name_what_is_there():
    """Every hard scene is run for the nonkeyable rule or has its reason in SCENES_NOT_USED, and KIT_RULE names
    rows that exist."""
    scenes = {make.__name__ for make in hs.SCENES}
    assert set(HARD) | set(SCENES_NOT_USED) | {"plain", "nonkeyable"} == scenes, scenes - set(HARD) - set(SCENES_NOT_USED)
    assert not set(HARD) & set(SCENES_NOT_USED)
    tables = {"NONKEYABLE": NONKEYABLE, "NONKEYABLE clipboard": NONKEYABLE, "PASTES times": PASTES, "SNAPS": SNAPS,
              "SNAPS all keyable": SNAPS, "SCALES": SCALES, "SCALES all keyable": SCALES,
              "KEYFRAME_EDITS": KEYFRAME_EDITS, "LOCKED_QUERIES": LOCKED_QUERIES,
              "KEYFRAME_QUERIES": KEYFRAME_QUERIES, "ONE_CHANNEL returns": ONE_CHANNEL, "OTHER_CHANNEL": OTHER_CHANNEL,
              "BOTH_CHANNELS": BOTH_CHANNELS, "CHANNEL_BOX_ROW": CHANNEL_BOX_ROW, "KEPT_IN_HARD": KEPT_IN_HARD,
              "KEPT_NONKEYABLE": KEPT_NONKEYABLE, "NO_KEY_AT_10": NO_KEY_AT_10, "FLAGGED_MORE": FLAGGED_MORE}
    assert set(KIT_RULE) - {"STEP_NAMES", "HARD"} <= set(tables), set(KIT_RULE) - set(tables)
    assert set(KEPT_IN_HARD) <= scenes and all(name in CUT_TX for name in KEPT_ENTRIES)
    assert all(name in CUT_ALL or name in CUT_AT_10 for name in KEPT_NONKEYABLE)
    assert all(name in BOTH_CHANNELS for name in NO_KEY_AT_10)
    for table, rows in KIT_RULE.items():
        if rows != "*":
            assert all(row in tables[table] for row in rows), (table, [r for r in rows if r not in tables[table]])
    assert all(NONKEYABLE[row][4] is not None for row in KIT_RULE["NONKEYABLE clipboard"])
