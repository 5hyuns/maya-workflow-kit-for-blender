"""Interactive Creation like Maya, started from another object's vertex mode: the cube's base runs from the press
point to the release point on the grid (corner to corner), the second drag gives the height and the cube sits on
the grid; the sphere is centred on the press point with the larger of the two offsets as its radius. Afterwards the
new shape is the only selected object and nothing is left in component mode."""

import os
import sys
from importlib import import_module

import bmesh
import bpy
from bpy_extras import view3d_utils
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, run, setup, step, win  # noqa: E402

C = {}


def mod(name):
    return import_module(MODULE + name)


def main_view():
    toolbox = mod(".ui.toolbox")
    areas = [a for a in win().screen.areas if a.type == 'VIEW_3D' and not toolbox.is_toolbox(a.spaces.active)]
    area = max(areas, key=lambda a: a.width * a.height)
    return area, next(r for r in area.regions if r.type == 'WINDOW')


def screen(co):
    _area, region = main_view()
    p = view3d_utils.location_3d_to_region_2d(region, region.data, Vector(co))
    return region.x + int(round(p.x)), region.y + int(round(p.y))


def k():
    return mod(".operators.units").maya_unit(bpy.context.scene)


def node(ob):
    return mod(".operators.prim_history").node_of(ob)[1]


def new_objects():
    return [o for o in bpy.data.objects if o.name not in C["before"]]


def other_in_vertex_mode():
    """A sphere off to the side in vertex mode with two vertices picked."""
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.ops.mesh.primitive_uv_sphere_add(location=(6.0 * k(), 3.0 * k(), 0.0))
    other = bpy.context.view_layer.objects.active
    other.name = "other"
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='VERT')
    bm = bmesh.from_edit_mesh(other.data)
    for v in bm.verts:
        v.select_set(v.index < 2)
    bmesh.update_edit_mesh(other.data)
    C["before"] = {o.name for o in bpy.data.objects}


def start(item):
    area, region = main_view()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.allset.menu_item(item=item)


def press(co):
    x, y = screen(co)
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
    ev('LEFTMOUSE', 'PRESS', x=x, y=y)


def move(co):
    x, y = screen(co)
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)


def release(co):
    x, y = screen(co)
    ev('LEFTMOUSE', 'RELEASE', x=x, y=y)


A = (0.0, 0.0, 0.0)
B = (2.0, -1.0, 0.0)          # 2 along X, 1 along -Y from A


def pt(p):
    return tuple(c * k() for c in p)


def mid(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


@step
def s_setup():
    setup()
    bpy.ops.allset.make_maya(open_layout=False)
    area, region = main_view()
    rv3d = region.data
    rv3d.view_perspective = 'PERSP'
    from mathutils import Euler
    rv3d.view_rotation = Euler((0.9, 0.0, 0.3)).to_quaternion()
    rv3d.view_location = (1.0 * k(), -0.5 * k(), 0.0)
    rv3d.view_distance = 14.0 * k()
    p = mod(".preferences").get()
    p.interactive_creation = True
    p.exit_on_completion = True
    other_in_vertex_mode()


@step
def s_cube_start():
    start("Create/Polygon Primitives/Cube")


@step
def s_cube_press():
    press(pt(A))


@step
def s_cube_move1():
    move(pt(mid(A, B, 0.5)))


@step
def s_cube_move2():
    move(pt(B))


@step
def s_cube_release():
    release(pt(B))


@step
def s_height_press():
    press(pt(B))


@step
def s_height_move():
    x, y = screen(pt(B))
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y + 30)


@step
def s_height_move2():
    x, y = screen(pt(B))
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y + 60)


@step
def s_height_release():
    x, y = screen(pt(B))
    ev('LEFTMOUSE', 'RELEASE', x=x, y=y + 60)


@step
def s_cube_done():
    obs = new_objects()
    check(f"one cube ({[o.name for o in obs]})", len(obs) == 1 and obs[0].name.startswith("pCube"))
    if len(obs) != 1:
        return
    ob = obs[0]
    a = node(ob)["attrs"]
    loc = ob.matrix_world.translation / k()
    check(f"base corner to corner: width {a['width']:.3f}, depth {a['depth']:.3f}",
          abs(a["width"] - 2.0) < 0.03 and abs(a["depth"] - 1.0) < 0.03)
    check(f"base centre between the press and the release ({tuple(round(c, 3) for c in loc)})",
          abs(loc.x - 1.0) < 0.03 and abs(loc.y + 0.5) < 0.03)
    zs = [(ob.matrix_world @ v.co).z / k() for v in ob.data.vertices]
    check(f"a height from the second drag, sitting on the grid ({min(zs):.4f} .. {max(zs):.4f})",
          abs(min(zs)) < 1e-4 and max(zs) > 0.05)
    other = bpy.data.objects["other"]
    check(f"nothing left in component mode ({bpy.context.mode}, other {other.mode})",
          bpy.context.mode == 'OBJECT' and other.mode == 'OBJECT')
    check(f"the cube is the only selected object ({[o.name for o in bpy.context.selected_objects]})",
          list(bpy.context.selected_objects) == [ob] and bpy.context.view_layer.objects.active == ob)


@step
def s_sphere_setup():
    other_in_vertex_mode()


@step
def s_sphere_start():
    start("Create/Polygon Primitives/Sphere")


@step
def s_sphere_press():
    press(pt(A))


@step
def s_sphere_move():
    move(pt(mid(A, B, 0.5)))


@step
def s_sphere_move2():
    move(pt(B))


@step
def s_sphere_release():
    release(pt(B))


@step
def s_sphere_done():
    obs = new_objects()
    check(f"one sphere ({[o.name for o in obs]})", len(obs) == 1 and obs[0].name.startswith("pSphere"))
    if len(obs) != 1:
        return
    ob = obs[0]
    a = node(ob)["attrs"]
    loc = ob.matrix_world.translation / k()
    check(f"radius = the larger offset ({a['radius']:.3f})", abs(a["radius"] - 2.0) < 0.03)
    check(f"centred on the press point ({tuple(round(c, 3) for c in loc)})", loc.length < 0.03)
    other = bpy.data.objects["other"]
    check(f"nothing left in component mode ({bpy.context.mode}, other {other.mode})",
          bpy.context.mode == 'OBJECT' and other.mode == 'OBJECT')
    check(f"the sphere is the only selected object ({[o.name for o in bpy.context.selected_objects]})",
          list(bpy.context.selected_objects) == [ob])
    mod(".preferences").get().interactive_creation = False


run()
