"""Owner rows (see tests/test_owner_routes.py) for UV Editor pins and loop selection: Invert Pinning goes through
operators.uv_shells.invert_pins (the UV Editor's Edit menu, the Shift+RMB Pinning list, the UV Toolkit button), and
Grow / Shrink Along Loop on UVs through operators.select_convert.uv_along_loop (the UV Editor's Select menu, the main
Select menu, the Ctrl+RMB marking menu)."""

import bpy

import test_owner_routes as orr
import test_uv_parity_a_one_rule as pa
import test_uv_select_parity_one_rule as sp


def _uvs_picked():
    pa._clear()
    ob = sp._plane()
    sp._pick(ob, ["uv 5 0.0000 0.2500", "uv 6 0.2500 0.2500", "uv 10 0.0000 0.5000", "uv 11 0.2500 0.5000"])
    return ob


def _in_uv(fn):
    def run(_state):
        with pa._uv_area():
            orr._ok(fn())
    return run


def _menu(path):
    return _in_uv(lambda: bpy.ops.allset.menu_item(item=path))


def _pinning_list(label):
    def run(_state):
        sub = next(it[1] for it in orr.menus.SHIFT_UV.items if isinstance(it, tuple) and it[0] == "Pinning")
        action = next(it[1] for it in sub.items if isinstance(it, tuple) and it[0] == label)
        with pa._uv_area():
            orr._ok(orr.modal.run_action(bpy.context, action))
    return run


def _convert_marking(where, sub):
    def run(_state):
        action = orr.menus.UV_CONVERT.radial[where][1].radial[sub][1]
        with pa._uv_area():
            orr._ok(orr.modal.run_action(bpy.context, action))
    return run


def test_uv_pin_and_loop_rows():
    U = "UV Editor/Select/"
    orr.run_rows([
        ("Invert Pinning", "operators.uv_shells.invert_pins", _uvs_picked, {
            "UV Editor Edit > Invert Pinning": _menu("UV Editor/Edit/Invert Pinning"),
            "Shift+RMB Pinning > Inverse Pinning": _pinning_list("Inverse Pinning"),
            "UV Toolkit Invert Pinning": _in_uv(lambda: bpy.ops.allset.uv_pin_selection(mode='INVERT'))}),
        ("Grow Along Loop on UVs", "operators.select_convert.uv_along_loop", _uvs_picked, {
            "UV Editor Select > Grow Along Loop": _menu(U + "Grow Along Loop"),
            "Select > Grow Along Loop": _menu("Select/Grow Along Loop"),
            "Ctrl+RMB Grow Along Loop": _convert_marking("NE", "N")}),
        ("Shrink Along Loop on UVs", "operators.select_convert.uv_along_loop", _uvs_picked, {
            "UV Editor Select > Shrink Along Loop": _menu(U + "Shrink Along Loop"),
            "Select > Shrink Along Loop": _menu("Select/Shrink Along Loop"),
            "Ctrl+RMB Shrink Along Loop": _convert_marking("NW", "N")}),
    ])
