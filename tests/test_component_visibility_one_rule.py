"""Hide / Show of mesh components follows one rule (operators/component_visibility.py) from the keys and the
Display menu items (allset.visibility), like Maya: Ctrl+H hides the picked faces, Shift+H shows the picked hidden
ones, Ctrl+Shift+H only the last hidden batch, Alt+H hides the rest, Show All every face."""
import bmesh
import bpy

import kit


def _cube_faces():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.object
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.context.tool_settings.mesh_select_mode = (False, False, True)
    return ob


def _pick(ob, *faces):
    bm = bmesh.from_edit_mesh(ob.data)
    bm.faces.ensure_lookup_table()
    for f in bm.faces:
        f.select_set(f.index in faces and not f.hide)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data)


def _hidden(ob):
    bm = bmesh.from_edit_mesh(ob.data)
    return sorted(f.index for f in bm.faces if f.hide)


def _picked(ob):
    bm = bmesh.from_edit_mesh(ob.data)
    return sorted(f.index for f in bm.faces if f.select)


def _run(action):
    assert bpy.ops.allset.visibility(action=action) == {'FINISHED'}, action


def test_hide_and_show_components_like_maya():
    ob = _cube_faces()
    _pick(ob, 0, 1)
    _run('HIDE')
    assert _hidden(ob) == [0, 1]
    _pick(ob, 2)
    _run('HIDE')
    assert _hidden(ob) == [0, 1, 2]
    _run('SHOW_LAST')                                   # the last batch only, still picked
    assert _hidden(ob) == [0, 1] and _picked(ob) == [2], (_hidden(ob), _picked(ob))
    _run('SHOW_LAST')
    assert _hidden(ob) == [], _hidden(ob)
    _pick(ob, 3)
    _run('HIDE')
    _run('SHOW_SELECTED')                               # Shift+H right after Ctrl+H brings the picks back
    assert _hidden(ob) == [] and _picked(ob) == [3], (_hidden(ob), _picked(ob))
    _pick(ob, 2)
    _run('HIDE_UNSELECTED')
    assert _hidden(ob) == [0, 1, 3, 4, 5], _hidden(ob)
    _run('SHOW_ALL')
    assert _hidden(ob) == [] and _picked(ob) == [2], (_hidden(ob), _picked(ob))


def test_keys_run_the_menu_items_operator():
    km = kit.maya_kc().keymaps["Mesh"]
    for mods, action in (({"ctrl": True}, 'HIDE'), ({"alt": True}, 'HIDE_UNSELECTED'),
                         ({"shift": True}, 'SHOW_SELECTED'), ({"ctrl": True, "shift": True}, 'SHOW_LAST')):
        got = [k for k in km.keymap_items if k.active and k.type == 'H' and k.value == 'PRESS'
               and bool(k.ctrl) == mods.get("ctrl", False) and bool(k.shift) == mods.get("shift", False)
               and bool(k.alt) == mods.get("alt", False) and not k.oskey]
        assert got and got[0].idname == "allset.visibility" and got[0].properties.action == action, \
            (mods, [(k.idname, getattr(k.properties, "action", None)) for k in got])
