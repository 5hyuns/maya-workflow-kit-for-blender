"""Opening a file without its window layout (Load UI off: the Open dialog's option, the Preferences setting, the script
command file -open with executeScriptNodes False) keeps the Maya layout whole in a real UI: the Status Line row and
the Shelf row stay the Status Line and the Shelf and draw what they drew before, for a file made in plain Blender and
one saved from the Maya layout, through every way to open. With Load UI on a file saved from the Maya layout brings
its own rows."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, load_maya_layout, run, setup, step, win, window_pixels  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TMP = os.path.join(ROOT, "tmp", os.environ.get("ALLSET_SANDBOX", "test_env"), "gui_open_scene_bars")
PLAIN = os.path.join(TMP, "plain_blender.blend")
KIT = os.path.join(TMP, "maya_layout.blend")
BARS = (".AllsetStrip", ".AllsetShelf")
C = {}


def mod(name):
    return import_module(MODULE + "." + name)


def bars():
    """Mask names of the two top Image Editors of the window (Status Line above the Shelf)."""
    rows = sorted((a for a in win().screen.areas if a.type == 'IMAGE_EDITOR'), key=lambda a: -a.y)[:2]
    return tuple(getattr(getattr(a.spaces.active, "mask", None), "name", None) for a in rows)


def bar_areas():
    strips = mod("ui.shelf_strip")
    return strips.strip_area(win().screen), strips.shelf_row_area(win().screen)


def bar_pixels():
    """The grey levels of the Status Line row and of the Shelf row as drawn now."""
    grey = window_pixels()
    out = []
    for area in bar_areas():
        if area is None:
            out.append(None)
            continue
        out.append(grey[area.y:area.y + area.height, area.x:area.x + area.width].copy())
    return out


def changed(before, now):
    """Share of a row's pixels that differ by more than 24 grey levels (1.0: the row is gone or resized)."""
    if before is None or now is None or before.shape != now.shape:
        return 1.0
    return float((abs(before - now) > 24).mean())


def redraw():
    for area in win().screen.areas:
        area.tag_redraw()


def wait():
    redraw()


def case(name, path, marker, opener):
    def s_open():
        opener(path)

    def s_check():
        areas = [(a.type, a.width, a.height) for a in win().screen.areas]
        check(f"{name}: the file's scene is open ({[o.name for o in bpy.data.objects][:4]})",
              marker in bpy.data.objects)
        check(f"{name}: the windows stayed ({len(areas)} areas)", areas == C["areas"])
        check(f"{name}: the Status Line and Shelf rows are still the kit's ({bars()})", bars() == BARS)
        check(f"{name}: the window shows a Maya workspace", mod("switch").is_maya_workspace(win().workspace))
        strip, shelf = (changed(b, n) for b, n in zip(C["pixels"], bar_pixels()))
        check(f"{name}: the Status Line draws what it drew before ({strip:.4f} of its pixels changed)", strip < 0.02)
        check(f"{name}: the Shelf draws what it drew before ({shelf:.4f} of its pixels changed)", shelf < 0.02)

    for fn in (s_open, wait, wait, s_check):
        step(fn)


def open_dialog_option(path):
    bpy.ops.wm.open_mainfile(filepath=path, load_ui=False)      # the Open dialog with Load UI unticked, Open Recent


def open_scene_owner(path):
    mod("operators.project").open_scene_file(path, load_ui=False)


def open_with_preference(path):
    prefs = bpy.context.preferences.filepaths                    # this run's own preferences (the sandbox)
    prefs.use_load_ui = False
    try:
        mod("operators.project").open_scene_file(path)           # File > Open Scene for the picked file
    finally:
        prefs.use_load_ui = True


def open_script(path):
    mod("command_line.cmds_shim").file(path, o=True, f=True, executeScriptNodes=False)


@step
def s_setup():
    setup()
    os.makedirs(TMP, exist_ok=True)
    bpy.ops.mesh.primitive_cone_add()
    bpy.context.active_object.name = "plainCone"
    bpy.ops.wm.save_as_mainfile(filepath=PLAIN, copy=True)        # Blender's own layout, no kit rows
    load_maya_layout()


step(wait)


@step
def s_kit_file():
    bpy.ops.mesh.primitive_torus_add()
    bpy.context.active_object.name = "kitTorus"
    bpy.ops.wm.save_as_mainfile(filepath=KIT, copy=True)          # saved from the Maya layout: holds the rows' marks
    bpy.ops.object.delete()


step(wait)
step(wait)


@step
def s_base():
    check(f"the Maya layout has its Status Line and Shelf rows ({bars()})", bars() == BARS)
    C["areas"] = [(a.type, a.width, a.height) for a in win().screen.areas]
    C["pixels"] = bar_pixels()
    strip, shelf = C["pixels"]
    check("both rows draw something (not one flat colour)",
          strip is not None and shelf is not None and strip.std() > 4 and shelf.std() > 4)


ENTRIES = (("Open dialog, Load UI off", open_dialog_option), ("Open Scene", open_scene_owner),
           ("Load UI off in Preferences", open_with_preference), ("script file -open", open_script))
for label, opener in ENTRIES:
    case(f"{label}, a plain Blender file", PLAIN, "plainCone", opener)
    case(f"{label}, a Maya layout file", KIT, "kitTorus", opener)


@step
def s_open_with_ui():
    bpy.ops.wm.open_mainfile(filepath=KIT, load_ui=True)


step(wait)
step(wait)


@step
def s_with_ui():
    check(f"Load UI on, a Maya layout file: its own rows come with it ({bars()})", bars() == BARS)
    strip, shelf = bar_areas()
    check("Load UI on: both rows are there", strip is not None and shelf is not None)


@step
def s_open_plain_again():
    open_dialog_option(PLAIN)


step(wait)
step(wait)


@step
def s_plain_again():
    check(f"after a file opened with its layout, a scene-only open still keeps the rows ({bars()})", bars() == BARS)
    strip, shelf = (changed(b, n) for b, n in zip(C["pixels"], bar_pixels()))
    check(f"the Status Line still draws ({strip:.4f} changed)", strip < 0.02)
    check(f"the Shelf still draws ({shelf:.4f} changed)", shelf < 0.02)


run()
