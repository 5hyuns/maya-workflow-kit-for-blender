"""One rule for the script commands lattice, cluster, nonLinear, wire and sculpt: each makes its deformer through the
maker the Deform menu runs, on the points named (``pCube1.vtx[0:3]``, ``curve1.cv[1:3]``) the way the menu deforms the
same points picked in Edit Mode. The same scene is built for the menu (or its option box with the same values) and
for the command; the node names they return, the handle and the deformed points after the same edit must agree.
Wire and Sculpt deform meshes only: on a curve the command gives the menu's error."""

import math
from importlib import import_module

import bpy
from mathutils import Euler, Vector

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
deformers = import_module(kit.MODULE + ".operators.deformers")
tss = import_module(kit.MODULE + ".operators.deformers_205a")
nm = import_module(kit.MODULE + ".operators.nonlinear_math")
csm = import_module(kit.MODULE + ".operators.cluster_soft_mod")
ow = import_module(kit.MODULE + ".operators.option_windows")
dag = import_module(kit.MODULE + ".operators.dag")

PICKED = (1, 2, 3)
COS = [(0.0, 0.0, 0.0), (1.0, 0.2, 0.8), (2.0, -0.1, 0.1), (3.0, 0.3, 0.9), (4.0, 0.0, 0.2), (5.0, 0.1, 0.7)]
MATRIX = (Vector((0.3, -0.2, 0.4)), Euler((0.2, 0.1, 0.4)))


# --- scenes --------------------------------------------------------------------------------------------------------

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


def _mesh():
    """pCube1: a cube of 8 vertices plus a row of points, PICKED vertices picked."""
    bpy.ops.mesh.primitive_cube_add(size=2.0)
    ob = bpy.context.active_object
    ob.name, ob.data.name = "pCube1", "pCubeShape1"
    ob.location, ob.rotation_euler = MATRIX
    for v in ob.data.vertices:
        v.select = v.index in PICKED
    for e in ob.data.edges:
        e.select = False
    for p in ob.data.polygons:
        p.select = False
    bpy.context.view_layer.update()
    return ob


def _curve():
    data = bpy.data.curves.new("curveShape1", 'CURVE')
    data.dimensions = '3D'
    sp = data.splines.new('NURBS')
    sp.points.add(len(COS) - 1)
    for i, (p, co) in enumerate(zip(sp.points, COS)):
        p.co = (*co, 1.0)
        p.select = i in PICKED
    sp.order_u = 4
    sp.use_endpoint_u = True
    return _place(bpy.data.objects.new("curve1", data))


def _wire_curve():
    data = bpy.data.curves.new("curveShape2", 'CURVE')
    data.dimensions = '3D'
    sp = data.splines.new('POLY')
    sp.points.add(1)
    sp.points[0].co = (-2.0, -0.2, 0.9, 1.0)
    sp.points[1].co = (2.0, 0.2, 1.1, 1.0)
    ob = bpy.data.objects.new("curve2", data)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    return ob


def _pick(*obs):
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    dag.set_picked(bpy.context, list(obs))
    bpy.context.view_layer.update()


def _edit(ob):
    """``ob`` alone picked and in Edit Mode with the PICKED points picked (the menu's way to name points)."""
    _pick(ob)
    bpy.ops.object.mode_set(mode='EDIT')


# --- reading results -----------------------------------------------------------------------------------------------

def _final(ob):
    """World places of ``ob``'s points with its shape keys and modifiers applied (on a copy)."""
    bpy.context.view_layer.update()
    if ob.type == 'MESH':
        ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
        return [ob.matrix_world @ v.co for v in ev.data.vertices]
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


def _rest(ob):
    if ob.type == 'MESH':
        return [ob.matrix_world @ v.co for v in ob.data.vertices]
    return [ob.matrix_world @ co for _k, co, _s in csm.control_points(ob)]


def _same(a, b, what, tol=1e-4):
    assert len(a) == len(b), (what, len(a), len(b))
    worst = max(((Vector(p) - Vector(q)).length for p, q in zip(a, b)), default=0.0)
    assert worst < tol, (what, worst)


def _menu(path, values=None):
    """The Deform menu item, or its option box with ``values``."""
    def run():
        if values is None:
            assert bpy.ops.allset.menu_item(item=path) == {'FINISHED'}, path
        else:
            res = ow.run(ow.find_path(path), bpy.context, values)
            assert not isinstance(res, str) and res & {'FINISHED'}, (path, res)
    return run


def _outcome(make_scene, entry, edit, what):
    """(the objects the entry made, the deformed points after ``edit``) of ``entry`` on a fresh scene."""
    _fresh()
    ob = make_scene()
    before = {o.name for o in bpy.data.objects}
    ret = entry()
    made = sorted(o.name for o in bpy.data.objects if o.name not in before)
    mods = sorted(m.name for m in ob.modifiers)
    rest = _rest(ob)
    edit()
    pts = _final(ob)
    moved = [i for i, (p, r) in enumerate(zip(pts, rest)) if (p - r).length > 1e-5]
    assert moved, (what, "nothing moved")
    return ret, made, mods, pts, moved


def _compare(make_menu_scene, menu, make_script_scene, script, edit, what, want_ret, picked=True):
    _r, made_m, mods_m, pts_m, moved_m = _outcome(make_menu_scene, menu, edit, what + " menu")
    ret, made_s, mods_s, pts_s, moved_s = _outcome(make_script_scene, script, edit, what + " script")
    assert ret == want_ret, (what, ret, want_ret)
    assert made_m == made_s, (what, made_m, made_s)
    assert mods_m == mods_s, (what, mods_m, mods_s)
    _same(pts_m, pts_s, what)
    assert moved_m == moved_s, (what, moved_m, moved_s)
    if picked:
        assert set(moved_s) <= set(PICKED), (what, "points not named moved", moved_s)


def _edit_mesh_scene():
    ob = _mesh()
    _edit(ob)
    return ob


def _edit_curve_scene():
    ob = _curve()
    _edit(ob)
    return ob


def _object_mesh_scene():
    ob = _mesh()
    _pick(ob)
    return ob


def _bare(scene):
    """The scene with nothing picked (the command names its points)."""
    def make():
        ob = scene()
        _pick()
        return ob
    return make


SCENES = (("mesh vertices", _edit_mesh_scene, _bare(_mesh), "pCube1.vtx[1:3]"),
          ("curve CVs", _edit_curve_scene, _bare(_curve), "curve1.cv[1:3]"))


def _move(name, by=(0.2, 0.3, 0.4), rot=0.3):
    def run():
        ob = bpy.data.objects[name]
        ob.location = Vector(ob.location) + Vector(by)
        ob.rotation_euler.z += rot
    return run


# --- lattice -------------------------------------------------------------------------------------------------------

def _lattice_edit():
    lat = bpy.data.objects["ffd1Lattice"]
    lat.data.points[3].co_deform = Vector(lat.data.points[3].co_deform) + Vector((0.2, 0.1, 0.3))
    lat.location = Vector(lat.location) + Vector((0.1, 0.0, 0.2))


def test_lattice_command_is_the_menu_lattice():
    for what, menu_scene, script_scene, comp in SCENES:
        _compare(menu_scene, _menu("Deform/Lattice"), script_scene,
                 lambda c=comp: cmds.lattice(c, divisions=(2, 5, 2), objectCentered=True, ldivisions=(2, 2, 2)),
                 _lattice_edit, "lattice " + what, ["ffd1", "ffd1Lattice", "ffd1Base"])
    # other divisions: the option box's
    _compare(_edit_mesh_scene, _menu("Deform/Lattice", {"divisions": (3, 2, 4)}), _bare(_mesh),
             lambda: cmds.lattice("pCube1.vtx[1:3]", dv=(3, 2, 4), oc=True), _lattice_edit, "lattice divisions",
             ["ffd1", "ffd1Lattice", "ffd1Base"])
    lat = bpy.data.objects["ffd1Lattice"].data
    assert (lat.points_u, lat.points_v, lat.points_w) == (3, 4, 2)


def test_lattice_not_centred_is_a_unit_box_at_the_origin():
    """Like Maya's lattice without -objectCentered (and Center around selection off): a one-unit box around the
    origin, whatever the selection's size."""
    for entry in (_menu("Deform/Lattice", {"center": False}), lambda: cmds.lattice("pCube1")):
        _fresh()
        _object_mesh_scene()
        entry()
        lob = bpy.data.objects["ffd1Lattice"]
        bpy.context.view_layer.update()
        box = [lob.matrix_world @ Vector(p.co) for p in lob.data.points]
        u = cmds.linear_factor()
        for k in range(3):
            assert abs(min(p[k] for p in box) + 0.5 * u) < 1e-6 and abs(max(p[k] for p in box) - 0.5 * u) < 1e-6, k
        assert tuple(lob.scale) == (1.0, 1.0, 1.0), tuple(lob.scale)


# --- cluster -------------------------------------------------------------------------------------------------------

def test_cluster_command_is_the_menu_cluster():
    for what, menu_scene, script_scene, comp in SCENES:
        _compare(menu_scene, _menu("Deform/Cluster"), script_scene, lambda c=comp: cmds.cluster(c),
                 _move("cluster1Handle"), "cluster " + what, ["cluster1", "cluster1Handle"])
    _compare(_edit_mesh_scene, _menu("Deform/Cluster", {"envelope": 0.5}), _bare(_mesh),
             lambda: cmds.cluster("pCube1.vtx[1:3]", envelope=0.5, relative=False), _move("cluster1Handle"),
             "cluster envelope", ["cluster1", "cluster1Handle"])
    # a whole object: the handle at the centre of its box, like the menu in Object Mode
    _compare(_object_mesh_scene, _menu("Deform/Cluster"), _bare(_mesh), lambda: cmds.cluster("pCube1"),
             _move("cluster1Handle"), "cluster object", ["cluster1", "cluster1Handle"], picked=False)
    try:
        cmds.cluster("pCube1", rel=True)
    except RuntimeError:
        pass
    else:
        raise AssertionError("cluster -relative made a cluster")


# --- nonLinear -----------------------------------------------------------------------------------------------------

NONLINEAR = (("bend", "Bend", {"curvature": 45.0, "lowBound": -1.0, "highBound": 0.5},
              {"curvature": 45.0, "low": -1.0, "high": 0.5}),
             ("twist", "Twist", {"endAngle": 60.0}, {"end_angle": 60.0}),
             ("squash", "Squash", {"factor": 0.5}, {"factor": 0.5}),
             ("flare", "Flare", {"endFlareX": 1.5}, {"end_flare": 1.5}),
             ("sine", "Sine", {"amplitude": 0.3, "wavelength": 1.5}, {"amplitude": 0.3, "wavelength": 1.5}),
             ("wave", "Wave", {"amplitude": 0.2, "maxRadius": 3.0}, {"amplitude": 0.2, "max_radius": 3.0}))


def test_nonlinear_command_is_the_menu_nonlinear():
    for kind, label, flags, values in NONLINEAR:
        for what, menu_scene, script_scene, comp in SCENES:
            _compare(menu_scene, _menu(f"Deform/Nonlinear/{label}", values), script_scene,
                     lambda c=comp, k=kind, fl=flags: cmds.nonLinear(c, type=k, **fl),
                     _move(f"{kind}1Handle", (0.1, 0.0, 0.1), 0.2), f"{kind} {what}",
                     [f"{kind}1", f"{kind}1Handle"])


def test_nonlinear_angle_in_the_scene_unit():
    """-curvature reads the scene's rotation unit like every angle the commands take."""
    us = bpy.context.scene.unit_settings
    try:
        us.system_rotation = 'RADIANS'
        _compare(_edit_mesh_scene, _menu("Deform/Nonlinear/Bend", {"curvature": 45.0}), _bare(_mesh),
                 lambda: cmds.nonLinear("pCube1.vtx[1:3]", type="bend", curvature=math.radians(45.0)),
                 _move("bend1Handle", (0.1, 0.0, 0.1), 0.2), "bend radians", ["bend1", "bend1Handle"])
    finally:
        us.system_rotation = 'DEGREES'


# --- sculpt --------------------------------------------------------------------------------------------------------

def test_sculpt_command_is_the_menu_sculpt():
    values = {"max_displacement": 0.5, "dropoff_distance": 2.0, "mode": "Stretch", "inside_mode": "Even",
              "dropoff_type": "Linear", "centered": True}
    _compare(_edit_mesh_scene, _menu("Deform/Sculpt", values), _bare(_mesh),
             lambda: cmds.sculpt("pCube1.vtx[1:3]", mode="stretch", insideMode="even", maxDisplacement=0.5,
                                 dropoffType="linear", dropoffDistance=2.0, groupWithLocator=False,
                                 objectCentered=True),
             _move("sculptor1", (0.1, 0.1, 0.2), 0.0), "sculpt mesh vertices",
             ["sculpt1", "sculptor1", "sculpt1StretchOrigin"])


def _curve_error(entry):
    try:
        entry()
    except RuntimeError as ex:
        return str(ex)
    raise AssertionError("no error on a curve")


def test_sculpt_and_wire_on_a_curve_give_the_menu_error():
    _fresh()
    _curve()
    _pick(bpy.data.objects["curve1"])
    want = _curve_error(lambda: tss.create(bpy.context, 'SCULPT'))
    assert _curve_error(lambda: cmds.sculpt("curve1.cv[1:3]")) == want
    assert _curve_error(lambda: cmds.sculpt("curve1")) == want
    _fresh()
    _curve()
    curve2 = _wire_curve()
    _pick(bpy.data.objects["curve1"], curve2)
    want = _curve_error(lambda: deformers.create(bpy.context, 'WIRE'))
    assert _curve_error(lambda: cmds.wire("curve1.cv[1:3]", w="curve2")) == want
    assert _curve_error(lambda: cmds.wire("curve1", w="curve2")) == want


# --- wire ----------------------------------------------------------------------------------------------------------

def _wire_scene(pick):
    def make():
        ob = _mesh()
        curve = _wire_curve()
        if pick:
            _pick(ob, curve)              # the Wire Tool's order: the deformed object, then the curve
        else:
            _pick()
        return ob
    return make


def test_wire_command_is_the_menu_wire():
    _compare(_wire_scene(True), _menu("Deform/Wire", {"dropoff": 2.0, "envelope": 0.8}), _wire_scene(False),
             lambda: cmds.wire("pCube1", w="curve2", dropoffDistance=(0, 2.0), envelope=0.8),
             _move("curve2", (0.0, 0.0, 0.5), 0.0), "wire object", ["wire1"], picked=False)


def test_wire_command_on_named_vertices():
    """Named vertices: only those follow the wire (like the other deformers' named points)."""
    _fresh()
    ob = _wire_scene(False)()
    assert cmds.wire("pCube1.vtx[1:3]", w="curve2", dds=(0, 5.0)) == ["wire1"]
    rest = _rest(ob)
    _move("curve2", (0.0, 0.0, 0.5), 0.0)()
    moved = [i for i, (p, r) in enumerate(zip(_final(ob), rest)) if (p - r).length > 1e-5]
    assert moved and set(moved) <= set(PICKED), moved


def test_unknown_flags_raise_type_error():
    _fresh()
    _object_mesh_scene()
    for cmd, kwargs in ((cmds.lattice, {"local": True}), (cmds.cluster, {"bindState": 1}),
                        (cmds.nonLinear, {"type": "twist", "startAngle": 10.0}),
                        (cmds.wire, {"w": "pCube1", "crossingEffect": 1.0}), (cmds.sculpt, {"sculptTool": "x"})):
        try:
            cmd("pCube1", **kwargs)
        except TypeError:
            continue
        raise AssertionError((cmd.__name__, kwargs))
