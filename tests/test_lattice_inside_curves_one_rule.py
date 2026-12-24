"""One rule for which points a lattice moves, like Maya's ffd (Outside Lattice: Inside, how a new lattice is made):
whether a point is inside the box of the lattice's base is judged again on every evaluation, for the points of a mesh
and for the CVs of a NURBS curve and of a Bezier curve (its points and handles) alike. One lattice deforms a mesh and
two curves with the same points; then the points move against the box (the same as moving the base the other way):
the points that go out stay, the points that come in follow the lattice, and every CV goes where the mesh point at the
same place goes. Also after Undo / Redo and after the file is saved and opened again."""

import os
import tempfile
from importlib import import_module

import bpy
from mathutils import Vector

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
units = import_module(kit.MODULE + ".operators.units")

DELTA = (0.0, 0.25, 0.0)                # Maya axes: the move of the lattice points with Maya y > 0
SHIFT = (0.15, 0.0, 0.0)                # Maya axes: the move of the lattice object
SLIDE = (0.7, 0.0, 0.0)                 # Maya axes: the move of every point against the box
# Maya axes: the curves' CVs (the Bezier points) and the mesh's points at the same places
KNOTS = [(-0.9, 0.1, 0.1), (-0.45, 0.2, -0.1), (-0.1, -0.2, 0.2), (0.1, 0.3, 0.0), (0.3, 0.1, -0.2), (0.45, 0.2, 0.1)]
HANDLE = (0.04, 0.03, 0.0)              # Maya axes: a Bezier point's right handle (the left one the other way)


def m2b(p):
    return Vector((p[0], -p[2], p[1])) * units.maya_unit()


def _handles(i):
    k = Vector(KNOTS[i])
    return k - Vector(HANDLE), k + Vector(HANDLE)


def _all_places():
    """Maya places of the mesh's points: the knots, then each Bezier point's left and right handles."""
    return [*KNOTS, *(tuple(h) for i in range(len(KNOTS)) for h in _handles(i))]


def _fresh():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for coll in (bpy.data.meshes, bpy.data.lattices, bpy.data.curves):
        for d in list(coll):
            coll.remove(d)
    bpy.context.view_layer.update()


def _link(ob):
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _scene():
    data = bpy.data.curves.new("curveShape1", 'CURVE')
    data.dimensions = '3D'
    sp = data.splines.new('NURBS')
    sp.points.add(len(KNOTS) - 1)
    for p, co in zip(sp.points, KNOTS):
        p.co = (*m2b(co), 1.0)
    sp.order_u = 4
    sp.use_endpoint_u = True
    nurbs = _link(bpy.data.objects.new("curve1", data))
    data = bpy.data.curves.new("bezierShape1", 'CURVE')
    data.dimensions = '3D'
    sp = data.splines.new('BEZIER')
    sp.bezier_points.add(len(KNOTS) - 1)
    for i, bp in enumerate(sp.bezier_points):
        bp.handle_left_type = bp.handle_right_type = 'FREE'
        left, right = _handles(i)
        bp.co, bp.handle_left, bp.handle_right = m2b(KNOTS[i]), m2b(left), m2b(right)
    bezier = _link(bpy.data.objects.new("bezier1", data))
    me = bpy.data.meshes.new("pCubeShape1")
    me.from_pydata([m2b(c) for c in _all_places()], [], [])
    mesh = _link(bpy.data.objects.new("pCube1", me))
    bpy.context.view_layer.update()
    return mesh, nurbs, bezier


def _pick(*obs):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in obs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = obs[-1]


def _bend(lob):
    """Move the lattice points with Maya y > 0 by DELTA and the lattice by SHIFT."""
    for p in lob.data.points:
        if p.co.z > 0:
            p.co_deform = Vector(p.co) + lob.matrix_world.inverted().to_3x3() @ m2b(DELTA)
    lob.data.update_tag()
    lob.location = lob.location + m2b(SHIFT)


def _slide(mesh, nurbs, bezier):
    """Every point of the three objects moves by SLIDE in its own data (Edit Mode writes the Basis key too)."""
    d = m2b(SLIDE)
    for v in mesh.data.vertices:
        v.co += d
    mesh.data.update()
    for ob in (nurbs, bezier):
        for sp in ob.data.splines:
            for p in sp.points:
                p.co = (*(Vector(p.co[:3]) + d), p.co[3])
            for bp in sp.bezier_points:
                bp.co, bp.handle_left, bp.handle_right = bp.co + d, bp.handle_left + d, bp.handle_right + d
        keys = ob.data.shape_keys
        if keys is not None:
            for kd in keys.key_blocks[0].data:
                kd.co = Vector(kd.co) + d
                if hasattr(kd, "handle_left"):
                    kd.handle_left, kd.handle_right = Vector(kd.handle_left) + d, Vector(kd.handle_right) + d
        ob.data.update_tag()
    bpy.context.view_layer.update()


def _final(ob):
    """World places of ``ob``'s points as evaluated (curves: the CVs, then every Bezier point's left and right
    handles), worked out on a copy with its shape keys and modifiers applied."""
    bpy.context.view_layer.update()
    bpy.context.view_layer.update()
    if ob.type == 'MESH':
        ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
        return [ev.matrix_world @ v.co for v in ev.data.vertices]
    c = ob.copy()
    c.data = ob.data.copy()
    _link(c)
    bpy.context.view_layer.update()
    with bpy.context.temp_override(object=c, active_object=c, selected_objects=[c], selected_editable_objects=[c]):
        if c.data.shape_keys is not None:
            bpy.ops.object.shape_key_remove(all=True, apply_mix=True)
        for md in [m.name for m in c.modifiers]:
            bpy.ops.object.modifier_apply(modifier=md)
    sp = c.data.splines[0]
    if sp.type == 'BEZIER':
        bps = list(sp.bezier_points)
        out = [c.matrix_world @ bp.co for bp in bps]
        for bp in bps:
            out += [c.matrix_world @ bp.handle_left, c.matrix_world @ bp.handle_right]
    else:
        out = [c.matrix_world @ Vector(p.co[:3]) for p in sp.points]
    bpy.data.objects.remove(c)
    return out


def _rest(slid):
    d = Vector(SLIDE) if slid else Vector()
    return [m2b(Vector(c) + d) for c in _all_places()]


def _box_inside(box_inv, p):
    v = box_inv @ p
    return max(abs(v.x), abs(v.y), abs(v.z)) <= 0.5 + 1e-5


def _check(names, box_inv, slid, what):
    """Each object's points against the mesh's; the points outside the box stay; returns (outside, inside) counts."""
    mesh, nurbs, bezier = (bpy.data.objects[n] for n in names)
    rest = _rest(slid)
    want = _final(mesh)
    n = len(KNOTS)
    for ob, idx in ((nurbs, range(n)), (bezier, range(len(rest)))):
        got = _final(ob)
        assert len(got) == len(idx), (what, ob.name, len(got))
        for j, i in enumerate(idx):
            assert (got[j] - want[i]).length < 1e-4, (what, ob.name, "point", i, tuple(got[j]), tuple(want[i]))
    outside = [i for i, r in enumerate(rest) if not _box_inside(box_inv, r)]
    for i in outside:
        assert (want[i] - rest[i]).length < 1e-5, (what, "mesh point outside moved", i)
    moved_in = [i for i, r in enumerate(rest) if i not in outside and (want[i] - r).length > 1e-3]
    assert moved_in, (what, "no point inside moved")
    return set(outside)


def _make(entry):
    _fresh()
    mesh, nurbs, bezier = _scene()
    _pick(mesh, nurbs, bezier)
    entry()
    lob = bpy.context.view_layer.objects.active
    assert lob is not None and lob.type == 'LATTICE', lob
    box_inv = lob.matrix_world.inverted()
    _bend(lob)
    return (mesh.name, nurbs.name, bezier.name), lob.name, box_inv


def _menu():
    assert bpy.ops.allset.menu_item(item="Deform/Lattice") == {'FINISHED'}


def _script():
    """``lattice`` without -objectCentered: a box of one unit around the origin; the first points are outside it."""
    got = cmds.lattice("pCube1", "curve1", "bezier1", divisions=(2, 5, 2))
    assert got == ["ffd1", "ffd1Lattice", "ffd1Base"], got


def test_menu_lattice_points_slide_out():
    """Every point inside when the lattice is made; then some slide out of the box: they stay (curves too)."""
    names, _lat, box_inv = _make(_menu)
    before = _check(names, box_inv, False, "menu, made")
    assert not before, before
    _slide(*(bpy.data.objects[n] for n in names))
    after = _check(names, box_inv, True, "menu, slid")
    assert after, "no point went out"


def test_script_lattice_points_slide_out_and_in():
    """Some points outside when the lattice is made; then those come in (they follow the lattice) and others go out
    (they stay)."""
    names, _lat, box_inv = _make(_script)
    before = _check(names, box_inv, False, "script, made")
    _slide(*(bpy.data.objects[n] for n in names))
    after = _check(names, box_inv, True, "script, slid")
    assert before - after and after - before, (before, after)


def test_undo_redo_and_reopen():
    names, _lat, box_inv = _make(_menu)
    _check(names, box_inv, False, "made")
    bpy.ops.ed.undo_push(message="lattice bent")
    _slide(*(bpy.data.objects[n] for n in names))
    _check(names, box_inv, True, "slid")
    bpy.ops.ed.undo_push(message="points slid")
    bpy.ops.ed.undo()
    _check(names, box_inv, False, "after Undo")
    bpy.ops.ed.redo()
    _check(names, box_inv, True, "after Redo")
    path = os.path.join(tempfile.mkdtemp(prefix="allset_ffd_"), "lattice_curves.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    _check(names, box_inv, True, "reopened")


def test_reopen_then_slide():
    """A file saved with every point inside: opened again, the points that slide out stay."""
    names, _lat, box_inv = _make(_menu)
    _check(names, box_inv, False, "made")
    path = os.path.join(tempfile.mkdtemp(prefix="allset_ffd_"), "lattice_inside.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    _check(names, box_inv, False, "reopened")
    _slide(*(bpy.data.objects[n] for n in names))
    assert _check(names, box_inv, True, "reopened, slid")
