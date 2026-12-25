"""Animation hands like Maya in the Maya Workflow Kit layout:
- a click anywhere in a frame's cell of the Time Slider (from its tick up to the next tick) goes to that frame;
- Alt+V from a frame outside the playback range plays inside the range; Alt+V again stops and the time stays;
- the Range Slider: the middle moves the range by whole frames inside the animation range, an end stops one frame
  before the other end;
- a Shift-dragged Time Slider range deletes the keys of its frames' cells (a key between frames belongs to the frame
  before it)."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, run, setup, step, view3d, win, load_maya_layout  # noqa: E402

C = {}


def mod(name):
    return import_module(MODULE + name)


def timeline():
    for area in win().screen.areas:
        if area.type == 'DOPESHEET_EDITOR' and area.spaces.active.mode == 'TIMELINE':
            return area, next(r for r in area.regions if r.type == 'WINDOW')
    raise LookupError("no timeline")


def redraw():
    for a in win().screen.areas:
        a.tag_redraw()


def wx(f):
    """Window x of the view position ``f`` on the Time Slider (frame f's cell runs from f - 0.5 to f + 0.5)."""
    _a, r = timeline()
    return r.x + r.view2d.view_to_region(f, 0, clip=False)[0]


def ty():
    _a, r = timeline()
    return r.y + r.height // 2


def ranges(a, b, start=1, end=48):
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = start, end
    mod(".ui.range_bar").set_playback(sc, a, b)


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_scene():
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.allset.create(kind='CUBE')
    ranges(1, 24)
    bpy.context.scene.frame_set(1)
    redraw()


# --- Time Slider click -----------------------------------------------------------------------------------------------

CLICKS = [(5, 4.5 + 0.1), (5, 5.5 - 0.1), (10, 9.5 + 0.1), (10, 10.5 - 0.1), (11, 10.5 + 0.1)]


def _click(i):
    def send():
        _f, pos = CLICKS[i]
        bpy.context.scene.frame_set(20)
        x = int(round(wx(pos)))
        ev('MOUSEMOVE', 'NOTHING', x=x, y=ty())
        ev('LEFTMOUSE', 'PRESS', x=x, y=ty())
        ev('LEFTMOUSE', 'RELEASE', x=x, y=ty())

    def look():
        f, pos = CLICKS[i]
        got = bpy.context.scene.frame_current
        check(f"Time Slider click in frame {f}'s cell (at {pos:.1f}) goes to {f} ({got})", got == f)
    step(send)
    step(look)


for _i in range(len(CLICKS)):
    _click(_i)


# --- Alt+V -----------------------------------------------------------------------------------------------------------

@step
def s_play():
    ranges(1, 24)
    bpy.context.scene.frame_set(30)
    area, region = view3d()
    ev('MOUSEMOVE', 'NOTHING', x=region.x + region.width // 2, y=region.y + region.height // 2)
    ev('V', 'PRESS', alt=True)
    ev('V', 'RELEASE', alt=True)


@step
def s_play_look():
    sc = bpy.context.scene
    C["playing"] = win().screen.is_animation_playing
    C["frame"] = sc.frame_current
    check(f"Alt+V from frame 30 (playback 1-24) plays ({C['playing']})", C["playing"])
    check(f"... inside the playback range ({sc.frame_current})", 1 <= sc.frame_current <= 24)
    ev('V', 'PRESS', alt=True)
    ev('V', 'RELEASE', alt=True)


@step
def s_stop():
    C["stopped_at"] = bpy.context.scene.frame_current
    check(f"Alt+V again stops ({not win().screen.is_animation_playing})", not win().screen.is_animation_playing)


@step
def s_stop_look():
    got = bpy.context.scene.frame_current
    check(f"the time stays where playback stopped ({C['stopped_at']} -> {got})", got == C["stopped_at"])


# --- Range Slider ----------------------------------------------------------------------------------------------------

def _bar():
    area, _r = timeline()
    rb = mod(".ui.range_bar")
    bar = rb._bars.get(area.as_pointer())
    hdr = next(r for r in area.regions if r.type == 'HEADER')
    return rb, bar, hdr


RB_CASES = [("middle +10 frames", "MOVE", 10.0, (30, 70)), ("middle +80 frames (past the end)", "MOVE", 80, (60, 100)),
            ("middle -50 frames (past the start)", "MOVE", -50, (1, 41)),
            ("start handle -40 (past the start)", "START", -40, (1, 60)),
            ("end handle +60 (past the end)", "END", 60, (20, 100)),
            ("start handle past the end", "START", 50, (59, 60)), ("end handle past the start", "END", -50, (20, 21))]


def _rb(i):
    def prep():
        ranges(20, 60, 1, 100)
        redraw()

    def send():
        name, kind, df, _want = RB_CASES[i]
        rb, bar, hdr = _bar()
        check(f"Range Slider bar drawn ({name})", bar is not None)
        if bar is None:
            return
        xs, xe = rb.visual_segment(bar, 20, 60, bar["handle_w"])
        hw = bar["handle_w"]
        x0 = {"MOVE": (xs + xe) / 2.0, "START": xs + hw / 2.0, "END": xe - hw / 2.0}[kind]
        ppf = (bar["x1"] - bar["x0"]) / max(bar["e"] - bar["s"], 1)
        y = hdr.y + int((bar["y0"] + bar["y1"]) / 2)
        X = lambda d: int(round(hdr.x + x0 + d * ppf))
        ev('MOUSEMOVE', 'NOTHING', x=X(0), y=y)
        ev('LEFTMOUSE', 'PRESS', x=X(0), y=y)
        for k in range(1, 11):
            ev('MOUSEMOVE', 'NOTHING', x=X(df * k / 10.0), y=y)
        ev('LEFTMOUSE', 'RELEASE', x=X(df), y=y)

    def look():
        name, _kind, _df, want = RB_CASES[i]
        got = mod(".ui.time_slider_view").playback_range(bpy.context.scene)
        check(f"Range Slider {name}: playback {got} (Maya {want})", tuple(got) == want)
    step(prep)
    step(send)
    step(look)


for _i in range(len(RB_CASES)):
    _rb(_i)


# --- Shift range + Delete ------------------------------------------------------------------------------------------

KS = (1, 4, 4.4, 4.6, 5, 10, 14.6, 15, 15.4, 15.7, 16, 20)


@step
def s_range_keys():
    ranges(1, 24)
    ob = bpy.data.objects["pCube1"]
    if ob.animation_data:
        ob.animation_data_clear()
    for f in KS:
        ob.location.x = f
        ob.keyframe_insert("location", index=0, frame=f)
    for o in bpy.context.view_layer.objects:
        o.select_set(o == ob)
    bpy.context.view_layer.objects.active = ob
    bpy.context.scene.frame_set(12)
    redraw()


@step
def s_range_drag():
    a, b = int(round(wx(5))), int(round(wx(15)))
    ev('MOUSEMOVE', 'NOTHING', x=a, y=ty())
    ev('LEFT_SHIFT', 'PRESS')
    ev('LEFTMOUSE', 'PRESS', x=a, y=ty(), shift=True)
    for k in range(1, 9):
        ev('MOUSEMOVE', 'NOTHING', x=a + (b - a) * k // 8, y=ty(), shift=True)
    ev('LEFTMOUSE', 'RELEASE', x=b, y=ty(), shift=True)
    ev('LEFT_SHIFT', 'RELEASE')


@step
def s_range_delete():
    wm = bpy.context.window_manager
    got = (tuple(wm.allset_time_range), wm.allset_time_range_on)
    check(f"Shift-drag 5 -> 15 highlights 5..15 ({got})", got == ((5, 15), True))
    area, region = timeline()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.allset.time_keys(action='DELETE')       # the Time Slider menu's Delete
    fc = next(iter(mod(".operators.key_nodes").node_fcurves(bpy.data.objects["pCube1"])))
    left = [round(kp.co.x, 3) for kp in fc.keyframe_points]
    want = [1, 4, 4.4, 4.6, 16, 20]
    check(f"Delete on the range 5..15 removes the keys from 5 up to 16 ({left}, Maya {want})", left == want)


run()
