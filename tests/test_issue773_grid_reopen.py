"""#773: Grid Options typed in a centimetre scene read the same after the file is saved and opened again, with
Maya units on or off, and after switching to Blender and back (they are the user's settings, not the file's)."""

import os
from importlib import import_module
from pathlib import Path

import bpy

import kit

ow = import_module(kit.MODULE + ".operators.option_windows")
preferences = import_module(kit.MODULE + ".preferences")
grid = import_module(kit.MODULE + ".ui.maya_grid")


def _window():
    return ow.find_path("Display/Grid")


def _shown():
    w = _window()
    s = grid.settings()
    return (round(ow.shown(w, "size", s["size"]), 4), round(ow.shown(w, "spacing", s["spacing"]), 4),
            s["divisions"])


def _cm_scene():
    us = bpy.context.scene.unit_settings
    us.system, us.length_unit, us.scale_length = 'METRIC', 'CENTIMETERS', 1.0


def _round_trip(name):
    target = Path(os.environ['BLENDER_USER_CONFIG']).parent / name
    bpy.ops.wm.save_as_mainfile(filepath=str(target))
    bpy.ops.wm.open_mainfile(filepath=str(target))


def _typed():
    res = bpy.ops.allset.opt_grid_options('EXEC_DEFAULT', size=1200.0, spacing=100.0, divisions=1)
    assert res == {'FINISHED'}, res
    assert _shown() == (1200.0, 100.0, 1), _shown()


def test_values_survive_save_and_reopen():
    ow.store("grid_options", None)
    try:
        _cm_scene()
        _typed()
        _round_trip("issue773_grid.blend")
        assert bpy.context.scene.unit_settings.length_unit == 'CENTIMETERS'
        assert _shown() == (1200.0, 100.0, 1), _shown()
    finally:
        ow.store("grid_options", None)


def test_values_survive_with_maya_units():
    prefs = preferences.get()
    ow.store("grid_options", None)
    try:
        prefs.maya_units = True
        _cm_scene()
        _typed()
        _round_trip("issue773_grid_units.blend")
        assert _shown() == (1200.0, 100.0, 1), _shown()
    finally:
        prefs.maya_units = False
        ow.store("grid_options", None)


def test_values_survive_switch_to_blender_and_back():
    prefs = preferences.get()
    ow.store("grid_options", None)
    try:
        _cm_scene()
        _typed()
        prefs.maya_mode = False
        _round_trip("issue773_grid_switch.blend")
        prefs.maya_mode = True
        assert _shown() == (1200.0, 100.0, 1), _shown()
    finally:
        prefs.maya_mode = True
        ow.store("grid_options", None)


def test_metre_working_unit_matches_blender_sizes():
    """The answer to #773: Working Units > Linear = meter makes a Maya length 1 one Blender unit (a Create cube is
    1 m), and the Preferences Save keeps the grid's numbers (12 m wide, lines every 5 m)."""
    units = import_module(kit.MODULE + ".operators.units")
    owd = import_module(kit.MODULE + ".operators.option_windows_display")
    ow.store("grid_options", None)
    try:
        _cm_scene()
        bpy.context.scene.unit_settings.length_unit = 'METERS'
        owd.keep_grid_numbers('CENTIMETERS', 'METERS')        # what Preferences > Save does
        assert abs(units.maya_unit(bpy.context.scene) - 1.0) < 1e-9
        assert _shown() == (12.0, 5.0, 5), _shown()
    finally:
        ow.store("grid_options", None)
        _cm_scene()
