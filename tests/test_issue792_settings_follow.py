"""#792: a setting changed in Blender's own menus and the kit's control for it stay the same: snap kinds without a
button, mirror flags outside edit mode, Auto Keying, Grid Scale, Absolute Grid Snap, and the Outliner's eye on members
of a display layer."""

from importlib import import_module

import bpy

import kit

buttons = import_module(kit.MODULE + ".ui.status_line_buttons")
symmetry = import_module(kit.MODULE + ".operators.symmetry")
auto_key = import_module(kit.MODULE + ".operators.auto_key")
units = import_module(kit.MODULE + ".operators.units")
grid = import_module(kit.MODULE + ".ui.maya_grid")
ow = import_module(kit.MODULE + ".operators.option_windows")
owd = import_module(kit.MODULE + ".operators.option_windows_display")
snap = import_module(kit.MODULE + ".operators.snap_align")
follow = import_module(kit.MODULE + ".operators.settings_follow")
layers = import_module(kit.MODULE + ".ui.layer_editor")
dag = import_module(kit.MODULE + ".operators.dag")


def _ts():
    return bpy.context.scene.tool_settings


def _upd():
    bpy.context.view_layer.update()


def _clear():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for coll in layers.layers(bpy.context.scene):
        layers.delete_layer(bpy.context.scene, coll)
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)


def _cubes(n):
    _clear()
    out = []
    for i in range(n):
        bpy.ops.mesh.primitive_cube_add(location=(3 * i, 0, 0))
        out.append(bpy.context.active_object)
    _upd()
    return out


# --- 1. snap buttons ------------------------------------------------------------------------------------

def _snap(on, elements):
    ts = _ts()
    ts.snap_elements = elements
    ts.use_snap = on
    return ts


def test_last_button_off_turns_the_other_kinds_off():
    for extra in ({'FACE'}, {'EDGE_MIDPOINT'}, {'FACE_PROJECT'}, {'FACE', 'EDGE_MIDPOINT', 'VOLUME'}):
        ts = _snap(True, {'GRID'} | extra)
        buttons.toggle_snap(ts, "GRID")
        assert not ts.use_snap, (extra, set(ts.snap_elements))


def test_another_lit_button_keeps_snapping():
    ts = _snap(True, {'GRID', 'VERTEX', 'FACE'})
    buttons.toggle_snap(ts, "GRID")
    assert ts.use_snap and set(ts.snap_elements) == {'VERTEX', 'FACE'}, set(ts.snap_elements)
    buttons.toggle_snap(ts, "POINT")
    assert not ts.use_snap


def test_step_snap_stays_on():
    ts = _snap(True, {'GRID', 'FACE', 'INCREMENT'})
    buttons.toggle_snap(ts, "GRID")
    assert ts.use_snap and set(ts.snap_elements) == {'INCREMENT'}, set(ts.snap_elements)
    ts.use_snap = False


# --- 2. symmetry ----------------------------------------------------------------------------------------

def _sym(mode="OFF"):
    sym = bpy.context.scene.allset_symmetry
    symmetry.set_mode(sym, mode)
    return sym


def test_mirror_in_object_mode_turns_symmetry_on_and_survives_edit_mode():
    ob, = _cubes(1)
    sym = _sym()
    symmetry.follow(bpy.context.scene)
    ob.data.use_mirror_y = True
    symmetry.follow(bpy.context.scene)                  # what the message bus calls
    assert symmetry.mode_of(sym) == "OBJECT_Y", symmetry.mode_of(sym)
    bpy.ops.object.mode_set(mode='EDIT')
    _upd()
    assert ob.data.use_mirror_y and symmetry.mode_of(sym) == "OBJECT_Y"
    bpy.ops.object.mode_set(mode='OBJECT')
    ob.data.use_mirror_y = False
    symmetry.follow(bpy.context.scene)
    assert symmetry.mode_of(sym) == "OFF"


def test_mirror_just_before_edit_mode_is_kept():
    ob, = _cubes(1)
    sym = _sym()
    symmetry.follow(bpy.context.scene)
    ob.data.use_mirror_x = True                         # nothing looks before Edit Mode
    bpy.ops.object.mode_set(mode='EDIT')
    _upd()
    assert ob.data.use_mirror_x and symmetry.mode_of(sym) == "OBJECT_X", symmetry.mode_of(sym)
    bpy.ops.object.mode_set(mode='OBJECT')


def test_another_active_mesh_changes_nothing():
    a, b = _cubes(2)
    sym = _sym("OBJECT_X")
    bpy.context.view_layer.objects.active = a
    a.data.use_mirror_x = True
    symmetry.forget_flags()
    symmetry.follow(bpy.context.scene)
    bpy.context.view_layer.objects.active = b           # its flags are off: no edit of the user's
    symmetry.follow(bpy.context.scene)
    _upd()
    assert symmetry.mode_of(sym) == "OBJECT_X"
    bpy.ops.object.mode_set(mode='EDIT')
    _upd()
    assert b.data.use_mirror_x
    bpy.ops.object.mode_set(mode='OBJECT')
    _sym()


def test_paint_reflection_leaves_symmetry_alone():
    ob, = _cubes(1)
    sym = _sym()
    ob.vertex_groups.new(name="g")
    bpy.ops.object.mode_set(mode='WEIGHT_PAINT')
    symmetry.follow(bpy.context.scene)
    ob.data.use_mirror_x = True
    symmetry.follow(bpy.context.scene)
    bpy.ops.object.mode_set(mode='OBJECT')
    _upd()
    assert symmetry.mode_of(sym) == "OFF"


def test_undo_is_no_mirror_edit():
    ob, = _cubes(1)
    sym = _sym("OBJECT_X")
    symmetry.follow(bpy.context.scene)
    ob.data.use_mirror_x = True
    symmetry._look(ob)
    follow._on_undo_pre()
    ob.data.use_mirror_x = False                        # the undone step's value
    symmetry.follow(bpy.context.scene)
    assert symmetry.mode_of(sym) == "OBJECT_X"
    _sym()


# --- 3. Auto Key ----------------------------------------------------------------------------------------

def test_blender_auto_keying_turns_the_kit_button_on():
    sc = bpy.context.scene
    sc.allset_auto_key = False
    _ts().use_keyframe_insert_auto = True
    follow._auto_keying()
    assert sc.allset_auto_key and not _ts().use_keyframe_insert_auto
    _ts().use_keyframe_insert_auto = True               # again: still one, still on
    follow._auto_keying()
    assert sc.allset_auto_key and not _ts().use_keyframe_insert_auto
    sc.allset_auto_key = False
    follow._auto_keying()
    assert not sc.allset_auto_key


# --- 4. grid --------------------------------------------------------------------------------------------

def _views():
    return [s for sc in bpy.data.screens for a in sc.areas for s in a.spaces if s.type == 'VIEW_3D']


def test_grid_scale_moves_the_maya_grid():
    ow.store("grid_options", None)
    us = bpy.context.scene.unit_settings
    us.system, us.length_unit, us.scale_length = 'METRIC', 'CENTIMETERS', 0.01
    views = _views()
    for space in views:
        grid.set_grid(space, True)
    units.sync_grid()
    try:
        assert not units.take_grid_scale(), "nothing changed: no new Grid Options"
        views[0].overlay.grid_scale = 0.02
        assert units.take_grid_scale()
        g = owd.grid_settings()
        assert (g["size"], g["spacing"], g["divisions"]) == (24.0, 10.0, 5), g
        assert all(abs(s.overlay.grid_scale - 0.02) < 1e-7 for s in views), "every view snaps to the new lines"
        assert not units.take_grid_scale()
        views[0].overlay.grid_scale = 0.0               # no grid step: the lines keep theirs
        assert not units.take_grid_scale()
        assert abs(views[0].overlay.grid_scale - 0.02) < 1e-7
    finally:
        ow.store("grid_options", None)
        owd._CACHE.clear()
        units.sync_grid()


def test_a_view_with_blenders_grid_is_its_own():
    ow.store("grid_options", None)
    views = _views()
    for space in views:
        grid.set_grid(space, True)
    units.sync_grid()
    views[0].overlay.show_floor = True
    before = views[0].overlay.grid_scale
    views[0].overlay.grid_scale = 3.0
    assert not units.take_grid_scale() and views[0].overlay.grid_scale == 3.0
    views[0].overlay.grid_scale = before
    views[0].overlay.show_floor = False


# --- 5. Step Snap ---------------------------------------------------------------------------------------

def _step(**modes):
    ts = _ts()
    ts.id_data.pop(snap.STEP_PROP, None)
    ts.use_snap = False
    ts.use_snap_grid_absolute = False
    snap.forget_absolute()
    for kind, mode in modes.items():
        snap.set_step_snap(ts, kind, mode)
    return ts


def _with_tool(kind, fn):
    real = snap.active_kind
    snap.active_kind = lambda _context: kind
    try:
        return fn()
    finally:
        snap.active_kind = real


def test_absolute_set_in_blender_is_the_active_tools_mode():
    ts = _step(ROTATE='RELATIVE', TRANSLATE='RELATIVE')
    ts.use_snap_grid_absolute = True
    assert _with_tool('TRANSLATE', lambda: snap.take_absolute(bpy.context))
    assert snap.step_snap_mode(ts, 'TRANSLATE') == 'ABSOLUTE' and snap.step_snap_mode(ts, 'ROTATE') == 'RELATIVE'
    snap.apply_tool(ts, 'TRANSLATE')
    assert ts.use_snap_grid_absolute, "the next handle press keeps it"
    ts.use_snap_grid_absolute = False
    assert _with_tool('TRANSLATE', lambda: snap.take_absolute(bpy.context))
    assert snap.step_snap_mode(ts, 'TRANSLATE') == 'RELATIVE'


def test_absolute_without_a_transform_tool_is_every_stepping_tools():
    ts = _step(ROTATE='RELATIVE', TRANSLATE='RELATIVE')
    ts.use_snap_grid_absolute = True
    assert _with_tool(None, lambda: snap.take_absolute(bpy.context))
    got = [snap.step_snap_mode(ts, k) for k in ('TRANSLATE', 'ROTATE', 'RESIZE')]
    assert got == ['ABSOLUTE', 'ABSOLUTE', 'OFF'], got


def test_the_kits_own_switch_between_tools_is_no_user_edit():
    ts = _step(ROTATE='ABSOLUTE', TRANSLATE='RELATIVE')
    snap.apply_tool(ts, 'ROTATE')                       # a Rotate handle pressed while Move is the tool
    assert ts.use_snap_grid_absolute
    assert not _with_tool('TRANSLATE', lambda: snap.take_absolute(bpy.context))
    assert snap.step_snap_mode(ts, 'TRANSLATE') == 'RELATIVE'
    _step()


# --- 6. display layers and the eye ----------------------------------------------------------------------

def _eye(ob, hide):
    ob.hide_set(hide)
    _upd()


def test_the_eye_cannot_show_a_member_while_v_is_off():
    a, b = _cubes(2)
    coll = layers.new_layer(bpy.context.scene, [a, b])
    coll.allset_layer.visible = False
    _upd()
    _eye(a, False)
    assert a.hide_get() and b.hide_get()
    coll.allset_layer.visible = True
    _upd()
    assert not a.hide_get() and not b.hide_get()
    _eye(a, True)                                       # V on: the eye is free
    _eye(a, False)
    assert not a.hide_get()


def test_v_off_and_on_keeps_what_the_eye_hid():
    a, b = _cubes(2)
    coll = layers.new_layer(bpy.context.scene, [a, b])
    _eye(a, True)
    coll.allset_layer.display_type = "REFERENCE"        # another switch of the layer shows nothing either
    assert a.hide_get()
    coll.allset_layer.visible = False
    coll.allset_layer.display_type = "NORMAL"
    coll.allset_layer.visible = True
    _upd()
    assert a.hide_get() and not b.hide_get()
    assert layers.HID not in a and layers.HID not in b
    coll.allset_layer.visible = False                   # clicked with the eye while V is off: wanted again
    _upd()
    _eye(a, False)
    coll.allset_layer.visible = True
    assert not a.hide_get()


def test_leaving_or_joining_a_layer_keeps_the_eye():
    sc = bpy.context.scene
    a, b = _cubes(2)
    coll = layers.new_layer(sc, [a, b])
    _eye(a, True)
    coll.allset_layer.visible = False
    layers.remove_objects(sc, coll, [a, b])
    _upd()
    assert a.hide_get() and not b.hide_get()
    coll.allset_layer.visible = True
    layers.add_objects(sc, coll, [a, b])
    assert a.hide_get() and not b.hide_get()


def test_a_layer_hidden_by_an_older_kit_shows_all_members():
    a, b = _cubes(2)
    coll = layers.new_layer(bpy.context.scene, [a, b])
    coll.allset_layer.visible = False
    for ob in (a, b):
        del ob[layers.HID]
    coll.allset_layer.noted = False
    coll.allset_layer.visible = True
    _upd()
    assert not a.hide_get() and not b.hide_get()


def test_playback_keeps_what_the_eye_hid():
    sc = bpy.context.scene
    a, b = _cubes(2)
    coll = layers.new_layer(sc, [a, b])
    _eye(a, True)
    coll.allset_layer.playback = False
    layers.on_playback_pre(sc)
    assert a.hide_get() and b.hide_get()
    layers.on_playback_post(sc)
    assert a.hide_get() and not b.hide_get()


def test_a_parent_shown_again_keeps_what_the_eye_hid():
    g, a, b = _cubes(3)
    a.parent = b.parent = g
    _eye(a, True)
    g.hide_viewport = True
    _upd()
    dag.sync()
    assert a.hide_get() and b.hide_get()
    g.hide_viewport = False
    _upd()
    dag.sync()
    assert a.hide_get() and not b.hide_get() and dag.MARK not in a and dag.MARK not in b


def test_layer_and_parent_together():
    g, a = _cubes(2)
    a.parent = g
    coll = layers.new_layer(bpy.context.scene, [a])
    g.hide_viewport = True
    _upd()
    dag.sync()
    coll.allset_layer.visible = False
    g.hide_viewport = False
    _upd()
    dag.sync()
    assert a.hide_get(), "its own layer still hides it"
    coll.allset_layer.visible = True
    _upd()
    assert not a.hide_get()
    _clear()
