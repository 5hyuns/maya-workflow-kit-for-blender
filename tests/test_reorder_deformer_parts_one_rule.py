"""Reorder Deformers moves a whole node, like Maya: reordering the deformers of an object gives the same points as
making them in the new order. A lattice's ffd1Base and ffd1Inside, a wrap's wrap1Base, a cluster's cluster1Rest /
cluster1Envelope and a skin's Weight Blended half go with their node; whichever way the reorder is reached (the up
and down arrows of the INPUTS node list = the operator, or the function the operator runs) the result is the same."""

import itertools
import math
from importlib import import_module

import bpy
from mathutils import Vector

import kit
import test_deformer_attrs_one_rule as da
import test_deformer_rows_more_one_rule as more

deformer_order = import_module(kit.MODULE + ".operators.deformer_order")
deformers = import_module(kit.MODULE + ".operators.deformers")

EPS = 1e-4


def _sphere_mesh():
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1.0, segments=12, ring_count=8)
    ob = bpy.context.active_object
    ob.name = "pSphere1"
    return ob


def _make(ob, kind):
    if kind == "cluster":
        da._pick(ob)
        da._ok(bpy.ops.allset.cluster())
    elif kind == "ffd":
        da._pick(ob)
        da._ok(bpy.ops.allset.deformer(kind='LATTICE'))
    elif kind == "wrap":
        bpy.ops.mesh.primitive_uv_sphere_add(radius=1.5, segments=10, ring_count=6)
        drv = bpy.context.active_object
        drv.name = "wrapDriver"
        da._pick(ob, drv)
        da._ok(bpy.ops.allset.deformer(kind='WRAP'))
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')


def _pose():
    """Move every handle the same way, whatever order the nodes were made in."""
    objs = bpy.data.objects
    if "cluster1Handle" in objs:
        objs["cluster1Handle"].location += Vector((0.6, 0.0, 0.2))
    if "ffd1Lattice" in objs:
        lat = objs["ffd1Lattice"]
        lat.rotation_euler.z = math.radians(30.0)
        lat.data.points[0].co_deform += Vector((-0.3, -0.2, -0.4))
    if "wrapDriver" in objs:
        objs["wrapDriver"].location += Vector((0.0, 0.0, 0.5))
        objs["wrapDriver"].scale = (1.2, 1.0, 1.0)
    bpy.context.view_layer.update()


def _build(kinds):
    """pSphere1 with ``kinds`` made in that order (first evaluated first), then posed; returns the sphere."""
    da._clean()
    ob = _sphere_mesh()
    for k in kinds:
        _make(ob, k)
    return ob


NODE = {"cluster": "cluster1", "ffd": "ffd1", "wrap": "wrap1"}


def _names(ob):
    return [m.name for m in deformer_order.movable(ob)]


def _by_function(ob, a, b):
    deformer_order.reorder_deformers(ob, a, b)


def _by_operator(ob, a, b):
    """The INPUTS node list's up / down arrows run the operator with the two neighbours."""
    res = bpy.ops.allset.reorder_deformers('EXEC_DEFAULT', True, object=ob.name, first=a, second=b)
    assert res == {'FINISHED'}, res


ENTRIES = {"function": _by_function, "operator (INPUTS arrows)": _by_operator}


def _steps(start, want):
    """reorderDeformers pairs that turn ``start`` into ``want``: each one moves the next wanted node right before the
    node that sits where it should go."""
    order, out = list(start), []
    for i, name in enumerate(want):
        if order[i] != name:
            out.append((order[i], name))
            order = deformer_order.reorder(order, order[i], name)
    assert order == list(want), (order, want)
    return out


def _check(kinds, entry_name, entry):
    bad = []
    for want in itertools.permutations(kinds):
        if list(want) == list(kinds):
            continue
        ref_ob = _build(want)
        _pose()
        ref = more._points(ref_ob)
        ref_stack = [m.name for m in ref_ob.modifiers]
        ob = _build(kinds)
        for a, b in _steps([NODE[k] for k in kinds], [NODE[k] for k in want]):
            entry(ob, a, b)
        _pose()
        got = more._points(ob)
        worst = max((p - q).length for p, q in zip(got, ref))
        stack = [m.name for m in ob.modifiers]
        print(entry_name, kinds, "->", want, "worst", round(worst, 6), stack, "made directly:", ref_stack)
        if worst > EPS or stack != ref_stack:
            bad.append((entry_name, kinds, want, worst, stack, ref_stack))
    return bad


def test_reorder_cluster_and_lattice_like_making_them_in_that_order():
    bad = []
    for name, entry in ENTRIES.items():
        bad += _check(["cluster", "ffd"], name, entry)
    assert not bad, bad


def test_reorder_cluster_lattice_and_wrap_like_making_them_in_that_order():
    bad = []
    for name, entry in ENTRIES.items():
        bad += _check(["cluster", "ffd", "wrap"], name, entry)
    assert not bad, bad


CLUSTER = ["cluster1Rest", "cluster1", "cluster1Envelope"]
FFD = ["ffd1Inside", "ffd1Base", "ffd1"]
WRAP = ["wrap1", "wrap1Base"]


def _stack(ob):
    return [m.name for m in ob.modifiers]


def test_a_new_node_acts_after_the_others_with_its_parts():
    """Maya: a new deformer goes after the ones made before it. Blender puts a new Hook before the first Geometry
    Nodes modifier (a cluster's or a lattice's part); the kit moves it, and a lattice's / wrap's Hook, to the node."""
    for kinds, want in ((["ffd", "cluster"], FFD + CLUSTER), (["cluster", "ffd"], CLUSTER + FFD),
                        (["cluster", "wrap", "ffd"], CLUSTER + WRAP + FFD), (["ffd", "wrap", "cluster"],
                                                                              FFD + WRAP + CLUSTER)):
        ob = _build(kinds)
        assert _stack(ob) == want, (kinds, _stack(ob))
    ob = _build(["ffd", "cluster"])
    da._pick(ob)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    da._ok(bpy.ops.allset.soft_mod())
    bpy.ops.object.mode_set(mode='OBJECT')
    assert _stack(ob) == FFD + CLUSTER + ["softMod1Rest", "softMod1", "softMod1Envelope"], _stack(ob)


def test_script_commands_make_the_same_stack():
    cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
    da._clean()
    ob = _sphere_mesh()
    cmds.lattice("pSphere1")
    cmds.cluster("pSphere1")
    assert _stack(ob) == FFD + CLUSTER, _stack(ob)
    menu = _build(["ffd", "cluster"])
    assert _stack(menu) == FFD + CLUSTER


def test_reorder_keeps_other_modifiers_in_their_slots():
    """A modifier that is no Maya node (the smooth preview) keeps its slot; the nodes move around it whole."""
    display = import_module(kit.MODULE + ".operators.display")
    ob = _build(["cluster", "ffd"])
    preview = ob.modifiers.new(sorted(display.PREVIEW_NAMES)[0], 'SUBSURF')
    deformer_order.reorder_deformers(ob, "cluster1", "ffd1")
    assert _stack(ob) == FFD + CLUSTER + [preview.name], _stack(ob)
