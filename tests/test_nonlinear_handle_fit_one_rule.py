"""One rule for where a nonlinear deformer's handle goes, like Maya: Deform > Nonlinear (Bend, Flare, Sine, Squash,
Twist, Wave) through the menu, the option window and the script command nonLinear put the handle at the centre of the
object's CV (control hull) box, not rotated, with one scale on all three axes = the largest half-width of that box:
- a NURBS circle of radius 1 (Create > NURBS Primitives > Circle): its CVs, 1.1082 on each axis (the flat axis too),
  not the drawn circle of radius 1;
- a cube of 1 unit: 0.5;
- a NURBS sphere of radius 1 (Create > NURBS Primitives > Sphere): its CVs, 1.2264, not the drawn sphere;
- a Bezier curve: its points and both handles of each point.
Also the add-on's own Nonlinear operator (allset.nonlinear).
Every scene runs in a metre scene and in a centimetre scene: the handle's Scale (what the Channel Box shows and getAttr
returns) is the same number in both, and its size in the world is that number of scene units (#1038).

Lattice with Auto parent to selection on (option window, then the plain menu item reading the saved option): the
lattice is a child of the object, so moving the object moves the deformation with it.
"""

from importlib import import_module

import bpy
from mathutils import Vector

import kit

deformers = import_module(kit.MODULE + ".operators.deformers")
ow = import_module(kit.MODULE + ".operators.option_windows")
cmds = import_module(kit.MODULE + ".command_line.cmds_shim")

TYPES = ("Bend", "Flare", "Sine", "Squash", "Twist", "Wave")
CIRCLE = 1.1082                  # Maya units: the CVs of a NURBS circle of radius 1
SPHERE = 1.2264                  # the CVs of a NURBS sphere of radius 1
TOL = 2e-3
# scene length unit -> Blender units per scene unit (scale_length 1)
UNITS = {'METERS': 1.0, 'CENTIMETERS': 0.01}
U = {"now": 1.0}


def _unit(name):
    us = bpy.context.scene.unit_settings
    us.system, us.scale_length, us.length_unit = 'METRIC', 1.0, name
    U["now"] = UNITS[name]


def m2b(p):
    return Vector((p[0], -p[2], p[1])) * U["now"]


def b2m(v):
    v = Vector(v) / U["now"]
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


def _pick(*obs):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in obs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = obs[-1]


def _link(ob):
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _made(path):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    assert bpy.ops.allset.menu_item(item=path) == {'FINISHED'}, path
    ob = bpy.context.view_layer.objects.active
    assert ob is not None and ob.type in ('CURVE', 'SURFACE'), (path, ob)
    return ob


def _cube():
    """A cube of 1 unit (8 points), its centre at Maya (1, 2, 3)."""
    me = bpy.data.meshes.new("pCubeShape1")
    me.from_pydata([m2b((x * 0.5 + 1, y * 0.5 + 2, z * 0.5 + 3)) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)],
                   [], [])
    return _link(bpy.data.objects.new("pCube1", me))


def _bezier():
    """An open Bezier curve along Maya X whose end handles reach Maya Y +-2: the drawn curve stays inside Y 0 .. 1.5."""
    data = bpy.data.curves.new("bezierShape1", 'CURVE')
    data.dimensions = '3D'
    sp = data.splines.new('BEZIER')
    sp.bezier_points.add(1)
    for bp, x, s in zip(sp.bezier_points, (-0.5, 0.5), (1, -1)):
        bp.handle_left_type = bp.handle_right_type = 'FREE'
        bp.co = m2b((x, 0, 0))
        bp.handle_left, bp.handle_right = m2b((x, -2 * s, 0)), m2b((x, 2 * s, 0))
    return _link(bpy.data.objects.new("bezier1", data))


# (scene, Maya centre, half-width)
SCENES = {
    "NURBS circle": (lambda: _made("Create/NURBS Primitives/Circle"), (0, 0, 0), CIRCLE),
    "cube": (_cube, (1, 2, 3), 0.5),
    "NURBS sphere": (lambda: _made("Create/NURBS Primitives/Sphere"), (0, 0, 0), SPHERE),
    "Bezier curve": (_bezier, (0, 0, 0), 2.0),
}


def _menu(label):
    def run(ob):
        _pick(ob)
        assert bpy.ops.allset.menu_item(item=f"Deform/Nonlinear/{label}") == {'FINISHED'}, label
    return run


def _window(label):
    def run(ob):
        _pick(ob)
        res = ow.run(ow.find_path(f"Deform/Nonlinear/{label}"), bpy.context, {})
        assert res == {'FINISHED'}, (label, res)
    return run


def _script(label):
    def run(ob):
        _pick(ob)
        cmds.nonLinear(ob.name, type=label.lower())
    return run


ENTRIES = {"menu": _menu, "option window": _window, "script nonLinear": _script}


def _check(handle, centre, half, what):
    got = b2m(handle.matrix_world.translation)
    assert (got - Vector(centre)).length < TOL, (what, tuple(got), centre)
    assert tuple(handle.rotation_euler) == (0.0, 0.0, 0.0) and handle.parent is None, (what, handle.parent)
    # the Scale channel is the half-width in scene units, whatever the unit; so is what getAttr returns
    assert all(abs(c - half) < TOL for c in handle.scale), (what, tuple(handle.scale), half)
    got = [cmds.getAttr(f"{handle.name}.{a}") for a in ("sx", "sy", "sz")]
    assert all(abs(c - half) < TOL for c in got), (what, "getAttr", got, half)
    # the handle's size in the world, in Blender units
    world = handle.matrix_world.to_scale()
    assert all(abs(c - half * U["now"]) < TOL * U["now"] for c in world), (what, tuple(world), half, U["now"])


def test_handle_fits_the_cv_box():
    bad = []
    try:
        for unit in UNITS:
            _unit(unit)
            for label in TYPES:
                for scene, (make, centre, half) in SCENES.items():
                    for entry, run in ENTRIES.items():
                        _fresh()
                        ob = make()
                        bpy.context.view_layer.update()
                        run(label)(ob)
                        handle = bpy.data.objects.get(f"{label.lower()}1Handle")
                        what = f"{label} on the {scene} ({entry}, {unit})"
                        if handle is None:
                            bad.append((what, "no handle"))
                            continue
                        try:
                            _check(handle, centre, half, what)
                        except AssertionError as e:
                            bad.append(e.args)
    finally:
        _unit('METERS')
    for b in bad:
        print("DIFF", b)
    assert not bad, bad


def test_addon_nonlinear_operator_fits_the_cv_box():
    try:
        for unit in UNITS:
            _unit(unit)
            for method in ('BEND', 'TWIST', 'STRETCH', 'TAPER'):
                for scene, (make, centre, half) in SCENES.items():
                    _fresh()
                    ob = make()
                    bpy.context.view_layer.update()
                    _pick(ob)
                    assert bpy.ops.allset.nonlinear(method=method) == {'FINISHED'}
                    handle = next(o for o in bpy.data.objects if o.name.endswith("Handle"))
                    _check(handle, centre, half, f"allset.nonlinear {method} on the {scene} ({unit})")
    finally:
        _unit('METERS')


def _bent_lattice_move(make_lattice):
    """A cube of 2 x 2 x 2 faces, a lattice made by ``make_lattice``, its +X top points moved +0.5 X, then the cube
    moved +0.5 X: (points after the bend, points after the move), Maya world."""
    _fresh()
    pts = [(x * 0.5, y * 0.5, z * 0.5) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1)
           if max(abs(x), abs(y), abs(z)) == 1]
    me = bpy.data.meshes.new("pCubeShape1")
    me.from_pydata([m2b(c) for c in pts], [], [])
    cube = _link(bpy.data.objects.new("pCube1", me))
    _pick(cube)
    make_lattice()
    lob = bpy.context.view_layer.objects.active
    assert lob is not None and lob.type == 'LATTICE', lob
    top = max(q.co.z for q in lob.data.points)
    to_local = lob.matrix_world.inverted().to_3x3()
    for p in lob.data.points:
        if p.co.x > 0 and p.co.z == top:
            p.co_deform = Vector(p.co) + to_local @ m2b((0.5, 0, 0))
    lob.data.update_tag()

    def final():
        for _i in range(4):
            bpy.context.view_layer.update()
        ev = cube.evaluated_get(bpy.context.evaluated_depsgraph_get())
        return [b2m(ev.matrix_world @ v.co) for v in ev.data.vertices]

    bent = final()
    cube.location += m2b((0.5, 0, 0))
    return lob, cube, bent, final()


def test_lattice_auto_parent_moves_with_the_object():
    key = ow.find_path("Deform/Lattice").key
    old = ow.saved(key)
    try:
        for what, make in (
                ("option window", lambda: ow.run(ow.find_path("Deform/Lattice"), bpy.context, {"auto_parent": True})),
                ("menu after the option was saved", lambda: bpy.ops.allset.menu_item(item="Deform/Lattice"))):
            lob, cube, bent, moved = _bent_lattice_move(make)
            assert lob.parent == cube, (what, lob.parent)
            top = sorted(round(p.x, 4) for p in bent if abs(p.y - 0.5) < 1e-6 and abs(p.z - 0.5) < 1e-6)
            assert top == [-0.5, 0.25, 1.0], (what, top)
            assert all((m - b - Vector((0.5, 0, 0))).length < 1e-4 for b, m in zip(bent, moved)), what
            ow.store(key, {**ow.current(key), "auto_parent": True})
        ow.store(key, {**ow.current(key), "auto_parent": False})
        lob, cube, bent, moved = _bent_lattice_move(lambda: bpy.ops.allset.menu_item(item="Deform/Lattice"))
        assert lob.parent is None
        top = sorted(round(p.x, 4) for p in moved if abs(p.y - 0.5) < 1e-6 and abs(p.z - 0.5) < 1e-6)
        assert top == [0.25, 1.0, 1.0], top                  # off: the cube slides through the lattice
    finally:
        ow.store(key, old)
        _fresh()
