"""Shelf clicks with real timing, like Maya: a click on Polygon Cube makes the cube a moment after the click;
a quick double-click opens only Polygon Cube Options (no cube); a second click after the cube appeared opens the
options beside it; a double-click on Create Locator (no double-click command) makes two locators."""

import os
import sys
import time
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim  # noqa: E402
from sim import MODULE, check, ev, load_maya_layout, run, scale, setup, step, win  # noqa: E402

C = {"calls": []}
shelf = import_module(f"{MODULE}.ui.shelf")
CUBE = "Create/Polygon Primitives/Cube"


def redraw():
    for a in win().screen.areas:
        a.tag_redraw()


def row_region():
    area = shelf.shelf_row_area(win().screen)
    return next(r for r in area.regions if r.type == 'WINDOW')


def icon_centre(label):
    _cur, buttons = shelf.icon_buttons(bpy.context)
    slot = next(k for k, b in enumerate(buttons) if b[1] == label)
    r = row_region()
    x, y, size = shelf.icon_rect(r, slot, scale())
    return round(r.x + x + size / 2), round(r.y + y + size / 2)


def meshes():
    return len([o for o in bpy.data.objects if o.type == 'MESH'])


def click():
    x, y = C["at"]
    ev('LEFTMOUSE', 'PRESS', x=x, y=y)
    ev('LEFTMOUSE', 'RELEASE', x=x, y=y)
    C["t"] = time.monotonic()


def wait(seconds):
    """A step that holds the queue until ``seconds`` after the last click."""
    def hold():
        if time.monotonic() - C["t"] < seconds:
            sim._steps.insert(0, hold)
    step(hold)


def close_box():
    ev('ESC', 'PRESS', x=win().width // 2, y=win().height // 2)
    ev('ESC', 'RELEASE', x=win().width // 2, y=win().height // 2)


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_scene():
    cls = import_module(f"{MODULE}.ui.menu_sets").ALLSET_OT_menu_option_box
    orig = cls.execute

    def execute(self, context):
        C["calls"].append(self.item)
        return orig(self, context)
    cls.execute = execute
    bpy.context.preferences.inputs.mouse_double_click_time = 500      # room for a second click after the run
    for o in list(bpy.data.objects):
        if o.type in {'MESH', 'EMPTY'}:
            bpy.data.objects.remove(o)
    bpy.ops.allset.shelf_select(shelf="Polygons")
    shelf._row.clear()
    redraw()


step(redraw)


@step
def s_hover():
    C["at"] = icon_centre("Polygon Cube")
    ev('MOUSEMOVE', 'NOTHING', x=C["at"][0], y=C["at"][1])
    redraw()


@step
def s_click():
    shelf._last_click.clear()
    click()


@step
def s_right_after():
    dt = time.monotonic() - C["t"]
    check(f"no cube right after the click ({dt:.2f} s, {meshes()} cubes)", meshes() == 0 or dt >= shelf.RUN_DELAY_S)
    check("the click's run waits", bool(shelf._pending) or dt >= shelf.RUN_DELAY_S)


wait(0.7)


@step
def s_after_delay():
    check(f"one cube after the delay ({meshes()})", meshes() == 1)
    check(f"no option box ({C['calls']})", C["calls"] == [])
    shelf._last_click.clear()
    click()
    click()                     # a quick double-click


wait(0.7)


@step
def s_after_quick_double():
    check(f"a quick double-click makes no cube ({meshes()} in all)", meshes() == 1)
    check(f"... and opens Polygon Cube Options ({C['calls']})", C["calls"] == [CUBE])
    close_box()


@step
def s_slow_first():
    shelf._last_click.clear()
    click()


wait(0.33)


@step
def s_slow_second():
    check(f"the first click ran before the second ({meshes()} cubes)", meshes() == 2)
    dt = time.monotonic() - C["t"]
    click()
    C["gap"] = dt


wait(0.7)


@step
def s_after_slow_double():
    check(f"a second click after the run ({C['gap']:.2f} s) keeps the cube ({meshes()})", meshes() == 2)
    check(f"... and opens the options beside it ({C['calls']})", C["calls"] == [CUBE, CUBE])
    close_box()
    bpy.ops.allset.shelf_select(shelf="Rigging")
    shelf._row.clear()
    redraw()


step(redraw)


@step
def s_locator_hover():
    C["at"] = icon_centre("Create Locator")
    ev('MOUSEMOVE', 'NOTHING', x=C["at"][0], y=C["at"][1])
    redraw()


@step
def s_locator_double():
    shelf._last_click.clear()
    C["empties"] = len([o for o in bpy.data.objects if o.type == 'EMPTY'])
    click()


@step
def s_locator_second():
    n = len([o for o in bpy.data.objects if o.type == 'EMPTY'])
    dt = time.monotonic() - C["t"]
    check(f"Create Locator runs at the click ({n - C['empties']} after {dt:.2f} s)",
          n - C["empties"] == 1 and dt < shelf.RUN_DELAY_S)
    click()


wait(0.7)


@step
def s_locator_after():
    n = len([o for o in bpy.data.objects if o.type == 'EMPTY']) - C["empties"]
    check(f"a double-click on Create Locator makes two locators ({n})", n == 2)
    check(f"... and no option box ({C['calls']})", C["calls"] == [CUBE, CUBE])


run(interval=0.05)
