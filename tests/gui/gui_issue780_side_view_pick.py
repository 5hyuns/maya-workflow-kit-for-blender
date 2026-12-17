"""#780: a face click in the side (orthographic) view picks the face in front, never the one behind it.

A sphere in a new Maya scene, the side view, face mode: clicks across the sphere each pick one face, and that face
looks toward the viewer. The view's centre is put at the sphere's centre, then in front of it and behind it."""

import os
import sys
from importlib import import_module

import bmesh
import bpy
from bpy_extras import view3d_utils
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, load_maya_layout, run, setup, step, view3d, win  # noqa: E402

C = {"bad": [], "picked": 0, "clicks": 0}
GRID = (-0.6, -0.3, 0.0, 0.3, 0.6)


def mod(name):
    return import_module(MODULE + "." + name)


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_sphere():
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.allset.create(kind='SPHERE')
        bpy.ops.view3d.view_axis(type='RIGHT')
        bpy.ops.view3d.view_selected()
    ob = bpy.context.active_object
    C["ob"] = ob.name
    check(f"a sphere ({ob.name})", ob is not None and ob.type == 'MESH')


def _pick(depth):
    def go():
        area, region = view3d()
        rv3d = area.spaces.active.region_3d
        ob = bpy.data.objects[C["ob"]]
        forward = rv3d.view_rotation @ Vector((0.0, 0.0, -1.0))
        centre = ob.matrix_world.translation
        rv3d.view_location = centre - forward * depth * ob.dimensions.x
        C["view"] = (rv3d.view_perspective, rv3d.is_perspective)
        if bpy.context.mode != 'EDIT_MESH':
            with bpy.context.temp_override(window=win(), area=area, region=region):
                bpy.ops.object.mode_set(mode='EDIT')
        bpy.context.tool_settings.mesh_select_mode = (False, False, True)
        C["depth"] = depth
        C["forward"] = forward
    go.__name__ = f"s_view_{depth}"
    step(go)
    for gx in GRID:
        for gy in GRID:
            _click(depth, gx, gy)


def _click(depth, gx, gy):
    def go():
        area, region = view3d()
        rv3d = area.spaces.active.region_3d
        ob = bpy.data.objects[C["ob"]]
        right = rv3d.view_rotation @ Vector((1.0, 0.0, 0.0))
        up = rv3d.view_rotation @ Vector((0.0, 1.0, 0.0))
        r = ob.dimensions.x / 2
        p = ob.matrix_world.translation + right * gx * r + up * gy * r
        xy = view3d_utils.location_3d_to_region_2d(region, rv3d, p)
        x, y = region.x + int(xy.x), region.y + int(xy.y)
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
        ev('LEFTMOUSE', 'PRESS', x=x, y=y)
        ev('LEFTMOUSE', 'RELEASE', x=x, y=y)
        C["last"] = (depth, gx, gy)
    go.__name__ = f"s_click_{depth}_{gx}_{gy}"
    step(go)

    def look():
        ob = bpy.data.objects[C["ob"]]
        bm = bmesh.from_edit_mesh(ob.data)
        faces = [f for f in bm.faces if f.select]
        C["clicks"] += 1
        if len(faces) != 1:
            C["bad"].append((C["last"], f"{len(faces)} faces"))
            return
        C["picked"] += 1
        n = (ob.matrix_world.to_3x3() @ faces[0].normal).normalized()
        if n.dot(C["forward"]) >= 0.0:
            C["bad"].append((C["last"], "a face behind"))
    look.__name__ = f"s_look_{depth}_{gx}_{gy}"
    step(look)


for _depth in (0.0, 0.3, -0.3, 2.0):
    _pick(_depth)


@step
def s_report():
    print("ISSUE780", C["view"], C["picked"], C["clicks"], C["bad"], flush=True)
    check(f"every click picks one face in front ({C['picked']}/{C['clicks']} picked; {C['bad'][:6]})",
          not C["bad"] and C["picked"] == C["clicks"])


run()
