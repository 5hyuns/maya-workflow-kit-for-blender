"""#794: Planar Mapping Options > Project from: Camera projects along the view of the 3D View, like Maya: a parallel
projection with the view's right / up as U / V, whatever the distance; Best plane ignores Project from."""

import math
from importlib import import_module

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

import kit

extras = import_module(kit.MODULE + ".operators.menu_extras")
basic = import_module(kit.MODULE + ".operators.option_windows_basic")


def _box():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    me = bpy.data.meshes.new("box")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * 4 + 1, v.co.y * 1 - 3, v.co.z * 2 + 2))
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("box", me)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    return ob


def _rv3d():
    from_ops = import_module(kit.MODULE + ".ui.menu_item_ops")
    return from_ops._view3d(bpy.context)[1].spaces.active.region_3d


def _look(rotation, position=(8, -10, 6)):
    rv3d = _rv3d()
    rv3d.view_matrix = (Matrix.Translation(position) @ rotation.to_matrix().to_4x4()).inverted()
    return rotation.to_matrix()


def _uvs(ob):
    me = ob.data
    layer = me.uv_layers.active.data
    return {(lp.vertex_index): tuple(layer[lp.index].uv) for lp in me.loops}


def _expected(ob, view):
    """U / V = the view's right / up, the longer side over 0-1, the shorter one centred."""
    right, up = view.col[0], view.col[1]
    flat = {v.index: (v.co.dot(right), v.co.dot(up)) for v in ob.data.vertices}
    us, vs = [f[0] for f in flat.values()], [f[1] for f in flat.values()]
    size = max(max(us) - min(us), max(vs) - min(vs))
    cu, cv = (max(us) + min(us)) / 2, (max(vs) + min(vs)) / 2
    return {i: ((u - cu) / size + 0.5, (v - cv) / size + 0.5) for i, (u, v) in flat.items()}


def _run(**values):
    return basic._run_uv_planar(bpy.context, {"fit": "Bounding box", "project_from": "Camera", **values})


def _close(a, b, tol=1e-4):
    return a.keys() == b.keys() and all(abs(p - q) < tol for k in a for p, q in zip(a[k], b[k]))


VIEWS = (Euler((math.radians(65), 0, math.radians(38))), Euler((math.radians(80), 0, math.radians(-70))),
         Euler((math.radians(65), math.radians(20), math.radians(38))), Euler((0, 0, 0)))


def test_camera_projects_along_the_view():
    seen = []
    for rot in VIEWS:
        ob = _box()
        view = _look(rot)
        assert _run() == {'FINISHED'}
        got = _uvs(ob)
        assert _close(got, _expected(ob, view)), (rot, got, _expected(ob, view))
        seen.append(got)
    assert not _close(seen[0], seen[1]), "another view gives another projection"


def test_the_distance_changes_nothing():
    out = []
    for where in ((8, -10, 6), (3, -5, 3)):
        ob = _box()
        _look(VIEWS[0], where)
        _run()
        out.append(_uvs(ob))
    assert _close(*out)


def test_the_node_keeps_the_view():
    """The history node holds the view's rotation, so moving the view later changes nothing."""
    ob = _box()
    _look(VIEWS[0])
    _run()
    before = _uvs(ob)
    _look(VIEWS[1])
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.object.mode_set(mode='OBJECT')
    assert _close(before, _uvs(ob))


def test_best_plane_ignores_the_view():
    out = []
    for rot in VIEWS[:2]:
        ob = _box()
        _look(rot)
        _run(fit="Best plane")
        out.append(_uvs(ob))
    assert _close(*out)
