"""Key > Set Key on Animated, Key > Hold Current Keys and Key > Delete Keys give one result from every entry, like
Maya: the menu item, the shelf button, the option box and the script command. A channel locked in the Channel Box
gets no key and keeps its keys; a channel with no animation gets none; the keys next to a new or removed key take
the same tangents whichever entry ran."""

from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
option_windows = import_module(kit.MODULE + ".operators.option_windows")
shelf_data = import_module(kit.MODULE + ".ui.shelf_data")
shelf_store = import_module(kit.MODULE + ".ui.shelf_store")
layers = import_module(kit.MODULE + ".operators.anim_layers")

FRAME = 5


# --- scene ---------------------------------------------------------------------------------------------------------

def _clean():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    sc = bpy.context.scene
    sc.allset_anim_layers.clear()
    sc.allset_anim_layer_index = 0
    sc.allset_auto_key = False
    bpy.context.window_manager.allset_time_range_on = False
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    cb.set_selected_channels([])
    option_windows.store("delete_keys", None)
    sc.frame_set(1)


def _scene():
    """pCube1 picked: Translate X and Translate Y keyed 0 / 10 / 0 at frames 1 / 10 / 20, Translate Y locked in the
    Channel Box, nothing else animated; the current time 5, Translate X moved off its curve (a value not keyed yet)."""
    _clean()
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.active_object
    ob.name = "pCube1"
    for at in ("tx", "ty"):
        for f, v in ((1, 0.0), (10, 10.0), (20, 0.0)):
            cmds.setKeyframe("pCube1", at=at, t=f, v=v)
    cb.set_locked(ob, "ty", True)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.context.scene.frame_set(FRAME)
    return ob


def _state(ob):
    """Every curve of the node: its keys with value, handles and tangent types (rounded)."""
    out = []
    for fc in sorted(kit.fcurves(ob), key=lambda c: (c.data_path, c.array_index)):
        keys = tuple((round(kp.co.x, 3), round(kp.co.y, 4), round(kp.handle_left.x, 3), round(kp.handle_left.y, 4),
                      round(kp.handle_right.x, 3), round(kp.handle_right.y, 4), kp.interpolation,
                      kp.handle_left_type, kp.handle_right_type) for kp in fc.keyframe_points)
        out.append((fc.data_path, fc.array_index, keys))
    return out


def _curve(ob, path, index):
    return next(fc for fc in kit.fcurves(ob) if fc.data_path == path and fc.array_index == index)


def _frames(ob, path, index):
    return [round(kp.co.x, 3) for kp in _curve(ob, path, index).keyframe_points]


# --- entries -------------------------------------------------------------------------------------------------------

def _view3d():
    win = bpy.context.window_manager.windows[0]
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return bpy.context.temp_override(window=win, area=area, region=region)


def _menu(path):
    def run():
        with _view3d():
            res = bpy.ops.allset.menu_item(item=path)
        assert res == {'FINISHED'}, (path, res)
    return run


def _shelf(label):
    def run():
        shelf, index = next((tab[0], i) for tab in shelf_data.SHELVES
                            for i, lab, _a, _icon in shelf_store.all_buttons(tab[0]) if lab == label)
        res = bpy.ops.allset.shelf_button(shelf=shelf, index=index)
        assert res == {'FINISHED'}, (label, res)
    return run


def _results(setup, entries):
    """{entry name: the node's curves after it ran on a fresh scene}."""
    out = {}
    for name, entry in entries.items():
        ob = setup()
        entry()
        out[name] = _state(ob)
    return out


def _same(results):
    first_name, first = next(iter(results.items()))
    bad = [name for name, got in results.items() if got != first]
    assert not bad, ("differs from " + first_name, bad, first, [results[n] for n in bad])
    return first


# --- Set Key on Animated -------------------------------------------------------------------------------------------

SET_KEY_ON_ANIMATED = {
    "Key > Set Key on Animated": _menu("Key/Set Key on Animated"),
    "shelf Set Key on Animated": _shelf("Set Key on Animated"),
    "script setKeyframe -animated": lambda: cmds.setKeyframe(animated=True),
}


def _moved_scene():
    ob = _scene()
    ob.location.x = 3.0             # moved, not keyed: Set Key takes the value the channel has
    return ob


def test_set_key_on_animated_keys_animated_unlocked_channels_only():
    got = _same(_results(_moved_scene, SET_KEY_ON_ANIMATED))
    ob = _moved_scene()
    cmds.setKeyframe("pCube1", at="tx")         # Set Key on the one channel it should key
    assert got == _state(ob), "Set Key on Animated = Set Key on the animated channels"
    curves = {(p, i): keys for p, i, keys in got}
    assert set(curves) == {("location", 0), ("location", 1)}, ("no new curve on a channel without animation", curves)
    assert [k[0] for k in curves[("location", 0)]] == [1, FRAME, 10, 20]
    assert [k[0] for k in curves[("location", 1)]] == [1, 10, 20], "a locked channel gets no key"


def test_set_key_on_animated_with_nothing_animated_keys_nothing():
    _clean()
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.active_object
    for name, entry in (("menu", _menu("Key/Set Key on Animated")), ("shelf", _shelf("Set Key on Animated"))):
        try:
            entry()
        except AssertionError:
            pass                    # CANCELLED: nothing to key, nothing printed
        assert not kit.fcurves(ob), (name, _state(ob))
    assert cmds.setKeyframe(animated=True) == 0


def _layer_scene():
    ob = _scene()
    bpy.ops.allset.anim_layer_create(from_selected=True)
    sc = bpy.context.scene
    sc.allset_anim_layer_index = [e.name for e in sc.allset_anim_layers].index("AnimLayer1")
    layers.sync(sc)
    bpy.context.scene.frame_set(FRAME)
    return ob


def _layer_state(_ob):
    return [(a.name, _state_of_action(a)) for a in sorted(bpy.data.actions, key=lambda a: a.name)]


def _state_of_action(action):
    from bl_ext.user_default.allset import compat
    return sorted((fc.data_path, fc.array_index, tuple(round(kp.co.x, 3) for kp in fc.keyframe_points))
                  for fc in compat.action_fcurves(action))


def test_set_key_on_animated_keys_animation_layers_like_set_key():
    want_ob = _layer_scene()
    cmds.setKeyframe("pCube1", at="tx")
    want = _layer_state(want_ob)
    for name, entry in SET_KEY_ON_ANIMATED.items():
        ob = _layer_scene()
        entry()
        got = _layer_state(ob)
        assert got == want, (name, got, want)


# --- Hold Current Keys ---------------------------------------------------------------------------------------------

def test_hold_current_keys_inserts_on_animated_unlocked_channels():
    ob = _moved_scene()
    before = _curve(ob, "location", 0)
    shape = [before.evaluate(f) for f in (3, 5, 7, 14)]
    _menu("Key/Hold Current Keys")()
    assert _frames(ob, "location", 0) == [1, FRAME, 10, 20], "a key on the animated channel"
    assert _frames(ob, "location", 1) == [1, 10, 20], "a locked channel gets no key"
    assert {(fc.data_path, fc.array_index) for fc in kit.fcurves(ob)} == {("location", 0), ("location", 1)}
    after = _curve(ob, "location", 0)
    assert all(abs(a - b) < 1e-4 for a, b in zip(shape, [after.evaluate(f) for f in (3, 5, 7, 14)])), \
        "the key is inserted on the curve: its shape stays"
    # the same key as Key > Insert Key puts on that curve
    got = [k for p, i, k in _state(ob) if (p, i) == ("location", 0)]
    ob = _moved_scene()
    _menu("Key/Insert Key")()
    assert got == [k for p, i, k in _state(ob) if (p, i) == ("location", 0)]


# --- Delete Keys ---------------------------------------------------------------------------------------------------

DELETE_KEYS = {
    "Key > Delete Keys": _menu("Key/Delete Keys"),
    "Edit > Keys > Delete Keys": _menu("Edit/Keys/Delete Keys"),
    "Delete Keys Options button": lambda: bpy.ops.allset.opt_delete_keys('EXEC_DEFAULT'),
    "script cutKey -clear": lambda: cmds.cutKey(clear=True),
}


def test_delete_keys_keeps_locked_channels():
    got = _same(_results(_scene, DELETE_KEYS))
    curves = {(p, i): keys for p, i, keys in got}
    assert ("location", 0) not in curves, ("every key of the channel goes", curves)
    assert [k[0] for k in curves[("location", 1)]] == [1, 10, 20], "a locked channel keeps its keys"


def _saved_one_frame():
    ob = _scene()
    option_windows.store("delete_keys", {**option_windows.current("delete_keys"),
                                         "time_range": "Start/End", "start": 10.0, "end": 10.0})
    return ob


def test_delete_keys_click_runs_the_saved_options():
    entries = {
        "Key > Delete Keys": _menu("Key/Delete Keys"),
        "Edit > Keys > Delete Keys": _menu("Edit/Keys/Delete Keys"),
        "Delete Keys Options button": lambda: bpy.ops.allset.opt_delete_keys(
            'EXEC_DEFAULT', time_range="Start/End", start=10.0, end=10.0),
        "script cutKey -time 10 -clear": lambda: cmds.cutKey(t=(10, 10), clear=True),
    }
    got = _same(_results(_saved_one_frame, entries))
    option_windows.store("delete_keys", None)
    curves = {(p, i): keys for p, i, keys in got}
    assert [k[0] for k in curves[("location", 0)]] == [1, 20], curves
    assert [k[0] for k in curves[("location", 1)]] == [1, 10, 20], "a locked channel keeps its keys"
