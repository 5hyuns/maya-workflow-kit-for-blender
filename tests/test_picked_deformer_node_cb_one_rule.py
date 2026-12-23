"""A deformer node picked by name is the selection, like Maya: with pCube1 selected, select ffd1 selects ffd1 only, and
the Channel Box shows ffd1 where an object's name goes, its attribute rows (Envelope, Local Influence S / T / U),
then INPUTS with the creation nodes of the objects it deforms (polyCube1, polyCube2), no SHAPES. bend1, shrinkWrap1
and softMod1 the same way.
Typing, Key Selected, Key All Keyable, S and the script command setKeyframe on that block act on the node (the
INPUTS row of the node: one value and one curve on both cubes). A click on an object replaces the selection and drops
the node; a click on ffd1's name in the INPUTS adds ffd1 to the front of the selection (select -addFirst ffd1) and
the Channel Box keeps showing pCube1."""

import types
from importlib import import_module

import bpy

import kit
import test_deformer_attrs_one_rule as da
import test_owner_routes as ro

cb = import_module(kit.MODULE + ".ui.channel_box")
cb_inputs = import_module(kit.MODULE + ".ui.cb_inputs")
cb_nodes = import_module(kit.MODULE + ".ui.cb_nodes")
cb_panel = import_module(kit.MODULE + ".ui.cb_panel")
cb_pane = import_module(kit.MODULE + ".ui.cb_pane")
cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
compat = import_module(kit.MODULE + ".compat")

PATH = 'modifiers["ffd1"].strength'


def _win():
    win = bpy.context.window_manager.windows[0]
    return bpy.context.temp_override(window=win, screen=win.screen)


def _poly_cube(x):
    name = cmds.polyCube()[0]
    cmds.move(x, 0, 0, name)
    return bpy.data.objects[name]


def _scene():
    """pCube1 (x -2) and pCube2 (x 2), both made with polyCube, one ffd1 around both, only pCube1 picked, time 1."""
    ro._clean()
    cubes = [_poly_cube(-2), _poly_cube(2)]
    ro._pick(*cubes)
    got = cmds.lattice(cubes[0].name, cubes[1].name, divisions=(2, 5, 2), objectCentered=True)
    assert got[0] == "ffd1", got
    ro._pick(cubes[0])
    cb.set_selected_channels([])
    return cubes


def _picked_ffd1():
    cubes = _scene()
    cmds.select("ffd1")
    return cubes


def _lines(ob, block):
    """The lines the Channel Box draws for the node block (its counting pass: no layout)."""
    lines = cb_pane.Lines(None)
    cb_panel._draw_node_lines(lines, bpy.context, ob, block)
    return lines.n


def test_select_ffd1_is_the_selection_and_the_channel_box():
    with _win():
        cubes = _picked_ffd1()
        assert cmds.ls(sl=True) == ["ffd1"], cmds.ls(sl=True)
        ld = cb.lead(bpy.context)
        assert ld == cubes[0], ld
        block = cb_inputs.node_block(ld)
        assert block is not None and block["name"] == "ffd1", block
        assert [label for _p, label in block["rows"]] == ["Envelope", "Local Influence S", "Local Influence T",
                                                          "Local Influence U"], block["rows"]
        assert [n for _o, n in block["inputs"]] == ["polyCube1", "polyCube2"], block["inputs"]
        assert _lines(ld, block) == 7, _lines(ld, block)             # 4 rows, INPUTS, polyCube1, polyCube2
        md = cubes[0].modifiers["ffd1"]
        nth = cb_inputs._nth_of_type(ld, md)
        assert cb_inputs.wanted_rows(ld) == [("INPUT", "maya:" + a, md.type, nth) for a in (
            "envelope", "localInfluenceS", "localInfluenceT", "localInfluenceU")], cb_inputs.wanted_rows(ld)
        assert cb.targets(bpy.context) == [cubes[0]] and cb.target_count(bpy.context) == 1
        # the object left active is not what the node stands for when the node does not deform it
        ro._pick(cubes[1])
        cmds.select("ffd1", r=True)
        assert cmds.ls(sl=True) == ["ffd1"]
        assert cb.lead(bpy.context) == cubes[1] and cb_inputs.node_block(cubes[1])["name"] == "ffd1"


def test_other_deformer_nodes_the_same_way():
    with _win():
        for base, name in (("bend", "bend1"), ("shrinkWrap", "shrinkWrap1"), ("softMod", "softMod1")):
            ro._clean()
            ob = _poly_cube(0)
            make = dict(da.MAKE, bend=lambda o: (da._pick(o), cmds.nonLinear(o.name, type="bend")))[base]
            make(ob)
            ro._pick(ob)
            cmds.select(name)
            assert cmds.ls(sl=True) == [name], (base, cmds.ls(sl=True))
            ld = cb.lead(bpy.context)
            block = cb_inputs.node_block(ld)
            assert block is not None and block["name"] == name, (base, block)
            md = block["modifier"]
            assert [p for p, _l in block["rows"]] == cb_inputs._modifier_props(md), base
            assert len(block["rows"]) == len(cb_inputs.node_attrs(md)) >= 1, base
            assert [n for _o, n in block["inputs"]] == ["polyCube1"], (base, block["inputs"])


def _curves(cubes):
    out = []
    for ob in cubes:
        fcs = compat.id_fcurve_collection(ob)
        out.append([] if fcs is None else sorted((fc.data_path, fc.array_index, len(fc.keyframe_points))
                                                 for fc in fcs))
    return out


def _env_row():
    row = next(r for r in bpy.context.scene.allset_cb.rows if r.kind == "INPUT" and r.name == "maya:envelope")
    return row


KEYS = {
    "script setKeyframe": lambda: cmds.setKeyframe(),
    "S": lambda: ro._key("Object Mode", 'S')(None),
    "Key > Set Key": lambda: ro._menu("Key/Set Key")(None),
    "Channel Box Key All Keyable": lambda: ro._ok(bpy.ops.allset.cb_key_all()),
    "Channel Box Key Selected": lambda: (cb.set_selected_channels([cb.row_key(_env_row())]),
                                         ro._ok(bpy.ops.allset.cb_key_selected())),
}


def test_keys_on_the_node_block_key_the_node():
    """setKeyframe with ffd1 selected keys ffd1's keyable attributes only (Envelope, Local Influence S / T / U; the
    curves on the cubes: Envelope): S, Key > Set Key, Key All Keyable and Key Selected on the block give the same curve,
    one on both cubes, no transform keys."""
    with _win():
        got = {}
        for name, entry in KEYS.items():
            cubes = _picked_ffd1()
            cb_inputs.rebuild_rows(bpy.context)
            entry()
            got[name] = _curves(cubes)
        want = [[(PATH, 0, 1)], [(PATH, 0, 1)]]
        for name, curves in got.items():
            assert curves == want, (name, curves)


def test_typing_on_the_node_block_is_the_node_value():
    with _win():
        cubes = _picked_ffd1()
        cb_inputs.rebuild_rows(bpy.context)
        assert cb.apply_row_entry(_env_row(), "0.4") >= 1
        typed = [round(c.modifiers["ffd1"].strength, 6) for c in cubes]
        cubes = _picked_ffd1()
        cmds.setAttr("ffd1.envelope", 0.4)
        assert typed == [round(c.modifiers["ffd1"].strength, 6) for c in cubes] == [0.4, 0.4], typed


def test_a_click_on_an_object_drops_the_node():
    with _win():
        cubes = _picked_ffd1()
        ro._pick(cubes[1])                       # the viewport / Outliner pick rule (dag.set_picked)
        assert cmds.ls(sl=True) == ["pCube2"], cmds.ls(sl=True)
        assert cb_nodes.lead_deformer(bpy.context) is None and cb.lead(bpy.context) == cubes[1]
        assert cb_inputs.node_block(cubes[1]) is None


def _header_click(cubes):
    md = cubes[0].modifiers["ffd1"]
    ro._ok(bpy.ops.allset.cb_node_toggle(node=cb_inputs.mod_node(md)))


def test_inputs_header_click_adds_the_node_first():
    """Maya: a click on ffd1 under pCube1's INPUTS = select -addFirst ffd1; the Channel Box keeps pCube1."""
    with _win():
        got = {}
        for name, entry in {"INPUTS header click": _header_click,
                            "select -addFirst ffd1": lambda _c: cmds.select("ffd1", addFirst=True)}.items():
            cubes = _scene()
            entry(cubes)
            ld = cb.lead(bpy.context)
            got[name] = (cmds.ls(sl=True), ld.name, cb_inputs.node_block(ld))
        for name, value in got.items():
            assert value == (["ffd1", "pCube1"], "pCube1", None), (name, value)


def test_select_flags_on_a_picked_node():
    with _win():
        cubes = _picked_ffd1()
        cmds.select(cubes[1].name, add=True)                # -add an object: ffd1 stays picked
        assert cmds.ls(sl=True) == ["pCube2", "ffd1"], cmds.ls(sl=True)
        assert cb.lead(bpy.context) == cubes[1] and cb_inputs.node_block(cubes[1]) is None
        cmds.select("ffd1", deselect=True)
        assert cmds.ls(sl=True) == ["pCube2"], cmds.ls(sl=True)
        cmds.select("ffd1", toggle=True)
        assert cmds.ls(sl=True) == ["pCube2", "ffd1"], cmds.ls(sl=True)
        cmds.select(clear=True)
        assert cmds.ls(sl=True) == [], cmds.ls(sl=True)


ADDED_KEYS = {
    "script setKeyframe": lambda: cmds.setKeyframe(),
    "S": lambda: ro._key("Object Mode", 'S')(None),
    "Key > Set Key": lambda: ro._menu("Key/Set Key")(None),
    "Channel Box Key All Keyable": lambda: ro._ok(bpy.ops.allset.cb_key_all()),
}


def test_keys_with_the_node_added_by_its_inputs_name():
    """Maya: ffd1 clicked open in pCube1's INPUTS (selection ffd1, pCube1), no channel picked: Key All Keyable, S and
    Key > Set Key key pCube1's channels and ffd1's keyable attributes; Key Selected with ffd1 Envelope picked keys
    only Envelope."""
    with _win():
        got = {}
        for name, entry in ADDED_KEYS.items():
            cubes = _scene()
            _header_click(cubes)
            assert cmds.ls(sl=True) == ["ffd1", "pCube1"], (name, cmds.ls(sl=True))
            entry()
            got[name] = _curves(cubes)
        plain = got["Channel Box Key All Keyable"]
        paths = {p for p, _i, _n in plain[0]}
        assert PATH in paths and "location" in paths and "rotation_euler" in paths, plain[0]
        assert plain[1] == [(PATH, 0, 1)], plain[1]
        for name, curves in got.items():
            assert curves == plain, (name, curves, plain)
        cubes = _scene()
        _header_click(cubes)
        cb_inputs.rebuild_rows(bpy.context)
        cb.set_selected_channels([cb.row_key(_env_row())])
        ro._ok(bpy.ops.allset.cb_key_selected())
        assert _curves(cubes) == [[(PATH, 0, 1)], [(PATH, 0, 1)]], _curves(cubes)
