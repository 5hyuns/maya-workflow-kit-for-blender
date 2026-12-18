"""Multi-Cut between points that share no face (GitHub #545): the cut runs across the faces in between, in the
plane through both points that holds the sum of their normals, for edge, vertex and face points alike."""

from importlib import import_module

import bmesh
from mathutils import Vector

import kit

mc = import_module(kit.MODULE + ".operators.multi_cut")


def _mesh(verts, faces):
    bm = bmesh.new()
    vs = [bm.verts.new(co) for co in verts]
    for f in faces:
        bm.faces.new([vs[i] for i in f])
    bm.normal_update()
    for seq in (bm.verts, bm.edges, bm.faces):
        seq.index_update()
        seq.ensure_lookup_table()
    return bm


def _strip(heights=None):
    """A 4 x 1 strip along x (y up): bottom row 0..4 at z = 0.5, top row 5..9 at z = -0.5; ``heights``: column ->
    y of both its vertices."""
    heights = heights or {}
    verts = [(-2.0 + c, heights.get(c, 0.0), 0.5 - r) for r in range(2) for c in range(5)]
    faces = [(c, c + 5, c + 6, c + 1) for c in range(4)]
    return _mesh(verts, faces)


def _cube():
    """A 2 x 2 x 2 cube around the origin."""
    verts = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    idx = {v: i for i, v in enumerate(verts)}

    def q(*cs):
        return tuple(idx[c] for c in cs)
    faces = [q((-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)), q((-1, -1, -1), (-1, 1, -1), (1, 1, -1), (1, -1, -1)),
             q((-1, -1, -1), (-1, -1, 1), (-1, 1, 1), (-1, 1, -1)), q((1, -1, -1), (1, 1, -1), (1, 1, 1), (1, -1, 1)),
             q((-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1)), q((-1, 1, -1), (-1, 1, 1), (1, 1, 1), (1, 1, -1))]
    return _mesh(verts, faces)


def _vert(bm, co):
    return next(v for v in bm.verts if (v.co - Vector(co)).length < 1e-6)


def _ep(bm, a, b, t_from_a):
    va, vb = _vert(bm, a), _vert(bm, b)
    e = next(e for e in va.link_edges if vb in e.verts)
    return ('EDGE', e.index, t_from_a if e.verts[0] is va else 1.0 - t_from_a)


def _vp(bm, co):
    return ('VERT', _vert(bm, co).index)


def _counts(bm):
    return len(bm.verts), len(bm.edges), len(bm.faces)


def _has(bm, co, tol=1e-5):
    return any((v.co - Vector(co)).length < tol for v in bm.verts)


def test_edge_points_across_a_flat_strip():
    bm = _strip()
    a, b = _ep(bm, (-2, 0, .5), (-2, 0, -.5), 0.5), _ep(bm, (2, 0, .5), (2, 0, -.5), 0.9)
    assert mc.accepts(bm, [a], b), "the cut can run across the three faces in between"
    crossings = mc.across(bm, a, b)
    assert [p[0] for p in crossings] == ['EDGE'] * 3, crossings
    edges = mc.cut(bm, [a, b])
    assert _counts(bm) == (15, 22, 8), _counts(bm)
    assert len(edges) == 4
    for x, z in ((-1, -0.1), (0, -0.2), (1, -0.3)):          # the straight line from z 0 to z -0.4
        assert _has(bm, (x, 0, z)), (x, z)
    bm.free()


def test_vertex_to_vertex_across_and_along_a_border():
    bm = _strip()
    mc.cut(bm, [_vp(bm, (-2, 0, .5)), _vp(bm, (2, 0, -.5))])
    assert _counts(bm) == (13, 20, 8), _counts(bm)
    for x, z in ((-1, .25), (0, 0), (1, -.25)):
        assert _has(bm, (x, 0, z)), (x, z)
    bm.free()
    bm = _strip()                                       # along the border edges: nothing to cut
    a, b = _vp(bm, (-2, 0, .5)), _vp(bm, (2, 0, .5))
    assert mc.accepts(bm, [a], b)
    mc.cut(bm, [a, b])
    assert _counts(bm) == (10, 13, 4), _counts(bm)
    bm.free()


def test_cut_through_an_existing_vertex():
    verts = [(-2.0 + c, 0.0, 2.0 - r) for r in range(5) for c in range(5)]
    faces = [(r * 5 + c, (r + 1) * 5 + c, (r + 1) * 5 + c + 1, r * 5 + c + 1) for r in range(4) for c in range(4)]
    bm = _mesh(verts, faces)
    mc.cut(bm, [_vp(bm, (-1, 0, 1)), _vp(bm, (1, 0, -1))])  # the diagonal passes the vertex at the origin
    assert _counts(bm) == (25, 42, 18), _counts(bm)
    bm.free()


def test_cut_stays_in_one_plane_on_a_bent_strip():
    bm = _strip({1: 0.6, 2: 1.5})
    a, b = _ep(bm, (-1, .6, .5), (-1, .6, -.5), 0.3), _ep(bm, (2, 0, .5), (2, 0, -.5), 0.9)
    S, E = mc._point_co(bm, a), mc._point_co(bm, b)
    n = mc._point_normal(bm, a) + mc._point_normal(bm, b)
    m = (E - S).cross(n).normalized()
    pts = [mc._point_co(bm, p) for p in mc.across(bm, a, b)]
    assert len(pts) == 2, pts
    assert all(abs(m.dot(p - S)) < 1e-6 for p in pts), "every crossing lies in the cut plane"
    mc.cut(bm, [a, b])
    assert _counts(bm) == (14, 20, 7), _counts(bm)
    bm.free()


def test_cube_takes_the_shorter_way():
    bm = _cube()
    a, b = _ep(bm, (-1, 1, 1), (1, 1, 1), 0.5), _ep(bm, (1, 1, -1), (1, -1, -1), 0.5)
    crossings = mc.across(bm, a, b)
    assert len(crossings) == 1 and (mc._point_co(bm, crossings[0]) - Vector((1, 1, 0))).length < 1e-6, crossings
    mc.cut(bm, [a, b])
    assert _counts(bm) == (11, 17, 8), _counts(bm)
    bm.free()


def test_opposite_normals_still_cut():
    bm = _cube()                                        # the two edge normals cancel: a start face sets the plane
    a, b = _ep(bm, (-1, -1, 1), (-1, 1, 1), 0.5), _ep(bm, (1, 1, -1), (1, -1, -1), 0.5)
    assert mc.accepts(bm, [a], b)
    mc.cut(bm, [a, b])
    assert _counts(bm) == (11, 17, 8), _counts(bm)
    bm.free()


def test_face_points_reach_across_faces():
    bm = _strip()
    a = _ep(bm, (-2, 0, .5), (-2, 0, -.5), 0.5)
    f0 = next(f for f in bm.faces if _vert(bm, (-2, 0, .5)) in f.verts)
    fp = ('FACE', f0.index, (-1.5, 0.0, 0.2))
    far = _ep(bm, (2, 0, .5), (2, 0, -.5), 0.5)
    assert mc.accepts(bm, [a], fp) and mc.accepts(bm, [a, fp], far)
    mc.cut(bm, [a, fp, far])
    assert _counts(bm) == (10 + 6, 13 + 10, 4 + 4), _counts(bm)
    assert _has(bm, (-1.5, 0, .2)) and _has(bm, (-1, 0, .2 * 6 / 7)), "straight on from the face point"
    bm.free()


def test_a_cut_starts_at_a_corner_but_never_ends_inside_a_face():
    bm = _strip()
    f0 = next(f for f in bm.faces if _vert(bm, (-2, 0, .5)) in f.verts)
    fp = ('FACE', f0.index, (-1.8, 0.0, 0.3))
    edge = _ep(bm, (-1, 0, .5), (-1, 0, -.5), 0.5)
    before = _counts(bm)
    assert mc.cut(bm, [edge, fp]) == [] and _counts(bm) == before, "the last point inside a face: no cut"
    assert mc.cut(bm, [fp]) == [] and _counts(bm) == before
    assert mc.cut(bm, [fp, _vp(bm, (-2, 0, .5))]) == [] and _counts(bm) == before, "only back to the nearest corner"
    edges = mc.cut(bm, [fp, edge])
    assert len(edges) == 2 and _counts(bm) == (12, 16, 5), (len(edges), _counts(bm))
    assert any({tuple(round(c, 4) for c in v.co) for v in e.verts} == {(-2, 0, .5), (-1.8, 0, .3)} for e in edges), \
        "joined to the nearest corner"
    bm.free()


def test_one_edge_point_is_a_vertex_on_the_edge():
    bm = _strip()
    n = _counts(bm)
    assert mc.cut(bm, [_ep(bm, (-1, 0, .5), (-1, 0, -.5), 0.25)]) == []
    assert _counts(bm) == (n[0] + 1, n[1] + 1, n[2]) and _has(bm, (-1, 0, .25)), _counts(bm)
    bm.free()


def test_a_cut_never_crosses_itself():
    bm = _strip()
    left, right = ((-1, 0, .5), (-1, 0, -.5)), ((0, 0, .5), (0, 0, -.5))
    pts = [_ep(bm, *left, 0.3), _ep(bm, *right, 0.3), _ep(bm, *right, 0.5)]
    assert not mc.accepts(bm, pts, _ep(bm, *left, 0.1)), "back over the first cut"
    assert mc.accepts(bm, pts, _ep(bm, *left, 0.8)), "beside it"
    assert mc.accepts(bm, pts, pts[0]), "closing at the first point"
    assert not mc.accepts(bm, pts, _ep(bm, (-2, 0, .5), (-2, 0, -.5), 0.0)), "also on the way across faces"
    assert mc.route(bm, [*pts, _ep(bm, *left, 0.1)], [None] * 4) is None and mc.route(bm, pts, [None] * 3) == [[]] * 3
    bm.free()


def test_a_moved_point_never_takes_the_cut_over_a_later_part():
    """The kept crossings of a later part are checked on every face it runs through, not only the first."""
    bm = _strip()
    c1, c2, c3, c4 = (((x, 0, .5), (x, 0, -.5)) for x in (-1, 0, 1, 2))
    back = [_ep(bm, *c3, 0.8), _ep(bm, *c2, 0.8)]                   # the way from the far edge back to the second
    pts = [_ep(bm, *c1, 0.3), _ep(bm, *c2, 0.3), _ep(bm, *c4, 0.8), _ep(bm, *c1, 0.8)]
    via = [[], [], [_ep(bm, *c3, 0.5)], back]
    assert mc.route(bm, pts, via) == via
    moved = [_ep(bm, *c1, 0.9), *pts[1:]]
    assert mc.route(bm, moved, [None, None, *via[2:]]) is None, "crossed on the last face of the kept part"
    bm.free()


def test_points_along_a_line_of_edges():
    verts = [(x, 0.0, z) for z in (1, 0, -1) for x in (-1, 0, 1)]
    bm = _mesh(verts, [(0, 3, 4, 1), (1, 4, 5, 2), (3, 6, 7, 4), (4, 7, 8, 5)])
    a, b = _ep(bm, (0, 0, 1), (0, 0, 0), 0.5), _ep(bm, (0, 0, 0), (0, 0, -1), 0.5)
    assert mc.across(bm, a, b, lambda co: Vector((0, -1, 0))) == [_vp(bm, (0, 0, 0))]
    assert mc.cut(bm, [a, b]) == [] and _counts(bm) == (11, 14, 4), _counts(bm)
    bm.free()


def test_the_cut_across_faces_is_straight_in_the_view():
    bm = _cube()
    a, b = _ep(bm, (-1, 1, 1), (1, 1, 1), 0.3), _ep(bm, (1, -1, -1), (1, 1, -1), 0.45)
    eye = Vector((5, 4, 6))
    for sight in (lambda co: co - eye, lambda co: -eye):            # perspective, parallel
        got = [mc._point_co(bm, p) for p in mc.across(bm, a, b, sight)]
        A, B = mc._point_co(bm, a), mc._point_co(bm, b)
        assert len(got) == 1, got
        assert abs((got[0] - A).dot((B - A).cross(sight(A)))) < 1e-5 and tuple(got[0])[:2] == (1.0, 1.0), got
    sight = lambda co: co - eye                                     # noqa: E731
    via = mc.route(bm, [a, b], [None, None], sight)
    path = mc.full_path([a, b], via)
    assert len(path) == 3 and mc.route(bm, [a, b], via) == via, "found once, kept when the view turns"
    mc.cut(bm, path)
    assert _counts(bm) == (11, 17, 8), _counts(bm)
    bm.free()


def test_a_slice_cuts_only_the_faces_the_line_passes():
    plane = Vector((0, 0, 0)), Vector((0, 0, 1))
    for reach, want in ((-0.5, (12, 16, 5)), (-0.1, (12, 16, 5)), (-1.2, (10, 13, 4)), (5.0, (15, 22, 8))):
        bm = _strip()
        mc.slice_mesh(bm, *plane, within=lambda co, reach=reach: co.x <= reach)
        assert _counts(bm) == want, (reach, _counts(bm))
        bm.free()
    bm = _strip()
    mc.slice_mesh(bm, *plane, within=lambda co: -1.5 < co.x < 1.5)
    assert _counts(bm) == (13, 18, 6), _counts(bm)
    bm.free()
