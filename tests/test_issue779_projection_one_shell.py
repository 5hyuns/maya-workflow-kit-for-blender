"""#779: like Maya, a projection (Normal-Based, Planar, Cylindrical) makes the projected faces one UV shell: cuts
between two projected faces go, cuts on the border of the projected faces stay."""

import bmesh
import bpy

from bl_ext.user_default.allset.operators import uv_shells


def _grid():
    """A flat 4 x 4 grid with a UV map, cut into two shells along x = 0 (seams)."""
    bpy.ops.wm.read_homefile(use_empty=True)
    me = bpy.data.meshes.new("g")
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=4, y_segments=4, size=2.0)
    uv = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        for lp in f.loops:
            lp[uv].uv = (lp.vert.co.x / 4 + 0.5, lp.vert.co.y / 4 + 0.5)
    for e in bm.edges:
        e.seam = all(abs(v.co.x) < 1e-6 for v in e.verts)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("g", me)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='FACE')
    return ob


def _shells(ob):
    bm = bmesh.from_edit_mesh(ob.data)
    return len(uv_shells.shells(bm, bm.loops.layers.uv.active))


def _seams(ob):
    return sum(e.seam for e in bmesh.from_edit_mesh(ob.data).edges)


def test_normal_based_on_every_face_gives_one_shell():
    ob = _grid()
    bpy.ops.mesh.select_all(action='SELECT')
    assert _seams(ob) == 4       # drawn as a shell border in the UV Editor
    assert bpy.ops.allset.uv_planar(axis='NORMAL') == {'FINISHED'}
    assert _seams(ob) == 0
    assert _shells(ob) == 1
    bpy.ops.object.mode_set(mode='OBJECT')


def test_from_object_mode_every_face():
    ob = _grid()
    bpy.ops.object.mode_set(mode='OBJECT')
    assert bpy.ops.allset.uv_planar(axis='Z') == {'FINISHED'}
    assert not any(e.use_seam for e in ob.data.edges)


def test_cuts_on_the_border_of_the_projected_faces_stay():
    ob = _grid()
    bm = bmesh.from_edit_mesh(ob.data)
    for f in bm.faces:           # the left half and one column right of the cut
        f.select_set(f.calc_center_median().x < 0.6)
    bm.select_flush_mode()
    for e in bm.edges:           # a cut between the picked column and the rest of the right half
        if all(abs(v.co.x - 1.0) < 1e-6 for v in e.verts):
            e.seam = True
    bmesh.update_edit_mesh(ob.data)
    assert bpy.ops.allset.uv_planar(axis='NORMAL') == {'FINISHED'}
    bm = bmesh.from_edit_mesh(ob.data)
    left = [e for e in bm.edges if e.seam and all(abs(v.co.x) < 1e-6 for v in e.verts)]
    right = [e for e in bm.edges if e.seam and all(abs(v.co.x - 1.0) < 1e-6 for v in e.verts)]
    assert not left, "the cut inside the projected faces goes"
    assert len(right) == 4, "the cut on their border stays"
    bpy.ops.object.mode_set(mode='OBJECT')


def test_cylindrical_joins_too():
    ob = _grid()
    bpy.ops.mesh.select_all(action='SELECT')
    assert bpy.ops.allset.uv_cylindrical() == {'FINISHED'}
    assert _seams(ob) == 0
    bpy.ops.object.mode_set(mode='OBJECT')
