"""Scale tool Step Snap, like Maya: with Absolute (snap relative off) a channel becomes its start value plus the free
drag factor rounded to the step, round(f / step) × step; with Relative it becomes the start value times that
rounded factor. The Scale manipulator drag (objects: the lead's Scale is the start, components start at 1) and the
component Scale drag (middle mouse) both step through ``manip_scale.step_factor``."""

from importlib import import_module
from types import SimpleNamespace

import bpy

import kit

ms = import_module(kit.MODULE + ".operators.manip_scale")
cs = import_module(kit.MODULE + ".operators.component_scale")
snap_align = import_module(kit.MODULE + ".operators.snap_align")

# free drag factors and what a start of 1 becomes, Absolute: (step, f) -> new value
ABSOLUTE_FROM_1 = [
    (1.0, 1.1111, 2.0), (1.0, 1.2222, 2.0), (1.0, 1.4611, 2.0), (1.0, 0.7778, 2.0),
    (1.0, 1.6667, 3.0), (1.0, 1.8889, 3.0), (1.0, 2.3333, 3.0),
    (0.25, 1.1111, 2.0), (0.25, 1.2222, 2.25), (0.25, 1.4611, 2.5), (0.25, 1.6667, 2.75),
    (0.25, 1.8889, 3.0), (0.25, 2.3333, 3.25), (0.25, 0.7778, 1.75),
    (0.5, 1.2222, 2.0), (0.5, 1.4611, 2.5), (0.5, 1.8889, 3.0),
    (2.0, 1.2222, 3.0), (2.0, 1.4611, 3.0), (2.0, 1.8889, 3.0),
]
# (start, step, f) -> new value
ABSOLUTE_OTHER_STARTS = [
    (2.0, 1.0, 1.4611, 3.0), (2.0, 0.5, 1.4611, 3.5), (2.0, 0.25, 1.4611, 3.5), (2.0, 2.0, 1.4611, 4.0),
    (1.3, 1.0, 1.4611, 2.3), (1.3, 0.5, 1.4611, 2.8), (1.3, 0.25, 1.4611, 2.8), (1.3, 2.0, 1.4611, 3.3),
]
RELATIVE = [(1.0, 1.0, 1.4611, 1.0), (1.0, 0.25, 1.4611, 1.5), (1.5, 0.25, 1.4611, 2.25)]


def close(a, b, tol=1e-6):
    return abs(a - b) <= tol


def test_step_rule():
    bad = []
    for step, f, want in ABSOLUTE_FROM_1:
        got = ms.step_scale(1.0, f, 'ABSOLUTE', step)
        if not close(got, want):
            bad.append(("absolute", 1.0, step, f, got, want))
    for start, step, f, want in ABSOLUTE_OTHER_STARTS:
        got = ms.step_scale(start, f, 'ABSOLUTE', step)
        if not close(got, want):
            bad.append(("absolute", start, step, f, got, want))
    for start, step, f, want in RELATIVE:
        got = ms.step_scale(start, f, 'RELATIVE', step)
        if not close(got, want):
            bad.append(("relative", start, step, f, got, want))
    assert close(ms.step_scale(2.0, 1.4611, 'OFF'), 2.9222)
    assert not bad, bad


def _cube(scale=(1.0, 1.0, 1.0)):
    if bpy.context.object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.object
    ob.scale = scale
    for o in bpy.context.scene.objects:
        o.select_set(o == ob)
    bpy.context.view_layer.objects.active = ob
    bpy.context.view_layer.update()
    return ob


def _manip_op(mode, starts, length=100.0, step=None):
    """A Scale manipulator X-handle drag of ``length`` px per unit of change (``step``: the Scale tool's step value,
    else the one it starts with)."""
    return SimpleNamespace(_press=(0.0, 0.0), _mode='AXIS', _dir=(1.0, 0.0), _len=length, _depth0=1.0,
                           _depth_tip=1.0, _snap=mode, _starts=starts, _channels=(True, False, False), _clamp=False,
                           _step=ms.STEP if step is None else step)


def test_manipulator_drag_on_an_object():
    """X handle, a drag of 46.11 px (f = 1.4611) on sx 2 with the Scale tool's step 0.1: Absolute 2 + 1.5 = 3.5,
    Relative 2 × 1.5 = 3, Off 2.9222; the object's Scale gets that value."""
    want = {'ABSOLUTE': 3.5, 'RELATIVE': 3.0, 'OFF': 2.9222}
    bad = []
    for mode, value in want.items():
        ob = _cube((2.0, 1.0, 1.0))
        starts = ms.start_scales(bpy.context)
        assert starts == (2.0, 1.0, 1.0), starts
        op = _manip_op(mode, starts, step=0.1)
        fs = ms.drag_factors(op, 46.11, 0.0)
        ms.apply(bpy.context, fs[0], (True, False, False), 'GLOBAL', final=True, values=fs)
        if not close(ob.scale.x, value, 1e-4) or not close(ob.scale.y, 1.0):
            bad.append((mode, tuple(ob.scale), value))
    assert not bad, bad


def test_no_drag_changes_nothing():
    _cube((2.0, 1.0, 1.0))
    op = _manip_op('ABSOLUTE', ms.start_scales(bpy.context))
    assert ms.drag_factors(op, 0.0, 0.0) == (1.0, 1.0, 1.0)


def test_component_drag_steps_like_the_manipulator():
    """Components start at 1: the middle-mouse component Scale drag and the manipulator in Edit Mode give the same
    factor for the same free drag factor, in both modes."""
    ob = _cube()
    bpy.ops.object.mode_set(mode='EDIT')
    ts = bpy.context.scene.tool_settings
    rec = dict(bpy.context.scene.get(snap_align.STEP_PROP, {}))
    bad = []
    try:
        assert ms.start_scales(bpy.context) == (1.0, 1.0, 1.0)
        for mode in ('ABSOLUTE', 'RELATIVE'):
            bpy.context.scene[snap_align.STEP_PROP] = {**rec, 'RESIZE': mode}
            assert snap_align.step_kind(ts, 'RESIZE') == mode
            for f in (0.7778, 1.1111, 1.4611, 2.3333):
                manip = ms.drag_factors(_manip_op(mode, (1.0, 1.0, 1.0)), (f - 1.0) * 100.0, 0.0)[0]
                got = []
                fake = SimpleNamespace(_factor=f, _text='', _moved=True, _baseline_step=True, _step_held=False,
                                       _axis=0, value=[1.0, 1.0, 1.0],
                                       apply=lambda _c, factor: got.append(factor))
                area = SimpleNamespace(header_text_set=lambda *_a: None, tag_redraw=lambda: None)
                ctx = SimpleNamespace(tool_settings=ts, area=area)
                cs.ALLSET_OT_component_scale._update(fake, ctx, SimpleNamespace(ctrl=False))
                if not got or not close(got[0], manip, 1e-6):
                    bad.append((mode, f, got, manip))
    finally:
        bpy.context.scene[snap_align.STEP_PROP] = rec
        bpy.ops.object.mode_set(mode='OBJECT')
    assert not bad, bad
