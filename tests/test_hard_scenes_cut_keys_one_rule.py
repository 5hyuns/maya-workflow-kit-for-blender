"""Cutting and deleting keys gives one result from every entry in the hard scenes, like Maya: Key > Delete Keys and
Cut Keys, Edit > Keys > Delete Keys, the Time Slider's Delete and Cut, the Channel Box's Delete Selected and Cut
Selected and the script command cutKey remove the same keys of the same curves and leave the keys next to them with
the same tangents and the attributes with the same values. A locked channel keeps its keys from every entry; a node
in animation layers loses the selected layer's keys."""

import bpy

import hard_scenes as hs

cmds, cb = hs.cmds, hs.cb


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
    "nonkeyable": (0, 9),               # a nonkeyable or hidden channel's keys go like the others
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
    """The curves that keep their key at 10: a locked Translate X; BaseAnimation's while a layer is selected."""
    return (scene == "locked" and curve.endswith("location[0]")) or (scene == "layer" and curve.startswith("pCube1Action"))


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
