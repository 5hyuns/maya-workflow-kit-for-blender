"""Owner rows (see tests/test_owner_routes.py) for UV > Planar and the UV Editor's Frame All / Frame Selection: every
planar projection (the menu item, the option window, the Shift+right-click Mapping menu, the UV Editor's Create menu,
Normal-Based) fits its box through operators.uv_projection.planar_start, and A / F and View > Frame All / Frame
Selection move the view through ui.uv_display.frame_view."""

from importlib import import_module

import bmesh
import bpy

import kit
import test_owner_routes as orr
import test_uv_parity_a_one_rule as pa
import test_uv_planar_parity_one_rule as pp

option_windows = import_module(kit.MODULE + ".operators.option_windows")


def _menu(path):
    return lambda _s: orr._ok(bpy.ops.allset.menu_item(item=path))


def _mapping(label):
    return lambda _s: orr._ok(orr.modal.run_action(bpy.context, pp._mapping(label)))


def _window(_s):
    option_windows.run(option_windows._BY_KEY["uv_planar"], bpy.context, {"fit": "Bounding box",
                                                                          "project_from": "Y axis"})


def _grid_face_picked():
    pa._clear()
    ob = pa._grid()
    pa._edit(ob, 'FACE')
    bm = pa._bm(ob)
    bm.faces.ensure_lookup_table()
    bm.faces[0].select_set(True)
    bmesh.update_edit_mesh(ob.data)
    return ob


def _uv_menu(path):
    def run(_s):
        with pa._uv_area():
            orr._ok(bpy.ops.allset.menu_item(item=path))
    return run


def _uv_key(key):
    def run(_s):
        k = orr._kmi("Image", key)
        with pa._uv_area():
            orr._ok(orr._op(k.idname, 'EXEC_DEFAULT', **orr._props(k)))
    return run


def test_uv_planar_and_frame_rows():
    orr.run_rows([
        ("Fit a planar projection", "operators.uv_projection.planar_start", pp._box, {
            "UV > Planar": _menu("UV/Planar"),
            "Planar Mapping Options": _window,
            "Shift+RMB Mapping > Planar Map Z": _mapping("Planar Map Z"),
            "Shift+RMB Mapping > Planar Map": _mapping("Planar Map"),
            "UV Editor Create > Planar": _menu("UV Editor/Create/Planar"),
            "UV > Normal-Based": _menu("UV/Normal-Based")}),
    ])
    rows = [("Frame the UV Editor view", "ui.uv_display.frame_view", _grid_face_picked, {
        "UV Editor View > Frame All": _uv_menu("UV Editor/View/Frame All"),
        "UV Editor View > Frame Selection": _uv_menu("UV Editor/View/Frame Selection"),
        "A": _uv_key('A'),
        "F": _uv_key('F')}, lambda *a, **k: None)]      # no view to move headless: the owner is stubbed
    bad = [b for row in rows for b in orr.check(*row)]
    assert not bad, bad
