"""One result per Maya key / playback action whichever entry runs it: Snap Keys (a half frame rounds up, from the Key
menu, its option box, the Time Slider and the Graph Editor / Dope Sheet Edit menus), Scale Keys (the Graph Editor /
Dope Sheet Edit > Scale is the Scale Keys window), Convert to Key / Breakdown (a locked channel keeps its key types
from every entry), the playback range (a start typed past the end pushes the end, from the fields and the script
command alike) and the Time Slider's Set Range to > Enabled Clips / Play Every Frame, Free (the Playback menu items)."""

import types
from importlib import import_module

import bpy

import kit
from test_keys_one_rule import Editor

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
dag = import_module(kit.MODULE + ".operators.dag")
ow = import_module(kit.MODULE + ".operators.option_windows")
mouse = import_module(kit.MODULE + ".ui.time_slider_mouse")
rb = import_module(kit.MODULE + ".ui.range_bar")
bookmarks = import_module(kit.MODULE + ".operators.bookmarks")
menu_map = import_module(kit.MODULE + ".ui.menu_map")
tsm = import_module(kit.MODULE + ".ui.time_slider_menu")

TIMES = (1.0, 10.5, 14.4, 20.0)


def _scene():
    """pCube1 picked, Translate X keyed at TIMES (values 0, 5, 7, 2), every key selected; the current time 1."""
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    bpy.context.scene.allset_auto_key = False
    bpy.context.window_manager.allset_time_range_on = False
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.active_object
    ob.name = "pCube1"
    for t, v in zip(TIMES, (0.0, 5.0, 7.0, 2.0)):
        ob.location.x = v
        ob.keyframe_insert("location", index=0, frame=t)
    dag.set_picked(bpy.context, [ob])
    bpy.context.view_layer.objects.active = ob
    cb.set_selected_channels([])
    for kp in _fc(ob).keyframe_points:
        kp.select_control_point = True
    bpy.context.scene.frame_set(1)
    return ob


def _fc(ob):
    return next(fc for fc in kit.fcurves(ob) if fc.data_path == "location" and fc.array_index == 0)


def _keys(ob):
    return [(round(kp.co.x, 3), round(kp.co.y, 3), kp.type) for kp in _fc(ob).keyframe_points]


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


def _time_slider(action, a, b):
    def run():
        mouse.set_range(bpy.context.window_manager, a, b)
        _ok(bpy.ops.allset.time_keys(action=action))
    return run


def _results(entries, prepare=None):
    out = {}
    for name, run in entries.items():
        ob = _scene()
        if prepare is not None:
            prepare(ob)
        run()
        out[name] = _keys(ob)
    return out


def _same(results):
    first = next(iter(results.values()))
    bad = {k: v for k, v in results.items() if v != first}
    assert not bad, (first, bad)
    return first


def test_snap_keys_same_from_every_entry():
    got = _same(_results({
        "Key > Snap Keys": _menu("Key/Snap Keys"),
        "Edit > Keys > Snap Keys": _menu("Edit/Keys/Snap Keys"),
        "Snap Keys Options Apply": _window("Key/Snap Keys"),
        "Time Slider Snap over every key": _time_slider('SNAP', 1, 20),
        "Graph Editor Edit > Snap": _in('FCURVES', _menu("Graph Editor/Edit/Snap")),
        "Dope Sheet Edit > Snap": _in('DOPESHEET', _menu("Dope Sheet/Edit/Snap")),
        "Graph Editor Snap Options Apply": _in('FCURVES', _window("Graph Editor/Edit/Snap")),
    }))
    assert [k[0] for k in got] == [1.0, 11.0, 14.0, 20.0], got       # a half frame rounds up


def test_keys_snapped_onto_one_frame_same_from_every_entry():
    def close(ob):
        fc = _fc(ob)
        fc.keyframe_points.insert(9.6, 3.0)
        fc.keyframe_points.insert(10.4, 4.0)
        for kp in fc.keyframe_points:
            kp.select_control_point = True
    got = _same(_results({
        "Key > Snap Keys": _menu("Key/Snap Keys"),
        "Time Slider Snap over every key": _time_slider('SNAP', 1, 20),
        "Graph Editor Edit > Snap": _in('FCURVES', _menu("Graph Editor/Edit/Snap")),
        "Dope Sheet Edit > Snap": _in('DOPESHEET', _menu("Dope Sheet/Edit/Snap")),
    }, close))
    # both would land on 10: both stay where they are (nothing merges), whichever entry snapped
    assert [k[0] for k in got] == [1.0, 9.6, 10.4, 11.0, 14.0, 20.0], got


def test_scale_keys_edit_menu_is_the_scale_keys_window():
    for ed in ("Graph Editor", "Dope Sheet"):
        assert menu_map.spec(f"{ed}/Edit/Scale") == menu_map.spec("Key/Scale Keys"), ed
    got = _same(_results({
        "Scale Keys Options Apply": _window("Key/Scale Keys", time_scale=2.0, time_pivot=1.0),
        "Graph Editor Scale Options Apply": _in('FCURVES', _window("Graph Editor/Edit/Scale", time_scale=2.0,
                                                                   time_pivot=1.0)),
        "Dope Sheet Scale Options Apply": _in('DOPESHEET', _window("Dope Sheet/Edit/Scale", time_scale=2.0,
                                                                   time_pivot=1.0)),
    }))
    assert [k[0] for k in got] == [1.0, 20.0, 27.8, 39.0], got


def _convert_entries():
    return {
        "Time Slider Keys > Convert to Breakdown": _time_slider('TO_BREAKDOWN', 1, 20),
        "Graph Editor Keys > Convert to Breakdown": _in('FCURVES', _menu("Graph Editor/Keys/Convert to Breakdown")),
        "Dope Sheet Keys > Convert to Breakdown": _in('DOPESHEET', _menu("Dope Sheet/Keys/Convert to Breakdown")),
        "Shift+S Keys > Convert to Breakdown in the Graph Editor": _in('FCURVES', lambda: _ok(
            bpy.ops.allset.key_edit(action="TO_BREAKDOWN"))),
        "Shift+S Keys > Convert to Breakdown in the Dope Sheet": _in('DOPESHEET', lambda: _ok(
            bpy.ops.allset.key_edit(action="TO_BREAKDOWN"))),
    }


def test_convert_to_breakdown_same_from_every_entry():
    got = _same(_results(_convert_entries()))
    assert {k[2] for k in got} == {'BREAKDOWN'}, got


def test_convert_leaves_a_locked_channel():
    def lock(ob):
        _fc(ob).lock = True
    got = _same(_results(_convert_entries(), lock))
    assert {k[2] for k in got} == {'KEYFRAME'}, got


# --- playback range ----------------------------------------------------------------------------------------------

def _range_after(run):
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, 200
    sc.use_preview_range = True
    sc.frame_preview_start, sc.frame_preview_end = 20, 60
    run()
    return sc.use_preview_range, sc.frame_preview_start, sc.frame_preview_end


def test_playback_start_past_the_end_same_from_field_and_script():
    sc = bpy.context.scene
    a = _range_after(lambda: setattr(sc, "allset_playback_start", 90))
    b = _range_after(lambda: cmds.playbackOptions(min=90))
    assert a == b == (True, 90, 91), (a, b)
    a = _range_after(lambda: setattr(sc, "allset_playback_end", 10))
    b = _range_after(lambda: cmds.playbackOptions(max=10))
    assert a == b == (True, 9, 10), (a, b)


def test_set_range_entries_write_the_same_range():
    _scene()
    sc = bpy.context.scene
    got = {
        "Playback > Set Range to > Min/Max": _range_after(_menu("Playback/Set Range to/Min/Max")),
        "Time Slider Set Range to > Min/Max": _range_after(
            lambda: _ok(bpy.ops.allset.time_set_range(mode='MIN_MAX'))),
        "script playbackOptions": _range_after(lambda: cmds.playbackOptions(min=1, max=20)),
        "fields": _range_after(lambda: (setattr(sc, "allset_playback_start", 1),
                                        setattr(sc, "allset_playback_end", 20))),
    }
    _same(got)
    assert got["script playbackOptions"] == (True, 1, 20), got

    def bookmark():
        m = bookmarks.create(bpy.context, start=150, end=180)     # past the old end
        bookmarks.frame(sc, m)
    assert _range_after(bookmark) == (True, 150, 180)
    for m in list(sc.timeline_markers):
        sc.timeline_markers.remove(m)


# --- Time Slider menu items that are Playback menu items ---------------------------------------------------------

class _Layout:
    def __init__(self):
        self.log = []

    def operator(self, idname, text=None, **_kw):
        props = types.SimpleNamespace()
        self.log.append((idname, text, props))
        return props

    def prop_enum(self, *_a, **_kw):
        pass


def _drawn(menu_cls):
    lay = _Layout()
    menu_cls.draw(types.SimpleNamespace(layout=lay), bpy.context)
    return {text: (idname, getattr(props, "item", None)) for idname, text, props in lay.log}


def test_time_slider_items_are_the_playback_menu_items():
    rng = _drawn(tsm.ALLSET_MT_time_slider_range)
    assert rng["Enabled Clips"] == ("allset.menu_item", "Playback/Set Range to/Enabled Clips"), rng
    speed = _drawn(tsm.ALLSET_MT_time_slider_speed)
    assert speed["Play Every Frame, Free"] == ("allset.menu_item",
                                               "Playback/Playback Speed/Play Every Frame, Free"), speed
    sc = bpy.context.scene
    sc.sync_mode = 'FRAME_DROP'
    _ok(bpy.ops.allset.menu_item(item="Playback/Playback Speed/Play Every Frame, Free"))
    assert sc.sync_mode == 'NONE'
