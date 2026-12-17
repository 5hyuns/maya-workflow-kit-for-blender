"""#769 in a real UI: Quad Draw, Shift+click inside a closed hole of four mesh vertices (no dots) fills it with a quad,
seen from the top and from a tilted perspective view (curved live surface: gui_issue769_quad_draw_fill_curved.py)."""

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


def ring_mesh():
    """A 3 x 3 grid of quads (size 1.5) without its middle quad: a closed hole of four vertices."""
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=3, y_segments=3, size=1.5)
    gone = next(f for f in bm.faces if f.calc_center_median().length < 1e-4)
    bmesh.ops.delete(bm, geom=[gone], context='FACES_ONLY')
    me = bpy.data.meshes.new("R")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("R", me)
    ob.location.z = Z
    bpy.context.scene.collection.objects.link(ob)
    return ob


@step
def s_setup():
    C["x"], C["y"] = setup()
    with override():
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    with override():
        bpy.ops.mesh.primitive_plane_add(size=10)
        bpy.ops.allset.make_live()
    rob = ring_mesh()
    C["aim"] = Vector((0.1, 0.05, Z))
    for ob in bpy.context.scene.objects:
        ob.select_set(ob is rob)
    bpy.context.view_layer.objects.active = rob
    ev('MOUSEMOVE', 'NOTHING', x=C["x"], y=C["y"])
    ev('Q', 'PRESS', ctrl=True, shift=True)
    ev('Q', 'RELEASE', ctrl=True, shift=True)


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


view("top", (0.0, 0.0, 0.0), 'ORTHO')
view("tilted", (0.9, 0.0, 0.6), 'PERSP')


run()
