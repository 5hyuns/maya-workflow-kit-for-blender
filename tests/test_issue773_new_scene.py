# SPDX-License-Identifier: GPL-3.0-or-later
"""#773, File > New Scene like Maya: it goes back to the New Scene Options' unit and the grid keeps the numbers given
(1200 / 100 stay 1200 / 100 after a scene worked in metres); a metre new scene is the centimetre one a hundred times as
big (views, startup cameras, grid), so a new cube is in front of the camera."""

from importlib import import_module

import bpy

import kit


def _m(name):
    return import_module(kit.MODULE + "." + name)


def _new(**options):
    ow = _m("operators.option_windows")
    values = {**ow.new_scene_values()[0], **options} if options else None
    _m("first_start").new_maya_scene(values)


def _grid():
    ow = _m("operators.option_windows")
    w, s = ow.find_path("Display/Grid"), _m("ui.maya_grid").settings()
    return round(ow.shown(w, "size", s["size"]), 4), round(ow.shown(w, "spacing", s["spacing"]), 4), s["divisions"]


def _unit():
    return bpy.context.scene.unit_settings.length_unit


def _save_unit(unit):
    """Preferences > Settings > Linear, Save."""
    before = _unit()
    bpy.context.scene.unit_settings.length_unit = unit
    _m("operators.option_windows_display").keep_grid_numbers(before, unit)


def _reset():
    _m("operators.option_windows").store("grid_options", None)
    _new()


def test_grid_numbers_stay_after_a_metre_scene():
    _reset()
    try:
        assert bpy.ops.allset.opt_grid_options('EXEC_DEFAULT', size=1200.0, spacing=100.0, divisions=10) == {'FINISHED'}
        _save_unit('METERS')
        assert _grid() == (1200.0, 100.0, 10), _grid()
        _new()
        assert _unit() == 'CENTIMETERS' and _grid() == (1200.0, 100.0, 10), (_unit(), _grid())
        _new()
        assert _grid() == (1200.0, 100.0, 10), _grid()
    finally:
        _reset()


def test_default_grid_after_a_metre_scene():
    _reset()
    try:
        _save_unit('METERS')
        _new()
        assert _grid() == (12.0, 5.0, 5), _grid()
    finally:
        _reset()


def test_options_applied_in_the_metre_scene():
    _reset()
    try:
        _save_unit('METERS')
        assert bpy.ops.allset.opt_grid_options('EXEC_DEFAULT', size=20.0, spacing=2.0, divisions=4) == {'FINISHED'}
        assert _grid() == (20.0, 2.0, 4), _grid()
        _new()
        assert _grid() == (20.0, 2.0, 4), _grid()
    finally:
        _reset()


def test_a_file_in_metres_leaves_the_grid_alone():
    """Opening a metre file and a new scene after it: the grid is as big as before (no numbers were given there)."""
    _reset()
    try:
        assert bpy.ops.allset.opt_grid_options('EXEC_DEFAULT', size=300.0, spacing=50.0, divisions=5) == {'FINISHED'}
        bpy.context.scene.unit_settings.length_unit = 'METERS'
        assert _grid() == (3.0, 0.5, 5), _grid()
        _new()
        assert _grid() == (300.0, 50.0, 5), _grid()
    finally:
        _reset()


def _views():
    ws = bpy.context.window_manager.windows[0].workspace
    return [s.region_3d.view_distance for a in ws.screens[0].areas for s in a.spaces if s.type == 'VIEW_3D']


def test_metre_new_scene_is_a_hundred_times_as_big():
    _reset()
    try:
        cm, persp = _views(), bpy.data.objects["persp"].matrix_world.translation.copy()
        _new(linear="meter")
        assert _unit() == 'METERS' and _grid() == (12.0, 5.0, 5), (_unit(), _grid())
        assert cm and len(cm) == len(_views())
        for a, b in zip(cm, _views()):
            assert abs(b / a - 100.0) < 1e-2, (a, b)
        got = bpy.data.objects["persp"].matrix_world.translation
        assert (got - persp * 100.0).length < 1e-2, (got, persp)
        assert abs(bpy.data.cameras["frontShape"].ortho_scale - 30.0) < 1e-4
        _new()
        assert _unit() == 'CENTIMETERS' and _grid() == (12.0, 5.0, 5)
        assert all(abs(a - b) < 1e-6 for a, b in zip(cm, _views()))
    finally:
        _reset()
