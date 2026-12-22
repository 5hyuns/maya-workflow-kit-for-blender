"""In component mode the Edit menu's Duplicate with Transform, Duplicate Special and Group and their keys (Shift+D,
Ctrl+Shift+D, Ctrl+G) do the same thing: the key runs the menu item's component-mode rule."""

from importlib import import_module

import bmesh
import bpy

import kit

menu_map = import_module(kit.MODULE + ".ui.menu_map")

ITEMS = {"Edit/Duplicate with Transform": ('D', {"shift": True}),
         "Edit/Duplicate Special": ('D', {"shift": True, "ctrl": True}),
         "Edit/Group": ('G', {"ctrl": True}),
         "Edit/Duplicate": ('D', {"ctrl": True})}


def _face_picked():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.active_object
    ob.name = "pCube1"
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.context.tool_settings.mesh_select_mode = (False, False, True)
    bm = bmesh.from_edit_mesh(ob.data)
    bm.faces.ensure_lookup_table()
    for f in bm.faces:
        f.select_set(f.index == 1)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data)
    return ob


def _kmi(key, mods):
    km = kit.maya_kc().keymaps["Mesh"]
    for k in km.keymap_items:
        if (k.active and k.type == key and k.value == 'PRESS' and bool(k.ctrl) == mods.get("ctrl", False)
                and bool(k.shift) == mods.get("shift", False) and not k.alt and not k.oskey):
            return k
    raise AssertionError(f"no Mesh key {key} {mods}")


def _result():
    """(objects and their types, mode, the edited object, its selected faces and face count)"""
    obs = sorted((o.name, o.type) for o in bpy.data.objects)
    ob = bpy.context.edit_object
    faces = None
    if ob is not None:
        bm = bmesh.from_edit_mesh(ob.data)
        faces = (sorted(f.index for f in bm.faces if f.select), len(bm.faces))
    return obs, bpy.context.mode, ob.name if ob else None, faces


def _menu(path):
    _face_picked()
    bpy.ops.allset.menu_item(item=path)
    return _result()


def _key(path):
    key, mods = ITEMS[path]
    k = _kmi(key, mods)
    assert k.idname == "allset.component_command" and k.properties.item == path, (k.idname, path)
    _face_picked()
    try:
        bpy.ops.allset.component_command('EXEC_DEFAULT', item=k.properties.item)
    except RuntimeError:
        pass
    return _result()


def test_every_item_is_a_component_rule():
    for path in ITEMS:
        assert path in menu_map.EDIT_MODE, path


def test_the_key_does_what_the_menu_item_does():
    for path in ITEMS:
        menu, key = _menu(path), _key(path)
        assert menu == key, (path, menu, key)


def test_the_results():
    # Duplicate with Transform: a copy of the object, still on pCube1's face
    obs, mode, ob, faces = _key("Edit/Duplicate with Transform")
    assert len(obs) == 2 and mode == 'EDIT_MESH' and ob == "pCube1" and faces == ([1], 6), (obs, mode, ob, faces)
    # Duplicate Special: nothing ("No object(s) to duplicate")
    assert _key("Edit/Duplicate Special") == ([("pCube1", 'MESH')], 'EDIT_MESH', "pCube1", ([1], 6))
    # Group: an empty group, object mode
    obs, mode, ob, _faces = _key("Edit/Group")
    assert mode == 'OBJECT' and len(obs) == 2 and ("pCube1", 'MESH') in obs, (obs, mode)
    assert [t for _n, t in obs].count('EMPTY') == 1, obs
