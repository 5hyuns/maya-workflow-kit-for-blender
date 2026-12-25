"""UV Editor selection commands on a mesh with a UV cut, like Maya: a 4 x 4 plane whose two right face columns sit
0.2 to the right in UV space (one UV piece cut down the middle). Each case picks components in the UV Editor (UV Sync
Selection off), runs the UV Editor Select menu item and compares the new selection.

Keys: "uv <vertex> <u> <v>", "e <a>-<b>" (vertex indices), "f <face>", "v <vertex>"."""
from importlib import import_module

import bmesh
import bpy
from mathutils import Vector

import kit
import test_uv_parity_a_one_rule as pa

compat = import_module(kit.MODULE + ".compat")
uvc = import_module(kit.MODULE + ".operators.uv_components")

# (menu item under UV Editor/Select, what is picked, picked, selection after)
CASES = [
    ('Grow Along Loop', 'uvs of one face',
     ['uv 10 0.0000 0.5000', 'uv 11 0.2500 0.5000', 'uv 5 0.0000 0.2500', 'uv 6 0.2500 0.2500'],
     ['uv 0 0.0000 0.0000', 'uv 1 0.2500 0.0000', 'uv 10 0.0000 0.5000', 'uv 11 0.2500 0.5000', 'uv 12 0.5000 0.5000', 'uv 15 0.0000 0.7500', 'uv 16 0.2500 0.7500', 'uv 5 0.0000 0.2500', 'uv 6 0.2500 0.2500', 'uv 7 0.5000 0.2500']),
    ('Shrink Along Loop', 'uvs of faces row of 3',
     ['uv 10 0.0000 0.5000', 'uv 11 0.2500 0.5000', 'uv 12 0.5000 0.5000', 'uv 12 0.7000 0.5000', 'uv 13 0.9500 0.5000', 'uv 5 0.0000 0.2500', 'uv 6 0.2500 0.2500', 'uv 7 0.5000 0.2500', 'uv 7 0.7000 0.2500', 'uv 8 0.9500 0.2500'],
     []),
    ('Convert Selection > To UV Edge Loop', 'one face',
     ['f 4'],
     ['e 0-1', 'e 0-5', 'e 1-2', 'e 1-6', 'e 10-11', 'e 10-15', 'e 11-12', 'e 11-16', 'e 12-17', 'e 15-20', 'e 16-21', 'e 17-22', 'e 2-7', 'e 20-21', 'e 21-22', 'e 5-10', 'e 5-6', 'e 6-11', 'e 6-7', 'e 7-12']),
    ('Convert Selection > To UV Edge Loop', 'faces 2x2 straddling the cut',
     ['f 10', 'f 5', 'f 6', 'f 9'],
     ['e 1-6', 'e 10-11', 'e 11-12', 'e 11-16', 'e 12-13', 'e 12-17', 'e 13-14', 'e 13-18', 'e 15-16', 'e 16-17', 'e 16-21', 'e 17-18', 'e 17-22', 'e 18-19', 'e 18-23', 'e 2-7', 'e 3-8', 'e 5-6', 'e 6-11', 'e 6-7', 'e 7-12', 'e 7-8', 'e 8-13', 'e 8-9']),
    ('Convert Selection > To UV Edge Loop', 'faces 2x2 left touching the cut',
     ['f 4', 'f 5', 'f 8', 'f 9'],
     ['e 0-1', 'e 0-5', 'e 1-2', 'e 1-6', 'e 10-11', 'e 10-15', 'e 11-12', 'e 11-16', 'e 12-17', 'e 15-16', 'e 15-20', 'e 16-17', 'e 16-21', 'e 17-22', 'e 2-7', 'e 20-21', 'e 21-22', 'e 5-10', 'e 5-6', 'e 6-11', 'e 6-7', 'e 7-12']),
    ('Convert Selection > To UV Shell Border', 'faces 2x2 straddling the cut',
     ['f 10', 'f 5', 'f 6', 'f 9'],
     ['f 0', 'f 1', 'f 11', 'f 12', 'f 13', 'f 14', 'f 15', 'f 2', 'f 3', 'f 4', 'f 7', 'f 8']),
    ('Convert Selection > To UV Perimeter', 'faces 2x2 straddling the cut',
     ['f 10', 'f 5', 'f 6', 'f 9'],
     ['uv 11 0.2500 0.5000', 'uv 13 0.9500 0.5000', 'uv 16 0.2500 0.7500', 'uv 17 0.5000 0.7500', 'uv 17 0.7000 0.7500', 'uv 18 0.9500 0.7500', 'uv 6 0.2500 0.2500', 'uv 7 0.5000 0.2500', 'uv 7 0.7000 0.2500', 'uv 8 0.9500 0.2500']),
    ('Convert Selection > To Vertex Perimeter', 'faces 2x2 straddling the cut',
     ['f 10', 'f 5', 'f 6', 'f 9'],
     ['v 11', 'v 13', 'v 16', 'v 17', 'v 18', 'v 6', 'v 7', 'v 8']),
    ('Convert Selection > To Edge Perimeter', 'faces 2x2 straddling the cut',
     ['f 10', 'f 5', 'f 6', 'f 9'],
     ['e 11-16', 'e 13-18', 'e 16-17', 'e 17-18', 'e 6-11', 'e 6-7', 'e 7-8', 'e 8-13']),
    ('Convert Selection > To Face Perimeter', 'faces 2x2 straddling the cut',
     ['f 10', 'f 5', 'f 6', 'f 9'],
     ['f 10', 'f 5', 'f 6', 'f 9']),
    ('Convert Selection > To Contained Edges', 'vertices 3x3',
     ['v 10', 'v 11', 'v 12', 'v 15', 'v 16', 'v 17', 'v 5', 'v 6', 'v 7'],
     ['e 10-11', 'e 10-15', 'e 11-12', 'e 11-16', 'e 12-17', 'e 15-16', 'e 16-17', 'e 5-10', 'e 5-6', 'e 6-11', 'e 6-7', 'e 7-12']),
    ('Convert Selection > To Face Path', 'faces 2x2 straddling the cut',
     ['f 10', 'f 5', 'f 6', 'f 9'],
     ['f 1', 'f 10', 'f 11', 'f 13', 'f 14', 'f 2', 'f 4', 'f 5', 'f 6', 'f 7', 'f 8', 'f 9']),
]


def _plane():
    """5 x 5 points, vertex = row * 5 + column; faces row by row; UV u = column / 4 (+ 0.2 on the right half)."""
    me = bpy.data.meshes.new("pPlane1")
    bm = bmesh.new()
    vs = [bm.verts.new(Vector((c - 2.0, r - 2.0, 0.0))) for r in range(5) for c in range(5)]
    uv = bm.loops.layers.uv.new("map1")
    for r in range(4):
        for c in range(4):
            ids = (r * 5 + c, r * 5 + c + 1, r * 5 + c + 6, r * 5 + c + 5)
            f = bm.faces.new([vs[i] for i in ids])
            shift = 0.2 if c >= 2 else 0.0
            for lp, (dc, dr) in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
                lp[uv].uv = ((c + dc) * 0.25 + shift, (r + dr) * 0.25)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("pPlane1", me)
    bpy.context.collection.objects.link(ob)
    return ob


def _uv_key(lp, uv):
    return "uv %d %.4f %.4f" % (lp.vert.index, round(lp[uv].uv.x, 4) + 0.0, round(lp[uv].uv.y, 4) + 0.0)


def _edge_key(e):
    return "e %d-%d" % tuple(sorted(v.index for v in e.verts))


def _selection(ob):
    bm = pa._bm(ob)
    uv = bm.loops.layers.uv.active
    ts = bpy.context.scene.tool_settings
    if not ts.use_uv_select_sync:
        return {_uv_key(lp, uv) for f in bm.faces if f.select for lp in f.loops if compat.uv_vert_selected(lp, uv)}
    sv, se, sf = ts.mesh_select_mode
    if sf and not sv and not se:
        return {"f %d" % f.index for f in bm.faces if f.select}
    if se and not sv:
        return {_edge_key(e) for e in bm.edges if e.select}
    return {"v %d" % v.index for v in bm.verts if v.select}


def _pick(ob, keys):
    mode = {"f": "FACE", "e": "EDGE", "v": "VERT", "uv": "UV"}[keys[0].split()[0]]
    pa._edit(ob, mode)
    if mode == "UV":
        with pa._uv_area():
            uvc.set_component(bpy.context, 'UV')
    bm = pa._bm(ob)
    uv = bm.loops.layers.uv.active
    want = set(keys)
    if mode == "UV":
        for f in bm.faces:
            for lp in f.loops:
                compat.set_uv_vert_selected(lp, uv, _uv_key(lp, uv) in want)
        for f in bm.faces:
            for lp in f.loops:
                compat.set_uv_edge_selected(lp, uv, _uv_key(lp, uv) in want and _uv_key(lp.link_loop_next, uv) in want)
    else:
        for el in (*bm.verts, *bm.edges, *bm.faces):
            el.select = False
        for el in {"FACE": bm.faces, "EDGE": bm.edges, "VERT": bm.verts}[mode]:
            key = "f %d" % el.index if mode == "FACE" else "v %d" % el.index if mode == "VERT" else _edge_key(el)
            if key in want:
                el.select_set(True)
        bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data)


def _run(item, before):
    pa._clear()
    ob = _plane()
    _pick(ob, before)
    assert _selection(ob) == set(before)
    with pa._uv_area():
        assert bpy.ops.allset.menu_item(item="UV Editor/Select/" + item.replace(" > ", "/")) == {'FINISHED'}
    got = _selection(ob)
    bpy.ops.object.mode_set(mode='OBJECT')
    return got


def _check(names):
    bad = []
    for item, what, before, after in CASES:
        if item.split(" > ")[-1] in names:
            got = _run(item, before)
            if got != set(after):
                bad.append((item, what, sorted(got - set(after)), sorted(set(after) - got)))
    assert not bad, bad


def test_grow_and_shrink_along_loop_on_uvs_stop_at_a_uv_cut():
    _check({"Grow Along Loop", "Shrink Along Loop"})


def test_uv_edge_loop_walks_the_cut_and_goes_round_the_open_border():
    _check({"To UV Edge Loop"})


def test_perimeter_shell_border_contained_and_path_conversions():
    _check({"To UV Shell Border", "To UV Perimeter", "To Vertex Perimeter", "To Edge Perimeter",
            "To Face Perimeter", "To Contained Edges", "To Face Path"})


def _pinned(ob):
    bm = pa._bm(ob)
    uv = bm.loops.layers.uv.active
    return {_uv_key(lp, uv) for f in bm.faces for lp in f.loops if lp[uv].pin_uv}


def test_invert_pinning_flips_every_uv_of_the_mesh():
    """Like Maya: Invert Pinning ignores the pick; Unpin Selection unpins only the picked UVs."""
    pa._clear()
    ob = _plane()
    corner = ["uv 0 0.0000 0.0000", "uv 1 0.2500 0.0000", "uv 5 0.0000 0.2500", "uv 6 0.2500 0.2500"]
    _pick(ob, corner)
    with pa._uv_area():
        assert bpy.ops.allset.menu_item(item="UV Editor/Edit/Pin Selection") == {'FINISHED'}
    assert _pinned(ob) == set(corner)
    everything = _selection_all(ob)
    _pick(ob, ["uv 12 0.5000 0.5000", "uv 7 0.5000 0.2500"])
    with pa._uv_area():
        assert bpy.ops.allset.menu_item(item="UV Editor/Edit/Invert Pinning") == {'FINISHED'}
    assert _pinned(ob) == everything - set(corner)
    _pick(ob, corner + ["uv 2 0.5000 0.0000", "uv 7 0.5000 0.2500"])
    with pa._uv_area():
        assert bpy.ops.allset.menu_item(item="UV Editor/Edit/Unpin Selection") == {'FINISHED'}
    assert _pinned(ob) == everything - set(corner) - {"uv 2 0.5000 0.0000", "uv 7 0.5000 0.2500"}


def _selection_all(ob):
    bm = pa._bm(ob)
    uv = bm.loops.layers.uv.active
    return {_uv_key(lp, uv) for f in bm.faces for lp in f.loops}
