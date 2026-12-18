"""Shelf menu (gear) in a real UI: Load Shelf... and Save All Shelves... sit under Delete Shelf; Save All Shelves opens
a file browser with shelves.json and Load Shelf one that lists .json files. Screenshot with ALLSET_GUI_SHOTS."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, load_maya_layout, run, screenshot, setup, step, view3d, win  # noqa: E402

SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")
C = {}


def browser():
    for w in bpy.context.window_manager.windows:
        for area in w.screen.areas:
            if area.type == 'FILE_BROWSER' and area.spaces.active.params is not None:
                return area.spaces.active.params
    return None


def esc():
    ev('ESC', 'PRESS')
    ev('ESC', 'RELEASE')


@step
def s_setup():
    setup()
    load_maya_layout()


step(lambda: None)


@step
def s_menu():
    header = import_module(MODULE + ".ui.shelf_header")
    area, region = view3d()
    ev('MOUSEMOVE', 'NOTHING', x=region.x + 60, y=region.y + region.height - 60)
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.context.window_manager.popover(header.ALLSET_MT_shelf_settings.draw, ui_units_x=14)


step(lambda: None)


@step
def s_menu_shot():
    if SHOTS:
        screenshot(os.path.join(SHOTS, "gui_issue772_shelf_menu.png"))
    check("Load Shelf... can run", bpy.ops.allset.shelf_load.poll())
    check("Save All Shelves... can run", bpy.ops.allset.shelf_save_all.poll())
    esc()


step(lambda: None)


def open_op(op):
    def go():
        area, region = view3d()
        with bpy.context.temp_override(window=win(), area=area, region=region):
            op('INVOKE_DEFAULT')
    return go


step(open_op(lambda c: bpy.ops.allset.shelf_save_all(c)))
step(lambda: None)
step(lambda: None)


@step
def s_save_browser():
    p = browser()
    check(f"Save All Shelves opens a file browser with shelves.json ({p and p.filename})",
          p is not None and p.filename == "shelves.json")
    check(f"... it lists .json files ({p and p.filter_glob})", p is not None and p.filter_glob == "*.json")
    esc()


step(lambda: None)
step(lambda: None)
step(open_op(lambda c: bpy.ops.allset.shelf_load(c)))
step(lambda: None)
step(lambda: None)


@step
def s_load_browser():
    p = browser()
    check(f"Load Shelf opens a file browser listing .json files ({p and p.filter_glob})",
          p is not None and p.filter_glob == "*.json")
    esc()


step(lambda: None)
run()
