"""ShrinkWrap and Proximity Wrap like Maya, from Deform > ShrinkWrap / Proximity Wrap and their option boxes (one maker
each, operators/deformers.create; the toward-centre point rule in operators/shrink_wrap_nodes.py; the points a new
deformer takes in operators/deform_points.points):
- the ShrinkWrap Options start values and Projection list: Toward Inner Object, Toward Center, Parallel To Axes,
  Vertex Normals, Closest; Closest If No Intersection, Bidirectional and Reverse off, Offset 0, no axis on.
- Projection Toward Inner Object (no inner object), Toward Center and Parallel To Axes with no axis on give the same
  points: each point moves to the first place where the segment from the point to the deformed object's pivot meets
  the target's surface; a point whose segment misses it stays, and a point inside the target moves when its segment
  leaves it. The node follows the target when it moves; on picked vertices only those points move.
- Closest moves every point to the nearest point of the target.
- Proximity Wrap on picked vertices (then the driver): only the picked vertices follow the driver.
- A mesh left in Edit Mode with picked vertices while another object is picked (and active) in Object Mode: Wrap,
  ShrinkWrap and Proximity Wrap take only those vertices."""

import math
from importlib import import_module

import bpy
from mathutils import Vector

import kit

deformers = import_module(kit.MODULE + ".operators.deformers")
sw_nodes = import_module(kit.MODULE + ".operators.shrink_wrap_nodes")
ow = import_module(kit.MODULE + ".operators.option_windows")
dag = import_module(kit.MODULE + ".operators.dag")

PROJECTIONS = ["Toward Inner Object", "Toward Center", "Parallel To Axes", "Vertex Normals", "Closest"]
FACETS = 0.01            # the sphere is made of flat faces


def _fresh():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for coll in (bpy.data.meshes, bpy.data.curves):
        for d in list(coll):
            coll.remove(d)
    bpy.context.view_layer.update()


def _cube(size=1.0):
    """pCube1: a cube of side ``size`` around its pivot, 4 divisions a side (98 points)."""
    bpy.ops.mesh.primitive_cube_add(size=size)
    ob = bpy.context.active_object
    ob.name, ob.data.name = "pCube1", "pCubeShape1"
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.subdivide(number_cuts=3)
    bpy.ops.object.mode_set(mode='OBJECT')
    assert len(ob.data.vertices) == 98
    return ob


def _sphere(radius=1.0, z=0.0):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=radius, segments=96, ring_count=48, location=(0.0, 0.0, z))
    ob = bpy.context.active_object
    ob.name = "pSphere1"
    return ob


def _world(ob):
    bpy.context.view_layer.update()
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return [ob.matrix_world @ v.co for v in ev.data.vertices]


def _toward_center(p, c, s, r):
    """The rule: the first place where the segment p -> c meets the sphere (centre s, radius r), else p."""
    d = c - p
    f = p - s
    a, b, k = d.dot(d), 2.0 * f.dot(d), f.dot(f) - r * r
    disc = b * b - 4.0 * a * k
    if a < 1e-12 or disc < 0.0:
        return p
    q = math.sqrt(disc)
    for t in sorted(((-b - q) / (2.0 * a), (-b + q) / (2.0 * a))):
        if -1e-9 <= t <= 1.0 + 1e-9:
            return p + d * t
    return p


def _closest(p, s, r):
    return s + (p - s).normalized() * r


def _run_box(values):
    res = ow.run(ow.find_path("Deform/ShrinkWrap"), bpy.context, values)
    assert not isinstance(res, str), res


def _no_message(res):
    assert not isinstance(res, str), res


def _pick(*obs):
    dag.set_picked(bpy.context, list(obs))
    bpy.context.view_layer.objects.active = obs[-1]
    bpy.context.view_layer.update()


def _pick_points(ob, idx):
    for v in ob.data.vertices:
        v.select = v.index in idx
    for e in ob.data.edges:
        e.select = False
    for f in ob.data.polygons:
        f.select = False


def _front(ob):
    return [v.index for v in ob.data.vertices if v.co.y < -0.499 * ob.dimensions.y]


def _check(got, want, what, tol=FACETS):
    for i, (a, b) in enumerate(zip(got, want)):
        assert (a - b).length < tol, (what, i, tuple(a), tuple(b))


def test_option_box_start_values():
    window = ow.find_path("Deform/ShrinkWrap")
    assert window.title == "ShrinkWrap Options", window.title
    fields = {f.name: f for f in window.fields}
    assert list(fields["projection"].items) == PROJECTIONS, fields["projection"].items
    assert fields["projection"].default == "Toward Inner Object"
    for key in ("bidirectional", "reverse", "along_x", "along_y", "along_z"):
        assert fields[key].default is False, key
    assert fields["offset"].default == 0.0
    assert deformers.DEFAULTS['SHRINK_WRAP']["projection"] == "Toward Inner Object"


def test_toward_center_projections_give_the_same_points():
    """A cube of side 3 around a unit sphere, from the menu (Toward Inner Object) and the option box with each of the
    three projections: every point lands on the sphere toward the pivot, the same points each time."""
    results = []
    for what, run in (("Deform > ShrinkWrap", lambda: bpy.ops.allset.menu_item(item="Deform/ShrinkWrap")),
                      ("option box Toward Inner Object", lambda: _run_box({"projection": "Toward Inner Object"})),
                      ("option box Toward Center", lambda: _run_box({"projection": "Toward Center"})),
                      ("option box Parallel To Axes, no axis", lambda: _run_box({"projection": "Parallel To Axes"}))):
        _fresh()
        ob, sph = _cube(3.0), _sphere()
        rest = _world(ob)
        _pick(ob, sph)
        run()
        md = ob.modifiers.get("shrinkWrap1")
        assert md is not None and sw_nodes.is_node(md) and sw_nodes.target(md) == sph, (what, list(ob.modifiers))
        got = _world(ob)
        _check(got, [_toward_center(p, Vector(), Vector(), 1.0) for p in rest], what)
        results.append(got)
    for other in results[1:]:
        assert max((a - b).length for a, b in zip(results[0], other)) < 1e-6


def test_toward_center_follows_the_target():
    """A unit cube, the unit sphere moved up: points whose segment to the pivot meets the sphere land there, the
    others stay; far enough up nothing moves. The pivot stays where it is when the target moves."""
    _fresh()
    ob, sph = _cube(1.0), _sphere()
    rest = _world(ob)
    _pick(ob, sph)
    assert bpy.ops.allset.menu_item(item="Deform/ShrinkWrap") == {'FINISHED'}
    for z in (0.0, 0.25, 0.5, 2.0):
        sph.location.z = z
        got = _world(ob)
        want = [_toward_center(p, Vector(), Vector((0.0, 0.0, z)), 1.0) for p in rest]
        _check(got, want, z)
        if z == 2.0:
            assert max((a - b).length for a, b in zip(got, rest)) < 1e-6
        if z == 0.25:
            moved = sum((a - b).length > 1e-4 for a, b in zip(want, rest))
            assert 0 < moved < len(rest), moved            # some points' segments miss the sphere


def test_point_inside_the_target_moves_when_its_segment_leaves_it():
    _fresh()
    ob, sph = _cube(3.0), _sphere(1.0, 1.2)            # the pivot outside the sphere, the top centre inside it
    rest = _world(ob)
    _pick(ob, sph)
    assert bpy.ops.allset.menu_item(item="Deform/ShrinkWrap") == {'FINISHED'}
    got = _world(ob)
    top = next(i for i, p in enumerate(rest) if (p - Vector((0.0, 0.0, 1.5))).length < 1e-6)
    assert (got[top] - Vector((0.0, 0.0, 0.2))).length < FACETS, tuple(got[top])
    _check(got, [_toward_center(p, Vector(), sph.location.copy(), 1.0) for p in rest], "inside")


def test_toward_center_on_picked_vertices():
    _fresh()
    ob, sph = _cube(1.0), _sphere()
    front = _front(ob)
    assert len(front) == 25
    rest = _world(ob)
    _pick_points(ob, front)
    _pick_points(sph, ())
    _pick(ob, sph)
    bpy.ops.object.mode_set(mode='EDIT')
    assert bpy.ops.allset.menu_item(item="Deform/ShrinkWrap") == {'FINISHED'}
    sph.location.z = 0.5
    got = _world(ob)
    want = [_toward_center(p, Vector(), Vector((0.0, 0.0, 0.5)), 1.0) if i in front else p
            for i, p in enumerate(rest)]
    _check(got, want, "picked")
    assert any((got[i] - rest[i]).length > 1e-3 for i in front)


def test_closest():
    _fresh()
    ob, sph = _cube(3.0), _sphere()
    rest = _world(ob)
    _pick(ob, sph)
    _run_box({"projection": "Closest"})
    md = ob.modifiers["shrinkWrap1"]
    assert md.type == 'SHRINKWRAP' and md.wrap_method == 'NEAREST_SURFACEPOINT'
    _check(_world(ob), [_closest(p, Vector(), 1.0) for p in rest], "closest", 2 * FACETS)


def test_add_surfaces_keeps_the_rule():
    """Deform > ShrinkWrap > Add surfaces: a second object takes the same toward-centre node."""
    _fresh()
    ob, sph = _cube(3.0), _sphere()
    _pick(ob, sph)
    assert bpy.ops.allset.menu_item(item="Deform/ShrinkWrap") == {'FINISHED'}
    bpy.ops.mesh.primitive_cube_add(size=3.0, location=(0.0, 0.0, 0.0))
    other = bpy.context.active_object
    rest = _world(other)
    _pick(other, sph)
    assert bpy.ops.allset.shrink_wrap_edit(action='ADD_SURFACES') == {'FINISHED'}
    md = other.modifiers["shrinkWrap1"]
    assert sw_nodes.is_node(md) and sw_nodes.target(md) == sph
    _check(_world(other), [_toward_center(p, Vector(), Vector(), 1.0) for p in rest], "added")


def _edit_with(ob, idx, drv, drv_in_edit=True):
    """``ob``'s points ``idx`` picked in Edit Mode, then ``drv`` (active; in Edit Mode too, or picked in Object Mode
    afterwards like an Outliner Ctrl+click)."""
    _pick_points(ob, idx)
    if drv.type == 'MESH':
        _pick_points(drv, ())
    if drv_in_edit:
        _pick(ob, drv)
        bpy.ops.object.mode_set(mode='EDIT')
        return
    _pick(ob)
    bpy.ops.object.mode_set(mode='EDIT')
    drv.select_set(True)
    bpy.context.view_layer.objects.active = drv
    assert ob.mode == 'EDIT' and drv.mode == 'OBJECT' and bpy.context.mode == 'OBJECT'


def _only_picked_follow(base, run, drv_in_edit):
    _fresh()
    ob, sph = _cube(1.0), _sphere(1.5)
    front = _front(ob)
    rest = _world(ob)
    _edit_with(ob, front, sph, drv_in_edit)
    run()
    assert all(o.mode == 'OBJECT' for o in bpy.data.objects), [(o.name, o.mode) for o in bpy.data.objects]
    md = ob.modifiers.get(f"{base}1")
    assert md is not None, (base, list(ob.modifiers))
    vg = ob.vertex_groups[f"{base}1"]
    assert sorted(v.index for v in ob.data.vertices if any(g.group == vg.index for g in v.groups)) == front, base
    if base == "shrinkWrap":
        return
    made = _world(ob)
    assert max((a - b).length for a, b in zip(made, rest)) < 1e-5, (base, "moved when made")
    sph.location.z += 1.0
    after = _world(ob)
    for i, (a, b) in enumerate(zip(after, rest)):
        want = b + Vector((0.0, 0.0, 1.0)) if i in front else b
        assert (a - want).length < 1e-4, (base, i, tuple(a), tuple(want))


def test_proximity_wrap_on_picked_vertices():
    for run in (lambda: bpy.ops.allset.menu_item(item="Deform/Proximity Wrap"),
                lambda: _no_message(ow.run(ow.find_path("Deform/Proximity Wrap"), bpy.context, {}))):
        _only_picked_follow("proximityWrap", run, True)


def test_picked_vertices_then_an_object_in_object_mode():
    for base, path in (("wrap", "Deform/Wrap"), ("shrinkWrap", "Deform/ShrinkWrap"),
                       ("proximityWrap", "Deform/Proximity Wrap")):
        _only_picked_follow(base, lambda: bpy.ops.allset.menu_item(item=path), False)
