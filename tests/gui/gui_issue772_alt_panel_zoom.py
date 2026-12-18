"""Alt + a mouse button or the wheel over the Outliner and the Channel Box never zooms (rescales) them, like Maya:
Alt+LMB / MMB / RMB drags and Alt+wheel leave the panel's scale as it was."""

import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import check, dock_region, ev, load_maya_layout, run, setup, step, win  # noqa: E402

C = {}


def outliner_region():
    for area in win().screen.areas:
        if area.type == 'OUTLINER':
            return next(r for r in area.regions if r.type == 'WINDOW')
    return None


def scale_of(region):
    """View units per region pixel along x and y (a zoom changes them)."""
    v2d = region.view2d
    x0, y0 = v2d.region_to_view(0, 0)
    x1, y1 = v2d.region_to_view(100, 100)
    return round(x1 - x0, 3), round(y1 - y0, 3)


REGIONS = (("Outliner", outliner_region), ("Channel Box", lambda: dock_region("CHANNEL_BOX")))
GESTURES = (("Alt+LMB drag", 'LEFTMOUSE'), ("Alt+MMB drag", 'MIDDLEMOUSE'), ("Alt+RMB drag", 'RIGHTMOUSE'),
            ("Alt+wheel up", 'WHEELUPMOUSE'), ("Alt+wheel down", 'WHEELDOWNMOUSE'),
            ("Ctrl+Alt+MMB drag", 'MIDDLEMOUSE_CTRL'))


@step
def s_setup():
    setup()
    load_maya_layout()


step(lambda: None)
step(lambda: dock_region("CHANNEL_BOX"))
step(lambda: None)


def add(rlabel, getter, glabel, kind):
    def go():
        region = getter()
        C["before"] = scale_of(region)
        x, y = region.x + region.width // 2, region.y + region.height // 2
        ctrl = kind.endswith("_CTRL")
        button = kind.replace("_CTRL", "")
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
        ev('LEFT_ALT', 'PRESS')
        if button.startswith("WHEEL"):
            for _ in range(3):
                ev(button, 'PRESS', alt=True)
        else:
            ev(button, 'PRESS', alt=True, ctrl=ctrl)
            for i in range(1, 9):
                ev('MOUSEMOVE', 'NOTHING', x=x + 12 * i, y=y + 6 * i, alt=True, ctrl=ctrl)
            ev(button, 'RELEASE', alt=True, ctrl=ctrl)
        ev('LEFT_ALT', 'RELEASE')

    def esc():
        ev('ESC', 'PRESS')
        ev('ESC', 'RELEASE')

    def done():
        after = scale_of(getter())
        check(f"{rlabel}: {glabel} keeps the scale ({C['before']} -> {after})", after == C["before"])

    for fn in (go, lambda: None, esc, lambda: None, done):
        step(fn)


for rlabel, getter in REGIONS:
    for glabel, kind in GESTURES:
        add(rlabel, getter, glabel, kind)

run()
