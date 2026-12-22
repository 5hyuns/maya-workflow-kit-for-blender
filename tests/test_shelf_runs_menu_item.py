"""A factory shelf button for a Maya menu item runs that menu item, like Maya: the same mode rules (Circularize on a
whole mesh in object mode, Freeze Transformations left alone in component mode), and the command's name, not an
operator id, in Undo, Repeat Last and Recent Commands. A marking menu item is named after its label."""

from importlib import import_module

import bpy

import kit

shelf_data = import_module(kit.MODULE + ".ui.shelf_data")
repeat_maya = import_module(kit.MODULE + ".operators.repeat_maya")
modal = import_module(kit.MODULE + ".marking.modal")


def _index(shelf, label):
    tab = next(t for t in shelf_data.SHELVES if t[0] == shelf)
    return next(i for i, b in enumerate(tab[2]) if b[0] == label)


def _fresh_cube():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.ops.mesh.primitive_cube_add()
    return bpy.context.active_object


def _button(label):
    return bpy.ops.allset.shelf_button(shelf="Polygons", index=_index("Polygons", label))


def test_cube_button_is_named_cube():
    _fresh_cube()
    res = _button("Polygon Cube")
    assert res == {'FINISHED'}, res
    name = repeat_maya.HISTORY[-1]["label"]
    print("recorded", name)
    assert name == "Cube", name


def test_circularize_button_in_object_mode_like_the_menu():
    ob = _fresh_cube()
    before = [v.co.copy() for v in ob.data.vertices]
    res = _button("Circularize")
    print("shelf", res, bpy.context.mode)
    shelf_moved = any((v.co - b).length > 1e-5 for v, b in zip(ob.data.vertices, before))
    ob = _fresh_cube()
    before = [v.co.copy() for v in ob.data.vertices]
    menu = bpy.ops.allset.menu_item(item="Edit Mesh/Circularize")
    menu_moved = any((v.co - b).length > 1e-5 for v, b in zip(ob.data.vertices, before))
    print("menu", menu, menu_moved, "shelf moved", shelf_moved)
    assert res == menu == {'FINISHED'}, (res, menu)
    assert shelf_moved == menu_moved


def test_freeze_button_in_component_mode_like_the_menu():
    ob = _fresh_cube()
    ob.location.x = 2.0
    bpy.ops.object.mode_set(mode='EDIT')
    res = _button("Freeze Transformations")
    shelf_x = ob.location.x
    menu = bpy.ops.allset.menu_item(item="Modify/Freeze Transformations")
    print("shelf", res, shelf_x, "menu", menu, ob.location.x)
    assert shelf_x == ob.location.x == 2.0


def test_marking_item_and_raw_action_names():
    assert modal._label(("allset.create", {"kind": 'CUBE'}), None) != "allset.create"
    ob = _fresh_cube()
    bpy.context.view_layer.objects.active = ob
    res = modal.run_action(bpy.context, "allset.center_pivot", label="Center Pivot")
    assert 'FINISHED' in res, res
    assert repeat_maya.HISTORY[-1]["label"] == "Center Pivot", repeat_maya.HISTORY[-1]["label"]


def test_python_buttons_and_items_are_one_undo_step_each():
    """Every Python shelf button and marking menu Python item is one undo step named after it (shelf_run.run_script)."""
    undo_steps = import_module(kit.MODULE + ".undo_steps")
    shelf = import_module(kit.MODULE + ".ui.shelf")
    pushed = []
    saved = undo_steps.push
    undo_steps.push = lambda label: pushed.append(label)
    data = shelf.user_data()
    data["shelves"].append({"name": "U1", "buttons": [
        {"label": "Py", "script": "import bpy\nbpy.context.scene['u1'] = 1"},
        {"label": "PyAction", "type": "action", "action": {"type": "python",
                                                           "code": "import bpy\nbpy.context.scene['u2'] = 2"}}]})
    try:
        assert bpy.ops.allset.mm_shelf_button(shelf="USER:U1", button="Py") == {'FINISHED'}
        assert bpy.ops.allset.mm_shelf_button(shelf="USER:U1", button="PyAction") == {'FINISHED'}
        assert bpy.ops.allset.mm_python(code="import bpy\nbpy.context.scene['u3'] = 3") == {'FINISHED'}
        try:
            bpy.ops.allset.mm_python(code="raise ValueError('nope')")
        except RuntimeError:              # the script's error is reported
            pass
    finally:
        undo_steps.push = saved
        data["shelves"].pop()
    assert [bpy.context.scene.get(k) for k in ("u1", "u2", "u3")] == [1, 2, 3]
    assert pushed == ["Py", "PyAction", "Marking Menu"], pushed     # a failed script makes no step
