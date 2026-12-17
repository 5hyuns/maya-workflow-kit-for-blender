"""#767: Preferences > Cameras > View Fit > Fit factor, like Maya: the share of the 3D View that Frame Selected (F) and
Frame All (A) fill. Default 0.95; a smaller value frames from further away, a larger one closer."""

import math
from importlib import import_module

from mathutils import Matrix, Quaternion, Vector

import kit

framing = import_module(kit.MODULE + ".operators.framing")
view_frame = import_module(kit.MODULE + ".operators.view_frame")
prefs_data = import_module(kit.MODULE + ".ui.maya_prefs_data")
preferences = import_module(kit.MODULE + ".preferences")

SIZE = (1100, 700)


def _persp_win(lens=35.0, near=0.01, far=1000.0):
    w, h = SIZE
    half_w = near * 18.0 / lens
    half_h = half_w * h / w
    return Matrix(((near / half_w, 0, 0, 0), (0, near / half_h, 0, 0),
                   (0, 0, -(far + near) / (far - near), -2 * far * near / (far - near)),
                   (0, 0, -1, 0)))


def _dist(factor):
    rot = Quaternion((1, 0, 0), math.radians(62)) @ Quaternion((0, 0, 1), math.radians(45))
    cube = [Vector((x, y, z)) for x in (-0.5, 0.5) for y in (-0.5, 0.5) for z in (-0.5, 0.5)]
    return framing.fit(cube, rot, _persp_win(), 10.0, False, SIZE, (0, 0) + SIZE, factor=factor)[1]


def test_default_is_maya_fit_factor():
    p = preferences.get()
    p.property_unset("fit_factor")
    assert abs(p.fit_factor - 0.95) < 1e-6, p.fit_factor
    assert abs(view_frame.fit_factor() - framing.FIT) < 1e-6


def test_framing_follows_the_preference():
    p = preferences.get()
    try:
        p.fit_factor = 0.5
        assert abs(view_frame.fit_factor() - 0.5) < 1e-6
        far, near = _dist(view_frame.fit_factor()), _dist(0.95)
        assert far > near * 1.5, (far, near)
        p.fit_factor = 1.0
        assert _dist(view_frame.fit_factor()) < near, "1.0 frames closer than 0.95"
    finally:
        p.property_unset("fit_factor")


def test_cameras_page_has_the_fit_factor_row():
    page = next(pg for pg in prefs_data.PAGES if pg[0] == "CAMERAS")
    rows = [row for _title, section in page[4] for row in section]
    assert ("pref", "fit_factor", "Fit factor") in rows, rows
    assert any(title == "View Fit" for title, _rows in page[4])
