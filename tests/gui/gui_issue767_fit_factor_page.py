"""#767 in a real UI: the Maya Preferences window's Cameras page shows the View Fit section with the Fit factor field
(the kit preference Frame Selected / Frame All use). Shot: the Cameras page."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, load_maya_layout, run, setup, step, view3d, win  # noqa: E402

SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")


def prefs_window():
    return import_module(MODULE + ".ui.marked_window").find_window(bpy.context, "PREFERENCES")


def redraw():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            a.tag_redraw()


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_open():
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.allset.menu_item(item="Windows/Settings/Preferences/Preferences")


@step
def s_cameras():
    check("the Preferences window opens", prefs_window() is not None)
    bpy.context.window_manager.allset_prefs_category = 'CAMERAS'
    redraw()


@step
def s_wait():
    redraw()


@step
def s_shot():
    w = prefs_window()
    if w is not None and SHOTS:
        with bpy.context.temp_override(window=w):
            bpy.ops.screen.screenshot(filepath=os.path.join(SHOTS, "gui_issue767_cameras_page.png"))
    p = import_module(MODULE + ".preferences").get()
    check(f"the Fit factor preference is 0.95 by default ({p.fit_factor})", abs(p.fit_factor - 0.95) < 1e-6)


run()
