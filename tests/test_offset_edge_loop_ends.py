"""Offset Edge Loop on a clicked edge always ends: where three or more faces share an edge, the edge loop can go round
without ever meeting the clicked edge again. ``kit.bounded`` makes such a walk fail here instead of hanging Blender.

The results on such a mesh follow the kit's own rule."""

from importlib import import_module

import bmesh
import bpy

import kit

edge_loops = import_module(kit.MODULE + ".operators.edge_loops")

# seven faces on five points: every edge has three or more faces, or two
EDGES = [(0, 1), (0, 2), (0, 3), (0, 4), (1, 2), (1, 3), (1, 4), (2, 3), (2, 4), (3, 4)]
FACES = [(0, 1, 3, 2), (2, 4, 1), (0, 4, 1, 2), (1, 0, 2), (0, 2, 4, 3), (4, 3, 2), (4, 1, 3, 0)]
POINTS = [(0, 0, 0), (1, 1, 1), (2, 4, 2), (3, 2, 0), (4, 2, 1)]


def _mesh(points, edges, faces):
    me = bpy.data.meshes.new("offset_ends")
    me.from_pydata(points, edges, faces)
    return me


def _path(bm, index):
    verts, edges, closed = kit.bounded(edge_loops, edge_loops.loop_path, bm.edges[index])
    return [v.index for v in verts], [e.index for e in edges], closed


def _bm(points, edges, faces):
    me = _mesh(points, edges, faces)
    bm = bmesh.new()
    bm.from_mesh(me)
    bpy.data.meshes.remove(me)
    bm.edges.ensure_lookup_table()
    return bm


def test_the_loop_ends():
    bm = _bm(POINTS, EDGES, FACES)
    assert _path(bm, 3) == ([0, 3, 2, 1, 3, 4, 1, 0, 4], [2, 7, 4, 5, 9, 6, 0, 3], False), _path(bm, 3)
    assert _path(bm, 8) == ([2, 4, 0, 1, 4, 3, 1, 2, 3, 0], [8, 3, 0, 6, 9, 5, 4, 7, 2], False), _path(bm, 8)
    for e in bm.edges:
        _path(bm, e.index)
    bm.free()


def test_offset_edge_loop_ends():
    """The loop crosses itself, so there is nothing to offset: the command says so and leaves the mesh alone."""
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    ob = bpy.data.objects.new("offset_ends", _mesh(POINTS, EDGES, FACES))
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    try:
        for index in (3, 8):
            assert kit.bounded(edge_loops, bpy.ops.allset.offset_edge_loop, edge=index) == {'CANCELLED'}
        bm = bmesh.from_edit_mesh(ob.data)
        assert (len(bm.verts), len(bm.edges), len(bm.faces)) == (5, 10, 7)
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')


def test_plain_loops_stay():
    """A 3 x 1 strip of quads closed to a tube of three, and a 2 x 2 plane: closed and open loops as before."""
    tube = _bm([(0, 0, 0), (1, 0, 0), (0, 2, 0), (0, 0, 1), (1, 0, 1), (0, 2, 1), (0, 0, 2), (1, 0, 2), (0, 2, 2)],
               [(3, 4), (4, 5), (5, 3)],
               [(0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5), (3, 4, 7, 6), (4, 5, 8, 7), (5, 3, 6, 8)])
    assert _path(tube, 0) == ([3, 4, 5], [0, 1, 2], True), _path(tube, 0)
    tube.free()
    plane = _bm([(x, y, 0) for y in range(3) for x in range(3)], [(3, 4), (4, 5)],
                [(0, 1, 4, 3), (1, 2, 5, 4), (3, 4, 7, 6), (4, 5, 8, 7)])
    assert _path(plane, 0) == ([3, 4, 5], [0, 1], False), _path(plane, 0)
    plane.free()
