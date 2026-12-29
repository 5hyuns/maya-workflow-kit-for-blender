"""What the other channels of a node read after keys were deleted, cut or pasted, from every entry: Key > Delete Keys and
Cut Keys with and without the options, the Time Slider's Delete, Cut and Paste, the key editors, Remove Key, the
Channel Box and the script command cutKey.

A value set with no key on a channel whose own keys the entry leaves alone stays until the time changes, like Maya: after
the keys of one frame, of a range or all the keys of another channel, with Auto Key off and on (it sets no key on that
channel). A channel whose keys changed reads its curve at once. Undo and Redo put every channel on its curve.

A paste from the Time Slider with a range picked goes to the start of the range and takes the place of the keys in it;
the copied time range, as long as the frames it was copied from, is stretched or squeezed onto it, like Maya."""

import bpy

import hard_scenes as hs
import test_keys_one_rule as kr

cmds, cb = hs.cmds, hs.cb
option_windows = hs.mod("operators.option_windows")
time_hold = hs.mod("operators.time_hold")
auto_key = hs.mod("operators.auto_key")

ON_CURVE, KEPT = 1.9211, 5.0        # Translate Y at 10: its curve (1 at 1, 3 at 20), and the value set with no key


# --- the entries -------------------------------------------------------------------------------------------------------

def _slider(action, span=None):
    def run():
        wm = bpy.context.window_manager
        if span is not None:
            wm.allset_time_range = span
        wm.allset_time_range_on = span is not None
        try:
            return bpy.ops.allset.time_keys('EXEC_DEFAULT', True, action=action)
        finally:
            wm.allset_time_range_on = False
    return run


def _options(op, start=None, end=None, **props):
    """The option window's button."""
    if start is not None:
        props["start"] = start
    if end is not None:
        props.update(end=end, time_range="Start/End")
    return lambda: getattr(bpy.ops.allset, op)('EXEC_DEFAULT', True, **props)


def _menu(item):
    return lambda: bpy.ops.allset.menu_item(item=item)


def _editor(action, ui_type, times=(10.0,)):
    """A key editor's command on the keys of Translate X at ``times``."""
    def run():
        for node in hs.nodes():
            mine = {fc.as_pointer() for fc in cb.channel_fcurves(node, "tx")}
            for fc in hs.key_nodes.node_fcurves(node):
                for kp in fc.keyframe_points:
                    on = fc.as_pointer() in mine and kp.co.x in times
                    kp.select_control_point = kp.select_left_handle = kp.select_right_handle = on
                fc.select = fc.as_pointer() in mine
        with kr.Editor(ui_type):
            return bpy.ops.allset.key_edit(action=action)
    return run


def _remove(mode, times=(10.0,)):
    """Keys > Remove Key in the Graph Editor."""
    def run():
        _editor("COPY", 'FCURVES', times)()      # picks the keys of Translate X
        with kr.Editor('FCURVES'):
            return bpy.ops.allset.remove_keys(mode=mode)
    return run


def _rows(op, **props):
    return lambda: hs.picked_rows(op, ["tx"], **props)


# entry -> run. One frame: the key at 10 goes.
ONE_FRAME = {
    "Time Slider Delete": _slider("DELETE"),
    "Time Slider Cut": _slider("CUT"),
    "Delete Keys Options, 10 to 10": _options("opt_delete_keys", 10, 10),
    "Cut Keys Options, 10 to 10": _options("opt_cut_keys", 10, 10),
    "Graph Editor Delete": _editor("DELETE", 'FCURVES'),
    "Graph Editor Cut": _editor("CUT", 'FCURVES'),
    "Dope Sheet Delete": _editor("DELETE", 'DOPESHEET'),
    "Dope Sheet Cut": _editor("CUT", 'DOPESHEET'),
    "cutKey -t 10": lambda: cmds.cutKey(t=10),
    "cutKey -t 10:10 -cl": lambda: cmds.cutKey(t=(10, 10), cl=True),
    "cutKey -t 10 -at tx": lambda: cmds.cutKey(t=10, at="tx"),
    "cutKey -t 10 -at tx -cl": lambda: cmds.cutKey(t=10, at="tx", cl=True),
}
# Keys > Remove Key -> (run, Translate X afterwards, Translate X's key times). It names no range picked in the Time Slider
REMOVE_KEY = {
    "Remove Key > Before Current Time": (_remove("BEFORE"), 2.0, [10.0, 20.0]),
    "Remove Key > After Current Time": (_remove("AFTER"), 2.0, [1.0, 10.0]),
    "Remove Key > Outside Range": (_remove("OUTSIDE", (1.0, 10.0)), 2.0, [1.0, 10.0]),
    "Remove Key > Inside Range (Ripple)": (_remove("RIPPLE", (1.0, 10.0)), 2.999, [1.0, 1.02, 11.0]),
}
# A range around the key at 10
RANGE = {
    "Time Slider Delete, range 8 to 12": _slider("DELETE", (8, 12)),
    "Time Slider Cut, range 8 to 12": _slider("CUT", (8, 12)),
    "Delete Keys Options, 8 to 12": _options("opt_delete_keys", 8, 12),
    "Cut Keys Options, 8 to 12": _options("opt_cut_keys", 8, 12),
    "cutKey -t 8:12": lambda: cmds.cutKey(t=(8, 12)),
    "cutKey -t 8:12 -cl": lambda: cmds.cutKey(t=(8, 12), cl=True),
    "cutKey -t 8:12 -at tx": lambda: cmds.cutKey(t=(8, 12), at="tx"),
}
# Every key of Translate X
ALL_KEYS = {
    "cutKey -at tx": lambda: cmds.cutKey(at="tx"),
    "cutKey -at tx -cl": lambda: cmds.cutKey(at="tx", cl=True),
}
# Every key of Translate X from the Channel Box
CHANNEL_BOX = {
    "Channel Box Delete Selected": _rows("cb_delete_keys"),
    "Channel Box Cut Selected": _rows("cb_clipboard", action="CUT"),
}
# Every key of the keyable channels, in the scene with Translate Y grey (it keeps its keys)
ALL_KEYABLE = {
    "Key > Delete Keys": _menu("Key/Delete Keys"),
    "Key > Cut Keys": _menu("Key/Cut Keys"),
    "Edit > Keys > Delete Keys": _menu("Edit/Keys/Delete Keys"),
    "Edit > Keys > Cut Keys": _menu("Edit/Keys/Cut Keys"),
    "cutKey": lambda: cmds.cutKey(),
    "cutKey -cl": lambda: cmds.cutKey(cl=True),
}
# A key of value 1 of Translate X pasted at 10
PASTE_AT_10 = {
    "Time Slider Paste": _slider("PASTE"),
    "Key > Paste Keys": _menu("Key/Paste Keys"),
    "Edit > Keys > Paste Keys": _menu("Edit/Keys/Paste Keys"),
    "Paste Keys Options, Current": _options("opt_paste_keys", time_range="Current"),
    "Paste Keys Options, Start 10": _options("opt_paste_keys", time_range="Start", start=10),
    "Channel Box Paste Selected": _rows("cb_clipboard", action="PASTE"),
    "Graph Editor Paste": _editor("PASTE", 'FCURVES'),
    "Dope Sheet Paste": _editor("PASTE", 'DOPESHEET'),
}

# --- the rows that follow the kit's own rule, each with the rows whose rule it takes ---------------------------------------

KIT_RULE = {
    "ONE_FRAME": {name: "the rule of the rows beside it" for name in (
        "Graph Editor Delete", "Graph Editor Cut", "Dope Sheet Delete", "Dope Sheet Cut", "cutKey -t 10",
        "cutKey -t 10:10 -cl")},
    "RANGE": {name: "the rule of cutKey -t 8:12 -at tx" for name in (
        "cutKey -t 8:12", "cutKey -t 8:12 -cl")},
    "ALL_KEYABLE": "*",     # the rule with Translate Y grey
    "PASTE_AT_10": {name: "the rule of the Time Slider's Paste" for name in (
        "Key > Paste Keys", "Edit > Keys > Paste Keys", "Paste Keys Options, Start 10", "Channel Box Paste Selected",
        "Graph Editor Paste")},
    "REMOVE_KEY": "*",      # the rule of the key editors' Delete
    # the rule of the plain cube
    "HARD": ("several", "active_out", "pivot", "parent", "quaternion", "centimetres"),
    # they go on pasting at the current time
    "RANGE_NOT_USED": "*",
    "RANGE_PASTES": {"Keyframe marking menu, Paste Keys": "the Time Slider's Paste"},
}
# Known limits, held as the kit has them
OPEN = {
    "the value set by a script": "a value set with setAttr stays after a cut, like one typed in the Channel Box",
    "one key left by a cut": "a range cut down to one key of Translate Y, a value typed without a key, then a "
                             "paste into Translate Y's curve as well: a channel whose keys changed reads its curve",
    "Dope Sheet Paste": "one copied curve pasted in the Dope Sheet goes to the object's other curves as well, so "
                        "Translate Y gets a key too and reads it",
    "hidden, Visibility without a key": "Blender reads a hidden object's curves only when its visibility is animated: "
                                        "Translate X goes on reading the value it had after its key went",
    "Paste Keys Options, Start/End, Replace and Insert": "keys that land after the End time are pasted too",
    "Paste Keys Options, Start/End 10 to 10": "the key is pasted there",
}


# --- scenes --------------------------------------------------------------------------------------------------------------

def _clip(times=(1,), span=(1, 5)):
    """The keys at ``times`` of pCube1's Translate X on the clipboard, copied from the range ``span``."""
    node = hs.nodes()[0]
    fc = cb.channel_fcurves(node, "tx")[0]
    hs.key_scope.copy_picked(bpy.context, [(fc, [kp for kp in fc.keyframe_points if kp.co.x in times])], on=[node],
                             start=span[0], end=span[1])


def _keys(node):
    """Translate X keyed 1 / 2 / 3 at 1 / 10 / 20, Translate Y 1 / 3 at 1 / 20."""
    unit = hs.mod("operators.units").maya_unit()
    for frame, value in ((1, 1.0), (10, 2.0), (20, 3.0)):
        bpy.context.scene.frame_set(frame)
        cb.set_value(node, "tx", value * unit)
        cb.keyframe(node, "tx")
        if frame != 10:
            cb.set_value(node, "ty", value * unit)
            cb.keyframe(node, "ty")


def _scene(make=hs.plain, clip=True):
    """Scene ``make`` with the keys of ``_keys`` on each node, at time 10, and Translate Y then set to 5 with no key."""
    for name in ("delete_keys", "cut_keys", "paste_keys"):
        option_windows.store(name, None)
    hs.build(make, late=True)
    for node in hs.nodes():
        _keys(node)
        if make is hs.hidden:
            cb.keyframe(node, "v")      # Blender reads a hidden object's curves only when its visibility has one
    hs.joint_free.flush(bpy.context, script=True)
    bpy.context.scene.frame_set(10)
    if make.__name__ in hs.LATE:
        hs.LATE[make.__name__]()
    if clip:
        _clip()
    for node in hs.nodes():
        cb.set_value(node, "ty", 5.0 * hs.mod("operators.units").maya_unit())


def _y():
    unit = hs.mod("operators.units").maya_unit()
    return [round(cb.get_value(node, "ty") / unit, 4) for node in hs.nodes()]


def _x():
    unit = hs.mod("operators.units").maya_unit()
    return [round(cb.get_value(node, "tx") / unit, 4) for node in hs.nodes()]


def _x_keys(name="pCube1"):
    fcs = cb.channel_fcurves(bpy.data.objects[name], "tx")
    return [(round(kp.co.x, 3), round(kp.co.y, 4)) for fc in fcs for kp in fc.keyframe_points]


def _redraw():
    """What a redraw does to the values."""
    bpy.context.view_layer.update()


def _after_time_change():
    bpy.context.scene.frame_set(11)
    bpy.context.scene.frame_set(10)
    return _y()


# Translate X at 10 once its key there went, where it is not 1.9211 (BaseAnimation has keys of its own)
X_AT_10 = {"layer": 7.3155}


def _y_keys():
    """The times of Translate Y's keys, per node."""
    return [sorted({round(kp.co.x, 3) for fc in cb.channel_fcurves(node, "ty") for kp in fc.keyframe_points})
            for node in hs.nodes()]


def _auto_on():
    """Auto Key turned on with Translate Y off its curve: it notes the 5."""
    bpy.context.view_layer.update()
    bpy.context.scene.allset_auto_key = True


def _auto_looks():
    """What Auto Key's timer does, before and after one more update."""
    assert not auto_key._reloaded[0], "Auto Key waits for its timer after an undo: it would look at nothing"
    auto_key._flush()
    bpy.context.view_layer.update()
    auto_key._flush()


def _check(entries, x, y, make=hs.plain, scene=None):
    """Each entry with Auto Key off and on: Translate X reads ``x`` and Translate Y ``y``, Translate Y keeps its two
    keys and reads its curve once the time changed."""
    x = X_AT_10.get(make.__name__, x)
    bad = []
    for name, run in entries.items():
        for auto in (False, True):
            (scene or _scene)(make)
            n = len(hs.nodes())
            if auto:
                _auto_on()
            try:
                run()
                _redraw()
                _auto_looks()
                got = (_x(), _y(), _y_keys(), _after_time_change())
            finally:
                bpy.context.scene.allset_auto_key = False
            if got != ([x] * n, [y] * n, [[1.0, 20.0]] * n, [ON_CURVE] * n):
                bad.append((name, "Auto Key" if auto else "", got))
    hs.reset()
    assert not bad, bad


# --- the rule --------------------------------------------------------------------------------------------------------------

def test_the_keys_of_one_frame_went_the_other_channel_keeps_its_value():
    _check(ONE_FRAME, 1.9211, KEPT)


def test_the_keys_of_a_range_went_the_other_channel_keeps_its_value():
    _check(RANGE, 1.9211, KEPT)


def test_every_key_of_a_channel_went_the_other_channel_keeps_its_value():
    _check(ALL_KEYS, 2.0, KEPT)


def test_the_channel_box_s_delete_leaves_the_other_channel_s_value():
    _check(CHANNEL_BOX, 2.0, KEPT)


def test_every_keyable_key_went_a_grey_channel_keeps_its_value():
    _check(ALL_KEYABLE, 2.0, KEPT, hs.nonkeyable)


def test_a_grey_channel_follows_the_same_rule():
    _check(ONE_FRAME, 1.9211, KEPT, hs.nonkeyable)
    _check(RANGE, 1.9211, KEPT, hs.nonkeyable)


# entry -> (Translate Y after it, Translate Y's key times, Translate Y once the time changed), with a key of 2 on Translate
# Y at 10 as well: an entry that takes that key too lets Translate Y read its curve at once, like Maya
Y_KEYED = {
    "Time Slider Delete": (1.9211, [1.0, 20.0], 1.9211),
    "Time Slider Cut": (1.9211, [1.0, 20.0], 1.9211),
    "Delete Keys Options, 10 to 10": (1.9211, [1.0, 20.0], 1.9211),
    "Cut Keys Options, 10 to 10": (1.9211, [1.0, 20.0], 1.9211),
    "Time Slider Delete, range 8 to 12": (1.9211, [1.0, 20.0], 1.9211),
    "Delete Keys Options, 8 to 12": (1.9211, [1.0, 20.0], 1.9211),
    "cutKey -t 10": (1.9211, [1.0, 20.0], 1.9211),
    "cutKey -t 10 -at tx": (5.0, [1.0, 10.0, 20.0], 2.0),
    "cutKey -t 8:12 -at tx": (5.0, [1.0, 10.0, 20.0], 2.0),
    "cutKey -at tx": (5.0, [1.0, 10.0, 20.0], 2.0),
    "Graph Editor Delete": (5.0, [1.0, 10.0, 20.0], 2.0),
}


def test_a_channel_whose_own_key_went_reads_its_curve():
    entries, bad = dict(ONE_FRAME, **RANGE, **ALL_KEYS), []
    unit = hs.mod("operators.units").maya_unit()
    for name, (y, keys, later) in Y_KEYED.items():
        for auto in (False, True):
            _scene()
            node = hs.nodes()[0]
            cb.set_value(node, "ty", 2.0 * unit)
            cb.keyframe(node, "ty")
            bpy.context.view_layer.update()
            cb.set_value(node, "ty", 5.0 * unit)
            if auto:
                _auto_on()
            entries[name]()
            line = _y()
            _redraw()
            _auto_looks()
            got = (line, _y(), _y_keys(), _after_time_change())
            bpy.context.scene.allset_auto_key = False
            if got != ([y], [y], [keys], [later]):
                bad.append((name, auto, got))
    hs.reset()
    assert not bad, bad


def test_a_paste_at_one_frame_leaves_the_other_channel_s_value():
    bad = []
    for name, run in PASTE_AT_10.items():
        for auto in (False, True):
            _scene()
            if name in ("Graph Editor Paste", "Dope Sheet Paste"):
                _editor("COPY", 'FCURVES' if name == "Graph Editor Paste" else 'DOPESHEET', (1.0,))()
                cb.set_value(hs.nodes()[0], "ty", 5.0 * hs.mod("operators.units").maya_unit())
            if auto:
                _auto_on()
            run()
            _redraw()
            _auto_looks()
            bpy.context.scene.allset_auto_key = False
            got = (_x_keys(), _x(), _y(), _y_keys())
            y, keys = (1.0, [1.0, 10.0, 20.0]) if name in OPEN else (KEPT, [1.0, 20.0])
            # the Channel Box's Paste joins the pasted key to the curve: it takes the curve's 2 there
            x = 2.0 if name == "Channel Box Paste Selected" else 1.0
            if got != ([(1.0, 1.0), (10.0, x), (20.0, 3.0)], [x], [y], [keys]):
                bad.append((name, auto, got))
    hs.reset()
    assert not bad, bad


# Entries of one frame / a range that run in the hard scenes: one of each way in
HARD_ONE = ("Time Slider Delete", "Delete Keys Options, 10 to 10", "Graph Editor Delete", "cutKey -t 10",
            "cutKey -t 10 -at tx")
HARD_RANGE = ("Time Slider Delete, range 8 to 12", "Delete Keys Options, 8 to 12", "cutKey -t 8:12",
              "cutKey -t 8:12 -at tx")
# The Graph Editor shows no curves of a hidden object, nor of the active object when it is not selected, so nothing of
# it is cut there
HARD_WITHOUT = {"hidden": ("Graph Editor Delete",), "active_out": ("Graph Editor Delete",)}
HARD = ("several", "hidden", "active_out", "pivot", "parent", "quaternion", "centimetres", "layer", "joint_child")
HARD_NOT_USED = {
    "constraint": "what a constrained channel shows after a key command is not looked at here",
    "locked": "a locked Translate X keeps its keys: nothing is cut",
    "centimetre_units": "centimetres is the scene with another length unit",
    "layer_base": "with BaseAnimation selected the node's curves are those of a plain cube",
    "joint_root": "joint_child is the joint scene",
    "joint_posed": "joint_child is the joint scene",
    "skeleton_object": "the skeleton object's own channels are those of a plain object",
    "skeleton_edit": "skeleton edit changes how joints are picked, not what a channel reads",
}


def test_the_rule_in_the_hard_scenes():
    for scene in HARD:
        make = getattr(hs, scene)
        _check({k: ONE_FRAME[k] for k in HARD_ONE if k not in HARD_WITHOUT.get(scene, ())}, 1.9211, KEPT, make)
        _check({k: RANGE[k] for k in HARD_RANGE}, 1.9211, KEPT, make)


def test_a_range_with_no_key_in_it_changes_nothing():
    for name, run in {"Time Slider Delete, range 12 to 15": _slider("DELETE", (12, 15)),
                      "cutKey -t 12:15": lambda: cmds.cutKey(t=(12, 15)),
                      "cutKey -t 12": lambda: cmds.cutKey(t=12)}.items():
        _scene()
        run()
        _redraw()
        assert _y() == [KEPT], (name, _y())
    hs.reset()


def test_a_script_reads_the_value_set_in_the_line_after_the_cut():
    """In the line after ``cutKey -t 10 -at tx`` Translate X reads its curve and Translate Y the value set on it, like
    Maya, and so it does once the view is drawn."""
    _scene()
    cmds.cutKey("pCube1", t=10, at="tx")
    got = [round(cmds.getAttr("pCube1." + a), 4) for a in ("tx", "ty")]
    assert got == [1.9211, 5.0], got
    _redraw()
    assert _y() == [KEPT], (OPEN["the value set by a script"], _y())
    hs.reset()


def test_what_a_script_sets_after_the_cut_stays():
    """``cutKey -t 10``, then Translate Y set to 7 with no key: it reads 7. Two cuts one after the other keep it too."""
    _scene()
    cmds.cutKey(t=10)
    cmds.setAttr("pCube1.ty", 7)
    _redraw()
    assert _y() == [7.0], _y()
    cmds.cutKey(t=20, at="tx")
    _redraw()
    assert (_y(), _x()) == ([7.0], [1.0]), (_y(), _x())
    hs.reset()


def test_undo_and_redo_put_the_channel_on_its_curve():
    """The value set with no key is not there again, like Maya."""
    bad = []
    for name in ("Time Slider Delete", "Time Slider Delete, range 8 to 12", "Delete Keys Options, 8 to 12"):
        _scene()
        bpy.ops.ed.undo_push(message="Set")
        dict(ONE_FRAME, **RANGE)[name]()
        got = [_y()]
        bpy.ops.ed.undo()
        _redraw()
        got.append((_y(), [t for t, _v in _x_keys()]))
        bpy.ops.ed.redo()
        _redraw()
        got.append((_y(), [t for t, _v in _x_keys()]))
        auto_key._reload_seen()         # the timer after an undo, or Auto Key would look at nothing from here on
        if got != [[KEPT], ([ON_CURVE], [1.0, 10.0, 20.0]), ([ON_CURVE], [1.0, 20.0])]:
            bad.append((name, got))
    hs.reset()
    assert not bad, bad


def test_remove_key_leaves_the_other_channel_s_value():
    """Keys > Remove Key in the Graph Editor. Inside Range (Ripple) closes the gap:
    Translate X's key at 10 moves next to the one at 1."""
    bad = []
    for name, (run, x, times) in REMOVE_KEY.items():
        for auto in (False, True):
            _scene()
            if auto:
                _auto_on()
            run()
            _redraw()
            _auto_looks()
            bpy.context.scene.allset_auto_key = False
            got = (_x(), [t for t, _v in _x_keys()], _y(), _y_keys())
            if got != ([x], times, [KEPT], [[1.0, 20.0]]):
                bad.append((name, auto, got))
    hs.reset()
    assert not bad, bad


# --- Auto Key ---------------------------------------------------------------------------------------------------------------

AUTO_ENTRIES = {
    "Time Slider Delete, range 8 to 12": RANGE["Time Slider Delete, range 8 to 12"],
    "Time Slider Paste, range 8 to 12": _slider("PASTE", (8, 12)),
    "Delete Keys Options, 8 to 12": RANGE["Delete Keys Options, 8 to 12"],
    "cutKey -t 8:12": RANGE["cutKey -t 8:12"],
    "cutKey -t 10": ONE_FRAME["cutKey -t 10"],
    "Time Slider Delete": ONE_FRAME["Time Slider Delete"],
}


def test_auto_key_sets_no_key_after_a_middle_drag_of_the_time():
    """Auto Key on, the time dragged from 1 to 10 with the middle button (every channel keeps its value of time 1), then
    keys of Translate X deleted: Translate Y gets no key at 10."""
    bad = []
    for name, run in AUTO_ENTRIES.items():
        for make in (hs.plain, hs.layer):
            _scene(make)
            scene = bpy.context.scene
            scene.frame_set(1)
            scene.allset_auto_key = True
            time_hold.move_time(scene, 10, time_hold.snapshot())
            _auto_looks()
            run()
            _redraw()
            _auto_looks()
            got = _y_keys()
            scene.allset_auto_key = False
            if got != [[1.0, 20.0]]:
                bad.append((name, make.__name__, got))
    hs.reset()
    assert not bad, bad


def test_auto_key_still_keys_a_value_changed_just_before_the_cut():
    """Auto Key on and Translate Y moved to 5, not looked at yet when the keys of the range go: the 5 is the user's and
    gets its key."""
    bad = []
    for name in ("Time Slider Delete, range 8 to 12", "cutKey -t 8:12"):
        for make in (hs.plain, hs.layer):
            _scene(make)
            scene = bpy.context.scene
            scene.frame_set(10)             # Translate Y on its curve again
            scene.allset_auto_key = True
            cb.set_value(hs.nodes()[0], "ty", 5.0 * hs.mod("operators.units").maya_unit())
            AUTO_ENTRIES[name]()
            _redraw()
            _auto_looks()
            got = (_y(), _y_keys())
            scene.allset_auto_key = False
            if got != ([KEPT], [[1.0, 10.0, 20.0]]):
                bad.append((name, make.__name__, got))
    hs.reset()
    assert not bad, bad


# --- the keys of the two channels on different animation layers -------------------------------------------------------------

def _lower_layer(_make=None):
    """Translate X and Y keyed on BaseAnimation, Translate X on AnimLayer1 too, AnimLayer1 selected; time 10,
    Translate Y set to 5 with no key."""
    _scene(hs.plain)
    scene, node = bpy.context.scene, hs.nodes()[0]
    unit = hs.mod("operators.units").maya_unit()
    scene.frame_set(10)
    assert bpy.ops.allset.anim_layer_create(from_selected=True) == {'FINISHED'}
    scene.allset_anim_layer_index = [e.name for e in scene.allset_anim_layers].index("AnimLayer1")
    hs.mod("operators.anim_layers").sync(scene)
    hs.pick(node)
    for frame, value in ((1, 1.0), (10, 4.0), (20, 3.0)):
        scene.frame_set(frame)
        cb.set_value(node, "tx", value * unit)
        cb.keyframe(node, "tx")
    scene.frame_set(10)
    cb.set_value(node, "ty", 5.0 * unit)


def _y_base_keys():
    layers = hs.mod("operators.anim_layers")
    node = hs.nodes()[0]
    return sorted((round(kp.co.x, 3)) for layer in layers.tracks(node) for fc in layers.layer_curves(node, layer)
                  if (fc.data_path, fc.array_index) == ("location", 1) for kp in fc.keyframe_points)


LOWER_LAYER = {
    "Time Slider Delete, range 8 to 12": KEPT, "Delete Keys Options, 8 to 12": KEPT, "cutKey -t 8:12": KEPT,
    "Time Slider Delete": KEPT, "cutKey -t 10": KEPT,
}


def test_the_rule_with_the_other_channel_s_keys_on_a_lower_layer():
    """Translate X's key at 10 on AnimLayer1 (it gave 4) went: Translate X reads the 2 of BaseAnimation, and Translate
    Y, whose keys are on BaseAnimation, follows the rule of the plain cube."""
    bad = []
    for name, y in LOWER_LAYER.items():
        for auto in (False, True):
            _lower_layer()
            before = _y_base_keys()
            assert before == [1.0, 20.0], before
            if auto:
                _auto_on()
            AUTO_ENTRIES[name]()
            line = _y()
            _redraw()
            _auto_looks()
            got = (line, _x(), _y(), _y_base_keys(), _after_time_change())
            bpy.context.scene.allset_auto_key = False
            want = ([y], [2.0], [y], before, [ON_CURVE])
            if got != want:
                bad.append((name, auto, got))
    hs.reset()
    assert not bad, bad


# --- one owner --------------------------------------------------------------------------------------------------------------

def test_every_entry_goes_through_the_one_owner():
    """``time_hold.values_kept`` runs once for every entry of the tables."""
    entries = dict(ONE_FRAME, **RANGE, **ALL_KEYS, **CHANNEL_BOX, **ALL_KEYABLE, **PASTE_AT_10)
    entries.update({name: row[0] for name, row in list(REMOVE_KEY.items()) + list(RANGE_PASTES.items())})
    real, calls, bad = time_hold.values_kept, [], []
    time_hold.values_kept = lambda *a, **k: (calls.append(1), real(*a, **k))[1]
    try:
        for name, run in entries.items():
            _scene()
            if name in ("Graph Editor Paste", "Dope Sheet Paste"):
                _editor("COPY", 'FCURVES' if name == "Graph Editor Paste" else 'DOPESHEET', (1.0,))()
            del calls[:]
            run()
            if len(calls) != 1:
                bad.append((name, len(calls)))
    finally:
        time_hold.values_kept = real
    hs.reset()
    assert not bad, bad


# --- where Blender decides --------------------------------------------------------------------------------------------------

def test_a_hidden_object_whose_visibility_has_no_key():
    hs.build(hs.hidden, late=True)
    for node in hs.nodes():
        _keys(node)
    bpy.context.scene.frame_set(10)
    for node in hs.nodes():
        cb.set_value(node, "ty", 5.0 * hs.mod("operators.units").maya_unit())
    ONE_FRAME["Time Slider Delete"]()
    _redraw()
    got = (_x(), _y())
    assert got == ([1.9211, 3.0], [KEPT, KEPT]), (OPEN["hidden, Visibility without a key"], got)
    hs.reset()


# --- a range paste --------------------------------------------------------------------------------------------------------

RANGE_PASTES = {
    "Time Slider Paste": (_slider("PASTE", (8, 12)), KEPT),
    "Keyframe marking menu, Paste Keys":
        (lambda: _with_range(lambda: bpy.ops.allset.key_edit(action="PASTE"))(), KEPT),
    "Paste Keys Options, Start/End 8 to 12, Replace": (_options("opt_paste_keys", 8, 12, method="Replace"), KEPT),
    "Paste Keys Options, Start/End 8 to 12, Merge": (_options("opt_paste_keys", 8, 12, method="Merge"), KEPT),
}


def test_a_paste_in_a_range_goes_to_its_start_and_replaces_its_keys():
    """Like Maya, the pasted key lands on the start of the range and the keys in the range are gone. One key of
    Translate X (1 at time 1) is pasted with 8 to 12 picked; Translate X reads 1.1481 at 10 and Translate Y keeps the 5
    set on it until the time changes. From the option window with Merge the key at 10 stays."""
    bad = []
    for name, (run, y) in RANGE_PASTES.items():
        keys, x = [(1.0, 1.0), (8.0, 1.0), (20.0, 3.0)], 1.1481
        if name.endswith("Merge"):
            keys, x = [(1.0, 1.0), (8.0, 1.0), (10.0, 2.0), (20.0, 3.0)], 2.0
        for auto in (False, True):
            _scene()
            if auto:
                _auto_on()
            run()
            _redraw()
            _auto_looks()
            got = (_x_keys(), _x(), _y(), _y_keys(), _after_time_change())
            bpy.context.scene.allset_auto_key = False
            if got != (keys, [x], [y], [[1.0, 20.0]], [ON_CURVE]):
                bad.append((name, auto, got))
    hs.reset()
    assert not bad, bad


def test_a_paste_in_a_range_leaves_the_channels_that_are_not_copied():
    """Translate Y has a key at 10 too: only Translate X was copied, so Translate Y keeps its key there (the kit's own
    rule)."""
    _scene()
    node = hs.nodes()[0]
    cb.keyframe(node, "ty")
    _slider("PASTE", (8, 12))()
    fc = cb.channel_fcurves(node, "ty")[0]
    assert [kp.co.x for kp in fc.keyframe_points] == [1.0, 10.0, 20.0]
    hs.reset()


# range picked in the Time Slider, the times of the copied keys (values 1 / 2 / 3) -> Translate X's keys: the copied keys
# are stretched or squeezed, the first at the start of the range and the last at the frame after it
RANGE_FILLED = {
    ((8, 12), (1, 10)): [(1.0, 1.0), (8.0, 1.0), (13.0, 2.0), (20.0, 3.0)],
    ((8, 12), (1, 10, 20)): [(1.0, 1.0), (8.0, 1.0), (10.368, 2.0), (13.0, 3.0), (20.0, 3.0)],
    ((5, 25), (1,)): [(1.0, 1.0), (5.0, 1.0)],
    ((5, 25), (1, 10)): [(1.0, 1.0), (5.0, 1.0), (26.0, 2.0)],
    ((5, 25), (1, 10, 20)): [(1.0, 1.0), (5.0, 1.0), (14.947, 2.0), (26.0, 3.0)],
}
# Paste Keys Options, Start/End 8 to 12 with Merge: no stretching, the keys that would land after 12 are left out, the
# keys in the range stay
OPTIONS_MERGE = {
    (1, 10): [(1.0, 1.0), (8.0, 1.0), (10.0, 2.0), (20.0, 3.0)],
    (1, 10, 20): [(1.0, 1.0), (8.0, 1.0), (10.0, 2.0), (20.0, 3.0)],
}


def test_several_keys_pasted_in_a_range():
    bad = []
    rows = [(times, want, _slider("PASTE", span)) for (span, times), want in RANGE_FILLED.items()]
    rows += [(times, want, _options("opt_paste_keys", 8, 12, method="Merge")) for times, want in OPTIONS_MERGE.items()]
    for times, want, run in rows:
        _scene(clip=False)
        _clip(times, (times[0], times[-1]))
        run()
        _redraw()
        got = (_x_keys(), _y())
        if got != (want, [KEPT]):
            bad.append((times, want, got))
    hs.reset()
    assert not bad, bad


# entry in OPEN -> Translate X's keys, keys at 1 and 10 copied
OPEN_PASTES = {
    "Paste Keys Options, Start/End, Replace and Insert": [
        (_options("opt_paste_keys", 8, 12, method="Replace"), [(1.0, 1.0), (8.0, 1.0), (17.0, 2.0), (20.0, 3.0)]),
        (_options("opt_paste_keys", 8, 12, method="Insert"),
         [(1.0, 1.0), (8.0, 1.0), (17.0, 2.0), (19.0, 2.0), (29.0, 3.0)])],
    "Paste Keys Options, Start/End 10 to 10": [
        (_options("opt_paste_keys", 10, 10, method="Merge"), [(1.0, 1.0), (10.0, 1.0), (20.0, 3.0)])],
}


def test_a_channel_with_one_key_left_by_a_cut_reads_its_curve_after_a_paste():
    """Cut of 1 to 10 leaves Translate Y its key of 3 at 20; 5 set on it, then a paste into 30 to 39 puts keys on both
    channels: Translate Y reads the 3 of its curve (see OPEN)."""
    _scene(clip=False)
    _slider("CUT", (1, 10))()
    cb.set_value(hs.nodes()[0], "ty", 5.0 * hs.mod("operators.units").maya_unit())
    _slider("PASTE", (30, 39))()
    _redraw()
    assert (_y(), _y_keys()) == ([3.0], [[20.0, 30.0]]), (OPEN["one key left by a cut"], _y(), _y_keys())
    hs.reset()


def test_the_pastes_with_a_known_limit():
    bad = []
    for name, rows in OPEN_PASTES.items():
        for run, want in rows:
            _scene(clip=False)
            _clip((1, 10), (1, 10))
            run()
            if _x_keys() != want:
                bad.append((name, _x_keys()))
    hs.reset()
    assert not bad, bad


def _with_range(run, span=(8, 12)):
    def entry():
        wm = bpy.context.window_manager
        wm.allset_time_range, wm.allset_time_range_on = span, True
        try:
            run()
        finally:
            wm.allset_time_range_on = False
    return entry


# The pastes that are not the Time Slider's, with a range picked in the Time Slider
RANGE_NOT_USED = ("Key > Paste Keys", "Edit > Keys > Paste Keys", "Paste Keys Options, Current")


def test_the_other_pastes_go_to_the_current_time_with_a_range_picked():
    for name in RANGE_NOT_USED:
        _scene()
        _with_range(PASTE_AT_10[name])()
        assert _x_keys() == [(1.0, 1.0), (10.0, 1.0), (20.0, 3.0)], (name, _x_keys())
    hs.reset()


# --- a copy or a cut of a Time Slider range is as long as its frames ----------------------------------------------------------

def _marking(action, span):
    return _with_range(lambda: bpy.ops.allset.key_edit(action=action), span)


# (range copied, range pasted into or None: at time 10) -> Translate X's keys after Copy and Paste, after Cut and Paste.
# A range of 1 to 11 is 11 frames long, so its key at 10 lands at 20 + 9 * 6 / 11 in the range 20 to 25
COPIED_RANGES = {
    ((1, 11), (20, 25)): ([(1.0, 1.0), (10.0, 2.0), (20.0, 1.0), (24.9091, 2.0)], [(20.0, 1.0), (24.9091, 2.0)]),
    ((1, 10), (30, 39)): ([(1.0, 1.0), (10.0, 2.0), (20.0, 3.0), (30.0, 1.0), (39.0, 2.0)],
                          [(20.0, 3.0), (30.0, 1.0), (39.0, 2.0)]),
    ((8, 12), (8, 12)): ([(1.0, 1.0), (10.0, 2.0), (20.0, 3.0)], [(1.0, 1.0), (10.0, 2.0), (20.0, 3.0)]),
    ((8, 12), (30, 34)): ([(1.0, 1.0), (10.0, 2.0), (20.0, 3.0), (32.0, 2.0)],
                          [(1.0, 1.0), (20.0, 3.0), (32.0, 2.0)]),
    ((1, 11), None): ([(1.0, 1.0), (10.0, 1.0), (19.0, 2.0), (20.0, 3.0)],
                      [(10.0, 1.0), (19.0, 2.0), (20.0, 3.0)]),
}


def _x_keys4(name="pCube1"):
    fcs = cb.channel_fcurves(bpy.data.objects[name], "tx")
    return [(round(kp.co.x, 4), round(kp.co.y, 4)) for fc in fcs for kp in fc.keyframe_points]


def test_a_copied_time_slider_range_is_as_long_as_its_frames():
    """Copy and Cut of a range picked in the Time Slider, then Paste into a range or at the current time, from the Time
    Slider's menu and from the keyframe marking menu (the same command)."""
    bad = []
    for (copied, into), wants in COPIED_RANGES.items():
        for action, want in zip(("COPY", "CUT"), wants):
            for name, entry in (("Time Slider", _slider), ("Keyframe marking menu", _marking)):
                if into is None and entry is _marking:
                    continue        # it is the Time Slider's paste at the current time, above
                _scene(clip=False)
                entry(action, copied)()
                entry("PASTE", into)()
                if _x_keys4() != want:
                    bad.append((name, action, copied, into, _x_keys4()))
    hs.reset()
    assert not bad, bad


def test_a_key_on_the_frame_after_the_range_stays():
    """Like Maya, the key on the frame after the range is not taken: Translate X has a key of 4 at 13; one key copied
    from 1 to 5 and pasted into 8 to 12 goes to 8, the key at 10 goes and the one at 13 stays."""
    _scene(clip=False)
    node = hs.nodes()[0]
    cmds.setKeyframe(node.name, at="tx", t=13, v=4)
    _slider("COPY", (1, 5))()
    _slider("PASTE", (8, 12))()
    assert _x_keys4() == [(1.0, 1.0), (8.0, 1.0), (13.0, 4.0), (20.0, 3.0)], _x_keys4()
    hs.reset()


# (what was copied in the Time Slider, options of Paste Keys at time 10) -> Translate X's keys, keys at 1, 10 and 25: the
# copied length spaces the copies and says how far Insert moves the later keys
COPIED_LENGTH = {
    ((1, 11), "Merge", 2): [(1.0, 1.0), (10.0, 1.0), (19.0, 2.0), (21.0, 1.0), (25.0, 3.0), (30.0, 2.0)],
    ((1, 10), "Merge", 2): [(1.0, 1.0), (10.0, 1.0), (19.0, 2.0), (20.0, 1.0), (25.0, 3.0), (29.0, 2.0)],
    ((1, 1), "Merge", 2): [(1.0, 1.0), (10.0, 1.0), (11.0, 1.0), (25.0, 3.0)],
    ((1, 11), "Insert", 1): [(1.0, 1.0), (10.0, 1.0), (19.0, 2.0), (36.0, 3.0)],
    ((1, 10), "Insert", 1): [(1.0, 1.0), (10.0, 1.0), (19.0, 2.0), (35.0, 3.0)],
    ((1, 1), "Insert", 1): [(1.0, 1.0), (10.0, 1.0), (26.0, 3.0)],
}


def test_paste_keys_options_use_the_length_of_a_copied_time_slider_range():
    bad = []
    for (copied, method, copies), want in COPIED_LENGTH.items():
        _scene(clip=False)
        node = hs.nodes()[0]
        cmds.cutKey(node.name, at="tx", t=20, cl=True)
        cmds.setKeyframe(node.name, at="tx", t=25, v=3)
        bpy.context.scene.frame_set(1)
        _slider("COPY", copied if copied[0] != copied[1] else None)()       # one frame: no range, at the current time
        bpy.context.scene.frame_set(10)
        _options("opt_paste_keys", time_range="Current", method=method, copies=copies)()
        if _x_keys4() != want:
            bad.append((copied, method, copies, _x_keys4()))
    hs.reset()
    assert not bad, bad


# --- Paste Keys Options with Replace: which keys go ---------------------------------------------------------------------------

def _at_1(run):
    """``run`` at time 1, then back to time 10."""
    def entry():
        bpy.context.scene.frame_set(1)
        run()
        bpy.context.scene.frame_set(10)
    return entry


def _then(*runs):
    def entry():
        for run in runs:
            run()
    return entry


COPIED = (1.0, 9.0, 10.0)           # Translate X's keys in 1 to 10; it has keys at 1 and at every frame from 9 to 24
# what fills the clipboard -> the keys gone after Paste Keys at time 10 with Replace, but for those a pasted key took the
# place of. A range picked in the Time Slider ends where its last frame does: the key on the frame after it stays
SLIDER_COPIES = {
    "Time Slider Copy, one frame": (_at_1(_slider("COPY")), []),
    "Time Slider Cut, one frame": (_at_1(_slider("CUT")), []),
    "Time Slider Copy, 1 to 5": (_slider("COPY", (1, 5)), [11, 12, 13, 14]),
    "Time Slider Cut, 1 to 5": (_slider("CUT", (1, 5)), [11, 12, 13, 14]),
    "Time Slider Copy, 1 to 10": (_slider("COPY", (1, 10)), [11, 12, 13, 14, 15, 16, 17]),
    "Time Slider Cut, 1 to 10": (_slider("CUT", (1, 10)), [11, 12, 13, 14, 15, 16, 17]),
    "Keyframe marking menu Copy, 1 to 10": (_marking("COPY", (1, 10)), [11, 12, 13, 14, 15, 16, 17]),
    "Keyframe marking menu Cut, 1 to 10": (_marking("CUT", (1, 10)), [11, 12, 13, 14, 15, 16, 17]),
    "Copy Keys Options, then Time Slider Copy, 1 to 10":
        (_then(_options("opt_copy_keys", 1, 5), _slider("COPY", (1, 10))), [11, 12, 13, 14, 15, 16, 17]),
}
# every other copy has its last time in it, also one made after a copy in the Time Slider: a key at 10 + the length goes
OTHER_COPIES = {
    "Copy Keys Options, 1 to 1": (_options("opt_copy_keys", 1, 1), []),
    "Copy Keys Options, 1 to 5": (_options("opt_copy_keys", 1, 5), [11, 12, 13, 14]),
    "Cut Keys Options, 1 to 5": (_options("opt_cut_keys", 1, 5), [11, 12, 13, 14]),
    "cutKey -t 1:5": (lambda: cmds.cutKey(t="1:5"), [11, 12, 13, 14]),
    "Graph Editor Copy": (_editor("COPY", 'FCURVES', COPIED), [11, 12, 13, 14, 15, 16, 17]),
    "Dope Sheet Copy": (_editor("COPY", 'DOPESHEET', COPIED), [11, 12, 13, 14, 15, 16, 17]),
    "Channel Box Copy Selected": (_rows("cb_clipboard", action="COPY"), [11, 12, 13, 14, 15, 16, 17]),
    "Time Slider Copy, then Copy Keys Options, 1 to 5":
        (_then(_slider("COPY", (1, 10)), _options("opt_copy_keys", 1, 5)), [11, 12, 13, 14]),
    "Time Slider Copy, then cutKey -t 1:5":
        (_then(_slider("COPY", (1, 10)), lambda: cmds.cutKey(t="1:5")), [11, 12, 13, 14]),
}
AT_10 = {"Current": {"time_range": "Current"}, "Start": {"time_range": "Start", "start": 10.0}}


def _dense(fill):
    """Translate X keyed at 1 and at every frame from 9 to 24, then ``fill``."""
    _scene(clip=False)
    node = hs.nodes()[0]
    cmds.cutKey(node.name, at="tx", cl=True)
    for t in (1, *range(9, 25)):
        cmds.setKeyframe(node.name, at="tx", t=t, v=t)
    bpy.context.scene.frame_set(10)
    fill()


def _gone(fill, **props):
    """The times of the keys that are no longer there after ``fill`` and Paste Keys with Replace."""
    _dense(fill)
    before = [t for t, _v in _x_keys()]
    _options("opt_paste_keys", method="Replace", **props)()
    after = [t for t, _v in _x_keys()]
    return [t for t in before if t not in after]


def test_replace_leaves_the_key_on_the_frame_after_a_copied_time_slider_range():
    bad = [(name, where, got) for name, (fill, want) in {**SLIDER_COPIES, **OTHER_COPIES}.items()
           for where, props in AT_10.items() if (got := _gone(fill, **props)) != want]
    hs.reset()
    assert not bad, bad


# (Time Slider range copied, or None: frame 1; options of Paste Keys at time 10 with Replace) -> the keys gone
REPLACE_OPTIONS = [
    (None, {"copies": 2}, []),
    ((1, 5), {"copies": 2}, [11, 12, 13, 14, 16, 17, 18, 19]),
    (None, {"time_offset": 3.0}, [10, 11, 12]),
    ((1, 5), {"time_offset": 3.0}, [10, 11, 12, 14, 15, 16, 17]),
    ((1, 10), {"time_offset": 3.0}, [10, 11, 12, 14, 15, 16, 17, 18, 19, 20]),
    ((1, 10), {"time_range": "Clipboard"}, []),
    ((1, 5), {"time_range": "Start/End", "start": 10.0, "end": 14.0}, [11, 12, 13, 14]),
    ((1, 5), {"replace_region": "Entire curve"}, [1, 9, *range(11, 25)]),
]


def test_replace_with_copies_an_offset_and_the_other_regions():
    """The region is as long as all the copies with their offsets, and ends before the key after it. The Start/End
    fields' range has its End in it, whatever was copied."""
    bad = []
    for copied, props, want in REPLACE_OPTIONS:
        fill = _slider("COPY", copied) if copied else _at_1(_slider("COPY"))
        got = _gone(fill, **{"time_range": "Current", **props})
        if got != want:
            bad.append((copied, props, got))
    hs.reset()
    assert not bad, bad


def test_only_a_time_slider_range_runs_up_to_its_end():
    """What the clipboard says of its range, after a Time Slider copy and after everything that fills or empties it
    next."""
    clip = hs.key_scope._CLIPBOARD
    slider = _slider("COPY", (1, 10))
    bad = []
    for name, (fill, _want) in SLIDER_COPIES.items():
        _dense(fill)
        if clip["up_to_end"] is not True:
            bad.append(name)
    for name, (fill, _want) in OTHER_COPIES.items():
        _dense(_then(slider, fill))
        if clip["up_to_end"] is not False:
            bad.append(name)
    for name, empty in {"no key picked": lambda: hs.key_scope.copy_picked(bpy.context, []),
                        "no key in the scope": lambda: hs.key_scope.copy_scope(bpy.context, hs.key_scope.KeyScope())}.items():
        _dense(slider)
        for node in hs.nodes():
            cmds.cutKey(node.name, cl=True)
        empty()
        if clip["nodes"] or clip["up_to_end"] is not False:
            bad.append(name)
    hs.reset()
    assert not bad, bad


# --- a second object that plays the same action ------------------------------------------------------------------------------

SHARED_ENTRIES = {
    "Time Slider Delete": _slider("DELETE"), "Delete Keys Options, 10 to 10": _options("opt_delete_keys", 10, 10),
    "cutKey -t 10": lambda: cmds.cutKey(t=10), "Graph Editor Delete": _editor("DELETE", 'FCURVES'),
    "Dope Sheet Delete": _editor("DELETE", 'DOPESHEET'),
}


def test_an_object_not_selected_that_plays_the_same_action_keeps_its_value():
    """pCube1 and a cube that is not selected play one action; the second one's Translate Y is set to 6 with no key. The
    key at 10 of Translate X goes: the second cube's Translate Y still reads 6 and its Translate X the curve, from every
    entry (the kit's own rule)."""
    unit = hs.mod("operators.units").maya_unit()
    bad = []
    for name, run in SHARED_ENTRIES.items():
        for auto in (False, True):
            _scene()
            node = hs.nodes()[0]
            other = bpy.data.objects.new("pCube9", node.data)
            bpy.context.scene.collection.objects.link(other)
            data = other.animation_data_create()
            data.action = node.animation_data.action
            data.action_slot = node.animation_data.action_slot
            bpy.context.view_layer.update()
            other.location[1] = 6.0 * unit
            cb.set_value(node, "ty", 5.0 * unit)
            if auto:
                _auto_on()
            run()
            _redraw()
            _auto_looks()
            got = (_y(), round(other.location[1] / unit, 4), round(other.location[0] / unit, 4), _y_keys())
            bpy.context.scene.frame_set(11)
            bpy.context.scene.frame_set(10)
            got += (round(other.location[1] / unit, 4),)
            bpy.context.scene.allset_auto_key = False
            if got != ([KEPT], 6.0, 1.9211, [[1.0, 20.0]], ON_CURVE):
                bad.append((name, auto, got))
    hs.reset()
    assert not bad, bad


def test_the_lists_name_what_is_there():
    tables = {"ONE_FRAME": ONE_FRAME, "RANGE": RANGE, "ALL_KEYS": ALL_KEYS, "ALL_KEYABLE": ALL_KEYABLE,
              "PASTE_AT_10": PASTE_AT_10, "RANGE_PASTES": RANGE_PASTES, "CHANNEL_BOX": CHANNEL_BOX, "HARD": HARD}
    assert all(name in AUTO_ENTRIES for name in LOWER_LAYER)
    for table, rows in KIT_RULE.items():
        assert rows == "*" or set(rows) <= set(tables[table]), (table, rows)
    scenes = {make.__name__ for make in hs.SCENES}
    assert set(HARD) | set(HARD_NOT_USED) | {"plain", "nonkeyable"} == scenes
    assert not set(HARD) & set(HARD_NOT_USED)
