"""Quad Draw on a live plane, top view, real clicks: dots in any order, Shift+click fill. Like Maya the face points
run counter-clockwise from after the point nearest the mouse, the points are numbered in that order, a later
face starts at the nearest point, nothing is left selected and each face has its own UVs, 0-1 from its first point."""
import os
import sys
from importlib import import_module
import bmesh
import bpy
from mathutils import Quaternion, Vector
from bpy_extras import view3d_utils
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, setup, load_maya_layout, step, run, ev, view3d, win, check

C = {}
mod = lambda n: import_module(MODULE + '.' + n)
BL, BR, TR, TL = (0.0, 0.0), (2.0, 0.0), (2.0, 2.0), (0.0, 2.0)


def override():
    a, r = view3d()
    return bpy.context.temp_override(window=win(), area=a, region=r)


def mouse(p, **kw):
    a, r = view3d()
    s = view3d_utils.location_3d_to_region_2d(r, a.spaces.active.region_3d, Vector((p[0], p[1], 0.0)))
    ev('MOUSEMOVE', 'NOTHING', x=r.x + round(s.x), y=r.y + round(s.y), **kw)


def mesh():
    b = bmesh.from_edit_mesh(bpy.context.edit_object.data)
    pts = [(round(v.co.x, 1), round(v.co.y, 1)) for v in b.verts]
    faces = [[v.index for v in f.verts] for f in b.faces]
    selected = any(e.select for e in (*b.verts, *b.edges, *b.faces))
    return pts, faces, selected, all(f.normal.z > .999 for f in b.faces)


@step
def prepare():
    setup()
    load_maya_layout()


@step
def scene():
    with override():
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        bpy.ops.mesh.primitive_plane_add(size=12)
        mod('operators.live').set_objects(bpy.context.scene, [bpy.context.object])
        bpy.ops.object.select_all(action='DESELECT')
        bpy.ops.allset.quad_draw_start()
        a, r = view3d()
        rv = a.spaces.active.region_3d
        rv.view_rotation = Quaternion((1, 0, 0, 0))
        rv.view_perspective = 'ORTHO'
        rv.view_location = (2, 2, 0)
        rv.view_distance = 9


def clicks(points):
    for p in points:
        @step
        def press(p=p):
            mouse(p)
            ev('LEFTMOUSE', 'PRESS')

        @step
        def release():
            ev('LEFTMOUSE', 'RELEASE')


def fill(at):
    @step
    def hover():
        mouse(at, shift=True)

    @step
    def press():
        ev('LEFTMOUSE', 'PRESS', shift=True)

    @step
    def release():
        ev('LEFTMOUSE', 'RELEASE', shift=True)


clicks((TR, BR, BL, TL))
fill((1.2, 1.2))


@step
def first_quad():
    ob = bpy.context.edit_object
    pts, faces, selected, up = mesh()
    check('Quad Draw drew a new polySurface1', ob is not None and ob.name == 'polySurface1')
    check('first face: points from after the nearest one, counter-clockwise, numbered in that order',
          pts == [TL, BL, BR, TR] and faces == [[0, 1, 2, 3]])
    check('first face faces the viewer and nothing is selected', up and not selected)


clicks(((4.0, 2.0), (4.0, 0.0)))
fill((3.2, 1.2))


@step
def second_quad():
    pts, faces, selected, up = mesh()
    check('second face starts at the point nearest the mouse; new points numbered in fill order',
          pts[4:] == [(4.0, 0.0), (4.0, 2.0)] and faces[1:] == [[5, 3, 2, 4]])
    check('second face faces the viewer and nothing is selected', up and not selected)
    b = bmesh.from_edit_mesh(bpy.context.edit_object.data)
    layer = b.loops.layers.uv.active
    uvs = [[tuple(round(c, 3) for c in l[layer].uv) for l in f.loops] for f in b.faces] if layer else None
    check('each face its own UVs, 0-1 from its first point', uvs == [[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]] * 2)
    ev('ESC', 'PRESS'); ev('ESC', 'RELEASE')


run()
