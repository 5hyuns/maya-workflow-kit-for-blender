"""Deleting a set, like Maya: a click on a set row in the Outliner picks the set node itself (not its members); the
Outliner Delete key, Edit > Delete and the Delete key then delete only the set, its members stay; the script command
delete on the set's name does the same. Deleting all the members (picked by select set1) with Edit > Delete also
deletes the set they leave empty."""

import os
import tempfile
from importlib import import_module

import bpy

import kit
import test_set_members_one_rule as sm

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
sets = import_module(kit.MODULE + ".operators.sets")
tree = import_module(kit.MODULE + ".ui.outliner_tree")
tree_edit = import_module(kit.MODULE + ".ui.outliner_tree_edit")


# Known limits, held as the kit has them.
OPEN = {
    "objects or joints and a set picked, then Delete": "the objects or joints are deleted, the picked set stays",
}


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


def _click_row(label, mode='REPLACE'):
    opts = tree.default_options()
    rows = tree.build(bpy.context.scene, bpy.context.view_layer, opts) + tree.tail_rows(bpy.context.scene, opts)
    index = next(i for i, r in enumerate(rows) if r.kind in ('OBJECT', 'SET') and r.label == label)
    tree.select_row(bpy.context, rows, index, mode)
    bpy.ops.ed.undo_push(message="Select")


def _delete_now():
    """The Delete key in the window's first 3D View; the operator does not run with nothing picked."""
    with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
        if bpy.ops.allset.delete.poll():
            bpy.ops.allset.delete()


def _left():
    return (tuple(sorted(o.name for o in bpy.data.objects)), tuple(sorted(c.name for c in sets.all_sets())))


def test_objects_and_a_set_picked_together_delete_the_objects_only():
    """``OPEN``, as released: pCube3 and set1 (pCube1, pCube2) are picked; pCube3 goes, set1 stays."""
    seen = {}
    for name, entry in ENTRIES.items():
        _scene()
        _click_row("pCube3")
        _click_row("set1", 'TOGGLE')
        assert [c.name for c in sets.picked(bpy.context)] == ["set1"], name
        entry(None)
        seen[name] = _left()
    assert set(seen.values()) == {(("pCube1", "pCube2", "pCube4"), ("set1",))}, seen


def test_joints_and_a_set_picked_together_delete_the_joints_only():
    """``OPEN``, as released: the joint goes and the picked set stays."""
    arm = sm._joints()
    sets.create("set1", joints={arm: ["joint1"]})
    sets.repick(bpy.context, [sets.get("set1")])
    assert [c.name for c in sets.picked(bpy.context)] == ["set1"]
    assert bpy.ops.allset.delete() == {'FINISHED'}
    assert [b.name for b in arm.data.bones] == ["joint1"] and sets.get("set1") is not None
    bpy.ops.object.mode_set(mode='OBJECT')


# --- the picks the kit keeps by name (hidden objects, nodes beside the selection) end with the file -----------------

def test_a_hidden_pick_does_not_outlive_the_file():
    """pCube3 and the hidden pCube4 picked (their Outliner rows), then another file with the same names where pCube3 is
    selected: Delete there takes pCube3 alone."""
    obs = _scene()
    obs[3].hide_viewport = True
    obs[2].select_set(True)
    bpy.context.view_layer.objects.active = obs[2]
    path = os.path.join(tempfile.mkdtemp(), "same.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
    _click_row("pCube3")
    _click_row("pCube4", 'TOGGLE')
    assert [o.name for o in sm.dag.hidden_picks(bpy.context)] == ["pCube4"]
    bpy.ops.wm.open_mainfile(filepath=path)
    assert [o.name for o in bpy.context.view_layer.objects.selected] == ["pCube3"]
    hidden = [o.name for o in sm.dag.hidden_picks(bpy.context)]
    _delete_now()
    assert (hidden, _left()) == ([], (("pCube1", "pCube2", "pCube4"), ("set1",))), (hidden, _left())


def test_a_node_picked_beside_the_selection_does_not_outlive_the_file():
    """A node picked by name beside pCube3 is not picked in another file where pCube3 is selected (Delete Keys takes
    the keys of the picked nodes)."""
    nodes = import_module(kit.MODULE + ".ui.cb_nodes")
    _scene()
    cmds.select("pCube3")
    path = os.path.join(tempfile.mkdtemp(), "same.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
    nodes.set_picked_nodes(["polyCube3"], context=bpy.context)
    assert nodes.picked_nodes(bpy.context) == ["polyCube3"]
    bpy.ops.wm.open_mainfile(filepath=path)
    assert [o.name for o in bpy.context.view_layer.objects.selected] == ["pCube3"]
    assert nodes.picked_nodes(bpy.context) == [], nodes.picked_nodes(bpy.context)
