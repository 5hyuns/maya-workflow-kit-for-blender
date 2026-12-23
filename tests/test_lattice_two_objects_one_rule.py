"""One lattice on two objects is one ffd node, like Maya: Deform > Lattice (menu item, option box, the script command
lattice) with pCube1 and pCube2 selected makes one ffd1 with one ffd1Lattice / ffd1Base, its box around both objects.
The lattice's Channel Box INPUTS, its Attribute Editor tabs and its node list show ffd1 once; listHistory of either
cube lists ffd1; a value typed for ffd1 (Channel Box or Attribute Editor, on either cube or on the lattice) is ffd1's
one value on both cubes; deleting ffd1 on the lattice's Attribute Editor tab takes it off both."""

import types
from importlib import import_module

import bpy
from mathutils import Vector

import kit

ae_nodes = import_module(kit.MODULE + ".ui.ae_nodes")
ae_rows = import_module(kit.MODULE + ".ui.ae_rows")
cb = import_module(kit.MODULE + ".ui.channel_box")
cb_inputs = import_module(kit.MODULE + ".ui.cb_inputs")
cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
dag = import_module(kit.MODULE + ".operators.dag")
ow = import_module(kit.MODULE + ".operators.option_windows")
units = import_module(kit.MODULE + ".operators.units")


def _fresh():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for coll in (bpy.data.meshes, bpy.data.lattices):
        for d in list(coll):
            coll.remove(d)
    wm = bpy.context.window_manager
    wm.allset_ae_tab, wm.allset_ae_kind = "", ""
    bpy.context.view_layer.update()


def _pick(*obs):
    dag.set_picked(bpy.context, list(obs))
    bpy.context.view_layer.objects.active = obs[-1]
    bpy.context.view_layer.update()


def _cubes():
    _fresh()
    out = []
    for name, x in (("pCube1", 0.0), ("pCube2", 3.0)):
        bpy.ops.mesh.primitive_cube_add(size=2.0, location=(x, 0.5, 0.0))
        ob = bpy.context.active_object
        ob.name = name
        out.append(ob)
    _pick(*out)
    return out


def _menu():
    assert bpy.ops.allset.menu_item(item="Deform/Lattice") == {'FINISHED'}


def _option_box():
    res = ow.run(ow.find_path("Deform/Lattice"), bpy.context, {"divisions": (2, 5, 2), "center": True})
    assert not isinstance(res, str) and res & {'FINISHED'}, res


def _script():
    got = cmds.lattice("pCube1", "pCube2", divisions=(2, 5, 2), objectCentered=True)
    assert got == ["ffd1", "ffd1Lattice", "ffd1Base"], got


ENTRIES = {"Deform > Lattice": _menu, "Deform > Lattice option box": _option_box, "script lattice": _script}


def _final(ob):
    bpy.context.view_layer.update()
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return [ob.matrix_world @ v.co for v in ev.data.vertices]


def _made(entry):
    cubes = _cubes()
    ENTRIES[entry]()
    bpy.context.view_layer.update()
    return cubes, bpy.data.objects["ffd1Lattice"]


def test_one_ffd_node_around_both():
    finals = {}
    for entry in ENTRIES:
        cubes, lat = _made(entry)
        lattices = sorted(o.name for o in bpy.data.objects if o.type == 'LATTICE')
        assert lattices == ["ffd1Lattice"], (entry, lattices)
        for ob in cubes:
            ffd = [m.name for m in ob.modifiers if m.type == 'LATTICE']
            assert ffd == ["ffd1"] and ob.modifiers["ffd1"].object == lat, (entry, ob.name, ffd)
        # the box encloses both cubes: x -1..4, y -0.5..1.5, z -1..1
        mw = lat.matrix_world
        lo, hi = mw @ Vector((-0.5, -0.5, -0.5)), mw @ Vector((0.5, 0.5, 0.5))
        assert (lo - Vector((-1.0, -0.5, -1.0))).length < 1e-4 and (hi - Vector((4.0, 1.5, 1.0))).length < 1e-4, \
            (entry, tuple(lo), tuple(hi))
        assert (lat.data.points_u, lat.data.points_w, lat.data.points_v) == (2, 5, 2), entry
        # a lattice point moved moves both cubes, the same for every entry
        lat.data.points[-1].co_deform += Vector((0.2, 0.1, 0.3))
        finals[entry] = [p for ob in cubes for p in _final(ob)]
        rest = [ob.matrix_world @ v.co for ob in cubes for v in ob.data.vertices]
        assert any((a - b).length > 1e-3 for a, b in zip(finals[entry][:8], rest[:8])), entry
        assert any((a - b).length > 1e-3 for a, b in zip(finals[entry][8:], rest[8:])), entry
    first = next(iter(finals.values()))
    for entry, got in finals.items():
        worst = max((a - b).length for a, b in zip(got, first))
        assert worst < 1e-5, (entry, worst)


def _node_names(ob):
    return [ae_nodes.modifier_node(md.id_data, md)[0] for md in cb_inputs.shown_inputs(ob)]


def test_ffd1_is_listed_once():
    for entry in ENTRIES:
        cubes, lat = _made(entry)
        assert _node_names(lat) == ["ffd1"], (entry, _node_names(lat))
        tabs = [label for _k, label, _t in ae_nodes.tabs(lat)]
        assert tabs.count("ffd1") == 1, (entry, tabs)
        inputs = [r for r in cb_inputs.wanted_rows(lat) if r[0] == "INPUT"]
        assert len({r[3] for r in inputs}) <= 1, (entry, inputs)
        for ob in cubes:
            assert _node_names(ob) == ["ffd1"], (entry, ob.name, _node_names(ob))
            got = cmds.listHistory(ob.name)
            assert got.count("ffd1") == 1, (entry, ob.name, got)


def _strengths(cubes):
    return [round(ob.modifiers["ffd1"].strength, 6) for ob in cubes]


def _cb_type(ob, md, text):
    _pick(ob)
    row = types.SimpleNamespace(kind="INPUT", name="maya:envelope", mod_type=md.type,
                                nth=cb_inputs._nth_of_type(ob, md))
    assert cb.apply_row_entry(row, text) == 1


def _ae_type(ob, text):
    _pick(ob)
    tab = next(k for k, label, _t in ae_nodes.tabs(ob) if label == "ffd1")
    wm = bpy.context.window_manager
    wm.allset_ae_tab, wm.allset_ae_kind = tab, tab.split(":", 1)[0]
    assert ae_nodes.current_tab(bpy.context, ob) == tab, tab
    setattr(ob, ae_rows.INPUT_TEXT.format(0), text)


def test_an_ffd1_value_is_one_value_on_both():
    ways = {
        "Channel Box on pCube1": lambda cubes, lat: _cb_type(cubes[0], cubes[0].modifiers["ffd1"], "0.5"),
        "Channel Box on pCube2": lambda cubes, lat: _cb_type(cubes[1], cubes[1].modifiers["ffd1"], "0.5"),
        "Channel Box on ffd1Lattice": lambda cubes, lat: _cb_type(lat, cb_inputs.shown_inputs(lat)[0], "0.5"),
        "Attribute Editor on pCube2": lambda cubes, lat: _ae_type(cubes[1], "0.5"),
        "Attribute Editor on ffd1Lattice": lambda cubes, lat: _ae_type(lat, "0.5"),
    }
    for name, way in ways.items():
        cubes, lat = _made("Deform > Lattice")
        way(cubes, lat)
        assert _strengths(cubes) == [0.5, 0.5], (name, _strengths(cubes))


def _ae_delete(owner):
    ob = bpy.data.objects[owner]
    _pick(ob)
    key = next(k for k, label, _t in ae_nodes.tabs(ob) if label == "ffd1")
    wm = bpy.context.window_manager
    wm.allset_ae_tab, wm.allset_ae_kind = key, key.split(":", 1)[0]
    md = ae_nodes.tab_target(ob, key)
    modifier = md.name if md.id_data == ob else key          # what the tab's Delete button passes
    assert bpy.ops.allset.ae_modifier(modifier=modifier, action='REMOVE') == {'FINISHED'}


def test_deleting_ffd1_takes_it_off_both():
    """The lattice's ffd1 tab deletes the node; a cube's own ffd1 tab takes the cube out of it, the lattice stays for
    the other cube."""
    cubes, lat = _made("Deform > Lattice")
    _ae_delete("ffd1Lattice")
    for c in cubes:
        assert "ffd1" not in c.modifiers and "ffd1Base" not in c.modifiers, (c.name, [m.name for m in c.modifiers])
    assert "ffd1Lattice" not in bpy.data.objects
    cubes, lat = _made("Deform > Lattice")
    _ae_delete("pCube2")
    assert "ffd1" not in cubes[1].modifiers and "ffd1" in cubes[0].modifiers
    assert _node_names(lat) == ["ffd1"], _node_names(lat)
