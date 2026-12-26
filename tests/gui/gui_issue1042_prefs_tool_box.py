"""#1042 in a real UI: the Preferences window's UI Elements page draws Tool Box as a check box like the Help Line row
above it. A click on it closes the Maya layout's Tool Box column, a second click docks it back.
Shot: the UI Elements page."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, _steps, check, load_maya_layout, run, setup, step, view3d, win  # noqa: E402

SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")
C = {"rows": {}}


def mod(name):
    return import_module(MODULE + name)


def prefs_window():
    return mod(".ui.marked_window").find_window(bpy.context, "PREFERENCES")


def page():
    w = prefs_window()
    area = max(w.screen.areas, key=lambda a: a.width * a.height)
    return w, area, next(r for r in area.regions if r.type == 'WINDOW')


def redraw():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            a.tag_redraw()


def column():
    return mod(".ui.toolbox_layouts").toolbox_area(win().screen)


def under_mouse():
    w, area, region = page()
    wm = bpy.context.window_manager
    wm.clipboard = ""
    try:
        with bpy.context.temp_override(window=w, screen=w.screen, area=area, region=region):
            bpy.ops.ui.copy_data_path_button(full_path=False)
    except RuntimeError:
        pass
    return wm.clipboard


def sweep():
    """Move the mouse down the page (one probe per tick) and keep the y of each check box row under its property
    name."""
    w, _area, region = page()
    state = C.setdefault("sweep", {"x": region.x + int(region.width * 0.6), "y": region.y + region.height - 6,
                                   "moved": False})
    if state["moved"]:
        name = under_mouse()
        if name:
            C["rows"].setdefault(name, []).append(state["y"])
        state["y"] -= 6
    if state["y"] < region.y + 40:
        return
    w.event_simulate(type='MOUSEMOVE', value='NOTHING', x=state["x"], y=state["y"])
    state["moved"] = True
    _steps.insert(0, sweep)


def point(name):
    ys = C["rows"][name]
    return C["sweep"]["x"], (ys[0] + ys[-1]) // 2


def hover(name):
    x, y = point(name)
    prefs_window().event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)


def click(name):
    x, y = point(name)
    w = prefs_window()
    w.event_simulate(type='LEFTMOUSE', value='PRESS', x=x, y=y)
    w.event_simulate(type='LEFTMOUSE', value='RELEASE', x=x, y=y)


def shot(name):
    if SHOTS:
        with bpy.context.temp_override(window=prefs_window()):
            bpy.ops.screen.screenshot(filepath=os.path.join(SHOTS, name))


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_open():
    check("the Maya layout has the Tool Box column", column() is not None)
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.allset.menu_item(item="Windows/Settings/Preferences/Preferences")


@step
def s_page():
    check("the Preferences window opens", prefs_window() is not None)
    bpy.context.window_manager.allset_prefs_category = 'UI_ELEMENTS'
    redraw()


@step
def s_wait():
    redraw()


step(sweep)


@step
def s_rows():
    rows = C["rows"]
    print("GUI rows", {k: (v[0], v[-1]) for k, v in rows.items()}, flush=True)
    # a kit preference row has no data path to copy; the Tool Box row is the window manager's check box
    check(f"the Tool Box row is a check box ({sorted(rows)})", "allset_prefs_toolbox" in rows)
    check("the Tool Box check box reads on", bpy.context.window_manager.allset_prefs_toolbox)
    shot("gui_issue1042_ui_elements.png")
    if "allset_prefs_toolbox" not in rows:
        _steps.clear()
        return
    hover("allset_prefs_toolbox")


@step
def s_click_off():
    click("allset_prefs_toolbox")


@step
def s_wait_off():
    redraw()


@step
def s_off():
    check("a click on the check box closes the Tool Box column", column() is None)
    check("the check box reads off", not bpy.context.window_manager.allset_prefs_toolbox)
    shot("gui_issue1042_ui_elements_off.png")
    hover("allset_prefs_toolbox")


@step
def s_click_on():
    click("allset_prefs_toolbox")


@step
def s_wait_on():
    redraw()


@step
def s_on():
    check("a second click docks the column back", column() is not None)
    check("the check box reads on again", bpy.context.window_manager.allset_prefs_toolbox)
    prefs = mod(".preferences").get()
    check("the Tool Settings Tab preference is off", not prefs.tool_settings_tab)
    with bpy.context.temp_override(window=prefs_window()):
        bpy.ops.allset.prefs_cancel()


run(interval=0.3)
