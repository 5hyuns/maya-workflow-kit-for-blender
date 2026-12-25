"""Quad Draw Shift+click, like Maya: the fill makes quads only. Three points around the mouse (three dots, two
corners of a face and one dot, the open corner of an L of three quads) make no face; neither does a Shift+click
outside every quad. Seen from above (top view, x right, y up)."""
from importlib import import_module

import bmesh

import kit
import test_quad_draw_fill_parity_one_rule as qf

geo = import_module(kit.MODULE + ".operators.quad_draw_geometry")
fill = import_module(kit.MODULE + ".operators.quad_draw_fill")


def _plan(ob, mouse):
    """The ring the tool plans for a Shift+click at ``mouse`` (units), or None."""
    bm = bmesh.from_edit_mesh(ob.data)
    bm.verts.index_update()
    bm.edges.index_update()
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    xy = [(v.co.x * qf.PX, v.co.y * qf.PX) for v in bm.verts]
    allowed = [v.is_boundary or not v.link_faces for v in bm.verts]
    edges = [(e.verts[0].index, e.verts[1].index) for e in bm.edges]
    counts = [len(e.link_faces) for e in bm.edges]
    faces = [tuple(v.index for v in f.verts) for f in bm.faces]
    screen = fill.ScreenFill(xy, allowed, edges, counts, faces, world=[tuple(v.co) for v in bm.verts])
    return screen.plan((mouse[0] * qf.PX, mouse[1] * qf.PX))


def test_three_dots_make_no_face():
    for dots, mouse in ((((0, 0), (2, 0), (1, 2)), (1, 0.7)), (((-1, -1), (1.5, -1.2), (0, 1.5)), (0.1, -0.3))):
        for order in (dots, dots[::-1]):
            ob = qf._start()
            qf._dots(ob, order)
            assert _plan(ob, mouse) is None, order


def test_two_corners_of_a_quad_and_one_dot_make_no_triangle():
    ob = qf._start()
    qf._dots(ob, (qf.BL, qf.BR, qf.TR, qf.TL))
    qf._fill(ob, (1.1, 1.1))
    qf._dots(ob, ((3.0, 1.0),))
    assert _plan(ob, (2.3, 1.0)) is None


def test_the_open_corner_of_an_l_makes_no_triangle():
    ob = qf._start()
    bm = bmesh.from_edit_mesh(ob.data)
    v = {(x, y): bm.verts.new((x, y, 0)) for x in (0, 1, 2) for y in (0, 1, 2) if (x, y) != (2, 2)}
    for x, y in ((0, 0), (1, 0), (0, 1)):
        bm.faces.new([v[x, y], v[x + 1, y], v[x + 1, y + 1], v[x, y + 1]])
    bmesh.update_edit_mesh(ob.data)
    assert _plan(ob, (1.3, 1.3)) is None


def test_four_dots_but_the_mouse_outside_them_make_nothing():
    ob = qf._start()
    qf._dots(ob, (qf.BL, qf.BR, qf.TR, qf.TL))
    assert _plan(ob, (4.0, -3.0)) is None
    assert set(_plan(ob, (1.1, 1.1))) == {0, 1, 2, 3}


def test_the_pure_fill_order_makes_quads_only():
    assert geo.fill_order([(0, 0), (100, 0), (50, 100)], (50, 30)) is None
    assert sorted(geo.fill_order([(0, 0), (100, 0), (100, 100), (0, 100)], (50, 50))) == [0, 1, 2, 3]
