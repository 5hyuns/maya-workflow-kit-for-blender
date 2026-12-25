"""In a real UI: a Channel Box middle drag on a selected Scale X scales it like the Scale manipulator's X axis (by its
value once more per 180 px along the axis on screen), and on Translate X moves it along the axis at a length across
the view per unit."""

import os
import sys
from importlib import import_module

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, dock_area, ev, run, step, setup, view3d, win  # noqa: E402

C = {}


def cube():
    return bpy.data.objects["Cube"]


def mmb_drag(dx):
    x, y = C["x"], C["y"]
    ev('MIDDLEMOUSE', 'PRESS', x=x, y=y)
    for i in range(1, 7):
        ev('MOUSEMOVE', 'NOTHING', x=x + dx * i // 6, y=y)
    ev('MIDDLEMOUSE', 'RELEASE', x=x + dx, y=y)
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)


@step
def s_setup():
    C["x"], C["y"] = setup()
    C["cb"] = import_module(MODULE + ".ui.channel_box")
    area, _r = view3d()
    dock_area('CHANNEL_BOX')
    for o in bpy.context.view_layer.objects:
        o.select_set(o.name == "Cube")
    bpy.context.view_layer.objects.active = cube()
    with bpy.context.temp_override(window=win(), area=area):
        bpy.ops.wm.tool_set_by_id(name="builtin.move")
    cube().scale = (1.0, 1.0, 1.0)
    C["cb"].set_selected_channels(["sx"])


@step
def s_drag_scale():
    _area, region = view3d()
    origin, direction = C["cb"].scale_axes(cube(), "sx")
    axis = C["cb"].screen_axis(region, region.data, origin, direction)
    ui = bpy.context.preferences.system.ui_scale or 1.0
    C["want_sx"] = C["cb"].scale_factor((axis.x, axis.y), 120, 0, ui)
    mmb_drag(120)


@step
def s_scale():
    got, want = cube().scale.x, C["want_sx"]
    check(f"MMB drag 120 px with Scale X selected -> x {want:.4f} along its axis (got {got:.4f})",
          abs(want - 1.0) > 1e-3 and abs(got - want) < 0.02 * abs(want - 1.0) + 1e-4)
    check("Scale Y / Z untouched", abs(cube().scale.y - 1.0) < 1e-6 and abs(cube().scale.z - 1.0) < 1e-6)
    cube().scale = (1.0, 1.0, 1.0)
    C["x0"] = cube().location.x
    C["cb"].set_selected_channels(["tx"])


@step
def s_drag_move():
    _area, region = view3d()
    origin, direction = C["cb"].node_axes(cube(), "tx")
    axis = C["cb"].screen_axis(region, region.data, origin, direction)
    across = C["cb"].screen_axis(region, region.data, origin,
                                 region.data.view_rotation @ Vector((direction.length, 0.0, 0.0)))
    C["want_tx"] = C["cb"].projected_delta((axis.x, axis.y), 120, 0, across.length)
    mmb_drag(120)


@step
def s_move():
    got, want = cube().location.x - C["x0"], C["want_tx"]
    check(f"MMB drag 120 px with Translate X selected -> {want:.4f} (got {got:.4f})",
          abs(want) > 1e-3 and abs(got - want) < 0.02 * abs(want) + 1e-4)
    C["cb"].set_selected_channels([])


run()
