# SPDX-License-Identifier: GPL-3.0-or-later
"""#935: Grid Options kept by an older version without the linear unit their numbers were given in. Grown default
numbers (1200 / 500 = 12 / 5 given in metres) read as given in that unit, so a new centimetre scene shows the
12 / 5 grid again; other numbers read as given in centimetres. The unit is kept with them from then on."""

import json
from importlib import import_module

import bpy

import kit


def _m(name):
    return import_module(kit.MODULE + "." + name)


ow = _m("operators.option_windows")
owd = _m("operators.option_windows_display")
preferences = _m("preferences")


def _grid():
    w, s = ow.find_path("Display/Grid"), _m("ui.maya_grid").settings()
    return round(ow.shown(w, "size", s["size"]), 4), round(ow.shown(w, "spacing", s["spacing"]), 4), s["divisions"]


def _new(**options):
    values = {**ow.new_scene_values()[0], **options} if options else None
    _m("first_start").new_maya_scene(values)


def _kept_raw():
    return json.loads(preferences.get().option_settings or "{}").get(owd.KEY)


def _legacy(grid, axes=True):
    """Preferences as an older version saved them: the grid without its linear unit."""
    data = {owd.KEY: grid}
    if axes:
        data[ow.AXES_KEY] = _m("operators.scene_axes").VERSION
    preferences.get().option_settings = json.dumps(data)


def _reset():
    ow.store(owd.KEY, None)
    _new()


def test_grown_default_grid_comes_back_in_a_centimetre_scene():
    """The reported preferences: 1200 / 500 / 5 with no unit; New Scene in centimetres shows 12 / 5 / 5, kept."""
    for axes in (True, False):
        _reset()
        try:
            _legacy({"size": 1200, "spacing": 500, "divisions": 5}, axes)
            assert ow.saved(owd.KEY)[owd.UNIT] == 'METERS', ow.saved(owd.KEY)
            _new()
            assert bpy.context.scene.unit_settings.length_unit == 'CENTIMETERS'
            assert _grid() == (12.0, 5.0, 5), _grid()
            kept = _kept_raw()
            assert kept[owd.UNIT] == 'CENTIMETERS', kept
            _new()
            assert _grid() == (12.0, 5.0, 5), _grid()
        finally:
            _reset()


def test_grown_default_grid_in_a_metre_scene():
    """The same preferences and a New Scene in metres: 12 / 5 metres, as given."""
    _reset()
    try:
        _legacy({"size": 1200, "spacing": 500, "divisions": 5})
        _new(linear="meter")
        assert bpy.context.scene.unit_settings.length_unit == 'METERS' and _grid() == (12.0, 5.0, 5), _grid()
        _new()
        assert _grid() == (12.0, 5.0, 5), _grid()
    finally:
        _reset()


def test_other_numbers_read_as_centimetres():
    _reset()
    try:
        _legacy({"size": 300, "spacing": 50, "divisions": 4})
        assert ow.saved(owd.KEY)[owd.UNIT] == 'CENTIMETERS', ow.saved(owd.KEY)
        _new()
        assert _grid() == (300.0, 50.0, 4), _grid()
        assert _kept_raw()[owd.UNIT] == 'CENTIMETERS', _kept_raw()
    finally:
        _reset()


def test_options_applied_first_in_a_metre_file_keep_their_unit():
    """Nothing kept yet, Grid Options applied in a scene in metres: the numbers are kept with metres, so a new
    centimetre scene shows the numbers given."""
    _reset()
    try:
        bpy.context.scene.unit_settings.length_unit = 'METERS'
        assert bpy.ops.allset.opt_grid_options('EXEC_DEFAULT', size=20.0, spacing=2.0, divisions=4) == {'FINISHED'}
        assert _kept_raw()[owd.UNIT] == 'METERS', _kept_raw()
        _new()
        assert _grid() == (20.0, 2.0, 4), _grid()
    finally:
        _reset()
