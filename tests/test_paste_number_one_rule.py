"""Keys pasted onto another channel than the one they were copied from: the number the Channel Box shows stays, whatever
way the channel keeps it. Visibility is kept as hidden = 1 and shown as on = 1, on an object and on a joint; Rotate is
kept in radians, a length in the scene's unit, also one of the object's data. An on / off channel is on for a number of
0.5 or more or of -0.5 or less and off in between, like Maya, and its keys are stepped.
From the Graph Editor, the Dope Sheet and the Channel Box's Paste Selected."""

import math
from importlib import import_module

import bpy

import kit
import test_paste_back_one_rule as pb

compat = import_module(kit.MODULE + ".compat")
cb = import_module(kit.MODULE + ".ui.channel_box")

TEN = math.radians(10.0)


def _cube(name):
    ob = bpy.data.objects.new(name, bpy.data.meshes.new(name))
    ob["flag"], ob["number"] = False, 0.0
    return ob


def _camera(name):
    return bpy.data.objects.new(name, bpy.data.cameras.new(name))


def _scene(make_b):
    """The cube a and b, in a centimetre scene of metre size: one shown Translate unit is 0.01."""
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    units = bpy.context.scene.unit_settings
    units.system, units.scale_length, units.length_unit = 'METRIC', 1.0, 'CENTIMETERS'
    units.system_rotation = 'DEGREES'
    a = _cube("a")
    bpy.context.scene.collection.objects.link(a)
    if make_b == "joint":
        assert bpy.ops.allset.create(kind='JOINT') == {'FINISHED'}
        b = bpy.context.active_object
        b.name = "b"
        bpy.ops.object.mode_set(mode='OBJECT')
    else:
        b = {"cube": _cube, "camera": _camera}[make_b]("b")
        bpy.context.scene.collection.objects.link(b)
    return a, b


def _key(owner, path, index, values):
    """Keys of ``values`` at the frames 1 and 10 on the curve, as it keeps them."""
    for frame, value in zip((1, 10), values):
        owner.keyframe_insert(path, index=index, frame=frame)
        fc = _curve(owner, path, index)
        next(kp for kp in fc.keyframe_points if kp.co.x == frame).co.y = value
        fc.update()


def _curve(owner, path, index):
    return next((fc for fc in compat.id_fcurves(owner) if fc.data_path == path and fc.array_index == max(index, 0)),
                None)


def _select(owners, wanted):
    """The keys of the curves ``wanted`` = [(owner, path, index)] alone."""
    for owner in owners:
        for fc in compat.id_fcurves(owner):
            on = any(o == owner and fc.data_path == path and fc.array_index == max(index, 0)
                     for o, path, index in wanted)
            for kp in fc.keyframe_points:
                kp.select_control_point = kp.select_left_handle = kp.select_right_handle = on


def _pick(ob):
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for other in bpy.context.scene.objects:
        other.select_set(other == ob)
    bpy.context.view_layer.objects.active = ob
    if ob.type == 'ARMATURE':
        bpy.ops.object.mode_set(mode='POSE')
        cb.set_bone_selected(ob.pose.bones["joint1"], True)
        ob.data.bones.active = ob.data.bones["joint1"]


def _new(owner, path, index):
    fc = _curve(owner, path, index)
    return [round(kp.co.y, 5) for kp in fc.keyframe_points if kp.co.x >= 60] if fc is not None else None


# (the copied channel of a, the values its curve keeps), (what b is, the channel its keys are selected on, its row in
# the Channel Box or None), the values its curve gets
CASES = {
    "Translate 1, 10 onto Visibility": (("location", 0, (0.01, 0.1)), ("cube", "hide_viewport", -1, "v"), [0.0, 0.0]),
    "Translate 0, 10 onto Visibility": (("location", 0, (0.0, 0.1)), ("cube", "hide_viewport", -1, "v"), [1.0, 0.0]),
    "Translate 0.4, -3 onto Visibility": (
        ("location", 0, (0.004, -0.03)), ("cube", "hide_viewport", -1, "v"), [1.0, 0.0]),
    "Translate 0.5, -0.4 onto Visibility": (
        ("location", 0, (0.005, -0.004)), ("cube", "hide_viewport", -1, "v"), [0.0, 1.0]),
    "Translate 0.4, -3 onto an on / off attribute": (
        ("location", 0, (0.004, -0.03)), ("cube", '["flag"]', -1, "cp:flag"), [0.0, 1.0]),
    "Rotate 0, 10 onto a joint's Visibility": (
        ("rotation_euler", 0, (0.0, TEN)), ("joint", 'pose.bones["joint1"].hide', -1, "v"), [1.0, 0.0]),
    "Translate 1, 0 onto Visibility": (("location", 0, (0.01, 0.0)), ("cube", "hide_viewport", -1, "v"), [0.0, 1.0]),
    "Translate 1, 0 onto a joint's Visibility": (
        ("location", 0, (0.01, 0.0)), ("joint", 'pose.bones["joint1"].hide', -1, "v"), [0.0, 1.0]),
    "Scale 1, 0 onto Visibility": (("scale", 0, (1.0, 0.0)), ("cube", "hide_viewport", -1, "v"), [0.0, 1.0]),
    "Visibility on, off onto Translate": (
        ("hide_viewport", -1, (0.0, 1.0)), ("cube", "location", 0, "tx"), [0.01, 0.0]),
    "Visibility on, off onto Rotate": (
        ("hide_viewport", -1, (0.0, 1.0)), ("cube", "rotation_euler", 2, "rz"), [round(TEN / 10, 5), 0.0]),
    "Visibility on, off onto Scale": (("hide_viewport", -1, (0.0, 1.0)), ("cube", "scale", 1, "sy"), [1.0, 0.0]),
    "Visibility on, off onto an on / off attribute": (
        ("hide_viewport", -1, (0.0, 1.0)), ("cube", '["flag"]', -1, "cp:flag"), [1.0, 0.0]),
    "an on / off attribute onto Visibility": (
        ('["flag"]', -1, (1.0, 0.0)), ("cube", "hide_viewport", -1, "v"), [0.0, 1.0]),
    "Rotate 10, 20 onto a number": (
        ("rotation_euler", 0, (TEN, 2 * TEN)), ("cube", '["number"]', -1, "cp:number"), [10.0, 20.0]),
    "Rotate 10, 20 onto Translate": (
        ("rotation_euler", 0, (TEN, 2 * TEN)), ("cube", "location", 1, "ty"), [0.1, 0.2]),
    "Rotate 10, 20 onto a camera's Focus Distance": (
        ("rotation_euler", 0, (TEN, 2 * TEN)), ("camera", "dof.focus_distance", -1, None), [0.1, 0.2]),
}


def test_the_number_shown_stays():
    bad, rows = {}, 0
    for name, ((path, index, values), (kind, to, axis, row), want) in CASES.items():
        for entry in ("Graph Editor", "Dope Sheet", "Paste Selected"):
            if entry == "Paste Selected" and row is None:
                continue
            a, b = _scene(kind)
            owner = b.data if kind == "camera" else b
            _key(a, path, index, values)
            if entry != "Paste Selected":       # a paste there goes on from the value the channel has
                _key(owner, to, axis, (0.0, 0.0))
            _pick(a)
            _select((a, owner), [(a, path, index)])
            bpy.context.scene.frame_set(1)
            pb.run_key_edit("COPY", pb.EDITORS.get(entry, 'FCURVES'))
            _pick(b)
            _select((a, owner), [(owner, to, axis)])
            bpy.context.scene.frame_set(60)
            if row is not None:
                cb.set_selected_channels([row])
            if entry == "Paste Selected":
                assert bpy.ops.allset.cb_clipboard(action="PASTE") == {'FINISHED'}
            else:
                pb.run_key_edit("PASTE", pb.EDITORS[entry])
            rows += 1
            got = _new(owner, to, axis)
            if row in ("v", "cp:flag"):
                kinds = {kp.interpolation for kp in _curve(owner, to, axis).keyframe_points if kp.co.x >= 60}
                if kinds != {'CONSTANT'}:
                    bad[(name, entry, "stepped")] = kinds
            if got != want:
                bad[(name, entry)] = got
    assert rows == 50 and not bad, (rows, bad)


ROTATES = tuple(("rotation_euler", axis) for axis in range(3))
SCALES = tuple(("scale", axis) for axis in range(3))
MOVES = tuple(("location", axis) for axis in range(3))
VISIBLE = ("hide_viewport", 0)
ALL = (*MOVES, *ROTATES, *SCALES, VISIBLE)
# (a's copied channels and the numbers the Channel Box shows for them at the frames 1 and 10, the curves of b with
# selected keys, the numbers shown for them at 60 and 69, b's Visibility on at 60 and at 69)
WHOLE = (
    ({MOVES[0]: (1, 10)}, ALL, dict.fromkeys(ALL[:9], (1, 10)), (True, True)),
    ({MOVES[0]: (0, 10)}, ALL, dict.fromkeys(ALL[:9], (0, 10)), (False, True)),
    ({MOVES[0]: (0.4, -3)}, ALL, dict.fromkeys(ALL[:9], (0.4, -3)), (False, True)),
    ({VISIBLE: (1, 0)}, ALL, dict.fromkeys(ALL[:9], (1, 0)), (True, False)),
    ({MOVES[0]: (1, 10)}, (VISIBLE,), {}, (True, True)),
    ({MOVES[0]: (0, 10)}, (VISIBLE,), {}, (False, True)),
    ({MOVES[0]: (0.4, -3)}, (VISIBLE,), {}, (False, True)),
    # three curves: Translate its own, the others in the order of the list, Visibility the last of them
    ({MOVES[0]: (0, 10), MOVES[1]: (2, 20), MOVES[2]: (3, 30)}, ALL,
     {channel: ((0, 10), (2, 20), (3, 30))[channel[1]] for channel in ALL[:9]}, (False, True)),
)
KEPT = {"location": 0.01, "rotation_euler": TEN / 10, "scale": 1.0}


def test_curves_pasted_onto_all_ten():
    """a and b keyed with S, Visibility too; some of a's curves copied, the keys of all ten curves of b selected, or of
    its Visibility alone, paste at 60."""
    bad = {}
    for entry, ui_type in pb.EDITORS.items():
        for n, (copied, picked, want, seen) in enumerate(WHOLE):
            a, b = _scene("cube")
            for ob in (a, b):
                for name in ("flag", "number"):
                    del ob[name]
                _pick(ob)
                for frame in (1, 10):
                    bpy.context.scene.frame_set(frame)
                    assert bpy.ops.allset.set_key() == {'FINISHED'}
            for (path, index), numbers in copied.items():
                fc = _curve(a, path, index)
                for kp, number in zip(fc.keyframe_points, numbers):
                    kp.co.y = 1.0 - number if path == "hide_viewport" else number * KEPT[path]
                fc.update()
            _pick(a)
            _select((a, b), [(a, *channel) for channel in copied])
            bpy.context.scene.frame_set(1)
            pb.run_key_edit("COPY", ui_type)
            _pick(b)
            _select((a, b), [(b, *channel) for channel in picked])
            bpy.context.scene.frame_set(60)
            pb.run_key_edit("PASTE", ui_type)
            got = {}
            for path, index in ALL[:9]:
                keys = _new(b, path, index)
                if keys:
                    got[path, index] = tuple(round(value / KEPT[path], 2) for value in keys)
            shown = []
            for frame in (60, 69):
                bpy.context.scene.frame_set(frame)
                shown.append(cb.get_value(b, "v"))
            if got != want or tuple(shown) != seen:
                bad[(entry, n)] = got, shown
    assert not bad, bad
