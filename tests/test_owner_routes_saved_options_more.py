"""Owner rows (see tests/test_owner_routes.py) for a plain run with saved option values from the rest of the entries:
the Time Slider's Playblast, Edit Mesh > Duplicate run as a command, Shift+P and the Trax Editor's Create Clip
button all go through operators/saved_options.run, like the menu item."""
from importlib import import_module

import bpy

import test_owner_routes as orr
import test_saved_options_more_one_rule as more

ow = import_module(orr.kit.MODULE + ".operators.option_windows")


def _store(key, values):
    def setup():
        ow.store(key, values)
    return setup


def _ran(*_args, **_kwargs):
    return {'FINISHED'}         # a playblast or a clip needs a GUI / keys: the route is what is checked


def _time_slider_playblast(_state):
    _idname, _text, props = more.time_slider_playblast_item()
    assert bpy.ops.allset.menu_item(item=props["item"]) == {'FINISHED'}


def _duplicate_scene():
    ow.store("duplicate_face", {"separate": False, "offset": 0.0})
    more._face_cube()


def _invoke(op_id):
    def run(_state):
        more.invoke(op_id)
    return run


def _shift_p(_state):
    k = orr._kmi("Object Mode", "P", shift=True)
    assert k.idname == "allset.unparent", k.idname
    more.invoke(k.idname, **orr._props(k))


def _unparent_scene():
    ow.store("unparent", {"preserve": False})
    more._parented()


def test_saved_options_more_rows():
    keep = {k: ow.saved(k) for k in ("duplicate_face", "unparent", "create_clip")}
    try:
        orr.run_rows([
            ("Playblast with the saved Playblast Options", "operators.saved_options.run", lambda: None, {
                "Windows > Playblast": orr._menu("Windows/Playblast"),
                "Time Slider right-click > Playblast": _time_slider_playblast,
            }, _ran),
            ("Duplicate Face with the saved Duplicate Face Options", "operators.saved_options.run", _duplicate_scene, {
                "Edit Mesh > Duplicate": orr._menu("Edit Mesh/Duplicate", view3d=True),
                "Duplicate Face command (key, shelf command)": _invoke("allset.duplicate_face"),
            }),
            ("Unparent with the saved Unparent Options", "operators.saved_options.run", _unparent_scene, {
                "Edit > Unparent": orr._menu("Edit/Unparent", view3d=True),
                "Shift+P (Object Mode)": _shift_p,
            }),
            ("Create Clip with the saved Create Clip Options", "operators.saved_options.run",
             _store("create_clip", {**ow.current("create_clip"), "name": "walk"}), {
                 "Trax Editor > Create > Animation Clip": orr._menu("Trax Editor/Create/Animation Clip"),
                 "Trax Editor Create Clip button": _invoke("allset.trax_create_clip"),
             }, _ran),
        ])
    finally:
        for k, v in keep.items():
            ow.store(k, v)
        more._empty_scene()
