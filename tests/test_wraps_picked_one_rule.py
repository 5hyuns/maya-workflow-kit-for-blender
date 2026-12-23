"""Wrap, ShrinkWrap and Curve Warp on picked vertices, like Maya, from Deform > Wrap / ShrinkWrap / Curve Warp and
their option boxes (one maker each, operators/deformers.create, the points from deform_points.points):
- Wrap / ShrinkWrap: only the picked vertices are deformed (the node's weights = those vertices); the others never
  move. Wrap moves nothing when it is made and the picked vertices follow the influence object.
- Curve Warp deforms whole objects only: picked vertices (or CVs) and then the curve make no node, with "No
  deformable objects selected."; whole objects work as before."""

from importlib import import_module

import bpy
from mathutils import Vector

import kit

deformers = import_module(kit.MODULE + ".operators.deformers")
ow = import_module(kit.MODULE + ".operators.option_windows")
dag = import_module(kit.MODULE + ".operators.dag")
sw_nodes = import_module(kit.MODULE + ".operators.shrink_wrap_nodes")
menu_map = import_module(kit.MODULE + ".ui.menu_map")


def _fresh():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for coll in (bpy.data.meshes, bpy.data.curves):
        for d in list(coll):
            coll.remove(d)
    bpy.context.view_layer.update()


def _cube():
    """pCube1: a unit cube with 4 divisions a side (98 points)."""
    bpy.ops.mesh.primitive_cube_add(size=1.0)
    ob = bpy.context.active_object
    ob.name, ob.data.name = "pCube1", "pCubeShape1"
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.subdivide(number_cuts=3)
    bpy.ops.object.mode_set(mode='OBJECT')
    assert len(ob.data.vertices) == 98
    return ob


def _front(ob):
    return [v.index for v in ob.data.vertices if v.co.y < -0.499]          # one side: 25 points


def _sphere():
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1.0)
    ob = bpy.context.active_object
    ob.name = "pSphere1"
    return ob


def _curve():
    data = bpy.data.curves.new("curveShape1", 'CURVE')
    data.dimensions = '3D'
    sp = data.splines.new('NURBS')
    sp.points.add(4)
    for i, p in enumerate(sp.points):
        p.co = (float(i) - 2.0, 0.0, 1.0, 1.0)
        p.select = i in (1, 2)
    sp.order_u = 4
    ob = bpy.data.objects.new("curve1", data)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    return ob


def _pick_points(ob, idx):
    for v in ob.data.vertices:
        v.select = v.index in idx
    for e in ob.data.edges:
        e.select = False
    for f in ob.data.polygons:
        f.select = False


def _edit_with(ob, idx, drv):
    """``ob``'s points ``idx`` picked, then ``drv`` (nothing of it picked, active): both in Edit Mode."""
    _pick_points(ob, idx)
    if drv.type == 'MESH':
        _pick_points(drv, ())
    dag.set_picked(bpy.context, [ob, drv])
    bpy.context.view_layer.objects.active = drv
    bpy.ops.object.mode_set(mode='EDIT')


def _world(ob):
    bpy.context.view_layer.update()
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return [ob.matrix_world @ v.co for v in ev.data.vertices]


def _menu(path):
    return lambda: bpy.ops.allset.menu_item(item=path)


def _box(path):
    return lambda: ow.run(ow.find_path(path), bpy.context, {})


def _entries(path):
    return ((f"Deform > {path}", _menu(f"Deform/{path}")), (f"Deform > {path} option box", _box(f"Deform/{path}")))


def test_wrap_on_picked_vertices():
    for what, run in _entries("Wrap"):
        _fresh()
        ob, sph = _cube(), _sphere()
        front = _front(ob)
        assert len(front) == 25
        rest = _world(ob)
        _edit_with(ob, front, sph)
        run()
        assert bpy.context.mode == 'OBJECT', what
        md = ob.modifiers.get("wrap1")
        assert md is not None and md.type == 'SURFACE_DEFORM' and md.target == sph, (what, list(ob.modifiers))
        vg = ob.vertex_groups[md.vertex_group]
        assert sorted(v.index for v in ob.data.vertices if any(g.group == vg.index for g in v.groups)) == front
        made = _world(ob)
        assert max((a - b).length for a, b in zip(made, rest)) < 1e-5, (what, "moved when made")
        sph.location.z += 1.0
        after = _world(ob)
        for i, (a, b) in enumerate(zip(after, rest)):
            want = b + Vector((0.0, 0.0, 1.0)) if i in front else b
            assert (a - want).length < 1e-4, (what, i, tuple(a), tuple(want))


def test_shrink_wrap_on_picked_vertices():
    assert "Deform/ShrinkWrap" in menu_map.MAP
    for what, run in _entries("ShrinkWrap"):
        _fresh()
        ob, sph = _cube(), _sphere()
        front = _front(ob)
        rest = _world(ob)
        _edit_with(ob, front, sph)
        run()
        md = ob.modifiers.get("shrinkWrap1")
        assert md is not None and deformers.base_of(md) == "shrinkWrap" and sw_nodes.target(md) == sph, (
            what, list(ob.modifiers))
        vg = ob.vertex_groups["shrinkWrap1"]
        assert sorted(v.index for v in ob.data.vertices if any(g.group == vg.index for g in v.groups)) == front
        for step in ("made", "moved"):
            if step == "moved":
                sph.location.z += 1.0
            now = _world(ob)
            others = [i for i, (a, b) in enumerate(zip(now, rest)) if i not in front and (a - b).length > 1e-6]
            assert not others, (what, step, others)


def test_curve_warp_on_picked_points_makes_nothing():
    msg = "No deformable objects selected."
    # a mesh's picked vertices, then the curve
    for what in ("Deform > Curve Warp maker",):
        _fresh()
        ob = _cube()
        curve = _curve()
        _pick_points(ob, _front(ob))
        dag.set_picked(bpy.context, [ob])
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.mode_set(mode='EDIT')
        curve.select_set(True)
        bpy.context.view_layer.objects.active = curve
        before = sorted(o.name for o in bpy.data.objects)
        try:
            deformers.create(bpy.context, 'CURVE_WARP')
        except RuntimeError as ex:
            assert str(ex) == msg, ex
        else:
            raise AssertionError("made a Curve Warp on picked vertices")
        bpy.context.view_layer.objects.active = ob
        if ob.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        assert not [m for m in ob.modifiers if m.type == 'CURVE'], what
        assert sorted(o.name for o in bpy.data.objects) == before
    # a curve's picked CVs, then another curve (both in Edit Mode), from the menu
    _fresh()
    c1 = _curve()
    c2 = _curve()
    c2.name = "curve2"
    dag.set_picked(bpy.context, [c1, c2])
    for p in c2.data.splines[0].points:
        p.select = False
    bpy.context.view_layer.objects.active = c2
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.allset.menu_item(item="Deform/Curve Warp")
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    assert not [m for m in c1.modifiers if m.type == 'CURVE'], list(c1.modifiers)


def test_curve_warp_on_whole_objects():
    _fresh()
    ob = _cube()
    curve = _curve()
    dag.set_picked(bpy.context, [ob, curve])
    bpy.context.view_layer.objects.active = curve
    assert bpy.ops.allset.menu_item(item="Deform/Curve Warp") == {'FINISHED'}
    md = ob.modifiers.get("curveWarp1")
    assert md is not None and md.type == 'CURVE' and md.object == curve, list(ob.modifiers)
