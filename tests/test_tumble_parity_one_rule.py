"""The Maya tumble: 0.4 degrees per pixel sideways (around the world up axis) and 0.6 degrees per pixel up / down
(around the view's own sideways axis), per UI-scaled pixel at Blender's default turntable sensitivity, the same
through a camera (the camera turns, locked channels stay). Every tumble entry starts the one tumble
(``view_nav.start_tumble`` -> ``allset.tumble_drag``); the rows of entries are in test_owner_routes_view_nav.py.
GUI (simulated drags, every entry): tests/gui/gui_tumble_parity.py."""

import math
from importlib import import_module

import bpy
from mathutils import Euler, Vector

import kit

view_nav = import_module(kit.MODULE + ".operators.view_nav")
view_furniture = import_module(kit.MODULE + ".ui.view_furniture")


def _aim(q):
    """(elevation, heading) in degrees of the direction ``q`` looks along."""
    d = q @ Vector((0.0, 0.0, -1.0))
    return math.degrees(math.asin(max(-1.0, min(1.0, d.z)))), math.degrees(math.atan2(d.y, d.x))


def _scale():
    return bpy.context.preferences.system.ui_scale or 1.0


def test_rates_at_blender_default_sensitivity():
    inputs = bpy.context.preferences.inputs
    assert abs(math.degrees(inputs.view_rotate_sensitivity_turntable) - 0.4) < 1e-4
    side, up = view_nav.tumble_rates(bpy.context)
    assert abs(math.degrees(side) * _scale() - 0.4) < 1e-6, math.degrees(side)
    assert abs(math.degrees(up) * _scale() - 0.6) < 1e-6, math.degrees(up)
    assert view_nav.TUMBLE_PITCH_RATIO == 1.5


def test_rates_follow_the_sensitivity_preference():
    inputs = bpy.context.preferences.inputs     # factory prefs of the test process, never saved
    old = inputs.view_rotate_sensitivity_turntable
    try:
        inputs.view_rotate_sensitivity_turntable = math.radians(0.2)
        side, up = view_nav.tumble_rates(bpy.context)
        assert abs(up / side - 1.5) < 1e-9
        assert abs(math.degrees(side) * _scale() - 0.2) < 1e-5
    finally:
        inputs.view_rotate_sensitivity_turntable = old


def test_turntable_100_px_each_way():
    q = Euler((1.1, 0.0, 0.8)).to_quaternion()
    rates = (math.radians(0.4), math.radians(0.6))
    e0, h0 = _aim(q)
    e1, h1 = _aim(view_nav.turntable(q, 100, 0, rates))
    assert abs(abs(h1 - h0) - 40.0) < 1e-3 and abs(e1 - e0) < 1e-4, (h1 - h0, e1 - e0)
    e2, h2 = _aim(view_nav.turntable(q, 0, 100, rates))
    assert abs(abs(e2 - e0) - 60.0) < 1e-3 and abs(h2 - h0) < 1e-4, (e2 - e0, h2 - h0)
    assert e2 > e0          # dragging up tilts the view up, like Maya's tumble
    # one rate for both ways (the ViewCube) keeps its old turn
    e3, _h3 = _aim(view_nav.turntable(q, 0, 100, rates[0]))
    assert abs(abs(e3 - e0) - 40.0) < 1e-3


def test_turntable_is_the_sum_of_its_steps():
    """The tumble is taken from the press: ten 10 px steps = one 100 px step (no drift)."""
    q = Euler((1.1, 0.0, 0.8)).to_quaternion()
    rates = (math.radians(0.4), math.radians(0.6))
    whole = view_nav.turntable(q, 70, 100, rates)
    step = q
    for _ in range(10):
        step = view_nav.turntable(step, 7, 10, rates, reverse=1.0)
    assert whole.rotation_difference(step).angle < 1e-5


def _camera(locked_x=False):
    data = bpy.data.cameras.new("tumbleCam")
    cam = bpy.data.objects.new("tumbleCam", data)
    bpy.context.scene.collection.objects.link(cam)
    cam.location = (10.0, -10.0, 6.0)
    cam.rotation_euler = (1.1, 0.0, 0.8)
    cam.lock_rotation[0] = locked_x
    bpy.context.view_layer.update()
    return cam


def _rv3d():
    win = bpy.context.window_manager.windows[0]
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    return area, next(r for r in area.regions if r.type == 'WINDOW')


def test_camera_tumble_turns_the_camera_at_the_same_rates():
    cam = _camera()
    area, region = _rv3d()
    rates = (math.radians(0.4), math.radians(0.6))
    try:
        with bpy.context.temp_override(window=bpy.context.window_manager.windows[0], area=area, region=region):
            rv = bpy.context.region_data
            rv.view_location = cam.location + cam.matrix_world.to_quaternion() @ Vector((0.0, 0.0, -10.0))
            e0, h0 = _aim(cam.matrix_world.to_quaternion())
            tumble = view_nav.CameraTumble(bpy.context, cam)
            tumble.turn(0, 100, rates)
            bpy.context.view_layer.update()
            e1, h1 = _aim(cam.matrix_world.to_quaternion())
            assert abs((e1 - e0) - 60.0) < 1e-3 and abs(h1 - h0) < 1e-4, (e1 - e0, h1 - h0)
            tumble.turn(100, 0, rates)
            bpy.context.view_layer.update()
            e2, h2 = _aim(cam.matrix_world.to_quaternion())
            assert abs(abs(h2 - h0) - 40.0) < 1e-3 and abs(e2 - e0) < 1e-4, (h2 - h0, e2 - e0)
            tumble.cancel(bpy.context)
            bpy.context.view_layer.update()
            assert abs(_aim(cam.matrix_world.to_quaternion())[0] - e0) < 1e-4
    finally:
        bpy.data.objects.remove(cam)


def test_camera_tumble_keeps_locked_channels():
    cam = _camera(locked_x=True)
    area, region = _rv3d()
    try:
        with bpy.context.temp_override(window=bpy.context.window_manager.windows[0], area=area, region=region):
            x0 = cam.rotation_euler.x
            view_nav.CameraTumble(bpy.context, cam).turn(0, 100, view_nav.tumble_rates(bpy.context))
            assert abs(cam.rotation_euler.x - x0) < 1e-6
    finally:
        bpy.data.objects.remove(cam)


def test_viewcube_uses_the_tumble_owner():
    assert view_furniture.turntable is view_nav.turntable
    assert view_furniture.CameraTumble is view_nav.CameraTumble


def test_tumble_drag_registered_and_not_recorded():
    assert hasattr(bpy.types, "ALLSET_OT_tumble_drag")
    repeat = import_module(kit.MODULE + ".operators.repeat_maya")
    assert "ALLSET_OT_tumble_drag" in repeat.NON_COMMANDS
    assert "ALLSET_OT_tumble_drag" in view_nav.NAV_MODALS        # the Alt+LMB+MMB chord watcher sees it
    colors = import_module(kit.MODULE + ".ui.component_colors")
    assert "ALLSET_OT_tumble_drag" in colors.NAVIGATION


def test_axis_lock_tumble_goes_to_the_owner():
    """Alt+Shift+LMB no longer turns the view itself: it starts the one tumble on one axis."""
    import inspect
    src = inspect.getsource(view_nav.ALLSET_OT_view_axis_lock)
    assert "start_tumble(" in src and "view_rotation =" not in src
