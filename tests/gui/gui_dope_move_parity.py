"""Dope Sheet key drags in a real UI (Maya Workflow Kit layout, the big view switched to the Dope Sheet), like Maya:
with the time snap button off a middle drag still moves the keys by whole frames, so a key dragged to between frames
near the next key lands on that key's frame and replaces it; a key at 10.3 keeps its fraction; one undo puts the keys back."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, run, step, setup, view3d, win, load_maya_layout  # noqa: E402

C = {}
FRAMES = ((1, 0.0), (10, 5.0), (20, 8.0))


def region():
    return next(r for r in C["area"].regions if r.type == 'WINDOW')


def curve():
    return import_module(MODULE + ".compat").id_fcurve_collection(bpy.data.objects["pCube1"]).find("location", index=0)


def keys():
    return [(round(kp.co.x, 3), round(kp.co.y, 3)) for kp in curve().keyframe_points]


def frame_px(frame):
    return region().view2d.view_to_region(frame, 0.0, clip=False)[0]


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
    C["area"] = area
    area.ui_type = 'DOPESHEET'


def _reset(fraction=0.0):
    ob = bpy.data.objects["pCube1"]
    if ob.animation_data:
        ob.animation_data_clear()
    for f, v in FRAMES:
        ob.keyframe_insert("location", index=0, frame=f)
        curve().keyframe_points[-1].co.y = v
    fc = curve()
    fc.keyframe_points.foreach_set("co", [c for f, v in FRAMES for c in (f, v)])
    for kp in fc.keyframe_points:
        on = abs(kp.co.x - 10) < 1e-3
        if on and fraction:
            kp.co.x += fraction
        kp.select_control_point = kp.select_left_handle = kp.select_right_handle = on
    fc.update()
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    a = C["area"]
    with bpy.context.temp_override(window=win(), area=a, region=region()):
        bpy.ops.action.view_all()


def _drag_case(name, start, frames, want, snap=False, fraction=0.0):
    st = {}
    for _ in range(4):
        step(lambda: None)

    def before():
        bpy.context.scene.tool_settings.use_snap_anim = snap
        _reset(fraction)
        bpy.ops.ed.undo_push(message=f"{name} start")
        st["before"] = keys()
        r = region()
        st["y"] = r.y + r.height // 2
        st["x0"] = r.x + int(round(frame_px(start)))
        st["x1"] = r.x + int(round(frame_px(start + frames)))
        ev('MOUSEMOVE', 'NOTHING', x=st["x0"], y=st["y"])
    step(before)
    step(lambda: ev('MIDDLEMOUSE', 'PRESS', x=st["x0"], y=st["y"]))
    # just past the drag threshold first: Blender's move counts from where the drag was noticed
    step(lambda: ev('MOUSEMOVE', 'NOTHING', x=st["x0"] + 4, y=st["y"]))
    n = 8
    for i in range(1, n + 1):
        step(lambda i=i: ev('MOUSEMOVE', 'NOTHING', x=int(st["x0"] + (st["x1"] - st["x0"]) * i / n), y=st["y"]))
    step(lambda: ev('MIDDLEMOUSE', 'RELEASE', x=st["x1"], y=st["y"]))
    for _ in range(6):
        step(lambda: None)

    def verify():
        check(f"{name}: keys {keys()} == {want}", keys() == want)
    step(verify)

    def undo():
        ev('LEFT_CTRL', 'PRESS', ctrl=True)
        ev('Z', 'PRESS', ctrl=True)
        ev('Z', 'RELEASE', ctrl=True)
        ev('LEFT_CTRL', 'RELEASE')
    step(undo)
    step(lambda: None)
    step(lambda: None)
    step(lambda: check(f"{name}: one undo puts the keys back ({keys()})", keys() == st["before"]))


# time snap off: the drag ends between frames near 20 (aimed at 20.3, the move counts from a few pixels after the
# press), the key still lands on 20 and replaces the key there
_drag_case("snap_off_near_20", 10, 10.3, [(1, 0), (20, 5)])
# time snap off: a key at 10.3 moved about 4.2 frames lands on 14.3
_drag_case("snap_off_fraction", 10.3, 4.2, [(1, 0), (14.3, 5), (20, 8)], fraction=0.3)
# time snap on: the same drag lands on 20 too
_drag_case("snap_on_near_20", 10, 10.3, [(1, 0), (20, 5)], snap=True)


@step
def s_done():
    bpy.context.scene.tool_settings.use_snap_anim = True


run()
