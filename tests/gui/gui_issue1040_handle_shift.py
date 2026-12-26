"""#1040 in a real UI (Maya Workflow Kit layout, the big view switched to the Graph Editor, tangents On Active Keys):
the first and the last key of a curve selected; a click on the first key's handle, then Shift + click on the last
key's handle selects both handles (no key), and a drag from one of them turns both tangents, like Maya."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, run, step, setup, view3d, win, load_maya_layout  # noqa: E402

GUI_TIMEOUT = 300
C = {}
FRAMES = ((1, 0.0), (13, 0.05), (25, 0.0))


def mod(name):
    return import_module(MODULE + name)


def region():
    return next(r for r in C["area"].regions if r.type == 'WINDOW')


def space():
    return C["area"].spaces.active


def curve():
    return mod(".compat").id_fcurve_collection(bpy.data.objects["pCube1"]).find("location", index=0)


def handles():
    with bpy.context.temp_override(window=win(), area=C["area"], region=region()):
        return mod(".ui.graph_handles").current(bpy.context)


def shown_and_selected():
    h = handles()
    mine = [i for i in range(len(h)) if h.fcurves[int(h.curves[i])] == curve()]
    return (sorted({int(h.keys[i]) for i in mine}),
            sorted((int(h.keys[i]), int(h.sides[i])) for i in mine if h.selected[i]))


def end_px(key, side):
    h = handles()
    r = next(i for i in range(len(h)) if h.fcurves[int(h.curves[i])] == curve() and h.keys[i] == key
             and h.sides[i] == side)
    return tuple(float(v) for v in h.end_px[r])


def move_to(rx, ry):
    r = region()
    ev('MOUSEMOVE', 'NOTHING', x=int(round(r.x + rx)), y=int(round(r.y + ry)))


def keys_selected():
    return [bool(kp.select_control_point) for kp in curve().keyframe_points]


def right_arm(i):
    kp = curve().keyframe_points[i]
    return kp.handle_right[0] - kp.co[0], kp.handle_right[1] - kp.co[1]


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_scene():
    bpy.ops.allset.keymap_activate()
    area, reg = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=reg):
        bpy.ops.allset.create(kind='CUBE')
    ob = bpy.data.objects["pCube1"]
    scene = bpy.context.scene
    for f, v in FRAMES:
        scene.frame_set(f)
        ob.location.x = v
        with bpy.context.temp_override(window=win(), area=area, region=reg):
            bpy.ops.allset.set_key()
    scene.frame_set(1)
    p = mod(".preferences").get()
    p.snap_time_to_selection = False
    p.graph_auto_frame = False
    p.graph_auto_frame_time = False
    bpy.context.window_manager.allset_graph_key_tool = 'MOVE'
    C["area"] = area
    area.ui_type = 'FCURVES'
    space().show_handles = True


@step
def s_frame():
    a = C["area"]
    a.spaces.active.use_normalization = False
    fc = curve()
    weights = mod(".operators.graph_weights")
    weights.set_weighted(fc, False)
    weights.third_arms(fc)
    for other in mod(".compat").id_fcurves(bpy.data.objects["pCube1"]):
        other.select = other == fc
        for kp in other.keyframe_points:
            kp.select_control_point = kp.select_left_handle = kp.select_right_handle = False
    for i in (0, 2):                    # the first and the last key selected
        kp = fc.keyframe_points[i]
        kp.select_control_point = kp.select_left_handle = kp.select_right_handle = True
    with bpy.context.temp_override(window=win(), area=a, region=region()):
        bpy.ops.graph.view_all()
        bpy.ops.view2d.zoom_out()
    move_to(region().width // 2, 20)


for _ in range(3):
    step(lambda: None)


@step
def s_start():
    check("tangents on active keys (Maya View > Tangents)", space().use_only_selected_keyframe_handles)
    shown, sel = shown_and_selected()
    check(f"handles show on the two selected keys, none selected ({shown}, {sel})", shown == [0, 2] and sel == [])
    move_to(*end_px(0, 1))


@step
def s_click():
    ev('LEFTMOUSE', 'PRESS')
    ev('LEFTMOUSE', 'RELEASE')


step(lambda: None)


@step
def s_click_check():
    shown, sel = shown_and_selected()
    check(f"click on the first key's handle selects only it ({sel}, keys {keys_selected()})",
          sel == [(0, 1)] and keys_selected() == [False, False, False])
    check(f"... the last key's handles stay shown ({shown})", shown == [0, 2])
    move_to(*end_px(2, 1))


@step
def s_shift_click():
    ev('LEFT_SHIFT', 'PRESS', shift=True)
    ev('LEFTMOUSE', 'PRESS', shift=True)
    ev('LEFTMOUSE', 'RELEASE', shift=True)
    ev('LEFT_SHIFT', 'RELEASE')


step(lambda: None)


@step
def s_shift_check():
    shown, sel = shown_and_selected()
    check(f"Shift + click on the last key's handle adds it ({sel})", sel == [(0, 1), (2, 1)])
    check(f"... and selects no key ({keys_selected()})", keys_selected() == [False, False, False])
    C["before"] = (right_arm(0), right_arm(2))
    C["press"] = end_px(0, 1)
    move_to(*C["press"])


@step
def s_drag_press():
    ev('LEFTMOUSE', 'PRESS')


for n in range(1, 7):
    def mv(n=n):
        x, y = C["press"]
        move_to(x, y + 40 * n / 6)
    step(mv)


@step
def s_drag_release():
    ev('LEFTMOUSE', 'RELEASE')


step(lambda: None)


@step
def s_drag_check():
    a0, a2 = right_arm(0), right_arm(2)
    b0, b2 = C["before"]
    check(f"a drag from one handle turns both tangents up ({b0[1]:.5f} -> {a0[1]:.5f}, {b2[1]:.5f} -> {a2[1]:.5f})",
          a0[1] > b0[1] + 1e-4 and a2[1] > b2[1] + 1e-4)
    check(f"... their time length stays ({a0[0]:.4f} ~ {b0[0]:.4f}, {a2[0]:.4f} ~ {b2[0]:.4f})",
          abs(a0[0] - b0[0]) < 1e-4 and abs(a2[0] - b2[0]) < 1e-4)
    shown, sel = shown_and_selected()
    check(f"... both handles still selected ({sel})", sel == [(0, 1), (2, 1)])


run()
