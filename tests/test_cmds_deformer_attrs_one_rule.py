"""The script commands know deformer nodes like Maya: ffd1, bend1, cluster1, deltaMush1, shrinkWrap1, wire1 ... and
their attributes (the names the Channel Box INPUTS and the Attribute Editor show) are ordinary node attributes for
setAttr, getAttr, setKeyframe (``ffd1.envelope`` or ``-at envelope ffd1``), cutKey, keyframe, listAttr, select and
nodeType. A value set by script is the value typed in the INPUTS row, a key set by script is the key Channel Box Key
Selected sets on the row (on both cubes for one ffd1 on pCube1 and pCube2), and an unknown attribute is an error like
setAttr's other errors."""

from importlib import import_module

import bpy

import kit
import test_deformer_attrs_one_rule as da
import test_node_key_two_objects_one_rule as nk

cb = import_module(kit.MODULE + ".ui.channel_box")
cb_entry = import_module(kit.MODULE + ".ui.cb_entry")
cb_inputs = import_module(kit.MODULE + ".ui.cb_inputs")
cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
deformers = import_module(kit.MODULE + ".operators.deformers")
key_scope = import_module(kit.MODULE + ".operators.key_scope")


def _bend(ob):
    da._pick(ob)
    got = cmds.nonLinear(ob.name, type="bend")
    assert got[0] == "bend1", got


MAKE = dict(da.MAKE, bend=_bend)


def _number(kind, text):
    """The script value of a Channel Box text of ``TYPED``."""
    if kind == "BOOL":
        return text == "on"
    if kind in ("INT", "ENUM"):
        return int(text)
    return float(text)


def _shown(md, a):
    """The number the Channel Box shows for attribute ``a`` of ``md`` (its units)."""
    v = a.get(md)
    if a.kind == "BOOL":
        return bool(v)
    if a.kind in ("INT", "ENUM"):
        return int(v)
    return cb_entry.to_display(v, a.kind, bpy.context.scene)


def _same(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return bool(a) == bool(b)
    return abs(float(a) - float(b)) < 1e-5


def _attrs(md):
    return deformers.attrs(md) or []


def test_set_attr_is_the_channel_box_value():
    """setAttr node.attr = the value typed in the INPUTS row; getAttr = the number the row shows."""
    for base in MAKE:
        ob, md = da._scene(base) if base in da.MAKE else (None, None)
        if base == "bend":
            da._clean()
            ob = da._cube()
            _bend(ob)
            md = ob.modifiers["bend1"]
        rows = list(_attrs(md))
        assert rows, base
        assert cmds.listAttr(md.name) == [a.key for a in rows], (base, cmds.listAttr(md.name))
        for a in rows:
            text = da.TYPED[a.kind]
            da._type_cb(ob, md, a, text)
            by_cb = a.get(md)
            shown = _shown(md, a)
            got = cmds.getAttr(f"{md.name}.{a.key}")
            assert _same(got, shown), (base, a.key, got, shown)
            lo, hi = deformers.hard_limits(md, a.key)
            reset = _number(a.kind, "0") if a.kind != "BOOL" else False
            cmds.setAttr(f"{md.name}.{a.key}", max(reset, lo) if lo is not None and a.kind != "BOOL" else reset)
            v = _number(a.kind, text)
            if (hi is not None and v > hi) or (lo is not None and v < lo):
                # past a hard limit (bend1 Low Bound 0.25): setAttr refuses it like Maya, the row clamps it
                try:
                    cmds.setAttr(f"{md.name}.{a.key}", v)
                except RuntimeError:
                    continue
                raise AssertionError((base, a.key, "no error past a hard limit"))
            cmds.setAttr(f"{md.name}.{a.key}", v)
            by_script = a.get(md)
            assert _same(by_script, by_cb), (base, a.key, by_script, by_cb)
        print(base, [a.key for a in rows])


def test_unknown_attribute_is_an_error():
    ob, md = da._scene("ffd")
    for run in (lambda: cmds.getAttr("ffd1.nothing"), lambda: cmds.setAttr("ffd1.nothing", 1.0),
                lambda: cmds.setKeyframe("ffd1.nothing"), lambda: cmds.setKeyframe("ffd1", at="nothing")):
        try:
            run()
        except ValueError as e:
            assert str(e) == "No attribute 'nothing' on ffd1", e
        else:
            raise AssertionError("no error")
    assert cmds.objExists("ffd1") and cmds.objExists("ffd1.envelope") and not cmds.objExists("ffd1.nothing")
    assert cmds.nodeType("ffd1") == "ffd" and cmds.getAttr("ffd1.envelope", type=True) == "double"


def test_two_object_lattice_is_one_value():
    for plug in ("ffd1.envelope", "ffd1.en"):
        cubes, _lat, _key = nk._scene()
        cmds.setAttr(plug, 0.4)
        assert [round(c.modifiers["ffd1"].strength, 6) for c in cubes] == [0.4, 0.4], plug
        assert abs(cmds.getAttr(plug) - 0.4) < 1e-6


def _key_by_cb(cubes):
    """Channel Box Key Selected on ffd1 Envelope: 0.7 at 1, 0.2 at 10."""
    for c in cubes:
        c.modifiers["ffd1"].strength = 0.7
    nk._ok(bpy.ops.allset.cb_key_selected())
    bpy.context.scene.frame_set(10)
    for c in cubes:
        c.modifiers["ffd1"].strength = 0.2
    nk._ok(bpy.ops.allset.cb_key_selected())


def _key_by_plug(_cubes):
    cmds.setAttr("ffd1.envelope", 0.7)
    assert cmds.setKeyframe("ffd1.envelope") == 1
    bpy.context.scene.frame_set(10)
    cmds.setAttr("ffd1.envelope", 0.2)
    assert cmds.setKeyframe("ffd1.envelope") == 1


def _key_by_at(_cubes):
    cmds.setAttr("ffd1.envelope", 0.7)
    assert cmds.setKeyframe("ffd1", at="envelope") == 1
    bpy.context.scene.frame_set(10)
    cmds.setAttr("ffd1.envelope", 0.2)
    assert cmds.setKeyframe("ffd1", attribute="envelope") == 1


def _key_by_time_value(_cubes):
    assert cmds.setKeyframe("ffd1.envelope", t=1, v=0.7) == 1
    assert cmds.setKeyframe("ffd1.envelope", time=10, value=0.2) == 1
    bpy.context.scene.frame_set(10)


def _key_whole_node(_cubes):
    cmds.setAttr("ffd1.envelope", 0.7)
    assert cmds.setKeyframe("ffd1") == 4               # every keyable attribute of ffd1: Envelope, Local Influence
    bpy.context.scene.frame_set(10)
    cmds.setAttr("ffd1.envelope", 0.2)
    assert cmds.setKeyframe("ffd1") == 4


KEYS = {"Channel Box Key Selected": _key_by_cb, "setKeyframe ffd1.envelope": _key_by_plug,
        "setKeyframe -at envelope ffd1": _key_by_at, "setKeyframe -t -v": _key_by_time_value,
        "setKeyframe ffd1": _key_whole_node}


def _keyed(entry):
    cubes, _lat, _key = nk._scene()
    entry(cubes)
    return cubes, nk._same_on_both(cubes, entry.__name__)


def test_script_keys_are_key_selected():
    """A key set by script on ffd1 Envelope is Key Selected's key on the INPUTS row: on both cubes, same values and
    tangents."""
    shapes = {name: _keyed(entry)[1] for name, entry in KEYS.items()}
    plain = shapes["Channel Box Key Selected"]
    assert [k[:2] for k in plain] == [(1.0, 0.7), (10.0, 0.2)], plain
    for name, got in shapes.items():
        assert got == plain, (name, got, plain)


def test_a_key_at_another_time():
    """setKeyframe -t 5 -v 0.1 keys 0.1 at 5 on both cubes; like a key at another time on Translate X, the attribute
    then takes its curve's value at the current time (one key: 0.1); the current time stays."""
    cubes, _lat, _key = nk._scene()
    cmds.setAttr("ffd1.envelope", 0.6)
    assert cmds.setKeyframe("ffd1.envelope", t=5, v=0.1) == 1
    got = nk._same_on_both(cubes, "-t 5 -v 0.1")
    assert [k[:2] for k in got] == [(5.0, 0.1)], got
    assert [round(c.modifiers["ffd1"].strength, 5) for c in cubes] == [0.1, 0.1]
    cmds.setKeyframe("ffd1.envelope", t=10, v=0.9)
    assert abs(cmds.getAttr("ffd1.envelope", time=10) - 0.9) < 1e-5
    assert bpy.context.scene.frame_current == 1
    cmds.setAttr("pCube1.tx", 0.6)
    cmds.setKeyframe("pCube1.tx", t=5, v=0.1)
    assert abs(cmds.getAttr("pCube1.tx") - 0.1) < 1e-5     # the same rule on an object channel


def test_keyframe_query_and_edit():
    cubes, _shape = _keyed(_key_by_cb)
    assert cmds.keyframe("ffd1.envelope", q=True, tc=True) == [1.0, 10.0]
    got = cmds.keyframe("ffd1.envelope", q=True, vc=True)
    assert [round(v, 5) for v in got] == [0.7, 0.2], got
    assert cmds.keyframe("ffd1", at="envelope", q=True, kc=True) == 2
    assert cmds.keyframe("ffd1.envelope", e=True, t=(10, 10), vc=0.5) == 1
    got = nk._same_on_both(cubes, "keyframe -e")
    assert [k[:2] for k in got] == [(1.0, 0.7), (10.0, 0.5)], got
    assert [round(c.modifiers["ffd1"].strength, 5) for c in cubes] == [0.5, 0.5]       # the value now (time 10)


def test_cut_key_is_channel_box_cut():
    cubes, _shape = _keyed(_key_by_cb)
    assert cmds.cutKey("ffd1.envelope", t=(10, 10)) == 1
    got = nk._same_on_both(cubes, "cutKey -t 10")
    assert [k[:2] for k in got] == [(1.0, 0.7)], got
    assert len([c for node in key_scope.clipboard_nodes() for c in node]) == 1     # one curve, like Cut Selected
    assert cmds.cutKey("ffd1.envelope", clear=True) == 0
    assert nk._curves(cubes) == [None, None], nk._curves(cubes)


def test_select_and_list_attr():
    cubes, _lat, _key = nk._scene()
    cmds.select("ffd1")
    assert cmds.ls(sl=True) == ["ffd1"], cmds.ls(sl=True)
    every = ["envelope", "localInfluenceS", "localInfluenceT", "localInfluenceU"]
    assert cmds.listAttr("ffd1") == every and cmds.listAttr(k=True) == every
    try:
        cmds.listAttr("pCube1")
    except RuntimeError:
        pass
    else:
        raise AssertionError("listAttr pCube1 should be refused")
