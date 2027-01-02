"""Issue #1049: a menu torn off by its dotted line opens where the menu is (left and top edge, as near as an area lets
it), torn off again it stays one window, and closed and torn off again it is at the menu's place, not at its last one.
Real clicks: menu bar, sub-menu, a menu called at the pointer, the menu bar of the UV Editor; single and four view."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim  # noqa: E402
from sim import MODULE, check, ev, load_maya_layout, run, setup, step, win  # noqa: E402

GUI_TIMEOUT = 300
SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")
C = {}
# the area each menu's left edge is over, or the nearest one wide enough for the menu: File is left of the Outliner
LEFTS = {"Mesh": lambda x: max(x, view().x), "Display": lambda x: view().x, "Heads": lambda x: x,
         "File": lambda x: next(a.x for a in win().screen.areas if a.type == 'OUTLINER')}
NEAR = 8             # px: a cut at an area's edge


def mod(name):
    return import_module(MODULE + name)


def others():
    return [w for w in bpy.context.window_manager.windows if w != win()]


def areas():
    return sorted((a.type, a.x, a.y, a.width, a.height) for a in win().screen.areas)


def close():
    for w in others():
        with bpy.context.temp_override(window=w):
            bpy.ops.wm.window_close()


def shot(name, window=None):
    if SHOTS:
        with bpy.context.temp_override(window=window or win()):
            bpy.ops.screen.screenshot(filepath=os.path.join(SHOTS, name + ".png"))


def view():
    return max((a for a in win().screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)


def unit():
    return mod(".ui.toolbar_fit").unit(bpy.context.preferences.system.ui_scale,
                                       bpy.context.preferences.system.pixel_size)


def bar():
    area = mod(".ui.status_line")._top_bars.get(win().as_pointer())
    return next(r for r in area.regions if r.type == 'HEADER')


def button_left(label):
    """(left, right) of a button of the Maya menu bar."""
    sl, ms = mod(".ui.status_line"), mod(".ui.menu_sets")
    names, _n = sl.shown_menus(win())
    labels = [getattr(bpy.types, ms.menu_idname(nm)).bl_label for nm in names]
    with bpy.context.temp_override(window=win()):
        widths, _f, _m = sl.menu_bar_widths(bpy.context, list(names), False)
    i = labels.index(label)
    left = bar().x + int(mod(".ui.option_click").LEAD_UNITS * unit()) + sum(widths[:i])
    return left, left + widths[i]


def row_y(k):
    """Window y of line ``k`` of a menu of the menu bar (0 = the dotted line)."""
    return bar().y - int(0.48 * unit()) - k * unit()


def click(x, y):
    ev('MOUSEMOVE', 'NOTHING', x=x - 2, y=y)
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
    ev('LEFTMOUSE', 'PRESS', x=x, y=y)
    ev('LEFTMOUSE', 'RELEASE', x=x, y=y)


def then(*fns):
    """Run ``fns`` as the next steps."""
    sim._steps[0:0] = list(fns)


def nothing():
    pass


def tear_from_bar(label):
    left, right = button_left(label)
    C["menu"] = (left, bar().y)
    then(lambda: click((left + right) // 2, bar().y + bar().height // 2), nothing,
         lambda: shot(f"1049_menu_{label.replace(' ', '_')}"),
         lambda: click(left + 5 * unit(), row_y(0)), nothing, nothing, nothing, nothing)


def tear_hud():
    """Display > Heads Up Display, the second line of Display."""
    left, right = button_left("Display")
    oc = mod(".ui.option_click")
    kids = [p for p, _it in mod(".ui.menu_sets").menu_rows(*oc._items_of("Display")[:2]) if p]
    k = 1 + kids.index("Display/Heads Up Display")
    sub_left = left + oc.width("Display", unit())
    C["menu"] = (sub_left, row_y(k) + unit() // 2)
    print("sub-menu line", k, "left", sub_left)
    then(lambda: click((left + right) // 2, bar().y + bar().height // 2), nothing,
         lambda: ev('MOUSEMOVE', 'NOTHING', x=left + 5 * unit(), y=row_y(k)),
         lambda: ev('MOUSEMOVE', 'NOTHING', x=left + 5 * unit() + 3, y=row_y(k)), nothing, nothing,
         lambda: shot("1049_menu_hud"),
         lambda: ev('MOUSEMOVE', 'NOTHING', x=sub_left + 2 * unit(), y=row_y(k)),
         lambda: click(sub_left + 5 * unit(), row_y(k)), nothing, nothing, nothing, nothing)


def found(name, near=NEAR):
    """One window more, its left edge on the menu's and its top at the menu's, or at the top of the view under it."""
    def look():
        got = others()
        shots = "1049_torn_" + "".join(ch if ch.isalnum() else "_" for ch in name)
        if got:
            shot(shots, got[-1])
        rects = [(w.x - win().x, w.y - win().y + w.height, w.width, w.height) for w in got]
        left, top = C["menu"]
        views = [a for a in win().screen.areas if a.type == 'VIEW_3D' and a.width > 200]
        low, high = min(a.y for a in views), max(a.y + a.height for a in views)
        want_top = min(top, high) if not rects else max(min(top, high), low + rects[-1][3])     # all of it inside
        want_left = LEFTS[name.split()[0]](left)
        print("PLACE", name, "menu", C["menu"], "views", (low, high), "got", rects)
        check(f"{name}: one window ({rects})", len(rects) == 1)
        if rects:
            x, y, _w, _h = rects[-1]
            check(f"{name}: left {x}, the menu's is {want_left}", abs(x - want_left) <= near)
            check(f"{name}: top {y}, the menu's is {want_top}", abs(y - want_top) <= near)
        check(f"{name}: the layout is as it was", areas() == C["areas"])
    return look


def remember_layout():
    C["areas"] = areas()


@step
def s_setup():
    setup()
    load_maya_layout()


for _ in range(4):
    step(nothing)


@step
def s_ready():
    bpy.ops.allset.keymap_activate()
    bpy.context.preferences.view.show_tooltips = False
    mod(".ui.status_line").redraw_top_bars()
    for w in win().screen.areas:
        print("AREA", w.type, w.x, w.y, w.width, w.height)


for _ in range(3):
    step(nothing)
step(remember_layout)
for _label in ("Mesh", "Display", "File"):
    step(lambda label=_label: tear_from_bar(label))
    step(found(_label))
    if _label != "Mesh":
        step(close)
        step(nothing)
        continue
    step(lambda: tear_from_bar("Mesh"))
    step(found("Mesh again while it is open"))
    step(close)
    step(nothing)
step(tear_hud)
step(found("Heads Up Display"))
step(close)
step(nothing)


def dashes(x0, x1):
    """(left, y) of the dotted line of the menu open between ``x0`` and ``x1``: the one row of 18 dashes there."""
    import numpy as np
    x0 = max(0, round(x0))
    a = sim.window_pixels()[:, x0:round(x1)]
    for y in range(a.shape[0] - 1, 0, -1):
        edges = np.diff((a[y] > 120).astype(np.int8))
        ups, downs = np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)
        if len(ups) == len(downs) == 18 and np.ptp(downs - ups) <= 1 and np.ptp(np.diff(ups)) <= 1:
            return x0 + int(ups[0]), y
    return None


def tear_called(name, area, x, y, noted=None):
    """The menu ``name`` called at the pointer over ``area``; ``noted``: the label the hotbox tells the kit."""
    def call():
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with bpy.context.temp_override(window=win(), area=area, region=region):
            if noted:
                mod(".ui.option_click").note_called(bpy.context, noted, x)
            bpy.ops.wm.call_menu(name=name)

    def aim():
        shot("1049_called_" + name)
        got = dashes(x - 260 * sim.scale(), x + 160 * sim.scale())
        check(f"{name}: the menu is open ({got})", got is not None)
        C["dash"] = got or (x, y)
        # the menu's edge is TEXT_UNITS left of its texts, its top half a line above the dotted one
        C["menu"] = (round(C["dash"][0] - mod(".ui.option_click").TEXT_UNITS * unit()), C["dash"][1] + unit() // 2)

    def hit():
        # the middle of the dotted line, as wide as the tear line's text
        ms = mod(".ui.menu_sets")
        wide = ms.text_width(mod(".ui.maya_dock").TEAR_LINE, ms.font_size())
        click(round(C["dash"][0] + wide / 2), C["dash"][1])
    then(call, nothing, aim, hit, nothing, nothing, nothing, nothing, nothing, nothing)


def called(label, menu, where, noted=None, keep=False):
    def go():
        area = where()
        C["areas"] = areas()
        tear_called(menu(), area, area.x + area.width // 2, area.y + area.height * 3 // 5, noted)
    step(go)
    step(lambda: found(label, near=unit() // 2 + 4)())
    if keep:
        return
    step(close)
    step(nothing)


def exact():
    """Inside the view the window's left and top edges are the menu's."""
    LEFTS.update({"Called": lambda x: x, "UV": lambda x: x, "Four": lambda x: x})


def menu_named(label):
    ms, tree = mod(".ui.menu_sets"), mod(".ui.menu_tree")
    return ms.menu_idname(next(name for name, m in tree.MENUS.items() if m[0] == label))


step(exact)
called("Called at the pointer: Mesh", lambda: menu_named("Mesh"), view, "Mesh", keep=True)
step(lambda: tear_from_bar("Mesh"))
step(found("Mesh from the menu bar while its window is open elsewhere"))
step(close)
step(nothing)
called("Called at the pointer: a menu not opened by the hotbox", lambda: menu_named("Mesh"), view)
called("UV Editor > Textures", lambda: mod(".ui.menu_tree").editor_menu_idname("UV Editor", 0), view)


@step
def s_four():
    area = view()
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with bpy.context.temp_override(window=win(), screen=win().screen, area=area, region=region):
        bpy.ops.allset.toggle_quad_view()


for _ in range(5):
    step(nothing)
step(lambda: check("the four view is open", mod(".ui.four_view").is_four(win().screen)))


def lowest_right():
    """A panel of the lower row: the menu called there reaches over the panels' borders."""
    return max(mod(".ui.four_view").block(win().screen).values(), key=lambda a: (a.x, -a.y))


called("Four view, called at the pointer: Mesh", lambda: menu_named("Mesh"), lowest_right, "Mesh")
run(interval=0.25)
