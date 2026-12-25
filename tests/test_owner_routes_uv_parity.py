"""Owner rows (see tests/test_owner_routes.py) for UV Editor selection and sewing: Grow / Shrink on UVs go through
operators.component.uv_grow / uv_shrink (the main Select menu's Grow / Shrink, the UV Editor's menu, the > / < keys,
the Ctrl+RMB marking menu), the UV Editor's Convert Selection through operators.select_convert.uv_convert, Select All /
Inverse on objects through operators.select_all, and every sew (the menu, Shift+S, the 3D Cut and Sew tool) through
operators.uv_tools.sew."""

from importlib import import_module

import bmesh
import bpy

import kit
import test_owner_routes as orr
import test_uv_parity_a_one_rule as pa

cut_sew = import_module(kit.MODULE + ".operators.cut_sew")


def _uv_picked():
    pa._clear()
    ob = pa._grid()
    pa._edit(ob, 'UV')
    pa._pick_uvs(ob, pa._block(pa.L, (0.25, 0.5, 0.75)))
    return ob


def _two_objects():
    pa._clear()
    a, b = pa._grid("pA"), pa._grid("pB", loc=(6.0, 0.0))
    for o in (a, b):
        o.select_set(o is a)
    bpy.context.view_layer.objects.active = a
    return a


def _in_uv(fn):
    def run(state):
        with pa._uv_area():
            return orr._ok(fn(state))
    return run


def _menu(path):
    return _in_uv(lambda _s: bpy.ops.allset.menu_item(item=path))


def _marking(where, sub):
    def run(_state):
        menu = orr.menus.UV_CONVERT
        action = menu.radial[where][1].radial[sub][1]
        with pa._uv_area():
            orr._ok(orr.modal.run_action(bpy.context, action))
    return run


def _key(key):
    def run(_state):
        km = kit.maya_kc().keymaps["UV Editor"]
        k = next(k for k in km.keymap_items if k.active and k.type == key and k.shift and not k.ctrl and not k.alt)
        with pa._uv_area():
            orr._ok(orr._op(k.idname, 'EXEC_DEFAULT', **orr._props(k)))
    return run


def _cut_edge_picked():
    ob = pa._two_faces(90)
    pa._edit(ob, 'EDGE')
    bm = pa._bm(ob)
    for e in bm.edges:
        e.select_set(all(abs(v.co.x) < 1e-6 for v in e.verts))
    bmesh.update_edit_mesh(ob.data)
    return ob


def _tool_sew(ob):
    bm = pa._bm(ob)
    uv = bm.loops.layers.uv.active
    cut_sew.apply(bm, uv, [e for e in bm.edges if e.select], "SEW")
    bmesh.update_edit_mesh(ob.data)


def test_uv_editor_selection_and_sew_rows():
    U = "UV Editor/Select/"
    orr.run_rows([
        ("Grow UVs", "operators.component.uv_grow", _uv_picked, {
            "UV Editor Select > Grow": _menu(U + "Grow"),
            "Select > Grow": _menu("Select/Grow"),
            "> key": _key('PERIOD'),
            "Ctrl+RMB Grow": _marking("NE", "NE")}),
        ("Shrink UVs", "operators.component.uv_shrink", _uv_picked, {
            "UV Editor Select > Shrink": _menu(U + "Shrink"),
            "Select > Shrink": _menu("Select/Shrink"),
            "< key": _key('COMMA'),
            "Ctrl+RMB Shrink": _marking("NW", "NW")}),
        ("Convert UVs to faces", "operators.select_convert.uv_convert", _uv_picked, {
            "UV Editor Convert Selection > To Faces": _menu(U + "Convert Selection/To Faces"),
            "Ctrl+RMB To Faces": _marking("S", "S")}),
        ("Select All objects", "operators.select_all.select_all", _two_objects, {
            "UV Editor Select > All": _menu(U + "All"),
            "Select > All": _menu("Select/All")}),
        ("Invert the object selection", "operators.select_all.invert_selection", _two_objects, {
            "UV Editor Select > Inverse": _menu(U + "Inverse"),
            "Select > Inverse": _menu("Select/Inverse")}),
        ("Sew UV edges", "operators.uv_tools.sew", _cut_edge_picked, {
            "UV Editor Cut/Sew > Sew": _menu("UV Editor/Cut/Sew/Sew"),
            "UV > Sew UV Edges": _menu("UV/Sew UV Edges"),
            "Shift+S": _key('S'),
            "3D Cut and Sew tool Ctrl+click": _tool_sew}),
    ])
