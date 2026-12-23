"""One rule for Wire and Sculpt on a NURBS curve (like Maya): the whole curve or only its picked CVs follow the wire
curve / the sculptor; the CVs not taken keep their place. Every entry (Deform > Wire / Sculpt, their option boxes,
the script commands wire / sculpt) makes the same node through the same maker, and a CV goes where the same point of
a mesh goes under the same deformer (the kit's Geometry Nodes wire / sculpt on the mesh)."""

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
wire = import_module(kit.MODULE + ".operators.wire_deformer")
history = import_module(kit.MODULE + ".operators.history")

PICKED = (1, 2, 3)
# rising in every axis: the whole curve's bounding box is its CVs' (a centred sculptor sits where the mesh's does)
COS = [(0.0, 0.0, 0.0), (1.0, 0.1, 0.05), (2.0, 0.15, 0.2), (3.0, 0.3, 0.25), (4.0, 0.35, 0.3), (5.0, 0.4, 0.45)]
MATRIX = (Vector((0.3, -0.2, 0.4)), Euler((0.2, 0.1, 0.4)))


# --- scenes --------------------------------------------------------------------------------------------------------

def _fresh():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for coll in (bpy.data.meshes, bpy.data.curves):
        for d in list(coll):
            coll.remove(d)
    bpy.context.view_layer.update()


def _place(ob, turned=True):
    ob.location = MATRIX[0]
    if turned:
        ob.rotation_euler = MATRIX[1]
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    return ob


def _curve(picked=PICKED, turned=True):
    data = bpy.data.curves.new("curveShape1", 'CURVE')
    data.dimensions = '3D'
    sp = data.splines.new('NURBS')
    sp.points.add(len(COS) - 1)
    for i, (p, co) in enumerate(zip(sp.points, COS)):
        p.co = (*co, 1.0)
        p.select = i in picked
    sp.order_u = 4
    sp.use_endpoint_u = True
    return _place(bpy.data.objects.new("curve1", data), turned)


def _mesh(picked=PICKED, turned=True):
    me = bpy.data.meshes.new("pCubeShape1")
    me.from_pydata(COS, [], [])
    for v in me.vertices:
        v.select = v.index in picked
    return _place(bpy.data.objects.new("pCube1", me), turned)


def _wire_curve():
    """curve2: a straight wire above the points (it is moved and turned after the wire is made)."""
    data = bpy.data.curves.new("curveShape2", 'CURVE')
    data.dimensions = '3D'
    sp = data.splines.new('POLY')
    sp.points.add(1)
    sp.points[0].co = (-1.0, 0.3, 1.0, 1.0)
    sp.points[1].co = (6.0, 0.3, 1.0, 1.0)
    ob = bpy.data.objects.new("curve2", data)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    return ob


def _pick(*obs):
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    dag.set_picked(bpy.context, list(obs))
    bpy.context.view_layer.update()


def _edit(*obs):
    """``obs`` picked (the last one active) and in Edit Mode: the first one's PICKED points picked."""
    _pick(*obs)
    bpy.ops.object.mode_set(mode='EDIT')


# --- reading results -----------------------------------------------------------------------------------------------

def _cvs(ob):
    return [ob.matrix_world @ co for _k, co, _s in csm.control_points(ob)]


def _final(ob):
    """World places of ``ob``'s points as drawn: a mesh's evaluated vertices; a curve's CVs with its shape keys mixed
    (its kit wire / sculpt modifier itself moves nothing: Weight 0)."""
    bpy.context.view_layer.update()
    if ob.type == 'MESH':
        ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
        return [ob.matrix_world @ v.co for v in ev.data.vertices]
    nm.sync(ob)
    key = ob.data.shape_keys
    rest = [Vector(co) for _k, co, _s in csm.control_points(ob)]
    if key is None:
        return [ob.matrix_world @ p for p in rest]
    out = [Vector(kb.co) for kb in key.key_blocks[0].data]
    for kb in key.key_blocks[1:]:
        if kb.mute:
            continue
        for i, (a, b) in enumerate(zip(kb.data, kb.relative_key.data)):
            out[i] += (Vector(a.co) - Vector(b.co)) * kb.value
    return [ob.matrix_world @ p for p in out]


def _same(a, b, what, tol=1e-4):
    assert len(a) == len(b), (what, len(a), len(b))
    worst = max(((Vector(p) - Vector(q)).length for p, q in zip(a, b)), default=0.0)
    assert worst < tol, (what, worst)


def _moved(pts, rest):
    return [i for i, (p, r) in enumerate(zip(pts, rest)) if (Vector(p) - Vector(r)).length > 1e-5]


def _move(name, by, rot=0.0):
    ob = bpy.data.objects[name]
    ob.location = Vector(ob.location) + Vector(by)
    ob.rotation_euler.z += rot
    bpy.context.view_layer.update()


def _menu(path, values=None):
    def run():
        if values is None:
            assert bpy.ops.allset.menu_item(item=path) == {'FINISHED'}, path
        else:
            res = ow.run(ow.find_path(path), bpy.context, values)
            assert not isinstance(res, str) and res & {'FINISHED'}, (path, res)
    return run


# --- Wire ----------------------------------------------------------------------------------------------------------

def _wire_edit():
    _move("curve2", (0.1, 0.2, 0.6), 0.15)


def _wire_outcome(entry, picked, what, deformed="curve1"):
    """(names made, modifiers, CVs after the edit, rest) of ``entry`` on curve1 / pCube1 with curve2 as the wire."""
    _fresh()
    ob = _curve() if deformed == "curve1" else _mesh()
    curve2 = _wire_curve()
    if entry[0] == "menu":
        if picked:
            _edit(ob, curve2)             # the deformed points, then the wire curve (both in Edit Mode)
        else:
            _pick(ob, curve2)
    else:
        _pick()
    before = {o.name for o in bpy.data.objects}
    ret = entry[1]()
    made = sorted(o.name for o in bpy.data.objects if o.name not in before)
    mods = sorted(m.name for m in ob.modifiers)
    rest = _cvs(ob) if ob.type == 'CURVE' else [ob.matrix_world @ v.co for v in ob.data.vertices]
    sel = sorted(o.name for o in bpy.context.selected_objects)
    _wire_edit()
    return ret, made, mods, _final(ob), rest, sel


def _wire_entries(picked, dropoff):
    comp = "curve1.cv[1:3]" if picked else "curve1"
    box = {"dropoff": dropoff, "envelope": 1.0}
    return ((f"Deform > Wire option box (dropoff {dropoff})", ("menu", _menu("Deform/Wire", box))),
            ("script wire", ("cmd", lambda: cmds.wire(comp, w="curve2", dds=(0, dropoff)))))


def test_wire_on_a_curve_from_every_entry():
    for picked in (True, False):
        for dropoff in (1.0, 3.0):
            outs = []
            for what, entry in _wire_entries(picked, dropoff):
                outs.append((what,) + _wire_outcome(entry, picked, what))
            # the mesh with the same points named: the kit's Geometry Nodes wire
            mesh_cmd = ("cmd", lambda: cmds.wire("pCube1.vtx[1:3]" if picked else "pCube1", w="curve2",
                                                 dds=(0, dropoff)))
            _r, _m, _mods, mesh_pts, _rest, _sel = _wire_outcome(mesh_cmd, picked, "mesh", "pCube1")
            for what, ret, made, mods, pts, rest, sel in outs:
                tag = (what, picked, dropoff)
                assert made == ["curve2BaseWire"], (tag, made)
                assert mods == ["wire1"], (tag, mods)
                assert sel == ["curve2"], (tag, sel)            # like Maya: the wire curve selected afterwards
                moved = _moved(pts, rest)
                assert moved and set(moved) <= set(PICKED if picked else range(len(COS))), (tag, moved)
                _same(pts, mesh_pts, tag)
                if what == "script wire":
                    assert ret == ["wire1", "curve2"], (tag, ret)
            _same(outs[0][4], outs[1][4], ("menu vs script", picked, dropoff))
            md = bpy.data.objects["curve1"].modifiers["wire1"] if "curve1" in bpy.data.objects else None
            assert md is None or nm.kind_of(md) == "wire"


def test_wire_on_a_curve_follows_the_rule():
    """A straight wire moved straight up: each CV taken moves by w = 1 - (d / D)², d its distance to the wire."""
    for dropoff in (1.0, 3.0):
        _fresh()
        data = bpy.data.curves.new("curveShape1", 'CURVE')
        sp = data.splines.new('NURBS')
        sp.points.add(5)
        for i, p in enumerate(sp.points):
            p.co = (float(i), 0.0, 0.0, 1.0)
        sp.order_u = 4
        sp.use_endpoint_u = True
        curve = bpy.data.objects.new("curve1", data)
        bpy.context.scene.collection.objects.link(curve)
        curve2 = _wire_curve()
        curve2.data.splines[0].points[0].co = (-1.0, 0.0, 0.5, 1.0)
        curve2.data.splines[0].points[1].co = (6.0, 0.0, 0.5, 1.0)
        _pick()
        assert cmds.wire("curve1.cv[1:3]", w="curve2", dds=(0, dropoff)) == ["wire1", "curve2"]
        _move("curve2", (0.0, 0.0, 1.0))
        w = 1.0 - (0.5 / dropoff) ** 2
        for i, p in enumerate(_final(curve)):
            want = Vector((float(i), 0.0, w if i in PICKED else 0.0))
            assert (p - want).length < 1e-5, (dropoff, i, tuple(p), tuple(want))


def test_wire_envelope_rows_and_removal_on_a_curve():
    _fresh()
    curve = _curve()
    _wire_curve()
    _pick()
    cmds.wire("curve1.cv[1:3]", w="curve2", dds=(0, 2.0))
    rest = _cvs(curve)
    _wire_edit()
    md = curve.modifiers["wire1"]
    full = _final(curve)
    a = deformers.attr(md, "maya:envelope")
    a.set(md, 0.5)
    half = _final(curve)
    for i in range(len(COS)):
        _same([half[i]], [rest[i] + (full[i] - rest[i]) * 0.5], ("envelope 0.5", i))
    # the drawn curve = its CVs with the shape key: the modifier adds nothing (the same curve without it)
    c = curve.copy()
    c.data = curve.data.copy()
    del c.data.shape_keys[nm.KEY_PROP]
    c.modifiers.clear()
    bpy.context.scene.collection.objects.link(c)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    drawn = [[o.matrix_world @ v.co for v in o.evaluated_get(dg).to_mesh().vertices] for o in (curve, c)]
    assert len(drawn[0]) > len(COS), len(drawn[0])
    _same(drawn[0], drawn[1], "drawn curve")
    for o in (curve, c):
        o.evaluated_get(dg).to_mesh_clear()
    bpy.data.objects.remove(c)
    deformers.attr(md, "maya:dropoffDistance[0]").set(md, 4.0)
    assert _final(curve) != half, "dropoff did not change the shape"
    history.remove_nodes(bpy.context.scene, [(curve, md)])
    bpy.context.view_layer.update()
    _same(_final(curve), rest, "wire removed")
    assert curve.data.shape_keys is None, "the kit's shape keys stay after the node went"
    assert "curve2BaseWire" not in bpy.data.objects


# --- Sculpt --------------------------------------------------------------------------------------------------------

def _sculpt_edit():
    _move("sculptor1", (0.1, 0.2, 0.3))


def _sculpt_outcome(entry, picked, deformed="curve1"):
    _fresh()
    # not turned: a whole curve's centre is its bounding box's, the mesh's its points' box
    ob = _curve(turned=False) if deformed == "curve1" else _mesh(turned=False)
    if entry[0] == "menu":
        if picked:
            _edit(ob)
        else:
            _pick(ob)
    else:
        _pick()
    before = {o.name for o in bpy.data.objects}
    ret = entry[1]()
    made = sorted(o.name for o in bpy.data.objects if o.name not in before)
    mods = sorted(m.name for m in ob.modifiers)
    rest = _cvs(ob) if ob.type == 'CURVE' else [ob.matrix_world @ v.co for v in ob.data.vertices]
    sel = sorted(o.name for o in bpy.context.selected_objects)
    sculptor = bpy.data.objects["sculptor1"].matrix_world.translation.copy()
    at_making = _final(ob)
    _sculpt_edit()
    return ret, made, mods, at_making, _final(ob), rest, sel, sculptor


def _sculpt_entries(picked):
    comp = "curve1.cv[1:3]" if picked else "curve1"
    return (("Deform > Sculpt", ("menu", _menu("Deform/Sculpt"))),
            ("Deform > Sculpt option box", ("menu", _menu("Deform/Sculpt", {"max_displacement": 0.1}))),
            ("script sculpt (the menu's options)", ("cmd", lambda: cmds.sculpt(comp, oc=True, mxd=0.1))))


def test_sculpt_on_a_curve_from_every_entry():
    for picked in (True, False):
        mesh = _sculpt_outcome(("cmd", lambda: cmds.sculpt("pCube1.vtx[1:3]" if picked else "pCube1", oc=True,
                                                           mxd=0.1)), picked, "pCube1")
        outs = [(what,) + _sculpt_outcome(entry, picked) for what, entry in _sculpt_entries(picked)]
        for what, ret, made, mods, at_making, pts, rest, sel, sculptor in outs:
            tag = (what, picked)
            assert made == ["sculpt1StretchOrigin", "sculptor1"], (tag, made)
            assert mods == ["sculpt1"], (tag, mods)
            assert sel == ["sculptor1"], (tag, sel)
            # like Maya: the sculptor at the centre of the points taken
            _same([sculptor], [mesh[7]], (tag, "sculptor place"))
            want = set(PICKED) if picked else set(range(len(COS)))
            assert set(_moved(at_making, rest)) <= want and _moved(at_making, rest), (tag, _moved(at_making, rest))
            assert set(_moved(pts, rest)) <= want, (tag, _moved(pts, rest))
            _same(at_making, mesh[3], (tag, "made"))
            _same(pts, mesh[4], (tag, "sculptor moved"))
            if what.startswith("script"):
                assert ret == ["sculpt1", "sculptor1", "sculpt1StretchOrigin"], (tag, ret)
        md = bpy.data.objects["curve1"].modifiers["sculpt1"]
        assert nm.kind_of(md) == "sculpt"


def test_sculpt_command_starts_like_the_sculpt_command():
    """The script command sculpt without flags: the sculptor at the origin and Maximum Displacement 1 (the menu's
    options are 0.1 and centred on the selection)."""
    _fresh()
    _curve()
    _pick()
    cmds.sculpt("curve1")
    md = bpy.data.objects["curve1"].modifiers["sculpt1"]
    assert abs(wire.get(md, "Maximum Displacement") - 1.0) < 1e-9
    assert bpy.data.objects["sculptor1"].matrix_world.translation.length < 1e-9
    _fresh()
    _mesh()
    _pick()
    cmds.sculpt("pCube1")
    md = bpy.data.objects["pCube1"].modifiers["sculpt1"]
    assert abs(wire.get(md, "Maximum Displacement") - 1.0) < 1e-9


def test_delete_history_bakes_a_curve_wire_and_sculpt():
    _fresh()
    curve = _curve()
    _wire_curve()
    _pick()
    cmds.wire("curve1.cv[1:3]", w="curve2", dds=(0, 2.0))
    cmds.sculpt("curve1", oc=True, mxd=0.1)
    _wire_edit()
    want = _final(curve)
    _pick(curve)
    assert bpy.ops.allset.menu_item(item="Edit/Delete by Type/History") == {'FINISHED'}
    bpy.context.view_layer.update()
    assert not [m.name for m in curve.modifiers], [m.name for m in curve.modifiers]
    assert curve.data.shape_keys is None
    _same(_cvs(curve), want, "baked")
