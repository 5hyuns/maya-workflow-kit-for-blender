"""Maya's held keys with the mouse over a part of the window that is no view (#1048): X, C, V turn their snapping on and D
the pivot edit while they are down, also when the mouse goes on into the 3D View; Space opens the hotbox, and a tap of it
there leaves the layout as it is."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, load_maya_layout, run, setup, step, view3d, win  # noqa: E402

GUI_TIMEOUT = 600
HOLDS = (("X", 'GRID'), ("C", 'EDGE'), ("V", 'VERTEX'), ("D", "pivot"))
C = {}


def mod(name):
    return import_module(MODULE + "." + name)


def middle(kind, region='WINDOW', x=.5, test=lambda a: True):
    area = next(a for a in win().screen.areas if a.type == kind and test(a))
    r = next(r for r in area.regions if r.type == region)
    return r.x + int(r.width * x), r.y + r.height // 2


def in_view():
    r = view3d()[1]
    return r.x + r.width // 3, r.y + r.height // 3


PLACES = {
    "3D View": in_view,
    "Outliner": lambda: middle('OUTLINER', x=.93),
    "Channel Box": lambda: middle('PROPERTIES', test=lambda a: a.width > 100 and a.height > 100),
    "Shelf": lambda: middle('IMAGE_EDITOR', x=.93, test=lambda a: a.height > 40),
    "Time Slider": lambda: middle('DOPESHEET_EDITOR', x=.93),
    "Menu bar": lambda: (int(win().width * .75), win().height - 8),
    "Help Line": lambda: (win().width // 2, 6),
}


def on():
    """What is held on now: a snap element, "pivot" or None."""
    ts = bpy.context.scene.tool_settings
    if ts.use_transform_data_origin:
        return "pivot"
    return "+".join(sorted(ts.snap_elements)) if ts.use_snap else None


def layout():
    return sorted((a.type, a.width, a.height) for a in win().screen.areas)


def go(place):
    x, y = PLACES[place]()
    ev('MOUSEMOVE', 'NOTHING', x=x - 2, y=y)
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_scene():
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob)
        bpy.ops.mesh.primitive_cube_add(size=0.02)
        bpy.ops.wm.tool_set_by_id(name="builtin.move")


def hold(place, key, what):
    @step
    def s_over():
        go(place)

    @step
    def s_down():
        check(f"{key} over the {place}: off before ({on()})", on() is None)
        ev(key, 'PRESS')

    for _i in range(5):           # longer than a tap of D
        @step
        def s_wait():
            pass

    @step
    def s_held():
        check(f"{key} held over the {place}: {on()} (expected {what})", on() == what)
        go("3D View")

    @step
    def s_carried():
        check(f"{key} still held in the 3D View: {on()} (expected {what})", on() == what)
        ev(key, 'RELEASE')

    @step
    def s_wait_up():
        pass

    @step
    def s_up():
        check(f"{key} let go: {on()}", on() is None)


def space(place):
    def drawn():
        return "hotbox" in mod("marking.draw").ACTIVE

    @step
    def s_over():
        go(place)
        C["layout"] = layout()

    @step
    def s_down():
        ev('SPACE', 'PRESS')

    for _i in range(6):
        @step
        def s_wait():
            pass

    @step
    def s_held():
        check(f"Space held over the {place}: the hotbox is up", drawn())
        ev('SPACE', 'RELEASE')

    for _i in range(6):
        @step
        def s_wait_up():
            pass

    @step
    def s_tap():
        check(f"Space let go over the {place}: the hotbox is gone", not drawn())
        ev('SPACE', 'PRESS')
        ev('SPACE', 'RELEASE')

    for _i in range(6):
        @step
        def s_wait_tap():
            pass

    @step
    def s_same():
        check(f"a Space tap over the {place} leaves the layout", layout() == C["layout"] and not drawn())


for _place in PLACES:
    for _key, _what in HOLDS:
        hold(_place, _key, _what)
for _place in ("Channel Box", "Shelf", "Time Slider", "Menu bar", "Help Line"):
    space(_place)

run(interval=0.1)
