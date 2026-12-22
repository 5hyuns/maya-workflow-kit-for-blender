"""Freeze Transformations and Delete History treat an instance by one rule from every entry: the menu item and the
script commands makeIdentity -apply / delete -ch give the same result, with the Freeze / Delete History Unshare
Instances preference off (like Maya: the instance is not frozen, its shared mesh loses its history for every object
that shares it) and on (the instance first gets its own data)."""
import importlib

import bpy

import kit
import test_instance_unshare as iu

cmds = importlib.import_module(kit.MODULE + ".command_line.cmds_shim")


def _instance():
    iu._clear()
    src = iu._mesh("pCube1")
    src.modifiers.new("solid", 'SOLIDIFY')
    inst = iu._instance_of(src)
    inst.location.x = 3.0
    bpy.context.view_layer.update()
    iu._pick(inst)
    return src, inst


def _result(src, inst):
    bpy.context.view_layer.update()
    return (tuple(round(v, 4) for v in inst.location), inst.data is src.data, len(src.data.vertices),
            len(inst.data.vertices), [m.type for m in src.modifiers], [m.type for m in inst.modifiers],
            tuple(round(v, 4) for v in inst.matrix_world.translation))


FREEZE = {
    "Modify > Freeze Transformations": lambda: bpy.ops.allset.menu_item(item="Modify/Freeze Transformations"),
    "script makeIdentity -apply": lambda: cmds.makeIdentity("pCube2", apply=True),
}
DELETE_HISTORY = {
    "Edit > Delete by Type > History": lambda: bpy.ops.allset.menu_item(item="Edit/Delete by Type/History"),
    "script delete -ch": lambda: cmds.delete("pCube2", ch=True),
}


def _check(entries):
    out = {}
    for unshare in (False, True):
        seen = {}
        for name, entry in entries.items():
            src, inst = _instance()
            assert inst.name == "pCube2", inst.name
            if unshare:
                with iu._Unshare():
                    entry()
            else:
                entry()
            seen[name] = _result(src, inst)
        values = list(seen.values())
        assert all(v == values[0] for v in values), (unshare, seen)
        out[unshare] = values[0]
    return out


def test_freeze_treats_an_instance_alike_from_every_entry():
    out = _check(FREEZE)
    assert out[False][0] == (3.0, 0.0, 0.0) and out[False][1], out      # not frozen, still shared
    assert out[True][0] == (0.0, 0.0, 0.0) and not out[True][1], out    # its own data, frozen


def test_delete_history_treats_an_instance_alike_from_every_entry():
    out = _check(DELETE_HISTORY)
    assert out[False][1] and not out[False][4], out                     # shared, baked for both
    assert not out[True][1] and out[True][4] == ['SOLIDIFY'], out       # the original keeps its history
