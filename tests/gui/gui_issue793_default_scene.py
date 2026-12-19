"""#793 in a real UI: New Scene Options > Enable default scene: the file's scene opens as a new untitled scene in the
Maya layout, with New Scene and when Blender starts (Start in Maya Layout); with Keep Maya Layout When Opening Files
off the file's own workspace shows; the option window opens with the path field."""

import os
import sys
import tempfile
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, load_maya_layout, run, screenshot, setup, step, win  # noqa: E402

GUI_TIMEOUT = 240
SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")
C = {}


def mod(name):
    return import_module(f"{MODULE}.{name}")


def wait(n=3):
    for i in range(n):
        def s_wait():
            pass
        s_wait.__name__ = f"s_wait_{i}"
        step(s_wait)


def is_maya():
    return mod("switch").is_maya_workspace(win().workspace)


def options(**values):
    ow = mod("operators.option_windows")
    window = ow.find_path("File/New Scene")
    ow.store(window.key, {**window.defaults(), **values} if values else None)


@step
def s_setup():
    setup()


@step
def s_file():
    """The user's own start file: Blender's workspaces and a cube."""
    folder = C["folder"] = tempfile.mkdtemp()
    check(f"Blender's own workspace to start with ({win().workspace.name})", not is_maya())
    bpy.ops.mesh.primitive_cube_add()
    bpy.context.object.name = "myCube"
    C["path"] = os.path.join(folder, "mine.blend")
    bpy.ops.wm.save_as_mainfile(filepath=C["path"])
    C["ws"] = win().workspace.name
    load_maya_layout()


wait()


@step
def s_new():
    check("the kit's scene", "myCube" not in bpy.data.objects)
    options(use_default_scene=True, default_scene=C["path"])
    mod("first_start").new_maya_scene()


wait()


@step
def s_opened():
    check("#793: New Scene has the default scene", "myCube" in bpy.data.objects)
    check(f"untitled ({bpy.data.filepath!r})", not bpy.data.filepath)
    check(f"in the Maya layout ({win().workspace.name})", is_maya())
    mod("first_start").new_maya_scene()


wait()


@step
def s_again():
    shown = [w.name for w in bpy.data.workspaces if mod("switch").is_maya_workspace(w)]
    check(f"#793: again, with one Maya workspace ({shown})", "myCube" in bpy.data.objects and is_maya() and len(shown) == 1)
    # Blender starting: its startup file, then the start hook
    bpy.ops.wm.read_homefile()


wait()


@step
def s_start():
    check("Blender's startup file", "myCube" not in bpy.data.objects)
    mod("preferences").get().start_in_maya_layout = True
    fs = mod("first_start")
    fs._armed[0] = True
    fs._on_load_post()


wait()


@step
def s_started():
    check("#793: Blender starts with the default scene", "myCube" in bpy.data.objects and not bpy.data.filepath)
    check(f"in the Maya layout ({win().workspace.name})", is_maya())
    mod("preferences").get().maya_layout_on_open = False
    bpy.ops.wm.read_homefile()


wait()


@step
def s_own_layout():
    mod("first_start").new_maya_scene()


wait()


@step
def s_own():
    check(f"#793: files keep their layout: the file's own workspace ({win().workspace.name})",
          "myCube" in bpy.data.objects and win().workspace.name == C["ws"])
    prefs = mod("preferences").get()
    prefs.property_unset("maya_layout_on_open")
    prefs.property_unset("start_in_maya_layout")
    options()
    mod("first_start").new_maya_scene()


wait()


@step
def s_window():
    check("the kit's scene after Reset Settings", "myCube" not in bpy.data.objects and is_maya())
    with bpy.context.temp_override(window=win()):
        bpy.ops.allset.opt_new_scene('INVOKE_DEFAULT')


wait()


@step
def s_shot():
    if SHOTS:
        screenshot(os.path.join(SHOTS, "issue793_options.png"))


run()
