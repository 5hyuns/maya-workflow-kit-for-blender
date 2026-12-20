"""Set Key and Auto Key on many vertices look through the curves a fixed number of times, not once per vertex, and the
keys get the Default In / Out Tangent and Default Tangent Weight as before."""

from importlib import import_module

import bmesh
import bpy

import kit

compat = import_module(kit.MODULE + ".compat")
keys = import_module(kit.MODULE + ".operators.point_keys")
weights = import_module(kit.MODULE + ".operators.graph_weights")
preferences = import_module(kit.MODULE + ".preferences")


def _grid(n):
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.scene.frame_set(1)
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=n, y_subdivisions=n, size=2)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    return bpy.context.edit_object


def _lift(ob, by):
    bm = bmesh.from_edit_mesh(ob.data)
    for v in bm.verts:
        v.co.z += by
    bmesh.update_edit_mesh(ob.data)


def _looks(run):
    """How often ``run`` lists an action's curves."""
    real, seen = compat.action_fcurves, []

    def counted(*args, **kwargs):
        seen.append(1)
        return real(*args, **kwargs)
    compat.action_fcurves = counted
    try:
        run()
    finally:
        compat.action_fcurves = real
    return len(seen)


def _costs(n):
    ob = _grid(n)
    first = _looks(lambda: keys.key_points(bpy.context))
    bpy.context.scene.frame_set(10)
    _lift(ob, 1.0)
    second = _looks(lambda: keys.key_points(bpy.context))
    _lift(ob, 1.0)
    done = []
    auto = _looks(lambda: done.extend(keys.key_changed_points(ob, 10, lambda *_a: True)))
    assert len(done) == len(ob.data.vertices), len(done)
    return first, second, auto


def test_looks_do_not_grow_with_the_vertices():
    small, large = _costs(3), _costs(12)
    assert small == large, (small, large)


def test_default_tangents_and_weight_on_every_key():
    prefs = preferences.get()
    old = prefs.default_in_tangent, prefs.default_out_tangent, prefs.default_tangent_weight
    prefs.default_in_tangent = prefs.default_out_tangent = 'LINEAR'
    prefs.default_tangent_weight = 'NON_WEIGHTED'
    try:
        ob = _grid(4)
        n = len(ob.data.vertices)
        assert keys.key_points(bpy.context) == 3 * n
        bpy.context.scene.frame_set(10)
        _lift(ob, 2.0)
        assert keys.key_points(bpy.context) == 3 * n
        curves = compat.id_fcurves(ob.data)
        assert len(curves) == 3 * n, len(curves)
        for fc in curves:
            assert not weights.is_weighted(fc), fc.data_path
            assert [kp.co.x for kp in fc.keyframe_points] == [1, 10]
            if fc.array_index == 2:
                assert abs(fc.evaluate(5.5) - (fc.evaluate(1) + 1.0)) < 1e-4, fc.evaluate(5.5)
                assert abs(fc.evaluate(3.25) - (fc.evaluate(1) + 0.5)) < 1e-4, fc.evaluate(3.25)
    finally:
        prefs.default_in_tangent, prefs.default_out_tangent, prefs.default_tangent_weight = old
