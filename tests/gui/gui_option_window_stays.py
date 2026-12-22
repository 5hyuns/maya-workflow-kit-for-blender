"""Like Maya, a menu item's option box is a window that stays open: a click outside it (in the 3D View) leaves it
open, and only Close (or its command button) closes it. The menu, the shelf and the marking menu open the same
window, and asking for it again while it is open brings that one to the front."""
import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, run, setup, step, view3d, win  # noqa: E402

KEY = "apply_color"
PATH = "Mesh Display/Apply Color"
C = {}


def mod(name):
    return import_module(MODULE + '.' + name)


def main_context():
    area, region = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=region)


def options():
    return mod('ui.option_editor').find(bpy.context, KEY)


def wait(n=6):
    for _i in range(n):
        step(lambda: None)


@step
def s_setup():
    setup()
    check("option boxes open in a window by default", mod('preferences').get().option_boxes_floating)
    with main_context():
        bpy.ops.allset.menu_option_box(item=PATH)


wait()


@step
def s_opened():
    check("Apply Color's option box opens its own window", options() is not None and options() != win())
    C["windows"] = len(bpy.context.window_manager.windows)
    area, region = view3d()
    x, y = region.x + region.width // 3, region.y + region.height // 3
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
    ev('LEFTMOUSE', 'PRESS', x=x, y=y)
    ev('LEFTMOUSE', 'RELEASE', x=x, y=y)


wait(3)


@step
def s_clicked_outside():
    check("a click in the 3D View leaves the option window open", options() is not None)
    # the marking menu's option box: the same window, brought to the front, not a second one
    with main_context():
        mod('marking.modal').run_action(bpy.context, ("item", PATH), option=True)


wait()


@step
def s_again():
    check("asking again keeps one option window", options() is not None
          and len(bpy.context.window_manager.windows) == C["windows"])
    window = options()
    area = window.screen.areas[0]
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with bpy.context.temp_override(window=window, area=area, region=region):
        bpy.ops.allset.option_editor_action(action='CLOSE')


wait(3)


@step
def s_closed():
    check("Close closes it", options() is None)


run()
