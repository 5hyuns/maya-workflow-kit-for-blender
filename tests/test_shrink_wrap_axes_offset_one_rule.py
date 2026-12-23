"""ShrinkWrap like Maya, from the option box, the Channel Box and the Attribute Editor (the point rule in one node,
operators/shrink_wrap_nodes.py):
- Parallel To Axes with several axes on: one ray along the sum of the axes that are on (X and Z: (1, 0, 1) / sqrt 2),
  not a ray per axis; Bidirectional off: that way only; on: the nearer of that way and the opposite one, the forward
  one where both are as far.
- Toward the centre with Reverse: from the point away from the centre, with no end; with Bidirectional alone the way
  toward the centre still ends at the centre; with Reverse and Bidirectional it goes on through the centre.
- Offset: along the target's shading normal at the place reached: on a flat-shaded cube the face's normal (all the
  way to its edges), on a smooth-shaded cube the corner normals blended across the face."""

import math
from importlib import import_module

import bpy
from mathutils import Vector

import kit
import test_shrink_wrap_one_rule as t
import test_shrink_wrap_projections_one_rule as tp

units = import_module(kit.MODULE + ".operators.units")

ORIGIN = Vector()
AXES = {"along_x": Vector((1.0, 0.0, 0.0)), "along_y": Vector((0.0, 1.0, 0.0)), "along_z": Vector((0.0, 0.0, 1.0))}
TIE = 1e-5


def _first(p, d, s, r):
    h = tp._hit_sphere(p, d, s, r)
    return h if h is not None else None


def _sum_ray(p, s, r, axes, bidirectional=False):
    """Maya's rule: one ray along the normalized sum of the axes on; Bidirectional: the nearer of + / -, + on a tie."""
    d = sum((AXES[a] for a in axes), Vector()).normalized()
    plus = _first(p, d, s, r)
    if not bidirectional:
        return plus[0] if plus else p
    minus = _first(p, -d, s, r)
    if plus and (not minus or plus[1] - TIE <= minus[1]):
        return plus[0]
    return minus[0] if minus else p


def _per_axis_nearest(p, s, r, axes):
    hits = [h for h in (_first(p, AXES[a], s, r) for a in axes) if h]
    return min(hits, key=lambda h: h[1])[0] if hits else p


AT = Vector((0.6, 0.0, 0.4))


def test_several_axes_one_ray_along_their_sum():
    """A cube of side 3 around a unit sphere at (0.6, 0, 0.4): for X + Z, X + Y, Y + Z and all three, Bidirectional
    off and on, every point follows the one summed ray; at least one point differs from the nearest per-axis hit."""
    differs = 0
    for axes in (("along_x", "along_z"), ("along_x", "along_y"), ("along_y", "along_z"),
                 ("along_x", "along_y", "along_z")):
        for bidirectional in (False, True):
            values = dict({a: True for a in axes}, projection="Parallel To Axes", bidirectional=bidirectional)
            _ob, _sph, rest, got = tp._made(values, at=AT)
            want = [_sum_ray(p, AT, 1.0, axes, bidirectional) for p in rest]
            t._check(got, want, (axes, bidirectional))
            assert tp._moved(got, rest) > 0, (axes, bidirectional)
            if not bidirectional:
                differs += sum((g - _per_axis_nearest(p, AT, 1.0, axes)).length > 0.05 for g, p in zip(got, rest))
    assert differs > 0


def test_bidirectional_tie_takes_the_forward_way():
    """Along Y alone with the sphere centred on y 0: a point on y 0 is as far from the sphere both ways; it goes +Y."""
    s = Vector((0.0, 0.0, 0.0))
    _ob, _sph, rest, got = tp._made({"projection": "Parallel To Axes", "along_y": True, "bidirectional": True},
                                    cube=1.0, radius=2.0, at=s)
    ties = [i for i, p in enumerate(rest) if abs(p.y) < 1e-6]
    assert ties
    for i in ties:
        assert got[i].y > 1.0, (tuple(rest[i]), tuple(got[i]))


def _reverse_scene(values):
    return tp._made(values, at=(0.0, 0.0, 3.0))


def test_reverse_and_bidirectional_through_the_centre():
    """A cube of side 3 at the origin, a unit sphere at z 3 (outside it): Reverse moves the top centre point out to
    the sphere; Bidirectional alone the same (toward the centre stops there); Reverse and Bidirectional also move the
    bottom centre point, through the centre, up to the sphere."""
    top, bottom, pole = Vector((0.0, 0.0, 1.5)), Vector((0.0, 0.0, -1.5)), Vector((0.0, 0.0, 2.0))
    for projection in ("Toward Inner Object", "Toward Center"):
        for flags, moved in (({}, ()), ({"reverse": True}, (top,)), ({"bidirectional": True}, (top,)),
                             ({"reverse": True, "bidirectional": True}, (top, bottom))):
            _ob, _sph, rest, got = _reverse_scene(dict(flags, projection=projection))
            went = [rest[i] for i, (g, p) in enumerate(zip(got, rest)) if (g - p).length > 1e-4]
            assert len(went) == len(moved) and all(any((w - m).length < 1e-6 for w in went) for m in moved), \
                (projection, flags, [tuple(w) for w in went])
            for m in moved:
                i = next(i for i, p in enumerate(rest) if (p - m).length < 1e-6)
                assert (got[i] - pole).length < t.FACETS, (projection, flags, tuple(got[i]))


# --- Offset along the target's shading normal -----------------------------------------------------------------

def _wrapped_in_cube(smooth, values):
    """A sphere of radius 0.5 (20 x 20) inside a cube of side 2, shrink-wrapped onto it with ``values``."""
    t._fresh()
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, segments=20, ring_count=20)
    ob = bpy.context.active_object
    ob.name = "pSphere1"
    bpy.ops.mesh.primitive_cube_add(size=2.0)
    box = bpy.context.active_object
    box.name = "pCube1"
    if smooth:
        bpy.ops.object.shade_smooth()
    else:
        bpy.ops.object.shade_flat()
    rest = t._world(ob)
    t._pick(ob, box)
    t._run_box(values)
    return rest, t._world(ob)


def _box_hit(q):
    """The place on the cube (side 2) where the ray from the origin through q meets it."""
    return q / max(abs(c) for c in q)


def _face_normals(hit):
    """The normals of the faces of the cube (side 2) that the place ``hit`` lies on."""
    return [Vector(tuple(math.copysign(1.0, c) if k == j else 0.0 for k in range(3)))
            for j, c in enumerate(hit) if abs(abs(c) - 1.0) < 1e-6]


def _closest_hit(p):
    """The nearest place on the cube (side 2) to a point inside it, and the faces that are nearest."""
    far = max(abs(c) for c in p)
    out = []
    for j, c in enumerate(p):
        if abs(abs(c) - far) < 1e-6:
            q = p.copy()
            q[j] = math.copysign(1.0, c)
            out.append(q)
    return out


def test_offset_flat_faces_take_the_face_normal():
    """Flat-shaded cube, Offset 0.2: Closest and Toward Inner Object + Reverse put each point 0.2 from the place
    reached along that face's normal, also next to the edges; a place right on an edge takes one of its faces."""
    u = units.maya_unit(bpy.context.scene)
    off = 0.2
    for values in ({"projection": "Closest"}, {"reverse": True}):
        rest, got = _wrapped_in_cube(False, dict(values, offset=off / u))
        for p, g in zip(rest, got):
            if values.get("reverse"):
                hits = [_box_hit(p)]
            else:
                hits = _closest_hit(p)
            wants = [h + n * off for h in hits for n in _face_normals(h)]
            assert min((g - w).length for w in wants) < 1e-4, (values, tuple(p), tuple(g))


def test_offset_smooth_faces_blend_the_corner_normals():
    """Smooth-shaded cube (corner normals (+-1, +-1, +-1) / sqrt 3), Offset 0.2: the normal blended across the face,
    which on this cube points from its centre through the place reached."""
    u = units.maya_unit(bpy.context.scene)
    off = 0.2
    tilted = 0
    for values in ({"projection": "Closest"}, {"reverse": True}):
        rest, got = _wrapped_in_cube(True, dict(values, offset=off / u))
        for p, g in zip(rest, got):
            hits = [_box_hit(p)] if values.get("reverse") else _closest_hit(p)
            wants = [h + h.normalized() * off for h in hits]
            assert min((g - w).length for w in wants) < 1e-3, (values, tuple(p), tuple(g))
            tilted += min((g - w).length for h in hits for w in (h + n * off for n in _face_normals(h))) > 0.02
    assert tilted > 0


# --- the same from the Channel Box and the Attribute Editor --------------------------------------------------------

def test_axes_and_reverse_changed_on_the_node_match_the_option_box():
    for values, typed, at in (
            ({"projection": "Parallel To Axes", "along_x": True, "along_z": True},
             [("projection", "Parallel To Axes"), ("alongX", "on"), ("alongZ", "on")], tuple(AT)),
            ({"reverse": True, "bidirectional": True}, [("reverse", "on"), ("bidirectional", "on")],
             (0.0, 0.0, 3.0))):
        _ob, _sph, _rest, want = tp._made(values, at=at)
        for how, entry in (("Channel Box", tp._by_channel_box), ("Attribute Editor", tp._by_ae)):
            ob, sph, _rest = tp._scene(at=at)
            t._pick(ob, sph)
            assert bpy.ops.allset.menu_item(item="Deform/ShrinkWrap") == {'FINISHED'}
            md = ob.modifiers["shrinkWrap1"]
            for key, text in typed:
                entry(ob, md, key, text)
            got = t._world(ob)
            assert max((a - b).length for a, b in zip(want, got)) < 1e-5, (how, values)
