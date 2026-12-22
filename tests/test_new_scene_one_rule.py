"""File > New Scene and maya.cmds file -new make the same scene (first_start.load_new_scene): the New Scene
Options' units and time and the startup cameras persp / top / front / side, like Maya."""
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
first_start = import_module(kit.MODULE + ".first_start")


def _state():
    sc = bpy.context.scene
    return (sorted(o.name for o in bpy.data.objects), sc.frame_start, sc.frame_end, sc.render.fps,
            sc.unit_settings.length_unit, round(sc.unit_settings.scale_length, 6))


def test_cmds_file_new_is_the_new_scene():
    first_start.new_maya_scene()
    menu = _state()
    assert {"persp", "top", "front", "side"} <= set(menu[0]), menu
    bpy.data.objects.new("leftover", None)
    assert cmds.file(new=True, f=True) == "untitled"
    script = _state()
    assert script == menu, (script, menu)


def test_cmds_file_new_uses_the_new_scene_options():
    seen = {}
    real = first_start.new_scene_options

    def options(options=None):
        seen["asked"] = True
        return real(options)
    first_start.new_scene_options = options
    try:
        cmds.file(new=True, f=True)
    finally:
        first_start.new_scene_options = real
    assert seen.get("asked"), "file -new reads the New Scene Options"
