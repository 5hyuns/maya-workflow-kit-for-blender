"""The Move, Rotate and Scale tools' Step Snap, like Maya: each tool starts with snap relative off (Absolute), the
Rotate step starts at 15 degrees and the Move step at one grid unit, and a tool keeps its snap on / off apart from
its snap relative, so Relative, then Off, then on again steps relative. Every entry reads the mode from
``snap_align.step_kind``: the Tool Settings buttons, the options marking menus' snap toggles, J held, the start of a
transform (Blender's Absolute Grid Snap flag) and Reset Tool."""

from importlib import import_module
import math

import bpy

import kit

snap = import_module(kit.MODULE + ".operators.snap_align")
hold = import_module(kit.MODULE + ".operators.hold")
menus = import_module(kit.MODULE + ".marking.menus")
modal = import_module(kit.MODULE + ".marking.modal")
tool_settings = import_module(kit.MODULE + ".ui.tool_settings")
manip_move = import_module(kit.MODULE + ".operators.manip_move")

KINDS = ('TRANSLATE', 'ROTATE', 'RESIZE')
BLENDER_ROTATE_STEP = math.radians(5.0)


def _fresh():
    """A scene whose tools were never set: Blender's own snap settings."""
    ts = bpy.context.scene.tool_settings
    hold.end_all(ts)
    bpy.context.scene.pop(snap.STEP_PROP, None)
    ts.use_snap = False
    ts.snap_elements = {'INCREMENT'}
    ts.use_snap_grid_absolute = False
    ts.use_snap_translate = ts.use_snap_rotate = ts.use_snap_scale = True
    ts.snap_angle_increment_3d = BLENDER_ROTATE_STEP
    snap.forget_absolute()
    return ts


def _button(kind, mode):
    """A Tool Settings Step Snap button (Off / Relative / Absolute), as a UI button runs it."""
    assert bpy.ops.allset.step_snap('EXEC_DEFAULT', True, kind=kind, mode=mode) == {'FINISHED'}


def _menu_toggle(kind):
    """The options marking menu's snap toggle: Discrete Move / Discrete Rotate / Snap Scale."""
    action = {'TRANSLATE': menus.OPT_MOVE.radial["E"][1].radial["E"][1],
              'ROTATE': menus.OPT_ROTATE.radial["SE"][1],
              'RESIZE': menus.OPT_SCALE.radial["E"][1]}[kind]
    assert modal.run_action(bpy.context, action) & {'FINISHED'}


def _j_held(ts, kind):
    """The mode a drag of tool ``kind`` steps in with J held."""
    hold.begin(ts, "step")
    try:
        return snap.step_snap_mode(ts, kind)
    finally:
        hold.end(ts, "step")


def _transform_start(ts, kind):
    """Blender's shared Absolute Grid Snap flag once a transform of tool ``kind`` starts (tool change, press)."""
    ts.use_snap_grid_absolute = not ts.use_snap_grid_absolute
    snap.apply_tool(ts, kind)
    return 'ABSOLUTE' if ts.use_snap_grid_absolute else 'RELATIVE'


def test_every_tool_starts_absolute():
    bad = []
    for kind in KINDS:
        ts = _fresh()
        got = {"stored": snap.step_kind(ts, kind), "J held": _j_held(ts, kind),
               "transform start": _transform_start(ts, kind)}
        ts = _fresh()
        _menu_toggle(kind)
        got["marking menu toggle"] = snap.step_snap_mode(ts, kind)
        bad += [(kind, entry, mode) for entry, mode in got.items() if mode != 'ABSOLUTE']
    _fresh()
    assert not bad, bad


def test_start_steps():
    ts = _fresh()
    snap.apply_tool(ts, 'ROTATE')                  # the Rotate tool becomes active / its manipulator is pressed
    assert abs(math.degrees(ts.snap_angle_increment_3d) - 15.0) < 1e-4, math.degrees(ts.snap_angle_increment_3d)
    ts = _fresh()
    _menu_toggle('ROTATE')
    assert abs(math.degrees(ts.snap_angle_increment_3d) - 15.0) < 1e-4
    # a step the user set stays
    ts.snap_angle_increment_3d = math.radians(30.0)
    snap.apply_tool(ts, 'ROTATE')
    assert abs(math.degrees(ts.snap_angle_increment_3d) - 30.0) < 1e-4
    _fresh()


def test_relative_is_kept_through_off():
    bad = []
    for kind in KINDS:
        for picked in ('RELATIVE', 'ABSOLUTE'):
            ts = _fresh()
            _button(kind, picked)
            _button(kind, 'OFF')
            got = {"stored": snap.step_kind(ts, kind), "J held": _j_held(ts, kind),
                   "transform start": _transform_start(ts, kind)}
            _menu_toggle(kind)
            got["marking menu toggle"] = snap.step_snap_mode(ts, kind)
            _menu_toggle(kind)
            got["marking menu toggle off"] = snap.step_kind(ts, kind)
            bad += [(kind, picked, entry, mode) for entry, mode in got.items() if mode != picked]
    _fresh()
    assert not bad, bad


def test_tools_keep_their_own_relative():
    ts = _fresh()
    _button('TRANSLATE', 'RELATIVE')
    _button('TRANSLATE', 'OFF')
    _menu_toggle('ROTATE')
    got = {k: snap.step_kind(ts, k) for k in KINDS}
    assert got == {'TRANSLATE': 'RELATIVE', 'ROTATE': 'ABSOLUTE', 'RESIZE': 'ABSOLUTE'}, got
    _fresh()


def test_reset_tool_brings_absolute_back():
    bad = []
    for kind in KINDS:
        ts = _fresh()
        _button(kind, 'RELATIVE')
        tool_settings.reset_maya_options(bpy.context, kind)
        if snap.step_snap_mode(ts, kind) != 'OFF':
            bad.append((kind, "on after reset", snap.step_snap_mode(ts, kind)))
        _menu_toggle(kind)
        if snap.step_snap_mode(ts, kind) != 'ABSOLUTE':
            bad.append((kind, "toggle after reset", snap.step_snap_mode(ts, kind)))
    _fresh()
    assert not bad, bad


def test_blender_absolute_switch_sets_the_active_tools_relative_only():
    ts = _fresh()
    snap.note_absolute(ts)
    real = snap.active_kind
    snap.active_kind = lambda _context: 'TRANSLATE'
    try:
        ts.use_snap_grid_absolute = True
        assert not snap.take_absolute(bpy.context)          # already Absolute
        ts.use_snap_grid_absolute = False
        assert snap.take_absolute(bpy.context)              # switched off in Blender's menu: Relative
        assert snap.step_kind(ts, 'TRANSLATE') == 'RELATIVE'
        assert snap.step_snap_mode(ts, 'TRANSLATE') == 'OFF', "the switch doesn't turn Step Snap on"
        assert snap.step_kind(ts, 'ROTATE') == 'ABSOLUTE'
    finally:
        snap.active_kind = real
        _fresh()


def test_move_drag_steps_in_the_tools_mode():
    """The Move manipulator drag with J held: Absolute puts the pivot on whole steps, Relative keeps the start
    offset."""
    from mathutils import Matrix, Vector
    center, frame, step = Vector((0.3, 0.0, 0.0)), Matrix.Identity(3), 1.0
    delta = Vector((1.4, 0.0, 0.0))
    got = {}
    for picked in (None, 'RELATIVE', 'ABSOLUTE'):
        ts = _fresh()
        if picked:
            _button('TRANSLATE', picked)
            _button('TRANSLATE', 'OFF')
        absolute = snap.step_kind(ts, 'TRANSLATE') == 'ABSOLUTE'
        got[picked] = round((center + manip_move.step_offset(delta, center, frame, step, absolute)).x, 6)
    _fresh()
    assert got[None] == got['ABSOLUTE'] != got['RELATIVE'] == 1.3, got


def test_old_files_keep_their_mode():
    """A scene saved when the mode was one stored value (no snap relative of its own) keeps that mode."""
    ts = _fresh()
    bpy.context.scene[snap.STEP_PROP] = {'TRANSLATE': 'RELATIVE', 'ROTATE': 'OFF'}
    assert snap.step_kind(ts, 'TRANSLATE') == 'RELATIVE'
    assert snap.step_kind(ts, 'ROTATE') == 'ABSOLUTE'
    _fresh()
