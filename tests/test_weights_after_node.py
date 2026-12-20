"""Skin weights and blend shapes made after a polygon node (Extrude, Smooth, Bevel) stay when the node's values change."""

from importlib import import_module

import bmesh
import bpy

import kit

ex = import_module(kit.MODULE + ".operators.extrude")


def _cube(op, pick_top=True, **params):
    """A cube with ``op`` run on its top face (or all of it), in object mode."""
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    ex.clear()
    bpy.ops.mesh.primitive_cube_add(size=2)
    ob = bpy.context.active_object
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='FACE')
    bm = bmesh.from_edit_mesh(ob.data)
    for f in bm.faces:
        f.select_set(not pick_top or f.normal.z > 0.9)
    bmesh.update_edit_mesh(ob.data)
    assert op(**params) == {'FINISHED'}
    bpy.ops.object.mode_set(mode='OBJECT')
    return ob


def _paint(ob):
    """Weights by vertex number, as painted by hand."""
    vg = ob.vertex_groups.new(name="joint1")
    for v in ob.data.vertices:
        vg.add([v.index], (v.index + 1) / 100, 'REPLACE')


def _weights(ob):
    if ob.mode == 'EDIT':
        bpy.ops.object.mode_set(mode='OBJECT')
    return [round(sum(g.weight for g in v.groups), 4) for v in ob.data.vertices]


def test_painted_weights_stay():
    for name, op, edit, values in (
            ("extrude", bpy.ops.allset.extrude, bpy.ops.allset.extrude_edit, {"local_translate_z": 1.5}),
            ("smooth", bpy.ops.allset.smooth, bpy.ops.allset.smooth_edit, {"continuity": 0.3})):
        for mode in ('OBJECT', 'EDIT'):
            ob = _cube(op)
            _paint(ob)
            before = _weights(ob)
            bpy.ops.object.mode_set(mode=mode)
            assert edit(**values) == {'FINISHED'}, (name, mode)
            got = _weights(ob)
            assert got == before, (name, mode, sum(a != b for a, b in zip(got, before)), len(before))


def test_blend_shape_stays():
    for mode in ('OBJECT', 'EDIT'):
        ob = _cube(bpy.ops.allset.extrude)
        ob.shape_key_add(name="Basis")
        key = ob.shape_key_add(name="Up")
        for k in key.data:
            k.co.y += 0.25
        bpy.ops.object.mode_set(mode=mode)
        assert bpy.ops.allset.extrude_edit(local_translate_z=1.5) == {'FINISHED'}
        bpy.ops.object.mode_set(mode='OBJECT')
        keys = ob.data.shape_keys.key_blocks
        d = [(a.co - b.co) for a, b in zip(keys["Up"].data, keys["Basis"].data)]
        bad = sum(abs(x.y - 0.25) > 1e-4 or abs(x.x) + abs(x.z) > 1e-4 for x in d)
        assert len(d) == len(ob.data.vertices) and not bad, (mode, bad, len(d))
        tops = [max(p.co.z for p in points) for points in (ob.data.vertices, keys["Basis"].data, keys["Up"].data)]
        assert max(tops) - min(tops) < 1e-5, (mode, tops)


def test_picked_blend_shape():
    """With a blend shape picked that leaves the node's own points alone, the node still changes, in every shape."""
    history = import_module(kit.MODULE + ".operators.model_history")
    prefs = import_module(kit.MODULE + ".preferences").get()
    try:
        for saved in (False, True):
            prefs.model_history_files = saved
            _picked(history, saved)
    finally:
        prefs.model_history_files = False


def _picked(history, saved):
    for mode in ('OBJECT', 'EDIT'):
        ob = _cube(bpy.ops.allset.extrude)
        ob.shape_key_add(name="Basis")
        low = [p for p in ob.shape_key_add(name="Low").data if p.co.z < 0]
        for p in low:
            p.co.y += 0.25
        ob.active_shape_key_index = 1
        bpy.ops.object.mode_set(mode=mode)
        if saved:
            node = history.read(ob)["nodes"][0]
            history.edit(ob, node["id"], dict(node["params"], local_translate_z=1.5))
        else:
            assert bpy.ops.allset.extrude_edit(local_translate_z=1.5) == {'FINISHED'}, mode
        if mode == 'EDIT':
            shown = bmesh.from_edit_mesh(ob.data)
            assert abs(max(v.co.y for v in shown.verts) - 1.25) < 1e-5, "another blend shape is shown"
        bpy.ops.object.mode_set(mode='OBJECT')
        basis, low = (k.data for k in ob.data.shape_keys.key_blocks)
        got = sorted(tuple(round(x, 3) for x in (*p.co, q.co.y - p.co.y)) for p, q in zip(basis, low))
        want = sorted((x, y, z, 0.25 if z < 0 else 0.0) for x in (-1.0, 1.0) for y in (-1.0, 1.0)
                      for z in (-1.0, 1.0, 2.5))
        assert got == want, (mode, saved, got)


def test_more_divisions():
    """New points: a mix of the painted ones; the old points keep theirs."""
    ob = _cube(bpy.ops.allset.extrude)
    _paint(ob)
    before = _weights(ob)
    assert bpy.ops.allset.extrude_edit(local_translate_z=1.0, divisions=3) == {'FINISHED'}
    got = _weights(ob)
    assert len(got) > len(before) and all(got), got
    assert got[:8] == before[:8], (got, before)


def test_divisions_back_and_forth():
    """The painted weights of the node's own points come back with its point count."""
    ob = _cube(bpy.ops.allset.extrude)
    _paint(ob)
    before = _weights(ob)
    bpy.ops.object.mode_set(mode='EDIT')
    for n in (3, 1):
        assert bpy.ops.allset.extrude_edit(local_translate_z=1.0, divisions=n) == {'FINISHED'}
    assert _weights(ob) == before, (_weights(ob), before)


def test_an_earlier_node_and_a_lost_record():
    """Also when the first of two nodes changes, and after the kit's own copy of the node is gone (a file opened
    again)."""
    history = import_module(kit.MODULE + ".operators.model_history")
    prefs = import_module(kit.MODULE + ".preferences").get()
    prefs.model_history_files = True
    try:
        _earlier_node(history)
    finally:
        prefs.model_history_files = False


def _earlier_node(history):
    for mode in ('OBJECT', 'EDIT'):
        ob = _cube(bpy.ops.allset.extrude)
        assert bpy.ops.allset.extrude_edit(local_translate_z=1.0) == {'FINISHED'}
        bpy.ops.object.mode_set(mode='EDIT')
        assert bpy.ops.allset.extrude(local_translate_z=1.0) == {'FINISHED'}
        bpy.ops.object.mode_set(mode='OBJECT')
        _paint(ob)
        ob.shape_key_add(name="Basis")
        for k in ob.shape_key_add(name="Up").data:
            k.co.y += 0.25
        before = _weights(ob)
        bpy.ops.object.mode_set(mode=mode)
        first = history.read(ob)["nodes"][0]
        history.edit(ob, first["id"], dict(first["params"], local_translate_z=2.0))
        _check_both(ob, before, (mode, "earlier node"))
        ex.clear()
        bpy.ops.object.mode_set(mode=mode)
        assert (ex.current(ob) if mode == 'EDIT' else ex.object_record(ob)) is not None, mode      # like a redraw
        assert bpy.ops.allset.extrude_edit(local_translate_z=3.0) == {'FINISHED'}, mode
        _check_both(ob, before, (mode, "lost record"))


def _check_both(ob, weights, label):
    assert _weights(ob) == weights, (label, _weights(ob), weights)
    keys = ob.data.shape_keys.key_blocks
    d = [(a.co - b.co) for a, b in zip(keys["Up"].data, keys["Basis"].data)]
    assert len(d) == len(weights) and all((x.y - 0.25) ** 2 + x.x ** 2 + x.z ** 2 < 1e-8 for x in d), (label, d)
