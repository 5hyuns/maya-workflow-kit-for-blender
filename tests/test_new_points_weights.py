"""New points of a skinned mesh get skin weights (and shape key positions) from the points they come from: Extrude on
edges and vertices, Smooth (Exponential and Linear), Add Divisions and Remesh; changing a node's values keeps the shape
keys."""

from importlib import import_module

import bmesh
import bpy
from mathutils import Vector

import kit


def _mod(name):
    return import_module(kit.MODULE + name)


ex = _mod(".operators.extrude")


def _cloth():
    """An uneven 4 x 4 grid (object mode): group "right" = 0.5 + x / 4, "left" = the rest, so a point that is a mix
    of others has the weight of its own x; the shape key "Up" lifts every point by its x + 2."""
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    ex.clear()
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=4, y_subdivisions=4, size=2)
    ob = bpy.context.active_object
    for v in ob.data.vertices:
        v.co.x += 0.2 * v.co.x ** 2 * (1.0 + v.co.y * 0.5) - 0.1
    left, right = ob.vertex_groups.new(name="left"), ob.vertex_groups.new(name="right")
    for v in ob.data.vertices:
        w = 0.5 + v.co.x / 4
        right.add([v.index], w, 'REPLACE')
        left.add([v.index], 1.0 - w, 'REPLACE')
    ob.shape_key_add(name="Basis")
    key = ob.shape_key_add(name="Up")
    for v, k in zip(ob.data.vertices, key.data):
        k.co.z = v.co.x + 2.0
    return ob


def _edit(pick=None):
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='EDGE' if pick else 'FACE')
    bpy.ops.mesh.select_all(action='DESELECT' if pick else 'SELECT')
    if pick:
        ob = bpy.context.edit_object
        bm = bmesh.from_edit_mesh(ob.data)
        for e in bm.edges:
            if pick(e):
                e.select_set(True)
        bmesh.update_edit_mesh(ob.data)


def _off(ob, f=lambda co: co.x):
    """(points with wrong weights, points whose shape key position is wrong, points) of ``ob`` in object mode."""
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    weights, shapes = 0, 0
    key = ob.data.shape_keys.key_blocks["Up"].data
    base = ob.data.shape_keys.key_blocks["Basis"].data
    for v in ob.data.vertices:
        got = {g.group: g.weight for g in v.groups}
        want = 0.5 + f(v.co) / 4
        weights += abs(got.get(1, 0.0) - want) > 1e-4 or abs(got.get(0, 0.0) - (1.0 - want)) > 1e-4
        d = key[v.index].co - base[v.index].co
        shapes += max(abs(d.x), abs(d.y), abs(d.z - f(v.co) - 2.0)) > 1e-3
    return weights, shapes, len(ob.data.vertices)


def _border(e):
    return all(abs(v.co.y - 1.0) < 1e-6 for v in e.verts)


def test_extrude_edges():
    """Also after the node's values are changed, which puts the mesh from before the extrusion back."""
    ob = _cloth()
    _edit(_border)
    assert bpy.ops.allset.extrude() == {'FINISHED'}
    bpy.ops.allset.extrude_edge_edit(local_translate_y=0.5, divisions=2)
    got = _off(ob)
    assert got == (0, 0, 35), got


def test_extrude_vertices():
    ob = _cloth()
    _edit()
    bpy.ops.mesh.select_mode(type='VERT')
    bm = bmesh.from_edit_mesh(ob.data)
    for v in bm.verts:
        v.select_set(abs(v.co.x + 0.1) < 1e-4 and abs(v.co.y) < 1e-4)
    assert sum(v.select for v in bm.verts) == 1
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data)
    assert bpy.ops.allset.extrude() == {'FINISHED'}
    bpy.ops.allset.extrude_vertex_edit(width=0.3, divisions=3)
    got = _off(ob)
    assert got[:2] == (0, 0) and got[2] > 30, got


def test_smooth():
    for params in ({}, {"continuity": 0.4, "divisions": 2}, {"keep_border": False}, {"method": 1, "push_strength": 0.0},
                   {"method": 1, "push_strength": 0.0, "divisions_per_edge": 2},
                   {"method": 1, "push_strength": 0.0, "divisions_per_edge": 3}):
        for mode in ('OBJECT', 'EDIT'):
            ob = _cloth()
            if mode == 'EDIT':
                _edit()
            assert bpy.ops.allset.smooth() == {'FINISHED'}
            if params:
                assert bpy.ops.allset.smooth_edit(**params) == {'FINISHED'}
            got = _off(ob)
            assert got[:2] == (0, 0) and got[2] > 25, (params, mode, got)


def test_add_divisions():
    nodes = _mod(".operators.poly_attribute_nodes")
    for params in ({"divisions": 2}, {"divisions": 1, "mode": 1}, {"subd_method": 1, "divisions_u": 3, "divisions_v": 2}):
        ob = _cloth()
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        for f in bm.faces:
            f.select = True
        assert nodes.subdivide_faces(bm, dict({"divisions": 1}, **params), 1.0)
        bm.to_mesh(ob.data)
        bm.free()
        got = _off(ob)
        assert got[:2] == (0, 0) and got[2] > 25, (params, got)


def test_remesh():
    ob = _cloth()
    assert bpy.ops.allset.remesh() == {'FINISHED'}
    assert _off(ob)[:2] == (0, 0), _off(ob)
    assert bpy.ops.allset.remesh_edit(max_edge_length=0.2, collapse_threshold=60.0, smooth_strength=1.0) == {'FINISHED'}
    got = _off(ob)
    assert got[:2] == (0, 0), got


def test_extrude_faces():
    ob = _cloth()
    _edit()
    assert bpy.ops.allset.extrude() == {'FINISHED'}
    bpy.ops.allset.extrude_edit(local_translate_z=1.0)
    got = _off(ob)
    assert got[:2] == (0, 0) and got[2] > 25, got


def test_no_scratch_data_is_left():
    ob = _cloth()
    name, before = ob.data.shape_keys.name, (len(bpy.data.shape_keys), len(bpy.data.meshes))
    _edit(_border)
    bpy.ops.allset.extrude()
    count = len(bpy.data.meshes)
    for n in (2, 3, 4):
        bpy.ops.allset.extrude_edge_edit(divisions=n)
    assert (len(bpy.data.shape_keys), len(bpy.data.meshes)) == (before[0], count)
    bpy.ops.object.mode_set(mode='OBJECT')
    assert ob.data.shape_keys.name == name, ob.data.shape_keys.name


def test_bevel_mitering():
    """The points inside the corner Radial and None fill: a mix of the points around them."""
    bevel = _mod(".operators.bevel_maya")
    for mitering in (2, 3, 4):
        for segments in (1, 2, 3, 4):
            bm = bmesh.new()
            deform = bm.verts.layers.deform.verify()
            base, up = (bm.verts.layers.shape.new(n) for n in ("Basis", "Up"))
            bmesh.ops.create_grid(bm, x_segments=4, y_segments=4, size=1)
            for v in bm.verts:
                v[deform][0] = 0.5 + v.co.x / 4
                v[base], v[up] = v.co, v.co + Vector((0, 0, v.co.x + 2))
            at = {(round(v.co.x, 2), round(v.co.y, 2)): v for v in bm.verts}
            turn = [{at[-0.5, 0], at[0, 0]}, {at[0, 0], at[0, 0.5]}]
            bevel.bevel_edges(bm, [e for e in bm.edges if set(e.verts) in turn], fraction=0.3, segments=segments,
                              mitering=mitering)
            deform, (base, up) = bm.verts.layers.deform.active, bm.verts.layers.shape.values()
            off = [tuple(v.co) for v in bm.verts
                   if abs(v[deform].get(0, 0.0) - 0.5 - v.co.x / 4) > 1e-4 or (v[base] - v.co).length > 1e-4
                   or (v[up] - v.co - Vector((0, 0, v.co.x + 2))).length > 1e-4]
            assert not off, (mitering, segments, len(off), len(bm.verts), off[:3])
            bm.free()
