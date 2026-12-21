"""What V snapping lands on, for the Move drag, the extrude manipulators and the curve and Distance tools, which share
the list: vertices, locators, joints, the CVs of a curve only while it shows them, a pivot only while its selection
handle is shown."""

from importlib import import_module

import bpy
from mathutils import Vector

import kit

move = import_module(kit.MODULE + ".operators.manip_move")


def _clear():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.context.view_layer.update()


def _select(*obs):
    for ob in bpy.context.view_layer.objects:
        ob.select_set(ob in obs)
    bpy.context.view_layer.objects.active = obs[-1] if obs else None
    bpy.context.view_layer.update()


def _has(point, context=None):
    return any((Vector(p) - Vector(point)).length < 1e-5 for p in move.snap_geometry(context or bpy.context))


def _curve():
    data = bpy.data.curves.new("curve1", 'CURVE')
    data.dimensions = '3D'
    spline = data.splines.new('NURBS')
    spline.points.add(3)
    for i, p in enumerate(spline.points):
        p.co, p.select = (i, 7, 2, 1), i == 0
    ob = bpy.data.objects.new("curve1", data)
    bpy.context.collection.objects.link(ob)
    return ob


def test_cvs_only_while_they_show():
    _clear()
    curve = _curve()
    _select()
    assert not _has((1, 7, 2)), "no CV shows in Object Mode"
    _select(curve)
    bpy.ops.object.mode_set(mode='EDIT')
    assert _has((1, 7, 2)) and not _has((0, 7, 2)), "the CVs the drag doesn't move"
    bpy.ops.object.mode_set(mode='OBJECT')


def test_locators_but_no_groups():
    _clear()
    bpy.ops.object.empty_add(location=(3, 4, 5))
    locator = bpy.context.object
    bpy.ops.object.empty_add(location=(-3, 4, 5))
    group = bpy.context.object
    bpy.ops.mesh.primitive_cube_add(size=2, location=(20, 0, 0))
    bpy.context.object.parent = group
    _select()
    assert _has((3, 4, 5)) and not _has((-3, 4, 5))
    _select(locator)
    assert not _has((3, 4, 5)), "the moved locator is no target"


def test_joints():
    _clear()
    bpy.ops.object.armature_add(location=(1, 2, 3))
    arm = bpy.context.object
    _select()
    assert _has((1, 2, 3))
    _select(arm)
    assert not _has((1, 2, 3)), "a moved skeleton is no target"
    bpy.ops.object.mode_set(mode='POSE')
    for bone in arm.pose.bones:
        import_module(kit.MODULE + ".ui.channel_box").set_bone_selected(bone, True)
    assert not _has((1, 2, 3)), "a moved joint is no target"
    bpy.ops.object.mode_set(mode='OBJECT')


def test_a_pivot_only_with_its_selection_handle():
    _clear()
    bpy.ops.mesh.primitive_cube_add(size=2, location=(5, 6, 7))
    cube = bpy.context.object
    _select()
    win = bpy.context.window_manager.windows[0]
    area = next((a for a in win.screen.areas if a.type == 'VIEW_3D'), None)
    if area is None:
        raise kit.Skip("no 3D View")
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with bpy.context.temp_override(window=win, area=area, region=region):
        assert not _has((5, 6, 7)) and _has((6, 7, 8))
        cube.allset_display_handle = True
        bpy.context.view_layer.update()
        assert _has((5, 6, 7))
        cube.select_set(True)
        assert not _has((5, 6, 7))


def _tool_has(point):
    snap = import_module(kit.MODULE + ".operators.curve_snap")
    return any((Vector(p) - Vector(point)).length < 1e-5 for p in snap.gather(bpy.context).points)


def test_the_curve_tools_snap_to_the_same_things():
    """A tool that places a new point moves nothing, so the selected objects are targets too."""
    _clear()
    curve = _curve()
    bpy.ops.object.empty_add(location=(3, 4, 5))
    locator = bpy.context.object
    bpy.ops.object.armature_add(location=(1, 2, 3))
    arm = bpy.context.object
    bpy.ops.mesh.primitive_cube_add(size=2, location=(5, 6, 7))
    cube = bpy.context.object
    for picked in ((), (locator, arm, cube)):
        _select(*picked)
        assert _tool_has((3, 4, 5)) and _tool_has((1, 2, 3)) and _tool_has((6, 7, 8)), picked
        assert not _tool_has((5, 6, 7)) and not _tool_has((1, 7, 2)), "no pivot, no CV of a curve in Object Mode"
    _select(curve)
    bpy.ops.object.mode_set(mode='EDIT')
    assert _tool_has((1, 7, 2)) and _tool_has((0, 7, 2)), "every shown CV, the selected one too"
    bpy.ops.object.mode_set(mode='OBJECT')
