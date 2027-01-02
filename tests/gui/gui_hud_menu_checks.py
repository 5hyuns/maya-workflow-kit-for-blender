"""The items of Display > Heads Up Display show a check box in the menu and in its torn-off window, and it follows a
click on the item: the menu's picture changes on that row and on no other row (#1050)."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim  # noqa: E402
from sim import MODULE, check, ev, load_maya_layout, run, screenshot, setup, step, view3d, win  # noqa: E402

SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")
C = {}


def mod(name):
    return import_module(MODULE + name)


def others():
    return [w for w in bpy.context.window_manager.windows if w != win()]


def open_menu(name):
    def go():
        area, region = view3d()
        x, y = area.x + area.width // 2, area.y + area.height - 60
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
        with bpy.context.temp_override(window=win(), area=area, region=region):
            bpy.ops.wm.call_menu(name=mod(".ui.menu_sets").SUBMENU_IDS["Display/Heads Up Display"])

    def look():
        C[name] = sim.window_pixels(rgb=True)
        if SHOTS:
            screenshot(os.path.join(SHOTS, f"hud_menu_{name}.png"))
        ev('ESC', 'PRESS')
        ev('ESC', 'RELEASE')
    sim._steps.extend([go, lambda: None, look, lambda: None])


@step
def s_setup():
    setup()
    load_maya_layout()


sim._steps.extend([lambda: None] * 4)


def toggle():
    bpy.ops.allset.menu_item('INVOKE_DEFAULT', item="Display/Heads Up Display/Current Frame")


def compare():
    """The rows of the open menu that look different after Current Frame was turned on."""
    import numpy as np
    area, _region = view3d()
    x = area.x + area.width // 2
    reach = round(200 * sim.scale())          # the menu opens left of the pointer, its check boxes at the left
    a, b = (C[name][:, x - reach:x] for name in ("before", "after"))
    rows = np.flatnonzero(np.abs(a - b).max(axis=(1, 2)) > 24)
    tall = int(rows.max() - rows.min() + 1) if len(rows) else 0
    check(f"one item's check box changed, and nothing else in the menu ({tall} px)",
          4 <= tall <= round(20 * sim.scale()))


def torn():
    with bpy.context.temp_override(window=win()):
        mod(".ui.maya_dock").tear_menu(bpy.context, mod(".ui.menu_sets").SUBMENU_IDS["Display/Heads Up Display"],
                                       "Heads Up Display")


def torn_look():
    got = others()
    check(f"the menu is torn off ({len(got)})", len(got) == 1)
    for w in got:
        if SHOTS:
            with bpy.context.temp_override(window=w):
                bpy.ops.screen.screenshot(filepath=os.path.join(SHOTS, "hud_menu_torn.png"))
        with bpy.context.temp_override(window=w):
            bpy.ops.wm.window_close()


@step
def s_run():
    open_menu("before")
    sim._steps.append(toggle)
    open_menu("after")
    sim._steps.extend([compare, torn, lambda: None, lambda: None, torn_look, lambda: None])


run(interval=0.3)
