"""#769 in a real UI: Quad Draw, Shift+click inside a closed hole of four mesh vertices (no dots) on a curved live
surface (a cylinder) fills it with a quad, seen from the front, turned around the cylinder (the outer column of faces
goes behind it), close up and from below."""

import os
import sys

import bmesh
import bpy
from bpy_extras import view3d_utils
from mathutils import Euler, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import check, ev, run, screenshot, setup, step, view3d, win  # noqa: E402

SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")
C = {}
Z = 0.001


def shot(name):
    if SHOTS:
        screenshot(os.path.join(SHOTS, name))


def override():
    area, region = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=region)


def to_window(w):
    area, region = view3d()
    p = view3d_utils.location_3d_to_region_2d(region, area.spaces.active.region_3d, Vector(w))
    return region.x + round(p.x), region.y + round(p.y)


def faces():
    b = bmesh.from_edit_mesh(bpy.data.objects["R"].data)
    return sorted(len(f.verts) for f in b.faces)


def patch_on(live):
    """A 3 x 3 quad patch wrapped 140 degrees around the live cylinder (each vertex cast onto it), its middle quad
    gone: from a turned view the outer column goes behind the cylinder and lies over the hole on the screen."""
    import math
    from mathutils.bvhtree import BVHTree
    tree = BVHTree.FromPolygons([live.matrix_world @ v.co for v in live.data.vertices],
                                [tuple(p.vertices) for p in live.data.polygons])
    angles = [math.radians(d) for d in (-70, -23.3, 23.3, 70)]
    heights = (-0.6, -0.2, 0.2, 0.6)
    bm = bmesh.new()
    grid = {}
    for i, a in enumerate(angles):
        for j, z in enumerate(heights):
            out = Vector((math.cos(a), math.sin(a), 0.0))
            loc = tree.ray_cast(out * 3 + Vector((0, 0, z)), -out)[0]
            assert loc is not None, (a, z)
            grid[i, j] = bm.verts.new(loc)
    for i in range(3):
        for j in range(3):
            if (i, j) != (1, 1):
                bm.faces.new((grid[i, j], grid[i + 1, j], grid[i + 1, j + 1], grid[i, j + 1]))
    me = bpy.data.meshes.new("R")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("R", me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def view(name, rotation, perspective, at=(0.0, 0.0, 0.0), distance=6.0):
    @step
    def s_view():
        area, _r = view3d()
        rv3d = area.spaces.active.region_3d
        rv3d.view_rotation = Euler(rotation).to_quaternion()
        rv3d.view_perspective = perspective
        rv3d.view_location = at
        rv3d.view_distance = distance
        ob = bpy.context.edit_object
        check(f"{name}: Quad Draw edits the patch ({ob and ob.name})", ob is not None and ob.name == "R")
        C[name] = faces()
        x, y = to_window(C["aim"])
        ev('MOUSEMOVE', 'NOTHING', x=x + 2, y=y, shift=True)

    @step
    def s_hover():
        x, y = to_window(C["aim"])
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y, shift=True)

    @step
    def s_click():
        shot(f"769_{name}_hover.png")
        x, y = to_window(C["aim"])
        ev('LEFTMOUSE', 'PRESS', x=x, y=y, shift=True)
        ev('LEFTMOUSE', 'RELEASE', x=x, y=y, shift=True)

    @step
    def s_check():
        before, after = C[name], faces()
        print("ISSUE769", name, before, after, flush=True)
        check(f"{name}: Shift+click fills the closed four-vertex hole with a quad ({len(before)} -> {len(after)})",
              len(after) == len(before) + 1 and after.count(4) == before.count(4) + 1)
        shot(f"769_{name}_done.png")
        if len(after) != len(before):
            with override():
                bpy.ops.ed.undo()


@step
def s_sphere():
    C["x"], C["y"] = setup()
    with override():
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    with override():
        bpy.ops.mesh.primitive_cylinder_add(radius=1.0, depth=4.0, vertices=64)
        live = bpy.context.object
        bpy.ops.allset.make_live()
    rob = patch_on(live)
    for ob in bpy.context.scene.objects:
        ob.select_set(ob is rob)
    bpy.context.view_layer.objects.active = rob
    hole = sorted(rob.data.vertices, key=lambda v: v.co.y ** 2 + v.co.z ** 2 - v.co.x)[:4]
    C["aim"] = sum((v.co for v in hole), Vector()) / 4 + Vector((0.0, 0.02, 0.03))
    ev('MOUSEMOVE', 'NOTHING', x=C["x"], y=C["y"])
    ev('Q', 'PRESS', ctrl=True, shift=True)
    ev('Q', 'RELEASE', ctrl=True, shift=True)


# looking along -X at the patch, then turned around the cylinder
view("front", (1.5708, 0, 1.5708), 'PERSP', (0.5, 0.0, 0.0), 4.0)
view("turned30", (1.5708, 0, 1.5708 + 0.52), 'PERSP', (0.5, 0.0, 0.0), 4.0)
view("turned45", (1.5708, 0, 1.5708 + 0.79), 'PERSP', (0.5, 0.0, 0.0), 4.0)
view("turned40_close", (1.5708, 0, 1.5708 + 0.7), 'PERSP', (0.5, 0.0, 0.0), 2.2)
view("below35_turned30", (2.18, 0, 1.5708 + 0.52), 'PERSP', (0.5, 0.0, 0.0), 3.0)


run()
