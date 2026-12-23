"""History nodes in the selection, like Maya (pCube1 at x -2 and pCube2 at x 2 made with polyCube, one ffd1 around
both, pCube1 selected):
- select -add ffd1 puts ffd1 after pCube1 (ls -sl: pCube1, ffd1); the Channel Box keeps pCube1 on top and shows ffd1
  open under its INPUTS, the same lines as a click on ffd1's name there (which puts ffd1 first).
- A click on the name of the node already picked does nothing (it stays open and picked); a click on another history
  node's name (polyCube1) closes ffd1, opens polyCube1 and makes the selection polyCube1, pCube1: one history node
  at a time. The INPUTS line itself is a label.
- A click on empty space in the view replaces the selection: after select ffd1, or with ffd1 added by its INPUTS
  name, nothing is selected and the Channel Box is empty. A marquee and Deselect All the same way.
- With polyCube1 added by its INPUTS name, S, Key > Set Key and Key All Keyable key pCube1's channels (the kit does
  not key creation node attributes yet)."""

from importlib import import_module
from types import SimpleNamespace

import bpy

import kit
import test_owner_routes as ro

cb = import_module(kit.MODULE + ".ui.channel_box")
cb_inputs = import_module(kit.MODULE + ".ui.cb_inputs")
cb_nodes = import_module(kit.MODULE + ".ui.cb_nodes")
cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
compat = import_module(kit.MODULE + ".compat")
marquee = import_module(kit.MODULE + ".operators.marquee")
sp = import_module(kit.MODULE + ".operators.select_priority")

FFD = "mod:ffd1"
POLY = "node:polyCube1"


def _win():
    win = bpy.context.window_manager.windows[0]
    return bpy.context.temp_override(window=win, screen=win.screen)


def _poly_cube(x):
    name = cmds.polyCube()[0]
    cmds.move(x, 0, 0, name)
    return bpy.data.objects[name]


def _scene():
    ro._clean()
    cb.reset_open()
    cubes = [_poly_cube(-2), _poly_cube(2)]
    ro._pick(*cubes)
    got = cmds.lattice(cubes[0].name, cubes[1].name, divisions=(2, 5, 2), objectCentered=True)
    assert got[0] == "ffd1", got
    ro._pick(cubes[0])
    cb.set_selected_channels([])
    cb_inputs.rebuild_rows(bpy.context)
    return cubes


def _header(node):
    ro._ok(bpy.ops.allset.cb_node_toggle(node=node))


def _shown(ob):
    """(lead name, node block, open nodes of the INPUTS, the Channel Box's text rows)."""
    cb_inputs.rebuild_rows(bpy.context)
    ld = cb.lead(bpy.context)
    rows = [(r.kind, r.name) for r in bpy.context.scene.allset_cb.rows]
    return (ld.name, cb_inputs.node_block(ld), [n for n in (FFD, POLY) if cb_inputs.is_open(ob, n)], rows,
            cb.history_keys(ob))


def test_select_add_ffd1_is_after_the_object_and_open_in_the_inputs():
    with _win():
        got = {}
        for name, entry in {"select -add ffd1": lambda: cmds.select("ffd1", add=True),
                            "INPUTS header click": lambda: _header(FFD)}.items():
            cubes = _scene()
            entry()
            got[name] = (cmds.ls(sl=True), _shown(cubes[0]))
        assert got["select -add ffd1"][0] == ["pCube1", "ffd1"], got["select -add ffd1"][0]
        assert got["INPUTS header click"][0] == ["ffd1", "pCube1"], got["INPUTS header click"][0]
        shown = got["select -add ffd1"][1]
        assert shown[:3] == ("pCube1", None, [FFD]), shown[:3]
        assert ("INPUT", "maya:envelope") in shown[3], shown[3]
        assert got["INPUTS header click"][1] == shown, (got["INPUTS header click"][1], shown)


def test_header_click_again_and_on_another_history_node():
    with _win():
        cubes = _scene()
        _header(FFD)
        first = (cmds.ls(sl=True), _shown(cubes[0]))
        for _n in range(2):
            _header(FFD)                                 # the open node's name again: nothing changes
            assert (cmds.ls(sl=True), _shown(cubes[0])) == first, (cmds.ls(sl=True), _shown(cubes[0]), first)
        _header(POLY)                                    # polyCube1: ffd1 closes and leaves the selection
        assert cmds.ls(sl=True) == ["polyCube1", "pCube1"], cmds.ls(sl=True)
        shown = _shown(cubes[0])
        assert shown[0] == "pCube1" and shown[2] == [POLY], shown
        assert ("INPUT", "maya:envelope") not in shown[3], shown[3]
        assert "ph:width" in shown[4], shown[4]
        _header(POLY)
        assert cmds.ls(sl=True) == ["polyCube1", "pCube1"] and _shown(cubes[0]) == shown
        _header(FFD)                                     # and back: one history node at a time
        assert cmds.ls(sl=True) == ["ffd1", "pCube1"], cmds.ls(sl=True)
        assert _shown(cubes[0])[2] == [FFD]


def test_other_inputs_nodes_still_show_and_hide():
    """A node the kit can't put in the selection (a Blender modifier without Maya attribute rows) is shown and hidden
    by clicks on its name, and stays out of the selection."""
    with _win():
        cubes = _scene()
        md = cubes[0].modifiers.new("smoothKit1", 'SMOOTH')
        node = cb_inputs.mod_node(md)
        _header(node)
        assert cb_inputs.is_open(cubes[0], node) and cmds.ls(sl=True) == ["pCube1"], cmds.ls(sl=True)
        _header(node)
        assert not cb_inputs.is_open(cubes[0], node) and cmds.ls(sl=True) == ["pCube1"]


def _empty_click():
    """A plain click on empty space in the 3D View: the kit's click item, then Blender's click (which deselects every
    object there)."""
    with ro._view3d():
        region = bpy.context.region
        event = SimpleNamespace(mouse_region_x=region.width - 2, mouse_region_y=region.height - 2, shift=False,
                                ctrl=False, alt=False, value='CLICK')
        res = sp.ALLSET_OT_select_priority._invoke(SimpleNamespace(), bpy.context, event)
        assert res == {'PASS_THROUGH'}, res
        bpy.ops.object.select_all(action='DESELECT')


def _marquee():
    with ro._view3d():
        event = SimpleNamespace(shift=False, ctrl=False)
        marquee.drop_hidden_selection(bpy.context, event)
        bpy.ops.object.select_all(action='DESELECT')


def _deselect_all():
    bpy.ops.allset.select_all(action='DESELECT')         # (cancelled when no object was selected: select ffd1)


EMPTY = {"click on empty space": _empty_click, "marquee over nothing": _marquee, "Deselect All": _deselect_all}


def test_a_click_on_empty_space_selects_nothing():
    with _win():
        for how, pick in {"select ffd1": lambda: cmds.select("ffd1"),
                          "INPUTS header click": lambda: _header(FFD),
                          "select -add ffd1": lambda: cmds.select("ffd1", add=True)}.items():
            for name, entry in EMPTY.items():
                _scene()
                pick()
                assert cmds.ls(sl=True), (how, name)
                entry()
                assert cmds.ls(sl=True) == [], (how, name, cmds.ls(sl=True))
                assert cb_nodes.lead_deformer(bpy.context) is None, (how, name)
                assert cb._nothing_selected(bpy.context), (how, name)


def test_a_click_on_the_object_drops_the_node():
    """A plain click on pCube1 itself replaces the selection with pCube1: ffd1 leaves it and closes."""
    with _win():
        cubes = _scene()
        _header(FFD)
        with ro._view3d():
            event = SimpleNamespace(mouse_region_x=2, mouse_region_y=2, shift=False, ctrl=False, alt=False,
                                    value='CLICK')
            sp.ALLSET_OT_select_priority._invoke(SimpleNamespace(), bpy.context, event)
        ro._pick(cubes[0])                               # Blender's click picks pCube1 again
        assert cmds.ls(sl=True) == ["pCube1"], cmds.ls(sl=True)
        assert _shown(cubes[0])[2] == [], _shown(cubes[0])


def _curves(ob):
    fcs = compat.id_fcurve_collection(ob)
    return [] if fcs is None else sorted((fc.data_path, fc.array_index) for fc in fcs)


KEYS = {
    "S": lambda: ro._key("Object Mode", 'S')(None),
    "Key > Set Key": lambda: ro._menu("Key/Set Key")(None),
    "Channel Box Key All Keyable": lambda: ro._ok(bpy.ops.allset.cb_key_all()),
}


def test_keys_with_the_creation_node_added_by_its_inputs_name():
    with _win():
        got = {}
        for name, entry in KEYS.items():
            cubes = _scene()
            _header(POLY)
            assert cmds.ls(sl=True) == ["polyCube1", "pCube1"], (name, cmds.ls(sl=True))
            entry()
            got[name] = (_curves(cubes[0]), _curves(cubes[1]))
        want = got["S"]
        paths = {p for p, _i in want[0]}
        assert {"location", "rotation_euler", "scale"} <= paths and len(want[0]) == 10, want[0]
        assert want[1] == [], want[1]
        for name, curves in got.items():
            assert curves == want, (name, curves, want)
