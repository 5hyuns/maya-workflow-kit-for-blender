"""Owner rows (see tests/test_owner_routes.py) for Mesh Display > Conform / Reverse: the menu items, the Shift+right
button face marking menu and the Toon menu's Reverse Surfaces all ask normals_conform."""
from importlib import import_module

import bpy

import kit
import test_owner_routes as orr
import test_modeling_parity_one_rule as mp

menus = import_module(kit.MODULE + ".marking.menus")
modal = import_module(kit.MODULE + ".marking.modal")


def _menu(path):
    def run(_state):
        assert bpy.ops.allset.menu_item(item=path) == {'FINISHED'}
    return run


def _face_normals(direction):
    def run(_state):
        sub = menus.SHIFT_FACE.radial["SE"][1]
        res = modal.run_action(bpy.context, sub.radial[direction][1])
        assert 'FINISHED' in res, res
    return run


def _plane():
    return mp._plane((0,))


def test_conform_reverse_rows():
    orr.run_rows([
        ("Conform", "operators.normals_conform.conform_faces", _plane, {
            "Mesh Display > Conform": _menu("Mesh Display/Conform"),
            "Shift+RMB Face Normals > Conform Normals": _face_normals("SE"),
        }),
        ("Reverse", "operators.normals_conform.reverse_faces", _plane, {
            "Mesh Display > Reverse": _menu("Mesh Display/Reverse"),
            "Shift+RMB Face Normals > Reverse Normals": _face_normals("E"),
            "Toon > Reverse Surfaces": _menu("Toon/Reverse Surfaces"),
        }),
    ])
