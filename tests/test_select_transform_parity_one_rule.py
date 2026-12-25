"""Selection / Move manipulator results like Maya, the maths behind them (the drags themselves:
tests/gui/gui_select_transform_parity.py, tests/gui/gui_issue438_edge_marquee.py).

- Edge marquee: a box across the middle of an edge (no end inside) picks it; a box round one corner picks both
  edges at that corner; a box inside a face, touching no edge, picks nothing.
- Move axis handle: the drag follows the point of the axis line nearest the view ray under the mouse
  (``manip_move.axis_line_param``), checked against a brute-force nearest point on rays of a perspective camera
  (mathutils vectors are single precision: within 1e-3).
"""
import math
from importlib import import_module

from mathutils import Vector

import kit

em = import_module(kit.MODULE + ".operators.edge_marquee")
mm = import_module(kit.MODULE + ".operators.manip_move")

# one square face seen from straight above, 100 px a side: corners (0, 0) (100, 0) (100, 100) (0, 100)
EDGES_A = [(0, 0), (100, 0), (100, 100), (0, 100)]
EDGES_B = [(100, 0), (100, 100), (0, 100), (0, 0)]


def _picked(rect):
    ok, _u0, _u1 = em.touching(EDGES_A, EDGES_B, rect)
    return [i for i, v in enumerate(ok) if v]


def test_edge_marquee_like_maya():
    assert _picked((40.0, -10.0, 60.0, 10.0)) == [0]             # across the middle of edge 0, no end inside
    assert _picked((90.0, -10.0, 110.0, 10.0)) == [0, 1]         # round the corner of edges 0 and 1
    assert _picked((30.0, 30.0, 70.0, 70.0)) == []               # inside the face only


def _ray(eye, forward, right, up, f_px, px, py):
    d = forward + right * px / f_px + up * py / f_px
    return eye.copy(), d.normalized()


def _nearest_param(origin, direction, center, axis):
    """Brute force: the axis parameter with the smallest distance to the ray."""
    def dist(s):
        p = center + axis * s
        t = max((p - origin).dot(direction), 0.0)
        return (origin + direction * t - p).length
    lo, hi = -50.0, 50.0
    for _ in range(200):
        a, b = lo + (hi - lo) / 3, hi - (hi - lo) / 3
        lo, hi = (lo, b) if dist(a) < dist(b) else (a, hi)
    return (lo + hi) / 2


def test_axis_handle_follows_the_axis_point_under_the_mouse():
    eye = Vector((4.0, -6.0, 5.0))
    forward = (-eye).normalized()
    right = forward.cross(Vector((0, 0, 1))).normalized()
    up = right.cross(forward)
    f_px = 900.0 / math.tan(math.radians(27.2))
    center = Vector()
    for axis in (Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1)), Vector((1, 1, 0)).normalized()):
        for px, py in ((60, 20), (160, 60), (-120, 40), (30, -200)):
            o, d = _ray(eye, forward, right, up, f_px, px, py)
            got = mm.axis_line_param(o, d, center, axis)
            want = _nearest_param(o, d, center, axis)
            assert got is not None and abs(got - want) < 1e-3, (axis, px, py, got, want)
    # a ray along the axis gives no point
    assert mm.axis_line_param(Vector((5, 0, 0)), Vector((-1, 0, 0)), center, Vector((1, 0, 0))) is None
