"""ShrinkWrap with an Offset onto a flat-shaded target gives the same points every run (operators/shrink_wrap_nodes.py,
set through shrink_wrap_nodes.set_ by every entry). Like Maya, the Offset goes along the shading normal at the place
reached; where that place is as near on two faces, or lies on an edge or a corner, the point takes one of those faces
(the place on it and its normal), the same face every run:
- a sphere inside a flat-shaded cube, Closest: a point as far from two faces of the cube goes to one of them;
- a cube around a flat-shaded sphere, Closest, Closest If No Intersection and Toward Inner Object + Reverse: a place
  on an edge or a corner of the sphere takes the normal of one face that meets there."""

import math
from importlib import import_module

import bpy
from mathutils import Vector

import kit
import test_shrink_wrap_one_rule as t
import test_shrink_wrap_projections_one_rule as tp

units = import_module(kit.MODULE + ".operators.units")

RUNS = 5
OFF = 0.2
SAME = 1e-5          # the same place reached through either face of an edge: equal to float precision


def _sphere_in_cube(values):
    """A sphere of radius 0.5 (20 x 20) inside a flat-shaded cube of side 2, wrapped onto it with ``values``."""
    t._fresh()
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, segments=20, ring_count=20)
    ob = bpy.context.active_object
    ob.name = "pSphere1"
    bpy.ops.mesh.primitive_cube_add(size=2.0)
    box = bpy.context.active_object
    box.name = "pCube1"
    bpy.ops.object.shade_flat()
    rest = t._world(ob)
    t._pick(ob, box)
    t._run_box(values)
    return rest, t._world(ob)


def _nearest_faces(p):
    """The axes of the cube's faces nearest to a point inside it."""
    far = max(abs(c) for c in p)
    return [j for j, c in enumerate(p) if abs(abs(c) - far) < 1e-6]


def _on_face(p, g, j, off):
    """``p`` moved to its nearest place on face ``j`` of the cube and then ``off`` along that face's normal."""
    q = p.copy()
    q[j] = math.copysign(1.0 + off, p[j])
    return (g - q).length < 1e-4


def _same_runs(runs, what, tol=0.0):
    for k, got in enumerate(runs[1:], 1):
        worst = max((a - b).length for a, b in zip(runs[0], got))
        assert worst <= tol, (what, k, worst)


def test_closest_two_faces_as_near_same_face_every_run():
    off = OFF / units.maya_unit(bpy.context.scene)
    runs = []
    for _ in range(RUNS):
        rest, got = _sphere_in_cube({"projection": "Closest", "offset": off})
        ties = 0
        for p, g in zip(rest, got):
            faces = _nearest_faces(p)
            ties += len(faces) > 1
            assert any(_on_face(p, g, j, off) for j in faces), (tuple(p), tuple(g))
        assert ties > 0
        runs.append(got)
    _same_runs(runs, "closest", SAME)


def _face_planes(ob):
    m = ob.matrix_world
    out = []
    for f in ob.data.polygons:
        c = m @ f.center
        n = (m.to_3x3() @ f.normal).normalized()
        r = max((m @ ob.data.vertices[v].co - c).length for v in f.vertices)
        out.append((c, n, r))
    return out


def _off_along_a_face(g, planes, off):
    """``g`` is ``off`` along the normal of a face from a place on that face."""
    for c, n, r in planes:
        q = g - n * off
        if abs((q - c).dot(n)) < 1e-4 and (q - c).length <= r + 1e-4:
            return True
    return False


def test_offset_on_sphere_edges_same_face_every_run():
    """A cube of side 3 (98 points) around a flat-shaded unit sphere at z 3: the places on its edges and corners."""
    off = OFF / units.maya_unit(bpy.context.scene)
    for values in ({"projection": "Closest"}, {"closest_if_no_intersection": True}, {"reverse": True}):
        runs = []
        for _ in range(RUNS):
            ob, sph, rest = tp._scene(at=(0.0, 0.0, 3.0))
            t._pick(sph)
            bpy.ops.object.shade_flat()
            t._pick(ob, sph)
            tp._box(dict(values, offset=off))
            got = t._world(ob)
            planes = _face_planes(sph)
            moved = [g for g, p in zip(got, rest) if (g - p).length > 1e-4]
            assert moved, values
            for g in moved:
                assert _off_along_a_face(g, planes, off), (values, tuple(g))
            runs.append(got)
        _same_runs(runs, values, SAME)


def test_offset_typed_on_the_node_matches_the_option_box():
    """Closest with Offset 0.2 from the option box, and Closest then Offset typed in the Channel Box or the Attribute
    Editor: the same points (the same face at every edge)."""
    off = OFF / units.maya_unit(bpy.context.scene)

    def made():
        ob, sph, _rest = tp._scene(at=(0.0, 0.0, 3.0))
        t._pick(sph)
        bpy.ops.object.shade_flat()
        t._pick(ob, sph)
        return ob

    ob = made()
    tp._box({"projection": "Closest", "offset": off})
    want = t._world(ob)
    for how, entry in (("Channel Box", tp._by_channel_box), ("Attribute Editor", tp._by_ae)):
        ob = made()
        tp._box({"projection": "Closest"})
        md = ob.modifiers["shrinkWrap1"]
        entry(ob, md, "offset", "%g" % OFF)
        assert abs(t.sw_nodes.get(md, "Offset") - off) < 1e-6, how
        got = t._world(ob)
        assert max((a - b).length for a, b in zip(want, got)) < SAME, how
