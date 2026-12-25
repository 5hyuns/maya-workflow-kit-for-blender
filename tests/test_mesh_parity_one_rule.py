"""Mesh modeling results like Maya's. Edit Mesh > Detach numbers its points like Maya (points: each detached point
stays with one face and the other faces get new points from the end of the mesh in the order of the faces around
it; edges: around each split point the faces with the highest face number keep it and the others get new points
face by face); polyPlane and polySphere number their edges like Maya. Mesh > Cleanup makes the triangles of
Mesh > Triangulate in the face's place and shows them picked; with its start options it finds nothing. Edit Mesh >
Flip asks for the seam edge like Symmetrize, then the selected points and their counterparts trade places."""
from importlib import import_module

import bmesh
import bpy

import kit

ph = import_module(kit.MODULE + ".operators.prim_history")

PLANE43 = {"width": 4.0, "height": 3.0, "subdivisionsWidth": 4, "subdivisionsHeight": 3}

# (case, primitive, its values, picked points, faces after)
VERTS = [
    ('plane3 vtx 5', 'PLANE', {'width': 3.0, 'height': 3.0, 'subdivisionsWidth': 3, 'subdivisionsHeight': 3}, [5],
     [[0,1,17,4],[1,2,6,18],[2,3,7,6],[4,5,9,8],[16,6,10,9],[6,7,11,10],[8,9,13,12],[9,10,14,13],[10,11,15,14]]),
    ('plane3 vtx 10 5 6', 'PLANE', {'width': 3.0, 'height': 3.0, 'subdivisionsWidth': 3, 'subdivisionsHeight': 3}, [5, 6, 10],
     [[0,1,17,4],[1,2,20,18],[2,3,7,21],[4,5,9,8],[16,6,23,9],[19,7,11,24],[8,9,13,12],[9,10,14,13],[22,11,15,14]]),
    ('plane3 vtx 1', 'PLANE', {'width': 3.0, 'height': 3.0, 'subdivisionsWidth': 3, 'subdivisionsHeight': 3}, [1],
     [[0,16,5,4],[1,2,6,5],[2,3,7,6],[4,5,9,8],[5,6,10,9],[6,7,11,10],[8,9,13,12],[9,10,14,13],[10,11,15,14]]),
    ('plane3 vtx 4', 'PLANE', {'width': 3.0, 'height': 3.0, 'subdivisionsWidth': 3, 'subdivisionsHeight': 3}, [4],
     [[0,1,5,4],[1,2,6,5],[2,3,7,6],[16,5,9,8],[5,6,10,9],[6,7,11,10],[8,9,13,12],[9,10,14,13],[10,11,15,14]]),
    ('cube vtx 0', 'CUBE', {'width': 2.0, 'height': 2.0, 'depth': 2.0}, [0],
     [[9,1,3,2],[2,3,5,4],[4,5,7,6],[6,7,1,8],[1,7,5,3],[6,0,2,4]]),
    ('cube vtx 7', 'CUBE', {'width': 2.0, 'height': 2.0, 'depth': 2.0}, [7],
     [[0,1,3,2],[2,3,5,4],[4,5,9,6],[6,7,1,0],[1,8,5,3],[6,0,2,4]]),
    ('plane43 vtx 6', 'PLANE', {'width': 4.0, 'height': 3.0, 'subdivisionsWidth': 4, 'subdivisionsHeight': 3}, [6],
     [[0,1,21,5],[1,2,7,22],[2,3,8,7],[3,4,9,8],[5,6,11,10],[20,7,12,11],[7,8,13,12],[8,9,14,13],[10,11,16,15],[11,12,17,16],[12,13,18,17],[13,14,19,18]]),
    ('plane43 vtx 13', 'PLANE', {'width': 4.0, 'height': 3.0, 'subdivisionsWidth': 4, 'subdivisionsHeight': 3}, [13],
     [[0,1,6,5],[1,2,7,6],[2,3,8,7],[3,4,9,8],[5,6,11,10],[6,7,12,11],[7,8,21,12],[8,9,14,22],[10,11,16,15],[11,12,17,16],[12,13,18,17],[20,14,19,18]]),
    ('sphere vtx 0', 'SPHERE', {'radius': 1.0, 'subdivisionsAxis': 6, 'subdivisionsHeight': 4}, [0],
     [[21,1,7,6],[1,2,8,7],[2,3,9,8],[3,4,10,9],[4,5,11,10],[5,22,6,11],[6,7,13,12],[7,8,14,13],[8,9,15,14],[9,10,16,15],[10,11,17,16],[11,6,12,17],[1,20,18],[2,1,18],[3,2,18],[4,3,18],[5,4,18],[0,5,18],[12,13,19],[13,14,19],[14,15,19],[15,16,19],[16,17,19],[17,12,19]]),
    ('sphere vtx 18', 'SPHERE', {'radius': 1.0, 'subdivisionsAxis': 6, 'subdivisionsHeight': 4}, [18],
     [[0,1,7,6],[1,2,8,7],[2,3,9,8],[3,4,10,9],[4,5,11,10],[5,0,6,11],[6,7,13,12],[7,8,14,13],[8,9,15,14],[9,10,16,15],[10,11,17,16],[11,6,12,17],[1,0,24],[2,1,23],[3,2,22],[4,3,21],[5,4,18],[0,5,20],[12,13,19],[13,14,19],[14,15,19],[15,16,19],[16,17,19],[17,12,19]]),
    ('sphere vtx 19', 'SPHERE', {'radius': 1.0, 'subdivisionsAxis': 6, 'subdivisionsHeight': 4}, [19],
     [[0,1,7,6],[1,2,8,7],[2,3,9,8],[3,4,10,9],[4,5,11,10],[5,0,6,11],[6,7,13,12],[7,8,14,13],[8,9,15,14],[9,10,16,15],[10,11,17,16],[11,6,12,17],[1,0,18],[2,1,18],[3,2,18],[4,3,18],[5,4,18],[0,5,18],[12,13,21],[13,14,22],[14,15,23],[15,16,24],[16,17,19],[17,12,20]]),
    ('cyl vtx 0', 'CYLINDER', {'radius': 1.0, 'height': 2.0, 'subdivisionsAxis': 6, 'subdivisionsHeight': 1, 'subdivisionsCaps': 1}, [0],
     [[15,1,7,6],[1,2,8,7],[2,3,9,8],[3,4,10,9],[4,5,11,10],[5,16,6,11],[1,14,12],[2,1,12],[3,2,12],[4,3,12],[5,4,12],[0,5,12],[6,7,13],[7,8,13],[8,9,13],[9,10,13],[10,11,13],[11,6,13]]),
    ('cyl vtx 12', 'CYLINDER', {'radius': 1.0, 'height': 2.0, 'subdivisionsAxis': 6, 'subdivisionsHeight': 1, 'subdivisionsCaps': 1}, [12],
     [[0,1,7,6],[1,2,8,7],[2,3,9,8],[3,4,10,9],[4,5,11,10],[5,0,6,11],[1,0,18],[2,1,17],[3,2,16],[4,3,15],[5,4,12],[0,5,14],[6,7,13],[7,8,13],[8,9,13],[9,10,13],[10,11,13],[11,6,13]]),
    ('cyl vtx 13', 'CYLINDER', {'radius': 1.0, 'height': 2.0, 'subdivisionsAxis': 6, 'subdivisionsHeight': 1, 'subdivisionsCaps': 1}, [13],
     [[0,1,7,6],[1,2,8,7],[2,3,9,8],[3,4,10,9],[4,5,11,10],[5,0,6,11],[1,0,12],[2,1,12],[3,2,12],[4,3,12],[5,4,12],[0,5,12],[6,7,15],[7,8,16],[8,9,17],[9,10,18],[10,11,13],[11,6,14]]),
]

# (case, primitive, its values, picked edges as point pairs, faces after)
EDGES = [
    ('plane3 e T at 5', 'PLANE', {'width': 3.0, 'height': 3.0, 'subdivisionsWidth': 3, 'subdivisionsHeight': 3}, [(4, 5), (5, 6), (5, 9)],
     [[0,1,17,16],[1,2,6,17],[2,3,7,6],[4,18,9,8],[5,6,10,9],[6,7,11,10],[8,9,13,12],[9,10,14,13],[10,11,15,14]]),
    ('plane3 e all inner', 'PLANE', {'width': 3.0, 'height': 3.0, 'subdivisionsWidth': 3, 'subdivisionsHeight': 3}, [(1, 5), (2, 6), (4, 5), (5, 6), (5, 9), (6, 7), (6, 10), (8, 9), (9, 10), (9, 13), (10, 11), (10, 14)],
     [[0,16,17,18],[1,19,20,21],[2,3,23,22],[4,24,25,26],[5,27,28,29],[6,7,31,30],[8,32,33,12],[9,34,35,13],[10,11,15,14]]),
    ('plane3 e chain3', 'PLANE', {'width': 3.0, 'height': 3.0, 'subdivisionsWidth': 3, 'subdivisionsHeight': 3}, [(1, 5), (5, 9), (9, 13)],
     [[0,16,17,4],[1,2,6,5],[2,3,7,6],[4,17,18,8],[5,6,10,9],[6,7,11,10],[8,18,19,12],[9,10,14,13],[10,11,15,14]]),
    ('plane3 e two at 9', 'PLANE', {'width': 3.0, 'height': 3.0, 'subdivisionsWidth': 3, 'subdivisionsHeight': 3}, [(8, 9), (9, 10)],
     [[0,1,5,4],[1,2,6,5],[2,3,7,6],[4,5,17,16],[5,6,10,17],[6,7,11,10],[8,9,13,12],[9,10,14,13],[10,11,15,14]]),
    ('cube e corner3', 'CUBE', {'width': 2.0, 'height': 2.0, 'depth': 2.0}, [(0, 1), (0, 2), (6, 0)],
     [[8,1,3,2],[2,3,5,4],[4,5,7,6],[6,7,1,9],[1,7,5,3],[6,0,2,4]]),
    ('cube e e5 e11', 'CUBE', {'width': 2.0, 'height': 2.0, 'depth': 2.0}, [(1, 3), (7, 1)],
     [[0,8,3,2],[2,3,5,4],[4,5,7,6],[6,7,8,0],[1,7,5,3],[6,0,2,4]]),
]


def _fresh(kind, values):
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    ob = ph.create_object(bpy.context, kind, values)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    return ob


def _pick(ob, mode, verts=(), edges=()):
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.context.tool_settings.mesh_select_mode = (mode == 'VERT', mode == 'EDGE', False)
    bm = bmesh.from_edit_mesh(ob.data)
    for seq in (bm.verts, bm.edges, bm.faces):
        for el in seq:
            el.select = False
    bm.verts.ensure_lookup_table()
    for i in verts:
        bm.verts[i].select = True
    for pair in edges:
        next(e for e in bm.edges if {v.index for v in e.verts} == set(pair)).select = True
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data)


def _faces(ob):
    bm = bmesh.from_edit_mesh(ob.data)
    bm.verts.index_update()
    return [[v.index for v in f.verts] for f in bm.faces]


def _run(rows, mode):
    bad = []
    for name, kind, values, picked, want in rows:
        ob = _fresh(kind, values)
        if mode == 'VERT':
            _pick(ob, mode, verts=picked)
        else:
            _pick(ob, mode, edges=picked)
        assert bpy.ops.allset.menu_item(item="Edit Mesh/Detach") == {'FINISHED'}, name
        got = _faces(ob)
        if got != want:
            bad.append((name, got))
    return bad


def test_detach_points_numbered_like_maya():
    bad = _run(VERTS, 'VERT')
    assert not bad, bad


def test_detach_edges_numbered_like_maya():
    bad = _run(EDGES, 'EDGE')
    assert not bad, bad


def test_plane_edges_numbered_like_maya():
    ob = _fresh('PLANE', PLANE43)
    pairs = [tuple(e.vertices) for e in ob.data.edges]
    assert pairs == sorted(pairs) and all(a < b for a, b in pairs), pairs
    assert len(pairs) == 31


# --- Mesh > Cleanup -------------------------------------------------------------------------------------------

SIX = [[0, 1, 4, 3], [2, 5, 4, 1, 10, 11], [3, 4, 7, 6], [4, 5, 8, 7], [6, 7, 10, 9], [7, 8, 11, 10], [9, 10, 1, 0],
       [2, 11, 8, 5], [9, 0, 3, 6]]


def _six_sided():
    """A 2-wide cube whose face 1 has six corners (its inner edge gone)."""
    ob = _fresh('CUBE', {"width": 2.0, "height": 2.0, "depth": 2.0, "subdivisionsWidth": 2})
    pts = [v.co.copy() for v in ob.data.vertices]
    me = bpy.data.meshes.new("six")
    me.from_pydata(pts, [], SIX)
    ob.data = me
    return ob


def _cycle(face):
    k = face.index(min(face))
    return tuple(face[k:] + face[:k])


def test_cleanup_with_its_start_options_finds_nothing():
    ob = _six_sided()
    assert bpy.ops.allset.poly_cleanup() == {'FINISHED'}
    assert ob.mode == 'OBJECT'
    assert [[v for v in p.vertices] for p in ob.data.polygons] == SIX


def test_cleanup_triangles_take_the_faces_place_and_show_picked():
    ob = _six_sided()
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.context.tool_settings.mesh_select_mode = (False, False, True)
    bm = bmesh.from_edit_mesh(ob.data)
    bm.faces.ensure_lookup_table()
    for f in bm.faces:
        f.select = f.index == 1
    bmesh.update_edit_mesh(ob.data)
    assert bpy.ops.allset.menu_item(item="Mesh/Triangulate") == {'FINISHED'}
    want = _faces(ob)
    assert len(want) == 12 and want[0] == SIX[0] and want[5:] == SIX[2:], want
    ob = _six_sided()
    assert bpy.ops.allset.poly_cleanup(nsided=True) == {'FINISHED'}
    assert ob.mode == 'EDIT' and tuple(bpy.context.tool_settings.mesh_select_mode) == (False, False, True)
    assert _faces(ob) == want
    bm = bmesh.from_edit_mesh(ob.data)
    assert [f.index for f in bm.faces if f.select] == [1, 2, 3, 4], [f.index for f in bm.faces if f.select]


# --- Edit Mesh > Flip ------------------------------------------------------------------------------------------

from mathutils import Vector  # noqa: E402

CUBE2 = {"width": 2.0, "height": 2.0, "depth": 2.0, "subdivisionsWidth": 2}
SEAM = (1, 4)       # an edge on the cube's x = 0 loop


def _maya(co):
    return (round(co.x, 4), round(co.z, 4), round(-co.y, 4))


def _flip_cube():
    ob = _fresh('CUBE', CUBE2)
    me = ob.data
    for i in (2, 5):                    # two +X points moved (Maya y 0.3, z 0.2)
        me.vertices[i].co += Vector((0.0, -0.2, 0.3))
    me.vertices[0].co.x += 0.1
    return ob


def _flip(ob, verts):
    _pick(ob, 'VERT', verts=verts)
    seam = next(e.index for e in ob.data.edges if set(e.vertices) == set(SEAM))
    return bpy.ops.allset.symmetry_flip(object_name=ob.name, edge=seam)


def test_flip_trades_the_picked_points_with_their_counterparts():
    ob = _flip_cube()
    before = [_maya(v.co) for v in ob.data.vertices]
    assert _flip(ob, [0, 3, 6, 9]) == {'FINISHED'}
    bpy.ops.object.mode_set(mode='OBJECT')
    after = [_maya(v.co) for v in ob.data.vertices]
    mirror = {0: 2, 2: 0, 3: 5, 5: 3}
    for i, (b, a) in enumerate(zip(before, after)):
        if i in mirror:
            x, y, z = before[mirror[i]]
            assert a == (round(-x, 4), y, z), (i, a, before[mirror[i]])
        else:
            assert a == b, (i, a, b)


def _moved(op, verts, reverse=False):
    """Which points ``op`` moves on the flip cube with ``verts`` picked, and whether each is the mirror of its
    counterpart afterwards."""
    ob = _flip_cube()
    if reverse:                                     # the same cube with every face's corners reversed
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
        bm.to_mesh(ob.data)
        bm.free()
    before = [_maya(v.co) for v in ob.data.vertices]
    _pick(ob, 'VERT', verts=verts)
    seam = next(e.index for e in ob.data.edges if set(e.vertices) == set(SEAM))
    assert getattr(bpy.ops.allset, op)(object_name=ob.name, edge=seam) == {'FINISHED'}
    bpy.ops.object.mode_set(mode='OBJECT')
    after = [_maya(v.co) for v in ob.data.vertices]
    twin = {0: 2, 2: 0, 3: 5, 5: 3, 6: 8, 8: 6, 9: 11, 11: 9}
    moved = [i for i, (a, b) in enumerate(zip(before, after)) if a != b]
    for i in moved:                                 # a moved point takes its counterpart's mirrored place
        x, y, z = before[twin[i]]
        assert after[i] == (round(-x, 4), y, z), (op, verts, i, after[i], before[twin[i]])
    return moved


def test_symmetrize_driving_side():
    sym = "symmetrize"
    assert _moved(sym, [2, 5]) == [0, 3]                    # one side picked: it drives
    assert _moved(sym, [0, 3, 6, 9]) == [2, 5]
    assert _moved(sym, [0]) == [2]
    assert _moved(sym, list(range(12))) == [2, 5]            # both sides: the seam face along the seam edge drives
    assert _moved(sym, list(range(12)), reverse=True) == [0, 3]
    assert _moved(sym, [2, 3]) == [2, 5]                     # both sides: the picks and their mirrors
    assert _moved(sym, [2, 3], reverse=True) == [0, 3]
    assert _moved(sym, [1]) == []                            # a seam point alone


def test_flip_trades_both_sides():
    for verts in ([2, 5], [0, 3, 6, 9], [2, 3], list(range(12))):
        assert _moved("symmetry_flip", verts) == [0, 2, 3, 5], verts
    assert _moved("symmetry_flip", [0]) == [0, 2]


def test_flip_on_a_seam_point_or_an_object_changes_nothing():
    ob = _flip_cube()
    before = [_maya(v.co) for v in ob.data.vertices]
    assert _flip(ob, [1]) == {'FINISHED'}
    bpy.ops.object.mode_set(mode='OBJECT')
    assert [_maya(v.co) for v in ob.data.vertices] == before
    assert bpy.ops.allset.symmetry_flip() == {'CANCELLED'}          # object mode: nothing picked


def test_flip_and_symmetrize_need_a_flat_seam():
    for op in ("symmetry_flip", "symmetrize"):
        ob = _flip_cube()
        ob.data.vertices[4].co.x += 0.1                                 # a seam point off the plane
        before = [_maya(v.co) for v in ob.data.vertices]
        _pick(ob, 'VERT', verts=[0])
        seam = next(e.index for e in ob.data.edges if set(e.vertices) == set(SEAM))
        assert getattr(bpy.ops.allset, op)(object_name=ob.name, edge=seam) == {'CANCELLED'}, op
        bpy.ops.object.mode_set(mode='OBJECT')
        assert [_maya(v.co) for v in ob.data.vertices] == before, op


def test_flip_menu_item_waits_for_the_seam_edge():
    from importlib import import_module as _im
    menu_map = _im(kit.MODULE + ".ui.menu_map")
    assert menu_map.MAP["Edit Mesh/Flip"] == "allset.symmetry_flip"
    assert menu_map.OBJECT_MODE["Edit Mesh/Flip"] == "No components selected for Flip."
