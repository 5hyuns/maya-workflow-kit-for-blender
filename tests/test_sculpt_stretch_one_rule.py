"""One rule for Maya's sculpt in Stretch mode: the kit's Geometry Nodes sculpt on a mesh and the same rule in Python
(the CVs a sculpt on a curve takes, tension_solidify_sculpt_nodes.sculpt_points / stretch_local) put every point in
the same place, from every entry (Deform > Sculpt option box, the script command sculpt), for both inside modes and
dropoff types, with the sculptor and its stretch origin moved apart, the sculptor turned and scaled and the deformed
object moved. The rule itself is checked against its statement (stretch_local's docstring)."""

import itertools
import math
from importlib import import_module

import bpy
from mathutils import Euler, Vector

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
tss = import_module(kit.MODULE + ".operators.deformers_205a")
nodes = import_module(kit.MODULE + ".operators.tension_solidify_sculpt_nodes")
nm = import_module(kit.MODULE + ".operators.nonlinear_math")
csm = import_module(kit.MODULE + ".operators.cluster_soft_mod")
ow = import_module(kit.MODULE + ".operators.option_windows")
dag = import_module(kit.MODULE + ".operators.dag")

# a block of points around the sculptor and behind it (towards the stretch origins below)
POINTS = [Vector((x * 0.45, y * 0.45, z * 0.5)) for x, y, z in itertools.product(range(-5, 6), range(-5, 6),
                                                                                    range(-2, 3))]
# (sculptor place, sculptor turn, sculptor scale, origin place)
STATES = [
    ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0), 1.0, (0.0, 0.0, 0.0)),
    ((0.0, 0.0, 0.5), (0.0, 0.0, 0.0), 1.0, (0.0, 0.0, 0.0)),
    ((0.5, 0.0, 0.0), (0.0, 0.0, 0.0), 1.0, (0.0, 0.0, 0.0)),
    ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0), 1.0, (0.5, 0.0, 0.0)),
    ((0.0, 0.3, 0.5), (0.0, 0.0, 0.0), 1.0, (0.5, 0.0, -0.2)),
    ((0.2, -0.1, 0.4), (0.3, 0.2, 0.5), 1.0, (-0.4, 0.3, 0.0)),
    ((0.2, -0.1, 0.4), (0.0, 0.0, 0.0), 1.5, (-0.4, 0.3, 0.0)),
]
SETTINGS = [(inside, drop, maxd) for inside in ("Ring", "Even") for drop in ("None", "Linear") for maxd in (0.1, 1.0)]


def _fresh():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for coll in (bpy.data.meshes, bpy.data.curves):
        for d in list(coll):
            coll.remove(d)
    bpy.context.view_layer.update()


def _cloud(name="pCube1", pts=POINTS, at=(0.0, 0.0, 0.0)):
    me = bpy.data.meshes.new(name + "Shape")
    me.from_pydata([tuple(p) for p in pts], [], [])
    ob = bpy.data.objects.new(name, me)
    ob.location = at
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    return ob


def _curve(pts, name="curve1"):
    data = bpy.data.curves.new(name + "Shape", 'CURVE')
    data.dimensions = '3D'
    sp = data.splines.new('POLY')
    sp.points.add(len(pts) - 1)
    for p, co in zip(sp.points, pts):
        p.co = (*co, 1.0)
    ob = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    return ob


def _make(entry, ob, inside, drop, maxd):
    dag.set_picked(bpy.context, [ob])
    bpy.context.view_layer.objects.active = ob
    if entry == "option box":
        res = ow.run(ow.find_path("Deform/Sculpt"), bpy.context,
                     {"mode": "Stretch", "inside_mode": inside, "dropoff_type": drop, "max_displacement": maxd,
                      "dropoff_distance": 1.0, "centered": False})
        assert not isinstance(res, str) and res & {'FINISHED'}, res
    else:
        dag.set_picked(bpy.context, [])
        cmds.sculpt(ob.name, mode="stretch", insideMode=inside.lower(), dropoffType=drop.lower(), mxd=maxd, dds=1.0)
    return ob.modifiers["sculpt1"]


def _state(state):
    at, turn, size, origin = state
    sculptor, so = bpy.data.objects["sculptor1"], bpy.data.objects["sculpt1StretchOrigin"]
    sculptor.location, sculptor.rotation_euler, sculptor.scale = at, Euler(turn), (size, size, size)
    so.location = origin
    bpy.context.view_layer.update()


def _evaluated(ob):
    bpy.context.view_layer.update()
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return [v.co.copy() for v in ev.data.vertices]


def _worst(a, b):
    assert len(a) == len(b), (len(a), len(b))
    return max((Vector(p) - Vector(q)).length for p, q in zip(a, b))


def test_nodes_and_python_give_the_same_points():
    for (inside, drop, maxd), entry in itertools.product(SETTINGS, ("option box", "script sculpt")):
        _fresh()
        ob = _cloud(at=(0.3, -0.2, 0.1))
        md = _make(entry, ob, inside, drop, maxd)
        assert nodes.kind_of(md) == "sculpt"
        rest = [v.co.copy() for v in ob.data.vertices]
        for state in STATES:
            _state(state)
            mesh = _evaluated(ob)
            port = nodes.sculpt_points(ob, md, rest, [1.0] * len(rest))
            worst = _worst(mesh, port)
            assert worst < 1e-4, (entry, inside, drop, maxd, state, worst)
            moved = sum((p - r).length > 1e-5 for p, r in zip(mesh, rest))
            assert moved, (entry, inside, drop, maxd, state)


def test_a_curve_goes_where_the_mesh_goes():
    """The CVs of a curve under the sculpt move like the same points of a mesh (the Python rule and the nodes)."""
    pts = [Vector((x * 0.1 - 3.0, 0.0, 0.0)) for x in range(61)]
    for inside in ("Ring", "Even"):
        outs = []
        for kind in ("mesh", "curve"):
            _fresh()
            ob = _cloud(pts=pts) if kind == "mesh" else _curve(pts)
            dag.set_picked(bpy.context, [])
            cmds.sculpt(ob.name, mode="stretch", insideMode=inside.lower(), mxd=0.1, dds=1.0)
            _state(((0.0, 0.0, 0.5), (0.0, 0.0, 0.0), 1.0, (0.5, 0.0, 0.0)))
            if kind == "mesh":
                outs.append(_evaluated(ob))
                continue
            nm.sync(ob)
            key = ob.data.shape_keys
            out = [Vector(kb.co) for kb in key.key_blocks[0].data]
            for kb in key.key_blocks[1:]:
                for i, (a, b) in enumerate(zip(kb.data, kb.relative_key.data)):
                    out[i] += (Vector(a.co) - Vector(b.co)) * kb.value
            outs.append(out)
        assert _worst(outs[0], outs[1]) < 1e-4, inside


def test_stretch_rule_statement():
    """stretch_local against its statement (sculptor space: a unit sphere at the origin; mathutils keeps 32-bit
    floats)."""
    f = nodes.stretch_local
    m, d = 0.1, 1.0
    # origin at the centre: a point inside goes to the surface + Maximum Displacement, along its own direction
    for q in ((0.3, 0.0, 0.0), (0.0, -0.5, 0.2), (0.1, 0.1, 0.1)):
        got = f(q, (0, 0, 0), d, m, True, True)
        want = Vector(q).normalized() * (1.0 + m)
        assert (got - want).length < 1e-6, (q, got)
    # the centre itself: along +X
    assert (f((0, 0, 0), (0, 0, 0), d, m, True, True) - Vector((1.0 + m, 0, 0))).length < 1e-6
    # between 1 and 1 + dropoff: out by Maximum Displacement, Linear falling to 0 at 1 + dropoff
    for r in (1.0, 1.25, 1.5, 1.99):
        q = Vector((0.0, r, 0.0))
        got = f(q, (0, 0, 0), d, m, True, True)
        assert (got - q * ((r + m * (1.0 - (r - 1.0) / d)) / r)).length < 1e-6, (r, got)
        got = f(q, (0, 0, 0), d, m, True, False)
        assert (got - q * ((r + m) / r)).length < 1e-6, (r, got)
    # beyond 1 + dropoff of the segment origin -> centre: unchanged
    for q in ((2.1, 0.0, 0.0), (0.0, 0.0, -2.5)):
        assert (f(q, (0, 0, 0), d, m, True, True) - Vector(q)).length < 1e-6
    # origin 0.5 below the sculptor (the stretch goes along +Z): a point behind within 1 sideways is pulled to the
    # sculptor's plane; Even shifts it along the stretch by 0.5 · (1 - its distance) / 2, Ring does not
    o = (0.0, 0.0, -0.5)
    q = Vector((0.3, 0.0, -0.8))
    ring = f(q, o, d, m, False, True)
    assert (ring - Vector((1.0 + m, 0.0, 0.0))).length < 1e-6, ring
    even = f(q, o, d, m, True, True)
    assert (even - Vector((0.3, 0.0, 0.5 * 0.7 / 2.0)).normalized() * (1.0 + m)).length < 1e-6, even
    # sideways between 1 and 1 + dropoff: pulled less (by 1 - (sideways - 1) / dropoff)
    q = Vector((1.5, 0.0, -0.4))
    got = f(q, o, d, m, True, True)
    v = Vector((1.5, 0.0, -0.4 * 0.5))
    assert (got - (v + v.normalized() * m * (1.0 - (v.length - 1.0) / d))).length < 1e-6, got
    # in front of the sculptor nothing is pulled
    q = Vector((1.5, 0.0, 0.3))
    assert (f(q, o, d, m, True, True) - (q + q.normalized() * m * (1.0 - (q.length - 1.0) / d))).length < 1e-6


def test_a_bigger_sculptor_scales_the_whole_rule():
    """Sculptor scale s with the points, Dropoff Distance and Maximum Displacement times s: every point lands at s
    times its place in the scale-1 scene (the radius, the dropoff and the stretch shift all grow together)."""
    s = 2.0
    outs = []
    for size in (1.0, s):
        _fresh()
        ob = _cloud(pts=[p * size for p in POINTS])
        dag.set_picked(bpy.context, [])
        cmds.sculpt(ob.name, mode="stretch", insideMode="even", dropoffType="linear", mxd=0.3 * size, dds=0.8 * size)
        _state(((0.0, 0.3 * size, 0.5 * size), (0.0, 0.0, 0.0), size, (0.5 * size, 0.0, -0.2 * size)))
        outs.append(_evaluated(ob))
    assert _worst([p * s for p in outs[0]], outs[1]) < 1e-4


def test_flip_and_project_unchanged_by_the_origin():
    """Flip and Project read no stretch origin: moving it moves nothing."""
    for mode in ("flip", "project"):
        _fresh()
        ob = _cloud()
        dag.set_picked(bpy.context, [])
        cmds.sculpt(ob.name, mode=mode, mxd=0.1)
        _state(((0.0, 0.0, 0.5), (0.0, 0.0, 0.0), 1.0, (0.0, 0.0, 0.0)))
        a = _evaluated(ob)
        _state(((0.0, 0.0, 0.5), (0.0, 0.0, 0.0), 1.0, (0.7, 0.0, -0.3)))
        assert _worst(a, _evaluated(ob)) < 1e-9, mode
        md = ob.modifiers["sculpt1"]
        rest = [v.co.copy() for v in ob.data.vertices]
        assert _worst(a, nodes.sculpt_points(ob, md, rest, [1.0] * len(rest))) < 1e-4, mode
