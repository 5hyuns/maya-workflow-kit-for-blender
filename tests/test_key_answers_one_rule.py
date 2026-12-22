"""Maya's result for a key or playback command, the same from every entry: Snap Keys (a half goes away from zero; keys
that would land on one time all stay where they are, with a warning), Scale Keys Start/End (times only, the value
fields greyed), Mute Channel in the Graph Editor / Dope Sheet (the curves of the selected keys, else the selected
channels), one-frame playback ranges (Set Range to and bookmarks play n to n + 1), the Graph Editor Stats value field
and the script keyframe -edit (who may change a key's value), Set Key / Set Breakdown Key with a current character set,
and the script file -save on an untitled scene."""

import os
import tempfile
from importlib import import_module

import bpy

import kit
from test_keys_one_rule import Editor


def _mod(name):
    return import_module(kit.MODULE + "." + name)


cmds = _mod("command_line.cmds_shim")
cb = _mod("ui.channel_box")
dag = _mod("operators.dag")
ow = _mod("operators.option_windows")
key_scope = _mod("operators.key_scope")
bookmarks = _mod("operators.bookmarks")
mouse = _mod("ui.time_slider_mouse")
notices = _mod("ui.notices")
icon_row = _mod("ui.editor_icon_row")
layers = _mod("operators.anim_layers")
chars = _mod("operators.character_sets")


def _clean():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    sc = bpy.context.scene
    sc.allset_auto_key = False
    bpy.context.window_manager.allset_time_range_on = False
    for ks in list(sc.keying_sets):
        chars.remove_character(sc, ks)
    for m in list(sc.timeline_markers):
        sc.timeline_markers.remove(m)


def _cube(name):
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.active_object
    ob.name = name
    return ob


def _keyed(keys, index=0, name="pCube1"):
    """``name`` with keys [(time, value)] on location[index], every key selected, picked."""
    ob = bpy.data.objects.get(name) or _cube(name)
    for t, v in keys:
        ob.location[index] = v
        ob.keyframe_insert("location", index=index, frame=t)
    dag.set_picked(bpy.context, [ob])
    bpy.context.view_layer.objects.active = ob
    cb.set_selected_channels([])
    for f in kit.fcurves(ob):
        for kp in f.keyframe_points:
            kp.select_control_point = True
    bpy.context.scene.frame_set(1)
    return ob


def _fc(ob, index=0):
    return next(fc for fc in kit.fcurves(ob) if fc.data_path == "location" and fc.array_index == index)


def _times(ob, index=0):
    return [round(kp.co.x, 3) for kp in _fc(ob, index).keyframe_points]


def _values(ob, index=0):
    return [round(kp.co.y, 3) for kp in _fc(ob, index).keyframe_points]


def _ok(res):
    assert res & {'FINISHED'}, res


def _menu(path):
    return lambda: _ok(bpy.ops.allset.menu_item(item=path))


def _in(ui_type, run):
    def entry():
        with Editor(ui_type):
            run()
    return entry


def _window(path, **values):
    def run():
        res = ow.run(ow.find_path(path), bpy.context, values)
        assert not isinstance(res, str), res
    return run


def _results(make, entries, read):
    out = {}
    for name, run in entries.items():
        _clean()
        ob = make()
        run()
        out[name] = read(ob)
    first = next(iter(out.values()))
    bad = {k: v for k, v in out.items() if v != first}
    assert not bad, (first, bad)
    return first


# --- Snap Keys ----------------------------------------------------------------------------------------------------

def _snap_entries():
    return {
        "Key > Snap Keys": _menu("Key/Snap Keys"),
        "Snap Keys Options Apply": _window("Key/Snap Keys"),
        "Time Slider Snap": lambda: (mouse.set_range(bpy.context.window_manager, -5, 20),
                                     _ok(bpy.ops.allset.time_keys(action='SNAP'))),
        "Graph Editor Edit > Snap": _in('FCURVES', _menu("Graph Editor/Edit/Snap")),
        "Dope Sheet Edit > Snap": _in('DOPESHEET', _menu("Dope Sheet/Edit/Snap")),
    }


def test_snap_keys_halves_go_away_from_zero():
    got = _results(lambda: _keyed(((-0.5, 0.0), (2.5, 1.0), (10.5, 2.0))), _snap_entries(), _times)
    assert got == [-1.0, 3.0, 11.0], got


def test_snap_keys_that_would_meet_stay_where_they_are():
    shown = []
    real = notices.show
    notices.show = shown.append
    try:
        got = _results(lambda: _keyed(((9.4, 0.0), (9.6, 1.0), (10.4, 2.0))), _snap_entries(), _times)
    finally:
        notices.show = real
    assert got == [9.0, 9.6, 10.4], got           # only 9.4 moves; nothing merges
    assert shown and all(t == key_scope.SNAP_SKIPPED for t in shown), shown
    assert len(shown) == len(_snap_entries()), shown         # one warning per command
    assert key_scope.take_snap_skips() == 0


# --- Scale Keys ---------------------------------------------------------------------------------------------------

def _scale_scene():
    return _keyed(((1, 2.0), (10, 4.0), (20, 6.0)))


def _scale_entries(**values):
    return {
        "Scale Keys Options Apply": _window("Key/Scale Keys", **values),
        "Graph Editor Scale Options Apply": _in('FCURVES', _window("Graph Editor/Edit/Scale", **values)),
        "Dope Sheet Scale Options Apply": _in('DOPESHEET', _window("Dope Sheet/Edit/Scale", **values)),
    }


def test_scale_keys_start_end_keeps_the_values():
    got = _results(_scale_scene, _scale_entries(method="Start/End", new_start=1.0, new_end=40.0, value_scale=2.0),
                   lambda ob: (_times(ob), _values(ob)))
    assert got == ([1.0, 19.474, 40.0], [2.0, 4.0, 6.0]), got
    got = _results(_scale_scene, _scale_entries(time_scale=2.0, time_pivot=1.0, value_scale=2.0, value_pivot=0.0),
                   lambda ob: (_times(ob), _values(ob)))
    assert got == ([1.0, 19.0, 39.0], [4.0, 8.0, 12.0]), got
    window = ow.find_path("Key/Scale Keys")
    values = {**window.defaults(), "method": "Start/End"}
    assert not window.enabled(values, "value_scale") and not window.enabled(values, "value_pivot")
    assert window.enabled(values, "new_end")
    assert window.enabled({**values, "method": "Scale/Pivot"}, "value_scale")


# --- Mute Channel -------------------------------------------------------------------------------------------------

def _two_channels():
    ob = _keyed(((1, 0.0), (10, 5.0)), 0)
    _keyed(((1, 0.0), (10, 5.0)), 1)
    for fc in kit.fcurves(ob):
        fc.select = False
        for kp in fc.keyframe_points:
            kp.select_control_point = False
    return ob


def _mute_entries():
    return {
        "Graph Editor Curves > Mute Channel": _in('FCURVES', _menu("Graph Editor/Curves/Mute Channel")),
        "Dope Sheet Channels > Mute Channel": _in('DOPESHEET', _menu("Dope Sheet/Channels/Mute Channel")),
    }


def _muted(ob):
    return sorted(fc.array_index for fc in kit.fcurves(ob) if fc.mute)


def test_mute_channel_takes_the_curves_of_the_selected_keys():
    def tx_highlighted_ty_key_selected():
        ob = _two_channels()
        _fc(ob, 0).select = True
        _fc(ob, 1).keyframe_points[1].select_control_point = True
        return ob

    def tx_highlighted():
        ob = _two_channels()
        _fc(ob, 0).select = True
        return ob
    assert _results(tx_highlighted_ty_key_selected, _mute_entries(), _muted) == [1]
    assert _results(tx_highlighted, _mute_entries(), _muted) == [0]
    _clean()
    _two_channels()
    with Editor('FCURVES'):
        assert bpy.ops.allset.mute_channel(mute=True) == {'CANCELLED'}       # nothing found


# --- one-frame playback ranges ------------------------------------------------------------------------------------

def _range_after(run):
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, 200
    sc.use_preview_range = True
    sc.frame_preview_start, sc.frame_preview_end = 20, 60
    run()
    return sc.frame_preview_start, sc.frame_preview_end


def test_one_frame_ranges_play_n_to_n_plus_one():
    _clean()
    _keyed(((10, 1.0),))
    assert _range_after(_menu("Playback/Set Range to/Min/Max")) == (10, 11)
    assert _range_after(lambda: _ok(bpy.ops.allset.time_set_range(mode='MIN_MAX'))) == (10, 11)

    def selected():
        mouse.set_range(bpy.context.window_manager, 11, 11)
        _ok(bpy.ops.allset.time_set_range(mode='SELECTED'))
    assert _range_after(selected) == (11, 12)
    bpy.context.window_manager.allset_time_range_on = False

    def bookmark():
        bpy.context.scene.frame_current = 50
        m = bookmarks.create(bpy.context)
        assert bookmarks.bookmark_range(bpy.context.scene, m) == (50, 50)
        bookmarks.frame(bpy.context.scene, m)
    assert _range_after(bookmark) == (50, 51)
    _clean()


# --- who may change a key's value ---------------------------------------------------------------------------------

def _value_scene(lock):
    ob = _keyed(((1, 0.0), (10, 10.0)))
    for kp in _fc(ob).keyframe_points:
        kp.select_control_point = kp.co.x == 10
    if lock == "channel box":
        cb.set_locked(ob, "tx", True)
    elif lock == "layer":
        sc = bpy.context.scene
        bpy.ops.allset.anim_layer_create(from_selected=True)
        sc.allset_anim_layer_index = 0
        sc.allset_anim_layers[layers.BASE].lock = True
        layers.sync(sc)
    return ob


def _value_at_10(ob):
    return next(round(kp.co.y, 3) for kp in _fc(ob).keyframe_points if kp.co.x == 10)


def _stats_field(ob):
    with Editor('FCURVES'):
        icon_row._stats_set("value")(bpy.context.scene, "5")


def _script(ob):
    return cmds.keyframe("pCube1.tx", e=True, t=(10, 10), vc=5)


def _layers_off():
    sc = bpy.context.scene
    while len(sc.allset_anim_layers) > 0 and bpy.ops.allset.anim_layer_delete.poll():
        if bpy.ops.allset.anim_layer_delete() != {'FINISHED'}:
            break


def test_stats_value_field_and_script_keyframe_locks():
    # lock -> (Stats value field changes it, the script keyframe -e -vc on pCube1.tx changes it)
    want = {None: (True, True), "channel box": (True, False), "layer": (False, True)}
    for lock, (stats, script) in want.items():
        for entry, changes in ((_stats_field, stats), (_script, script)):
            _layers_off()
            _clean()
            ob = _value_scene(lock)
            res = entry(ob)
            got = _value_at_10(ob) == 5.0
            assert got == changes, (lock, entry.__name__, _value_at_10(ob))
            if entry is _script:
                assert bool(res) == changes, (lock, res)
    _layers_off()


# --- Set Key / Set Breakdown Key with a current character set -----------------------------------------------------

def _character_scene():
    a = _cube("pCube1")
    b = _cube("pCube2")
    dag.set_picked(bpy.context, [a])
    bpy.context.view_layer.objects.active = a
    cb.set_selected_channels(["tx"])
    _ok(bpy.ops.allset.character_create(attributes='CHANNEL_BOX'))
    assert chars.current(bpy.context.scene) is not None
    cb.set_selected_channels([])
    dag.set_picked(bpy.context, [b])
    bpy.context.view_layer.objects.active = b
    bpy.context.scene.frame_set(1)
    return a, b


def _keys_of(obs):
    out = {}
    for ob in obs:
        out[ob.name] = sorted((fc.data_path, fc.array_index, kp.type) for fc in kit.fcurves(ob) or ()
                              for kp in fc.keyframe_points)
    return out


def test_character_set_keys_from_set_key_and_set_breakdown():
    def s_key():
        km = kit.maya_kc().keymaps["Object Mode"]
        k = next(k for k in km.keymap_items if k.active and k.type == 'S' and k.value == 'PRESS' and not k.any
                 and not (k.shift or k.ctrl or k.alt or k.oskey))
        assert k.idname == "allset.set_key", k.idname
        _ok(bpy.ops.allset.set_key('EXEC_DEFAULT'))
    for name, run, ktype in (("Key > Set Breakdown Key", _menu("Key/Set Breakdown Key"), 'BREAKDOWN'),
                             ("Key > Set Key", _menu("Key/Set Key"), 'KEYFRAME'),
                             ("S", s_key, 'KEYFRAME')):
        _clean()
        a, b = _character_scene()
        run()
        got = _keys_of((a, b))
        assert got == {"pCube1": [("location", 0, ktype)], "pCube2": []}, (name, got)
    _clean()
    a, b = _character_scene()
    n = cmds.setKeyframe(breakdown=True)                 # the bare script command keys the selection
    got = _keys_of((a, b))
    assert n == 10 and got["pCube1"] == [] and len(got["pCube2"]) == 10, (n, got)
    assert {k[2] for k in got["pCube2"]} == {'BREAKDOWN'}, got
    _clean()


# --- the script file -save ----------------------------------------------------------------------------------------

def test_script_save_on_an_untitled_scene_errors_and_writes_nothing():
    assert not bpy.data.filepath
    folder = tempfile.mkdtemp(prefix="allset_save_")
    cwd = os.getcwd()
    os.chdir(folder)
    try:
        try:
            cmds.file(save=True)
        except RuntimeError as ex:
            assert "must be given a name" in str(ex) and "file -rename" in str(ex), ex
        else:
            raise AssertionError("file -save on an untitled scene did not fail")
        assert os.listdir(folder) == [], os.listdir(folder)
        assert not bpy.data.filepath
        # Incremental save is File > Save Scene's: the script command writes only the named file
        ow.store("save_scene", {**ow.current("save_scene"), "incremental": True})
        target = os.path.join(folder, "scene1.blend")
        cmds.file(rename=target)
        cmds.file(save=True)
        cmds.file(save=True)
        made = [f for f in os.listdir(folder) if not f.endswith(".blend1")]     # Blender's backup copy aside
        assert made == ["scene1.blend"], os.listdir(folder)
    finally:
        ow.store("save_scene", None)
        os.chdir(cwd)
