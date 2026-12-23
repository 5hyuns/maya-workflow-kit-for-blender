"""Step Snap Relative / Absolute of the Move, Rotate and Scale tools, like Maya, for every entry:

- Rotate: Absolute (snap relative off) rounds the value reached to whole steps, Relative rounds the turn
  (``manip_rotate.step_angle``), whichever entry set the mode (Tool Settings, the options marking menu, J held).
- Move: Absolute only with World axes; another axis orientation steps relative, and leaving World turns the tool's
  snap relative on, kept when World comes back (``snap_align.step_kind`` / ``follow_move_axis``).
- The options marking menus: Discrete Move / Discrete Rotate / Snap Scale flip only the tool's Step Snap, the
  Relative items (Relative Mode for Move) only its snap relative, each a check box of that state."""

from importlib import import_module
import math
from types import SimpleNamespace

import bpy
from mathutils import Matrix, Vector

import kit

snap = import_module(kit.MODULE + ".operators.snap_align")
hold = import_module(kit.MODULE + ".operators.hold")
manip_move = import_module(kit.MODULE + ".operators.manip_move")
mr = import_module(kit.MODULE + ".operators.manip_rotate")
settings_follow = import_module(kit.MODULE + ".operators.settings_follow")
menus = import_module(kit.MODULE + ".marking.menus")
modal = import_module(kit.MODULE + ".marking.modal")
draw = import_module(kit.MODULE + ".marking.draw")

KINDS = ('TRANSLATE', 'ROTATE', 'RESIZE')
MOVE_SLOT = 1


def _fresh():
    ts = bpy.context.scene.tool_settings
    hold.end_all(ts)
    bpy.context.scene.pop(snap.STEP_PROP, None)
    bpy.context.scene.transform_orientation_slots[MOVE_SLOT].type = 'GLOBAL'
    ts.use_snap = False
    ts.snap_elements = {'INCREMENT'}
    ts.use_snap_grid_absolute = False
    ts.use_snap_translate = ts.use_snap_rotate = ts.use_snap_scale = True
    ts.snap_angle_increment_3d = math.radians(15.0)
    snap.forget_absolute()
    return ts


def _cube(rotation=(0.0, 0.0, 0.0), location=(0.0, 0.0, 0.0)):
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    mesh = bpy.data.meshes.new("pCube1")
    ob = bpy.data.objects.new("pCube1", mesh)
    bpy.context.scene.collection.objects.link(ob)
    ob.rotation_euler = rotation
    ob.location = location
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.context.view_layer.update()
    return ob


def _window(fn):
    with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
        return fn()


def _run(action):
    assert _window(lambda: modal.run_action(bpy.context, action)) & {'FINISHED'}


def _snap_item(kind):
    return {'TRANSLATE': menus.OPT_MOVE.radial["E"][1].radial["E"][1],
            'ROTATE': menus.OPT_ROTATE.radial["SE"][1],
            'RESIZE': menus.OPT_SCALE.radial["E"][1]}[kind]


def _relative_item(kind):
    if kind == 'TRANSLATE':
        return next(i[1] for i in menus.OPT_MOVE.radial["E"][1].items if i[0] == "Relative Mode")
    if kind == 'ROTATE':
        return next(i[1] for i in menus.OPT_ROTATE.items if isinstance(i, tuple) and i[0] == "Relative")
    return menus.OPT_SCALE.radial["SE"][1]


def _button(kind, mode):
    assert bpy.ops.allset.step_snap('EXEC_DEFAULT', True, kind=kind, mode=mode) == {'FINISHED'}


# --- Rotate -------------------------------------------------------------------------------------------------------

DRAG = math.radians(-30.4722)


def _ring_drag(ts, orient_type, j_held=False):
    """One Rotate ring drag about Y by DRAG: the kit's ring drag value (manip_rotate.ALLSET_OT_manip_rotate._value,
    with the start the drag takes at its press), applied as the drag applies it. Returns ry in degrees."""
    ob = bpy.context.active_object
    drag = SimpleNamespace(_turn=DRAG, _flip=False, _precise=False, _start=mr.start_angle(bpy.context, 'Y'),
                           _kinds=lambda t: mr.snap_kinds(t))
    if j_held:
        hold.begin(ts, "step")
    try:
        value = mr.ALLSET_OT_manip_rotate._value(drag, bpy.context)
    finally:
        if j_held:
            hold.end(ts, "step")
    bpy.ops.transform.rotate(value=value, orient_axis='Y', orient_type=orient_type,
                             constraint_axis=(False, True, False))
    bpy.context.view_layer.update()
    return round(math.degrees(ob.rotation_euler.y), 3)


def _rotate_entries(mode):
    """Ways to put the Rotate tool's Step Snap in ``mode`` (snap on) -> (name, setup(ts) -> j_held)."""
    def button(_ts):
        _button('ROTATE', mode)
        return False

    def marking(_ts):
        _run(_snap_item('ROTATE'))                     # Discrete Rotate: on, in the start mode (Absolute)
        if mode == 'RELATIVE':
            _run(_relative_item('ROTATE'))
        return False

    def j(_ts):
        if mode == 'RELATIVE':
            _run(_relative_item('ROTATE'))             # snap stays off, relative on
        return True
    return {"Tool Settings Step Snap": button, "options marking menu": marking, "J held": j}


def test_rotate_absolute_rounds_the_value_relative_the_turn():
    want = {('ABSOLUTE', 10.0): -15.0, ('ABSOLUTE', 25.0): 0.0, ('ABSOLUTE', 0.0): -30.0,
            ('RELATIVE', 10.0): -20.0, ('RELATIVE', 25.0): -5.0, ('RELATIVE', 0.0): -30.0}
    bad = []
    for (mode, ry), value in want.items():
        for orient in ('LOCAL', 'GLOBAL'):
            for name, setup in _rotate_entries(mode).items():
                ts = _fresh()
                _cube((0.0, math.radians(ry), 0.0))
                j = setup(ts)
                got = _ring_drag(ts, orient, j)
                if abs(got - value) > 1e-3:
                    bad.append((mode, ry, orient, name, got, value))
    _fresh()
    assert not bad, bad


def test_rotate_two_drags():
    for mode, want in (('ABSOLUTE', (-15.0, -45.0)), ('RELATIVE', (-20.0, -50.0))):
        ts = _fresh()
        _cube((0.0, math.radians(10.0), 0.0))
        _button('ROTATE', mode)
        got = (_ring_drag(ts, 'LOCAL'), _ring_drag(ts, 'LOCAL'))
        assert all(abs(g - w) < 1e-3 for g, w in zip(got, want)), (mode, got, want)
    _fresh()


def test_step_angle():
    s = math.radians(15.0)
    assert abs(mr.step_angle(DRAG, s) - math.radians(-30)) < 1e-9
    assert abs(mr.step_angle(DRAG, s, 'ABSOLUTE', math.radians(10)) - math.radians(-25)) < 1e-9
    assert abs(mr.step_angle(DRAG, s, 'RELATIVE', math.radians(10)) - math.radians(-30)) < 1e-9
    assert mr.step_angle(0.3, 0.0, 'ABSOLUTE', 1.0) == 0.3


def test_absolute_base_is_the_rings_channel_on_any_axis_and_on_components():
    """Like Maya: the Y ring's Absolute step lands rotateY + turn on a whole step on any axis setting (object rotated
    (20, 10, 35): turn -25, not -30), and on picked vertices the base is still the object's rotateY."""
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.active_object
    ob.rotation_euler = [math.radians(a) for a in (20, 10, 35)]
    s = math.radians(15.0)
    start = mr.start_angle(bpy.context, 'Y')
    assert abs(start - math.radians(10)) < 1e-6, math.degrees(start)
    assert abs(mr.step_angle(math.radians(-30.6), s, 'ABSOLUTE', start) - math.radians(-25)) < 1e-6
    assert abs(mr.start_angle(bpy.context, 'X') - math.radians(20)) < 1e-6
    bpy.ops.object.mode_set(mode='EDIT')
    try:
        assert abs(mr.start_angle(bpy.context, 'Y') - math.radians(10)) < 1e-6
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')
    ob.rotation_euler = (0.0, 0.0, 0.0)
    assert abs(mr.step_angle(math.radians(-30.6), s, 'ABSOLUTE', mr.start_angle(bpy.context, 'Y'))
               - math.radians(-30)) < 1e-6


# --- Move ---------------------------------------------------------------------------------------------------------

def _move_result(ts, center=Vector((0.3, 0.0, 0.0))):
    """tx after a J-stepped Move drag of +1.4 along X (one grid unit steps), in the tool's mode."""
    absolute = snap.step_kind(ts, 'TRANSLATE') == 'ABSOLUTE'
    out = center + manip_move.step_offset(Vector((1.4, 0.0, 0.0)), center, Matrix.Identity(3), 1.0, absolute)
    return round(out.x, 6)


def _axis_entries():
    """Ways to set the Move tool's axis orientation: (name, fn(type))."""
    def tool_settings(otype):
        bpy.context.scene.transform_orientation_slots[MOVE_SLOT].type = otype

    def marking(otype):
        where = {'LOCAL': "NW", 'GLOBAL': "W", 'NORMAL': "NE"}
        if otype in where:
            _run(menus.OPT_MOVE.radial[where[otype]][1])
        else:
            _run(menus.OPT_MOVE.radial["SW"][1].radial["W"][1])        # Axis > Parent
    return {"Tool Settings Axis Orientation": tool_settings, "options marking menu": marking}


def _set_axis(entry, otype):
    entry(otype)
    settings_follow._move_axis()       # the message bus notify (a headless Blender runs no notifier loop)


def test_move_absolute_only_with_world_axes():
    bad = []
    ts = _fresh()
    _button('TRANSLATE', 'ABSOLUTE')
    if _move_result(ts) != 2.0:
        bad.append(("World Absolute", _move_result(ts)))
    ts = _fresh()
    _button('TRANSLATE', 'RELATIVE')
    if _move_result(ts) != 1.3:
        bad.append(("World Relative", _move_result(ts)))
    for name, entry in _axis_entries().items():
        for otype in ('LOCAL', 'PARENT', 'NORMAL'):
            ts = _fresh()
            _set_axis(entry, otype)
            if bpy.context.scene.transform_orientation_slots[MOVE_SLOT].type != otype:
                bad.append((name, otype, "axis not set"))
            _button('TRANSLATE', 'ABSOLUTE')                    # not offered: stays Relative
            got = {"mode": snap.step_snap_mode(ts, 'TRANSLATE'), "offered": snap.absolute_offered(
                bpy.context.scene, 'TRANSLATE'), "result": _move_result(ts)}
            if got != {"mode": 'RELATIVE', "offered": False, "result": 1.3}:
                bad.append((name, otype, got))
    _fresh()
    assert not bad, bad


def test_leaving_world_turns_relative_on_for_good():
    bad = []
    for name, entry in _axis_entries().items():
        ts = _fresh()
        _button('TRANSLATE', 'ABSOLUTE')
        _set_axis(entry, 'LOCAL')
        step_on = snap.step_snap_mode(ts, 'TRANSLATE')
        _set_axis(entry, 'GLOBAL')
        got = (step_on, snap.step_snap_mode(ts, 'TRANSLATE'), _move_result(ts))
        if got != ('RELATIVE', 'RELATIVE', 1.3):
            bad.append((name, "snap on", got))
        # snap off while the axis changes: the relative is still kept for the next time it steps
        ts = _fresh()
        _set_axis(entry, 'LOCAL')
        _set_axis(entry, 'GLOBAL')
        _button('TRANSLATE', 'TOGGLE')
        if snap.step_snap_mode(ts, 'TRANSLATE') != 'RELATIVE':
            bad.append((name, "snap off", snap.step_snap_mode(ts, 'TRANSLATE')))
        # turning relative off with another axis does nothing
        ts = _fresh()
        _set_axis(entry, 'LOCAL')
        _run(_relative_item('TRANSLATE'))
        if snap.step_kind(ts, 'TRANSLATE') != 'RELATIVE':
            bad.append((name, "relative off with Object", snap.step_kind(ts, 'TRANSLATE')))
        # Blender's Absolute Grid Snap switched on with the Move tool and another axis: still Relative
        ts = _fresh()
        _set_axis(entry, 'LOCAL')
        snap.note_absolute(ts)
        real = snap.active_kind
        snap.active_kind = lambda _context: 'TRANSLATE'
        try:
            ts.use_snap_grid_absolute = True
            snap.take_absolute(bpy.context)
        finally:
            snap.active_kind = real
        _set_axis(entry, 'GLOBAL')
        if snap.step_kind(ts, 'TRANSLATE') != 'RELATIVE' or ts.use_snap_grid_absolute:
            bad.append((name, "Blender's Absolute flag", snap.step_kind(ts, 'TRANSLATE'), ts.use_snap_grid_absolute))
    _fresh()
    assert not bad, bad


def test_reset_tool_brings_world_absolute_back():
    tool_settings = import_module(kit.MODULE + ".ui.tool_settings")
    ts = _fresh()
    _set_axis(_axis_entries()["Tool Settings Axis Orientation"], 'LOCAL')
    tool_settings.reset_maya_options(bpy.context, 'TRANSLATE')
    assert bpy.context.scene.transform_orientation_slots[MOVE_SLOT].type == 'GLOBAL'
    assert snap.step_kind(ts, 'TRANSLATE') == 'ABSOLUTE'
    _fresh()


# --- marking menu items ---------------------------------------------------------------------------------------------

STARTS = {(False, False): (), (True, False): ('ABSOLUTE',), (True, True): ('RELATIVE',),
          (False, True): ('RELATIVE', 'OFF')}


def _state(ts, kind):
    return (snap.own_step_on(ts, kind), snap.step_kind(ts, kind) == 'RELATIVE')


def _checks(kind):
    return (_window(lambda: draw.checked(_snap_item(kind))), _window(lambda: draw.checked(_relative_item(kind))))


def test_marking_menu_items_flip_one_flag_each():
    bad = []
    for kind in KINDS:
        for start, buttons in STARTS.items():
            for item, flip in ((_snap_item, (True, False)), (_relative_item, (False, True))):
                ts = _fresh()
                for mode in buttons:
                    _button(kind, mode)
                if _state(ts, kind) != start or _checks(kind) != start:
                    bad.append((kind, start, "start", _state(ts, kind), _checks(kind)))
                    continue
                _run(item(kind))
                want = (start[0] != flip[0], start[1] != flip[1])
                if _state(ts, kind) != want or _checks(kind) != want:
                    bad.append((kind, start, item.__name__, _state(ts, kind), _checks(kind), want))
    _fresh()
    assert not bad, bad


def test_relative_item_steps_relative_when_snap_turns_on():
    """Relative picked with snap off, then the snap item (or J held): the tool steps relative."""
    for kind in KINDS:
        ts = _fresh()
        _run(_relative_item(kind))
        assert snap.step_snap_mode(ts, kind) == 'OFF'
        hold.begin(ts, "step")
        try:
            assert snap.step_snap_mode(ts, kind) == 'RELATIVE', kind
        finally:
            hold.end(ts, "step")
        _run(_snap_item(kind))
        assert snap.step_snap_mode(ts, kind) == 'RELATIVE', kind
    _fresh()
