"""One rule per key command whichever entry runs it: the last copy is what every paste gives, a curve without keys
goes, Add / Remove Inbetween in a key editor, keys set by an Attribute Editor field."""

from importlib import import_module

import bpy

import kit

gke = import_module(kit.MODULE + ".operators.graph_key_edits")
key_scope = import_module(kit.MODULE + ".operators.key_scope")
time_keys = import_module(kit.MODULE + ".operators.time_keys")
auto_key = import_module(kit.MODULE + ".operators.auto_key")
fields = import_module(kit.MODULE + ".ui.attribute_fields")
cb = import_module(kit.MODULE + ".ui.channel_box")


class Editor:
    """A Graph Editor (or Dope Sheet) in the first area for the duration of a with block."""

    def __init__(self, ui_type='FCURVES'):
        self.ui_type = ui_type

    def __enter__(self):
        self.area = bpy.context.window_manager.windows[0].screen.areas[0]
        self.old = self.area.ui_type
        self.area.ui_type = self.ui_type
        region = next(r for r in self.area.regions if r.type == 'WINDOW')
        self.ctx = bpy.context.temp_override(area=self.area, region=region)
        self.ctx.__enter__()

    def __exit__(self, *exc):
        self.ctx.__exit__(*exc)
        self.area.ui_type = self.old


def _scene():
    """A cube with Translate X keys 0 / 5 / 8 at frames 1 / 10 / 20, none selected; the current time is 1."""
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.context.scene.allset_auto_key = False
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.active_object
    for frame, x in ((1, 0.0), (10, 5.0), (20, 8.0)):
        ob.location.x = x
        ob.keyframe_insert("location", index=0, frame=frame)
    _pick(ob, ())
    bpy.context.scene.frame_set(1)
    return ob


def _fc(ob):
    return next((fc for fc in kit.fcurves(ob) or () if fc.data_path == "location" and fc.array_index == 0), None)


def _pick(ob, times):
    for kp in _fc(ob).keyframe_points:
        kp.select_control_point = kp.select_left_handle = kp.select_right_handle = kp.co.x in times


def _keys(ob):
    fc = _fc(ob)
    return [] if fc is None else [(round(kp.co.x, 3), round(kp.co.y, 3)) for kp in fc.keyframe_points]


def _copy_outside(ob, frame):
    """The keys at ``frame`` copied with the Key menu's Copy Keys outside the key editors."""
    scope = key_scope.KeyScope(time_range="Start/End", start=frame, end=frame)
    assert key_scope.copy_scope(bpy.context, scope) == 1


# --- one clipboard -----------------------------------------------------------------------------------------

def test_the_last_copy_wins_outside_the_editor():
    for ui_type in ('FCURVES', 'DOPESHEET'):
        ob = _scene()
        _copy_outside(ob, 20)
        _pick(ob, (10,))
        with Editor(ui_type):
            assert bpy.ops.allset.key_edit(action="COPY") == {'FINISHED'}
        bpy.context.scene.frame_set(40)
        key_scope.paste_scope(bpy.context)
        assert _keys(ob)[-1] == (40, 5), (ui_type, _keys(ob))


def test_the_last_copy_wins_in_the_editor():
    for ui_type in ('FCURVES', 'DOPESHEET'):
        ob = _scene()
        _pick(ob, (10,))
        with Editor(ui_type):
            bpy.ops.allset.key_edit(action="COPY")
        _copy_outside(ob, 20)
        bpy.context.scene.frame_set(40)
        with Editor(ui_type):
            bpy.ops.allset.key_edit(action="PASTE")
        assert _keys(ob)[-1] == (40, 8), (ui_type, _keys(ob))


# --- a curve without keys ------------------------------------------------------------------------------------

def _delete_menu(_ob):
    with Editor():
        bpy.ops.allset.key_edit(action="DELETE")


def _cut_menu(_ob):
    with Editor():
        bpy.ops.allset.key_edit(action="CUT")


def _delete_window(_ob):
    with Editor():
        gke.delete_selected(bpy.context)


def _dope_sheet(_ob):
    with Editor('DOPESHEET'):
        bpy.ops.allset.key_edit(action="DELETE")


def _time_slider(ob):
    time_keys.delete_keys(bpy.context, 1, 20)


def _key_menu(_ob):
    key_scope.delete_scope(bpy.context, key_scope.KeyScope())


def test_every_delete_removes_a_curve_that_lost_its_last_key():
    for delete in (_delete_menu, _cut_menu, _delete_window, _dope_sheet, _time_slider, _key_menu):
        ob = _scene()
        _pick(ob, (1, 10, 20))
        delete(ob)
        assert _fc(ob) is None, delete.__name__


def test_a_curve_with_keys_left_stays():
    for delete in (_delete_menu, _cut_menu, _delete_window, _dope_sheet):
        ob = _scene()
        _pick(ob, (1, 10))
        delete(ob)
        assert _keys(ob) == [(20, 8)], delete.__name__


# --- Inbetween ---------------------------------------------------------------------------------------------

def test_both_inbetween_entries_move_the_same_keys():
    for ui_type in ('FCURVES', 'DOPESHEET'):
        got = []
        for run in (lambda: bpy.ops.allset.graph_inbetween(delta="ADD"),
                    lambda: bpy.ops.allset.key_edit(action="ADD_INBETWEEN")):
            ob = _scene()
            bpy.context.scene.frame_set(10)
            with Editor(ui_type):
                assert run() == {'FINISHED'}
            got.append([x for x, _y in _keys(ob)])
        assert got[0] == got[1] == [1, 11, 21], (ui_type, got)


# --- Attribute Editor fields and Auto Key ------------------------------------------------------------------------

def _key_look(ob):
    kp = next(kp for kp in _fc(ob).keyframe_points if abs(kp.co.x - 5) < 1e-4)
    return kp.interpolation, kp.handle_left_type, kp.handle_right_type, round(kp.co.y, 4)


def test_attribute_editor_field_keys_like_the_channel_box():
    looks = []
    for by_field in (True, False):
        ob = _scene()
        bpy.context.scene.frame_set(5)
        bpy.context.scene.allset_auto_key = True
        try:
            if by_field:
                field = fields.NumericField(ob, "location", 0)
                field.write(3.0)
                field.confirm(bpy.context)
            else:
                cb.enter_value(ob, "tx", 3.0)
        finally:
            bpy.context.scene.allset_auto_key = False
        looks.append(_key_look(ob))
    assert looks[0] == looks[1], looks


def test_auto_key_waits_for_an_attribute_editor_drag():
    assert auto_key.waits_for("ALLSET_OT_attribute_field_drag")


def test_auto_key_keys_a_light_attribute_that_has_keys():
    _scene()
    light = bpy.data.lights.new("pointLight1", 'POINT')
    ob = bpy.data.objects.new("pointLight1", light)
    bpy.context.scene.collection.objects.link(ob)
    light.energy = 10.0
    light.keyframe_insert("energy", frame=1)
    assert auto_key._node_of(bpy.context.scene, auto_key._node_key(light)) == light
    auto_key.remember_all(bpy.context.scene)
    bpy.context.scene.frame_set(5)
    light.energy = 50.0
    assert auto_key.key_changed(light, 5) == 1
    assert [kp.co.x for kp in kit.fcurves(light)[0].keyframe_points] == [1, 5]
