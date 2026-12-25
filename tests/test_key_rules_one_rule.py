"""One rule for who may edit a key and what a moved key replaces, whichever entry runs the edit: a Channel Box lock stops
the Time Slider and the Key menu but not the Graph Editor, Lock Channel stops every edit, a locked animation layer stops
moving, adding and deleting keys but not their tangent type; Nudge Keys moves driven keys too; a drag with only tangents selected
leaves the keys where they are."""

import math
from importlib import import_module

import bpy
import numpy as np

import kit
from test_issue296_graph_handles import _ctx as _handle_ctx, _curve as _handle_curve, _region, _space
from test_issue635_driven_key_edit import _ctx, _curve as _driven_curve, _rig, _select
from test_keys_one_rule import Editor, _fc, _keys, _pick, _scene


def _mod(name):
    return import_module(kit.MODULE + "." + name)


nodes = _mod("operators.key_nodes")
scope = _mod("operators.key_scope")
time_keys = _mod("operators.time_keys")
time_range = _mod("operators.time_range")
insert = _mod("operators.key_insert")
edits = _mod("operators.graph_key_edits")
move = _mod("operators.graph_move")
handles = _mod("operators.graph_handle_drag")
driven = _mod("operators.graph_driven_keys")
weights = _mod("operators.graph_weights")
layers = _mod("operators.anim_layers")
graph_handles = _mod("ui.graph_handles")
cb = _mod("ui.channel_box")

START = [(1, 0), (10, 5), (20, 8)]


# --- the edits: each works on the key at 10 -----------------------------------------------------------------------

def _slider_drag(ob):
    curves = [(fc, [i for i, kp in enumerate(fc.keyframe_points) if time_keys._in(kp, 10, 10)])
              for fc in time_keys.editable(time_keys.slider_fcurves(ob), 'CHANNEL', ob)]
    time_range.Drag(curves, 10, 10).finish('MOVE', 10, 13)


def _slider_delete(_ob):
    time_keys.delete_keys(bpy.context, 10, 10)


def _key_menu_delete(_ob):
    scope.delete_scope(bpy.context, scope.KeyScope(time_range="Start/End", start=10, end=10))


def _graph_drag(ob):
    _pick(ob, (10,))
    with Editor():
        keys = move.KeySet(bpy.context)
        if keys:
            keys.apply(3.0, 0.0, True)
            keys.finish()


def _graph_delete(ob):
    _pick(ob, (10,))
    with Editor():
        edits.delete_selected(bpy.context)


def _graph_nudge(ob):
    _pick(ob, (10,))
    with Editor():
        insert.nudge(bpy.context, 1)


def _slider_nudge(_ob):
    bpy.context.scene.frame_set(10)
    insert.nudge(bpy.context, 1)


SLIDER = (_slider_drag, _slider_delete, _key_menu_delete)
PICKED = (_graph_drag, _graph_delete, _graph_nudge, _slider_nudge)


def _graph_tangent(ob):
    _pick(ob, (10,))
    with Editor():
        bpy.ops.allset.set_tangent(kind='STEPPED')


def _slider_tangent(_ob):
    time_keys.set_tangent(bpy.context, 10, 10, 'STEPPED')


TANGENT = (_graph_tangent, _slider_tangent)


# --- the locks ----------------------------------------------------------------------------------------------------

def _channel_box(ob):
    cb.set_locked(ob, "tx", True)


def _lock_channel(ob):
    _fc(ob).lock = True


def _lock_group(ob):
    _fc(ob).group.lock = True


def _layer(ob):
    sc = bpy.context.scene
    bpy.ops.allset.anim_layer_create(from_selected=True)
    sc.allset_anim_layer_index = 0
    sc.allset_anim_layers[layers.BASE].lock = True
    layers.sync(sc)
    assert _keys(ob) == START, "the locked layer's keys are shown"


def _fresh():
    sc = bpy.context.scene
    sc.allset_anim_layers.clear()
    sc.allset_anim_layer_index = 0
    bpy.context.window_manager.allset_time_range_on = False
    return _scene()


def _changed(edit, lock):
    ob = _fresh()
    if lock is not None:
        lock(ob)
    edit(ob)
    if edit in TANGENT:
        return next(kp for kp in _fc(ob).keyframe_points if abs(kp.co.x - 10) < 1e-3).interpolation == 'CONSTANT'
    return _keys(ob) != START


def test_who_may_edit():
    want = {None: (True, True, True), _channel_box: (False, True, True), _layer: (False, False, True),
            _lock_channel: (False, False, False), _lock_group: (False, False, False)}
    try:
        for lock, row in want.items():
            for group, may in zip((SLIDER, PICKED, TANGENT), row):
                for edit in group:
                    assert _changed(edit, lock) == may, (getattr(lock, "__name__", None), edit.__name__)
    finally:
        _fresh()


# --- pastes, and the commands that are Blender's own ---------------------------------------------------------------

def _slider_paste(ob):
    time_keys.copy_keys(bpy.context, 10, 10)
    time_keys.paste_keys(bpy.context, 15)


def _set_key(ob):
    bpy.context.scene.frame_set(15)
    ob.location.x = 3
    bpy.ops.allset.set_key()


def _editor_paste(ui_type, outside=False, flipped=False):
    def paste(ob):
        _pick(ob, (10,))
        if outside:
            time_keys.copy_keys(bpy.context, 10, 10)
        with Editor(ui_type):
            if not outside:
                edits.copy_selected(bpy.context)
            bpy.context.scene.frame_set(15)
            if flipped:             # Ctrl+Shift+V
                edits.paste_editor_native(bpy.context, flipped=True)
            else:
                edits.paste_editor(bpy.context)
    paste.__name__ = f"paste_{ui_type}_{outside}{'_flipped' if flipped else ''}"
    return paste


def _dope_delete(ob):
    _pick(ob, (10,))
    with Editor('DOPESHEET'):
        bpy.ops.allset.key_edit(action="DELETE")


def _blender_move(ui_type):
    def drag(ob):
        _pick(ob, (10,))
        with Editor(ui_type), nodes.locks_held('KEYS'):
            if ui_type == 'FCURVES':
                bpy.ops.transform.translate(value=(3, 0, 0))
            else:
                bpy.ops.transform.transform(mode='TIME_TRANSLATE', value=(3, 0, 0, 0))
    drag.__name__ = f"drag_{ui_type}"
    return drag


def test_pastes_and_blenders_own_commands_follow_the_locks():
    pastes = [_editor_paste(ui, outside) for ui in ('FCURVES', 'DOPESHEET') for outside in (False, True)]
    pastes += [_editor_paste(ui, flipped=True) for ui in ('FCURVES', 'DOPESHEET')]
    rest = [_slider_paste, _dope_delete, _blender_move('FCURVES'), _blender_move('DOPESHEET')]
    #        in a key editor, the others, Set Key
    want = {None: (True, True, True), _channel_box: (False, True, False), _layer: (False, False, False),
            _lock_channel: (False, False, False)}
    try:
        for lock, row in want.items():
            for group, may in zip((pastes, rest, [_set_key]), row):
                for edit in group:
                    assert _changed(edit, lock) == may, (getattr(lock, "__name__", None), edit.__name__)
                    if lock is not _lock_channel:
                        assert not _fc(bpy.context.active_object).lock, "the curve is unlocked again"
    finally:
        _fresh()


def test_a_paste_makes_no_curve_on_a_locked_layer():
    try:
        ob = _fresh()
        time_keys.copy_keys(bpy.context, 10, 10)
        _layer(ob)
        time_keys._CLIPBOARD["nodes"][0] = {(part, rel, 1): recs for (part, rel, _i), recs
                                            in time_keys._CLIPBOARD["nodes"][0].items()}
        assert time_keys.paste_keys(bpy.context, 15) == 0
        assert [fc.array_index for fc in kit.fcurves(ob)] == [0]
    finally:
        _fresh()


def test_a_key_of_a_locked_channel_goes_into_no_other():
    for ui_type in ('FCURVES', 'DOPESHEET'):
        ob = _fresh()
        ob.keyframe_insert("location", index=1, frame=10)
        ty = next(fc for fc in kit.fcurves(ob) if fc.array_index == 1)
        ty.keyframe_points[0].select_control_point = False
        _pick(ob, (10,))
        with Editor(ui_type):
            edits.copy_selected(bpy.context)
        _channel_box(ob)
        ty.select = True
        with Editor(ui_type):
            bpy.context.scene.frame_set(15)
            edits.paste_editor(bpy.context)
        assert len(ty.keyframe_points) == 1 and _keys(ob) == START, ui_type


def test_a_channel_box_lock_holds_only_its_channel():
    ob = _fresh()
    ob.keyframe_insert("location", index=1, frame=10)
    _channel_box(ob)
    held = nodes.channel_box_locked(ob)
    assert held == {_fc(ob).as_pointer()}
    assert time_keys.delete_keys(bpy.context, 10, 10) == 1 and _keys(ob) == START


def test_a_locked_layer_drag_says_so():
    """The drag knows that locked keys are selected, so it doesn't fall through to Blender's own drag."""
    try:
        ob = _fresh()
        _layer(ob)
        _pick(ob, (10,))
        with Editor():
            keys = move.KeySet(bpy.context)
            assert not keys and keys.held
            assert move.KeySet(bpy.context, 'ROTATE')
            assert edits.held_keys(bpy.context)
    finally:
        _fresh()


# --- what a moved key replaces ------------------------------------------------------------------------------------

def test_slider_drag_replaces_the_key_a_nudge_keeps():
    """A Time Slider drag onto another key replaces it; Nudge Keys keeps both (Maya keyframe -option over)."""
    ob = _fresh()
    _pick(ob, (10,))
    with Editor():
        insert.nudge(bpy.context, 10)
    nudged = _keys(ob)
    assert len(nudged) == 3 and 19.95 < nudged[1][0] < 20 and nudged[2] == (20, 8), nudged
    ob = _fresh()
    fc = _fc(ob)
    time_range.Drag([(fc, [1])], 10, 10).finish('MOVE', 10, 20)
    assert _keys(ob) == [(1, 0), (20, 5)], _keys(ob)


def test_a_graph_drag_replaces_the_key_it_is_dropped_on():
    """Dropped on another key's time it takes that key's place; it can pass another key, and a cancelled drag changes
    nothing."""
    for pick, dt, want in ((10, 10.0, [(1, 0), (20, 5)]), (20, -10.0, [(1, 0), (10, 8)]),
                           (10, 15.0, [(1, 0), (20, 8), (25, 5)]), (20, -15.0, [(1, 0), (5, 8), (10, 5)])):
        ob = _fresh()
        _pick(ob, (pick,))
        with Editor():
            keys = move.KeySet(bpy.context)
            keys.apply(dt, 0.0, True)
            keys.finish()
        assert _keys(ob) == want, (pick, dt, _keys(ob))
        ob = _fresh()
        _pick(ob, (pick,))
        with Editor():
            keys = move.KeySet(bpy.context)
            keys.apply(dt, 0.0, True)
            keys.restore()
            keys.finish()
        assert _keys(ob) == START, (pick, dt, _keys(ob))


def test_clashes_on_a_finer_axis():
    step = 1 / 24
    assert time_range.clashes([0.0, 5.0 + step, 5.0 + 2 * step], {1}, step) == []
    assert time_range.clashes([0.0, 5.0 + step, 5.0 + step], {1}, step) == [2]
    assert time_range.clashes([10.2, 10.4, 11.0], {0, 1}) == [], "moved keys on different times both stay"


# --- driven keys --------------------------------------------------------------------------------------------------

def test_nudge_moves_a_driven_key_by_a_frame_in_seconds():
    scene = bpy.context.scene
    old = scene.render.fps, scene.render.fps_base
    try:
        scene.render.fps, scene.render.fps_base = 24, 1.0
        _drv, cube = _rig(((0, 0.0), (5, 20.0), (10, 10.0)))
        fc = _driven_curve(cube)
        _select(fc, 1)
        assert insert.nudge(_ctx(), 1) == 1
        assert abs(fc.keyframe_points[1].co.x - (5 + 1 / 24)) < 1e-5, fc.keyframe_points[1].co.x
        assert driven.auto_indices(fc) == {0, 1, 2}, "automatic tangents stay automatic"
        for _i in range(2):
            insert.nudge(_ctx(), -1)
        assert abs(fc.keyframe_points[1].co.x - (5 - 1 / 24)) < 1e-5
        assert len(fc.keyframe_points) == 3
    finally:
        scene.render.fps, scene.render.fps_base = old


# --- only tangents selected ---------------------------------------------------------------------------------------

def test_length_arm():
    longer = handles.length_arm(1, (3.0, 4.0), 'TIME', 5.0)
    assert np.allclose(longer, (6.0, 8.0)), longer
    assert np.allclose(handles.length_arm(0, (-3.0, 4.0), 'TIME', -5.0), (-6.0, 8.0))
    assert np.allclose(handles.length_arm(1, (3.0, 4.0), 'VALUE', 5.0), (6.0, 8.0))
    assert np.allclose(handles.length_arm(1, (3.0, -4.0), 'VALUE', -5.0), (6.0, -8.0))
    short = handles.length_arm(1, (3.0, 4.0), 'TIME', -50.0)
    assert short[0] > 0 and short[1] > 0, "a tangent never turns round"


def _shift_drag(weighted, dx, dy, axis):
    fc = _handle_curve()
    weights.set_weighted(fc, weighted)
    if not weighted:
        weights.third_arms(fc)
    kp = fc.keyframe_points[1]
    kp.select_right_handle = True
    space, region = _space(), _region()
    ctx = _handle_ctx([fc], space)
    ctx.region = region
    ends = graph_handles.Handles(ctx, space, region)
    drag = handles.Drag(ctx, ends, [r for r in range(len(ends)) if ends.selected[r]])
    assert len(drag.items) == 1
    before = handles._arm(kp, 1), handles._arm(kp, 0)
    changed = drag.apply_length(dx, dy, axis)
    assert tuple(kp.co) == (10.0, 5.0)
    return before, (handles._arm(kp, 1), handles._arm(kp, 0)), changed


def test_shift_drag_changes_only_a_weighted_length():
    before, after, changed = _shift_drag(False, 40, 0, 'TIME')
    assert not changed and before == after
    before, after, changed = _shift_drag(True, 40, 0, 'TIME')           # 20 px per frame
    (ax, ay), (bx, by) = before[0], after[0]
    assert changed and abs(math.hypot(bx, by) - math.hypot(ax, ay) - 2.0) < 1e-4
    assert abs(math.atan2(by, bx) - math.atan2(ay, ax)) < 1e-4
    assert np.allclose(before[1], after[1], atol=1e-4), "the other side stays"


def test_scale_tool_takes_the_keys_of_selected_tangents():
    ob = _fresh()
    _fc(ob).keyframe_points[1].select_right_handle = True
    with Editor():
        assert not move.KeySet(bpy.context) and not move.KeySet(bpy.context, 'ROTATE')
        keys = move.KeySet(bpy.context, 'SCALE')
        assert keys
        keys.apply_scale((0.0, 0.0), 1.5, 1.0, True)
        keys.finish()
    assert [x for x, _y in _keys(ob)] == [1, 15, 20], _keys(ob)
