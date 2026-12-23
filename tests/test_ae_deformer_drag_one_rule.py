"""A kit deformer's Maya attribute in the Attribute Editor (ffd1 Envelope, deltaMush1 Smoothing Iterations, softMod1
Falloff Radius ...) takes the Ctrl+drag of the other AE numeric fields, like Maya: the field under the pointer is the
node's Channel Box INPUTS channel, a drag lands through the same write as a value typed in the field or in the Channel
Box (same raw value, same rows shown afterwards), the release makes one undo step, Esc puts the start value back, and
a check box attribute (BOOL) takes no drag."""

from importlib import import_module
from types import SimpleNamespace

import bpy

import kit
import test_deformer_attrs_one_rule as da

ae_rows = import_module(kit.MODULE + ".ui.ae_rows")
attribute_edit = import_module(kit.MODULE + ".ui.attribute_edit")
cb = import_module(kit.MODULE + ".ui.channel_box")
cb_entry = import_module(kit.MODULE + ".ui.cb_entry")
cb_keys = import_module(kit.MODULE + ".ui.cb_keys")
fields = import_module(kit.MODULE + ".ui.attribute_fields")
undo_steps = import_module(kit.MODULE + ".undo_steps")

NUMERIC = {"NONE", "INT", "LENGTH", "ROTATION"}
PIXELS = 30                # the pointer travel of each drag (middle button: speed 1)


def _view3d():
    win = bpy.context.window_manager.windows[0]
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return bpy.context.temp_override(window=win, area=area, region=region)


def _scene(base):
    ob, md = da._scene(base)
    da._show(ob, md)
    return ob, md


def _field(ob, i):
    """The field the AE drag takes for the i-th deformer row of ``ob`` (the pointer over the row's text field)."""
    context = SimpleNamespace(property=(ob, ae_rows.INPUT_TEXT.format(i), -1), area=None, window_manager=bpy.context.window_manager)
    return fields.under_pointer(context)


def _drag(field, pixels, cancel=False):
    """The AE drag operator, run on ``field``: middle-button press, ``pixels`` of pointer travel in two moves, then the
    release (or Esc). Returns (operator result, undo steps pushed)."""
    cls = fields.ALLSET_OT_attribute_field_drag
    context = bpy.context
    start = field.read()
    op = SimpleNamespace(_window=context.window.as_pointer(), _field=field, _button='MIDDLEMOUSE', _x=0,
                         _start=start, _scene=context.scene, _frame=context.scene.frame_current,
                         _object=context.active_object, _generation=fields._generation, _finished=False, _factor=1.0,
                         _drag=attribute_edit.Drag(cb_entry.to_display(start, field.kind, context.scene),
                                                   field.descriptor(context)),
                         report=lambda _level, text: print("drag report:", text))
    op._finish = lambda ctx, cancel=False: cls._finish(op, ctx, cancel)
    assert attribute_edit.claim(context, op)
    pushed = []
    real_push = undo_steps.push
    undo_steps.push = lambda label: pushed.append(label)
    try:
        for x in (pixels // 2, pixels):
            assert cls.modal(op, context, SimpleNamespace(type='MOUSEMOVE', value='NOTHING', mouse_x=x)) == {'RUNNING_MODAL'}
        end = SimpleNamespace(type='ESC', value='PRESS', mouse_x=pixels) if cancel else \
            SimpleNamespace(type='MIDDLEMOUSE', value='RELEASE', mouse_x=pixels)
        result = cls.modal(op, context, end)
    finally:
        undo_steps.push = real_push
    return result, pushed


def _numeric_rows(base):
    ob, _md = _scene(base)
    return [(i, a) for i, (_key, a) in enumerate(ae_rows.tab_inputs(ob)) if a.kind in NUMERIC]


def test_the_field_under_the_pointer_is_the_inputs_channel():
    """The AE row's field is the Channel Box INPUTS channel of the same node: same key, same value, same kind."""
    seen = 0
    for base in da.MAKE:
        ob, _md = _scene(base)
        for i, (key, a) in enumerate(ae_rows.tab_inputs(ob)):
            if a.kind not in NUMERIC:
                try:
                    _field(ob, i)
                except ValueError:
                    continue
                raise AssertionError(f"{base}.{a.key}: a {a.kind} attribute took a drag field")
            field = _field(ob, i)
            assert isinstance(field, fields.ChannelField), (base, a.key, field)
            assert field.owner == ob and field.key == key, (base, a.key, field.key, key)
            assert field.read() == cb.get_value(ob, key), (base, a.key)
            assert field.kind == a.kind and field.writable(), (base, a.key, field.kind)
            seen += 1
    assert seen >= 8, seen
    print("numeric deformer rows:", seen)


def test_a_dragged_value_lands_like_a_typed_one_and_the_channel_box():
    with _view3d():
        for base in da.MAKE:
            for i, a in _numeric_rows(base):
                for pixels in (PIXELS, -PIXELS):    # right; left from a value at its upper bound (Envelope 1)
                    ob, md = _scene(base)
                    field = _field(ob, i)
                    start = a.get(md)
                    result, pushed = _drag(field, pixels)
                    if result == {'FINISHED'}:
                        break
                assert result == {'FINISHED'}, (base, a.key, result)
                assert pushed == ['Edit Attribute Value'], (base, a.key, pushed)      # one undo step per drag
                by_drag = a.get(md)
                assert by_drag != start, (base, a.key, start)
                shown = cb_entry.to_display(by_drag, a.kind, bpy.context.scene)
                text = repr(round(shown, 6))
                drag_rows = da._ae_rows(ob)
                assert drag_rows == da._cb_rows(md), (base, a.key, drag_rows, da._cb_rows(md))

                ob, md = _scene(base)
                da._type_ae(ob, i, a, text)
                by_typed = a.get(md)
                typed_rows = da._ae_rows(ob)

                ob, md = _scene(base)
                da._type_cb(ob, md, a, text)
                by_cb = a.get(md)
                cb_rows = da._cb_rows(md)

                assert abs(float(by_drag) - float(by_typed)) < 1e-5, (base, a.key, by_drag, by_typed)
                assert abs(float(by_drag) - float(by_cb)) < 1e-5, (base, a.key, by_drag, by_cb)
                assert drag_rows == typed_rows == cb_rows, (base, a.key, drag_rows, typed_rows, cb_rows)
                print(base, a.key, start, "->", by_drag, text)


def test_esc_puts_the_start_value_back_with_no_undo_step():
    with _view3d():
        base = "ffd"
        i, a = _numeric_rows(base)[0]
        ob, md = _scene(base)
        start = a.get(md)
        result, pushed = _drag(_field(ob, i), PIXELS, cancel=True)
        assert result == {'CANCELLED'} and not pushed, (result, pushed)
        assert a.get(md) == start, (a.get(md), start)


def test_a_drag_keys_the_attribute_with_auto_key_like_typing():
    """Auto Key on, the attribute keyed at frame 1, current time 10: a drag and a typed value both key it at 10."""
    def keyed_times(ob, key):
        paths = cb.input_curve_paths(ob, key)
        anim = cb.input_curve_id(ob, key)
        times = set()
        for fc in kit.fcurves(anim) or ():
            if (fc.data_path, fc.array_index) in {(p, max(idx, 0)) for p, idx in paths}:
                times |= {round(kp.co.x) for kp in fc.keyframe_points}
        return sorted(times)

    with _view3d():
        results = []
        for by_drag in (True, False):
            ob, md = _scene("ffd")
            key = ae_rows.tab_inputs(ob)[0][0]
            bpy.context.scene.frame_set(1)
            assert cb.keyframe(ob, key)
            bpy.context.scene.frame_set(10)
            bpy.context.scene.allset_auto_key = True
            try:
                if by_drag:
                    assert _drag(_field(ob, 0), PIXELS)[0] == {'FINISHED'}
                else:
                    setattr(ob, ae_rows.INPUT_TEXT.format(0), "1.3")
            finally:
                bpy.context.scene.allset_auto_key = False
            results.append(keyed_times(ob, key))
        assert results[0] == results[1] == [1, 10], results
