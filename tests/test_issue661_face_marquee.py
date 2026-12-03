"""#661: the face marquee rules on screen polygons. Whole face picks every polygon a rectangle touches (a side across
it, a corner inside it, or the rectangle inside the polygon); Center picks the polygons whose mean corner is inside.
Faces start at Whole face in the 3D View and the UV Editor. The real drags: tests/gui/gui_issue661_face_marquee.py."""

from importlib import import_module

import numpy as np

import kit

fm = import_module(kit.MODULE + ".operators.face_marquee")


def _grid():
    """Four unit squares in a 2 x 2 block from (0, 0) to (2, 2): points r * 3 + c at (c, r)."""
    xy = np.array([(c, r) for r in range(3) for c in range(3)], float)
    quads = [(0, 1, 4, 3), (1, 2, 5, 4), (3, 4, 7, 6), (4, 5, 8, 7)]
    cv = np.array([v for q in quads for v in q])
    cn = np.array([q[(k + 1) % 4] for q in quads for k in range(4)])
    cf = np.repeat(np.arange(4), 4)
    return xy, cv, cn, cf


def test_whole_and_center():
    xy, cv, cn, cf = _grid()
    strip = (0.2, 0.9, 1.8, 1.1)               # across the middle line: touches all four, holds no centre
    assert fm.polygon_hits(xy, cv, cn, cf, 4, strip, True).tolist() == [True] * 4
    assert fm.polygon_hits(xy, cv, cn, cf, 4, strip, False).tolist() == [False] * 4
    inside = (0.4, 0.4, 0.6, 0.6)              # inside the first square, round its centre
    assert fm.polygon_hits(xy, cv, cn, cf, 4, inside, True).tolist() == [True, False, False, False]
    assert fm.polygon_hits(xy, cv, cn, cf, 4, inside, False).tolist() == [True, False, False, False]
    corner = (1.9, 1.9, 3.0, 3.0)              # holds one corner of the last square only
    assert fm.polygon_hits(xy, cv, cn, cf, 4, corner, True).tolist() == [False, False, False, True]
    away = (5.0, 5.0, 6.0, 6.0)
    assert not fm.polygon_hits(xy, cv, cn, cf, 4, away, True).any()


def test_points_behind_the_view_do_not_count():
    xy, cv, cn, cf = _grid()
    ok = np.ones(9, bool)
    ok[0] = False                              # the first square's corner is behind the camera
    hits = fm.polygon_hits(xy, cv, cn, cf, 4, (0.0, 0.0, 2.0, 2.0), True, ok)
    assert hits.tolist() == [False, True, True, True]


def test_start_values():
    prefs = import_module(kit.MODULE + ".preferences").get()
    assert prefs.select_faces_with == 'WHOLE' and prefs.uv_select_faces_with == 'WHOLE'
    assert fm.whole_3d() and fm.whole_uv()
