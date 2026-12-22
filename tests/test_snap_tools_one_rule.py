"""Grid / curve / point snapping snaps the Move tool only, like Maya: Rotate and Scale drags never take those snaps,
only their own Step Snap, whichever entry turned the snap on (held X / C / V, the Status Line snap buttons, the
marking menu Snap item). One owner decides it for every drag: ``snap_align.tool_snap_kinds``."""

from importlib import import_module

import bpy

import kit


def _mod(name):
    return import_module(kit.MODULE + "." + name)


snap = _mod("operators.snap_align")
hold = _mod("operators.hold")
status_line = _mod("ui.status_line")
menus = _mod("marking.menus")
modal = _mod("marking.modal")
manip_move = _mod("operators.manip_move")
manip_rotate = _mod("operators.manip_rotate")


def _fresh(rotate_step=False):
    sc = bpy.context.scene
    sc.pop(snap.STEP_PROP, None)
    ts = sc.tool_settings
    ts.use_snap = False
    ts.snap_elements = {'INCREMENT'}
    ts.use_snap_grid_absolute = False
    for flag in snap.STEP_FLAGS.values():
        setattr(ts, flag, True)
    for kind in snap.STEP_FLAGS:
        snap.set_step_snap(ts, kind, 'OFF')
    if rotate_step:
        snap.set_step_snap(ts, 'ROTATE', 'RELATIVE')
    return ts


def _marking_vertex(ts):
    sub = menus.OPT_MOVE.radial["E"][1]
    _label, action = sub.radial["SE"]
    res = modal.run_action(bpy.context, action)
    assert res & {'FINISHED', 'RUNNING_MODAL'}, res


ENTRIES = {
    "Status Line Snap to grids": ("grid", lambda ts: status_line.toggle_snap(ts, "GRID")),
    "Status Line Snap to curves": ("curve", lambda ts: status_line.toggle_snap(ts, "CURVE")),
    "Status Line Snap to points": ("point", lambda ts: status_line.toggle_snap(ts, "POINT")),
    "marking menu Snap > Vertex": ("point", _marking_vertex),
    "held X": ("grid", lambda ts: hold.begin(ts, "grid")),
    "held C": ("curve", lambda ts: hold.begin(ts, "curve")),
    "held V": ("point", lambda ts: hold.begin(ts, "point")),
}


def _blender_rotate_scale_snap(ts):
    """What Blender's own rotate / scale would snap to (where the kit's drag doesn't run)."""
    on = ts.use_snap
    return {kind: on and getattr(ts, snap.STEP_FLAGS[kind]) and set(ts.snap_elements) - {'INCREMENT'}
            for kind in ('ROTATE', 'RESIZE')}


def _check(rotate_step):
    bad = []
    for name, (kind, entry) in ENTRIES.items():
        ts = _fresh(rotate_step)
        try:
            entry(ts)
            got = {k: snap.tool_snap_kinds(ts, k) for k in snap.STEP_FLAGS}
            # a held snap key leaves Rotate no snap at all
            want_rotate = {"step"} if rotate_step and not name.startswith("held") else set()
            if kind not in (got['TRANSLATE'] or ()):
                bad.append((name, "Move doesn't snap", got))
            if got['ROTATE'] != want_rotate or got['RESIZE'] != set():
                bad.append((name, "Rotate / Scale snap", got))
            if manip_move.snap_kinds(ts) != got['TRANSLATE'] or manip_rotate.snap_kinds(ts) != got['ROTATE']:
                bad.append((name, "a drag doesn't read the owner"))
            if not name.startswith("held"):
                # with its Step Snap off, Blender's own rotate / scale doesn't snap either
                blender = {k: v for k, v in _blender_rotate_scale_snap(ts).items()
                           if snap.step_snap_mode(ts, k) == 'OFF'}
                if any(blender.values()):
                    bad.append((name, "Blender's rotate / scale would snap", blender))
        finally:
            hold.end_all(ts)
    assert not bad, bad


def test_snaps_move_only():
    _check(rotate_step=False)


def test_rotate_keeps_only_its_own_step():
    _check(rotate_step=True)
    ts = _fresh(rotate_step=True)
    status_line.toggle_snap(ts, "GRID")
    assert snap.step_snap_mode(ts, 'ROTATE') == 'RELATIVE'
    assert snap.tool_snap_kinds(ts, 'ROTATE') == {"step"}
    assert "grid" in snap.tool_snap_kinds(ts, 'TRANSLATE')
    status_line.toggle_snap(ts, "GRID")
    assert snap.step_snap_mode(ts, 'ROTATE') == 'RELATIVE'
