"""B + drag in a 3D View sets the Soft Select radius like Maya (one owner: taphold.soft_radius_from_drag).

With LMB the radius grows by the drag's length to the right (shrinks to the left), as a scene length at the
selection's depth; with MMB the radius is the drag's length to the right, counted from 0. Outside a 3D View (no
length per pixel) the drag keeps doubling the radius every 100 px. GUI: tests/gui/gui_step129_soft_select.py."""

from importlib import import_module

import kit

taphold = import_module(kit.MODULE + ".operators.taphold")


def _near(a, b):
    assert abs(a - b) < 1e-6, (a, b)


def test_lmb_adds_the_drag_length_at_the_selection():
    per_px = 0.01
    _near(taphold.soft_radius_from_drag(2.0, 100, per_px, 'LEFTMOUSE'), 3.0)
    _near(taphold.soft_radius_from_drag(2.0, -100, per_px, 'LEFTMOUSE'), 1.0)
    _near(taphold.soft_radius_from_drag(4.0, 100, per_px, 'LEFTMOUSE'), 5.0)
    _near(taphold.soft_radius_from_drag(2.0, 300, per_px, 'LEFTMOUSE'), 5.0)
    # twice as far from the camera: one pixel is twice as long there
    _near(taphold.soft_radius_from_drag(2.0, 100, 2 * per_px, 'LEFTMOUSE'), 4.0)
    assert taphold.soft_radius_from_drag(2.0, -100000, per_px, 'LEFTMOUSE') > 0


def test_mmb_sets_the_drag_length_from_zero():
    per_px = 0.01
    for start in (2.0, 4.0):
        _near(taphold.soft_radius_from_drag(start, 100, per_px, 'MIDDLEMOUSE'), 1.0)
    assert taphold.soft_radius_from_drag(4.0, -50, per_px, 'MIDDLEMOUSE') < 1e-3


def test_outside_a_3d_view_the_drag_doubles():
    _near(taphold.soft_radius_from_drag(2.0, 100, None, 'LEFTMOUSE'), 4.0)
    _near(taphold.soft_radius_from_drag(2.0, 100, None, 'MIDDLEMOUSE'), 4.0)


def test_the_b_binding_drags_through_the_owner():
    import inspect
    src = inspect.getsource(taphold.SoftSelectBinding.drag)
    assert "soft_radius_from_drag" in src and "radius_from_drag(" not in src.replace("soft_radius_from_drag(", "")
