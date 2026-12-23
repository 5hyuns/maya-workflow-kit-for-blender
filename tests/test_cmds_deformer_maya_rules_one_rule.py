"""The script commands treat a deformer node's attributes like Maya: every attribute the kit has a row for takes its
Maya short name (bend1.cur, deltaMush1.si, shrinkWrap1.prj, wire1.dds[0] ...) in setAttr, getAttr, setKeyframe -at,
cutKey and keyframe, and listAttr -sn gives it; setAttr past a hard minimum / maximum is an error that keeps the value
(a soft limit doesn't stop it); listAttr -k lists the node's keyable attributes in Maya's order; setKeyframe with no
attribute keys every keyable attribute of the deformer node selected by name (select ffd1), on both cubes of one
ffd1, and with pCube1 selected only pCube1's own channels."""

from importlib import import_module

import bpy

import kit
import test_cmds_deformer_attrs_one_rule as cd
import test_deformer_attrs_one_rule as da
import test_node_key_two_objects_one_rule as nk

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
runner = import_module(kit.MODULE + ".command_line.runner")
deformers = import_module(kit.MODULE + ".operators.deformers")
compat = import_module(kit.MODULE + ".compat")

# the Maya short names of the attributes the kit has rows for, per node
SHORT = {
    "ffd": {"en": "envelope", "lis": "localInfluenceS", "lit": "localInfluenceT", "liu": "localInfluenceU"},
    "cluster": {"en": "envelope"},
    "softMod": {"en": "envelope", "fr": "falloffRadius", "fcx": "falloffCenterX", "fcy": "falloffCenterY",
                "fcz": "falloffCenterZ"},
    "bend": {"en": "envelope", "cur": "curvature", "lb": "lowBound", "hb": "highBound"},
    "deltaMush": {"si": "smoothingIterations", "ss": "smoothingStep"},
    "shrinkWrap": {"en": "envelope", "tsl": "targetSmoothLevel", "prj": "projection", "cni": "closestIfNoIntersection",
                   "rev": "reverse", "bi": "bidirectional", "bbc": "boundingBoxCenter", "ar": "axisReference", "ax": "alongX", "ay": "alongY", "az": "alongZ", "o": "offset",
                   "ti": "targetInflation"},
    "wire": {"en": "envelope", "ro": "rotation", "dds[0]": "dropoffDistance[0]"},
}

# listAttr -k: Maya's keyable attributes of the node, in Maya's order, that the kit has rows for
KEYABLE = {
    "ffd": ["envelope", "localInfluenceS", "localInfluenceT", "localInfluenceU"],
    "cluster": ["envelope"],
    "softMod": ["envelope", "falloffRadius", "falloffCenterX", "falloffCenterY", "falloffCenterZ"],
    "bend": ["envelope", "curvature", "lowBound", "highBound"],
    "deltaMush": ["smoothingIterations", "smoothingStep"],
    "shrinkWrap": ["envelope", "targetSmoothLevel", "projection", "closestIfNoIntersection", "reverse", "bidirectional",
                   "boundingBoxCenter", "axisReference", "alongX", "alongY", "alongZ", "offset", "targetInflation"],
    "wire": ["envelope", "rotation", "dropoffDistance"],
}


def _scene(base):
    if base == "bend":
        da._clean()
        ob = da._cube()
        cd._bend(ob)
        return ob, ob.modifiers["bend1"]
    return da._scene(base)


def _value_of(base, long):
    """A value inside the attribute's hard limits (and one Blender holds)."""
    if long in {"closestIfNoIntersection", "reverse", "bidirectional", "boundingBoxCenter", "alongX", "alongY",
                "alongZ"}:
        return True
    return {"projection": 2, "targetSmoothLevel": 1, "axisReference": 3, "smoothingIterations": 3, "lowBound": -0.5, "highBound": 0.5, "curvature": 30.0,
            "falloffRadius": 2.5, "offset": 0.5, "targetInflation": 0.25, "dropoffDistance[0]": 0.75,
            "localInfluenceS": 3, "localInfluenceT": 4, "localInfluenceU": 5}.get(long, 0.5)


def _same(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return bool(a) == bool(b)
    return abs(float(a) - float(b)) < 1e-4


def test_short_names():
    for base, names in SHORT.items():
        ob, md = _scene(base)
        node = md.name
        rows = cmds.listAttr(node)
        for short, long in names.items():
            assert long in rows, (base, long, rows)
            v = _value_of(base, long)
            cmds.setAttr(f"{node}.{short}", v)
            assert _same(cmds.getAttr(f"{node}.{long}"), v), (base, short, cmds.getAttr(f"{node}.{long}"), v)
            assert _same(cmds.getAttr(f"{node}.{short}"), v), (base, short)
            assert cmds.objExists(f"{node}.{short}"), (base, short)
        got = cmds.listAttr(node, sn=True)
        want = [next((s for s, lg in names.items() if lg == a), a) for a in rows]
        assert got == want, (base, got, want)
        print(base, node, got)


def test_short_names_in_key_commands():
    """setKeyframe -at cur / bend1.cur, keyframe -q and cutKey with the short name act on the attribute's curve."""
    _ob, md = _scene("bend")
    bpy.context.scene.frame_set(1)
    cmds.setAttr("bend1.cur", 10.0)
    assert cmds.setKeyframe("bend1", at="cur") == 1
    bpy.context.scene.frame_set(10)
    cmds.setAttr("bend1.cur", 40.0)
    assert cmds.setKeyframe("bend1.cur") == 1
    assert cmds.keyframe("bend1.curvature", q=True, tc=True) == [1.0, 10.0]
    assert cmds.keyframe("bend1", at="cur", q=True, kc=True) == 2
    got = cmds.keyframe("bend1.cur", q=True, vc=True)
    assert [round(v, 4) for v in got] == [10.0, 40.0], got
    assert cmds.cutKey("bend1.cur", t=(10, 10)) == 1
    assert cmds.keyframe("bend1.curvature", q=True, tc=True) == [1.0]
    # two attributes by short name at once
    assert cmds.setKeyframe("bend1", at=["lb", "hb"]) == 2


def _raises(run, text):
    try:
        run()
    except RuntimeError as e:
        assert str(e) == text, (str(e), text)
    else:
        raise AssertionError(f"no error: {text}")


def test_set_attr_past_a_hard_limit():
    """Past a hard limit: Maya's error, the value stays. Past a soft limit only: accepted."""
    _ob, md = _scene("bend")
    _raises(lambda: cmds.setAttr("bend1.envelope", 3),
            "setAttr: Cannot set the attribute 'bend1.envelope' past its maximum value of 2.")
    _raises(lambda: cmds.setAttr("bend1.en", -2.5),
            "setAttr: Cannot set the attribute 'bend1.envelope' below its minimum value of -2.")
    assert _same(cmds.getAttr("bend1.envelope"), 1.0)
    _raises(lambda: cmds.setAttr("bend1.lowBound", 5),
            "setAttr: Cannot set the attribute 'bend1.lowBound' past its maximum value of 0.")
    assert _same(cmds.getAttr("bend1.lowBound"), -1.0)
    _raises(lambda: cmds.setAttr("bend1.highBound", -1),
            "setAttr: Cannot set the attribute 'bend1.highBound' below its minimum value of 0.")
    assert _same(cmds.getAttr("bend1.highBound"), 1.0)
    cmds.setAttr("bend1.curvature", 1000)          # soft limit only
    assert _same(cmds.getAttr("bend1.curvature"), 1000.0), cmds.getAttr("bend1.curvature")
    cmds.setAttr("bend1.envelope", 2)              # the limit itself is a value
    assert _same(cmds.getAttr("bend1.envelope"), 2.0)
    cmds.setAttr("bend1.envelope", 1.5)            # past the soft limit 1
    assert _same(cmds.getAttr("bend1.envelope"), 1.5)

    _ob, md = _scene("deltaMush")
    before = cmds.getAttr("deltaMush1.smoothingIterations")
    _raises(lambda: cmds.setAttr("deltaMush1.smoothingIterations", -2),
            "setAttr: Cannot set the attribute 'deltaMush1.smoothingIterations' below its minimum value of 0.")
    assert cmds.getAttr("deltaMush1.smoothingIterations") == before
    _raises(lambda: cmds.setAttr("deltaMush1.ss", 1.5),
            "setAttr: Cannot set the attribute 'deltaMush1.smoothingStep' past its maximum value of 1.")

    _ob, md = _scene("wire")
    _raises(lambda: cmds.setAttr("wire1.rotation", 2),
            "setAttr: Cannot set the attribute 'wire1.rotation' past its maximum value of 1.")
    _raises(lambda: cmds.setAttr("wire1.dds[0]", -1),
            "setAttr: Cannot set the attribute 'wire1.dropoffDistance[0]' below its minimum value of 0.")

    _ob, md = _scene("ffd")
    cmds.setAttr("ffd1.envelope", 0.5)             # inside -2..2: no error
    assert _same(cmds.getAttr("ffd1.envelope"), 0.5)
    _raises(lambda: cmds.setAttr("ffd1.envelope", 2.5),
            "setAttr: Cannot set the attribute 'ffd1.envelope' past its maximum value of 2.")
    assert _same(cmds.getAttr("ffd1.envelope"), 0.5)


def test_set_attr_limit_from_the_command_line():
    """The Command Line / Script Editor run the same setAttr: the error line, the value kept."""
    _scene("bend")
    res = runner.run('cmds.setAttr("bend1.envelope", 3)', remember=False)
    assert res.error and "past its maximum value of 2." in res.text, res.text
    assert _same(cmds.getAttr("bend1.envelope"), 1.0)


def test_list_attr_keyable_in_maya_order():
    for base, want in KEYABLE.items():
        _ob, md = _scene(base)
        got = cmds.listAttr(md.name, k=True)
        assert got == want, (base, got, want)
        assert cmds.listAttr(md.name, k=True, u=True) == want, base
        print(base, got)
    # a row made not keyable leaves the list
    _scene("bend")
    cmds.setAttr("bend1.curvature", k=False)
    assert cmds.listAttr("bend1", k=True) == ["envelope", "lowBound", "highBound"]


def _curve_paths(ob):
    fcs = compat.id_fcurve_collection(ob)
    return sorted(f"{fc.data_path}[{fc.array_index}]" for fc in fcs) if fcs is not None else []


def test_set_keyframe_with_a_deformer_node_selected():
    """select ffd1 + setKeyframe: ffd1's keyable attributes on both cubes, no transform keys; pCube1 selected: only
    pCube1's ten transform channels, no ffd1 key."""
    cubes, _lat, _key = nk._scene()
    cmds.select("ffd1")
    bpy.context.scene.frame_set(5)
    assert cmds.setKeyframe() == 4                 # envelope, localInfluenceS / T / U
    got = nk._same_on_both(cubes, "select ffd1; setKeyframe")
    assert [k[:2] for k in got] == [(5.0, 1.0)], got
    assert _curve_paths(cubes[0]) == [f"{nk.PATH}[0]"], _curve_paths(cubes[0])

    cubes, _lat, _key = nk._scene()
    cmds.select("pCube1")
    bpy.context.scene.frame_set(5)
    assert cmds.setKeyframe() == 10
    assert nk._curves(cubes) == [None, None], nk._curves(cubes)
    paths = _curve_paths(cubes[0])
    assert len(paths) == 10 and not any("modifiers" in p for p in paths), paths

    _ob, md = _scene("bend")
    cmds.select("bend1")
    assert cmds.ls(sl=True) == ["bend1"], cmds.ls(sl=True)
    assert cmds.setKeyframe() == 4
    assert cmds.keyframe("bend1", q=True, kc=True) == 4
