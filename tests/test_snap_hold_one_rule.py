"""Held snap keys and the Rotate / Scale tools' own Step Snap, like Maya:
- X (grid), C (curve) and V (point) held change nothing for a Rotate or Scale drag: each keeps its own Step Snap,
  on or off;
- J held flips the tool's own Step Snap while held (off -> on, on -> off) for Move, Rotate and Scale.
Every drag reads it from one place (``snap_align.tool_snap_kinds`` / ``step_snap_mode`` / ``stepping``): the Rotate
and Scale manipulator drags, the component Scale drag, the live-surface Move and Blender's own rotate / resize where
the kit's drag doesn't run (the tool settings while the key is held)."""
from importlib import import_module

import bpy

import kit

hold = import_module(kit.MODULE + ".operators.hold")
snap_align = import_module(kit.MODULE + ".operators.snap_align")
manip_move = import_module(kit.MODULE + ".operators.manip_move")
manip_rotate = import_module(kit.MODULE + ".operators.manip_rotate")

FLAG = {'TRANSLATE': "use_snap_translate", 'ROTATE': "use_snap_rotate", 'RESIZE': "use_snap_scale"}


def _reset(own_on):
    """Blender's start snap settings, then the tools in ``own_on`` get their Step Snap on (the tool setting)."""
    ts = bpy.context.scene.tool_settings
    hold.end_all(ts)
    scene = bpy.context.scene
    if snap_align.STEP_PROP in scene:
        del scene[snap_align.STEP_PROP]
    ts.use_snap = False
    ts.snap_elements = {'INCREMENT'}
    ts.use_snap_translate = ts.use_snap_rotate = ts.use_snap_scale = True
    for kind in ('TRANSLATE', 'ROTATE', 'RESIZE'):
        snap_align.set_step_snap(ts, kind, 'RELATIVE' if kind in own_on else 'OFF')
    return ts


def _hold_key(key):
    """The hold name the 3D View key ``key`` starts (X / C / V / J)."""
    return manip_move.HOLD_KEYS[key]


def _entries(kind):
    """entry -> function(ts) = the drag steps now."""
    def blender(ts):
        return bool(ts.use_snap and 'INCREMENT' in ts.snap_elements and getattr(ts, FLAG[kind]))

    def step_state(ts):
        return snap_align.stepping(*reversed(hold.step_state(ts, kind)))
    if kind == 'ROTATE':
        return {"Rotate manipulator drag": lambda ts: "step" in (manip_rotate.snap_kinds(ts) or set()),
                "Blender's rotate": blender}
    if kind == 'RESIZE':
        return {"Scale manipulator drag": lambda ts: snap_align.step_snap_mode(ts, 'RESIZE') != 'OFF',
                "component Scale drag": step_state,
                "Blender's resize": blender}
    return {"Move manipulator drag": lambda ts: "step" in (manip_move.snap_kinds(ts) or set()),
            "live-surface Move": step_state}


def _check(kind, own, keys, want):
    ts = _reset({kind} if own else set())
    names = [_hold_key(k) for k in keys]
    for n in names:
        hold.begin(ts, n)
    try:
        got = {name: f(ts) for name, f in _entries(kind).items()}
    finally:
        for n in names:
            hold.end(ts, n)
    after = {name: f(ts) for name, f in _entries(kind).items()}
    bad = []
    if any(v != want for v in got.values()):
        bad.append((kind, own, keys, "held", got, want))
    if any(v != own for v in after.values()):
        bad.append((kind, own, keys, "after the release", after, own))
    return bad


def test_x_c_v_leave_rotate_and_scale_steps_alone():
    bad = []
    for kind in ('ROTATE', 'RESIZE'):
        for own in (False, True):
            for keys in ((), ('X',), ('C',), ('V',), ('X', 'V')):
                bad += _check(kind, own, keys, own)
    assert not bad, bad


def test_j_flips_the_tools_own_step_snap():
    bad = []
    for kind in ('TRANSLATE', 'ROTATE', 'RESIZE'):
        for own in (False, True):
            bad += _check(kind, own, ('J',), not own)
    for kind in ('ROTATE', 'RESIZE'):
        for own in (False, True):
            bad += _check(kind, own, ('X', 'J'), not own)
    assert not bad, bad


def test_x_still_snaps_a_move_to_the_grid():
    for own in (False, True):
        ts = _reset({'TRANSLATE'} if own else set())
        hold.begin(ts, _hold_key('X'))
        try:
            kinds = manip_move.snap_kinds(ts)
        finally:
            hold.end(ts, _hold_key('X'))
        assert kinds == {"grid"}, (own, kinds)
