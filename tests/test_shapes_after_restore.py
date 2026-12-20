"""Blend shapes stay on the mesh when a tool puts back the mesh from before its last step: a middle-drag of the Connect
Tool, a drag of Insert / Offset Edge Loop, a cancelled Shift-drag extrusion."""

from importlib import import_module

import bmesh
import bpy

import kit

connect_tool = import_module(kit.MODULE + ".operators.connect_tool")
edge_loops = import_module(kit.MODULE + ".operators.edge_loops")
manip = import_module(kit.MODULE + ".operators.manip")


def _cube(active=0):
    """A cube with two blend shapes (one raises the top by 1, one moves all points 2 along X), in edit mode."""
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.ops.mesh.primitive_cube_add(size=2)
    ob = bpy.context.active_object
    ob.shape_key_add(name="Basis")
    up, side = ob.shape_key_add(name="up"), ob.shape_key_add(name="side")
    for i, v in enumerate(ob.data.vertices):
        if v.co.z > 0:
            up.data[i].co.z += 1
        side.data[i].co.x += 2
    ob.active_shape_key_index = active
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='FACE')
    return ob


def _check(ob, count=None):
    """Each point keeps its blend shape offsets (a point between two: the mix of theirs), and the mesh still shows the
    blend shape that was picked."""
    if ob.mode == 'EDIT':
        top = max(v.co.z for v in bmesh.from_edit_mesh(ob.data).verts)
        assert abs(top - (2 if ob.active_shape_key_index == 1 else 1)) < 1e-5, f"another blend shape is shown: {top}"
    bpy.ops.object.mode_set(mode='OBJECT')
    keys = ob.data.shape_keys
    assert keys is not None and [k.name for k in keys.key_blocks] == ["Basis", "up", "side"], keys
    base, up, side = (k.data for k in keys.key_blocks)
    assert len(base) == len(ob.data.vertices) and (count is None or len(base) == count), len(base)
    bad = []
    for i in range(len(base)):
        want = ((base[i].co.z + 1) / 2, 2.0)
        got = (up[i].co.z - base[i].co.z, side[i].co.x - base[i].co.x)
        if max(abs(a - b) for a, b in zip(want, got)) > 1e-4:
            bad.append((i, tuple(base[i].co), got))
    assert not bad, f"{len(bad)} of {len(base)} points lost their blend shapes: {bad[:3]}"


def _upright_edges(bm):
    return [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) > 1.5]


def test_connect_tool_middle_drag():
    for active in (0, 1):
        ob = _cube(active)
        bm = bmesh.from_edit_mesh(ob.data)
        edges = _upright_edges(bm)[:2]
        assert connect_tool._connect(ob.name, bm, edges, (0.5, 1, 0.0))["made"]
        bmesh.update_edit_mesh(ob.data)
        assert connect_tool.redo_last(bpy.context)
        connect_tool.forget()
        _check(ob)


def test_edge_loop_drag_step_and_cancel():
    for active in (0, 1):
        ob = _cube(active)
        bm = bmesh.from_edit_mesh(ob.data)
        pre = edge_loops._PreMesh(bm, ob)
        for weight in (0.3, 0.6):
            pre.restore(bm)
            edge_loops.insert_loops(bm, _upright_edges(bm)[0], weight, 'RELATIVE', 2)
        bmesh.update_edit_mesh(ob.data)
        _check(ob)
        bpy.ops.object.mode_set(mode='EDIT')
        bm = bmesh.from_edit_mesh(ob.data)
        pre.restore(bm)
        pre.free()
        bmesh.update_edit_mesh(ob.data)
        _check(ob, 8)


def test_cancelled_shift_drag_extrusion():
    for active in (0, 1):
        ob = _cube(active)
        before = set(bpy.data.meshes), set(bpy.data.shape_keys)
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = bmesh.from_edit_mesh(ob.data)
        next(f for f in bm.faces if f.normal.z > 0.9).select_set(True)
        bmesh.update_edit_mesh(ob.data)
        state = manip.start_extrude(bpy.context)
        assert len(bmesh.from_edit_mesh(ob.data).verts) == 12
        manip.revert(state)
        manip.cleanup(state)
        assert (set(bpy.data.meshes), set(bpy.data.shape_keys)) == before, "a mesh or shape key data-block is left"
        _check(ob, 8)


def test_quad_draw_step_that_is_taken_back():
    symmetry = import_module(kit.MODULE + ".operators.quad_draw_symmetry")
    state = bpy.context.scene.allset_symmetry
    for active in (0, 1):
        ob = _cube(active)
        bm = bmesh.from_edit_mesh(ob.data)
        state.on, state.about, state.axis = True, 'OBJECT', 'X'
        try:
            stroke = symmetry.begin(bpy.context, ob, bm)
            stroke.prepare_backup()
            assert stroke.backup is not None
            bm.verts.new((2, 0, 0))
            stroke.rollback()
        finally:
            state.on = False
        bmesh.update_edit_mesh(ob.data)
        _check(ob, 8)


def test_failed_mirror_leaves_the_blend_shapes():
    rebuild = import_module(kit.MODULE + ".operators.extrude_rebuild")
    extrude = import_module(kit.MODULE + ".operators.extrude")
    spec = import_module(kit.MODULE + ".operators.poly_mirror").MIRROR
    for active in (0, 1):
        extrude.clear()
        ob = _cube(active)
        bm = bmesh.from_edit_mesh(ob.data)
        rec = extrude.Record("polyMirror1", bm.copy(), dict(spec.defaults), spec)
        native = spec.build

        def fail(bm, *_args, **_kw):
            bm.verts.new((5, 5, 5))
            raise ValueError("no valid mirror")
        spec.build = fail
        try:
            rebuild._run_node(ob, rec, bm, dict(spec.defaults), 1.0, None)
            raise AssertionError("the failed build must raise")
        except ValueError:
            pass
        finally:
            spec.build = native
        bmesh.update_edit_mesh(ob.data)
        _check(ob, 8)
