"""Multi-Cut with the plain middle button, like Maya (#791): a click does nothing, a drag from off the mesh or from
inside a face slices from there, a drag on an edge / vertex does nothing, and a drag on a placed point (the first one
too) moves it."""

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


def click(x, y, button='LEFTMOUSE'):
    p = at(x, y)
    ev('MOUSEMOVE', 'NOTHING', **p)
    ev(button, 'PRESS', **p)
    ev(button, 'RELEASE', **p)


def drag(a, b, button='MIDDLEMOUSE'):
    p, q = at(*a), at(*b)
    ev('MOUSEMOVE', 'NOTHING', **p)
    ev(button, 'PRESS', **p)
    for i in (1, 2, 3, 4):
        ev('MOUSEMOVE', 'NOTHING', x=p["x"] + (q["x"] - p["x"]) * i // 4, y=p["y"] + (q["y"] - p["y"]) * i // 4)
    ev(button, 'RELEASE', **q)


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


MMB = 'MIDDLEMOUSE'
PLAIN = (16, 24, 9)

for what, p in (("an edge", (-.5, .2)), ("a vertex", (-.5, .5)), ("a face", (.1, .1)), ("nothing", (-1.9, .1))):
    case(f"a middle click on {what} does nothing", lambda p=p: (click(*p, MMB), tap('RET')),
         lambda: (counts() == PLAIN and not placed(), (counts(), placed())))
case("a middle click on another edge places no point", lambda: (click(-.5, .2), click(.5, -.2, MMB)),
     lambda: (near(placed(), (-.5, .2)), placed()))
case("a middle click on the first point doesn't close the cut",
     lambda: (click(-.5, .2), click(0, -.5), click(.5, .1), click(-.5, .2, MMB)),
     lambda: (near(placed(), (-.5, .2), (0, -.5), (.5, .1)), placed()))
case("a middle drag from off the mesh slices", lambda: drag((-1.9, .1), (1.9, .2)),
     lambda: (counts() == (20, 31, 12) and has(-1.5, .11) and has(1.5, .19), counts()))
case("a middle drag from inside a face slices from there", lambda: drag((.1, .1), (1.9, .1)),
     lambda: (counts() == (18, 27, 10) and has(.5, .1) and has(1.5, .1) and not placed(), counts()))
case("one undo takes the slice back", lambda: (drag((.1, .1), (1.9, .1)), key('Z', ctrl=True)),
     lambda: (counts() == PLAIN, counts()))
case("a middle drag on an edge does nothing", lambda: (drag((-.5, .1), (-.5, -.3)), tap('RET')),
     lambda: (counts() == PLAIN and not placed(), (counts(), placed())))
case("a middle drag from a vertex does nothing", lambda: (drag((-.5, .5), (-.5, 0)), tap('RET')),
     lambda: (counts() == PLAIN and not placed(), (counts(), placed())))
case("a middle drag moves the last point", lambda: (click(-.5, .1), click(.5, -.2), drag((.5, -.2), (.5, .3))),
     lambda: (near(placed(), (-.5, .1), (.5, .3)), placed()))
case("a middle drag moves the first point",
     lambda: (click(-.5, .2), click(0, -.5), click(.5, .1), drag((-.5, .2), (-.5, -.2)), tap('RET')),
     lambda: (counts() == (19, 29, 11) and has(-.5, -.2), counts()))
case("a middle drag moves a point between", lambda: (click(-.5, .2), click(0, -.5), click(.5, .1),
                                                     drag((0, -.5), (.3, -.5))),
     lambda: (near(placed(), (-.5, .2), (.3, -.5), (.5, .1)), placed()))
case("Ctrl+Z takes back only the move", lambda: (click(-.5, .1), click(.5, -.2), drag((.5, -.2), (.5, .3)),
                                                 key('Z', ctrl=True)),
     lambda: (near(placed(), (-.5, .1), (.5, -.2)), placed()))
case("a middle drag on a new edge places no point", lambda: (click(-.5, .2), drag((.5, -.2), (.5, .3))),
     lambda: (near(placed(), (-.5, .2)), placed()))
case("left clicks go on after a middle drag", lambda: (click(-.5, .1), drag((-.5, .1), (-.5, .3)), click(.5, 0),
                                                       tap('RET')),
     lambda: (counts() == (18, 27, 10) and has(-.5, .3) and has(.5, 0), counts()))

run()
