"""Issue #1049: a menu torn off by its dotted line, a panel torn off the dock and the Outliner torn off its column open
a window as tall as asked, also when that is more than half of the column it is taken from, and the column gets its
height back."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim  # noqa: E402
from sim import MODULE, check, load_maya_layout, run, setup, step, win  # noqa: E402

GUI_TIMEOUT = 300
C = {}
# the columns are about 690 px tall in the 900 px window: just below half, just above it, two thirds, close to the end
HEIGHTS = (300, 340, 350, 434, 557, 640)
SLACK = 6            # a split's border takes about 2 px


def mod(name):
    return import_module(MODULE + name)


def md():
    return mod(".ui.maya_dock")


def others():
    return [w for w in bpy.context.window_manager.windows if w != win()]


def areas():
    return sorted((a.type, a.x, a.y, a.width, a.height) for a in win().screen.areas)


def wait(n=1):
    sim._steps.extend([lambda: None] * n)


def close():
    for w in others():
        with bpy.context.temp_override(window=w):
            bpy.ops.wm.window_close()


def parts(direction, factor):
    """What ``window_places.split`` says about the two parts is where they are once laid out."""
    def go():
        C["areas"] = areas()
        area = max((a for a in win().screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
        C["size"] = (area.width, area.height)
        low, high, new = mod(".ui.window_places").split(win(), area, direction, factor)
        C["parts"] = (area.as_pointer(), low.as_pointer(), high.as_pointer(), new.as_pointer())

    def look():
        by = {a.as_pointer(): a for a in win().screen.areas}
        source, low, high, new = C["parts"]
        at, size = ((by[low].x, by[high].x), by[low].width) if direction == 'VERTICAL' else (
            (by[low].y, by[high].y), by[low].height)
        full = C["size"][0 if direction == 'VERTICAL' else 1]
        check(f"split {direction} at {factor}: the first part is left / below ({at}) and {size} of {full} px",
              at[0] < at[1] and abs(size - full * factor) <= SLACK)
        mod(".ui.window_places")._join_back(win(), [(source, new)])

    def after():
        check(f"split {direction} at {factor}: joined back", areas() == C["areas"])
    sim._steps.extend([go, lambda: None, look, lambda: None, after])


def with_height(module, height, act):
    """Run ``act`` with the content of the torn-off part ``height`` px tall."""
    old = module.content_height
    module.content_height = lambda *_a, **_k: height
    try:
        act()
    finally:
        module.content_height = old


def tear_menu(height, menu="Display"):
    with bpy.context.temp_override(window=win()):
        with_height(mod(".ui.maya_dock_menus"), height,
                    lambda: md().tear_menu(bpy.context, menu_id(menu), menu))


def menu_id(label):
    ms, tree = mod(".ui.menu_sets"), mod(".ui.menu_tree")
    return ms.menu_idname(next(name for name, m in tree.MENUS.items() if m[0] == label))


def tear_other(height):
    tear_menu(height, "File")


def tear_tab(height):
    bpy.context.window_manager.allset_dock = 'CHANNEL_BOX'       # tearing a tab off raises the next one
    stack = md().find_stack(win().screen)
    with bpy.context.temp_override(window=win(), screen=win().screen, area=stack):
        with_height(md(), height, lambda: md().tear_off(bpy.context, stack))


def tear_outliner(height):
    area = next(a for a in win().screen.areas if a.type == 'OUTLINER')
    with bpy.context.temp_override(window=win(), screen=win().screen, area=area):
        with_height(md(), height, lambda: md().tear_off(bpy.context, area))


def case(name, tear, height, whole=True):
    def go():
        C["areas"] = areas()
        tear(height)

    def raise_tab():
        bpy.context.window_manager.allset_dock = 'CHANNEL_BOX'   # as before the tear-off (tabs differ in width)

    def look():
        got = [w.height for w in others()]
        check(f"{name}: asked for {height} px, the window is {got}",
              len(got) == 1 and abs(got[0] - height) <= SLACK)
        close()

    def after():
        if whole:
            check(f"{name} {height}: the layout is as it was", areas() == C["areas"])
            if areas() != C["areas"]:
                print("was", C["areas"], "now", areas())
        else:
            check(f"{name} {height}: only the torn-off area left the layout",
                  len(areas()) == len(C["areas"]) - 1)
    sim._steps.extend([go, lambda: None, lambda: None, look, *([raise_tab] if whole else []), lambda: None, after])


def two_at_once(first, second, heights):
    """Two torn off in one go, before the first window is open: both windows open and the column is whole."""
    def go():
        C["areas"] = areas()
        first(heights[0])
        second(heights[1])

    def look():
        got = sorted(w.height for w in others())
        check(f"two torn off at once, asked for {heights}, the windows are {got}",
              len(got) == 2 and all(abs(g - h) <= SLACK for g, h in zip(got, sorted(heights))))
        close()

    def raise_tab():
        bpy.context.window_manager.allset_dock = 'CHANNEL_BOX'

    def after():
        check(f"two torn off at once {heights}: the layout is as it was", areas() == C["areas"])
    sim._steps.extend([go, *[lambda: None] * 3, look, raise_tab, lambda: None, after])


def real_menu():
    """The whole Heads Up Display menu (24 items) shows: its own height, no stand-in."""
    def go():
        C["areas"] = areas()
        with bpy.context.temp_override(window=win()):
            md().tear_menu(bpy.context, mod(".ui.menu_sets").SUBMENU_IDS["Display/Heads Up Display"], "HUD")

    def look():
        got = [w.height for w in others()]
        check(f"Heads Up Display torn off is as tall as its items ({got})",
              len(got) == 1 and got[0] >= 500 * sim.scale())
        check("... and the layout is as it was", areas() == C["areas"])
        close()
    sim._steps.extend([go, lambda: None, lambda: None, look, lambda: None])


def tear_tool_settings(height):
    area = next(a for a in win().screen.areas if mod(".ui.tool_dock").is_dock(a))
    with bpy.context.temp_override(window=win(), screen=win().screen, area=area):
        with_height(md(), height, lambda: md().tear_off(bpy.context, area))


def open_tool_settings():
    with bpy.context.temp_override(window=win()):
        mod(".ui.tool_dock").open_dock(bpy.context, win())


def reopen_outliner():
    with bpy.context.temp_override(window=win()):
        outliner = mod(".ui.maya_outliner")
        md().split_side(bpy.context, win(), 'LEFT', mod(".ui.maya_dock_roles").WIDTH, 'OUTLINER',
                        then=lambda new: outliner.setup(new.spaces.active))


def four_view():
    area = max((a for a in win().screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with bpy.context.temp_override(window=win(), screen=win().screen, area=area, region=region):
        bpy.ops.allset.toggle_quad_view()


@step
def s_setup():
    setup()
    load_maya_layout()


wait(4)


@step
def s_warm_up():
    """The first screen change after loading the layout fits its rows again, and the dock gets as wide as the tab that
    is raised when one is torn off: both happen once, before the comparisons."""
    bpy.ops.allset.keymap_activate()
    tear_tab(200)


wait(3)


@step
def s_cases():
    close()
    for direction in ('VERTICAL', 'HORIZONTAL'):
        for factor in (0.3, 0.5, 0.7):
            parts(direction, factor)
    for height in HEIGHTS:
        case("menu tear-off line", tear_menu, height)
        case("Channel Box handle", tear_tab, height)
    two_at_once(tear_menu, tear_other, (434, 450))
    two_at_once(tear_menu, tear_other, (210, 230))
    two_at_once(tear_menu, tear_other, (300, 640))
    two_at_once(tear_menu, tear_tab, (434, 300))
    real_menu()
    for height in (300, 434, 640):
        case("Outliner handle", tear_outliner, height, whole=False)
        sim._steps.extend([reopen_outliner, lambda: None, lambda: None])
    for height in (300, 434, 640):
        sim._steps.extend([open_tool_settings, lambda: None, lambda: None])
        case("Tool Settings handle", tear_tool_settings, height, whole=False)
    sim._steps.extend([four_view, lambda: None, lambda: None, lambda: None, lambda: check(
        "the four view is open", mod(".ui.four_view").is_four(win().screen))])
    for height in (300, 434, 640):
        case("four view, menu tear-off line", tear_menu, height)
        case("four view, Channel Box handle", tear_tab, height)


run(interval=0.25)
