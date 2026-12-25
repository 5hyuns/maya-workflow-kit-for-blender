"""Quad Draw Shift+click fill, like Maya: the face points run counter-clockwise on screen and end at the point nearest
the mouse (a later face starts from that point), whatever order the dots were placed in; the dots become the mesh's
last points, numbered in that order; each face gets its own UVs, 0-1 from its first point. Seen from above (top
view, x right, y up)."""
from importlib import import_module

import bmesh
import bpy
from mathutils import Vector

import kit

geo = import_module(kit.MODULE + ".operators.quad_draw_geometry")
state = import_module(kit.MODULE + ".operators.quad_draw_state")
fill = import_module(kit.MODULE + ".operators.quad_draw_fill")

PX = 100.0          # screen pixels per unit (top view)


def _uvs(ob):
    bm = bmesh.from_edit_mesh(ob.data)
    layer = bm.loops.layers.uv.active
    assert layer is not None and layer.name == "map1"
    return [[tuple(round(c, 6) for c in loop[layer].uv) for loop in f.loops] for f in bm.faces]


SQUARE_UV = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]


def _start():
    if bpy.context.object is not None and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    me = bpy.data.meshes.new("polySurface1")
    me.uv_layers.new(name="map1")
    ob = bpy.data.objects.new("polySurface1", me)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    return ob


def _dots(ob, points):
    bm = bmesh.from_edit_mesh(ob.data)
    for p in points:
        geo.add_dot(bm, Vector((p[0], p[1], 0.0)))
    bmesh.update_edit_mesh(ob.data)


def _fill(ob, mouse):
    """What a Shift+click at ``mouse`` (units) does: the fill ring the tool plans, then the face."""
    bm = bmesh.from_edit_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    xy = [(v.co.x * PX, v.co.y * PX) for v in bm.verts]
    allowed = [v.is_boundary or not v.link_faces for v in bm.verts]
    edges = [(e.verts[0].index, e.verts[1].index) for e in bm.edges]
    counts = [len(e.link_faces) for e in bm.edges]
    faces = [tuple(v.index for v in f.verts) for f in bm.faces]
    screen = fill.ScreenFill(xy, allowed, edges, counts, faces, world=[tuple(v.co) for v in bm.verts])
    m = (mouse[0] * PX, mouse[1] * PX)
    ring = screen.plan(m)
    assert ring is not None, mouse
    face = state.apply_fill(ob, geo.fill_ring(ring, screen.xy, m))
    assert face is not None, mouse
    bmesh.update_edit_mesh(ob.data)


def _mesh(ob):
    bm = bmesh.from_edit_mesh(ob.data)
    pts = [(round(v.co.x, 6), round(v.co.y, 6)) for v in bm.verts]
    faces = [[v.index for v in f.verts] for f in bm.faces]
    up = all(f.normal.z > 0.999 for f in bm.faces)
    selected = [e for e in (*bm.verts, *bm.edges, *bm.faces) if e.select]
    return pts, faces, up, selected


BL, BR, TR, TL = (0.0, 0.0), (2.0, 0.0), (2.0, 2.0), (0.0, 2.0)


def test_first_quad_runs_from_after_the_nearest_point_whatever_the_click_order():
    for order in ((BL, BR, TR, TL), (TR, BR, BL, TL), (BR, TL, BL, TR), (TL, BL, BR, TR)):
        ob = _start()
        _dots(ob, order)
        _fill(ob, (1.1, 1.1))           # nearest TR
        pts, faces, up, selected = _mesh(ob)
        assert pts == [TL, BL, BR, TR] and faces == [[0, 1, 2, 3]], (order, pts, faces)
        assert up and not selected, (order, up, selected)


def test_later_quads_start_at_the_nearest_point_and_number_new_points_in_fill_order():
    ob = _start()
    _dots(ob, (BL, BR, TR, TL))
    _fill(ob, (1.1, 1.1))
    _dots(ob, ((4.0, 0.0), (4.0, 2.0)))
    _fill(ob, (3.1, 1.1))
    pts, faces, up, _ = _mesh(ob)
    assert pts[4:] == [(4.0, 0.0), (4.0, 2.0)] and faces[1] == [5, 3, 2, 4], (pts, faces)
    _dots(ob, ((2.0, 4.0), (0.0, 4.0)))          # placed right to left; numbered in fill order
    _fill(ob, (1.1, 3.1))
    _dots(ob, ((4.0, 4.0),))
    _fill(ob, (3.1, 3.1))
    pts, faces, up, selected = _mesh(ob)
    assert pts == [TL, BL, BR, TR, (4.0, 0.0), (4.0, 2.0), (0.0, 4.0), (2.0, 4.0), (4.0, 4.0)], pts
    assert faces == [[0, 1, 2, 3], [5, 3, 2, 4], [7, 6, 0, 3], [8, 7, 3, 5]], faces
    assert up and not selected
    assert _uvs(ob) == [SQUARE_UV] * 4, _uvs(ob)


def test_a_mesh_without_uvs_gets_map1():
    ob = _start()
    ob.data.uv_layers.remove(ob.data.uv_layers[0])
    _dots(ob, (BL, BR, (4.0, 2.0), TL))
    _fill(ob, (1.3, 0.9))           # nearest BR: the face runs (4, 2), TL, BL, BR
    assert _uvs(ob) == [[(0.0, 0.0), (1.0, 0.0), (1.0, 0.5), (0.5, 0.5)]], _uvs(ob)


def test_loose_dots_left_over_stay_dots():
    ob = _start()
    _dots(ob, ((5.0, 5.0), BL, BR, TR, TL))
    _fill(ob, (1.1, 1.1))
    bm = bmesh.from_edit_mesh(ob.data)
    left = geo.dots(bm)
    assert len(left) == 1 and tuple(left[0].co) == (5.0, 5.0, 0.0), [tuple(v.co) for v in left]
    assert [[tuple(v.co[:2]) for v in f.verts] for f in bm.faces] == [[TL, BL, BR, TR]]
