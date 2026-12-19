# SPDX-License-Identifier: GPL-3.0-or-later
"""#793: File > New Scene Options > Enable default scene, like Maya: a new scene holds the scene of the file chosen
there, as an untitled file, with the units and time ranges of the options. Off, missing or not a .blend file: the kit's
own new scene."""

import os
import tempfile
from importlib import import_module

import bpy

import kit


def _m(name):
    return import_module(kit.MODULE + "." + name)


def _prefs():
    return bpy.context.preferences.addons[kit.MODULE].preferences


def _clean():
    _prefs().property_unset("new_scene_time")
    _prefs().option_settings = ""


def _make(folder):
    """A .blend file with a cube, metres, 5 - 77 and an image beside it ("//")."""
    _m("first_start").new_maya_scene()
    scene = bpy.context.scene
    scene.collection.objects.link(bpy.data.objects.new("myCube", bpy.data.meshes.new("myCubeShape")))
    scene.unit_settings.length_unit = 'METERS'
    scene.frame_start, scene.frame_end = 5, 77
    image = bpy.data.images.new("tex", 4, 4)
    image.filepath_raw = os.path.join(folder, "tex.png")
    image.file_format = 'PNG'
    image.save()
    image.use_fake_user = True
    path = os.path.join(folder, "my default.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    image.filepath = "//tex.png"
    bpy.ops.wm.save_mainfile()
    return path


def _store(**values):
    ow = _m("operators.option_windows")
    window = ow.find_path("File/New Scene")
    ow.store(window.key, {**window.defaults(), **values})


def test_new_scene_reads_the_default_scene():
    _clean()
    with tempfile.TemporaryDirectory() as folder:
        path = _make(folder)
        try:
            _store(use_default_scene=True, default_scene=path)
            for _ in range(2):
                _m("first_start").new_maya_scene()
                scene = bpy.context.scene
                assert "myCube" in bpy.data.objects, list(bpy.data.objects)
                assert bpy.data.filepath == "", bpy.data.filepath
                assert scene.unit_settings.length_unit == 'CENTIMETERS', scene.unit_settings.length_unit
                assert (scene.frame_start, scene.frame_end) == (1, 200), (scene.frame_start, scene.frame_end)
                assert sum(o.type == 'CAMERA' for o in bpy.data.objects) == 4, "the startup cameras aren't doubled"
                got = bpy.data.images["tex"].filepath
                assert os.path.normcase(got) == os.path.normcase(os.path.join(folder, "tex.png")), got
            _store(use_default_scene=False, default_scene=path)
            _m("first_start").new_maya_scene()
            assert "myCube" not in bpy.data.objects
        finally:
            _clean()
            _m("first_start").new_maya_scene()


def test_a_path_that_cannot_be_used_gives_the_kits_scene():
    _clean()
    with tempfile.TemporaryDirectory() as folder:
        broken = os.path.join(folder, "broken.blend")
        with open(broken, "wb") as f:
            f.write(b"not a blend file")
        text = os.path.join(folder, "scene.ma")
        open(text, "w").close()
        try:
            for path in (os.path.join(folder, "none.blend"), text, broken):
                _store(use_default_scene=True, default_scene=path)
                _m("first_start").new_maya_scene()
                assert "persp" in bpy.data.objects and "myCube" not in bpy.data.objects, path
                assert _m("command_line")._result["error"], path
        finally:
            _clean()
            _m("first_start").new_maya_scene()


def test_the_option_window():
    window = _m("operators.option_windows").find_path("File/New Scene")
    names = [f.name for f in window.fields]
    assert names[:2] == ["use_default_scene", "default_scene"], names
    assert "Enable default scene" not in window.missing
    off = window.defaults()
    assert not off["use_default_scene"] and not window.enabled(off, "default_scene")
    assert window.enabled({**off, "use_default_scene": True}, "default_scene") and window.enabled(off, "linear")
