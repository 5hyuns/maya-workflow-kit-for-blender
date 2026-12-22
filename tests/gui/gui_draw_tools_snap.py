"""The drawing tools snap like a Move drag: Create Polygon's (and Quad Draw's) V takes the point nearest the mouse on
screen however far, like Move's; X on Create Polygon, the curve tools and the Measure tools rounds to the same grid step
as Move's X in that view (the grid shown, at the orthographic view's zoom)."""
import os
import sys
from importlib import import_module

import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Quaternion, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, run, setup, step, view3d, win  # noqa: E402

C = {}


def mod(name):
    return import_module(MODULE + '.' + name)


def ctx():
    area, region = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=region)


@step
def s_setup():
    setup()
    ob = bpy.data.objects["Cube"]
    ob.location = (0, 0, 0)
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    area, region = view3d()
    rv3d = region.data
    rv3d.view_perspective = 'ORTHO'
    rv3d.view_rotation = Quaternion((0.7071068, 0.7071068, 0, 0))      # front view
    rv3d.view_location = (0, 0, 0)
    rv3d.view_distance = 3.0
    rv3d.is_orthographic_side_view = True        # Front, as the view menu sets it


@step
def s_wait():
    view3d()[0].tag_redraw()


@step
def s_v():
    area, region = view3d()
    rv3d = region.data
    ts = bpy.context.scene.tool_settings
    ts.use_snap, ts.snap_elements = True, {'VERTEX'}
    corner = bpy.data.objects["Cube"].matrix_world @ Vector((1, -1, 1))
    xy = location_3d_to_region_2d(region, rv3d, corner)
    coord = (xy.x + 40, xy.y + 25)
    with ctx():
        p = mod("operators.poly_draw").construction_point(bpy.context, region, rv3d, coord)
    check(f"Create Polygon V: the vertex nearest the mouse 47 px away ({tuple(round(c, 3) for c in p)})",
          abs(p.x - 1) < 1e-4 and abs(p.z - 1) < 1e-4)


@step
def s_x():
    area, region = view3d()
    rv3d = region.data
    ts = bpy.context.scene.tool_settings
    ts.snap_elements = {'GRID'}
    rv3d.view_distance = 0.4                      # zoomed in: the orthographic grid shows a finer level
    rv3d.view_location = (0.37, 0, 0.21)
    region.tag_redraw()


@step
def s_x2():
    area, region = view3d()
    rv3d = region.data
    ts = bpy.context.scene.tool_settings
    with ctx():
        move_step = mod("operators.manip_move").grid_step(bpy.context)
        draw_step = mod("operators.curve_draw").view_step(bpy.context, area, region)
        p = mod("operators.poly_draw").construction_point(bpy.context, region, rv3d,
                                                          (region.width * 0.61, region.height * 0.57))
    check(f"curve / Measure X step = Move's X step ({draw_step} / {move_step})",
          move_step is not None and abs(draw_step - move_step) < 1e-9)
    check(f"the zoomed-in view steps finer than a unit ({move_step})", move_step is not None and move_step < 0.5)
    check(f"Create Polygon X rounds to Move's step ({tuple(round(c, 4) for c in p)}, step {move_step})",
          any(abs(c) > 1e-4 for c in p) and all(abs(c / move_step - round(c / move_step)) < 1e-4 for c in p))
    ts.use_snap = False


run()
