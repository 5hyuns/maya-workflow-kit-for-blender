"""#776: a file written while Quad Draw was on (the file Blender writes when it quits) opens with ordinary component
shading: the tool's Retopology overlay is turned off, a Retopology overlay the user set is kept."""

import os
from importlib import import_module

import bpy

import kit


def _views():
    return [s for scr in bpy.data.screens for a in scr.areas for s in a.spaces if s.type == 'VIEW_3D']


def test_tool_overlay_left_in_a_file_is_turned_off_on_load():
    views = _views()
    if len(views) < 2:
        raise kit.Skip("needs two 3D views in the start file")
    tool, user = views[0].overlay, views[1].overlay
    tool.show_retopology, tool.retopology_offset = True, 0.0          # as Quad Draw draws
    user.show_retopology, user.retopology_offset = True, 0.2          # the user's own Retopology overlay
    path = os.path.join(bpy.app.tempdir, "issue776_left.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
    bpy.ops.wm.open_mainfile(filepath=path, load_ui=True)
    views = _views()
    tool, user = views[0].overlay, views[1].overlay
    assert not tool.show_retopology, "the tool's overlay is off after loading"
    assert abs(tool.retopology_offset - 0.01) < 1e-6, tool.retopology_offset
    assert user.show_retopology and abs(user.retopology_offset - 0.2) < 1e-6, "the user's overlay is kept"


def test_original_values_of_a_left_overlay_are_retopology_off():
    st = import_module(f"{kit.MODULE}.operators.quad_draw_state")
    assert st._native(True, True, 0.0) == (False, True, 0.01)
    assert st._native(True, False, 0.2) == (True, False, 0.2)
    assert st._native(False, True, 0.0) == (False, True, 0.0)
