"""ffd1 Local Influence S / T / U are one attribute each, like Maya, whichever way they are reached: the Channel Box
INPUTS row, the Attribute Editor field and the script commands setAttr / getAttr (long or short name: lis / lit /
liu) give the same value and move the same points, and the script command setKeyframe keys one curve.

- Deform > Lattice and the script command lattice make the lattice in Local mode with Local Influence 2 2 2, like
  Maya: on polyCube -sx 2 -sy 4 -sz 2 -h 2 with a 2 5 2 lattice, moving lattice point pt[1][2][1] (0.5, 0, 0.5) by
  +0.5 in X moves only the three points of the middle row (y = 0) with x >= 0 and z >= 0: (0.5, 0, 0.5) all the way
  to x 1.0, (0, 0, 0.5) to x 0.25, (0.5, 0, 0) to x 0.75. The rows above and below (y = +-0.5) stay.
- Each value takes 2..30, a whole number. setAttr below 2 or past 30 is Maya's error and the value stays; listAttr -k
  lists envelope, localInfluenceS, localInfluenceT, localInfluenceU.
- Local Influence 3 and up along T spreads the move over more lattice rows: the middle row moves less than all the
  way and the rows above and below follow."""

from importlib import import_module

import bpy
from mathutils import Vector

import kit
import test_deformer_attrs_one_rule as da
import test_deformer_rows_more_one_rule as more

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
compat = import_module(kit.MODULE + ".compat")
deformers = import_module(kit.MODULE + ".operators.deformers")
ffd_local = import_module(kit.MODULE + ".operators.ffd_local")
ow = import_module(kit.MODULE + ".operators.option_windows")
units = import_module(kit.MODULE + ".operators.units")

ATTRS = (("localInfluenceS", "lis"), ("localInfluenceT", "lit"), ("localInfluenceU", "liu"))


def _cube():
    """pCube1 = polyCube -sx 2 -sy 4 -sz 2 -h 2 (y -1..1)."""
    da._clean()
    cmds.polyCube(sx=2, sy=4, sz=2, h=2)
    ob = bpy.data.objects["pCube1"]
    da._pick(ob)
    return ob


def _by_menu():
    ob = _cube()
    res = bpy.ops.allset.menu_item(item="Deform/Lattice")
    assert res == {'FINISHED'}, res
    return ob


def _by_option_box():
    ob = _cube()
    ow.run(ow.find_path("Deform/Lattice"), bpy.context, {})
    return ob


def _by_script():
    ob = _cube()
    cmds.lattice("pCube1", dv=(2, 5, 2), oc=True)
    return ob


MAKERS = {"Deform > Lattice": _by_menu, "Deform > Lattice option box": _by_option_box, "script lattice": _by_script}


def _scene(make=_by_menu):
    """pCube1 with ffd1 (lattice 2 5 2 around it), lattice point pt[1][2][1] moved +0.5 in X."""
    ob = make()
    md = ob.modifiers["ffd1"]
    lob = bpy.data.objects["ffd1Lattice"]
    lat = lob.data
    assert (lat.points_u, lat.points_w, lat.points_v) == (2, 5, 2), (lat.points_u, lat.points_w, lat.points_v)
    u = units.maya_unit(bpy.context.scene)
    # Maya (0.5, 0, 0.5) = Blender (0.5, -0.5, 0) in Maya units
    want = Vector((0.5, -0.5, 0.0)) * u
    pt = min(lat.points, key=lambda p: (lob.matrix_world @ Vector(p.co) - want).length)
    assert (lob.matrix_world @ Vector(pt.co) - want).length < 1e-5 * u, lob.matrix_world @ Vector(pt.co)
    pt.co_deform = Vector(pt.co_deform) + lob.matrix_world.inverted_safe().to_3x3() @ Vector((0.5 * u, 0.0, 0.0))
    lob.update_tag()
    bpy.context.view_layer.update()
    return ob, md


def _maya_points(ob):
    """The deformed points of ``ob`` as Maya (x, y, z) in Maya units."""
    u = units.maya_unit(bpy.context.scene)
    return [Vector((p.x, p.z, -p.y)) / u for p in more._points(ob)]


def _rest(ob):
    u = units.maya_unit(bpy.context.scene)
    return [Vector((p.x, p.z, -p.y)) / u for p in (ob.matrix_world @ v.co for v in ob.data.vertices)]


def _like_maya_influence_2(rest):
    """Local Influence 2 2 2: a point on the middle row (y = 0) takes the move by (x + 0.5) * (z + 0.5)."""
    return [Vector((p.x + 0.5 * (p.x + 0.5) * (p.z + 0.5), p.y, p.z)) if abs(p.y) < 1e-6 else p.copy()
            for p in rest]


def _far(a, b):
    return max((p - q).length for p, q in zip(a, b))


def test_new_lattice_is_local_influence_2():
    for how, make in MAKERS.items():
        ob, md = _scene(make)
        for long, short in ATTRS:
            assert cmds.getAttr(f"ffd1.{long}") == 2, (how, long, cmds.getAttr(f"ffd1.{long}"))
            assert cmds.getAttr(f"ffd1.{short}") == 2, (how, short)
        assert cmds.listAttr("ffd1", k=True) == ["envelope", "localInfluenceS", "localInfluenceT",
                                                 "localInfluenceU"], (how, cmds.listAttr("ffd1", k=True))
        rest = _rest(ob)
        got = _maya_points(ob)
        want = _like_maya_influence_2(rest)
        assert _far(got, want) < 1e-5, (how, _far(got, want))
        moved = sorted((round(r.x, 4), round(r.z, 4), round(g.x, 4))
                       for r, g in zip(rest, got) if (g - r).length > 1e-6)
        assert moved == [(0.0, 0.5, 0.25), (0.5, 0.0, 0.75), (0.5, 0.5, 1.0)], (how, moved)
        print(how, "moved", moved)


def test_channel_box_and_attribute_editor_rows():
    ob, md = _scene()
    labels = [a.label for a in deformers.attrs(md)]
    assert labels == ["Envelope", "Local Influence S", "Local Influence T", "Local Influence U"], labels
    da._show(ob, md)
    assert da._ae_rows(ob) == da._cb_rows(md), (da._ae_rows(ob), da._cb_rows(md))
    print("rows", da._cb_rows(md))


def test_every_entry_sets_one_value_and_the_same_points():
    for long, short in ATTRS:
        got = {}
        for how, entry in more._entries("ffd1", long, short).items():
            ob, md = _scene()
            entry(ob, md, 3)
            assert cmds.getAttr(f"ffd1.{long}") == 3, (how, long, cmds.getAttr(f"ffd1.{long}"))
            assert cmds.getAttr(f"ffd1.{short}") == 3, (how, short)
            assert ffd_local.get(md, long[-1]) == 3, (how, long)
            got[how] = _maya_points(ob)
            entry(ob, md, 2)
            assert _far(_maya_points(ob), _like_maya_influence_2(_rest(ob))) < 1e-5, (how, long)
        first = next(iter(got.values()))
        assert all(_far(g, first) < 1e-6 for g in got.values()), long


def test_wider_influence_along_t_spreads_the_move():
    ob, md = _scene()
    rest = _rest(ob)
    cmds.setAttr("ffd1.localInfluenceT", 3)
    got = _maya_points(ob)
    corner = next(g for r, g in zip(rest, got) if (r - Vector((0.5, 0.0, 0.5))).length < 1e-6)
    above = next(g for r, g in zip(rest, got) if (r - Vector((0.5, 0.5, 0.5))).length < 1e-6)
    below = next(g for r, g in zip(rest, got) if (r - Vector((0.5, -0.5, 0.5))).length < 1e-6)
    assert 0.5 < corner.x < 1.0 - 1e-4, corner
    assert above.x > 0.5 + 1e-4 and abs(above.x - below.x) < 1e-6, (above, below)
    # S and U stay 2: x = 0 takes half of what x = 0.5 takes
    half = next(g for r, g in zip(rest, got) if (r - Vector((0.0, 0.0, 0.5))).length < 1e-6)
    assert abs(half.x - (corner.x - 0.5) / 2) < 1e-5, (half, corner)
    # the top and bottom rows stay
    for r, g in zip(rest, got):
        if abs(abs(r.y) - 1.0) < 1e-6:
            assert (g - r).length < 1e-6, (r, g)


def test_limits():
    ob, md = _scene()
    cmds.setAttr("ffd1.localInfluenceT", 6)
    more._raises(lambda: cmds.setAttr("ffd1.localInfluenceT", 1),
                 "setAttr: Cannot set the attribute 'ffd1.localInfluenceT' below its minimum value of 2.")
    more._raises(lambda: cmds.setAttr("ffd1.lit", 0),
                 "setAttr: Cannot set the attribute 'ffd1.localInfluenceT' below its minimum value of 2.")
    more._raises(lambda: cmds.setAttr("ffd1.lis", 31),
                 "setAttr: Cannot set the attribute 'ffd1.localInfluenceS' past its maximum value of 30.")
    assert cmds.getAttr("ffd1.localInfluenceT") == 6
    assert cmds.getAttr("ffd1.localInfluenceS") == 2
    cmds.setAttr("ffd1.localInfluenceU", 30)
    assert cmds.getAttr("ffd1.liu") == 30
    more._raises(lambda: cmds.setAttr("ffd1.lit", 1.9),
                 "setAttr: Cannot set the attribute 'ffd1.localInfluenceT' below its minimum value of 2.")
    more._raises(lambda: cmds.setAttr("ffd1.lit", 30.7),
                 "setAttr: Cannot set the attribute 'ffd1.localInfluenceT' past its maximum value of 30.")
    # a value inside the range is rounded, a half up
    for value, want in ((3.6, 4), (3.5, 4), (2.5, 3), (4.4, 4), (29.6, 30)):
        cmds.setAttr("ffd1.lit", value)
        assert cmds.getAttr("ffd1.lit") == want, (value, cmds.getAttr("ffd1.lit"))
    # a typed value outside 2..30 lands on the nearest end, a fraction on the nearest whole number
    for text, want in (("1", 2), ("45", 30), ("3.4", 3)):
        da._type_cb(ob, md, deformers.attr(md, deformers.PREFIX + "localInfluenceS"), text)
        assert cmds.getAttr("ffd1.lis") == want, (text, cmds.getAttr("ffd1.lis"))


def test_keys():
    ob, md = _scene()
    lob = bpy.data.objects["ffd1Lattice"]
    scene = bpy.context.scene
    scene.frame_set(1)
    cmds.setAttr("ffd1.lit", 2)
    assert cmds.setKeyframe("ffd1.localInfluenceT") == 1
    scene.frame_set(10)
    cmds.setAttr("ffd1.lit", 4)
    assert cmds.setKeyframe("ffd1", at="lit") == 1
    fcs = compat.id_fcurve_collection(lob)
    fc = fcs.find(f'["{ffd_local.prop("T")}"]') if fcs is not None else None
    assert fc is not None, [f.data_path for f in fcs or ()]
    assert [(round(k.co.x), round(k.co.y)) for k in fc.keyframe_points] == [(1, 2), (10, 4)], list(fc.keyframe_points)
    scene.frame_set(1)
    assert cmds.getAttr("ffd1.lit") == 2
    assert _far(_maya_points(ob), _like_maya_influence_2(_rest(ob))) < 1e-5
    scene.frame_set(10)
    assert cmds.getAttr("ffd1.lit") == 4
    assert _far(_maya_points(ob), _like_maya_influence_2(_rest(ob))) > 1e-3


def test_lattice_made_before_takes_local_influence_2():
    ob, md = _scene()
    lob = bpy.data.objects["ffd1Lattice"]
    lat = lob.data
    for a in ffd_local.AXES:                         # what a lattice made by an earlier version looks like
        del lob[ffd_local.prop(a)]
    del lat[ffd_local.MARK]
    lat.interpolation_type_u = lat.interpolation_type_v = lat.interpolation_type_w = 'KEY_BSPLINE'
    bpy.context.view_layer.update()
    assert _far(_maya_points(ob), _like_maya_influence_2(_rest(ob))) > 1e-3
    assert cmds.getAttr("ffd1.lit") == 2
    ffd_local._on_load()                             # opening the file
    bpy.context.view_layer.update()
    assert _far(_maya_points(ob), _like_maya_influence_2(_rest(ob))) < 1e-5
    cmds.setAttr("ffd1.lit", 3)
    assert cmds.getAttr("ffd1.lit") == 3


def test_script_lattice_local_divisions():
    """``lattice -ldv`` is Local Influence S / T / U; below 2 is refused and nothing is made."""
    _cube()
    more._raises(lambda: cmds.lattice("pCube1", dv=(2, 5, 2), oc=True, ldv=(1, 1, 1)),
                 "Number of divisions cannot be less than 2.")
    assert "ffd1Lattice" not in bpy.data.objects
    cmds.lattice("pCube1", dv=(2, 5, 2), oc=True, ldv=(4, 3, 2))
    got = [cmds.getAttr(f"ffd1.{short}") for _long, short in ATTRS]
    assert got == [4, 3, 2], got
