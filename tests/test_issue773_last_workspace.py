"""#773: Blender starts in the Maya workspace used last, like Maya, also in one the user saved; a file opened in another
layout shows it too. GUI: tests/gui/gui_issue773_last_workspace.py."""

import os
from importlib import import_module

import bpy

import kit


def _m(name):
    return import_module(kit.MODULE + "." + name)


sw = _m("switch")
uw = _m("ui.user_workspaces")
wsm = _m("ui.workspaces")


def _win():
    return bpy.context.window_manager.windows[0]


def _reset():
    for name in uw.saved_names():
        os.remove(uw.path_of(name))
    _m("preferences").get().maya_workspace = ""
    bpy.ops.wm.read_homefile(use_factory_startup=True)


def _start():
    """Blender's startup file, then the new Maya scene the start hook opens. Returns the workspace it shows (with
    ``-b`` the window itself reads the old one until the next event)."""
    bpy.ops.wm.read_homefile(use_factory_startup=True)
    assert not sw.is_maya_workspace(_win().workspace)
    shown, prepare = [], sw._prepare_layout
    sw._prepare_layout = lambda _window, ws, fresh=False: shown.append(ws)
    try:
        _m("first_start").new_maya_scene()
    finally:
        sw._prepare_layout = prepare
    return shown[-1]


def test_first_start_is_maya_classic():
    _reset()
    assert sw.template_of(_start()) == "General"


def test_start_shows_the_last_maya_workspace():
    _reset()
    _start()
    wsm.activate(bpy.context, _win(), "Animation")
    _m("preferences").get().menu_set = "renderingMenuSet"
    assert sw.template_of(_start()) == "Animation"
    assert _m("preferences").get().menu_set == "renderingMenuSet", "the menu set picked later stays"
    wsm.activate(bpy.context, _win(), "General")
    assert sw.template_of(_start()) == "General"
    _reset()


def test_start_shows_a_saved_workspace():
    _reset()
    ws = _start()
    uw.save(bpy.context, ws, "Mine")
    assert sw.remembered_workspace() == "user:Mine", "saving makes it the current one"
    shown = _start()
    assert uw.user_name(shown) == "Mine" and shown.name == "Mine", shown.name
    # another workspace picked: that one; then the saved one again
    wsm.activate(bpy.context, _win(), "Rigging")
    assert sw.template_of(_start()) == "Rigging"
    uw.activate(bpy.context, _win(), "Mine")
    assert uw.user_name(_start()) == "Mine"
    # its file is gone: Maya Classic
    os.remove(uw.path_of("Mine"))
    assert sw.template_of(_start()) == "General"
    _reset()


def test_a_file_in_another_layout_shows_it():
    _reset()
    uw.save(bpy.context, _start(), "Mine")
    bpy.ops.wm.read_homefile(use_factory_startup=True)       # a file with Blender's workspaces only
    blender = _win().workspace.name
    ws = _m("ui.scene_carry").show_maya_layout(_win())
    assert uw.user_name(ws) == "Mine" and ws[sw.PREV_KEY] == blender, ws
    _reset()
    wsm.activate(bpy.context, _win(), "Animation")
    bpy.ops.wm.read_homefile(use_factory_startup=True)
    assert sw.template_of(_m("ui.scene_carry").show_maya_layout(_win())) == "Animation"
    _reset()
