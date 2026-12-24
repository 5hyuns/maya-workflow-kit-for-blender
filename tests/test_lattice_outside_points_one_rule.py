"""One rule for the points outside a lattice, like Maya's ffd (Outside Lattice: Inside, how a new lattice is made):
a point outside the box the lattice's base covers stays where it is, whatever the lattice points or the lattice's
transform do; a point inside or on the boundary moves with its usual weights. Every way to make the lattice
(Deform > Lattice, its option box, the shelf button, the script command lattice) gives the same points; the CVs of a
curve go where the same points of a mesh go; a mesh fully inside moves as before; Freeze Transformations on the
deformed object keeps which points are in."""

from importlib import import_module

import bpy
from mathutils import Vector

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
csm = import_module(kit.MODULE + ".operators.cluster_soft_mod")
deformers = import_module(kit.MODULE + ".operators.deformers")
ffd_inside = import_module(kit.MODULE + ".operators.ffd_inside")
freeze = import_module(kit.MODULE + ".operators.freeze")
nm = import_module(kit.MODULE + ".operators.nonlinear_math")
ow = import_module(kit.MODULE + ".operators.option_windows")
units = import_module(kit.MODULE + ".operators.units")

DELTA = (0.3, 0.2, 0.1)                 # Maya axes: the move of one lattice point
SHIFT = (0.2, 0.0, 0.1)                 # Maya axes: the move of the lattice object


def m2b(p):
    return Vector((p[0], -p[2], p[1])) * units.maya_unit()


def _fresh():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for coll in (bpy.data.meshes, bpy.data.lattices, bpy.data.curves):
        for d in list(coll):
            coll.remove(d)
    bpy.context.view_layer.update()


def _pick(*obs):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in obs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = obs[-1]


def _cube(**kw):
    ob = bpy.data.objects[cmds.polyCube(**kw)[0]]
    _pick(ob)
    return ob


def _points(ob):
    bpy.context.view_layer.update()
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return [ev.matrix_world @ v.co for v in ev.data.vertices]


def _rest(ob):
    return [ob.matrix_world @ v.co for v in ob.data.vertices]


def _lattice_object():
    lob = bpy.context.view_layer.objects.active
    assert lob is not None and lob.type == 'LATTICE', lob
    return lob


def _move_point(lob, maya_at):
    """Move the lattice point at Maya place ``maya_at`` (world) by DELTA."""
    want = m2b(maya_at)
    pts = lob.data.points
    best = min(range(len(pts)), key=lambda i: (lob.matrix_world @ pts[i].co_deform - want).length)
    got = lob.matrix_world @ pts[best].co_deform
    assert (got - want).length < 1e-5, ("no lattice point at", maya_at, tuple(got))
    pts[best].co_deform = lob.matrix_world.inverted() @ (got + m2b(DELTA))
    lob.data.update_tag()


def _box_inside(lob_rest_inv, p):
    v = lob_rest_inv @ p
    return max(abs(v.x), abs(v.y), abs(v.z)) <= 0.5 + 1e-5


def _old_rule(ob):
    """The same points with the rule off (every point moved like a point on the nearest boundary): what a point inside
    or on the boundary must still give."""
    parts = [m for m in ob.modifiers if ffd_inside.is_part(m)]
    for m in parts:
        m.show_viewport = False
    try:
        return _points(ob)
    finally:
        for m in parts:
            m.show_viewport = True
        bpy.context.view_layer.update()


def _check(ob, rest, box_inv, what, inside_moves=True):
    got, old = _points(ob), _old_rule(ob)
    n_in = n_out = 0
    for i, (g, r, o) in enumerate(zip(got, rest, old)):
        if _box_inside(box_inv, r):
            n_in += 1
            assert (g - o).length < 1e-5, (what, "point inside / on the boundary changed", i, tuple(g), tuple(o))
        else:
            n_out += 1
            assert (g - r).length < 1e-5, (what, "point outside the lattice moved", i, tuple(g), tuple(r))
    assert n_in and n_out, (what, n_in, n_out)
    if inside_moves:
        assert any((g - r).length > 1e-3 for g, r in zip(got, rest)), (what, "nothing moved")
    assert any((o - r).length > 1e-3 and not _box_inside(box_inv, r) for o, r in zip(old, rest)), \
        (what, "the scene has no outside point the lattice would carry")
    return got


# --- the entries ---------------------------------------------------------------------------------------------------

def _menu():
    assert bpy.ops.allset.menu_item(item="Deform/Lattice") == {'FINISHED'}


def _option_box():
    res = ow.run(ow.find_path("Deform/Lattice"), bpy.context, {"divisions": (2, 5, 2), "center": True})
    assert not isinstance(res, str) and res & {'FINISHED'}, res


def _shelf():
    store = import_module(kit.MODULE + ".ui.shelf_store")
    shelf_data = import_module(kit.MODULE + ".ui.shelf_data")
    shelf, index = next((tab[0], i) for tab in shelf_data.SHELVES
                        for i, lab, _a, _icon in store.all_buttons(tab[0]) if lab == "Create Lattice")
    assert bpy.ops.allset.shelf_button(shelf=shelf, index=index) == {'FINISHED'}


def _script():
    got = cmds.lattice("pCube1", divisions=(2, 5, 2), objectCentered=True)
    assert got == ["ffd1", "ffd1Lattice", "ffd1Base"], got


ENTRIES = {"Deform > Lattice": _menu, "Deform > Lattice option box": _option_box, "shelf Create Lattice": _shelf,
           "script lattice": _script}


def _stretched_case(entry):
    """polyCube 2 wide, a lattice around it, then the cube's own points stretched to 4 wide (past the lattice's box at
    both ends), one lattice point and the lattice moved."""
    _fresh()
    cube = _cube(w=2, sx=8, sy=2, sz=2)
    entry()
    lob = _lattice_object()
    box_inv = lob.matrix_world.inverted()
    for v in cube.data.vertices:
        v.co.x *= 2.0
    cube.data.update()
    rest = _rest(cube)
    _move_point(lob, (1.0, 0.0, 0.5))
    lob.location = lob.location + m2b(SHIFT)
    return cube, rest, box_inv


def test_outside_points_stay_from_every_entry():
    results = {}
    for what, entry in ENTRIES.items():
        cube, rest, box_inv = _stretched_case(entry)
        got = _check(cube, rest, box_inv, what)
        # the cube's point on the moved lattice point follows it all the way (and the lattice's move)
        on = min(range(len(rest)), key=lambda i: (rest[i] - m2b((1.0, 0.0, 0.5))).length)
        assert (rest[on] - m2b((1.0, 0.0, 0.5))).length < 1e-6
        want = rest[on] + m2b(DELTA) + m2b(SHIFT)
        assert (got[on] - want).length < 1e-5, (what, tuple(got[on]), tuple(want))
        results[what] = got
    first = next(iter(results.values()))
    for what, got in results.items():
        worst = max((a - b).length for a, b in zip(got, first))
        assert worst < 1e-6, (what, "differs from Deform > Lattice", worst)


def test_script_lattice_not_centred():
    """``lattice`` without -objectCentered: a box of one unit around the origin; the cube's ends stick out."""
    _fresh()
    cube = _cube(w=2, sx=8, sy=2, sz=2)
    rest = _rest(cube)
    assert cmds.lattice("pCube1", divisions=(2, 5, 2)) == ["ffd1", "ffd1Lattice", "ffd1Base"]
    lob = bpy.data.objects["ffd1Lattice"]
    box_inv = lob.matrix_world.inverted()
    _move_point(lob, (0.5, 0.0, 0.5))
    _check(cube, rest, box_inv, "script lattice, not centred")


def test_mesh_fully_inside_moves_as_before():
    _fresh()
    cube = _cube(w=2, sx=8, sy=2, sz=2)
    rest = _rest(cube)
    _menu()
    lob = _lattice_object()
    box_inv = lob.matrix_world.inverted()
    assert all(_box_inside(box_inv, r) for r in rest)
    _move_point(lob, (1.0, 0.0, 0.5))
    lob.location = lob.location + m2b(SHIFT)
    got, old = _points(cube), _old_rule(cube)
    assert max((a - b).length for a, b in zip(got, old)) < 1e-6
    assert any((a - b).length > 1e-3 for a, b in zip(got, rest))


def test_freeze_keeps_the_box():
    """Freeze Transformations on the deformed cube moves its points into its data; the same points stay out."""
    _fresh()
    cube = _cube(w=2, sx=8, sy=2, sz=2)
    cube.location = m2b((0.25, 0.0, 0.0))
    cube.rotation_euler.z = 0.3
    bpy.context.view_layer.update()
    rest = _rest(cube)
    assert cmds.lattice("pCube1", divisions=(2, 5, 2)) == ["ffd1", "ffd1Lattice", "ffd1Base"]
    lob = bpy.data.objects["ffd1Lattice"]
    box_inv = lob.matrix_world.inverted()
    _move_point(lob, (0.5, 0.0, 0.5))
    before = _check(cube, rest, box_inv, "before freeze")
    freeze.freeze([cube])
    bpy.context.view_layer.update()
    after = _points(cube)
    worst = max((a - b).length for a, b in zip(after, before))
    assert worst < 1e-5, ("Freeze Transformations moved the points", worst)


def test_removing_the_lattice_takes_its_parts():
    _fresh()
    cube = _cube(w=2, sx=8, sy=2, sz=2)
    rest = _rest(cube)
    cmds.lattice("pCube1", divisions=(2, 5, 2))
    assert [m.name for m in cube.modifiers] == ["ffd1Inside", "ffd1Base", "ffd1"], [m.name for m in cube.modifiers]
    md = cube.modifiers["ffd1"]
    assert [m.name for m in deformers.node_modifiers(md)] == ["ffd1"]
    history = import_module(kit.MODULE + ".operators.history")
    history.remove_nodes(bpy.context.scene, [(cube, md)])
    assert not list(cube.modifiers), [m.name for m in cube.modifiers]
    assert max((a - b).length for a, b in zip(_points(cube), rest)) < 1e-6


# --- curves --------------------------------------------------------------------------------------------------------

COS = [(-1.0, 0.0, 0.1), (-0.4, 0.1, 0.2), (0.0, -0.2, 0.0), (0.3, 0.2, -0.1), (0.45, 0.0, 0.3), (1.2, 0.3, 0.0)]


def _curve():
    data = bpy.data.curves.new("curveShape1", 'CURVE')
    data.dimensions = '3D'
    sp = data.splines.new('NURBS')
    sp.points.add(len(COS) - 1)
    for p, co in zip(sp.points, COS):
        p.co = (*(Vector(co) * units.maya_unit()), 1.0)
    sp.order_u = 4
    sp.use_endpoint_u = True
    ob = bpy.data.objects.new("curve1", data)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _mesh():
    me = bpy.data.meshes.new("pCubeShape1")
    me.from_pydata([Vector(c) * units.maya_unit() for c in COS], [], [])
    ob = bpy.data.objects.new("pCube1", me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _curve_final(ob):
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
    out = [c.matrix_world @ co for _k, co, _s in csm.control_points(c)]
    bpy.data.objects.remove(c)
    return out


def test_curve_cvs_go_where_mesh_points_go():
    _fresh()
    curve, mesh = _curve(), _mesh()
    bpy.context.view_layer.update()
    rest = [curve.matrix_world @ co for _k, co, _s in csm.control_points(curve)]
    lats = []
    for ob in (mesh, curve):
        _pick(ob)
        cmds.lattice(ob.name, divisions=(2, 5, 2))
        lats.append(_lattice_object())
    box_inv = lats[0].matrix_world.inverted()
    for lob in lats:
        _move_point(lob, (0.5, 0.0, 0.5))
        lob.location = lob.location + m2b(SHIFT)
    got = _curve_final(curve)
    want = _check(mesh, rest, box_inv, "mesh points")
    for i, (g, w, r) in enumerate(zip(got, want, rest)):
        assert (g - w).length < 1e-4, ("curve CV", i, tuple(g), tuple(w))
        if not _box_inside(box_inv, r):
            assert (g - r).length < 1e-5, ("curve CV outside moved", i)
