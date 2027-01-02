"""One rule per Graph Editor / Dope Sheet / Time Slider action whichever entry runs it: a marquee's kit result is one
undo step with Blender's box, Insert Key and Select Next / Previous Key take driven-key curves, Lock / Unlock Channel is
one command for the keys and the menus, and a drag ends when Blender's window loses the focus."""

import inspect
from importlib import import_module
from types import SimpleNamespace

import bpy

import kit
from test_issue635_driven_key_edit import _ctx, _curve, _rig, _select


def _mod(name):
    return import_module(kit.MODULE + "." + name)


select_2d = _mod("operators.select_2d")
undo_pairs = _mod("operators.undo_pairs")
graph_move = _mod("operators.graph_move")
graph_keys = _mod("operators.graph_keys")
handle_drag = _mod("operators.graph_handle_drag")
region_tools = _mod("operators.graph_region")
driven_keys = _mod("operators.graph_driven_keys")
key_insert = _mod("operators.key_insert")
nav = _mod("operators.view_nav_2d")
slider = _mod("ui.time_slider_mouse")
menu_map = _mod("ui.editor_menu_map")
prefs = _mod("preferences")

NAME = "pKeys"


class Editor:
    """A Graph Editor (or Dope Sheet) in the first area for the duration of a with block."""

    def __init__(self, ui_type):
        self.ui_type = ui_type

    def __enter__(self):
        self.area = bpy.context.window_manager.windows[0].screen.areas[0]
        self.old = self.area.ui_type
        self.area.ui_type = self.ui_type
        region = next(r for r in self.area.regions if r.type == 'WINDOW')
        self.ctx = bpy.context.temp_override(area=self.area, region=region)
        self.ctx.__enter__()

    def __exit__(self, *exc):
        self.ctx.__exit__(*exc)
        self.area.ui_type = self.old


def _scene():
    """An empty with Translate X and Y keys at 1 / 10 / 20, none selected."""
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    prefs.get().maya_panel_menus = True
    bpy.context.scene.allset_auto_key = False
    ob = bpy.data.objects.new(NAME, None)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    for frame, value in ((1, 0.0), (10, 5.0), (20, 8.0)):
        for index in (0, 1):
            ob.location[index] = value
            ob.keyframe_insert("location", index=index, frame=frame)
    _pick(())


def _fc(index=0):
    return kit.fcurves(bpy.data.objects[NAME]).find("location", index=index)


def _pick(times):
    for index in (0, 1):
        for kp in _fc(index).keyframe_points:
            on = index == 0 and round(kp.co.x) in times
            kp.select_control_point = kp.select_left_handle = kp.select_right_handle = on


def _picked():
    return [round(kp.co.x) for kp in _fc().keyframe_points if kp.select_control_point]


# --- one undo step per marquee ---------------------------------------------------------------------------------------

def _undo():
    """One Ctrl+Z, with the paired step the kit takes from a timer in the UI."""
    bpy.ops.ed.undo()
    if bpy.app.timers.is_registered(undo_pairs.run_extra):
        bpy.app.timers.unregister(undo_pairs.run_extra)
    undo_pairs.run_extra()


def _toggle_part():
    before = select_2d.key_state()
    return {'KEYS': {"finish": lambda c, p: select_2d.toggle_box('GRAPH', before, c, p)}}


def test_undo_returns_to_the_shift_marquee_result():
    _scene()
    _pick((1, 10))
    bpy.ops.ed.undo_push(message="keys picked")
    parts = _toggle_part()
    _pick((10, 20))                                     # Blender's box, mode Set, over the keys at 10 and 20
    bpy.ops.ed.undo_push(message="Box Select")
    assert select_2d.finish_marquee(bpy.context, parts, None) == 1
    assert _picked() == [1, 20]
    _pick(())
    bpy.ops.ed.undo_push(message="a later command")
    _undo()
    assert _picked() == [1, 20], "undoing the later command returns to the marquee's result"
    _undo()
    assert _picked() == [1, 10], "one more undo takes back the whole marquee"


def test_every_rule_of_a_marquee_shares_one_step():
    _scene()
    pushed, order, real = [], [], undo_pairs.push
    undo_pairs.push = lambda scene, label, check=None: pushed.append(label)
    try:
        def part(name, n):
            return {"finish": lambda c, p: order.append(name) or n}
        every = {name: part(name, 1) for name in reversed(select_2d.MARQUEE_PARTS)}
        assert select_2d.finish_marquee(bpy.context, every, None) == len(every)
        assert order == list(select_2d.MARQUEE_PARTS) and len(pushed) == 1, (order, pushed)
        none = {name: part(name, 0) for name in every}
        assert select_2d.finish_marquee(bpy.context, none, None) == 0 and len(pushed) == 1, "nothing changed: no step"
    finally:
        undo_pairs.push = real


def test_watchers_of_one_drag_share_one_entry():
    def event(x):
        return SimpleNamespace(mouse_x=x, mouse_y=5, mouse_prev_press_x=x - 4, mouse_prev_press_y=5)
    win = bpy.context.window_manager.windows[0]
    ctx = SimpleNamespace(window_manager=bpy.context.window_manager, window=win, area=win.screen.areas[0])
    box = "GRAPH_OT_select_box"
    old = [False]
    try:
        select_2d.watch_marquee(ctx, event(10), box, 'KEYS', lambda c, p: 0)
        select_2d.watch_marquee(ctx, event(10), box, 'DRIVEN', lambda c, p: 0, ticks=500, stale=lambda: old[0])
        entry = select_2d._PENDING["box"]
        assert set(entry["parts"]) == {'KEYS', 'DRIVEN'}
        for _ in range(select_2d.START_TICKS):
            assert select_2d._finish_box() == select_2d.POLL
        assert set(entry["parts"]) == {'DRIVEN'}, "no box started: the short wait is over"
        old[0] = True
        assert select_2d._finish_box() is None and "box" not in select_2d._PENDING
        select_2d.watch_marquee(ctx, event(10), box, 'KEYS', lambda c, p: 0)
        select_2d.watch_marquee(ctx, event(90), box, 'DRIVEN', lambda c, p: 0)
        assert set(select_2d._PENDING["box"]["parts"]) == {'DRIVEN'}, "another drag starts afresh"
    finally:
        select_2d.unregister_timers()


def test_kit_run_marquee_makes_a_step_only_for_a_change():
    _drv, cube = _rig()
    ctx = _ctx()
    ctx.screen = None
    fc = _curve(cube)
    ptr = fc.as_pointer()
    release = SimpleNamespace(type='LEFTMOUSE', value='RELEASE')
    for box, wanted in ((((40, 40), (60, 60)), {'CANCELLED'}), (((0, 0), (20, 20)), {'FINISHED'})):
        _select(fc, 1)
        op = SimpleNamespace(_p={"mode": 'SET', "before": {(ptr, 1)}, "keys": [(ptr, 0, 10, 10), (ptr, 1, 50, 50)]},
                             _start=box[0], _now=box[1], _end=lambda: None)
        got = driven_keys.ALLSET_OT_graph_driven_box.modal(op, ctx, release)
        assert got == wanted, (box, got)


# --- driven-key curves -----------------------------------------------------------------------------------------------

def test_insert_key_takes_driven_key_curves():
    _drv, cube = _rig()
    ctx = _ctx()
    fc = _curve(cube)
    for picked in ((), (1,)):                           # nothing selected: every shown curve
        _select(fc, *picked)
        assert key_insert.insert_curves(ctx, 'ALL') == [fc], picked
    before = [fc.evaluate(x) for x in range(-2, 13)]
    bpy.context.scene.frame_set(5)
    assert key_insert.insert_keys(ctx) == ([fc], 1)
    assert [round(kp.co.x, 3) for kp in fc.keyframe_points] == [0, 5, 10]
    assert max(abs(a - fc.evaluate(x)) for a, x in zip(before, range(-2, 13))) < 1e-4, "the curve keeps its shape"


def test_select_next_previous_key_takes_driven_key_curves():
    _drv, cube = _rig(((0, 0.0), (10, 40.0), (20, 10.0)))
    ctx = _ctx()
    fc = _curve(cube)

    def picked():
        return [i for i, kp in enumerate(fc.keyframe_points) if kp.select_control_point]
    _select(fc, 0)
    assert key_insert.select_key(ctx, 'NEXT') == 10 and picked() == [1]
    assert key_insert.select_key(ctx, 'NEXT') == 20 and picked() == [2]
    assert key_insert.select_key(ctx, 'PREVIOUS') == 10 and picked() == [1]


# --- Lock / Unlock Channel -------------------------------------------------------------------------------------------

def _key_entry(km_name, key, *names):
    item = next(k for k in kit.maya_kc().keymaps[km_name].keymap_items
                if k.type == key and k.active and not (k.shift or k.ctrl or k.alt)
                and k.idname != "allset.global_key")        # Maya's global hotkey: over the Time Slider only
    return item.idname, {n: getattr(item.properties, n) for n in names}


def _entries():
    """(editor, how, lock entry, unlock entry) of every way to lock and unlock a channel."""
    yield ('FCURVES', "keys", _key_entry("Graph Editor", 'H', "lock"), _key_entry("Graph Editor", 'J', "lock"))
    yield ('DOPESHEET', "keys", _key_entry("Dopesheet", 'H', "action"), _key_entry("Dopesheet", 'J', "action"))
    for ui_type, path in (('FCURVES', "Graph Editor/Curves"), ('DOPESHEET', "Dope Sheet/Channels")):
        yield (ui_type, "menu", menu_map.MAP[f"{path}/Lock Channel"], menu_map.MAP[f"{path}/Unlock Channel"])


def _call(entry):
    idname, props = entry
    module, name = idname.split(".")
    return getattr(getattr(bpy.ops, module), name)('EXEC_DEFAULT', **props)


def test_every_lock_entry_locks_the_same_channels():
    for ui_type, how, lock, unlock in _entries():
        for folded in (False, True):
            _scene()
            _fc(0).select, _fc(1).select = True, False
            if _fc().group is not None:
                _fc().group.show_expanded = not folded
            case = (ui_type, how, "folded" if folded else "open")
            with Editor(ui_type):
                assert _call(lock) == {'FINISHED'}, case
                assert (_fc(0).lock, _fc(1).lock) == (True, False), case
                assert _call(unlock) == {'FINISHED'}, case
                assert (_fc(0).lock, _fc(1).lock) == (False, False), case
    assert 'UNDO' in graph_keys.ALLSET_OT_lock_channel.bl_options


def test_unlock_reaches_a_curve_in_a_locked_group():
    _scene()
    _fc(0).select, _fc(1).select = True, False
    if _fc().group is None:
        raise kit.Skip("keys made without a channel group")
    _fc().group.lock = True
    with Editor('FCURVES'):
        assert graph_keys.lock_channels(bpy.context, False) == 1
    assert not _fc().group.lock


def test_no_picked_channel_locks_nothing():
    _scene()
    _fc(0).select = _fc(1).select = False
    with Editor('FCURVES'):
        assert graph_keys.lock_channels(bpy.context, True) == 0
    assert not (_fc(0).lock or _fc(1).lock)


# --- a drag ends when Blender's window loses the focus ------------------------------------------------------------------

LOST = SimpleNamespace(type='WINDOW_DEACTIVATE', value='NOTHING')
ESC = SimpleNamespace(type='ESC', value='PRESS')

DRAGS = (graph_move.ALLSET_OT_graph_axis_drag, graph_move.ALLSET_OT_graph_key_drag,
         handle_drag.ALLSET_OT_graph_handle_drag, region_tools.ALLSET_OT_graph_prefer_click,
         driven_keys.ALLSET_OT_graph_driven_click, driven_keys.ALLSET_OT_graph_driven_box,
         graph_keys.ALLSET_OT_insert_key_tool, slider.ALLSET_OT_time_scrub, slider.ALLSET_OT_time_range_drag,
         nav.ALLSET_OT_dolly_2d, nav.ALLSET_OT_nav_2d)


def test_the_check():
    ended = graph_move.drag_cancelled
    assert ended(LOST) and ended(LOST, ()) and ended(ESC)
    assert ended(SimpleNamespace(type='RIGHTMOUSE', value='PRESS'))
    assert not ended(ESC, ()) and not ended(SimpleNamespace(type='ESC', value='RELEASE'))
    assert not ended(SimpleNamespace(type='MOUSEMOVE', value='NOTHING'))


def test_every_drag_asks_the_one_check():
    for cls in DRAGS:
        assert "drag_cancelled(event" in inspect.getsource(cls.modal), cls.__name__


class _Log(list):
    def __getattr__(self, name):
        return lambda *a, **k: self.append(name)


def test_lost_focus_does_what_esc_does():
    wm = bpy.context.window_manager

    def key_drag():
        log = _Log()
        return SimpleNamespace(_keys=log, _handles=log, button='MIDDLE'), log     # the keys and the picked tangents

    def tangent():
        log = _Log()
        return SimpleNamespace(_drag=log, _moved=True, _changed=False), log

    def range_drag():
        log = _Log()
        return SimpleNamespace(_drag=log, _range=(3, 7)), log

    def scrub():
        log = _Log()
        return SimpleNamespace(_old=(4, (3, 7), True), range=False, _held=None, _button='LEFTMOUSE',
                               _set_frame=lambda _sc, f: log.append(f)), log
    for cls, make in ((graph_move.ALLSET_OT_graph_axis_drag, key_drag), (graph_move.ALLSET_OT_graph_key_drag, key_drag),
                      (handle_drag.ALLSET_OT_graph_handle_drag, tangent),
                      (slider.ALLSET_OT_time_range_drag, range_drag), (slider.ALLSET_OT_time_scrub, scrub)):
        seen = []
        for event in (ESC, LOST):
            wm.allset_time_range = (1, 1)
            op, log = make()
            seen.append((cls.modal(op, bpy.context, event), list(log), tuple(wm.allset_time_range)))
        assert seen[0] == seen[1] and seen[0][0] == {'CANCELLED'} and seen[0][1], (cls.__name__, seen)
    wm.allset_time_range_on = False
