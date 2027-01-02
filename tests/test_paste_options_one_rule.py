"""Paste Keys Options in the Graph Editor and the Dope Sheet follow the rule of the Key menu's window: the offsets move
the pasted keys and no other, Copies follow one another, Insert moves the later keys right by the pasted length."""
import math
from importlib import import_module

import bpy

import kit
import test_keys_one_rule as kr

ow = import_module(f"{kit.MODULE}.operators.option_windows")
edits = import_module(f"{kit.MODULE}.operators.graph_key_edits")
compat = import_module(f"{kit.MODULE}.compat")

KEYS = ((1, 0.0), (10, 5.0), (30, 7.0))
OLD = [(1, 0), (10, 5), (30, 7)]
# keys 1 and 10 copied, pasted at 20: (options, the keys after it)
ROWS = (
    ({}, [(1, 0), (10, 5), (20, 0), (29, 5), (30, 7)]),
    ({"time_offset": 100.0}, [*OLD, (120, 0), (129, 5)]),
    ({"time_offset": -100.0}, [(-80, 0), (-71, 5), *OLD]),
    ({"value_offset": 3.0}, [(1, 0), (10, 5), (20, 3), (29, 8), (30, 7)]),
    ({"copies": 2}, [(1, 0), (10, 5), (20, 0), (29, 0), (30, 7), (38, 5)]),
    ({"copies": 2, "time_offset": 20.0}, [*OLD, (40, 0), (49, 5), (69, 0), (78, 5)]),
    ({"method": "Insert"}, [(1, 0), (10, 5), (20, 0), (29, 5), (39, 7)]),
    ({"method": "Replace"}, [(1, 0), (10, 5), (20, 0), (29, 5), (30, 7)]),
    ({"method": "Replace", "time_offset": 100.0}, [(1, 0), (10, 5), (120, 0), (129, 5)]),
    ({"time_range": "Clipboard", "time_offset": 3.0}, [(1, 0), (4, 0), (10, 5), (13, 5), (30, 7)]),
    ({"time_range": "Clipboard", "value_offset": 3.0}, [(1, 3), (10, 8), (30, 7)]),
    ({"time_range": "Start", "time_offset": 100.0}, [*OLD, (120, 0), (129, 5)]),
    ({"time_range": "Start/End", "value_offset": 3.0}, [(1, 0), (10, 5), (20, 3), (29, 8), (30, 7)]),
)


def _scene(count, path, axis):
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for action in list(bpy.data.actions):
        bpy.data.actions.remove(action)
    obs = []
    for _i in range(count):
        bpy.ops.mesh.primitive_cube_add()
        ob = bpy.context.active_object
        for frame, value in KEYS:
            getattr(ob, path)[axis] = math.radians(value) if path == "rotation_euler" else value
            ob.keyframe_insert(path, index=axis, frame=frame)
        obs.append(ob)
    for ob in obs:
        ob.select_set(True)
    return obs


def _keys(ob, degrees, chosen=False):
    fc = compat.id_fcurves(ob)[0]
    return [(round(kp.co.x, 3), round(math.degrees(kp.co.y) if degrees else kp.co.y, 3)) for kp in fc.keyframe_points
            if kp.select_control_point or not chosen]


def _paste(options):
    res = ow.run(ow._BY_KEY["paste_keys"], bpy.context, dict(options))
    assert not isinstance(res, str), res


def _in_editor(ui_type, count, path, axis, options):
    obs = _scene(count, path, axis)
    with kr.Editor(ui_type):
        for ob in obs:
            for i, kp in enumerate(compat.id_fcurves(ob)[0].keyframe_points):
                kp.select_control_point = i < 2
        assert edits.copy_selected(bpy.context) == 2 * count
        bpy.context.scene.frame_set(20)
        _paste(options)
    return obs


def test_the_options_move_the_pasted_keys_only():
    bad = {}
    for ui_type in ('FCURVES', 'DOPESHEET'):
        for count, path, axis in ((1, "location", 0), (2, "location", 0), (1, "rotation_euler", 0)):
            for options, want in ROWS:
                for ob in _in_editor(ui_type, count, path, axis, options):
                    got = _keys(ob, path == "rotation_euler")
                    if got != want:
                        bad[ui_type, count, path, str(options)] = got
    assert not bad, bad


def test_the_pasted_keys_are_selected():
    for ui_type in ('FCURVES', 'DOPESHEET'):
        for options, want in (({}, [(20, 0), (29, 5)]), ({"time_offset": 100.0}, [(120, 0), (129, 5)]),
                              ({"copies": 2, "time_offset": 20.0}, [(40, 0), (49, 5), (69, 0), (78, 5)])):
            ob, = _in_editor(ui_type, 1, "location", 0, options)
            assert _keys(ob, False, chosen=True) == want, (ui_type, options, _keys(ob, False, chosen=True))


def test_the_key_menu_gives_the_same():
    bad = {}
    for options, want in ROWS:
        if options.get("time_range", "").startswith("Start"):
            continue                                            # the menu's window has its own Start and End fields
        ob, = _scene(1, "location", 0)
        res = ow.run(ow._BY_KEY["copy_keys"], bpy.context, {"time_range": "Start/End", "start": 1, "end": 10})
        assert not isinstance(res, str), res
        bpy.context.scene.frame_set(20)
        _paste(options)
        if _keys(ob, False) != want:
            bad[str(options)] = _keys(ob, False)
    assert not bad, bad
