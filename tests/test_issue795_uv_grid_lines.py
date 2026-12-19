"""#795 / #796: while the kit's UV grid shows, Blender's own grid inside 0-1 lies on the same 0.1 lines; only an untouched
dynamic grid changes, and only the kit's change is undone (grid off, Maya mode off, saved files)."""

import os
import tempfile
from importlib import import_module

import bpy

import kit

grid = import_module(kit.MODULE + ".ui.uv_grid")


def _space():
    area = bpy.context.window.screen.areas[0]
    area.ui_type = 'UV'
    space = area.spaces.active
    grid._ours.clear()
    grid._pending.clear()
    space.uv_editor.grid_shape_source = 'DYNAMIC'
    space.uv_editor.custom_grid_subdivisions = (10, 10)
    return space


def _shape(space):
    return space.uv_editor.grid_shape_source, tuple(space.uv_editor.custom_grid_subdivisions)


def _follow(space, on):
    grid.follow(space, on)
    grid._apply_pending()


def test_rule():
    act = grid.shape_action
    assert act('DYNAMIC', (10, 10), False, True) is True
    assert act('FIXED', (4, 4), False, True) is None and act('PIXEL', (1, 1), False, True) is None
    assert act('DYNAMIC', (10, 10), False, False) is None
    assert act('FIXED', (10, 10), True, True) is None
    assert act('FIXED', (10, 10), True, False) is False
    assert act('FIXED', (4, 4), True, False) is None, "Move Step Snap set it since"
    assert act('DYNAMIC', (10, 10), True, True) is None, "the user chose the dynamic grid again"


def test_the_lines_agree_and_come_back():
    space = _space()
    space.uv_editor.custom_grid_subdivisions = (7, 3)
    _follow(space, True)
    assert _shape(space) == ('FIXED', (10, 10)), _shape(space)
    assert abs(grid.FINE - 1.0 / grid.LINES[0]) < 1e-9
    _follow(space, False)
    assert _shape(space) == ('DYNAMIC', (7, 3)), _shape(space)


def test_unregister_gives_back():
    space = _space()
    _follow(space, True)
    grid.restore()
    assert _shape(space)[0] == 'DYNAMIC' and not grid._ours


def test_a_saved_file_keeps_blenders_grid():
    space = _space()
    _follow(space, True)
    grid.save_pre()
    during = _shape(space)[0]
    grid.save_post()
    assert during == 'DYNAMIC' and _shape(space) == ('FIXED', (10, 10))
    path = os.path.join(tempfile.mkdtemp(dir=bpy.app.tempdir), "uv.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
    assert _shape(space) == ('FIXED', (10, 10)), "the open editor keeps the kit's lines after a save"
    grid.restore()


def test_grid_and_point_buttons_snap_uvs_too():
    """The Status Line's grid / point buttons set the UV Editor's snapping, the curve button doesn't."""
    buttons = import_module(kit.MODULE + ".ui.status_line_buttons")
    ts = bpy.context.scene.tool_settings
    ts.use_snap = ts.use_snap_uv = False
    ts.snap_uv_element = {'INCREMENT'}
    buttons.toggle_snap(ts, "GRID")
    assert ts.use_snap and ts.use_snap_uv and set(ts.snap_uv_element) == {'GRID'}, ts.snap_uv_element
    buttons.toggle_snap(ts, "POINT")
    assert set(ts.snap_uv_element) == {'GRID', 'VERTEX'}, ts.snap_uv_element
    buttons.toggle_snap(ts, "CURVE")
    assert set(ts.snap_uv_element) == {'GRID', 'VERTEX'}, ts.snap_uv_element
    for name in ("CURVE", "GRID", "POINT"):
        buttons.toggle_snap(ts, name)
    assert not ts.use_snap and not ts.use_snap_uv
    ts.snap_uv_element, ts.use_snap_uv = {'INCREMENT'}, True       # Move Step Snap in the UV Editor stays
    buttons.toggle_snap(ts, "GRID")
    buttons.toggle_snap(ts, "GRID")
    assert ts.use_snap_uv and set(ts.snap_uv_element) == {'INCREMENT'}, ts.snap_uv_element
    ts.use_snap_uv = False
