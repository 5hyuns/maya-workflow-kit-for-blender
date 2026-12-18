"""Shelf menu > Save All Shelves... writes every user shelf and the buttons added to the Maya shelves to a file;
Load Shelf... reads it back (another computer): a shelf of the same name gets the file's buttons, a new name is added,
a factory shelf's added buttons are replaced; a file that is not a shelf file changes nothing."""

import json
import os
from importlib import import_module

import bpy

import kit

shelf = import_module(kit.MODULE + ".ui.shelf_store")
shelf_data = import_module(kit.MODULE + ".ui.shelf_data")
header = import_module(kit.MODULE + ".ui.shelf_header")


def _file(name):
    folder = os.path.join(os.path.dirname(shelf.store_path()), "shelf_files_test")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, name)


def _fresh():
    path = shelf.store_path()
    if os.path.exists(path):
        os.remove(path)
    shelf.reload_user()


def test_save_then_load_on_another_computer():
    _fresh()
    assert bpy.ops.allset.shelf_new(name="Mine") == {'FINISHED'}
    bpy.ops.allset.shelf_add_button(label="Hello", icon="SCRIPT", script="x = 1")
    factory = shelf_data.DEFAULT
    shelf.factory_extras(factory, create=True).append({"label": "Extra", "icon": "SCRIPT", "script": "y = 2"})
    shelf.save_user()
    out = _file("shelves.json")
    assert bpy.ops.allset.shelf_save_all(filepath=out) == {'FINISHED'}
    data = json.load(open(out, encoding="utf-8"))
    assert [s["name"] for s in data["shelves"]] == ["Custom", "Mine"], data["shelves"]
    assert data["extra"][factory][0]["label"] == "Extra"

    # the other computer: nothing of this yet, and its own Mine shelf with other buttons
    _fresh()
    assert bpy.ops.allset.shelf_new(name="Mine") == {'FINISHED'}
    bpy.ops.allset.shelf_add_button(label="Old", icon="SCRIPT", script="z = 3")
    assert bpy.ops.allset.shelf_load(filepath=out) == {'FINISHED'}
    assert [s["name"] for s in shelf.user_data()["shelves"]] == ["Custom", "Mine"]          # no second Mine
    assert [b["label"] for b in shelf.user_shelf("Mine")["buttons"]] == ["Hello"]
    assert [b["label"] for b in shelf.factory_extras(factory)] == ["Extra"]
    assert shelf.current() == "USER:Mine"
    on_disk = json.load(open(shelf.store_path(), encoding="utf-8"))                       # saved at once
    assert [b["label"] for b in on_disk["shelves"][1]["buttons"]] == ["Hello"]


def test_a_new_shelf_name_is_added():
    _fresh()
    out = _file("one.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"shelves": [{"name": "Rig", "buttons": [{"label": "J", "icon": "SCRIPT", "script": ""}]}]}, fh)
    assert bpy.ops.allset.shelf_load(filepath=out) == {'FINISHED'}
    assert [s["name"] for s in shelf.user_data()["shelves"]] == ["Custom", "Rig"]


def test_not_a_shelf_file_changes_nothing():
    _fresh()
    before = json.dumps(shelf.user_data(), sort_keys=True)
    for name, text in (("bad.json", "{not json"), ("other.json", json.dumps({"hello": 1})),
                       ("empty.json", json.dumps({"shelves": [{"name": 3}]}))):
        out = _file(name)
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(text)
        try:
            res = bpy.ops.allset.shelf_load(filepath=out)
        except RuntimeError:
            res = {'CANCELLED'}                                         # reported as an error
        assert res == {'CANCELLED'}, (name, res)
        assert json.dumps(shelf.user_data(), sort_keys=True) == before, name


def test_shelf_menu_lists_load_and_save():
    import inspect
    src = inspect.getsource(header.ALLSET_MT_shelf_settings.draw)
    i_del, i_load, i_save = (src.index(n) for n in ("shelf_delete", "shelf_load", "shelf_save_all"))
    assert i_del < i_load < i_save, (i_del, i_load, i_save)
