"""#1044: Shift+double-click between two components always ends. At the corner of a hole, or where three faces share
an edge, the walk along the loop can start going round without ever meeting its first component again.

The selections on such meshes follow the kit's own rule (the run where there is one, otherwise nothing more than the
two picks), written down so that they stay the same.

A walk that doesn't end fails here instead of hanging: ``_bounded`` stops the module after a number of lines."""

import sys
from importlib import import_module

import bmesh
import bpy

import kit

loop_pick = import_module(kit.MODULE + ".operators.loop_pick")

MAX_LINES = 50000       # far more than any pick below takes


class Endless(Exception):
    pass


def _bounded(fn, *args, **kw):
    """``fn(*args)``, or Endless after MAX_LINES lines run in loop_pick.py (also when an operator runs them)."""
    path, count, old = loop_pick.edge_run.__code__.co_filename, [0], sys.gettrace()

    def line(_frame, event, _arg):
        if event == 'line':
            count[0] += 1
            if count[0] > MAX_LINES:
                raise Endless("the walk in loop_pick.py does not end")
        return line

    sys.settrace(lambda frame, _event, _arg: line if frame.f_code.co_filename == path else None)
    try:
        return fn(*args, **kw)
    finally:
        sys.settrace(old)


# a 3 x 3 plane without its middle face; the walk depends on the order of the edges
#   12 13 14 15
#    8  9 10 11
#    4  5  6  7
#    0  1  2  3
HOLE = ([(x, y, 0) for y in range(4) for x in range(4)],
        [(4, 8), (7, 11), (0, 1), (1, 2), (3, 7), (0, 4), (2, 3), (1, 5), (13, 14), (9, 10), (6, 7), (5, 9),
         (5, 6), (6, 10), (4, 5), (10, 14), (14, 15), (2, 6), (8, 12), (10, 11), (8, 9), (11, 15), (12, 13), (9, 13)],
        [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (4, 5, 9, 8), (6, 7, 11, 10), (8, 9, 13, 12), (9, 10, 14, 13),
         (10, 11, 15, 14)])

# a square tube (faces 1 - 4) with a strip of three faces (0, 5, 6) on its edge 0-1: three faces share that edge
FLAP = ([(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0), (0, 1, 1), (1, 1, 1), (0, 0, 1), (1, 0, 1),
         (0, -1, 0), (1, -1, 0), (0, -2, 0), (1, -2, 0), (0, -3, 0), (1, -3, 0)],
        [],
        [(0, 1, 9, 8), (0, 1, 3, 2), (2, 3, 5, 4), (4, 5, 7, 6), (6, 7, 1, 0), (8, 9, 11, 10), (10, 11, 13, 12)])


def _mesh(data):
    me = bpy.data.meshes.new("ends")
    me.from_pydata(*data)
    return me


def _bm(data):
    me = _mesh(data)
    bm = bmesh.new()
    bm.from_mesh(me)
    bpy.data.meshes.remove(me)
    for seq in (bm.verts, bm.edges, bm.faces):
        seq.ensure_lookup_table()
    return bm


def _edge(bm, pair):
    return bm.edges.get([bm.verts[i] for i in pair])


def _pairs(edges):
    return sorted(tuple(sorted(v.index for v in e.verts)) for e in edges)


def _operator(data, mode, a, b):
    """Pick ``a`` then ``b`` and run what Shift+double-click runs: (result, selected components of that mode)."""
    if bpy.context.object and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    ob = bpy.data.objects.new("ends", _mesh(data))
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    try:
        bpy.ops.mesh.select_mode(type=mode)
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = bmesh.from_edit_mesh(ob.data)
        for seq in (bm.verts, bm.edges, bm.faces):
            seq.ensure_lookup_table()
        for pick in (a, b):
            el = _edge(bm, pick) if mode == 'EDGE' else (bm.verts if mode == 'VERT' else bm.faces)[pick]
            el.select_set(True)
            bm.select_history.add(el)
        bmesh.update_edit_mesh(ob.data)
        res = _bounded(bpy.ops.allset.loop_pick, between=True)
        bm = bmesh.from_edit_mesh(ob.data)
        if mode == 'EDGE':
            return res, _pairs(e for e in bm.edges if e.select)
        return res, [x.index for x in (bm.verts if mode == 'VERT' else bm.faces) if x.select]
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')


def test_edges_end():
    bm = _bm(HOLE)
    a = _edge(bm, (1, 5))
    assert _bounded(loop_pick.edge_run, a, _edge(bm, (12, 13))) is None
    assert _bounded(loop_pick.edge_run, a, _edge(bm, (3, 7))) is None        # not on its loop, but on its ring
    assert _operator(HOLE, 'EDGE', (1, 5), (12, 13)) == ({'CANCELLED'}, [(1, 5), (12, 13)])
    assert _operator(HOLE, 'EDGE', (1, 5), (3, 7)) == ({'FINISHED'}, [(1, 5), (2, 6), (3, 7)])
    assert _operator(HOLE, 'EDGE', (8, 9), (0, 1)) == ({'FINISHED'}, [(0, 1), (4, 5), (8, 9)])


def test_vertices_end():
    bm = _bm(HOLE)
    verts, edges = _bounded(loop_pick.vert_run, bm.verts[1], bm.verts[2])
    assert ([v.index for v in verts], _pairs(edges)) == ([1, 2], [(1, 2)])
    assert _bounded(loop_pick.vert_run, bm.verts[1], bm.verts[3]) is None
    assert _operator(HOLE, 'VERT', 1, 2) == ({'FINISHED'}, [1, 2])
    assert _operator(HOLE, 'VERT', 1, 3) == ({'CANCELLED'}, [1, 3])


def test_faces_end():
    bm = _bm(FLAP)
    assert [f.index for f in _bounded(loop_pick.face_run, bm.faces[0], bm.faces[6])] == [0, 5, 6]
    assert _operator(FLAP, 'FACE', 0, 6) == ({'FINISHED'}, [0, 5, 6])
    assert _operator(FLAP, 'FACE', 5, 6) == ({'FINISHED'}, [0, 5, 6])


def test_every_pair_ends():
    for data in (HOLE, FLAP):
        bm = _bm(data)
        for seq in (bm.verts, bm.edges, bm.faces):
            for a in seq:
                for b in seq:
                    if a is b:
                        continue
                    for other in seq:
                        other.select = False
                    bm.select_history.clear()
                    for el in (a, b):
                        el.select_set(True)
                        bm.select_history.add(el)
                    _bounded(loop_pick.select_run, bm)
        bm.free()
