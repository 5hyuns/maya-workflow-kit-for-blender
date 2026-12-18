"""Multi-Cut in a real UI, like Maya: points are dragged on (edge, vertex, face, placed points), Ctrl+Z / Shift+Z go
through them, Delete removes the last, a press on the first one closes the cut, the cut can't cross itself, one point
is a vertex on the edge, another tool completes the cut, and a slice starts off the mesh and cuts only the faces its
line passes."""

import os
import sys
from importlib import import_module

import bmesh
import bpy
from bpy_extras import view3d_utils
from mathutils import Quaternion, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, run, setup, step, tap, view3d, win  # noqa: E402

C = {}


def mc():
    return import_module(MODULE + ".operators.multi_cut")


def override():
    area, region = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=region)


def counts():
    b = bmesh.from_edit_mesh(bpy.context.edit_object.data)
    return len(b.verts), len(b.edges), len(b.faces)


def has(x, y, tol=0.03):
    b = bmesh.from_edit_mesh(bpy.context.edit_object.data)
    return any((v.co - Vector((x, y, 0))).length < tol for v in b.verts)


def placed():
    """x / y of the placed points."""
    ob = bpy.context.edit_object
    return [tuple(round(c, 2) for c in mc().world_of(ob, p)[:2]) for p in mc().STATE["points"]]


def near(got, *want):
    return len(got) == len(want) and all(abs(a - b) < 0.03 for g, w in zip(got, want) for a, b in zip(g, w))


def at(x, y, dx=0, dy=0):
    a, r = view3d()
    p = view3d_utils.location_3d_to_region_2d(r, a.spaces.active.region_3d, Vector((x, y, 0)))
    return {"x": r.x + round(p.x) + dx, "y": r.y + round(p.y) + dy}


def click(x, y, dx=0, dy=0):
    p = at(x, y, dx, dy)
    ev('MOUSEMOVE', 'NOTHING', **p)
    ev('LEFTMOUSE', 'PRESS', **p)
    ev('LEFTMOUSE', 'RELEASE', **p)


def drag(a, b):
    p, q = at(*a), at(*b)
    ev('MOUSEMOVE', 'NOTHING', **p)
    ev('LEFTMOUSE', 'PRESS', **p)
    for i in (1, 2, 3, 4):
        ev('MOUSEMOVE', 'NOTHING', x=p["x"] + (q["x"] - p["x"]) * i // 4, y=p["y"] + (q["y"] - p["y"]) * i // 4)
    ev('LEFTMOUSE', 'RELEASE', **q)


def key(k, **mods):
    ev(k, 'PRESS', **mods)
    ev(k, 'RELEASE', **mods)


def tool_id():
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        t = bpy.context.workspace.tools.from_space_view3d_mode(bpy.context.mode, create=False)
    return t.idname if t else None


def grid():
    """A 3 x 3 grid of unit faces from -1.5 to 1.5, seen from above, with the Multi-Cut Tool."""
    with override():
        if bpy.context.object and bpy.context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='SELECT')
        bpy.ops.object.delete(use_global=False)
        bpy.ops.mesh.primitive_grid_add(x_subdivisions=3, y_subdivisions=3, size=3)
        bpy.ops.object.mode_set(mode='EDIT')
        rv = view3d()[0].spaces.active.region_3d
        rv.view_rotation = Quaternion((1, 0, 0, 0))
        rv.view_perspective = 'ORTHO'
        rv.view_location = (0, 0, 0)
        rv.view_distance = 7
        bpy.ops.wm.tool_set_by_id(name=mc().TOOL, space_type='VIEW_3D')
        bpy.ops.ed.undo_push(message="grid")


def case(name, do, verify):
    """One case: a fresh grid, the events, then the check."""
    def a():
        grid()

    def b():
        do()

    def c():
        ok, what = verify()
        check(f"{name} ({what})", ok)
        ev('ESC', 'PRESS')
        ev('ESC', 'RELEASE')
    for f in (a, b, c):
        f.__name__ = f"s_{name[:20].replace(' ', '_')}_{f.__name__}"
        step(f)


@step
def s_setup():
    C["x"], C["y"] = setup()


case("a drag on a face places a point and moves it", lambda: (drag((-.2, .1), (.2, .25)), click(.5, 0)),
     lambda: (near(placed(), (.2, .25), (.5, 0)) and counts() == (16, 24, 9), (placed(), counts())))
case("an edge point slides along its edge only", lambda: drag((-.5, .1), (.3, -.2)),
     lambda: (near(placed(), (-.5, -.2)), placed()))
case("a vertex slides along the nearest edge that leaves it", lambda: drag((-.5, .5), (.1, .35)),
     lambda: (near(placed(), (.1, .5)), placed()))
case("a click beside a vertex takes the vertex", lambda: click(-.5, .5, dx=9, dy=9),
     lambda: (near(placed(), (-.5, .5)), placed()))
case("a placed point can be dragged", lambda: (click(-.5, 0), click(0, .5), click(.5, 0), drag((0, .5), (.25, .5))),
     lambda: (near(placed(), (-.5, 0), (.25, .5), (.5, 0)), placed()))
case("a press by the first point closes the cut",
     lambda: (click(-.5, 0), click(0, .5), click(-.5, 1), click(-1, .5), click(-.5, 0, dy=6)),
     lambda: (len(placed()) == 5 and placed()[0] == placed()[-1], placed()))
case("the cut can't cross itself", lambda: (click(-.5, .2), click(.5, -.2), click(.5, .3), click(-.5, -.3)),
     lambda: (near(placed(), (-.5, .2), (.5, -.2), (.5, .3)), placed()))
case("Ctrl+Z takes back the last point", lambda: (click(-.5, 0), click(.5, 0), key('Z', ctrl=True)),
     lambda: (near(placed(), (-.5, 0)) and counts() == (16, 24, 9), placed()))
case("Ctrl+Z takes back a drag of a placed point",
     lambda: (click(-.5, 0), click(.5, 0), drag((.5, 0), (.5, .3)), key('Z', ctrl=True)),
     lambda: (near(placed(), (-.5, 0), (.5, 0)), placed()))
case("Shift+Z brings the point back",
     lambda: (click(-.5, 0), click(.5, 0), key('Z', ctrl=True), key('Z', shift=True)),
     lambda: (near(placed(), (-.5, 0), (.5, 0)), placed()))
case("Delete removes the last point", lambda: (click(-.5, 0), click(.5, 0), tap('DEL')),
     lambda: (near(placed(), (-.5, 0)) and counts() == (16, 24, 9), (placed(), counts())))
case("Enter with one point = a vertex on the edge", lambda: (click(-.5, .2), tap('RET')),
     lambda: (counts() == (17, 25, 9) and has(-.5, .2), counts()))
case("Enter with the last point inside a face cuts nothing", lambda: (click(-.5, .2), click(0, 0), tap('RET')),
     lambda: (counts() == (16, 24, 9) and not placed(), counts()))
case("a face point reaches an edge across faces", lambda: (click(-1.5, 0), click(-1, .1), click(1.5, 0), tap('RET')),
     lambda: (counts() == (21, 32, 12) and has(-1, .1), counts()))
case("Q completes the cut", lambda: (click(-.5, 0), click(.5, 0), key('Q')),
     lambda: (counts() == (18, 27, 10) and str(tool_id()).startswith("builtin.select"), (counts(), tool_id())))
case("Ctrl+Z after Q undoes the cut", lambda: (click(-.5, 0), click(.5, 0), key('Q'), key('Z', ctrl=True)),
     lambda: (counts() == (16, 24, 9), counts()))
case("with no point left Ctrl+Z undoes the cut before",
     lambda: (click(-.5, 0), click(.5, 0), tap('RET'), click(-.5, 1), key('Z', ctrl=True), key('Z', ctrl=True)),
     lambda: (counts() == (16, 24, 9) and not placed(), (counts(), placed())))
case("a slice from off the mesh into it cuts the faces it passes", lambda: drag((-1.9, .1), (.1, .1)),
     lambda: (counts() == (18, 27, 10) and has(-1.5, .1) and has(-.5, .1), counts()))
case("a slice over the whole mesh", lambda: drag((-1.9, .1), (1.9, .1)),
     lambda: (counts() == (20, 31, 12), counts()))

run()
