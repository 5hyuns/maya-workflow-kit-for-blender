"""One rule for moving an object or its lattice, like Maya's ffd: a lattice deforms in world space.

Deform > Lattice (divisions 2 5 2, Local Influence 2 2 2, centred on the object, Outside Lattice: Inside) on a cube of
2 x 2 x 2 faces, then the lattice points of the +X column of the top row moved +0.5 X:
- moving the cube: the cube slides through the lattice, which stays; a point that leaves the box isn't deformed;
- moving the lattice: every point moves exactly as the lattice does;
- the cube moved all the way out of the box: no point is deformed.
The same for a NURBS circle and a Bezier circle under a lattice of their own, and for a NURBS curve and a Bezier curve
under the cube's lattice that stay inside the box (still on Blender's Lattice modifier). Also after Undo / Redo and after
the file is saved and opened again. A lattice parented to its object (Auto parent to selection) moves with it, its base too.
"""

import os
import tempfile
from importlib import import_module

import bpy
from mathutils import Vector

import kit

units = import_module(kit.MODULE + ".operators.units")
nonlinear_math = import_module(kit.MODULE + ".operators.nonlinear_math")
deformers = import_module(kit.MODULE + ".operators.deformers")

BEND = 0.5                      # Maya X: the move of the bent lattice points
# Maya axes: a NURBS curve and a Bezier curve inside the cube's box
INNER = [(-0.3, 0.45, 0.2), (-0.1, 0.5, -0.1), (0.1, 0.3, 0.15), (0.3, 0.4, -0.2)]
HANDLE = (0.03, 0.02, 0.0)
R = 1.10822                     # the CVs of a NURBS circle of radius 1 on the axes (0.78361 on the diagonals)


def m2b(p):
    return Vector((p[0], -p[2], p[1])) * units.maya_unit()


def b2m(v):
    v = Vector(v) / units.maya_unit()
    return Vector((v.x, v.z, -v.y))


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


def _settle():
    for _i in range(4):
        bpy.context.view_layer.update()


def _cube():
    """A cube of 1 unit with 2 x 2 x 2 faces: the 26 points of its surface."""
    pts = [(x * 0.5, y * 0.5, z * 0.5) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1)
           if max(abs(x), abs(y), abs(z)) == 1]
    me = bpy.data.meshes.new("pCubeShape1")
    me.from_pydata([m2b(c) for c in pts], [], [])
    return _link(bpy.data.objects.new("pCube1", me))


def _nurbs(name, cvs, cyclic=False):
    data = bpy.data.curves.new(name + "Shape", 'CURVE')
    data.dimensions = '3D'
    sp = data.splines.new('NURBS')
    sp.points.add(len(cvs) - 1)
    for p, co in zip(sp.points, cvs):
        p.co = (*m2b(co), 1.0)
    sp.order_u = 4
    sp.use_cyclic_u = cyclic
    sp.use_endpoint_u = not cyclic
    return _link(bpy.data.objects.new(name, data))


def _bezier(name, knots, handles):
    data = bpy.data.curves.new(name + "Shape", 'CURVE')
    data.dimensions = '3D'
    sp = data.splines.new('BEZIER')
    sp.bezier_points.add(len(knots) - 1)
    for bp, k, (left, right) in zip(sp.bezier_points, knots, handles):
        bp.handle_left_type = bp.handle_right_type = 'FREE'
        bp.co, bp.handle_left, bp.handle_right = m2b(k), m2b(left), m2b(right)
    sp.use_cyclic_u = len(knots) == 4 and knots[0] != knots[-1] and abs(Vector(knots[0]).length - 1) < 1e-6
    return _link(bpy.data.objects.new(name, data))


def _circle_cvs():
    d = 0.78361
    return [(d, 0, -d), (0, 0, -R), (-d, 0, -d), (-R, 0, 0), (-d, 0, d), (0, 0, R), (d, 0, d), (R, 0, 0)]


def _bezier_circle():
    k = 0.5523
    knots = [(1, 0, 0), (0, 0, -1), (-1, 0, 0), (0, 0, 1)]
    tang = [(0, 0, -1), (-1, 0, 0), (0, 0, 1), (1, 0, 0)]
    handles = [(tuple(Vector(p) - Vector(t) * k), tuple(Vector(p) + Vector(t) * k)) for p, t in zip(knots, tang)]
    return _bezier("bezierCircle1", knots, handles)


def _pick(*obs):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in obs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = obs[-1]


def _lattice(obs, parent=False):
    _pick(*obs)
    if parent:
        deformers.create(bpy.context, 'LATTICE', {"auto_parent": True})
    else:
        assert bpy.ops.allset.menu_item(item="Deform/Lattice") == {'FINISHED'}
    lob = bpy.context.view_layer.objects.active
    assert lob is not None and lob.type == 'LATTICE', lob
    return lob


def _bend(lob, top_row):
    """Lattice points on the +X side moved +0.5 X (Maya): the top row (``top_row``) or the +Z column."""
    to_local = lob.matrix_world.inverted().to_3x3()
    for p in lob.data.points:
        m = b2m(lob.matrix_world @ Vector(p.co)) - b2m(lob.matrix_world.translation)
        if m.x > 0 and ((top_row and p.co.z == max(q.co.z for q in lob.data.points)) or (not top_row and m.z > 0)):
            p.co_deform = Vector(p.co) + to_local @ m2b((BEND, 0, 0))
    lob.data.update_tag()
    _settle()


def _final(ob):
    """Maya world places of ``ob``'s points as evaluated (curves: the CVs, then every Bezier point's handles)."""
    _settle()
    if ob.type == 'MESH':
        ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
        return [b2m(ev.matrix_world @ v.co) for v in ev.data.vertices]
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
    return [b2m(v) for v in out]


def _rest(ob):
    """Maya world places of ``ob``'s points without the lattice (the same order as ``_final``)."""
    mw = ob.matrix_world
    if ob.type == 'MESH':
        return [b2m(mw @ v.co) for v in ob.data.vertices]
    sp = ob.data.splines[0]
    if sp.type == 'BEZIER':
        bps = list(sp.bezier_points)
        out = [mw @ bp.co for bp in bps]
        for bp in bps:
            out += [mw @ bp.handle_left, mw @ bp.handle_right]
    else:
        out = [mw @ Vector(p.co[:3]) for p in sp.points]
    return [b2m(v) for v in out]


class Box:
    """The base box (Maya world: centre, half sizes) and how the bent lattice moves a point inside it."""

    def __init__(self, lob, top_row):
        self.lo = b2m(lob.matrix_world @ Vector((-0.5, 0.5, -0.5)))
        self.hi = b2m(lob.matrix_world @ Vector((0.5, -0.5, 0.5)))
        self.top_row = top_row

    def inside(self, p):
        return all(lo - 1e-5 <= c <= hi + 1e-5 for c, lo, hi in zip(p, self.lo, self.hi))

    def moved(self, p, lattice_move=Vector()):
        """Where world point ``p`` goes (the lattice moved by ``lattice_move`` after it was made)."""
        if not self.inside(p):
            return Vector(p)
        s = [(c - lo) / (hi - lo) for c, lo, hi in zip(p, self.lo, self.hi)]
        if self.top_row:            # 5 points along Maya Y, Local Influence 2: only the top quarter takes the row
            w = s[0] * max(0.0, s[1] * 4 - 3)
        else:
            w = s[0] * s[2]
        return Vector(p) + Vector((BEND * w, 0, 0)) + lattice_move


def _check(ob, box, what, lattice_move=Vector(), want_outside=None):
    got, rest = _final(ob), _rest(ob)
    assert len(got) == len(rest), (what, ob.name)
    outside = 0
    for i, (g, r) in enumerate(zip(got, rest)):
        want = box.moved(r, lattice_move)
        outside += not box.inside(r)
        assert (g - want).length < 1e-4, (what, ob.name, i, tuple(r), tuple(g), tuple(want))
    if want_outside is not None:
        assert (outside > 0) == want_outside, (what, ob.name, outside)
    return got


def _top_row_x(ob):
    """Maya world x of the cube's top-row points at z = 0, from -X to +X."""
    rest, got = _rest(ob), _final(ob)
    row = sorted((r.x, g.x) for r, g in zip(rest, got) if abs(r.y - 0.5) < 1e-6 and abs(r.z) < 1e-6)
    return [round(g, 4) for _r, g in row]


def _move(ob, x):
    ob.location += m2b((x, 0, 0))
    _settle()


def _cube_scene():
    _fresh()
    cube = _cube()
    lob = _lattice([cube])
    _bend(lob, True)
    return cube, lob


def test_cube_moves_through_the_lattice():
    cube, lob = _cube_scene()
    box = Box(lob, True)
    assert _top_row_x(cube) == [-0.5, 0.25, 1.0], _top_row_x(cube)
    _check(cube, box, "made")
    _move(cube, 0.5)
    assert _top_row_x(cube) == [0.25, 1.0, 1.0], _top_row_x(cube)       # local -0.25 / 0.5 / 0.5
    _check(cube, box, "cube +0.5", want_outside=True)
    _move(cube, 0.25)
    assert _top_row_x(cube) == [0.625, 0.75, 1.25], _top_row_x(cube)
    _check(cube, box, "cube +0.75", want_outside=True)
    _move(cube, 1.25)
    assert _top_row_x(cube) == [1.5, 2.0, 2.5], _top_row_x(cube)         # no point deformed
    _check(cube, box, "cube +2", want_outside=True)
    _move(cube, -2.0)
    assert _top_row_x(cube) == [-0.5, 0.25, 1.0], _top_row_x(cube)


def test_lattice_move_carries_every_point():
    cube, lob = _cube_scene()
    box = Box(lob, True)
    lob.location += m2b((0.5, 0, 0))
    _settle()
    assert _top_row_x(cube) == [0.0, 0.75, 1.5], _top_row_x(cube)
    _check(cube, box, "lattice +0.5", lattice_move=Vector((0.5, 0, 0)))


def test_curves_inside_slide_on_blenders_lattice():
    """A NURBS curve and a Bezier curve under the cube's lattice slide through it the same way while every CV stays
    inside the box (Blender's Lattice modifier, the kit's Python path never needed)."""
    _fresh()
    cube = _cube()
    nurbs = _nurbs("curve1", INNER)
    hs = [(tuple(Vector(k) - Vector(HANDLE)), tuple(Vector(k) + Vector(HANDLE))) for k in INNER]
    bez = _bezier("bezier1", INNER, hs)
    lob = _lattice([cube, nurbs, bez])
    _bend(lob, True)
    box = Box(lob, True)
    for ob in (cube, nurbs, bez):
        _check(ob, box, "made")
    for ob in (cube, nurbs, bez):
        _move(ob, 0.15)
    for ob in (nurbs, bez):
        assert nonlinear_math.mask(ob, "ffd1") is None and ob.modifiers["ffd1"].strength == 1.0, ob.name
        _check(ob, box, "curve +0.15", want_outside=False)
    _check(cube, box, "cube +0.15", want_outside=True)
    lob.location += m2b((0.2, 0, 0))
    _settle()
    for ob in (nurbs, bez):
        _check(ob, box, "lattice +0.2", lattice_move=Vector((0.2, 0, 0)))


def _circle_scene(make):
    _fresh()
    ob = make()
    lob = _lattice([ob])
    _bend(lob, False)
    return ob, lob


def _circles():
    return ((lambda: _nurbs("nurbsCircle1", _circle_cvs(), cyclic=True)), _bezier_circle)


def test_circles_move_through_their_lattice():
    for make in _circles():
        ob, lob = _circle_scene(make)
        box = Box(lob, False)
        made = _check(ob, box, "made")
        _move(ob, 0.5)
        moved = _check(ob, box, "circle +0.5", want_outside=True)
        assert nonlinear_math.mask(ob, "ffd1") is not None, ob.name        # a CV outside: the kit's Python path
        assert any(abs((m - c).x - 0.5) > 0.1 for m, c in zip(moved, made)), ob.name   # not carried along
        _move(ob, 1.5)
        got = _check(ob, box, "circle +2", want_outside=True)
        if ob.data.splines[0].type == 'NURBS':
            # only the -X CV is still inside the box: x 0.892, moved by 0.2256
            assert abs(got[3].x - (2 - R + 0.22557)) < 1e-3, tuple(got[3])
            assert all((g - r).length < 1e-5 for i, (g, r) in enumerate(zip(got, _rest(ob))) if i != 3)
        _move(ob, -2.0)
        _check(ob, box, "circle back")


def test_circles_lattice_move():
    for make in _circles():
        ob, lob = _circle_scene(make)
        box = Box(lob, False)
        made = _final(ob)
        lob.location += m2b((0.5, 0, 0))
        _settle()
        got = _check(ob, box, "lattice +0.5", lattice_move=Vector((0.5, 0, 0)))
        assert all((g - m - Vector((0.5, 0, 0))).length < 1e-4 for g, m in zip(got, made)), (
            ob.name, [(tuple(g), tuple(m)) for g, m in zip(got, made)])


def test_parented_lattice_moves_with_its_object():
    """The option Parent: the lattice (and its base) follow the object, so the deformation goes with it."""
    _fresh()
    cube = _cube()
    lob = _lattice([cube], parent=True)
    assert lob.parent == cube, lob.parent
    _bend(lob, True)
    made = _final(cube)
    _move(cube, 0.5)
    got = _final(cube)
    assert all((g - m - Vector((0.5, 0, 0))).length < 1e-4 for g, m in zip(got, made))


def test_undo_redo_and_reopen():
    cube, lob = _cube_scene()
    nurbs = _nurbs("nurbsCircle1", _circle_cvs(), cyclic=True)
    clob = _lattice([nurbs])
    _bend(clob, False)
    cbox, box = Box(clob, False), Box(lob, True)
    names = cube.name, nurbs.name
    bpy.ops.ed.undo_push(message="lattices bent")
    _move(cube, 0.5)
    _move(nurbs, 0.5)
    bpy.ops.ed.undo_push(message="moved")

    def check(what, moved):
        c, n = (bpy.data.objects[x] for x in names)
        assert _top_row_x(c) == ([0.25, 1.0, 1.0] if moved else [-0.5, 0.25, 1.0]), (what, _top_row_x(c))
        _check(c, box, what)
        _check(n, cbox, what)

    check("moved", True)
    bpy.ops.ed.undo()
    _settle()
    check("after Undo", False)
    bpy.ops.ed.redo()
    _settle()
    check("after Redo", True)
    path = os.path.join(tempfile.mkdtemp(prefix="allset_ffd_"), "lattice_world.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    check("reopened", True)
    for n in names:
        _move(bpy.data.objects[n], -0.5)
    check("reopened, moved back", False)
