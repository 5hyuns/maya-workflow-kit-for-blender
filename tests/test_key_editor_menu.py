"""The right mouse button menu of the Graph Editor's and the Dope Sheet's key area: Maya's plain list, made of the
editor's own menu bar entries (so the same commands and lock rules), and its Insert Key at the clicked frame."""

from importlib import import_module

import bpy

import kit
from test_key_rules_one_rule import START, _fresh, _layer
from test_keys_one_rule import Editor, _fc, _keys, _pick


def _mod(name):
    return import_module(kit.MODULE + "." + name)


rmb = _mod("ui.key_editor_menu")
tree = _mod("ui.menu_tree")
data = _mod("ui.editor_menu_data")


def test_every_entry_is_one_of_the_editor_s_menu_bar_entries():
    known = {path for editor, menus in data.EDITORS.items() for title, items in menus
             for path, _it in tree.iter_items(items, f"{editor}/{title}")}
    known |= {f"{editor}/{title}" for editor, menus in data.EDITORS.items() for title, _items in menus}
    missing = [p for p in rmb.all_paths() if p not in known]
    assert not missing, missing
    for idname in rmb.MENU_IDS.values():
        assert hasattr(bpy.types, idname), idname


def test_the_right_button_opens_the_kit_menu_first():
    km = kit.maya_kc().keymaps
    for name in ("Graph Editor", "Dopesheet"):
        items = [kmi for kmi in km[name].keymap_items if kmi.type == 'RIGHTMOUSE' and kmi.value == 'PRESS'
                 and not (kmi.shift or kmi.ctrl or kmi.alt) and kmi.active]
        ids = [kmi.idname for kmi in items]
        assert "allset.key_editor_menu" in ids, (name, ids)
        first = ids.index("allset.key_editor_menu")
        assert "wm.call_menu" not in ids[:first], (name, ids)


def test_insert_key_keys_the_selected_curve_at_the_clicked_frame():
    try:
        ob = _fresh()
        _pick(ob, (10,))
        before = _fc(ob).evaluate(15)
        with Editor():
            assert bpy.ops.allset.graph_insert_key_at(frame=15) == {'FINISHED'}
        frames = [round(kp.co.x) for kp in _fc(ob).keyframe_points]
        assert frames == [1, 10, 15, 20], frames
        assert abs(_fc(ob).evaluate(15) - before) < 1e-4, "the curve keeps its shape"
        assert [round(kp.co.x) for kp in _fc(ob).keyframe_points if kp.select_control_point] == [15]
        ob = _fresh()
        _layer(ob)
        _pick(ob, (10,))
        with Editor():
            assert bpy.ops.allset.graph_insert_key_at(frame=5) == {'CANCELLED'}, "a locked layer takes no key"
    finally:
        _fresh()


def test_the_dope_sheet_menu_s_delete_follows_the_lock_rule():
    for lock, kept in ((None, False), (_layer, True)):
        try:
            ob = _fresh()
            if lock is not None:
                lock(ob)
            _pick(ob, (10,))
            with Editor('DOPESHEET'):
                bpy.ops.allset.menu_item(item="Dope Sheet/Edit/Delete")
            assert (_keys(ob) == START) == kept, (lock, _keys(ob))
        finally:
            _fresh()
