"""shrinkWrap1 Target Smooth Level and Axis Reference are one attribute each, like Maya, whichever way they are
reached: the Channel Box INPUTS row, the Attribute Editor field and the script commands setAttr / getAttr (long or
short name: tsl, ar) give the same value and move the same points; Channel Box Key Selected and setKeyframe key the
same curve.

- Target Smooth Level (0..7, listed after Envelope): the points are moved onto the target smoothed that many times,
  the same surface Mesh > Smooth with Divisions that many makes (each quad cut along its shorter diagonal). 0: the
  target as it is.
- Axis Reference (Target Local 0, Deformed Local 1, Global 3; 2 has no name, is taken and works like Target Local;
  listed after Bounding Box Center): whose axes Parallel To Axes moves along. No other projection reads it."""

from importlib import import_module

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

import kit
import test_deformer_attrs_one_rule as da
import test_deformer_rows_more_one_rule as more
import test_shrink_wrap_one_rule as t

ae_rows = import_module(kit.MODULE + ".ui.ae_rows")
cb_entry = import_module(kit.MODULE + ".ui.cb_entry")
cb_inputs = import_module(kit.MODULE + ".ui.cb_inputs")
cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
deformers = import_module(kit.MODULE + ".operators.deformers")
poly_smooth = import_module(kit.MODULE + ".operators.poly_smooth")
swn = import_module(kit.MODULE + ".operators.shrink_wrap_nodes")

ENTRIES = ("Channel Box INPUTS row", "Attribute Editor field", "setAttr long name", "setAttr short name")


def _entries(key, short):
    """{entry name: function(ob, md, value)} that set attribute ``key`` of shrinkWrap1 (an integer)."""
    def cb_row(ob, md, v):
        da._type_cb(ob, md, deformers.attr(md, deformers.PREFIX + key), str(int(v)))

    def ae_field(ob, md, v):
        da._show(ob, md)
        da._type_ae(ob, more._row_index(ob, key), deformers.attr(md, deformers.PREFIX + key), str(int(v)))

    return {
        "Channel Box INPUTS row": cb_row,
        "Attribute Editor field": ae_field,
        "setAttr long name": lambda ob, md, v: cmds.setAttr(f"shrinkWrap1.{key}", v),
        "setAttr short name": lambda ob, md, v: cmds.setAttr(f"shrinkWrap1.{short}", v),
    }


def _target(rotate=None):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=2.0, segments=8, ring_count=6)
    ob = bpy.context.active_object
    ob.name = "pSphere1"
    if rotate:
        ob.rotation_euler = rotate
    return ob


def _scene(projection="Closest", scale=1.0, rotate=None, target_rotate=None, values=None):
    """pCube1 (side 1, 98 points; ``scale``, ``rotate``) wrapped onto a sphere of radius 2 (8 x 6 faces)."""
    t._fresh()
    ob = t._cube(1.0)
    ob.scale = (scale,) * 3
    if rotate:
        ob.rotation_euler = rotate
    tgt = _target(target_rotate)
    bpy.context.view_layer.update()
    rest = [ob.matrix_world @ v.co for v in ob.data.vertices]
    t._pick(ob, tgt)
    t._run_box(dict({"projection": projection}, **(values or {})))
    return ob, ob.modifiers["shrinkWrap1"], tgt, rest


def _smoothed(tgt, k):
    """The target after Mesh > Smooth with Divisions ``k`` (the kit's Smooth), in world space, as a BVH tree with each
    quad cut along its shorter diagonal."""
    bm = bmesh.new()
    bm.from_mesh(tgt.data)
    bm.transform(tgt.matrix_world)
    if k:
        poly_smooth.smooth(bm, list(bm.faces), divisions=k, keep_border=False)
    vs = [v.co.copy() for v in bm.verts]
    tris = []
    for f in bm.faces:
        ids = [v.index for v in f.verts]
        if len(ids) == 4 and k:
            a, b, c, d = ids
            if (vs[a] - vs[c]).length <= (vs[b] - vs[d]).length:
                tris += [(a, b, c), (a, c, d)]
            else:
                tris += [(b, c, d), (b, d, a)]
        else:
            tris.append(tuple(ids))
    bm.free()
    return BVHTree.FromPolygons(vs, tris)


def _far(a, b):
    return max((p - q).length for p, q in zip(a, b))


def test_rows_and_limits():
    ob, md, _tgt, _rest = _scene()
    keys = [a.key for a in deformers.attrs(md)]
    assert keys[:3] == ["envelope", "targetSmoothLevel", "projection"], keys
    assert keys[keys.index("boundingBoxCenter") + 1] == "axisReference", keys
    k = cmds.listAttr("shrinkWrap1", k=True)
    assert k[1] == "targetSmoothLevel" and k[k.index("boundingBoxCenter") + 1] == "axisReference", k
    ks = cmds.listAttr("shrinkWrap1", k=True, sn=True)
    assert ks[1] == "tsl" and "ar" in ks, ks
    assert cmds.getAttr("shrinkWrap1.tsl") == 0 and cmds.getAttr("shrinkWrap1.ar") == 0
    assert cmds.getAttr("shrinkWrap1.targetSmoothLevel", type=True) == "long"
    assert cmds.getAttr("shrinkWrap1.axisReference", type=True) == "enum"
    ar = deformers.attr(md, deformers.PREFIX + "axisReference")
    assert ar.kind == "ENUM" and list(ar.choices) == ["Target Local", "Deformed Local", "", "Global"]
    # the Channel Box / Attribute Editor rows, the values by name
    rows = {label: text for label, _kind, text in da._cb_rows(md)}
    assert rows["Target Smooth Level"] == "0" and rows["Axis Reference"] == "Target Local", rows
    da._show(ob, md)
    assert {label: text for label, _kind, text in da._ae_rows(ob)} == rows
    cmds.setAttr("shrinkWrap1.ar", 3)
    assert {label: text for label, _kind, text in da._cb_rows(md)}["Axis Reference"] == "Global"
    da._type_cb(ob, md, ar, "deformed")              # a name (or its start) like Maya's enum rows
    assert cmds.getAttr("shrinkWrap1.ar") == 1
    # 2 has no name: taken, read back 2
    cmds.setAttr("shrinkWrap1.ar", 2)
    assert cmds.getAttr("shrinkWrap1.axisReference") == 2
    # past the hard limits: the error, the value stays
    for typed, v, word, limit in (("shrinkWrap1.ar", 4, "past its maximum", 3),
                                  ("shrinkWrap1.axisReference", -1, "below its minimum", 0)):
        more._raises(lambda: cmds.setAttr(typed, v),
                     f"setAttr: Cannot set the attribute 'shrinkWrap1.axisReference' {word} value of {limit}.")
        assert cmds.getAttr("shrinkWrap1.ar") == 2
    cmds.setAttr("shrinkWrap1.tsl", 7)
    assert cmds.getAttr("shrinkWrap1.tsl") == 7
    for typed, v, word, limit in (("shrinkWrap1.tsl", 8, "past its maximum", 7),
                                  ("shrinkWrap1.targetSmoothLevel", -1, "below its minimum", 0)):
        more._raises(lambda: cmds.setAttr(typed, v),
                     f"setAttr: Cannot set the attribute 'shrinkWrap1.targetSmoothLevel' {word} value of {limit}.")
        assert cmds.getAttr("shrinkWrap1.tsl") == 7


def test_target_smooth_level_every_entry():
    """Closest: each point goes to the nearest place of the target after Mesh > Smooth k times."""
    for projection in ("Closest", "Vertex Normals"):
        for k in (0, 1, 2):
            got = {}
            for how, entry in _entries("targetSmoothLevel", "tsl").items():
                ob, md, tgt, rest = _scene(projection)
                entry(ob, md, k)
                assert cmds.getAttr("shrinkWrap1.targetSmoothLevel") == k, (how, k)
                assert deformers.attr(md, deformers.PREFIX + "targetSmoothLevel").get(md) == k, (how, k)
                got[how] = t._world(ob)
            first = got[ENTRIES[0]]
            for how, pts in got.items():
                assert _far(pts, first) < 1e-5, (projection, k, how, _far(pts, first))
            tree = _smoothed(tgt, k)
            for s, g in zip(rest, first):
                assert tree.find_nearest(g)[3] < 1e-4, (projection, k, tuple(s), tuple(g))     # on the surface
                if projection == "Closest":
                    assert abs((g - s).length - tree.find_nearest(s)[3]) < 1e-4, (k, tuple(s), tuple(g))
        # each level moves every point somewhere else
        for k in (1, 2):
            ob, md, _tgt, _rest = _scene(projection)
            cmds.setAttr("shrinkWrap1.tsl", k - 1)
            before = t._world(ob)
            cmds.setAttr("shrinkWrap1.tsl", k)
            after = t._world(ob)
            assert min((a - b).length for a, b in zip(before, after)) > 1e-3, (projection, k)


def _axes_points(scene, along, ar, how):
    ob, md, _tgt, _rest = _scene("Parallel To Axes", **scene)
    swn.set_(md, along, True)
    _entries("axisReference", "ar")[how](ob, md, ar)
    assert cmds.getAttr("shrinkWrap1.axisReference") == ar, (how, ar)
    return t._world(ob)


def test_axis_reference_every_entry():
    """Parallel To Axes along the target's axes (0, 2), the deformed object's (1) or the world's (3)."""
    cube_turned = {"scale": 3.0, "rotate": (0.52, -0.0, 0.35)}
    target_turned = {"scale": 3.0, "target_rotate": (0.0, 0.52, 0.79)}
    for along in ("Along X", "Along Z"):
        for name, scene, same, other in (("cube turned", cube_turned, ((0, 2), (0, 3)), (0, 1)),
                                         ("target turned", target_turned, ((0, 2), (1, 3)), (0, 1))):
            pts = {}
            for ar in (0, 1, 2, 3):
                per = {how: _axes_points(scene, along, ar, how) for how in ENTRIES}
                first = per[ENTRIES[0]]
                for how, p in per.items():
                    assert _far(p, first) < 1e-5, (name, along, ar, how)
                pts[ar] = first
            for a, b in same:
                assert _far(pts[a], pts[b]) < 1e-5, (name, along, a, b)
            assert _far(pts[other[0]], pts[other[1]]) > 0.05, (name, along, other)


def test_axis_reference_only_parallel_to_axes():
    for projection in ("Toward Inner Object", "Toward Center", "Vertex Normals", "Closest"):
        for scene in ({"scale": 3.0, "rotate": (0.52, -0.0, 0.35)}, {"scale": 3.0, "target_rotate": (0.0, 0.52, 0.79)}):
            ob, md, _tgt, _rest = _scene(projection, **scene)
            first = t._world(ob)
            for ar in (1, 2, 3):
                cmds.setAttr("shrinkWrap1.ar", ar)
                assert _far(t._world(ob), first) < 1e-5, (projection, scene, ar)


def test_keys():
    def make():
        ob, md, _tgt, _rest = _scene()
        return ob, md
    got = more._key_both_ways(make, "shrinkWrap1", "targetSmoothLevel", "tsl", 2, swn.path("Target Smooth Level"))
    assert got[2] == [(4.0, 2.0)], got
    got = more._key_both_ways(make, "shrinkWrap1", "axisReference", "ar", 3, swn.path("Axis Reference"))
    assert got[2] == [(4.0, 3.0)], got


def test_node_of_an_older_group_keeps_its_rows():
    """A node made before its group had Target Smooth Level / Axis Reference shows the rows it has; a new node gets
    the new group."""
    ob, md, tgt, _rest = _scene()
    old = md.node_group
    for name in ("Target Smooth Level", "Axis Reference"):
        old.interface.remove(old.interface.items_tree[name])
    old[swn.VERSION_PROP] = swn.VERSION - 1
    keys = [a.key for a in deformers.attrs(md)]
    assert "targetSmoothLevel" not in keys and "axisReference" not in keys and "projection" in keys, keys
    assert cmds.getAttr("shrinkWrap1.projection") == 4
    t._pick(ob, tgt)
    t._run_box({"projection": "Closest"})
    new = ob.modifiers["shrinkWrap2"]
    assert new.node_group is not old and new.node_group.get(swn.VERSION_PROP) == swn.VERSION
    assert swn.is_node(md) and md.node_group is old
    assert "targetSmoothLevel" in [a.key for a in deformers.attrs(new)]
