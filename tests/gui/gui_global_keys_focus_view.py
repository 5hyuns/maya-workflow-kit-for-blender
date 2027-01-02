"""A and 6 with the mouse over a part of the window that is no panel act on the 3D View with the focus (#1048): in the
four view that is the one last clicked in; crossing a view doesn't change it, a view key pressed over one does. Over the
Outliner they change no view, and over a view's own menu bar they act on that view."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, load_maya_layout, run, setup, step, view3d, win  # noqa: E402

GUI_TIMEOUT = 600
ROLES = ("top", "front", "persp", "side")
C = {}


def mod(name):
    return import_module(MODULE + "." + name)


def view(role):
    return mod("ui.four_view").roles(win().screen)[role]


def middle(area, region='WINDOW', x=.3):
    r = next(r for r in area.regions if r.type == region)
    return r.x + int(r.width * x), r.y + r.height // 2


def part(kind, x=.93, test=lambda a: True):
    return middle(next(a for a in win().screen.areas if a.type == kind and test(a)), x=x)


def tool_box():
    is_toolbox = mod("ui.toolbox_column").is_toolbox
    area = next(a for a in win().screen.areas if a.type == 'VIEW_3D' and is_toolbox(a.spaces.active))
    r = next(r for r in area.regions if r.type == 'WINDOW')
    return r.x + r.width // 2, r.y + 40


PLACES = {
    "Channel Box": lambda: part('PROPERTIES', .5, lambda a: a.width > 100 and a.height > 100),
    "Shelf": lambda: part('IMAGE_EDITOR', test=lambda a: a.height > 40),
    "Time Slider": lambda: part('DOPESHEET_EDITOR'),
    "Tool Box": tool_box,
    "Menu bar": lambda: (int(win().width * .75), win().height - 8),
    "Outliner": lambda: part('OUTLINER'),
    **{role: lambda role=role: middle(view(role)) for role in ROLES},
    "front menu bar": lambda: middle(view("front"), 'HEADER', .9),
}


def look():
    out = {}
    for role in ROLES:
        space = view(role).spaces.active
        out[role] = (round(space.region_3d.view_distance, 3), space.shading.type, space.shading.color_type)
    return out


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
    with bpy.context.temp_override(window=win(), screen=win().screen, area=area, region=region):
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob)
        bpy.ops.mesh.primitive_cube_add(size=0.02)
        mod("ui.four_view").tap(bpy.context, area, win())


for _i in range(4):
    @step
    def s_wait():
        pass


def click(role):
    @step
    def s_over():
        go(role)

    @step
    def s_click():
        ev('LEFTMOUSE', 'PRESS')
        ev('LEFTMOUSE', 'RELEASE')

    @step
    def s_wait_click():
        pass


def cross(role):
    @step
    def s_cross():
        go(role)


def press(key, place, want):
    @step
    def s_over():
        for role in ROLES:
            space = view(role).spaces.active
            space.region_3d.view_distance = 5.0
            space.shading.type = 'SOLID'
            space.shading.color_type = 'MATERIAL'
        go(place)

    @step
    def s_press():
        C["before"] = look()
        ev(key, 'PRESS')
        ev(key, 'RELEASE')

    @step
    def s_wait_key():
        pass

    @step
    def s_look():
        after = look()
        changed = [role for role in ROLES if after[role] != C["before"][role]]
        check(f"{key} over the {place} changes {changed} (expected {want})", changed == want)


for _role in ("top", "front", "persp"):
    click(_role)
    cross("side")
    for _place in ("Channel Box", "Shelf", "Time Slider", "Tool Box", "Menu bar"):
        press('A', _place, [_role])
        press('SIX', _place, [_role])
    press('SIX', "Outliner", [])
    press('A', "Outliner", [])
press('SIX', "top", ["top"])
press('A', "Shelf", ["top"])
press('A', "front menu bar", ["front"])
press('SIX', "Channel Box", ["front"])

run(interval=0.1)
