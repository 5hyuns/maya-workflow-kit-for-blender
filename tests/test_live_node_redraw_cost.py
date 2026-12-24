"""#972: while a modeling node's manipulator and In-View Editor show (Edit Mesh > Duplicate with Separate duplicated
faces off on a mesh of about 20k vertices, about 5k faces copied), a redraw with nothing changed does not read the
node's faces again: whether the copies are still the selection and where the manipulator sits are answered from the
last check until the mesh has an update. A selection change (also one of the same size) and a node edit still move
or hide them at the next redraw."""

import time
from importlib import import_module
from types import SimpleNamespace

import bmesh
import bpy

import kit


def m(name):
    return import_module(f"{kit.MODULE}.{name}")


def _scene():
    if bpy.context.active_object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=140, y_subdivisions=140, size=10.0)    # 19881 vertices
    ob = bpy.context.active_object
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.context.scene.tool_settings.mesh_select_mode = (False, False, True)
    _select(ob, lambda f: f.index % 4 == 0)
    return ob


def _select(ob, test):
    bm = bmesh.from_edit_mesh(ob.data)
    for f in bm.faces:
        f.select_set(False)
    for f in bm.faces:
        if test(f):
            f.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data, loop_triangles=False, destructive=False)
    bpy.context.view_layer.update()


def _view(ob):
    space = SimpleNamespace(type='VIEW_3D', show_gizmo=True, show_region_toolbar=False, show_region_header=True,
                            show_region_ui=False, show_object_viewport_mesh=True)
    return SimpleNamespace(space_data=space, edit_object=ob, active_object=ob, mode='EDIT_MESH')


class _Count:
    """Counts the calls of ``module.name`` (the full reads of the node's faces)."""

    def __init__(self, module, name):
        self.module, self.name, self.real, self.n = module, name, getattr(module, name), 0

    def __enter__(self):
        def counted(*args, **kw):
            self.n += 1
            return self.real(*args, **kw)
        setattr(self.module, self.name, counted)
        return self

    def __exit__(self, *_exc):
        setattr(self.module, self.name, self.real)


def _redraw(ivt, ctx, ob, times=20):
    """What one redraw asks per gizmo and draw callback, ``times`` over."""
    shown = None
    for _ in range(times):
        for _call in range(10):
            ob_, rec = ivt.record(ctx)
            shown = rec
        if shown is not None:
            for _call in range(3):
                ivt.cap_frame(ob, shown, cached=True)
    return shown


def test_idle_redraw_reads_the_node_once_and_a_selection_change_still_shows():
    ob = _scene()
    assert bpy.ops.allset.duplicate_face(separate=False) == {'FINISHED'}
    bpy.context.view_layer.update()
    record = m("operators.extrude_record")
    ivt = m("ui.in_view_target")
    ctx = _view(ob)
    copies = set(record.RECORDS[ob.name].sel[2])      # the selection Duplicate left: the copies
    assert len(copies) == 4900 and ob.data.total_face_sel == 4900, (len(copies), ob.data.total_face_sel)

    with _Count(record, "_selection_matches") as sel, _Count(ivt, "_cap_frame") as frame:
        t = time.perf_counter()
        rec = _redraw(ivt, ctx, ob)
        print(f"per redraw: {(time.perf_counter() - t) / 20 * 1000:.3f} ms")
        assert rec is not None, "the copies are selected: the manipulator / In-View Editor show"
        assert sel.n <= 1 and frame.n <= 1, f"idle redraws read the node's faces again ({sel.n}, {frame.n} times)"
        centre = ivt.cap_frame(ob, rec, cached=True)[0]
        assert (centre - ivt.cap_frame(ob, rec)[0]).length < 1e-6, "the kept frame is the frame"

        # the same number of faces, one copy swapped for an original face: the node's faces aren't the selection
        bm = bmesh.from_edit_mesh(ob.data)
        bm.faces.ensure_lookup_table()
        one = min(copies)
        other = next(f.index for f in bm.faces if f.index not in copies)
        _select(ob, lambda f: (f.index in copies and f.index != one) or f.index == other)
        assert ob.data.total_face_sel == 4900
        assert _redraw(ivt, ctx, ob, 2) is None, "a selection change hides the manipulator at the next redraw"
        _select(ob, lambda f: f.index in copies)
        assert _redraw(ivt, ctx, ob, 2) is not None, "selecting the copies again shows it"
        _select(ob, lambda f: False)
        assert _redraw(ivt, ctx, ob, 2) is None, "nothing selected: no manipulator"
        _select(ob, lambda f: f.index in copies)

    # a node edit (Local Translate Z) moves the manipulator at the next redraw
    before = ivt.cap_frame(ob, rec, cached=True)[0].copy()
    assert bpy.ops.allset.duplicate_face_edit(local_translate_z=0.5) == {'FINISHED'}
    bpy.context.view_layer.update()
    rec = _redraw(ivt, ctx, ob, 1)
    assert rec is not None
    after = ivt.cap_frame(ob, rec, cached=True)[0]
    assert (after - before).length > 0.1, (before, after)
    assert (after - ivt.cap_frame(ob, rec)[0]).length < 1e-6
