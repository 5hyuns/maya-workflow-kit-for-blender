"""Offset Curve on a curve with Bevel, Extrude or a fill: the copy follows the curve itself, the same as without them,
and the command always ends. It walked the curve's surface: four points, or round a closed one without end
(``kit.bounded`` makes that fail here instead of hanging Blender).

The kit's own rule: such a curve gives the result of the plain curve."""

from importlib import import_module

import bpy

import kit

curve_tools = import_module(kit.MODULE + ".operators.curve_tools")

LOOKS = ((0.0, 0.0), (0.1, 0.0), (0.0, 0.2), (0.1, 0.2))       # Bevel Depth, Extrude


def _curve(bezier, points, closed):
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for old in list(bpy.data.curves):
        bpy.data.curves.remove(old)
    data = bpy.data.curves.new("line", 'CURVE')
    data.dimensions = '3D'
    sp = data.splines.new('BEZIER' if bezier else 'POLY')
    pts = sp.bezier_points if bezier else sp.points
    pts.add(len(points) - 1)
    for p, co in zip(pts, points):
        if bezier:
            p.co, p.handle_left, p.handle_right = co
        else:
            p.co = (*co, 1.0)
    sp.use_cyclic_u = closed
    ob = bpy.data.objects.new("line", data)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    return ob


def _circle():
    h = 1.1045695
    return _curve(True, [((2, 0, 0), (2, -h, 0), (2, h, 0)), ((0, 2, 0), (h, 2, 0), (-h, 2, 0)),
                         ((-2, 0, 0), (-2, h, 0), (-2, -h, 0)), ((0, -2, 0), (-h, -2, 0), (h, -2, 0))], True)


def _rectangle():
    return _curve(False, [(0, 0, 0), (4, 0, 0), (4, 3, 0), (0, 3, 0)], True)


def _offset():
    """Curves > Offset > Offset Curve on the selected curve: (closed, points) of the copy; nothing else is left."""
    objects, curves = len(bpy.data.objects), len(bpy.data.curves)
    assert kit.bounded(curve_tools, bpy.ops.allset.menu_item, item="Curves/Offset/Offset Curve") == {'FINISHED'}
    now = (len(bpy.data.objects), len(bpy.data.curves))
    assert now == (objects + 1, curves + 1), (objects, curves, now, [c.name for c in bpy.data.curves])
    sp = bpy.data.objects["offsetNurbsCurve1"].data.splines[0]
    return sp.use_cyclic_u, [tuple(round(x, 4) for x in p.co[:3]) for p in sp.points]


def _check_circle():
    closed, pts = _offset()
    assert closed and len(pts) == 48, (closed, len(pts))
    radii = [(x * x + y * y) ** 0.5 for x, y, _z in pts]
    assert all(abs(r - 1.0) < 0.01 for r in radii) and all(z == 0.0 for _x, _y, z in pts), radii


def _check_rectangle():
    closed, pts = _offset()
    assert closed and len(pts) == 32, (closed, len(pts))
    assert pts[:2] == [(0.7071, 0.7071, 0.0), (0.4375, 1.0, 0.0)], pts[:2]


def test_closed_circle():
    for bevel, extrude in LOOKS:
        ob = _circle()
        ob.data.bevel_depth, ob.data.extrude = bevel, extrude
        _check_circle()
        assert abs(ob.data.bevel_depth - bevel) < 1e-6 and abs(ob.data.extrude - extrude) < 1e-6   # kept as it was


def test_closed_corners():
    for bevel, extrude in LOOKS:
        ob = _rectangle()
        ob.data.bevel_depth, ob.data.extrude = bevel, extrude
        _check_rectangle()


def test_open_line():
    for bevel, extrude in LOOKS:
        ob = _curve(False, [(0, 0, 0), (4, 0, 0)], False)
        ob.data.bevel_depth, ob.data.extrude = bevel, extrude
        closed, pts = _offset()
        assert not closed and len(pts) == 32, (closed, len(pts))
        assert (pts[0], pts[-1]) == ((0.0, 1.0, 0.0), (4.0, 1.0, 0.0)), (pts[0], pts[-1])


def test_filled_2d_curve():
    for make, check in ((_circle, _check_circle), (_rectangle, _check_rectangle)):
        ob = make()
        ob.data.dimensions = '2D'
        ob.data.fill_mode = 'BOTH'
        check()
        assert ob.data.fill_mode == 'BOTH'


def test_bevel_object():
    ob = _circle()
    profile = bpy.data.curves.new("profile", 'CURVE')
    sp = profile.splines.new('POLY')
    sp.points.add(2)
    sp.points[1].co, sp.points[2].co = (0.1, 0.0, 0.0, 1.0), (0.0, 0.1, 0.0, 1.0)
    sp.use_cyclic_u = True
    shape = bpy.data.objects.new("profile", profile)
    bpy.context.scene.collection.objects.link(shape)
    ob.data.bevel_mode, ob.data.bevel_object = 'OBJECT', shape
    _check_circle()


def test_driven_bevel():
    """A driver on Bevel Depth doesn't bring the tube back."""
    ob = _circle()
    ob.data.extrude = 0.2
    ob.data.driver_add("bevel_depth").driver.expression = "0.1"
    bpy.context.view_layer.update()
    assert abs(ob.data.bevel_depth - 0.1) < 1e-6
    _check_circle()
