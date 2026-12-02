"""Component pivot edits are undo steps, like Maya's: in mesh component mode a drag of the pivot handles (D held) and
a pivot pick on a vertex each go back with Ctrl+Z and forward again with Shift+Z; the components stay."""

import os
import sys
from importlib import import_module

import bmesh
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d, region_2d_to_location_3d
from mathutils import Matrix, Quaternion, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, load_maya_layout, run, scale, setup, step, tap, view3d, win  # noqa: E402

C = {}
STEPS = 8


def mod(name):
    return import_module(f"{MODULE}.{name}")


def in_3d(fn, **kw):
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region, **kw):
        return fn()


def screen(world):
    _area, region = view3d()
    p = location_3d_to_region_2d(region, region.data, world)
    return Vector((region.x + p.x, region.y + p.y))


def px_world(at):
    _area, region = view3d()
    p = location_3d_to_region_2d(region, region.data, at)
    w = region_2d_to_location_3d(region, region.data, p + Vector((1, 0)), at)
    return (w - at).length


def cursor():
    return bpy.context.scene.cursor


def r3(v):
    return tuple(round(x, 3) for x in v)


def ob():
    return bpy.data.objects["Cube"]


def verts():
    return [ob().matrix_world @ v.co for v in bmesh.from_edit_mesh(ob().data).verts]


def same(a, b, eps=1e-6):
    return len(a) == len(b) and all((p - q).length < eps for p, q in zip(a, b))


def x_arrow():
    mf = mod("ui.manipulator_frame")
    c = C["c"] = in_3d(lambda: mf.pivot_frame(bpy.context, 'TRANSLATE')[0])
    length = mod("ui.manipulator").ARROW_PX * bpy.context.preferences.view.gizmo_size / 75.0 * scale()
    return screen(c + Vector((1, 0, 0)) * length * 0.6 * px_world(c))


def undo():
    ev('Z', 'PRESS', ctrl=True)
    ev('Z', 'RELEASE', ctrl=True)


def redo():
    ev('LEFT_SHIFT', 'PRESS', shift=True)
    ev('Z', 'PRESS', shift=True)
    ev('Z', 'RELEASE', shift=True)
    ev('LEFT_SHIFT', 'RELEASE')


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_scene():
    if "Cube" not in bpy.data.objects:
        me = bpy.data.meshes.new("Cube")
        pts = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
        me.from_pydata(pts, [], [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
        bpy.context.scene.collection.objects.link(bpy.data.objects.new("Cube", me))
    o = ob()
    for other in bpy.context.view_layer.objects:
        other.select_set(other == o)
        if other != o:
            other.hide_set(True)
    bpy.context.view_layer.objects.active = o
    _area, region = view3d()
    rv3d = region.data
    rv3d.view_perspective = 'PERSP'
    rv3d.view_rotation = Quaternion((0.88, 0.36, 0.11, 0.28)).normalized()
    rv3d.view_location = (0, 0, 0)
    rv3d.view_distance = 9.0
    cursor().matrix = Matrix.Identity(4)
    in_3d(lambda: bpy.ops.object.mode_set(mode='EDIT'))
    bm = bmesh.from_edit_mesh(o.data)
    for v in bm.verts:
        v.select = v.co.z > 0
    bm.select_flush(True)
    bmesh.update_edit_mesh(o.data)
    bpy.context.scene.tool_settings.transform_pivot_point = 'BOUNDING_BOX_CENTER'
    ev('MOUSEMOVE', 'NOTHING', x=region.x + int(region.width * 0.85), y=region.y + int(region.height * 0.85))
    tap('W')


@step
def s_undo_push():
    in_3d(lambda: bpy.ops.ed.undo_push(message="pivot undo case"))
    C["verts"] = verts()
    ev('D', 'PRESS')


@step
def s_d_held():
    check("D held starts the component pivot edit", mod("operators.hold").COMPONENT.on)
    C["p0"] = cursor().matrix.copy()


def drag(name, aim, to):
    def s_aim():
        C[name] = aim()
        p = C[name]
        ev('MOUSEMOVE', 'NOTHING', x=int(p.x), y=int(p.y))
        ev('MOUSEMOVE', 'NOTHING', x=int(p.x) + 1, y=int(p.y))

    def s_press():
        ev('LEFTMOUSE', 'PRESS', x=int(C[name].x), y=int(C[name].y))

    def mover(i):
        def mv():
            p = C[name]
            q = p + (to(p) - p) * (i / STEPS)
            ev('MOUSEMOVE', 'NOTHING', x=int(q.x), y=int(q.y))
        return mv

    def s_release():
        q = to(C[name])
        ev('LEFTMOUSE', 'RELEASE', x=int(q.x), y=int(q.y))

    for fn in (s_aim, s_press, *[mover(i) for i in range(1, STEPS + 1)], s_release):
        step(fn)


drag("pivx", x_arrow, lambda p: p + Vector((60, 0)))


@step
def s_dragged():
    d = cursor().location - C["p0"].translation
    check(f"the X arrow drags the pivot {r3(d)}", d.length > 0.1)
    C["p1"] = cursor().matrix.copy()


click_at = {}


@step
def s_pick_hover():
    v = ob().matrix_world @ ob().data.vertices[0].co
    for vv in bmesh.from_edit_mesh(ob().data).verts:
        if vv.co.z < 0 and vv.co.x > 0 and vv.co.y < 0:
            v = ob().matrix_world @ vv.co
    click_at["v"] = v
    p = screen(v)
    ev('MOUSEMOVE', 'NOTHING', x=int(p.x) - 1, y=int(p.y))
    ev('MOUSEMOVE', 'NOTHING', x=int(p.x), y=int(p.y))


@step
def s_pick_press():
    p = screen(click_at["v"])
    ev('LEFTMOUSE', 'PRESS', x=int(p.x), y=int(p.y))


@step
def s_pick_release():
    p = screen(click_at["v"])
    ev('LEFTMOUSE', 'RELEASE', x=int(p.x), y=int(p.y))


@step
def s_picked():
    check(f"a click on a vertex puts the pivot there ({r3(cursor().location)} vs {r3(click_at['v'])})",
          (cursor().location - click_at["v"]).length < 1e-5)
    C["p2"] = cursor().matrix.copy()
    ev('D', 'RELEASE')


@step
def s_undo1():
    undo()


@step
def s_undone1():
    check(f"Ctrl+Z takes the pick back ({r3(cursor().location)} vs {r3(C['p1'].translation)})",
          (cursor().location - C["p1"].translation).length < 1e-5
          and not mod("operators.hold").turned(cursor().matrix.to_3x3(), C["p1"].to_3x3()))
    undo()


@step
def s_undone2():
    check(f"Ctrl+Z again takes the drag back ({r3(cursor().location)} vs {r3(C['p0'].translation)})",
          (cursor().location - C["p0"].translation).length < 1e-5)
    check("the components stay", same(verts(), C["verts"]))
    redo()


@step
def s_redone1():
    check(f"Shift+Z brings the drag forward ({r3(cursor().location)})",
          (cursor().location - C["p1"].translation).length < 1e-5)
    redo()


@step
def s_redone2():
    check(f"Shift+Z brings the pick forward ({r3(cursor().location)})",
          (cursor().location - C["p2"].translation).length < 1e-5
          and not mod("operators.hold").turned(cursor().matrix.to_3x3(), C["p2"].to_3x3()))


@step
def s_back():
    in_3d(lambda: bpy.ops.object.mode_set(mode='OBJECT'))


run()
