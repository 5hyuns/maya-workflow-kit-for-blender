"""The name of a menu item (its undo step, its G record) is the item's own label, also when the label holds a slash:
Edit Mesh > Delete Edge/Vertex is "Delete Edge/Vertex", not "Vertex"."""

from importlib import import_module

import bpy

import kit

menu_map = import_module(kit.MODULE + ".ui.menu_map")
menu_tree = import_module(kit.MODULE + ".ui.menu_tree")
modal = import_module(kit.MODULE + ".marking.modal")
undo_text = import_module(kit.MODULE + ".command_line.undo_text")
repeat_maya = import_module(kit.MODULE + ".operators.repeat_maya")

# every mapped menu item whose own label holds a slash: path -> the name of its undo step and G record
SLASH_LABELS = {
    "Select/Object/Component": "Object/Component",
    "Modify/Transformation Tools/Move/Rotate/Scale Tool": "Move/Rotate/Scale Tool",
    "Display/Toggle Show/Hide": "Toggle Show/Hide",
    "Display/Polygons/Soft/Hard Edges": "Soft/Hard Edges",
    "Windows/General Editors/Channel Box / Layer Editor": "Channel Box / Layer Editor",
    "Edit Mesh/Delete Edge/Vertex": "Delete Edge/Vertex",
    "Mesh Display/Soften/Harden Edges": "Soften/Harden Edges",
    "Curves/Open/Close": "Open/Close",
    "Surfaces/Open/Close": "Open/Close",
    "Skeleton/Enable IK/FK Control": "Enable IK/FK Control",
    "Key/IK/FK Keys/Set IK/FK Key": "Set IK/FK Key",
    "Key/IK/FK Keys/Connect to IK/FK": "Connect to IK/FK",
    "Playback/Set Range to/Min/Max": "Min/Max",
    "Playback/Set Range to/Start/End": "Start/End",
    "Trax Editor/Modify/Enable/Disable": "Enable/Disable",
    "Trax Editor/Modify/Activate/Deactivate Keys": "Activate/Deactivate Keys",
}


def test_a_menu_item_whose_label_holds_a_slash_keeps_its_whole_name():
    found = {path for path, it in menu_tree.iter_items() if "/" in it[0] and path in menu_map.MAP}
    assert found == set(SLASH_LABELS), found ^ set(SLASH_LABELS)
    for path, name in SLASH_LABELS.items():
        assert modal._label(("item", path), path) == name, (path, modal._label(("item", path), path))
        assert modal._label(("item", path), None) == name, path
    # a plain item, a repeated label ("#2") and a path the menus don't list keep their last part
    assert modal._label(None, "Edit Mesh/Bevel") == "Bevel"
    assert modal._label(None, "Select/Components/Vertex#2") == "Vertex"
    assert modal._label(None, "RMB_MESH/Some Entry") == "Some Entry"


def test_delete_edge_vertex_menu_item_step_and_repeat_name():
    """A cube with one edge picked: the menu item's undo step and Edit > Repeat read "Delete Edge/Vertex"."""
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.ops.mesh.primitive_cube_add()
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='EDGE')
    bpy.ops.mesh.select_all(action='DESELECT')
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.object.data.edges[0].select = True
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.ed.undo_push(message="start")
    repeat_maya.HISTORY.clear()
    assert bpy.ops.allset.menu_item(item="Edit Mesh/Delete Edge/Vertex", hotkey=True) == {'FINISHED'}
    undo_text._scan()
    assert undo_text._stack[-1] == "Delete Edge/Vertex", undo_text._stack[-3:]
    assert repeat_maya.HISTORY and repeat_maya.HISTORY[-1]["label"] == "Delete Edge/Vertex", repeat_maya.HISTORY[-1:]
    bpy.ops.object.mode_set(mode='OBJECT')


