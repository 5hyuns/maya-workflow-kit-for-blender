"""Rotate manipulator ring drag like Maya (``manip_rotate.sphere_point`` / ``ring_turn``, the left drag of every ring):
the mouse is put on the manipulator's sphere round the pivot (its front where the mouse is over it, its outline
outside it) and the selection turns by the angle about the ring's axis between the sphere points of the press and of
the mouse now.

- a ring seen face on turns by the angle the mouse goes round the pivot on screen, also far outside the ring;
- following a ring seen at a slant with the mouse keeps its point under the mouse: the turn is the angle between the
  ring points (the screen angle round the pivot is not);
- dragging across a slanted ring from its outline turns less than the screen angle round the pivot;
- a middle drag with an active ring turns by the length of the mouse move from the press, 0.36 degrees a pixel,
  positive when it goes mostly right or down, negative mostly left or up (as far across as up or down: up or down
  counts).
"""
import math
from importlib import import_module
from types import SimpleNamespace

from mathutils import Matrix, Vector

import kit

mr = import_module(kit.MODULE + ".operators.manip_rotate")

W, H = 1600, 900
LENS_PX = 1400.0


def _view(eye, target=Vector()):
    eye = Vector(eye)
    rot = (target - eye).to_track_quat('-Z', 'Y').to_matrix().to_4x4()
    view = (Matrix.Translation(eye) @ rot).inverted()
    n, f = 0.1, 1000.0
    win = Matrix(((2 * LENS_PX / W, 0, 0, 0), (0, 2 * LENS_PX / H, 0, 0),
                  (0, 0, -(f + n) / (f - n), -2 * f * n / (f - n)), (0, 0, -1, 0)))
    rv3d = SimpleNamespace(is_perspective=True, view_matrix=view, window_matrix=win, perspective_matrix=win @ view,
                           view_rotation=rot.to_quaternion(), view_perspective='PERSP')
    region = SimpleNamespace(width=W, height=H, x=0, y=0)
    return region, rv3d


def _px(region, rv3d, p):
    v = rv3d.perspective_matrix @ Vector((*p, 1.0))
    return Vector(((v.x / v.w + 1) * region.width / 2, (v.y / v.w + 1) * region.height / 2))


def _turn(region, rv3d, center, radius, axis, path):
    """The whole turn of a drag along the region points ``path`` (press first)."""
    prev = mr.sphere_point(region, rv3d, center, radius, path[0])
    total = 0.0
    for m in path[1:]:
        cur = mr.sphere_point(region, rv3d, center, radius, m)
        d = mr.ring_turn(prev, cur, axis)
        if d is not None:
            total += d
            prev = cur
    return total


def _screen_turn(c2, path):
    total = 0.0
    for a, b in zip(path, path[1:]):
        u, v = a - c2, b - c2
        total += math.atan2(u.x * v.y - u.y * v.x, u.dot(v))
    return total


def test_face_on_ring_turns_by_the_screen_angle():
    region, rv3d = _view((0, 0, 10))
    c2 = _px(region, rv3d, (0, 0, 0))
    radius = 0.6
    r_px = (_px(region, rv3d, (radius, 0, 0)) - c2).length
    p0 = c2 + Vector((r_px, 0))
    for d in ((0, -30), (0, -60), (0, -240), (0, 60), (40, 0), (60, 60)):
        path = [p0 + Vector(d) * (i / 25) for i in range(26)]
        got = _turn(region, rv3d, Vector(), radius, Vector((0, 0, 1)), path)
        want = _screen_turn(c2, path)
        assert abs(got - want) < 2e-3, (d, math.degrees(got), math.degrees(want))


def test_following_a_slanted_ring_keeps_its_point_under_the_mouse():
    region, rv3d = _view((4, 5, 6))
    radius = 0.6
    c2 = _px(region, rv3d, (0, 0, 0))
    axis = Vector((0, 0, 1))                # the ring in the XY plane, seen from above at a slant

    def ring(a):
        return _px(region, rv3d, (radius * math.cos(math.radians(a)), radius * math.sin(math.radians(a)), 0))
    eye = Vector((4, 5, 6))
    for a0, a1 in ((10, 60), (30, 80), (60, 20)):
        mid = Vector((math.cos(math.radians((a0 + a1) / 2)), math.sin(math.radians((a0 + a1) / 2)), 0))
        assert mid.dot(eye) > 0             # the front half of the ring
        path = [ring(a0 + (a1 - a0) * i / 30) for i in range(31)]
        got = math.degrees(_turn(region, rv3d, Vector(), radius, axis, path))
        assert abs(got - (a1 - a0)) < 0.5, (a0, a1, got)
        assert abs(math.degrees(_screen_turn(c2, path)) - (a1 - a0)) > 3.0       # the screen angle is not it


def test_slanted_ring_from_its_outline_turns_less_than_the_screen_angle():
    region, rv3d = _view((4, 5, 6))
    radius = 0.6
    c2 = _px(region, rv3d, (0, 0, 0))
    r_px = (_px(region, rv3d, (radius, 0, 0)) - c2).length
    # the sphere's outline seen from the eye: the press 2 px outside it, on the screen right of the pivot
    eye = Vector((4, 5, 6))
    half = math.asin(radius / eye.length)
    out_px = math.tan(half) * LENS_PX * 1.0
    p0 = c2 + Vector((out_px + 2.0, 0))
    for d in ((0, -60), (0, 60)):
        path = [p0 + Vector(d) * (i / 25) for i in range(26)]
        got = abs(_turn(region, rv3d, Vector(), radius, Vector((0, 0, 1)), path))     # the ring round the up axis
        screen = abs(_screen_turn(c2, path))
        assert 0.3 * screen < got < 0.85 * screen, (d, math.degrees(got), math.degrees(screen), r_px)


def _middle(path):
    return math.degrees(mr.middle_turn(path[0], path[-1]))


def test_middle_drag_turns_by_the_mouse_travel():
    def line(d, n=25):
        return [(100 + round(d[0] * i / n), 500 + round(d[1] * i / n)) for i in range(n + 1)]
    # window coordinates: y goes up
    for d, want in (((60, 0), 21.6), ((-60, 0), -21.6), ((0, -60), 21.6), ((0, 60), -21.6), ((120, 0), 43.2),
                    ((60, -60), 30.547), ((60, 60), -30.547), ((60, 30), 24.15), ((30, 60), -24.15)):
        got = _middle(line(d))
        assert abs(got - want) < 0.05, (d, got, want)
    # back and forth: right 60 then left 30 (the move from the press counts)
    path = line((60, 0)) + [(160 - round(30 * i / 25), 500) for i in range(1, 26)]
    assert abs(_middle(path) - 10.8) < 1e-6


def test_trackball_turn_is_applied_about_its_own_axis():
    """The trackball drag's rotate settings (``_kwargs``) turn the selection right-handed about the turn's axis, and
    the arcball turn takes the press point of the sphere to the point under the mouse."""
    import bpy
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.active_object
    axis = Vector((0.3, -0.5, 0.8)).normalized()
    drag = SimpleNamespace(trackball=True, _tb_axis=axis)
    kw = mr.ALLSET_OT_manip_rotate._kwargs(drag)
    bpy.ops.transform.rotate(value=0.7, **kw)
    bpy.context.view_layer.update()
    want = Matrix.Rotation(0.7, 3, axis)
    got = ob.matrix_world.to_3x3()
    assert max(abs(got[i][j] - want[i][j]) for i in range(3) for j in range(3)) < 1e-5, (got, want)
    region, rv3d = _view((4, 5, 6))
    c2 = _px(region, rv3d, (0, 0, 0))
    a = mr.sphere_point(region, rv3d, Vector(), 0.6, c2 + Vector((10, 12)))
    b = mr.sphere_point(region, rv3d, Vector(), 0.6, c2 + Vector((50, -20)))
    q = a.rotation_difference(b)
    assert (q @ a - b).length < 1e-5
