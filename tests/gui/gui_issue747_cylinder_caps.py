"""#747 in a real UI: a kit cylinder selected, polyCylinder1 expanded in Channel Box INPUTS -> the wheel over the
Channel Box part scrolls down to its last line, and every polyCylinder1 attribute (Subdivisions Height, Subdivisions
Caps, Create UVs, Round Cap ...) can be brought on screen. Shots with ALLSET_GUI_SHOTS."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, dock_area, ev, run, screenshot, setup, step, view3d, win, load_maya_layout  # noqa: E402

SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")
os.environ["ALLSET_FIT_WARP"] = "1"   # the dock / column fit as on a user's screen
C = {"seen": set()}
GUI_TIMEOUT = 480


def mod(name):
    return import_module(f"{MODULE}.{name}")


def cb():
    return mod("ui.channel_box")


def shot(name):
    if SHOTS:
        scale = round(bpy.context.preferences.system.ui_scale * 100)
        screenshot(os.path.join(SHOTS, f"{name}_{scale}.png"))


def redraw():
    for a in win().screen.areas:
        a.tag_redraw()


def dock():
    area = dock_area()
    return area, next(r for r in area.regions if r.type == 'WINDOW')


def cylinder():
    return bpy.data.objects.get("pCylinder1")


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_keymap():
    bpy.ops.allset.keymap_activate()
    _a, r = view3d()
    ev('MOUSEMOVE', 'NOTHING', x=r.x + r.width // 2, y=r.y + r.height // 2)
    redraw()


for _i in range(8):          # the column / dock fit ticks
    step(redraw)


@step
def s_cylinder():
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.allset.create(kind='CYLINDER')
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
    ob = bpy.context.view_layer.objects.active
    for o in bpy.context.view_layer.objects:
        o.select_set(o == ob)
    bpy.context.window_manager.allset_dock = 'CHANNEL_BOX'
    node = mod("operators.prim_history").node_of(ob)[1]
    cb().set_open(ob, cb().history_node(node["name"]))
    cb().rebuild_rows()
    redraw()


for _i in range(3):
    step(redraw)


@step
def s_before():
    ob = cylinder()
    check(f"a kit cylinder pCylinder1 is the lead ({ob and ob.name})", ob is not None and cb().lead() == ob)
    area, _r = dock()
    C["before"] = mod("ui.cb_pane")._last.get(area.as_pointer())
    shot("i747_before")
    area, region = dock()
    x = region.x + region.width // 2
    y = region.y + region.height - int(region.height * 0.25)    # over the Channel Box part
    C["wheel"] = (x, y)
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)


def _wheel_once():
    x, y = C["wheel"]
    ev('WHEELDOWNMOUSE', 'PRESS', x=x, y=y)    # one per tick: wheel events queued in one tick count once
    redraw()


for _i in range(12):
    step(_wheel_once)
    step(redraw)


@step
def s_after():
    area, _r = dock()
    last = mod("ui.cb_pane")._last.get(area.as_pointer())
    print("I747 before", C.get("before"), "after", last)
    check(f"the Channel Box overflowed its part before scrolling ({C.get('before')})",
          C.get("before") is not None and C["before"][2] is not None)
    first, total, limit = last
    check(f"the wheel reaches the last Channel Box line ({first} + {limit} = {total})", first + limit == total)
    shot("i747_after")


run()
