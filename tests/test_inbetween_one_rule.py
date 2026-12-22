"""Add / Remove Inbetween: every key at or after the current frame (the key on it included) moves one frame later /
earlier, whatever keys are selected, the same from the Time Slider, the Key marking menu and the Graph Editor /
Dope Sheet Keys menu; a key moved onto another stays a separate key."""

from importlib import import_module

import bpy

import kit
from test_keys_one_rule import Editor

modal = import_module(kit.MODULE + ".marking.modal")
menus = import_module(kit.MODULE + ".marking.menus")
dag = import_module(kit.MODULE + ".operators.dag")


def _scene(frames=(1, 10, 20, 30), pick=()):
    """pCube1 picked, Translate X keys 1 / 3 / 5 / 7 at ``frames``, the keys at ``pick`` selected; current time 10."""
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    bpy.context.scene.allset_auto_key = False
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.active_object
    ob.name = "pCube1"
    for f, v in zip(frames, (1.0, 3.0, 5.0, 7.0)):
        ob.location.x = v
        ob.keyframe_insert("location", index=0, frame=f)
    fc = _fc(ob)
    for kp in fc.keyframe_points:
        kp.select_control_point = kp.select_left_handle = kp.select_right_handle = kp.co.x in pick
    dag.set_picked(bpy.context, [ob])
    bpy.context.view_layer.objects.active = ob
    bpy.context.scene.frame_set(10)
    return ob


def _fc(ob):
    return next(fc for fc in kit.fcurves(ob) if fc.data_path == "location" and fc.array_index == 0)


def _keys(ob):
    return [(round(kp.co.x, 3), round(kp.co.y, 3)) for kp in _fc(ob).keyframe_points]


def _in(ui_type, run):
    def go():
        with Editor(ui_type):
            return run()
    return go


def _entries(add):
    act = "ADD_INBETWEEN" if add else "REMOVE_INBETWEEN"
    delta = "ADD" if add else "REMOVE"
    where = "SE" if add else "SW"
    marking = menus.KEY_TANGENT.radial["W"][1].radial[where][1]
    return {
        "Time Slider Keys menu": lambda: bpy.ops.allset.time_keys(action=act),
        "Key marking menu": lambda: modal.run_action(bpy.context, marking),
        "Graph Editor Keys menu": _in('FCURVES', lambda: bpy.ops.allset.graph_inbetween(delta=delta)),
        "Graph Editor marking menu": _in('FCURVES', lambda: modal.run_action(bpy.context, marking)),
        "Dope Sheet Keys menu": _in('DOPESHEET', lambda: bpy.ops.allset.graph_inbetween(delta=delta)),
    }


def _check(add, frames, want, picks=((), (10,), (1, 10, 20, 30))):
    bad = []
    for name, run in _entries(add).items():
        for pick in picks:
            ob = _scene(frames, pick)
            res = run()
            assert res & {'FINISHED'}, (name, res)
            got = _keys(ob)
            if got != want:
                bad.append((name, pick, got))
    assert not bad, bad


def test_add_inbetween_moves_the_key_on_the_current_frame_too():
    _check(True, (1, 10, 20, 30), [(1, 1), (11, 3), (21, 5), (31, 7)])


def test_remove_inbetween_moves_the_key_on_the_current_frame_too():
    _check(False, (1, 10, 20, 30), [(1, 1), (9, 3), (19, 5), (29, 7)])


def test_remove_inbetween_next_to_a_key():
    _check(False, (1, 10, 11, 20), [(1, 1), (9, 3), (10, 5), (19, 7)], picks=((),))


def test_remove_inbetween_stacks_keys():
    """Keys at 9 and 10, current 10: the key at 10 moves onto 9 and both stay."""
    _check(False, (1, 9, 10, 20), [(1, 1), (9, 3), (9, 5), (19, 7)], picks=((),))


def test_add_inbetween_next_to_a_key():
    _check(True, (1, 10, 11, 20), [(1, 1), (11, 3), (12, 5), (21, 7)], picks=((),))
