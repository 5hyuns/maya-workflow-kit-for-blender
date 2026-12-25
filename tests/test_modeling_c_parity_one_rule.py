"""Modeling results the way Maya gives them: the script command ``delete`` on mesh components deletes them like the
Delete key; Mesh > Triangulate on picked faces puts each face's triangles in its place; Edit Mesh > Detach keeps
every point (edge) it leaves picked; Edit Mesh > Merge on an object merges within 0.01; Mesh > Unsmooth works on an
object; Bridge on one closed border loop fills it; Flip Triangle Edge turns the diagonal; Height Baseline and Create
UVs of the primitives. Points are given in Maya's axes (x, y up, z)."""
from importlib import import_module

import bmesh
import bpy

import kit

ph = import_module(kit.MODULE + ".operators.prim_history")
ps = import_module(kit.MODULE + ".operators.prim_shapes")
cmds = import_module(kit.MODULE + ".command_line.cmds_shim")

PLANE = {"width": 2.0, "height": 2.0, "subdivisionsWidth": 2, "subdivisionsHeight": 2}


def _fresh(kind, values=None):
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    ob = ph.create_object(bpy.context, kind, values or {})
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    return ob


def _bm(ob):
    if ob.mode == 'EDIT':
        bm = bmesh.from_edit_mesh(ob.data)
    else:
        bm = bmesh.new()
        bm.from_mesh(ob.data)
    bm.verts.index_update()
    bm.edges.index_update()
    bm.faces.index_update()
    return bm


def _state(ob):
    bm = _bm(ob)
    return {"n": (len(bm.verts), len(bm.edges), len(bm.faces)),
            "pts": [(round(v.co.x, 4), round(v.co.z, 4), round(-v.co.y, 4)) for v in bm.verts],
            "faces": [[v.index for v in f.verts] for f in bm.faces],
            "verts": sorted(v.index for v in bm.verts if v.select),
            "edges": sorted(tuple(sorted(v.index for v in e.verts)) for e in bm.edges if e.select),
            "picked faces": [f.index for f in bm.faces if f.select]}


def _pick(ob, mode, verts=(), edges=(), faces=()):
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.context.tool_settings.mesh_select_mode = (mode == 'VERT', mode == 'EDGE', mode == 'FACE')
    bm = bmesh.from_edit_mesh(ob.data)
    for seq in (bm.verts, bm.edges, bm.faces):
        for el in seq:
            el.select = False
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    for i in verts:
        bm.verts[i].select = True
    for pair in edges:
        next(e for e in bm.edges if {v.index for v in e.verts} == set(pair)).select = True
    for i in faces:
        bm.faces[i].select = True
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data)


def _cycle(face):
    k = face.index(min(face))
    return tuple(face[k:] + face[:k])


def _same_faces(a, b):
    return [_cycle(f) for f in a] == [_cycle(f) for f in b]


# --- delete on components -----------------------------------------------------------------------------------------

# component -> (points, edges, faces) and the faces after, on a 2 x 2 plane
DELETE = {
    "pPlane1.f[0]": ((8, 10, 3), [[0, 1, 4, 3], [2, 3, 6, 5], [3, 4, 7, 6]]),
    "pPlane1.vtx[0]": ((8, 11, 4), [[2, 0, 3], [0, 1, 4, 3], [2, 3, 6, 5], [3, 4, 7, 6]]),
}
KEPT = ("pPlane1.vtx[4]", "pPlane1.vtx[1]")          # an inner point and a border point with three edges stay


def test_delete_command_deletes_components_like_the_delete_key():
    for name, (counts, faces) in DELETE.items():
        ob = _fresh('PLANE', PLANE)
        assert ob.name == "pPlane1"
        cmds.delete(name)
        s = _state(ob)
        assert s["n"] == counts and _same_faces(s["faces"], faces), (name, s)
    for name in KEPT:
        ob = _fresh('PLANE', PLANE)
        cmds.delete(name)
        assert _state(ob)["n"] == (9, 12, 4), name
    # an inner edge goes, its faces merge and every point stays; a border edge stays; two inner edges at once
    ob = _fresh('PLANE', PLANE)
    edge = next(e.index for e in _bm(ob).edges if {v.index for v in e.verts} == {4, 5})
    cmds.delete(f"pPlane1.e[{edge}]")
    s = _state(ob)
    assert s["n"] == (9, 11, 3) and sorted(map(len, s["faces"])) == [4, 4, 6], s
    ob = _fresh('PLANE', PLANE)
    border = next(e.index for e in _bm(ob).edges if {v.index for v in e.verts} == {0, 1})
    cmds.delete(f"pPlane1.e[{border}]")
    assert _state(ob)["n"] == (9, 12, 4)
    ob = _fresh('PLANE', PLANE)
    pair = [e.index for e in _bm(ob).edges if {v.index for v in e.verts} in ({4, 5}, {4, 7})]
    cmds.delete([f"pPlane1.e[{i}]" for i in pair])
    s = _state(ob)
    assert s["n"] == (9, 10, 2) and sorted(map(len, s["faces"])) == [4, 8], s
    # the same as the Delete key with those components picked
    ob = _fresh('PLANE', PLANE)
    _pick(ob, 'FACE', faces=[0])
    assert bpy.ops.allset.delete_components() == {'FINISHED'}
    bpy.ops.object.mode_set(mode='OBJECT')
    by_key = _state(ob)
    ob = _fresh('PLANE', PLANE)
    cmds.delete("pPlane1.f[0]")
    assert _state(ob)["faces"] == by_key["faces"]


def test_delete_command_in_component_mode_and_whole_objects_still_work():
    ob = _fresh('PLANE', PLANE)
    bpy.ops.object.mode_set(mode='EDIT')
    cmds.delete("pPlane1.f[0:1]")
    assert _state(ob)["n"][2] == 2 and ob.mode == 'EDIT'
    bpy.ops.object.mode_set(mode='OBJECT')
    cmds.delete("pPlane1")
    assert "pPlane1" not in bpy.data.objects


# --- Triangulate, Detach, Flip Triangle Edge, Bridge -------------------------------------------------------------

def test_triangulate_picked_faces_keep_their_place():
    ob = _fresh('PLANE', PLANE)
    _pick(ob, 'FACE', faces=[0, 3])
    assert bpy.ops.allset.menu_item(item="Mesh/Triangulate") == {'FINISHED'}
    s = _state(ob)
    assert s["faces"] == [[0, 1, 3], [3, 1, 4], [1, 2, 5, 4], [3, 4, 7, 6], [4, 5, 7], [7, 5, 8]], s["faces"]
    assert s["picked faces"] == [0, 1, 4, 5]


def test_detach_keeps_every_point_and_edge_it_leaves_picked():
    ob = _fresh('PLANE', PLANE)
    _pick(ob, 'VERT', verts=[4])
    assert bpy.ops.allset.menu_item(item="Edit Mesh/Detach") == {'FINISHED'}
    s = _state(ob)
    assert s["n"] == (12, 16, 4) and s["verts"] == [4, 9, 10, 11], s
    ob = _fresh('PLANE', PLANE)
    _pick(ob, 'VERT', verts=[1])
    bpy.ops.allset.menu_item(item="Edit Mesh/Detach")
    s = _state(ob)
    assert s["n"] == (10, 13, 4) and s["faces"][0] == [0, 9, 4, 3] and s["verts"] == [1, 9], s
    ob = _fresh('PLANE', PLANE)
    _pick(ob, 'EDGE', edges=[(4, 5)])
    bpy.ops.allset.menu_item(item="Edit Mesh/Detach")
    s = _state(ob)
    assert s["n"] == (10, 13, 4) and s["faces"][1] == [1, 2, 9, 4], s
    assert s["edges"] == [(4, 5), (4, 9)], s["edges"]
    ob = _fresh('PLANE', PLANE)
    _pick(ob, 'EDGE', edges=[(4, 5), (4, 7)])
    bpy.ops.allset.menu_item(item="Edit Mesh/Detach")
    s = _state(ob)
    assert s["n"] == (12, 14, 4) and len(s["edges"]) == 4, s


def test_flip_triangle_edge_turns_the_diagonal():
    ob = _fresh('PLANE', {"width": 2.0, "height": 2.0, "subdivisionsWidth": 1, "subdivisionsHeight": 1})
    bpy.ops.object.mode_set(mode='EDIT')
    bm = bmesh.from_edit_mesh(ob.data)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bmesh.update_edit_mesh(ob.data)
    diag = [tuple(v.index for v in e.verts) for e in bm.edges if len(e.link_faces) == 2]
    assert sorted(diag[0]) == [1, 2]
    _pick(ob, 'EDGE', edges=diag)
    assert bpy.ops.allset.menu_item(item="Edit Mesh/Flip Triangle Edge") == {'FINISHED'}
    s = _state(ob)
    assert s["n"] == (4, 5, 2) and _same_faces(s["faces"], [[2, 0, 3], [3, 0, 1]]), s
    assert s["edges"] == [(0, 3)]


def test_bridge_on_one_closed_border_loop_fills_it():
    ob = _fresh('CYLINDER', {"radius": 1.0, "height": 2.0, "subdivisionsAxis": 8, "subdivisionsHeight": 1,
                             "subdivisionsCaps": 0})
    bpy.ops.object.mode_set(mode='EDIT')
    bm = bmesh.from_edit_mesh(ob.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if len(f.verts) != 4], context='FACES_ONLY')
    bmesh.update_edit_mesh(ob.data)
    top = [tuple(v.index for v in e.verts) for e in bm.edges if e.is_boundary and e.verts[0].co.z > 0.5]
    _pick(ob, 'EDGE', edges=top)
    assert bpy.ops.allset.menu_item(item="Edit Mesh/Bridge") == {'FINISHED'}
    s = _state(ob)
    assert s["n"] == (16, 24, 9) and _cycle(s["faces"][8]) == (8, 9, 10, 11, 12, 13, 14, 15), s


# --- Merge and Unsmooth on an object ---------------------------------------------------------------------------------

def _two_plates(gap):
    a = _fresh('PLANE', {"subdivisionsWidth": 1, "subdivisionsHeight": 1})
    b = ph.create_object(bpy.context, 'PLANE', {"subdivisionsWidth": 1, "subdivisionsHeight": 1})
    b.location.x = 1.0 + gap
    for o in (a, b):
        o.select_set(True)
    bpy.context.view_layer.objects.active = a
    bpy.ops.object.join()
    bpy.ops.object.transform_apply(location=True)
    return bpy.context.object


def test_merge_on_an_object_merges_points_within_its_threshold():
    for gap, counts in ((0.0, (6, 7, 2)), (0.00005, (6, 7, 2)), (0.005, (6, 7, 2)), (0.05, (8, 8, 2))):
        _two_plates(gap)
        assert bpy.ops.allset.menu_item(item="Edit Mesh/Merge") == {'FINISHED'}
        ob = bpy.context.object
        s = _state(ob)
        assert s["n"] == counts and ob.mode == 'OBJECT', (gap, s["n"], ob.mode)
        if gap == 0.005:
            assert sorted({p[0] for p in s["pts"]}) == [-0.5, 0.5025, 1.505], s["pts"]


def test_unsmooth_on_an_object():
    _fresh('CUBE', {"width": 2.0, "height": 2.0, "depth": 2.0})
    assert bpy.ops.allset.menu_item(item="Mesh/Smooth") == {'FINISHED'}
    assert _state(bpy.context.object)["n"] == (26, 48, 24)
    assert bpy.ops.allset.menu_item(item="Mesh/Unsmooth") == {'FINISHED'}
    ob = bpy.context.object
    s = _state(ob)
    assert s["n"] == (8, 12, 6) and ob.mode == 'OBJECT', (s["n"], ob.mode)
    assert all(abs(abs(c) - 0.5556) < 1e-4 for p in s["pts"] for c in p), s["pts"]


# --- Height Baseline and Create UVs ----------------------------------------------------------------------------------

def _box(node, **attrs):
    vs = ps.build(node, {**ps.defaults(node), **attrs}).verts
    return [round(min(v[k] for v in vs), 5) for k in range(3)] + [round(max(v[k] for v in vs), 5) for k in range(3)]


def _uv_box(node, value):
    m = ps.build(node, {**ps.defaults(node), "createUVs": value})
    uv = [c for f in (m.uvs or []) for c in f]
    if not uv:
        return None
    return [round(min(u for u, _ in uv), 5), round(max(u for u, _ in uv), 5),
            round(min(v for _, v in uv), 5), round(max(v for _, v in uv), 5)]


def test_height_baseline_like_maya():
    want = {"polyCube": {-1: [-0.5, 0.0, -0.5, 0.5, 1.0, 0.5], 1: [-0.5, -1.0, -0.5, 0.5, 0.0, 0.5]},
            "polySphere": {-1: [-1.0, 0.0, -1.0, 1.0, 2.0, 1.0], 1: [-1.0, -2.0, -1.0, 1.0, 0.0, 1.0]},
            "polyCone": {-1: [-1.0, 0.0, -1.0, 1.0, 2.0, 1.0], 1: [-1.0, -2.0, -1.0, 1.0, 0.0, 1.0]},
            "polyCylinder": {-1: [-1.0, 0.0, -1.0, 1.0, 2.0, 1.0], 1: [-1.0, -2.0, -1.0, 1.0, 0.0, 1.0]},
            "polyPlane": {-1: [-0.5, 0.0, -1.0, 0.5, 0.0, 0.0], 1: [-0.5, 0.0, 0.0, 0.5, 0.0, 1.0]},
            "polyDisc": {-1: [-1.0, 0.0, -2.0, 1.0, 0.0, 0.0], 1: [-1.0, 0.0, 0.0, 1.0, 0.0, 2.0]}}
    for node, rows in want.items():
        for hb, box in rows.items():
            assert _box(node, heightBaseline=float(hb)) == box, (node, hb, _box(node, heightBaseline=float(hb)))
    for node, (lo, hi) in {"polyTorus": (-0.5, 0.5), "polyGear": (-0.5, 0.5)}.items():
        for hb in (-1, 1):
            b = _box(node, heightBaseline=float(hb))
            assert (b[1], b[4]) == (lo - hb * 0.5, hi - hb * 0.5), (node, hb, b)


def test_create_uvs_like_maya():
    assert _uv_box("polyCube", 1) == [-1.0, 2.0, 0.0, 4.0]
    assert _uv_box("polyCube", 2) == [0.0, 1.0, 0.0, 1.0]
    assert _uv_box("polyCube", 3) == [0.0, 1.0, 0.0, 1.0]
    assert _uv_box("polyCone", 1) == [0.0, 1.0, -1.0, 1.0]
    assert _uv_box("polyCone", 2) == [0.0, 1.00188, 0.0, 1.0]
    assert _uv_box("polyCone", 3) == [0.25, 0.75, 0.0, 1.0]
    assert _uv_box("polyCylinder", 1) == [0.0, 1.0, -1.0, 2.0]
    assert _uv_box("polyCylinder", 2) == [0.0, 1.00188, 0.0, 1.0]
    assert _uv_box("polyCylinder", 3) == [0.34375, 0.65625, 0.0, 1.0]
    assert _uv_box("polyPlane", 1) == [0.0, 1.0, 0.0, 1.0]
    for node, top in {"polySphere": 2, "polyPlane": 2, "polyCylinder": 3, "polyCone": 3}.items():
        assert ps.clamp(node, "createUVs", 9) == top, node
