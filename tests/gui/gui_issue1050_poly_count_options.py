"""Issue #1050: the option box of Display > Heads Up Display > Poly Count opens a window that says Blender has no
settings for it; opening it, its button and Esc leave the Statistics overlay as it was. A click on the item turns the
overlay on and off."""

import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim  # noqa: E402
from sim import check, ev, load_maya_layout, run, screenshot, setup, step, view3d, win  # noqa: E402

PATH = "Display/Heads Up Display/Poly Count"
SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")


def stats():
    return view3d()[0].spaces.active.overlay.show_stats


def in_view(call):
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        return call()


def wait(n=2):
    sim._steps.extend([lambda: None] * n)


@step
def s_setup():
    setup()
    load_maya_layout()


wait(4)


def click(on):
    def go():
        in_view(lambda: bpy.ops.allset.menu_item('INVOKE_DEFAULT', item=PATH))
        check(f"Poly Count turns the overlay {'on' if on else 'off'}", stats() is on)
    sim._steps.append(go)


def box(on, key):
    """The option window opened with the overlay ``on``, then closed with ``key``."""
    def go():
        area, region = view3d()
        ev('MOUSEMOVE', 'NOTHING', x=region.x + region.width // 2, y=region.y + region.height // 2)
        in_view(lambda: bpy.ops.allset.menu_option_box('INVOKE_DEFAULT', item=PATH))

    def look():
        check(f"the option box leaves the overlay {'on' if on else 'off'}", stats() is on)
        if SHOTS:
            screenshot(os.path.join(SHOTS, f"poly_count_options_{key}.png"))
        ev(key, 'PRESS')
        ev(key, 'RELEASE')

    def after():
        check(f"... and so does closing it with {key}", stats() is on)
    sim._steps.extend([go, lambda: None, look, lambda: None, after])


@step
def s_run():
    check("the overlay is off at the start", stats() is False)
    box(False, 'RET')
    box(False, 'ESC')
    click(True)
    box(True, 'RET')
    box(True, 'ESC')
    click(False)


run(interval=0.3)
