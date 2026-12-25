"""Quad Draw on a live plane, top view, real clicks: like Maya, a Shift+click amid three points (three dots, or two
corners of a quad and one dot) makes no face and reports nothing; the dots stay. A fourth dot then makes the quad."""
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


def faces_dots():
    b = bmesh.from_edit_mesh(bpy.context.edit_object.data)
    return len(b.faces), len(b.verts)


REPORTS = []


def quad_draw_reports():
    return len(REPORTS)


@step
def reports_before():
    # every report the Quad Draw tool makes is kept
    cls = mod('operators.quad_draw').ALLSET_OT_quad_draw
    cls.report = lambda self, kind, message: REPORTS.append(message)
    C['reports'] = quad_draw_reports()


clicks(((-1.5, 3.5), (0.0, 3.5), (-0.8, 4.6)))
fill((-0.8, 3.9))


@step
def three_dots():
    check('three dots + Shift+click: no face, the three dots stay', faces_dots() == (0, 3))
    check('three dots + Shift+click: nothing reported', quad_draw_reports() == C['reports'])


clicks((BL, BR, TR, TL))
fill((1.1, 1.1))


@step
def four_dots_make_the_quad():
    check('four dots around the mouse still make a quad', faces_dots() == (1, 7))
    C['reports'] = quad_draw_reports()


clicks(((3.0, 1.0),))
fill((2.3, 1.0))


@step
def two_corners_and_a_dot():
    check('two corners of a quad + one dot + Shift+click: no triangle', faces_dots() == (1, 8))
    check('two corners of a quad + one dot + Shift+click: nothing reported', quad_draw_reports() == C['reports'])
    ev('ESC', 'PRESS'); ev('ESC', 'RELEASE')


run()
