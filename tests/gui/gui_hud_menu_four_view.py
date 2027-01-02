"""Display > Heads Up Display > Poly Count with the four view open (#1050): the check box the menu shows is the one of
the 3D View a click on the item changes. The menu is opened over each panel and from the menu bar; the item is clicked
with the mouse."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim  # noqa: E402
from sim import MODULE, check, ev, load_maya_layout, run, screenshot, setup, step, view3d, win  # noqa: E402

GUI_TIMEOUT = 300
SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")
PATH = "Display/Heads Up Display/Poly Count"
ROW = 15              # Poly Count is the 15th item of the menu
C = {}


def mod(name):
    return import_module(MODULE + name)


def panels():
    """The four panels, left to right and bottom to top."""
    four = mod(".ui.four_view").block(win().screen)
    return sorted(four.values(), key=lambda a: (a.x, a.y))


def stats():
    return [a.spaces.active.overlay.show_stats for a in panels()]


def move(x, y):
    ev('MOUSEMOVE', 'NOTHING', x=round(x), y=round(y))


def click():
    ev('LEFTMOUSE', 'PRESS')
    ev('LEFTMOUSE', 'RELEASE')


def set_stats(on):
    for area, value in zip(panels(), on):
        area.spaces.active.overlay.show_stats = value


def drawn():
    """The check box Poly Count was last drawn with."""
    return C["drawn"].get(PATH)


def watch_draw():
    draw = mod(".ui.menu_item_draw")
    real = draw._picture
    C["drawn"] = {}

    def picture(path, icon_value):
        out = real(path, icon_value)
        C["drawn"][path] = out.get("icon")
        return out
    draw._picture = picture


def finish(name, on, k):
    """After the click: one panel changed (the ``k``-th; None = whichever the menu bar acts on), and the menu had shown
    that panel's state."""
    def look():
        now = stats()
        changed = [i for i in range(4) if now[i] != on[i]]
        check(f"{name}, statistics {on}: a click changes one panel ({changed})",
              len(changed) == 1 and (k is None or changed == [k]))
        want = {True: 'CHECKBOX_HLT', False: 'CHECKBOX_DEHLT'}
        check(f"{name}, statistics {on}: the menu showed that panel's state ({C['shown']})",
              len(changed) == 1 and C["shown"] == want[on[changed[0]]])
    return look


def aim():
    """Over the item's name; the menu was drawn by now."""
    C["shown"] = drawn()
    if SHOTS:
        screenshot(os.path.join(SHOTS, f"hud_four_view_{C['name']}.png"))
    check(f"{C['name']}: the menu is open", C["shown"] is not None and C["row"]() is not None)
    C["at"] = (C["label"], C["row"]() or 1)
    move(C["at"][0], C["at"][1] + 3)


def row_under_tear_line(x):
    """The y of the item in the menu open around ``x``: the menu's tear-off line is the one row of 18 dashes there."""
    import numpy as np
    a = sim.window_pixels()[:, round(x - 180 * sim.scale()):round(x + 40 * sim.scale())]
    for y in range(a.shape[0] - 1, 0, -1):
        edges = np.diff((a[y] > 120).astype(np.int8))
        ups, downs = np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)
        if len(ups) == len(downs) == 18 and np.ptp(downs - ups) <= 1 and np.ptp(np.diff(ups)) <= 1:
            return y - round(ROW * 20 * sim.scale())
    return None


CLICK = [aim, lambda: move(*C["at"]), click, lambda: None]


def over_panel(k, on):
    def go():
        set_stats(on)
        C["drawn"].clear()
        area = panels()[k]
        region = next(r for r in area.regions if r.type == 'WINDOW')
        C["name"] = f"panel{k}_{int(on[k])}"
        x, y = area.x + area.width // 2, area.y + area.height // 2
        C["label"] = x - 125 * sim.scale()        # the item's name, left of its option box mark
        C["row"] = lambda: row_under_tear_line(x)
        move(x, y)
        with bpy.context.temp_override(window=win(), screen=win().screen, area=area, region=region):
            bpy.ops.wm.call_menu(name=mod(".ui.menu_sets").SUBMENU_IDS["Display/Heads Up Display"])
    sim._steps.extend([go, lambda: None, *CLICK, finish(f"menu over panel {k}", on, k), lambda: None])


def from_menu_bar(on):
    """Display in the menu bar, then its second item, Heads Up Display, opens the submenu beside it."""
    def go():
        set_stats(on)
        C["drawn"].clear()
        C["name"] = f"menu_bar_{''.join(str(int(v)) for v in on)}"
        C["bar"] = (246 * sim.scale(), win().height - 13 * sim.scale())
        C["item"] = C["bar"][1] - 63 * sim.scale()          # under the tear-off line and Grid
        C["label"] = C["bar"][0] + 420 * sim.scale()
        C["row"] = lambda: round(C["item"] - ROW * 20 * sim.scale())      # the submenu's tear-off line is beside it
        move(*C["bar"])
    sim._steps.extend([
        go, click, lambda: None, lambda: move(C["bar"][0], C["item"] + 3), lambda: move(C["bar"][0], C["item"]),
        lambda: None, lambda: None, lambda: move(C["label"], C["item"]), *CLICK, finish("menu bar", on, None),
        lambda: None])


@step
def s_setup():
    setup()
    load_maya_layout()


sim._steps.extend([lambda: None] * 4)


@step
def s_four():
    area, region = view3d()
    with bpy.context.temp_override(window=win(), screen=win().screen, area=area, region=region):
        bpy.ops.allset.toggle_quad_view()


sim._steps.extend([lambda: None] * 4)


@step
def s_cases():
    check("the four view is open", len(panels()) == 4)
    watch_draw()
    for k in range(4):
        over_panel(k, [i == k for i in range(4)])
        over_panel(k, [i != k for i in range(4)])
    for k in range(4):
        from_menu_bar([i == k for i in range(4)])
    from_menu_bar([False] * 4)


run(interval=0.3)
