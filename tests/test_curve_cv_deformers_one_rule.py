"""One rule for the points a new deformer takes: with some CVs of a curve picked, Lattice, Bend, the other nonlinears
and Cluster deform only those CVs (like Maya); the others keep their place. Every entry (Deform menu item, shelf
button, the operator) gives the same result, and the picked CVs go where the same points of a mesh go under the same
deformer (Blender's own Lattice modifier / the kit's Geometry Nodes nonlinears on the mesh)."""

import math
from importlib import import_module

import bpy
from mathutils import Euler, Vector

import kit

deformers = import_module(kit.MODULE + ".operators.deformers")
deform_points = import_module(kit.MODULE + ".operators.deform_points")
nm = import_module(kit.MODULE + ".operators.nonlinear_math")
history = import_module(kit.MODULE + ".operators.history")
csm = import_module(kit.MODULE + ".operators.cluster_soft_mod")

PICKED = (1, 2, 3)
COS = [(0.0, 0.0, 0.0), (1.0, 0.2, 0.8), (2.0, -0.1, 0.1), (3.0, 0.3, 0.9), (4.0, 0.0, 0.2), (5.0, 0.1, 0.7)]
MATRIX = (Vector((0.3, -0.2, 0.4)), Euler((0.2, 0.1, 0.4)))


def _fresh():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for coll in (bpy.data.meshes, bpy.data.lattices, bpy.data.curves):
        for d in list(coll):
            coll.remove(d)
    bpy.context.view_layer.update()


def _place(ob):
    ob.location, ob.rotation_euler = MATRIX
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    return ob


def _curve(kind='NURBS'):
    data = bpy.data.curves.new("curveShape1", 'CURVE')
    data.dimensions = '3D'
    sp = data.splines.new(kind)
    if kind == 'BEZIER':
        sp.bezier_points.add(len(COS) - 1)
        for i, (p, co) in enumerate(zip(sp.bezier_points, COS)):
            p.co = co
            p.handle_left_type = p.handle_right_type = 'FREE'
            p.handle_left, p.handle_right = Vector(co) - Vector((0.3, 0, 0)), Vector(co) + Vector((0.3, 0.1, 0))
            p.select_control_point = p.select_left_handle = p.select_right_handle = i in PICKED
    else:
        sp.points.add(len(COS) - 1)
        for i, (p, co) in enumerate(zip(sp.points, COS)):
            p.co = (*co, 1.0)
            p.select = i in PICKED
        sp.order_u = 4
        sp.use_endpoint_u = True
    return _place(bpy.data.objects.new("curve1", data))


def _mesh():
    me = bpy.data.meshes.new("pCubeShape1")
    me.from_pydata(COS, [], [])
    for v in me.vertices:
        v.select = v.index in PICKED
    return _place(bpy.data.objects.new("pCube1", me))


def _edit(ob):
    """``ob`` alone selected and in Edit Mode with the PICKED points picked."""
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for o in bpy.context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='EDIT')


def _cvs(ob):
    return [ob.matrix_world @ co for _k, co, _s in csm.control_points(ob)]


def _final(ob):
    """World places of ``ob``'s CVs with its shape keys and modifiers applied (on a copy)."""
    bpy.context.view_layer.update()
    nm.sync(ob)
    c = ob.copy()
    c.data = ob.data.copy()
    bpy.context.scene.collection.objects.link(c)
    bpy.context.view_layer.update()
    with bpy.context.temp_override(object=c, active_object=c, selected_objects=[c], selected_editable_objects=[c]):
        if c.data.shape_keys is not None:
            bpy.ops.object.shape_key_remove(all=True, apply_mix=True)
        for md in [m.name for m in c.modifiers]:
            bpy.ops.object.modifier_apply(modifier=md)
    out = _cvs(c)
    bpy.data.objects.remove(c)
    return out


def _mesh_final(ob):
    bpy.context.view_layer.update()
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return [ob.matrix_world @ v.co for v in ev.data.vertices]


def _menu(path):
    return lambda: bpy.ops.allset.menu_item(item=path)


def _shelf(label):
    def run():
        store = import_module(kit.MODULE + ".ui.shelf_store")
        shelf_data = import_module(kit.MODULE + ".ui.shelf_data")
        shelf, index = next((tab[0], i) for tab in shelf_data.SHELVES
                            for i, lab, _a, _icon in store.all_buttons(tab[0]) if lab == label)
        return bpy.ops.allset.shelf_button(shelf=shelf, index=index)
    return run


def _same(a, b, what, tol=1e-4):
    worst = max((Vector(p) - Vector(q)).length for p, q in zip(a, b))
    assert worst < tol, (what, worst)


def _check(curve, rest, want, what):
    got = _final(curve)
    for i, (g, r, w) in enumerate(zip(got, rest, want)):
        if i in PICKED:
            assert (g - w).length < 1e-4, (what, "picked CV", i, tuple(g), tuple(w))
        else:
            assert (g - r).length < 1e-6, (what, "CV not picked moved", i, tuple(g), tuple(r))
    assert any((got[i] - rest[i]).length > 1e-3 for i in PICKED), (what, "the picked CVs did not move")


def _modifier(ob, base):
    return next(md for md in ob.modifiers if deformers.base_of(md) == base and not deformers.is_base(md))


# --- Lattice -------------------------------------------------------------------------------------------------------

def _edit_lattice(lat):
    lat.data.points[3].co_deform = Vector(lat.data.points[3].co_deform) + Vector((0.2, 0.1, 0.3))
    lat.data.points[6].co_deform = Vector(lat.data.points[6].co_deform) + Vector((-0.1, 0.25, 0.0))
    lat.location = Vector(lat.location) + Vector((0.1, 0.0, 0.2))
    lat.rotation_euler.z += 0.2


def _lattice_case(entry, what, envelope=None):
    _fresh()
    mesh = _mesh()
    _edit(mesh)
    assert bpy.ops.allset.deformer(kind='LATTICE') == {'FINISHED'}
    mesh_lat = bpy.context.active_object
    curve = _curve()
    rest = _cvs(curve)
    _edit(curve)
    assert entry() == {'FINISHED'}, what
    lat = bpy.context.active_object
    assert lat.type == 'LATTICE' and lat != mesh_lat, what
    md = _modifier(curve, "ffd")
    assert nm.kind_of(md) == "ffd", what
    _same([lat.matrix_world.translation], [mesh_lat.matrix_world.translation], what + ": lattice box")
    # like Maya, the lattice box is fitted to the picked CVs
    box = [lat.matrix_world @ Vector(p.co) for p in lat.data.points]
    picked = [rest[i] for i in PICKED]
    for k in range(3):
        assert abs(min(p[k] for p in box) - min(p[k] for p in picked)) < 1e-4, (what, "box low", k)
        assert abs(max(p[k] for p in box) - max(p[k] for p in picked)) < 1e-4, (what, "box high", k)
    for la in (lat, mesh_lat):
        _edit_lattice(la)
    if envelope is not None:
        a = deformers.attr(md, "maya:envelope")
        a.set(md, envelope)
        mmd = _modifier(mesh, "ffd")
        deformers.attr(mmd, "maya:envelope").set(mmd, envelope)
        assert abs(a.get(md) - envelope) < 1e-6
    bpy.context.view_layer.update()
    _check(curve, rest, _mesh_final(mesh), what)
    return curve, lat, rest


def test_lattice_takes_only_the_picked_cvs_from_every_entry():
    for what, entry in (("Deform > Lattice", _menu("Deform/Lattice")), ("shelf Create Lattice", _shelf("Create Lattice")),
                        ("operator", lambda: bpy.ops.allset.deformer(kind='LATTICE'))):
        _lattice_case(entry, what)


def test_lattice_envelope_and_removal():
    curve, lat, rest = _lattice_case(lambda: bpy.ops.allset.deformer(kind='LATTICE'), "envelope 0.5", 0.5)
    pairs = history.nodes_of_handles([lat])
    history.remove_nodes(bpy.context.scene, pairs)
    bpy.context.view_layer.update()
    _same(_final(curve), rest, "lattice node removed")
    assert curve.data.shape_keys is None, "the kit's shape keys stay after the node went"


# --- Nonlinears ------------------------------------------------------------------------------------------------------

NONLINEAR = {
    'BEND': ("bend", {"curvature": 70.0, "lowBound": -0.6, "highBound": 0.9}),
    'TWIST': ("twist", {"endAngle": 80.0}),
    'SQUASH': ("squash", {"factor": 0.5}),
    'FLARE': ("flare", {"endFlareX": 1.6}),
    'SINE': ("sine", {"amplitude": 0.3, "wavelength": 1.1}),
    'WAVE': ("wave", {"amplitude": 0.2, "wavelength": 0.8, "maxRadius": 2.0}),
}
MENU = {'BEND': "Deform/Nonlinear/Bend", 'TWIST': "Deform/Nonlinear/Twist", 'SQUASH': "Deform/Nonlinear/Squash",
        'FLARE': "Deform/Nonlinear/Flare", 'SINE': "Deform/Nonlinear/Sine", 'WAVE': "Deform/Nonlinear/Wave"}


def _set(md, values):
    for key, v in values.items():
        a = deformers.attr(md, "maya:" + key)
        assert a is not None, (md.name, key)
        a.set(md, math.radians(v) if a.kind == "ROTATION" else v)


def _nonlinear_case(kind, entry, what, curve_kind='NURBS'):
    base, values = NONLINEAR[kind]
    _fresh()
    mesh = _mesh()
    _edit(mesh)
    assert bpy.ops.allset.deformer(kind=kind) == {'FINISHED'}
    mesh_handle = bpy.context.active_object
    curve = _curve(curve_kind)
    rest = _cvs(curve)
    _edit(curve)
    assert entry() == {'FINISHED'}, what
    handle = bpy.context.active_object
    _same([handle.matrix_world.translation], [mesh_handle.matrix_world.translation], what + ": handle place")
    md, mmd = _modifier(curve, base), _modifier(mesh, base)
    assert nm.kind_of(md) == base, (what, md.type)
    _set(md, values)
    _set(mmd, values)
    for h in (handle, mesh_handle):
        h.rotation_euler.x += 0.3
    bpy.context.view_layer.update()
    return curve, rest, mesh


def test_nonlinears_take_only_the_picked_cvs_from_every_entry():
    for kind in NONLINEAR:
        for what, entry in ((MENU[kind], _menu(MENU[kind])),
                            ("operator", lambda k=kind: bpy.ops.allset.deformer(kind=k))):
            curve, rest, mesh = _nonlinear_case(kind, entry, f"{kind} {what}")
            _check(curve, rest, _mesh_final(mesh), f"{kind} {what}")


def test_bend_rows_draw_and_bezier_handles():
    curve, rest, mesh = _nonlinear_case('BEND', lambda: bpy.ops.allset.deformer(kind='BEND'), "bezier", 'BEZIER')
    md = _modifier(curve, "bend")
    rows = [a.key for a in deformers.attrs(md)]
    assert rows == ["envelope", "curvature", "lowBound", "highBound"], rows
    bend_handles = import_module(kit.MODULE + ".ui.bend_handles")
    c, lo, hi = bend_handles.values(md)
    assert abs(c - math.radians(70.0)) < 1e-6 and abs(lo + 0.6) < 1e-6 and abs(hi - 0.9) < 1e-6, (c, lo, hi)
    want = _mesh_final(mesh)
    _check(curve, rest, want, "bend on Bezier points")
    # the handles of a picked Bezier point move with it
    c2 = curve.copy()
    c2.data = curve.data.copy()
    bpy.context.scene.collection.objects.link(c2)
    with bpy.context.temp_override(object=c2, active_object=c2, selected_objects=[c2], selected_editable_objects=[c2]):
        bpy.ops.object.shape_key_remove(all=True, apply_mix=True)
    for i, (p, q) in enumerate(zip(c2.data.splines[0].bezier_points, curve.data.splines[0].bezier_points)):
        d = Vector(p.co) - Vector(q.co)
        assert (Vector(p.handle_left) - Vector(q.handle_left) - d).length < 1e-5, i
        assert (Vector(p.handle_right) - Vector(q.handle_right) - d).length < 1e-5, i


# --- Cluster (the same points) ------------------------------------------------------------------------------------

def test_cluster_takes_the_same_cvs():
    for what, entry in (("Deform > Cluster", _menu("Deform/Cluster")), ("shelf Create Cluster", _shelf("Create Cluster")),
                        ("operator", lambda: bpy.ops.allset.cluster())):
        _fresh()
        curve = _curve()
        rest = _cvs(curve)
        _edit(curve)
        assert entry() == {'FINISHED'}, what
        handle = bpy.context.active_object
        handle.location = Vector(handle.location) + Vector((0.0, 0.0, 1.0))
        bpy.context.view_layer.update()
        _check(curve, rest, [r + Vector((0.0, 0.0, 1.0)) for r in rest], what)


def test_owner_points():
    _fresh()
    curve = _curve()
    _edit(curve)
    assert deform_points.points(bpy.context) == [(curve, list(PICKED))]
    assert bpy.context.mode == 'OBJECT'
    _edit(curve)
    bpy.ops.curve.select_all(action='SELECT')
    assert deform_points.points(bpy.context) == [(curve, None)], "every CV picked = the whole curve"
    curve.select_set(True)
    assert deform_points.points(bpy.context) == [(curve, None)]


def test_surface_cvs_too():
    """A NURBS surface with some CVs picked: Lattice and Twist move only those, where a mesh's same points go."""
    for kind, base, values in (('LATTICE', "ffd", None), ('TWIST', "twist", {"endAngle": 80.0})):
        _fresh()
        bpy.ops.surface.primitive_nurbs_surface_cylinder_add()
        srf = bpy.context.active_object
        srf.location, srf.rotation_euler = MATRIX
        bpy.context.view_layer.update()
        local = [co.copy() for _k, co, _s in csm.control_points(srf)]
        picked = set(range(0, len(local), 3))
        for i, p in enumerate(p for sp in srf.data.splines for p in sp.points):
            p.select = i in picked
        rest = _cvs(srf)
        me = bpy.data.meshes.new("pCubeShape1")
        me.from_pydata([tuple(c) for c in local], [], [])
        for v in me.vertices:
            v.select = v.index in picked
        mesh = _place(bpy.data.objects.new("pCube1", me))
        _edit(mesh)
        assert bpy.ops.allset.deformer(kind=kind) == {'FINISHED'}
        mesh_driver = bpy.context.active_object
        _edit(srf)
        assert bpy.ops.allset.deformer(kind=kind) == {'FINISHED'}
        driver = bpy.context.active_object
        md, mmd = _modifier(srf, base), _modifier(mesh, base)
        assert nm.kind_of(md) == base, kind
        if values:
            _set(md, values)
            _set(mmd, values)
        else:
            for la in (driver, mesh_driver):
                _edit_lattice(la)
        bpy.context.view_layer.update()
        got, want = _final(srf), _mesh_final(mesh)
        for i, (g, r, w) in enumerate(zip(got, rest, want)):
            assert (g - (w if i in picked else r)).length < 1e-4, (kind, i, i in picked, tuple(g), tuple(w), tuple(r))
        assert any((got[i] - rest[i]).length > 1e-3 for i in picked), kind
