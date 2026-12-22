"""The Scale tool's Step Snap starts like Maya's: step value 1 and Absolute (snap relative off). Every way into a
stepped scale takes both from one place: the mode from ``snap_align.step_kind`` (the Tool Settings buttons, the
Scale options marking menu's Snap Scale, J held) and the step from ``manip_scale.tool_step`` (the Tool Settings
Step field), for the Scale manipulator drag and the middle-mouse component Scale drag alike. A drag that makes a
free factor of 1.4611 on a scale of 1 gives 2 with a step of 1 and 2.5 with a step of 0.25."""

from importlib import import_module
from types import SimpleNamespace

import bpy

import kit

ms = import_module(kit.MODULE + ".operators.manip_scale")
cs = import_module(kit.MODULE + ".operators.component_scale")
hold = import_module(kit.MODULE + ".operators.hold")
snap = import_module(kit.MODULE + ".operators.snap_align")
prefs_mod = import_module(kit.MODULE + ".preferences")
tool_settings = import_module(kit.MODULE + ".ui.tool_settings")

F = 1.4611          # the free drag factor of one X-handle drag


def _prefs():
    return prefs_mod.get(bpy.context)


def _fresh():
    """A scene whose Scale tool was never set (Blender's own snap settings), the kit's start step value."""
    ts = bpy.context.scene.tool_settings
    hold.end_all(ts)
    bpy.context.scene.pop(snap.STEP_PROP, None)
    ts.use_snap = False
    ts.snap_elements = {'INCREMENT'}
    ts.use_snap_grid_absolute = False
    ts.use_snap_translate = ts.use_snap_rotate = ts.use_snap_scale = True
    snap.forget_absolute()
    p = _prefs()
    p.property_unset("scale_snap_step")
    return ts


def _manip(mode):
    """The Scale manipulator: X-handle drag giving ``F`` on a scale of 1, with the mode and step it reads at press."""
    op = SimpleNamespace(_press=(0.0, 0.0), _mode='AXIS', _dir=(1.0, 0.0), _len=100.0, _depth0=1.0, _depth_tip=1.0,
                         _snap=mode, _starts=(1.0, 1.0, 1.0), _channels=(True, False, False), _clamp=False,
                         _step=ms.tool_step(bpy.context))
    return 1.0 * ms.drag_factors(op, (F - 1.0) * 100.0, 0.0)[0]


def _component(ts):
    """The middle-mouse component Scale drag, stepped (J held): the factor it applies to a component at 1."""
    got = []
    fake = SimpleNamespace(_factor=F, _text='', _moved=True, _baseline_step=False, _step_held=True, _axis=0,
                           value=[1.0, 1.0, 1.0], apply=lambda _c, factor: got.append(factor))
    area = SimpleNamespace(header_text_set=lambda *_a: None, tag_redraw=lambda: None)
    cs.ALLSET_OT_component_scale._update(fake, SimpleNamespace(tool_settings=ts, area=area), SimpleNamespace(ctrl=False))
    return got[0]


def _j_mode(ts):
    hold.begin(ts, "step")
    try:
        return snap.step_snap_mode(ts, 'RESIZE')
    finally:
        hold.end(ts, "step")


def test_start_values():
    ts = _fresh()
    assert ms.tool_step(bpy.context) == 1.0 and _prefs().scale_snap_step == 1.0
    assert snap.step_snap_mode(ts, 'RESIZE') == 'OFF'
    assert snap.step_kind(ts, 'RESIZE') == 'ABSOLUTE'
    # Blender's Absolute Grid Snap flag (off) doesn't make the Scale tool relative
    assert not ts.use_snap_grid_absolute


def test_every_entry_starts_absolute_with_step_1():
    bad = []
    # Scale options marking menu > Snap Scale (a toggle)
    ts = _fresh()
    bpy.ops.allset.step_snap(kind='RESIZE', mode='TOGGLE')
    if snap.step_snap_mode(ts, 'RESIZE') != 'ABSOLUTE':
        bad.append(("Snap Scale toggle", snap.step_snap_mode(ts, 'RESIZE')))
    # J held with the Scale tool's Step Snap off
    ts = _fresh()
    if _j_mode(ts) != 'ABSOLUTE':
        bad.append(("J held", _j_mode(ts)))
    # the drags, stepped: both give 2: 1 + round(1.4611 / 1) x 1
    ts = _fresh()
    got = {"Scale manipulator drag": _manip(snap.step_kind(ts, 'RESIZE')), "component Scale drag": _component(ts)}
    for name, value in got.items():
        if abs(value - 2.0) > 1e-6:
            bad.append((name, value))
    assert not bad, bad


def test_step_value_reaches_every_drag():
    bad = []
    for step, want in ((0.25, 2.5), (0.5, 2.5), (2.0, 3.0), (1.0, 2.0)):
        ts = _fresh()
        _prefs().scale_snap_step = step
        got = {"Scale manipulator drag": _manip(snap.step_kind(ts, 'RESIZE')), "component Scale drag": _component(ts)}
        for name, value in got.items():
            if abs(value - want) > 1e-6:
                bad.append((step, name, value, want))
    _fresh()
    assert not bad, bad


def test_relative_picked_stays_relative():
    ts = _fresh()
    bpy.ops.allset.step_snap(kind='RESIZE', mode='RELATIVE')
    assert snap.step_snap_mode(ts, 'RESIZE') == 'RELATIVE'
    # relative: 1 x round(1.4611 / 1) x 1 = 1, both drags
    assert abs(_manip('RELATIVE') - 1.0) < 1e-6 and abs(_component(ts) - 1.0) < 1e-6
    _fresh()


def test_another_tool_turning_on_keeps_scale_absolute():
    ts = _fresh()
    ts.use_snap = True                       # Blender's increment snap already on for every transform
    snap.set_step_snap(ts, 'TRANSLATE', 'RELATIVE')
    assert snap.step_snap_mode(ts, 'RESIZE') == 'ABSOLUTE', snap.step_snap_mode(ts, 'RESIZE')
    _fresh()


def test_blender_absolute_switch_with_the_scale_tool():
    ts = _fresh()
    snap.note_absolute(ts)
    real = snap.active_kind
    snap.active_kind = lambda _context: 'RESIZE'
    try:
        ts.use_snap_grid_absolute = True
        assert not snap.take_absolute(bpy.context)          # already Absolute
        assert snap.step_kind(ts, 'RESIZE') == 'ABSOLUTE'
        ts.use_snap_grid_absolute = False
        assert snap.take_absolute(bpy.context)              # switched off in Blender's menu: Relative
        assert snap.step_kind(ts, 'RESIZE') == 'RELATIVE'
    finally:
        snap.active_kind = real
        _fresh()


def test_reset_tool_brings_the_start_values_back():
    ts = _fresh()
    _prefs().scale_snap_step = 0.25
    snap.set_step_snap(ts, 'RESIZE', 'RELATIVE')
    tool_settings.reset_maya_options(bpy.context, 'RESIZE')
    assert _prefs().scale_snap_step == 1.0
    assert snap.step_snap_mode(ts, 'RESIZE') == 'OFF'
    bpy.ops.allset.step_snap(kind='RESIZE', mode='TOGGLE')
    assert snap.step_snap_mode(ts, 'RESIZE') == 'ABSOLUTE'
    _fresh()
