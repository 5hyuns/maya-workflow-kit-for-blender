"""The name of a menu item (its undo step, its G record, its option window's record, its warning, its shelf button,
its marking menu entry) is the item's own label, also when the label holds a slash: Edit Mesh > Delete Edge/Vertex is
"Delete Edge/Vertex", not "Vertex"."""

import os
import types
from importlib import import_module

import bpy

import kit

menu_map = import_module(kit.MODULE + ".ui.menu_map")
menu_tree = import_module(kit.MODULE + ".ui.menu_tree")
modal = import_module(kit.MODULE + ".marking.modal")
undo_text = import_module(kit.MODULE + ".command_line.undo_text")
repeat_maya = import_module(kit.MODULE + ".operators.repeat_maya")
option_windows = import_module(kit.MODULE + ".operators.option_windows")
option_editor = import_module(kit.MODULE + ".ui.option_editor")
menu_item_ops = import_module(kit.MODULE + ".ui.menu_item_ops")
menu_sets = import_module(kit.MODULE + ".ui.menu_sets")
shelf_store = import_module(kit.MODULE + ".ui.shelf_store")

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




# --- the same name from the other places that show or record it ---------------------------------------------------

TOGGLE = "Display/Toggle Show/Hide"


def _view3d():
    win = bpy.context.window_manager.windows[0]
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return win, area, region


def _one_cube():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.ops.mesh.primitive_cube_add()
    repeat_maya.HISTORY.clear()
    return bpy.context.object


def _dialog_apply(window, win):
    holder = types.SimpleNamespace(**window.defaults(), apply_now=True, save_now=False, reset_now=False)
    option_windows._apply_update(window)(holder, bpy.context)
    assert holder.apply_now is False


def _dialog_button(window, win):
    assert getattr(bpy.ops.allset, "opt_" + window.key)('EXEC_DEFAULT') == {'FINISHED'}


def _floating(action):
    def run(window, win):
        area = _view3d()[1]
        option_editor.prepare(window.key)
        option_editor._sessions[win.as_pointer()] = dict(key=window.key, window=win.as_pointer(),
                                                         area=area.as_pointer(), area_type=area.type)
        try:
            assert bpy.ops.allset.option_editor_action(action=action) == {'FINISHED'}, action
        finally:
            option_editor._sessions.pop(win.as_pointer(), None)
    return run


def test_toggle_show_hide_option_window_records_the_items_whole_name():
    """Display > Toggle Show/Hide, a cube picked. The plain item, the option window's Apply and its Apply and Close
    button (the dialog and the floating window) all hide the cube, and Edit > Repeat then reads
    Repeat "Toggle Show/Hide" (not "Hide")."""
    window = option_windows.find_path(TOGGLE)
    assert window is not None and window.key == "toggle_show_hide" and menu_sets.option_kind(TOGGLE) == "window"
    win, area, region = _view3d()
    entries = {
        "menu item": lambda window, win: bpy.ops.allset.menu_item(item=TOGGLE),
        "dialog Apply": _dialog_apply,
        "dialog Apply and Close": _dialog_button,
        "window Apply": _floating('APPLY'),
    }
    try:
        with bpy.context.temp_override(window=win, area=area, region=region):
            for name, entry in entries.items():
                cube = _one_cube()
                assert cube.visible_get(), name
                entry(window, win)
                assert not cube.visible_get(), name
                assert [h["label"] for h in repeat_maya.HISTORY] == ["Toggle Show/Hide"], (name, repeat_maya.HISTORY)
                assert repeat_maya.HISTORY[-1]["path"] == TOGGLE, name
                assert repeat_maya.label(bpy.context) == 'Repeat "Toggle Show/Hide"', (
                    name, repeat_maya.label(bpy.context))
    finally:
        option_windows.store(window.key, None)
        repeat_maya.HISTORY.clear()


def test_generic_option_window_is_titled_with_the_items_whole_name():
    """An option box with no settings of its own opens "<item> Options" with the item as its button: the item's own
    label, without the dots of a "..." item and without the "#2" of a repeated label."""
    generic = sorted(p for p in SLASH_LABELS if menu_sets.option_kind(p) == "generic")
    assert generic == ["Curves/Open/Close", "Edit Mesh/Delete Edge/Vertex", "Key/IK/FK Keys/Connect to IK/FK",
                       "Key/IK/FK Keys/Set IK/FK Key", "Select/Object/Component",
                       "Trax Editor/Modify/Activate/Deactivate Keys"], generic
    for path in generic:
        assert option_windows.generic_label(path) == SLASH_LABELS[path], (path, option_windows.generic_label(path))
    assert option_windows.generic_label("Display/Wireframe Color...") == "Wireframe Color"
    assert option_windows.generic_label("Render/Batch Render") == "Batch Render"
    assert option_windows.generic_label("Select/Components/Vertex#2") == "Vertex"


def test_warning_of_an_item_that_cannot_run_names_the_whole_item():
    """Curves > Open/Close with no curve picked warns "Open/Close: ...", not "Close: ..."."""
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    path = "Curves/Open/Close"
    spec = menu_map.spec(path)
    assert spec[:2] == ("op", "allset.curve_open_close") and not menu_item_ops.op_polls(spec[1])
    assert bpy.ops.allset.menu_item(item=path) == {'CANCELLED'}
    assert menu_item_ops.maya_warning(path, spec[1]) == "Open/Close: select what it works on first."
    assert menu_item_ops.maya_warning("Edit Mesh/Delete Edge/Vertex", "mesh.delete") == \
        "Delete Edge/Vertex: select mesh components (vertices, edges or faces) first."
    assert menu_item_ops.maya_warning("Edit Mesh/Bevel", "mesh.bevel") == \
        "Bevel: select mesh components (vertices, edges or faces) first."
    assert menu_item_ops.maya_warning("", "allset.mirror", label="Mirror") == "Mirror: select what it works on first."


def test_shelf_button_of_a_menu_item_takes_its_whole_name():
    """Ctrl+Shift+click on a menu item adds a shelf button labelled with the item ("Delete Edge/Vertex")."""
    for path, name in SLASH_LABELS.items():
        assert shelf_store.menu_label(path) == name, (path, shelf_store.menu_label(path))
    assert shelf_store.menu_label("Edit Mesh/Bevel") == "Bevel"
    assert shelf_store.menu_label("Select/Components/Vertex#2") == "Vertex"
    data = shelf_store.user_data()
    before = [dict(s, buttons=list(s.get("buttons", ()))) for s in data["shelves"]]
    try:
        shelf_id, _tab, button = shelf_store.add_menu_item(bpy.context, "Edit Mesh/Delete Edge/Vertex")
        assert button["label"] == "Delete Edge/Vertex" and button["menu"] == "Edit Mesh/Delete Edge/Vertex", button
    finally:
        buttons = shelf_store.editable_buttons(shelf_id, create=False) or []
        if button in buttons:
            buttons.remove(button)
        shelf_store.save_user()
    assert [len(s.get("buttons", ())) for s in data["shelves"]][:len(before)] == [len(s["buttons"]) for s in before]


def test_marking_menu_editor_names_a_new_item_with_its_whole_name():
    """Marking Menu Editor: a new entry set to the menu item Edit Mesh > Delete Edge/Vertex is labelled
    "Delete Edge/Vertex"."""
    marking = import_module(kit.MODULE + ".marking")
    mm = import_module(kit.MODULE + ".marking.menus")
    um = import_module(kit.MODULE + ".marking.user_menus")

    def reset():
        um._data.clear()
        marking.apply_user_menus()
        if os.path.isfile(um.store_path()):
            os.remove(um.store_path())
    wm = bpy.context.window_manager
    reset()
    try:
        assert bpy.ops.allset.mme_menu(action="NEW", label="Names") == {'FINISHED'}
        name = wm.allset_mme_menu
        for slot, path, label in (("N", "Edit Mesh/Delete Edge/Vertex", "Delete Edge/Vertex"),
                                  ("S", "Display/Toggle Show/Hide", "Toggle Show/Hide"),
                                  ("E", "Select/Components/Vertex#2", "Vertex"),
                                  ("W", "Edit Mesh/Bevel", "Bevel")):
            bpy.ops.allset.mme_select(slot=slot)
            assert bpy.ops.allset.mme_slot(action="SET") == {'FINISHED'}
            wm.allset_mme_type = "item"
            wm.allset_mme_item = path
            assert mm.MENUS[name].radial[slot] == (label, ("item", path)), mm.MENUS[name].radial[slot]
    finally:
        reset()


# every place in the kit that cuts a path at its last slash, with the rule it follows. A menu item's NAME comes from
# menu_tree.label_of only; a new cut of an item's name does not go here but through that function. The list may
# only get shorter.
LAST_SLASH_CUTS = {
    "ui/menu_tree.py": 1,             # label_of itself: a path the menus don't list is named by its last part
    "ui/editor_menu_map.py": 1,       # Hypershade Create: the node's name under its category, not a menu item
    "ui/hypershade_hands.py": 1,      # the same Hypershade node name
    "ui/key_editor_menu.py": 1,       # a top menu's own name after the editor's name ("Graph Editor/Edit")
    "ui/option_click.py": 1,          # the width of a popup menu's title row
    "marking/menu_editor.py": 2,      # the slot of a marking menu entry ("sub/N" -> "N"), not a name
}


def test_last_slash_cuts_are_the_listed_ones():
    import re
    root = os.path.dirname(menu_tree.__file__)
    root = os.path.dirname(root)
    pattern = re.compile(r'rsplit\("/", 1\)\[(-1|1)\]|\.split\("/"\)\[-1\]|rpartition\("/"\)')
    skip = ("menu_data.py", "shelf_data.py", "editor_menu_data.py")
    found = {}
    for folder, _dirs, files in os.walk(root):
        for fname in files:
            if not fname.endswith(".py") or fname in skip or os.sep + "i18n" in folder:
                continue
            with open(os.path.join(folder, fname), encoding="utf-8") as fh:
                n = len(pattern.findall(fh.read()))
            if n:
                found[os.path.relpath(os.path.join(folder, fname), root).replace(os.sep, "/")] = n
    assert found == LAST_SLASH_CUTS, found
