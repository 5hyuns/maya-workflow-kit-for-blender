"""Groups and Parent are one rule, like Maya: an empty group (Create > Empty Group, Edit > Group / Ctrl+G in
component mode, the script command group -em) is the same null1 from every entry; Group Options (under World,
pivot at the Center) gives what the script command group gives with the same choices; and P / Shift+P in
component mode do what Edit > Parent / Unparent do there."""
from importlib import import_module

import bmesh
import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
dag = import_module(kit.MODULE + ".operators.dag")
ow = import_module(kit.MODULE + ".operators.option_windows")


def _clean():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)


def _cube(name, loc, size=1.0):
    bpy.ops.mesh.primitive_cube_add(size=size, location=loc)
    ob = bpy.context.active_object
    ob.name = name
    return ob


def _r(vec):
    return tuple(round(v, 4) for v in vec)


def _matrix(ob):
    return tuple(_r(row) for row in ob.matrix_world)


def _edit_face(ob):
    dag.set_picked(bpy.context, [ob])
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.context.tool_settings.mesh_select_mode = (False, False, True)
    bm = bmesh.from_edit_mesh(ob.data)
    bm.faces.ensure_lookup_table()
    for f in bm.faces:
        f.select_set(f.index == 1)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data)


def _kmi(key, **mods):
    km = kit.maya_kc().keymaps["Mesh"]
    for k in km.keymap_items:
        if (k.active and k.type == key and k.value == 'PRESS' and bool(k.ctrl) == mods.get("ctrl", False)
                and bool(k.shift) == mods.get("shift", False) and not k.alt and not k.oskey):
            return k
    raise AssertionError(f"no Mesh key {key} {mods}")


def _component_key(key, **mods):
    def run():
        k = _kmi(key, **mods)
        assert k.idname == "allset.component_command", k.idname
        try:
            bpy.ops.allset.component_command('EXEC_DEFAULT', item=k.properties.item)
        except RuntimeError:
            pass
    return run


# --- empty group ------------------------------------------------------------------------------------------------------

def _empty_result(before):
    new = [ob for ob in bpy.data.objects if ob.name not in before]
    assert len(new) == 1, [o.name for o in new]
    grp = new[0]
    bpy.context.view_layer.update()
    return (grp.name, grp.type, grp.parent, _matrix(grp), round(grp.empty_display_size, 4),
            sorted(c.name for c in grp.users_collection), grp.children[:] == [], bpy.context.mode,
            [o.name for o in dag.picked(bpy.context)])


EMPTY_GROUP_OBJECT_MODE = {
    "Create > Empty Group": lambda: bpy.ops.allset.menu_item(item="Create/Empty Group"),
    "script group -em": lambda: cmds.group(em=True),
}
EMPTY_GROUP_COMPONENT_MODE = {
    **EMPTY_GROUP_OBJECT_MODE,
    "Edit > Group (component mode)": lambda: bpy.ops.allset.menu_item(item="Edit/Group"),
    "Ctrl+G (component mode)": _component_key('G', ctrl=True),
}


def test_empty_group_is_the_same_from_every_entry():
    for start, entries in (("object", EMPTY_GROUP_OBJECT_MODE), ("component", EMPTY_GROUP_COMPONENT_MODE)):
        seen = {}
        for name, entry in entries.items():
            _clean()
            ob = _cube("pCube1", (3, 0, 0))
            if start == "component":
                _edit_face(ob)
            else:
                dag.set_picked(bpy.context, [ob])
            before = {o.name for o in bpy.data.objects}
            entry()
            seen[name] = _empty_result(before)
        values = list(seen.values())
        assert all(v == values[0] for v in values), (start, seen)
        assert values[0][0] == "null1" and values[0][7] == 'OBJECT' and values[0][8] == ["null1"], (start, seen)


# --- Group Options ----------------------------------------------------------------------------------------------------

def _under_a_group():
    """group0 at (0, 3, 0) holding pCube1 and pSphere1; both picked."""
    _clean()
    top = bpy.data.objects.new("group0", None)
    bpy.context.scene.collection.objects.link(top)
    top.location = (0, 3, 0)
    a = _cube("pCube1", (2, 0, 0))
    b = _cube("pSphere1", (0, 0, 4))
    for ob in (a, b):
        ob.parent = top
    bpy.context.view_layer.update()
    dag.set_picked(bpy.context, [a, b])
    bpy.context.view_layer.objects.active = b
    return a, b


def _group_result():
    grp = bpy.context.view_layer.objects.active
    bpy.context.view_layer.update()
    kids = sorted((c.name, _r(c.matrix_world.translation)) for c in grp.children)
    return (grp.parent.name if grp.parent else None, _matrix(grp), _r(grp.delta_location), kids)


def _window(under, pivot):
    return lambda: ow.run(ow.find_path("Edit/Group"), bpy.context, {"group_under": under, "pivot": pivot})


def test_group_options_world_and_center_match_the_script_command():
    for window, script in ((_window("World", "Center"), lambda: cmds.group("pCube1", "pSphere1", w=True)),
                           (_window("Parent", "Center"), lambda: cmds.group("pCube1", "pSphere1"))):
        seen = []
        for entry in (window, script):
            _under_a_group()
            entry()
            seen.append(_group_result())
        assert seen[0] == seen[1], seen


def test_group_options_world_origin_is_the_world_origin():
    a, b = _under_a_group()
    worlds = sorted((o.name, _r(o.matrix_world.translation)) for o in (a, b))
    _window("World", "Origin")()
    parent, matrix, delta, kids = _group_result()
    assert parent is None, parent
    assert matrix == tuple(_r(row) for row in ((1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1))), matrix
    assert delta == (0, 0, 0) and kids == worlds, (delta, kids, worlds)


# --- P / Shift+P in component mode ------------------------------------------------------------------------------------

def _component_state():
    ob = bpy.context.edit_object
    bm = bmesh.from_edit_mesh(ob.data)
    faces = sorted(f.index for f in bm.faces if f.select)
    return (bpy.context.mode, ob.name, faces, sorted((o.name, o.parent.name if o.parent else None)
                                                     for o in bpy.data.objects))


def test_parent_keys_in_component_mode_do_what_the_menu_does():
    for path, key, mods in (("Edit/Parent", 'P', {}), ("Edit/Unparent", 'P', {"shift": True})):
        seen = {}
        for name, entry in ((path, lambda: bpy.ops.allset.menu_item(item=path)), ("key", _component_key(key, **mods))):
            _clean()
            _cube("pSphere1", (0, 0, 3))
            ob = _cube("pCube1", (2, 0, 0))
            _edit_face(ob)
            try:
                entry()
            except RuntimeError:
                pass
            seen[name] = _component_state()
        assert _kmi(key, **mods).properties.item == path
        values = list(seen.values())
        assert values[0] == values[1], (path, seen)
        assert values[0][0] == 'EDIT_MESH' and values[0][2] == [1], (path, seen)
