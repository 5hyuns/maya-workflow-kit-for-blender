"""Vertices made from keyed ones move with them, like in Maya: Extrude, duplicate, Merge, Subdivide, Bevel, the kit's
polygon nodes with other values later, undo, frame changes and more keys afterwards."""

import os
import tempfile
from importlib import import_module

import bmesh
import bpy

import kit

guard = import_module(kit.MODULE + ".operators.point_key_guard")
motion = import_module(kit.MODULE + ".operators.point_key_motion")


def _fresh():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.data.orphans_purge(do_recursive=True)
    bpy.context.scene.frame_set(1)


def _pick(test, mode=0):
    if bpy.context.mode != 'EDIT_MESH':
        bpy.ops.object.mode_set(mode='EDIT')
    bpy.context.tool_settings.mesh_select_mode = [i == mode for i in range(3)]
    bm = bmesh.from_edit_mesh(bpy.context.edit_object.data)
    for part in (bm.verts, bm.edges, bm.faces):
        for x in part:
            x.select_set(False)
    for x in (bm.verts, bm.edges, bm.faces)[mode]:
        if test(x):
            x.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(bpy.context.edit_object.data)
    bpy.context.view_layer.update()


def _ramp(test=lambda v: True, n=6, up=lambda co: 1 + co.x):
    """A grid in Edit Mode whose vertices (those of ``test``) are keyed flat at frame 1 and ``up`` higher at 10."""
    _fresh()
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=n, y_subdivisions=n, size=2)
    ob = bpy.context.active_object
    _pick(test)
    assert bpy.ops.allset.set_key() == {'FINISHED'}
    bpy.context.scene.frame_set(10)
    bm = bmesh.from_edit_mesh(ob.data)
    for v in bm.verts:
        if v.select:
            v.co.z = up(v.co)
    bmesh.update_edit_mesh(ob.data)
    assert bpy.ops.allset.set_key() == {'FINISHED'}
    bpy.context.scene.frame_set(1)
    bpy.ops.ed.undo_push(message="keyed")
    return ob


def _points(ob):
    verts = bmesh.from_edit_mesh(ob.data).verts if ob.mode == 'EDIT' else ob.data.vertices
    return [v.co.copy() for v in verts]


def _ups(ob):
    """[(place at frame 1, how far up the vertex goes until frame 10)]"""
    bpy.context.scene.frame_set(1)
    a = _points(ob)
    bpy.context.scene.frame_set(10)
    b = _points(ob)
    bpy.context.scene.frame_set(1)
    assert len(a) == len(b)
    return [(p, q.z - p.z) for p, q in zip(a, b)]


def _on_ramp(ob, count=None, tol=2e-3):
    ups = _ups(ob)
    assert count is None or len(ups) == count, (len(ups), count)
    wrong = [(tuple(round(c, 3) for c in p), round(u, 3)) for p, u in ups if abs(u - 1 - p.x) > tol]
    assert not wrong, f"{len(wrong)} of {len(ups)} vertices move otherwise: {wrong[:5]}"
    assert not any(fc.mute for fc in guard.vertex_curves(ob.data)) and guard.OFF not in ob.data


def _both_modes(ob, count=None, tol=2e-3):
    _on_ramp(ob, count, tol)
    bpy.ops.object.mode_set(mode='OBJECT')
    _on_ramp(ob, count, tol)


def _inner(f):
    c = f.calc_center_median()
    return abs(c.x) < 0.5 and abs(c.y) < 0.5


def test_extrude_and_drag():
    """The extruded faces keep the height they were dragged to, and go up with the ones they came from."""
    ob = _ramp()
    _pick(_inner, 2)
    bpy.ops.mesh.extrude_region_move(TRANSFORM_OT_translate={"value": (0, 0, 0.5)})
    bpy.context.view_layer.update()
    bpy.ops.transform.translate(value=(0, 0, 0.25))
    bpy.context.view_layer.update()
    high = sum(abs(p.z - 0.75) < 1e-4 for p in _points(ob))
    assert high >= 9, high
    count = len(_points(ob))
    _both_modes(ob, count)
    assert sum(abs(p.z - 0.75) < 1e-4 for p in _points(ob)) == high


def test_extrude_at_another_frame():
    ob = _ramp()
    bpy.context.scene.frame_set(10)
    _pick(_inner, 2)
    bpy.ops.mesh.extrude_region_move(TRANSFORM_OT_translate={"value": (0, 0, 0.5)})
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.view_layer.update()
    _on_ramp(ob)
    assert sum(abs(p.z - 0.5) < 1e-4 for p in _points(ob)) >= 9


def test_mixed_vertices():
    for op, mode, test in (
            (lambda: bpy.ops.mesh.merge(type='CENTER'), 0, lambda v: v.index in (23, 24)),
            (lambda: bpy.ops.mesh.remove_doubles(threshold=0.4), 0, lambda v: v.index in (16, 17, 30, 31)),
            (lambda: bpy.ops.mesh.subdivide(number_cuts=3), 2, _inner),
            (lambda: bpy.ops.mesh.bevel(offset=0.1, segments=2, affect='EDGES'), 1,
             lambda e: all(abs(v.co.x) < 0.1 and abs(v.co.y) < 0.5 for v in e.verts)),
            (lambda: bpy.ops.mesh.poke(), 2, _inner),
            (lambda: bpy.ops.mesh.duplicate(), 2, _inner),
            (lambda: bpy.ops.mesh.inset(thickness=0.1), 2, _inner)):
        ob = _ramp()
        before = len(_points(ob))
        _pick(test, mode)
        assert op() == {'FINISHED'}
        bpy.context.view_layer.update()
        count = len(_points(ob))
        assert count != before
        _both_modes(ob, count)


def test_next_to_vertices_without_keys():
    """A vertex made from a keyed one and one without keys goes half the way."""
    ob = _ramp(lambda v: v.index == 24, up=lambda co: 1.0)
    _pick(lambda v: v.index in (24, 25))
    bpy.ops.mesh.merge(type='CENTER')
    bpy.context.view_layer.update()
    ups = [round(u, 3) for _p, u in _ups(ob) if abs(u) > 1e-3]
    assert ups == [0.5], ups


def test_the_curve_between_the_keys():
    """Handles and interpolation are mixed too."""
    ob = _ramp()
    for i, fc in enumerate(guard.vertex_curves(ob.data)):
        for kp in fc.keyframe_points:
            kp.handle_left_type = kp.handle_right_type = 'FREE'
            kp.handle_right = (kp.co[0] + 3, kp.co[1] + (0.6 if fc.array_index == 2 else 0))
            kp.handle_left = (kp.co[0] - 3, kp.co[1] - (0.2 if fc.array_index == 2 else 0))
        fc.update()
    ob.data.animation_data.action.update_tag()
    bpy.context.view_layer.update()
    _pick(_inner, 2)
    bpy.context.scene.frame_set(4)
    old = _points(ob)[24].z
    bpy.context.scene.frame_set(1)
    bpy.ops.mesh.subdivide(number_cuts=1)
    bpy.context.view_layer.update()
    bpy.context.scene.frame_set(4)
    pts = _points(ob)
    assert abs(pts[24].z - old) < 1e-4
    near = {round(p.x, 3): p.z for p in pts[49:]}
    a, b, mid = (next(z for x, z in near.items() if abs(x - want) < 1e-2) for want in (-1 / 3, 0, -1 / 6))
    assert abs(mid - (a + b) / 2) < 1e-3, (a, b, mid)


def test_undo_and_redo():
    ob = _ramp()
    name = ob.name
    _pick(_inner, 2)
    bpy.ops.ed.undo_push(message="picked")
    bpy.ops.mesh.extrude_region_move(TRANSFORM_OT_translate={"value": (0, 0, 0.5)})
    bpy.context.view_layer.update()
    bpy.ops.ed.undo_push(message="extruded")
    count = len(_points(ob))
    _on_ramp(ob, count)
    bpy.ops.ed.undo()
    ob = bpy.data.objects[name]
    bpy.context.view_layer.update()
    _on_ramp(ob, 49)
    assert all(abs(p.z) < 1e-4 for p in _points(ob)), "back on the plane"
    assert len(guard.vertex_curves(ob.data)) == 49 * 3
    bpy.ops.ed.redo()
    ob = bpy.data.objects[name]
    bpy.context.view_layer.update()
    _on_ramp(ob, count)
    assert sum(abs(p.z - 0.5) < 1e-4 for p in _points(ob)) >= 9


def test_keys_set_after_an_extrusion():
    """The drag belongs to the extrusion; a later move is keyed at its frame only."""
    ob = _ramp()
    _pick(_inner, 2)
    bpy.ops.mesh.extrude_region_move(TRANSFORM_OT_translate={"value": (0, 0, 0.5)})
    bpy.context.view_layer.update()
    bpy.context.scene.frame_set(20)
    bpy.ops.transform.translate(value=(0, 0, 2))
    assert bpy.ops.allset.set_key() == {'FINISHED'}
    top = [i for i, v in enumerate(bmesh.from_edit_mesh(ob.data).verts) if v.select]
    _on_ramp(ob)
    bpy.context.scene.frame_set(20)
    assert all(abs(_points(ob)[i].z - (3.5 + _points(ob)[i].x)) < 2e-3 for i in top)


def test_the_kit_extrude_and_its_values():
    """Extrude as a node: another thickness or more divisions later, at any frame."""
    ob = _ramp()
    _pick(_inner, 2)
    assert bpy.ops.allset.extrude('EXEC_DEFAULT', thickness=0.5) == {'FINISHED'}
    bpy.context.view_layer.update()
    _on_ramp(ob)
    top = max(p.z for p in _points(ob))
    assert top > 0.1
    extrude = import_module(kit.MODULE + ".operators.extrude")
    rebuild = import_module(kit.MODULE + ".operators.extrude_rebuild")
    units = import_module(kit.MODULE + ".operators.units")
    for frame, change in ((10, {"thickness": 1.0}), (1, {"divisions": 3}), (10, {"divisions": 1, "thickness": 0.25})):
        bpy.context.scene.frame_set(frame)
        rec = extrude.RECORDS[ob.name]
        params = dict(rec.params, **change)
        rebuild.run(ob, rec, params, units.maya_unit(bpy.context.scene))
        bpy.context.view_layer.update()
        _on_ramp(ob)
        want = top * params["thickness"] / 0.5
        got = max(p.z for p in _points(ob))
        assert abs(got - want) < 1e-3, (change, got, want)


def _keyed_after_extrude(mode):
    """The middle face of a 3 x 3 grid extruded by 0.5, then its top keyed there at frame 1 and 2 higher at 10."""
    _fresh()
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=3, y_subdivisions=3, size=2)
    ob = bpy.context.active_object
    _pick(_inner, 2)
    assert bpy.ops.allset.extrude('EXEC_DEFAULT', thickness=0.5) == {'FINISHED'}
    assert bpy.ops.allset.set_key() == {'FINISHED'}
    bpy.context.scene.frame_set(10)
    bm = bmesh.from_edit_mesh(ob.data)
    for v in bm.verts:
        if v.select:
            v.co.z += 2
    bmesh.update_edit_mesh(ob.data)
    assert bpy.ops.allset.set_key() == {'FINISHED'}
    bpy.context.scene.frame_set(1)
    bpy.ops.object.mode_set(mode=mode)
    return ob


def _change(ob, **values):
    """Other values for the extrusion, as the Attribute Editor sets them."""
    history = import_module(kit.MODULE + ".operators.model_history")
    rec = history.ensure(ob)
    assert rec is not None, "the node can be changed while the mesh is its result"
    rebuild = import_module(kit.MODULE + ".operators.extrude_rebuild")
    units = import_module(kit.MODULE + ".operators.units")
    rebuild.preview(ob, rec, dict(rec.params, **values), units.maya_unit(bpy.context.scene))
    if rec.fast_preview:
        rebuild.capture_preview(ob, rec)
    else:
        history.update(ob, rec)
    rec.live = rec.fast_preview = False
    bpy.context.view_layer.update()


def _tops(ob):
    """{height: number of vertices} off the plane at frame 1, and at frame 10."""
    out = []
    for frame in (1, 10):
        bpy.context.scene.frame_set(frame)
        heights = [round(p.z, 3) for p in _points(ob)]
        out.append({z: heights.count(z) for z in sorted(set(heights)) if z})
    bpy.context.scene.frame_set(1)
    return out


def test_the_extrusion_changes_below_later_keys():
    """Keys set on the result of an extrusion: another thickness moves them at every frame."""
    for mode in ('EDIT', 'OBJECT'):
        ob = _keyed_after_extrude(mode)
        n = len(guard.vertex_curves(ob.data)) // 3
        assert n == 4, n
        assert _tops(ob) == [{0.5: 4}, {2.5: 4}], _tops(ob)
        _change(ob, thickness=1.0)
        assert _tops(ob) == [{1.0: 4}, {3.0: 4}], (mode, _tops(ob))
        _change(ob, thickness=0.25)
        assert _tops(ob) == [{0.25: 4}, {2.25: 4}], (mode, _tops(ob))


def test_more_divisions_below_later_keys():
    """The vertices at the top stay the keyed ones, also back to one division."""
    for mode in ('EDIT', 'OBJECT'):
        ob = _keyed_after_extrude(mode)
        _change(ob, divisions=2)
        assert _tops(ob) == [{0.25: 4, 0.5: 4}, {0.25: 4, 2.5: 4}], (mode, _tops(ob))
        _change(ob, divisions=1)
        assert _tops(ob) == [{0.5: 4}, {2.5: 4}], (mode, _tops(ob))
        _change(ob, thickness=1.0)
        assert _tops(ob) == [{1.0: 4}, {3.0: 4}], (mode, _tops(ob))


def test_undo_of_a_change_below_later_keys():
    for mode in ('EDIT', 'OBJECT'):
        ob = _keyed_after_extrude(mode)
        name = ob.name
        bpy.ops.ed.undo_push(message="keyed")
        _change(ob, thickness=1.0)
        bpy.ops.ed.undo_push(message="thicker")
        assert _tops(ob) == [{1.0: 4}, {3.0: 4}], (mode, _tops(ob))
        bpy.ops.ed.undo()
        ob = bpy.data.objects[name]
        bpy.context.view_layer.update()
        assert _tops(ob) == [{0.5: 4}, {2.5: 4}], (mode, _tops(ob))
        bpy.ops.ed.redo()
        ob = bpy.data.objects[name]
        bpy.context.view_layer.update()
        assert _tops(ob) == [{1.0: 4}, {3.0: 4}], (mode, _tops(ob))


def test_save_and_reopen():
    ob = _ramp()
    name = ob.name
    _pick(_inner, 2)
    bpy.ops.mesh.extrude_region_move(TRANSFORM_OT_translate={"value": (0, 0, 0.5)})
    bpy.ops.object.mode_set(mode='OBJECT')
    path = os.path.join(tempfile.mkdtemp(), "new.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    ob = bpy.data.objects[name]
    _on_ramp(ob)
    bpy.context.view_layer.objects.active = ob
    _pick(_inner, 2)
    bpy.ops.mesh.subdivide(number_cuts=1)
    _both_modes(ob)


def test_too_many_keys_to_keep():
    """Then the keys go off as a whole: no vertex plays a wrong one."""
    ob = _ramp(lambda v: v.index in (24, 25))
    old, motion.MAX_KEYS = motion.MAX_KEYS, 1
    try:
        guard.store_motion(ob.data)
        assert motion.TIMES not in ob.data
        _pick(lambda v: v.index in (24, 25))
        bpy.ops.mesh.merge(type='CENTER')
        bpy.context.view_layer.update()
        assert all(fc.mute for fc in guard.vertex_curves(ob.data)) and guard.stale(ob.data)
    finally:
        motion.MAX_KEYS = old
