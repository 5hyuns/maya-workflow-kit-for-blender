"""#778: Mesh > Triangulate in component mode splits only the selected faces (a quad on its corner 2 - corner 4
diagonal, UVs kept); nothing selected = every face; on an object it stays a live Triangulate node."""

import bmesh
import bpy


def _clear():
    if bpy.context.object and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)


def _mesh(faces_xy):
    """A mesh from faces given as (x, y) corner lists, with a UV map equal to x, y."""
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    vid = {}
    for f in faces_xy:
        vs = []
        for p in f:
            if p not in vid:
                vid[p] = bm.verts.new((p[0], p[1], 0.0))
            vs.append(vid[p])
        face = bm.faces.new(vs)
        for lp in face.loops:
            lp[uv].uv = (lp.vert.co.x, lp.vert.co.y)
    me = bpy.data.meshes.new("m")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("m", me)
    bpy.context.scene.collection.objects.link(ob)
    for o in bpy.context.scene.objects:
        o.select_set(o is ob)
    bpy.context.view_layer.objects.active = ob
    return ob


QUADS = [[(0, 0), (1, 0), (1, 1), (0, 1)], [(1, 0), (2, 0), (2, 1), (1, 1)],
         [(0, 1), (1, 1), (1, 2), (0, 2)], [(1, 1), (2, 1), (2, 2), (1, 2)]]


def _edit(ob, pick):
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='FACE')
    bm = bmesh.from_edit_mesh(ob.data)
    for f in bm.faces:
        f.select_set(pick(f))
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data)
    return bm


def _run():
    bpy.ops.allset.menu_item(item="Mesh/Triangulate")


def test_only_the_selected_face_on_its_second_to_fourth_corner_diagonal():
    _clear()
    ob = _mesh(QUADS)
    bm = _edit(ob, lambda f: f.calc_center_median().x < 1 and f.calc_center_median().y < 1)
    _run()
    bm = bmesh.from_edit_mesh(ob.data)
    sizes = sorted(len(f.verts) for f in bm.faces)
    assert sizes == [3, 3, 4, 4, 4], sizes
    # the quad (0,0) (1,0) (1,1) (0,1) is cut from (1,0) to (0,1)
    tris = [f for f in bm.faces if len(f.verts) == 3]
    cut = set.intersection(*[{tuple(round(c) for c in v.co[:2]) for v in f.verts} for f in tris])
    assert cut == {(1, 0), (0, 1)}, cut
    uv = bm.loops.layers.uv.active
    for f in tris:
        assert all(abs(lp[uv].uv.x - lp.vert.co.x) < 1e-6 and abs(lp[uv].uv.y - lp.vert.co.y) < 1e-6
                   for lp in f.loops), "UVs kept"
        assert f.select, "the new triangles stay selected"
        assert f.normal.z > 0.99, "same facing"
    assert not ob.modifiers
    bpy.ops.object.mode_set(mode='OBJECT')


def test_an_ngon_is_cut_into_triangles():
    _clear()
    ob = _mesh([[(0, 0), (2, 0), (3, 1), (1.5, 2.5), (0, 1)], [(2, 0), (4, 0), (3, 1)]])
    _edit(ob, lambda f: len(f.verts) == 5)
    _run()
    bm = bmesh.from_edit_mesh(ob.data)
    assert sorted(len(f.verts) for f in bm.faces) == [3, 3, 3, 3]
    bpy.ops.object.mode_set(mode='OBJECT')


def test_nothing_selected_cuts_every_face():
    _clear()
    ob = _mesh(QUADS)
    _edit(ob, lambda f: False)
    _run()
    bm = bmesh.from_edit_mesh(ob.data)
    assert sorted(len(f.verts) for f in bm.faces) == [3] * 8
    bpy.ops.object.mode_set(mode='OBJECT')


def test_object_mode_keeps_the_live_node():
    _clear()
    ob = _mesh(QUADS)
    _run()
    assert [m.type for m in ob.modifiers] == ['TRIANGULATE']
    assert len(ob.data.polygons) == 4
