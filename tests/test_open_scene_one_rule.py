"""Opening a scene, one rule for every entry, like Maya: File > Open Scene (Ctrl+O and the Status Line icon run the
same operator) and the script command file -open both go through ``project.open_scene_file``, so the file's window
layout comes with its scene and playback range; file -open with executeScriptNodes False keeps the windows."""
from importlib import import_module
import os
import tempfile

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
project = import_module(kit.MODULE + ".operators.project")


def _layout():
    return [a.type for a in bpy.context.window_manager.windows[0].screen.areas]


def _saved_scene():
    """A scene whose layout differs from the startup one (its first area is a Text Editor), playback 5 - 50."""
    bpy.ops.wm.read_homefile(app_template="", load_ui=True)
    start = _layout()
    bpy.context.window_manager.windows[0].screen.areas[0].type = 'TEXT_EDITOR'
    saved = _layout()
    assert saved != start, saved
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 5, 50
    path = os.path.join(tempfile.mkdtemp(), "open_scene_one_rule.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.read_homefile(app_template="", load_ui=True)
    assert _layout() == start and bpy.context.scene.frame_end != 50
    return path, start, saved


def _playback():
    scene = bpy.context.scene
    return scene.frame_start, scene.frame_end


def test_menu_and_script_share_the_owner():
    calls = []
    real = project.open_scene_file
    project.open_scene_file = lambda *a, **k: calls.append((a, k)) or {'CANCELLED'}
    try:
        bpy.ops.allset.open_scene('INVOKE_DEFAULT')        # File > Open Scene, Ctrl+O, the Status Line icon
        km = [k for k in kit.maya_kc().keymaps["Window"].keymap_items if k.type == 'O' and k.ctrl
              and not (k.shift or k.alt)]
        assert km and km[0].idname == "allset.open_scene", [k.idname for k in km]
    finally:
        project.open_scene_file = real
    assert len(calls) == 1 and calls[0][0] == () and "load_ui" not in calls[0][1], calls
    path, _start, _saved = _saved_scene()
    calls.clear()
    project.open_scene_file = lambda *a, **k: calls.append((a, k)) or real(*a, **k)
    try:
        cmds.file(path, o=True, f=True)
    finally:
        project.open_scene_file = real
    assert len(calls) == 1 and calls[0][0] == (path.replace("\\", "/"),), calls


def test_open_brings_the_file_layout_and_playback():
    path, _start, saved = _saved_scene()
    cmds.file(path, o=True, f=True)
    assert _layout() == saved, ("script file -open", _layout())
    assert _playback() == (5, 50), _playback()
    _saved_scene()
    project.open_scene_file(path)                            # what File > Open Scene runs for the picked file
    assert _layout() == saved, ("menu", _layout())
    assert _playback() == (5, 50), _playback()


def test_without_script_nodes_the_windows_stay():
    path, start, _saved = _saved_scene()
    cmds.file(path, o=True, f=True, executeScriptNodes=False)
    assert _layout() == start, _layout()


def test_load_ui_preference_decides_for_every_entry():
    prefs = bpy.context.preferences.filepaths
    path, start, _saved = _saved_scene()
    prefs.use_load_ui = False
    try:
        cmds.file(path, o=True, f=True)
        assert _layout() == start, ("script", _layout())
        _saved_scene()
        project.open_scene_file(path)
        assert _layout() == start, ("menu", _layout())
    finally:
        prefs.use_load_ui = True
