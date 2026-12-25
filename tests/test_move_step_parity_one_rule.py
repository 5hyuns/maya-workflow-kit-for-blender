"""Move manipulator Step Snap Absolute like Maya: an axis drag lands the moved coordinate on whole steps and keeps
the other coordinates where they were, also from a pivot off the grid and in a perspective view seen at an angle;
a plane drag rounds its two coordinates and keeps the third (``DragOffset._offset``, the drag of the Move
manipulator, of Ctrl+drag with the Ctrl+Drag on a Move Axis Snaps preference and of the pivot drag)."""
from importlib import import_module
from types import SimpleNamespace

import bpy
from mathutils import Matrix, Quaternion, Vector

import kit

mm = import_module(kit.MODULE + ".operators.manip_move")


def _rv3d():
    """A perspective view looking at the origin from (40, -60, 50)."""
    eye = Vector((40.0, -60.0, 50.0))
    rot = (-eye).to_track_quat('-Z', 'Y')
    view = (Matrix.Translation(eye) @ rot.to_matrix().to_4x4()).inverted()
    return SimpleNamespace(is_perspective=True, view_rotation=Quaternion(rot), view_matrix=view,
                           perspective_matrix=view, window_matrix=Matrix.Identity(4))


def _drag(mode, center, raw, **kw):
    drag = SimpleNamespace(_dmode=mode, _center=center, _frame=Matrix.Identity(3), _step_frame=Matrix.Identity(3),
                           _precise=False, _ctrl=False, _points=None, _edges=None, _anchor=(0, 0), _base=(0, 0),
                           **kw)
    cls = mm.ALLSET_OT_manip_move
    for name in ("_axis", "_normal", "_project", "_constrain", "_virtual"):
        setattr(drag, name, getattr(cls, name).__get__(drag))
    drag._mouse_offset = lambda context, x, y, from_pivot=False: raw
    return drag, cls


def _offset(mode, center, raw, **kw):
    drag, cls = _drag(mode, center, raw, **kw)
    ctx = SimpleNamespace(region=SimpleNamespace(x=0, y=0), region_data=_rv3d(), scene=bpy.context.scene)
    snap_kinds, grid_step = mm.snap_kinds, mm.grid_step
    mm.snap_kinds = lambda ts, ctrl=False: {"step"}
    mm.grid_step = lambda context: 1.0
    try:
        return cls._offset(drag, ctx, 10, 10)
    finally:
        mm.snap_kinds, mm.grid_step = snap_kinds, grid_step


def test_absolute_axis_step_rounds_only_the_moved_coordinate():
    snap_align = import_module(kit.MODULE + ".operators.snap_align")
    assert snap_align.step_kind(bpy.context.scene.tool_settings, 'TRANSLATE') == 'ABSOLUTE'
    center = Vector((3.13, 2.71, 0.4))
    for axis, raw in (('X', Vector((-9.06, 0.0, 0.0))), ('Y', Vector((0.0, 4.4, 0.0))),
                      ('Z', Vector((0.0, 0.0, -2.2)))):
        end = center + _offset('AXIS', center, raw, _daxis=axis)
        i = 'XYZ'.index(axis)
        for j in range(3):
            if j == i:
                assert abs(end[j] - round(end[j])) < 1e-4, (axis, tuple(end))
                assert abs(end[j] - round(center[j] + raw[j])) < 1e-4, (axis, tuple(end))
            else:
                assert abs(end[j] - center[j]) < 1e-5, (axis, tuple(end))


def test_absolute_plane_step_keeps_the_third_coordinate():
    center = Vector((3.13, 2.71, 0.4))
    end = center + _offset('PLANE', center, Vector((1.6, -2.2, 0.0)), _dplane='XY')
    assert abs(end.x - 5.0) < 1e-4 and abs(end.y - 1.0) < 1e-4 and abs(end.z - 0.4) < 1e-5, tuple(end)
