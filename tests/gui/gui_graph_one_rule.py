"""In a real UI, in the Graph Editor and the Dope Sheet: Undo after a later command returns to what a Shift+marquee
selected and one more Undo takes back the whole marquee; h / j lock and unlock the selected channel, folded or not; a
middle drag of a key ends when Blender's window loses the focus and the key is back where it was."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, graph_value, modal_names, run, setup, step, tap, view3d, win  # noqa: E402

C = {}
KEYS = ((1, 0.0), (10, 5.0), (20, 0.0))


def region():
    return next(r for r in C["area"].regions if r.type == 'WINDOW')


def curve(index=0):
    ob = bpy.data.objects["Cube"]
    return next(fc for fc in import_module(MODULE + ".compat").id_fcurves(ob)
                if fc.data_path == "location" and fc.array_index == index)


def picked():
    return [round(kp.co.x) for kp in curve().keyframe_points if kp.select_control_point]


def pick(frames):
    for index in (0, 1):
        for kp in curve(index).keyframe_points:
            on = index == 0 and round(kp.co.x) in frames
            kp.select_control_point = kp.select_left_handle = kp.select_right_handle = on


def in_editor(fn):
    with bpy.context.temp_override(window=win(), area=C["area"], region=region()):
        return fn()


def push(label):
    in_editor(lambda: bpy.ops.ed.undo_push(message=label))


def undo():
    with bpy.context.temp_override(window=win()):
        bpy.ops.ed.undo()


def wait(n=6):
    for _ in range(n):
        step(lambda: None)


def hover():
    r = region()
    ev('MOUSEMOVE', 'NOTHING', x=r.x + r.width // 2, y=r.y + r.height // 2)


@step
def s_setup():
    setup()
    ob = bpy.data.objects["Cube"]
    for o in bpy.context.view_layer.objects:
        o.select_set(o is ob)
    bpy.context.view_layer.objects.active = ob
    for frame, value in KEYS:
        ob.location.x = ob.location.y = value
        for index in (0, 1):
            ob.keyframe_insert("location", index=index, frame=frame)
    p = import_module(MODULE + ".preferences").get()
    p.snap_time_to_selection = p.graph_auto_frame = p.graph_auto_frame_time = False
    C["area"] = view3d()[0]


# A simulated drag carries no Shift, so the marquee is run from here: the kit's watcher (what Shift+drag runs first),
# then Blender's box as Set over the whole height between two frames.
def shift_marquee(editor, a, b):
    r = region()
    x0, x1 = (int(r.view2d.view_to_region(f, 0, clip=False)[0]) for f in (a, b))
    box = bpy.ops.graph.select_box if editor == 'GRAPH' else bpy.ops.action.select_box

    def fn():
        bpy.ops.allset.select_2d_box('INVOKE_DEFAULT', editor=editor)
        box('EXEC_DEFAULT', True, mode='SET', xmin=x0, xmax=x1, ymin=0, ymax=r.height, wait_for_input=False)
    in_editor(fn)


def editor_case(ui_type, editor):
    def open_editor():
        C["area"].ui_type = ui_type
        curve(0).select, curve(1).select = True, False
    step(open_editor)
    wait()

    def before():
        in_editor(bpy.ops.graph.view_all if editor == 'GRAPH' else bpy.ops.action.view_all)
        pick((1, 10))
        push("keys picked")
    step(before)
    wait()
    step(lambda: shift_marquee(editor, 6, 25))
    wait()

    def later():
        check(f"{ui_type}: Shift+marquee over 10 and 20 toggles them ({picked()})", picked() == [1, 20])
        pick(())
        push("a later command")
        undo()
    step(later)
    wait()

    def back():
        check(f"{ui_type}: Undo returns to the marquee's result ({picked()})", picked() == [1, 20])
        undo()
    step(back)
    wait()
    step(lambda: check(f"{ui_type}: one more Undo takes back the marquee ({picked()})", picked() == [1, 10]))

    for folded in (False, True):
        def fold(folded=folded):
            curve(0).select, curve(1).select = True, False
            if curve().group is not None:
                curve().group.show_expanded = not folded
            hover()
        for key, wanted in (('H', True), ('J', False)):
            step(fold)
            wait(3)
            step(lambda key=key: tap(key))
            wait(3)

            def locks(key=key, wanted=wanted, folded=folded):
                got = (curve(0).lock, curve(1).lock)
                check(f"{ui_type}: {key} on the selected channel, folded {folded} ({got})", got == (wanted, False))
            step(locks)


editor_case('FCURVES', 'GRAPH')
editor_case('DOPESHEET', 'DOPE')


# --- lost focus ------------------------------------------------------------------------------------------------------

@step
def s_graph():
    C["area"].ui_type = 'FCURVES'


wait()


@step
def s_press():
    in_editor(bpy.ops.graph.view_all)
    pick((10,))
    bpy.context.window_manager.allset_graph_key_tool = 'MOVE'
    r = region()
    x, y = r.view2d.view_to_region(10, graph_value(curve(), 5.0), clip=False)
    C["press"] = (r.x + int(x), r.y + int(y))
    ev('MOUSEMOVE', 'NOTHING', x=C["press"][0], y=C["press"][1])


@step
def s_drag():
    x, y = C["press"]
    ev('MIDDLEMOUSE', 'PRESS')
    for i in (1, 2, 3):
        ev('MOUSEMOVE', 'NOTHING', x=x + 30 * i, y=y)


wait(3)


@step
def s_lost():
    now = [round(kp.co.x) for kp in curve().keyframe_points]
    check(f"the middle drag moves the key ({now}, {modal_names()})",
          now != [1, 10, 20] and 'ALLSET_OT_graph_key_drag' in modal_names())
    ev('WINDOW_DEACTIVATE', 'NOTHING')


wait(3)


@step
def s_ended():
    now = [round(kp.co.x) for kp in curve().keyframe_points]
    check(f"losing the focus ends the drag, the key is back ({now}, {modal_names()})",
          now == [1, 10, 20] and 'ALLSET_OT_graph_key_drag' not in modal_names())
    ev('MIDDLEMOUSE', 'RELEASE')


run(interval=0.1, first=2.0)
