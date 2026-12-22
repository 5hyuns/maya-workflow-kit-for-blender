"""Object display and set edits are one rule, like Maya: Display > Object Display > Bounding Box and the right-click
Actions > Bounding Box write the object's own display the same way (also in a Template display layer, which keeps
overriding it until the layer stops); adding / removing the selection to a set takes the same members from the
set's right-click menu and the script command sets -add / -remove (picked joints and components too); and renaming
a set gives the same name from the Outliner, the set's Rename... and the script command rename."""
from importlib import import_module

import bmesh
import bpy

import kit
import test_set_members_one_rule as sm

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
sets = import_module(kit.MODULE + ".operators.sets")
display_layers = import_module(kit.MODULE + ".ui.display_layers")
tree_edit = import_module(kit.MODULE + ".ui.outliner_tree_edit")


# --- Bounding Box ------------------------------------------------------------------------------------------------

def _cube():
    sm._clean()
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.active_object
    ob.name = "pCube1"
    bpy.context.window_manager.allset_mm_target = ob.name
    return ob


def _menu(path):
    """The menu item on pCube1 picked (an object in a Template layer is picked from the Outliner)."""
    def run():
        ob = bpy.data.objects["pCube1"]
        with bpy.context.temp_override(selected_objects=[ob], active_object=ob):
            bpy.ops.allset.menu_item(item=path)
    return run


BBOX_ON = {
    "Display > Object Display > Bounding Box": _menu("Display/Object Display/Bounding Box"),
    "right-click Actions > Bounding Box": lambda: bpy.ops.allset.mm_bounding_box(),
}
BBOX_OFF = {
    "Display > Object Display > No Bounding Box": _menu("Display/Object Display/No Bounding Box"),
    "right-click Actions > Bounding Box": lambda: bpy.ops.allset.mm_bounding_box(),
}


def test_bounding_box_on_and_off_by_every_entry():
    seen = {}
    for on_name, on in BBOX_ON.items():
        for off_name, off in BBOX_OFF.items():
            ob = _cube()
            ob.display_type = 'WIRE'
            on()
            shown = ob.display_type
            off()
            seen[(on_name, off_name)] = (shown, ob.display_type)
    assert set(seen.values()) == {('BOUNDS', 'WIRE')}, seen


def test_bounding_box_in_a_template_layer_waits_for_the_layer():
    seen = {}
    for name, on in BBOX_ON.items():
        ob = _cube()
        coll = display_layers.new_layer(bpy.context.scene, objects=[ob])
        coll.allset_layer.display_type = "TEMPLATE"
        assert ob.display_type == 'WIRE'
        on()
        during = ob.display_type                    # the layer still draws it
        display_layers.delete_layer(bpy.context.scene, coll)
        after = ob.display_type
        on_off = BBOX_OFF["Display > Object Display > No Bounding Box"]
        on_off()
        seen[name] = (during, after, ob.display_type)
    assert set(seen.values()) == {('WIRE', 'BOUNDS', 'TEXTURED')}, seen


# --- set add / remove ----------------------------------------------------------------------------------------------

def _empty_set():
    coll = sets.create("set1", [])
    return coll


def _members(coll):
    obs, joints = sm._members(coll)
    parts = {ob.name: sorted(sets.component_names(coll, ob)) for ob in sets.part_objects(coll)}
    return sorted(obs), joints, parts


SET_EDITS = {
    "set right-click Add / Remove": lambda c, adding: bpy.ops.allset.set_edit(
        name=c.name, action='ADD' if adding else 'REMOVE'),
    "script sets -add / -remove": lambda c, adding: cmds.sets(**({"add": c.name} if adding else {"rm": c.name})),
}


def _joints_picked():
    arm = sm._joints()
    coll = _empty_set()
    return arm, coll


def _face_picked():
    sm._clean()
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.active_object
    ob.name = "pCube1"
    coll = _empty_set()
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.context.tool_settings.mesh_select_mode = (False, False, True)
    bm = bmesh.from_edit_mesh(ob.data)
    bm.faces.ensure_lookup_table()
    for f in bm.faces:
        f.select_set(f.index in (1, 2))
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data)
    return ob, coll


def test_set_add_and_remove_take_the_same_members():
    for scene in (_joints_picked, _face_picked):
        seen = {}
        for name, edit in SET_EDITS.items():
            _thing, coll = scene()
            edit(coll, True)
            added = _members(coll)
            edit(coll, False)
            seen[name] = (added, _members(coll))
        values = list(seen.values())
        assert all(v == values[0] for v in values), (scene.__name__, seen)
        added, removed = values[0]
        assert added[1] or added[2], (scene.__name__, "nothing added", seen)    # joints / faces went in
        assert removed == ([], {}, {}), (scene.__name__, seen)


# --- set rename ------------------------------------------------------------------------------------------------------

RENAMES = {
    "Outliner name field": lambda c, text: tree_edit.rename(('SET', c.name, ""), text),
    "set right-click Rename...": lambda c, text: bpy.ops.allset.set_edit(name=c.name, action='RENAME',
                                                                         new_name=text),
    "script rename": lambda c, text: cmds.rename(c.name, text),
}


def test_set_rename_gives_the_same_name():
    for text, want in (("my set", "my_set"), ("pCube1", "pCube2"), ("box#", "box1")):
        seen = {}
        for name, rename in RENAMES.items():
            sm._clean()
            bpy.ops.mesh.primitive_cube_add()
            bpy.context.active_object.name = "pCube1"
            coll = _empty_set()
            rename(coll, text)
            seen[name] = sorted(c.name for c in bpy.data.collections if sets.is_set(c))
        assert set(map(tuple, seen.values())) == {(want,)}, (text, seen)
