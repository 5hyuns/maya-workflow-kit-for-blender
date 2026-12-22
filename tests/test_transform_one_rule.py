"""Move, Rotate and Scale read the same snapping: the held keys, each tool's Step Snap, and what V lands on."""

import inspect
from importlib import import_module
from types import SimpleNamespace

import bpy
from mathutils import Matrix, Quaternion, Vector

import kit

move = import_module(kit.MODULE + ".operators.manip_move")
snap = import_module(kit.MODULE + ".operators.snap_align")
hold = import_module(kit.MODULE + ".operators.hold")


def _clear():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)


def _fresh_snapping():
    scene = bpy.context.scene
    scene.pop(snap.STEP_PROP, None)
    ts = scene.tool_settings
    ts.use_snap = False
    ts.snap_elements = {'INCREMENT'}
    ts.use_snap_grid_absolute = False
    for flag in snap.STEP_FLAGS.values():
        setattr(ts, flag, True)
    return ts


def test_j_steps_every_tool_after_another_tools_step_snap():
    ts = _fresh_snapping()
    snap.set_step_snap(ts, 'TRANSLATE', 'RELATIVE')
    snap.set_step_snap(ts, 'TRANSLATE', 'OFF')
    for kind in snap.STEP_FLAGS:
        assert snap.step_snap_mode(ts, kind) == 'OFF', kind
    hold.begin(ts, "step")
    try:
        got = {kind: snap.step_snap_mode(ts, kind) for kind in snap.STEP_FLAGS}
    finally:
        hold.end(ts, "step")
    assert 'OFF' not in got.values(), got
    for kind in snap.STEP_FLAGS:
        assert snap.step_snap_mode(ts, kind) == 'OFF', kind


def test_absolute_step_works_in_a_move_drag():
    """The step of a drag along X, relative and absolute, through the drag's own method."""
    cls = move.ALLSET_OT_manip_move
    ctx = SimpleNamespace(region_data=SimpleNamespace(is_perspective=False, view_rotation=Quaternion(), view_matrix=Matrix.Identity(4),
                                                      perspective_matrix=Matrix.Identity(4),
                                                      window_matrix=Matrix.Identity(4)))
    drag = SimpleNamespace(_dmode='AXIS', _center=Vector((0.3, 0.0, 0.0)), _axis=lambda: Vector((1.0, 0.0, 0.0)))
    assert len(inspect.signature(cls._constrain).parameters) == 3
    off = move.step_offset(Vector((1.2, 0.0, 0.0)), drag._center, Matrix.Identity(3), 1.0, True,
                           lambda v: cls._constrain(drag, ctx, v))
    assert abs((drag._center + off).x - round((drag._center + off).x)) < 1e-5, off


def test_v_lands_on_vertices_cvs_and_locators():
    _clear()
    bpy.ops.mesh.primitive_cube_add(size=2, location=(50, 0, 0))
    cube = bpy.context.object
    bpy.ops.object.empty_add(location=(3, 4, 5))
    locator = bpy.context.object
    data = bpy.data.curves.new("curve1", 'CURVE')
    data.dimensions = '3D'
    spline = data.splines.new('NURBS')
    spline.points.add(3)
    for i, p in enumerate(spline.points):
        p.co = (i, 7, 0, 1)
    curve = bpy.data.objects.new("curve1", data)
    bpy.context.collection.objects.link(curve)
    curve.location.z = 2
    bpy.ops.mesh.primitive_cube_add(size=2, location=(-50, 0, 0))
    mover = bpy.context.object
    for ob in (cube, locator, curve):
        ob.select_set(False)
    mover.select_set(True)
    bpy.context.view_layer.update()
    assert not any((Vector(p) - Vector((1, 7, 2))).length < 1e-5 for p in move.snap_geometry(bpy.context)), "CVs not shown"
    bpy.context.view_layer.objects.active = curve
    curve.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.curve.select_all(action='DESELECT')
    got = [Vector(p) for p in move.snap_geometry(bpy.context)]

    def has(point):
        return any((p - Vector(point)).length < 1e-5 for p in got)
    bpy.ops.object.mode_set(mode='OBJECT')
    assert has((3, 4, 5)), "locator"
    assert all(has((i, 7, 2)) for i in range(4)), "CVs"
    assert has((51, 1, 1)), "vertex"
    assert not has((-49, 1, 1)), "the moved object is no target"
    locator.select_set(True)
    assert not any((Vector(p) - Vector((3, 4, 5))).length < 1e-5 for p in move.snap_geometry(bpy.context))
