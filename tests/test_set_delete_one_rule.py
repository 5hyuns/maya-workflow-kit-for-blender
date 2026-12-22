"""Deleting a set, like Maya: a click on a set row in the Outliner picks the set node itself (not its members); the
Outliner Delete key, Edit > Delete and the Delete key then delete only the set, its members stay; the script command
delete on the set's name does the same. Deleting all the members (picked by select set1) with Edit > Delete also
deletes the set they leave empty."""

from importlib import import_module

import bpy

import kit
import test_set_members_one_rule as sm

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
sets = import_module(kit.MODULE + ".operators.sets")
tree = import_module(kit.MODULE + ".ui.outliner_tree")
tree_edit = import_module(kit.MODULE + ".ui.outliner_tree_edit")


def _scene():
    """pCube1, pCube2 in set1 (pCube3, pCube4 outside), nothing picked."""
    obs = sm._cubes()
    sets.create("set1", obs[:2])
    for ob in obs:
        ob.select_set(False)
    bpy.context.view_layer.objects.active = None
    return obs


def _click_set_row():
    rows = tree.tail_rows(bpy.context.scene, tree.default_options())
    index = next(i for i, r in enumerate(rows) if r.kind == 'SET' and r.ob == "set1")
    tree.select_row(bpy.context, rows, index, 'REPLACE')


def _delete_key(_):
    km = kit.maya_kc().keymaps["Object Mode"]
    k = next(k for k in km.keymap_items if k.active and k.type == 'DEL' and not (k.ctrl or k.shift or k.alt))
    assert k.idname == "allset.delete", k.idname
    assert bpy.ops.allset.delete() == {'FINISHED'}


ENTRIES = {
    "Outliner Delete key": lambda _: tree_edit.delete_selected(bpy.context),
    "Edit > Delete": lambda _: bpy.ops.allset.menu_item(item="Edit/Delete"),
    "Delete key": _delete_key,
}


def _state():
    return (sets.get("set1") is not None, tuple(sorted(o.name for o in bpy.data.objects)))


def test_set_row_click_picks_the_set():
    _scene()
    _click_set_row()
    assert [c.name for c in sets.picked(bpy.context)] == ["set1"]
    assert not bpy.context.selected_objects


def test_deleting_a_picked_set_keeps_its_members():
    seen = {}
    for name, entry in ENTRIES.items():
        _scene()
        _click_set_row()
        entry(None)
        seen[name] = _state()
    _scene()
    cmds.delete("set1")
    seen["script delete set1"] = _state()
    want = (False, ("pCube1", "pCube2", "pCube3", "pCube4"))
    assert set(seen.values()) == {want}, seen


def test_deleting_every_member_deletes_the_set():
    _scene()
    cmds.select("set1")
    assert {o.name for o in bpy.context.selected_objects} == {"pCube1", "pCube2"}
    bpy.ops.allset.menu_item(item="Edit/Delete")
    assert _state() == (False, ("pCube3", "pCube4")), _state()
    # a set that keeps a member stays
    obs = _scene()
    sm.dag.set_picked(bpy.context, [obs[0]])
    bpy.ops.allset.menu_item(item="Edit/Delete")
    assert _state() == (True, ("pCube2", "pCube3", "pCube4")), _state()
