"""Delete, Cut, Copy, Scale and Snap Keys with Channels From Channel Box take the keys of the rows picked there and of
nothing else: a node without a curve on a picked row, a picked row without keys and no picked row at all give no keys.
With no row picked the command says "No channels selected in Channel Box." and changes nothing, the animation clipboard
included. The option window's button and the menu item with the options saved do the same."""

from importlib import import_module

import bpy

import hard_scenes as hs
import kit

ow = import_module(kit.MODULE + ".operators.option_windows")
scope = import_module(kit.MODULE + ".operators.key_scope")
cb = hs.cb
compat = import_module(kit.MODULE + ".compat")

SAID = "No channels selected in Channel Box."
# command -> (option window, menu items, the options that change a key at 10.4)
COMMANDS = {
    "Delete": ("delete_keys", ("Key/Delete Keys", "Edit/Keys/Delete Keys"), {}),
    "Cut": ("cut_keys", ("Key/Cut Keys", "Edit/Keys/Cut Keys"), {}),
    "Copy": ("copy_keys", ("Key/Copy Keys", "Edit/Keys/Copy Keys"), {}),
    "Scale": ("scale_keys", (), {"time_scale": 2.0}),
    "Snap": ("snap_keys", ("Key/Snap Keys", "Edit/Keys/Snap Keys"), {}),
}


def _key(node, *keys):
    for frame in (1, 10):
        bpy.context.scene.frame_set(frame)
        for key in keys:
            assert cb.keyframe(node, key), (node.name, key)


def _two_cubes():
    """a with keys on Translate X and Y, b on Translate Y only."""
    a, b = hs.cube("a"), hs.cube("b")
    _key(a, "tx", "ty")
    _key(b, "ty")
    hs.pick(b, a)


def _weight():
    a = hs.cube("a")
    a.shape_key_add(name="Basis")
    a.shape_key_add(name="smile")
    a.shape_key_add(name="blink")
    hs.pick(a)
    _key(a, "tx", "bw:smile", "bw:blink")


def _camera():
    data = bpy.data.cameras.new("c")
    ob = bpy.data.objects.new("c", data)
    bpy.context.scene.collection.objects.link(ob)
    hs.pick(ob)
    _key(ob, "tx", LENS)


def _bevel():
    a = hs.cube("a")
    a.modifiers.new("Bevel", 'BEVEL')
    a.modifiers.new("Solid", 'SOLIDIFY')
    hs.pick(a)
    _key(a, "tx", "in:BEVEL:0:width", "in:SOLIDIFY:0:thickness")


def _creation():
    bpy.ops.allset.menu_item(item="Create/Polygon Primitives/Cube")
    a = bpy.context.object
    a.name = "a"
    _key(a, "tx", WIDTH)


def _two_inputs():
    """a and b with the same modifier and creation node, keyed on both."""
    for name in "ab":
        bpy.ops.allset.menu_item(item="Create/Polygon Primitives/Cube")
        ob = bpy.context.object
        ob.name = name
        ob.modifiers.new("Bevel", 'BEVEL')
        _key(ob, "tx", WIDTH, BEVEL)
    hs.pick(bpy.data.objects["b"], bpy.data.objects["a"])


def _joint():
    arm = hs.chain()
    hs.pick_joint(arm, "joint2")
    _key(cb.targets(bpy.context)[0], "tx", "sx", "sy")


LENS = cb.SHAPE_PREFIX + "lens"
WIDTH = cb.HISTORY_PREFIX + "width"
BEVEL = "in:BEVEL:0:width"
# scene, rows picked -> (the scene, the curves whose keys the command takes)
ROWS = {
    ("two cubes", ""): (_two_cubes, set()),
    ("two cubes", "tx"): (_two_cubes, {"a location 0"}),
    ("two cubes", "tx,ty"): (_two_cubes, {"a location 0", "a location 1", "b location 1"}),
    ("two cubes", "sx"): (_two_cubes, set()),
    ("two cubes", LENS): (_two_cubes, set()),
    ("a weight", "bw:smile"): (_weight, {'shape key_blocks["smile"].value 0'}),
    ("a weight", "tx,bw:smile"): (_weight, {"a location 0", 'shape key_blocks["smile"].value 0'}),
    ("a camera", LENS): (_camera, {"data lens 0"}),
    ("an input", "in:BEVEL:0:width"): (_bevel, {'a modifiers["Bevel"].width 0'}),
    ("a creation node", WIDTH): (_creation, None),
    ("two inputs", BEVEL): (_two_inputs, {'a modifiers["Bevel"].width 0', 'b modifiers["Bevel"].width 0'}),
    ("two inputs", WIDTH): (_two_inputs, None),
    ("a joint", ""): (_joint, set()),
    ("a joint", "sx"): (_joint, None),
}
# what these rows give follows from the rule of the others
BY_THE_SAME_RULE = {("a weight", "bw:smile"), ("a weight", "tx,bw:smile"), ("a camera", LENS), ("a joint", ""),
                    ("a joint", "sx"), ("two cubes", LENS)}
# no picked row that a picked node has: the command says so
NOTHING_PICKED = {("two cubes", ""), ("two cubes", LENS), ("a joint", "")}


def _curves():
    out = {}
    for ob in bpy.data.objects:
        many = len(bpy.data.meshes) > 1 and ob.type == 'MESH'       # two meshes: named after their objects
        for name, idb in ((ob.name, ob), (f"{ob.name} data" if many else "data", ob.data),
                          ("shape", getattr(ob.data, "shape_keys", None))):
            for fc in compat.id_fcurves(idb) if idb is not None else ():
                out[f"{name} {fc.data_path} {fc.array_index}"] = fc
    return out


def _keys():
    return {name: tuple(round(kp.co.x, 3) for kp in fc.keyframe_points) for name, fc in _curves().items()}


def _build(row):
    hs.reset()
    ROWS[row][0]()
    for fc in _curves().values():           # a key between two frames, for Snap
        fc.keyframe_points[-1].co.x = 10.4
        fc.update()
    # an earlier copy, to see whether the command makes one of its own
    cb.set_selected_channels([])
    scope._CLIPBOARD["nodes"] = [{("node", "earlier", 0): []}]
    cb.set_selected_channels([k for k in row[1].split(",") if k])


def _clip():
    return [sorted(clip) for clip in scope._CLIPBOARD["nodes"]]


def _run(command, entry, row):
    """(the curves whose keys changed, the clipboard, what the command said)."""
    window, _items, options = COMMANDS[command]
    _build(row)
    values = {**ow._BY_KEY[window].defaults(), **options, "channels": "From Channel Box"}
    before = _keys()
    said = ""
    if entry == "button":
        said = ow.run(ow._BY_KEY[window], bpy.context, values)
        said = said if isinstance(said, str) else ""
        after = _keys()
        clip = _clip()
        _build(row)
        done = getattr(bpy.ops.allset, "opt_" + window)('EXEC_DEFAULT', True, channels="From Channel Box", **options)
        assert done == ({'CANCELLED'} if said else {'FINISHED'}), (command, row, done)      # cancelled: no undo step
        assert (_keys(), _clip()) == (after, clip), (command, row, "the button and the command it runs")
    else:
        ow.store(window, values)
        try:
            bpy.ops.allset.menu_item(item=entry)
        finally:
            ow.store(window, None)
    after = _keys()
    return {name for name in before if after.get(name) != before[name]}, _clip(), said


def _wanted(row):
    _make, want = ROWS[row]
    if want is not None:
        return want
    _build(row)
    mine = {fc.as_pointer() for node in cb.targets(bpy.context) for key in row[1].split(",")
            for fc in cb.channel_fcurves(node, key)}
    want = {name for name, fc in _curves().items() if fc.as_pointer() in mine}
    assert len(cb.targets(bpy.context)) <= len(want) < len(_curves()), (row, want)
    return want


def _each_entry():
    for command, (_window, items, _options) in COMMANDS.items():
        for entry in ("button", *items):
            yield command, entry


def test_only_the_picked_rows():
    bad = {}
    for row in ROWS:
        want = _wanted(row)
        for command, entry in _each_entry():
            changed, clip, said = _run(command, entry, row)
            if changed != (set() if command == "Copy" else want):
                bad[command, entry, row] = sorted(changed)
            copied = sum(len(c) for c in clip)
            nothing = row in NOTHING_PICKED
            kept = clip == [[("node", "earlier", 0)]]
            if kept != (nothing or command not in ("Copy", "Cut")) or (
                    not kept and copied != len(want)):
                bad[command, entry, row, "clipboard"] = clip
            if entry == "button" and said != (SAID if nothing else ""):
                bad[command, entry, row, "said"] = said
    assert not bad, "\n".join(f"{k}: {v}" for k, v in bad.items())


def test_the_rows_by_the_same_rule_are_named():
    assert BY_THE_SAME_RULE <= set(ROWS)


def test_nothing_picked_makes_no_undo_step():
    for command, entry in _each_entry():
        _build(("two cubes", "tx"))
        bpy.ops.ed.undo_push(message="scene")
        bpy.data.objects["b"].location.x = 7.0
        bpy.ops.ed.undo_push(message="moved")
        cb.set_selected_channels([])
        window, _items, options = COMMANDS[command]
        values = {**ow._BY_KEY[window].defaults(), **options, "channels": "From Channel Box"}
        if entry == "button":
            getattr(bpy.ops.allset, "opt_" + window)('EXEC_DEFAULT', True, channels="From Channel Box", **options)
        else:
            ow.store(window, values)
            try:
                bpy.ops.allset.menu_item('EXEC_DEFAULT', True, item=entry)
            finally:
                ow.store(window, None)
        bpy.ops.ed.undo()
        assert bpy.data.objects["b"].location.x != 7.0, (command, entry, "the undo took a step of its own")


def test_all_keyable_takes_no_picked_row_into_account():
    for picked in ([], ["tx"]):
        _build(("two cubes", ""))
        cb.set_selected_channels(picked)
        assert bpy.ops.allset.opt_delete_keys('EXEC_DEFAULT', True) == {'FINISHED'}
        assert not any(_keys().values()), (picked, _keys())


def test_undo_is_one_step_of_the_command():
    _build(("two cubes", "tx"))
    bpy.ops.ed.undo_push(message="scene")
    before = _keys()
    bpy.ops.allset.opt_delete_keys('EXEC_DEFAULT', True, channels="From Channel Box")
    assert _keys() != before
    bpy.ops.ed.undo()
    assert _keys() == before
