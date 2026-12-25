"""Curves, surfaces and lattice edits give Maya's result: Create > NURBS Primitives > Circle (the menu and the option
box values: periodic cubic CVs or an open degree 1 polygon, first CV and direction), Curves > Insert Knot (one more
CV, the shape kept), Surfaces > Planar (the filled surface lies in the curve's own plane, a curve off one plane is
refused) and Deform > Lattice > Remove Lattice Tweaks / Reset Lattice (tweaks gone; Reset also puts the lattice back
on its base: translate, rotate and scale)."""

import math
from importlib import import_module

import bmesh
import bpy
from mathutils import Vector

import kit

create = import_module(kit.MODULE + ".operators.create")
curves_maya = import_module(kit.MODULE + ".operators.curves_maya")
cm = import_module(kit.MODULE + ".operators.curves_math")
surfaces_maya = import_module(kit.MODULE + ".operators.surfaces_maya")


def _clear():
    if bpy.context.active_object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for coll in (bpy.data.meshes, bpy.data.curves, bpy.data.lattices):
        for d in list(coll):
            coll.remove(d)
    us = bpy.context.scene.unit_settings
    us.system, us.length_unit, us.scale_length = 'METRIC', 'METERS', 1.0


def _select(*obs):
    for o in bpy.context.scene.objects:
        o.select_set(o in obs)
    bpy.context.view_layer.objects.active = obs[-1] if obs else None


def _cvs(ob):
    sp = ob.data.splines[0]
    return [ob.matrix_world @ Vector(p.co[:3]) for p in sp.points]


def _near(a, b, eps=1e-4):
    return (Vector(a) - Vector(b)).length < eps


# --- Create > NURBS Primitives > Circle --------------------------------------------------------------------------

def test_circle_from_the_menu_is_eight_periodic_cvs_from_45_degrees():
    _clear()
    assert bpy.ops.allset.menu_item(item="Create/NURBS Primitives/Circle") == {'FINISHED'}
    ob = bpy.context.active_object
    sp = ob.data.splines[0]
    assert ob.name == "nurbsCircle1"
    assert sp.type == 'NURBS' and sp.order_u == 4 and sp.use_cyclic_u and len(sp.points) == 8
    r = 6.0 / (4.0 + 2.0 * math.cos(math.radians(45)))       # CVs of a periodic cubic through the unit circle
    want = [(r * math.cos(math.radians(45 + 45 * i)), r * math.sin(math.radians(45 + 45 * i)), 0.0) for i in range(8)]
    got = _cvs(ob)
    assert all(_near(a, b) for a, b in zip(got, want)), got


def test_circle_option_values_sections_and_degree():
    cases = (
        # (sections, degree, points, cyclic, first point)
        (6, 3, 6, True, (6.0 / (4.0 + 2.0 * math.cos(math.radians(60))) * math.cos(math.radians(30)),
                         6.0 / (4.0 + 2.0 * math.cos(math.radians(60))) * math.sin(math.radians(30)), 0.0)),
        (3, 3, 4, True, (1.5, 0.0, 0.0)),            # a cubic circle has at least 4 sections
        (6, 1, 7, False, (0.0, 1.0, 0.0)),           # degree 1: an open polygon, its last point on its first
        (3, 1, 4, False, (0.0, 1.0, 0.0)),
    )
    for sections, degree, n, cyclic, first in cases:
        _clear()
        create.create(bpy.context, 'NURBS_CIRCLE', overrides={"sections": sections, "degree": degree})
        ob = bpy.context.active_object
        sp = ob.data.splines[0]
        got = _cvs(ob)
        assert len(got) == n and sp.use_cyclic_u == cyclic and sp.order_u == degree + 1, (sections, degree, got)
        assert _near(got[0], first), (sections, degree, got[0])
        a0 = math.atan2(got[0].y, got[0].x)
        a1 = math.atan2(got[1].y, got[1].x)
        assert 0 < (a1 - a0) % (2 * math.pi) < math.pi, (sections, degree)      # counter-clockwise seen from +Z
        if degree == 1:
            assert _near(got[-1], got[0])
            assert all(abs(p.length - 1.0) < 1e-4 for p in got)


# --- Curves > Insert Knot ------------------------------------------------------------------------------------------

def test_insert_knot_adds_one_cv_and_keeps_the_shape():
    cvs = [(0.0, 0.0, 0.0), (2.0, 1.0, 0.0), (4.0, -1.0, 0.0), (6.0, 0.0, 0.0), (8.0, 2.0, 0.0), (10.0, 0.0, 0.0)]
    knots = [0.0, 0.0, 0.0, 1.0, 2.0, 3.0, 3.0, 3.0]
    c = curves_maya.MCurve(cvs, knots, 3)
    for u in (1.5, 0.25):
        nc = curves_maya.apply_knots(c, [(u, 1)])
        assert len(nc.cvs) == len(cvs) + 1 and cm.multiplicity(nc.knots, u) == 1, u
        for k in range(31):
            t = 3.0 * k / 30
            a = cm.evaluate(cvs, knots, 3, t)
            b = cm.evaluate(nc.cvs, nc.knots, 3, t)
            assert _near(a, b, 1e-6), (u, t, a, b)
        # the CVs outside the changed spans stay where they were
        assert _near(nc.cvs[0], cvs[0]) and _near(nc.cvs[-1], cvs[-1]) and _near(nc.cvs[-2], cvs[-2])
    # the menu item on a picked CV of a curve: one more point, same shape
    _clear()
    data = bpy.data.curves.new("curveShape1", 'CURVE')
    data.dimensions = '3D'
    sp = data.splines.new('NURBS')
    sp.points.add(len(cvs) - 1)
    for p, co in zip(sp.points, cvs):
        p.co = (*co, 1.0)
    sp.order_u = 4
    sp.use_endpoint_u = True
    ob = bpy.data.objects.new("curve1", data)
    bpy.context.collection.objects.link(ob)
    before = curves_maya.read_spline(sp)
    _select(ob)
    bpy.ops.object.mode_set(mode='EDIT')
    for i, p in enumerate(ob.data.splines[0].points):
        p.select = i == 2
    assert bpy.ops.allset.menu_item(item="Curves/Insert Knot") == {'FINISHED'}
    bpy.ops.object.mode_set(mode='OBJECT')
    after = curves_maya.read_spline(ob.data.splines[0])
    assert len(after.cvs) > len(before.cvs)
    a0, a1 = before.knots[0], before.knots[-1]
    b0, b1 = after.knots[0], after.knots[-1]
    for k in range(21):
        t = k / 20
        a = cm.evaluate(before.cvs, before.knots, 3, a0 + (a1 - a0) * t)
        b = cm.evaluate(after.cvs, after.knots, 3, b0 + (b1 - b0) * t)
        assert _near(a, b, 1e-4), (t, a, b)


# --- Surfaces > Planar ---------------------------------------------------------------------------------------------

def _filled(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    vs = [ob.matrix_world @ v.co for v in me.vertices]
    n = sum(p.area for p in me.polygons)            # the filled area (object scale 1)
    ev.to_mesh_clear()
    lo = Vector([min(v[i] for v in vs) for i in range(3)])
    hi = Vector([max(v[i] for v in vs) for i in range(3)])
    return lo, hi, n


def _planar_of(curve):
    _select(curve)
    assert bpy.ops.allset.menu_item(item="Surfaces/Planar") == {'FINISHED'}
    s = bpy.context.active_object
    assert s.name.startswith("planarTrimmedSurface") and s is not curve
    assert [o.name for o in bpy.context.selected_objects] == [s.name]
    return s


def test_planar_fills_the_curve_in_its_own_plane():
    for normal, flat in (((0, 1, 0), 2), ((0, 0, 1), 1), ((1, 0, 0), 0)):     # scene Y up: XY, XZ, YZ planes
        _clear()
        create.create(bpy.context, 'NURBS_CIRCLE', overrides={"normalX": normal[0], "normalY": normal[1],
                                                               "normalZ": normal[2], "radius": 2.0})
        curve = bpy.context.active_object
        curve.location = (1.0, 2.0, 3.0)
        bpy.context.view_layer.update()
        lo, hi, area = _filled(_planar_of(curve))
        assert abs(area - math.pi * 4.0) < 0.3, (normal, area)
        for i in range(3):
            c = (1.0, 2.0, 3.0)[i]
            if i == flat:
                assert abs(lo[i] - c) < 1e-4 and abs(hi[i] - c) < 1e-4, (normal, lo, hi)
            else:
                assert abs(lo[i] - (c - 2.0)) < 0.05 and abs(hi[i] - (c + 2.0)) < 0.05, (normal, lo, hi)


def test_planar_follows_its_curve_off_the_xy_plane():
    _clear()
    create.create(bpy.context, 'NURBS_CIRCLE', overrides={"normalX": 0, "normalY": 0, "normalZ": 1, "radius": 2.0})
    curve = bpy.context.active_object
    s = _planar_of(curve)
    for p in curve.data.splines[0].points:            # the circle grows in its plane (XZ)
        p.co = (p.co[0] * 1.5, p.co[1], p.co[2] * 1.5, p.co[3])
    curve.data.update_tag()
    surfaces_maya.refresh_surfaces(bpy.context.scene, {curve.name})
    lo, hi, area = _filled(s)
    assert abs(area - math.pi * 9.0) < 0.6, area
    assert abs(lo.y) < 1e-4 and abs(hi.y) < 1e-4 and abs(hi.x - 3.0) < 0.1 and abs(hi.z - 3.0) < 0.1, (lo, hi)


def test_planar_refuses_a_curve_off_one_plane():
    _clear()
    data = bpy.data.curves.new("curveShape1", 'CURVE')
    data.dimensions = '3D'
    sp = data.splines.new('NURBS')
    sp.points.add(3)
    for p, co in zip(sp.points, ((0, 0, 0), (2, 0, 0), (2, 2, 1), (0, 2, 0))):
        p.co = (*co, 1.0)
    sp.use_cyclic_u = True
    sp.order_u = 4
    ob = bpy.data.objects.new("curve1", data)
    bpy.context.collection.objects.link(ob)
    _select(ob)
    bpy.ops.allset.menu_item(item="Surfaces/Planar")
    assert [o.name for o in bpy.data.objects] == ["curve1"]
    assert bpy.ops.allset.surface_planar() == {'CANCELLED'}


# --- Deform > Lattice > Remove Lattice Tweaks / Reset Lattice ------------------------------------------------------

def _cube(name="pCube1", size=2.0):
    me = bpy.data.meshes.new(name + "Shape")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=size)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _lattice_scene(move_transform):
    _clear()
    cube = _cube()
    _select(cube)
    assert bpy.ops.allset.menu_item(item="Deform/Lattice") == {'FINISHED'}
    lob = bpy.data.objects["ffd1Lattice"]
    rest = lob.matrix_world.copy()
    pt = lob.data.points[len(lob.data.points) // 2 + 1]
    pt.co_deform = Vector(pt.co) + Vector((0.0, 0.0, 0.25))
    if move_transform:
        lob.location.x += 0.7
        lob.rotation_euler.z += math.radians(20)
    bpy.context.view_layer.update()
    _select(lob)
    return cube, lob, rest


def _cube_points(cube):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = cube.evaluated_get(dg)
    me = ev.to_mesh()
    out = [cube.matrix_world @ v.co for v in me.vertices]
    ev.to_mesh_clear()
    return out


def test_remove_lattice_tweaks_keeps_the_transform():
    for moved in (False, True):
        cube, lob, rest = _lattice_scene(moved)
        m = lob.matrix_world.copy()
        assert bpy.ops.allset.menu_item(item="Deform/Lattice#2/Remove Lattice Tweaks") == {'FINISHED'}
        assert all((Vector(p.co_deform) - Vector(p.co)).length < 1e-9 for p in lob.data.points)
        assert all(abs(a - b) < 1e-6 for ra, rb in zip(lob.matrix_world, m) for a, b in zip(ra, rb)), moved


def test_reset_lattice_puts_it_back_on_its_base():
    for moved in (False, True):
        cube, lob, rest = _lattice_scene(moved)
        assert bpy.ops.allset.menu_item(item="Deform/Lattice#2/Reset Lattice") == {'FINISHED'}
        bpy.context.view_layer.update()
        assert all((Vector(p.co_deform) - Vector(p.co)).length < 1e-9 for p in lob.data.points)
        assert all(abs(a - b) < 1e-6 for ra, rb in zip(lob.matrix_world, rest) for a, b in zip(ra, rb)), moved
        rest_pts = [cube.matrix_world @ v.co for v in cube.data.vertices]
        assert all((a - b).length < 1e-4 for a, b in zip(_cube_points(cube), rest_pts)), moved
