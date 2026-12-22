"""Middle drags in the Graph Editor with only a tangent selected (real UI): the Move Keys and Rotate Tangents tools turn
the tangent and the key stays; with Shift a non-weighted tangent doesn't change and a weighted one only gets longer; the
Scale Keys tool moves the key, with and without Shift. The keys of a locked animation layer don't move and aren't
deleted."""

import math
import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, load_maya_layout, run, setup, step, tap, view3d, win  # noqa: E402

C = {}
KEYS = ((1, 0.0), (10, 1.0), (20, 2.0), (30, 0.0))


def region():
    return next(r for r in C["area"].regions if r.type == 'WINDOW')


def curve():
    ob = bpy.data.objects["pCube1"]
    return next(fc for fc in import_module(MODULE + ".compat").id_fcurves(ob)
                if fc.data_path == "location" and fc.array_index == 0)


def key10():
    return curve().keyframe_points[1]


def arm():
    kp = key10()
    return kp.handle_right.x - kp.co.x, kp.handle_right.y - kp.co.y


def slope():
    ax, ay = arm()
    return math.atan2(ay, ax)


def wait(n=3):
    for _ in range(n):
        step(lambda: None)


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
    for f, v in KEYS:
        ob.location.x = v
        ob.keyframe_insert("location", index=0, frame=f)
    p = import_module(MODULE + ".preferences").get()
    p.snap_time_to_selection = p.graph_auto_frame = p.graph_auto_frame_time = False
    p.graph_unconstrained_drag = True
    bpy.context.scene.tool_settings.use_snap_anim = True
    C["area"] = area
    area.ui_type = 'FCURVES'


wait(6)


@step
def s_frame():
    with bpy.context.temp_override(window=win(), area=C["area"], region=region()):
        bpy.ops.graph.view_all()


wait()


def reset(weighted, key):
    weights = import_module(MODULE + ".operators.graph_weights")
    fc = curve()
    for kp, (f, v) in zip(fc.keyframe_points, KEYS):
        kp.handle_left_type = kp.handle_right_type = 'ALIGNED'
        kp.co = (f, v)
        kp.handle_left, kp.handle_right = (f - 3, v - 0.3), (f + 3, v + 0.3)
        kp.select_control_point = kp.select_left_handle = kp.select_right_handle = False
    fc.select = True
    fc.update()
    weights.set_weighted(fc, weighted)
    if not weighted:
        weights.third_arms(fc)
    kp = key10()
    kp.select_control_point = key
    kp.select_right_handle = True


def drag(name, tool, verify, weighted=False, shift=False, key=False, dx=80, dy=0):
    st = {}
    wait(8)

    def before():
        reset(weighted, key)
        bpy.context.window_manager.allset_graph_key_tool = tool
        r = region()
        st["press"] = (r.x + r.width // 2, r.y + r.height // 3)
        st["was"] = (round(key10().co.x, 3), round(key10().co.y, 3)), slope(), math.hypot(*arm())
        ev('MOUSEMOVE', 'NOTHING', x=st["press"][0], y=st["press"][1])
    step(before)
    if shift:
        step(lambda: ev('LEFT_SHIFT', 'PRESS', shift=True))
    step(lambda: ev('MIDDLEMOUSE', 'PRESS', shift=shift))
    for i in range(1, 9):
        step(lambda i=i: ev('MOUSEMOVE', 'NOTHING', x=st["press"][0] + dx * i // 8, y=st["press"][1] + dy * i // 8,
                            shift=shift))
    step(lambda: ev('MIDDLEMOUSE', 'RELEASE', shift=shift))
    if shift:
        step(lambda: ev('LEFT_SHIFT', 'RELEASE'))
    wait()

    def after():
        co, angle, length = st["was"]
        kp = key10()
        now = (round(kp.co.x, 3), round(kp.co.y, 3))
        verify(name, now == co, abs(slope() - angle), math.hypot(*arm()) - length)
    step(after)


def turned(name, key_stays, angle, _length):
    check(f"{name}: the tangent turns, the key stays (angle {angle:.3f})", key_stays and angle > 0.01)


def unchanged(name, key_stays, angle, length):
    check(f"{name}: nothing changes (angle {angle:.4f}, length {length:.4f})",
          key_stays and angle < 1e-3 and abs(length) < 1e-3)


def longer(name, key_stays, angle, length):
    check(f"{name}: only the length changes (angle {angle:.4f}, length {length:.3f})",
          key_stays and angle < 1e-3 and length > 0.1)


def key_moved(name, key_stays, _angle, _length):
    check(f"{name}: the key moves", not key_stays)


for TOOL in ('MOVE', 'ROTATE'):
    drag(f"{TOOL} tangent", TOOL, turned, dy=60, dx=0)
    drag(f"{TOOL} tangent Shift", TOOL, unchanged, shift=True)
    drag(f"{TOOL} weighted tangent Shift", TOOL, longer, weighted=True, shift=True)
drag("SCALE tangent", 'SCALE', key_moved, dx=-60)
drag("SCALE tangent Shift", 'SCALE', key_moved, shift=True, dx=-60)
drag("MOVE key", 'MOVE', key_moved, key=True)


@step
def s_lock_layer():
    scene = bpy.context.scene
    with bpy.context.temp_override(window=win(), area=C["area"], region=region()):
        bpy.ops.allset.anim_layer_create(from_selected=True)
    layers = import_module(MODULE + ".operators.anim_layers")
    scene.allset_anim_layer_index = 0
    scene.allset_anim_layers[layers.BASE].lock = True
    layers.sync(scene)


def held(name, key_stays, angle, length):
    check(f"{name}: a locked layer's key stays", key_stays and angle < 1e-3 and abs(length) < 1e-3)


drag("MOVE locked layer", 'MOVE', held, key=True)
step(lambda: tap('DEL'))
wait()


@step
def s_not_deleted():
    check("Delete leaves a locked layer's keys", len(curve().keyframe_points) == len(KEYS))


run(interval=0.1, first=2.0)
