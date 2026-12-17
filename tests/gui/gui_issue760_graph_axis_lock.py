"""#760 (Graph Editor): Shift+Alt+RMB zooms and Shift+Alt+MMB pans along the axis the drag starts in, like Maya;
Alt+RMB without Shift still zooms both axes. Also the Dope Sheet's Shift+Alt+MMB pan."""

import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import check, ev, load_maya_layout, run, screenshot, setup, step, view3d, win  # noqa: E402
from importlib import import_module  # noqa: E402
from sim import MODULE  # noqa: E402

SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")
C = {}
MOVES, STEP = 5, 8
NAV = {"VIEW2D_OT_pan", "VIEW2D_OT_zoom", "ALLSET_OT_nav_2d"}


def region():
    return next(r for r in C["area"].regions if r.type == 'WINDOW')


def rect():
    r = region()
    x0, y0 = r.view2d.region_to_view(0, 0)
    x1, y1 = r.view2d.region_to_view(r.width, r.height)
    return (x0, y0, x1, y1)


def size(rc):
    return rc[2] - rc[0], rc[3] - rc[1]


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_scene():
    area, reg = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=reg):
        bpy.ops.allset.create(kind='CUBE')
    ob = bpy.data.objects["pCube1"]
    for f, v in ((1, 0.0), (12, 10.0), (24, 4.0)):
        ob.location.x = v
        ob.keyframe_insert("location", index=0, frame=f)
    bpy.context.scene.frame_set(1)
    p = import_module(MODULE + ".preferences").get()
    p.graph_auto_frame = False
    p.graph_auto_frame_time = False
    C["area"] = area
    area.ui_type = 'FCURVES'


def add_case(name, button, shift, dx, dy, verify):
    st = {}

    def start():
        a = C["area"]
        with bpy.context.temp_override(window=win(), area=a, region=region()):
            if a.type == 'GRAPH_EDITOR':
                a.spaces.active.use_normalization = False
                bpy.ops.graph.view_all()
            else:
                bpy.ops.action.view_all()
        r = region()
        st["xy"] = [r.x + r.width // 2, r.y + r.height // 2]
        ev('MOUSEMOVE', 'NOTHING', x=st["xy"][0], y=st["xy"][1])

    def keys_down():
        st["rect0"] = rect()
        if shift:
            ev('LEFT_SHIFT', 'PRESS', shift=True, x=st["xy"][0], y=st["xy"][1])
        ev('LEFT_ALT', 'PRESS', alt=True, shift=shift, x=st["xy"][0], y=st["xy"][1])

    def press():
        ev(button, 'PRESS', alt=True, shift=shift, x=st["xy"][0], y=st["xy"][1])

    step(start)
    step(keys_down)
    step(press)
    for _ in range(MOVES):
        def move():
            st["xy"][0] += dx // MOVES
            st["xy"][1] += dy // MOVES
            ev('MOUSEMOVE', 'NOTHING', alt=True, shift=shift, x=st["xy"][0], y=st["xy"][1])
            st["modals"] = [op.bl_idname for op in win().modal_operators]
        step(move)

    def finish():
        st["rect1"] = rect()
        ev(button, 'RELEASE', alt=True, shift=shift, x=st["xy"][0], y=st["xy"][1])
        ev('LEFT_ALT', 'RELEASE', shift=shift, x=st["xy"][0], y=st["xy"][1])
        if shift:
            ev('LEFT_SHIFT', 'RELEASE', x=st["xy"][0], y=st["xy"][1])
    step(finish)
    step(lambda: None)

    def done():
        left = [op.bl_idname for op in win().modal_operators if op.bl_idname in NAV]
        check(f"{name}: nothing left running ({left})", not left)
        verify(name, st)
        if SHOTS:
            screenshot(os.path.join(SHOTS, f"issue760_{name}.png"))
    step(done)


def changed(a, b, tol=0.02):
    return abs(a - b) > tol * max(abs(a), abs(b), 1e-6)


def zoom_check(want_x, want_y):
    def verify(name, st):
        (w0, h0), (w1, h1) = size(st["rect0"]), size(st["rect1"])
        check(f"{name}: width {w0:.3f} -> {w1:.3f} (changes: {want_x}), height {h0:.3f} -> {h1:.3f} "
              f"(changes: {want_y}), modals {st.get('modals')}",
              changed(w0, w1) == want_x and changed(h0, h1) == want_y)
    return verify


def pan_check(want_x, want_y, size_tol=1e-3):
    """``size_tol``: the Dope Sheet snaps its row view to whole pixels (one px of 638 in a 638 px region)."""
    def verify(name, st):
        a, b = st["rect0"], st["rect1"]
        (w0, h0), (w1, h1) = size(a), size(b)
        moved_x = abs(a[0] - b[0]) > 0.02 * w0
        moved_y = abs(a[1] - b[1]) > 0.02 * h0
        check(f"{name}: pan {a[0] - b[0]:.3f}, {a[1] - b[1]:.3f} (x: {want_x}, y: {want_y}), size kept "
              f"({w0:.3f}x{h0:.3f} -> {w1:.3f}x{h1:.3f})",
              moved_x == want_x and moved_y == want_y and not changed(w0, w1, size_tol) and not changed(h0, h1, size_tol))
    return verify


D = STEP * MOVES
add_case("alt_rmb_diag", 'RIGHTMOUSE', False, D, D // 2, zoom_check(True, True))
add_case("shift_alt_rmb_sideways", 'RIGHTMOUSE', True, D, D // 2, zoom_check(True, False))
add_case("shift_alt_rmb_up", 'RIGHTMOUSE', True, D // 5, D, zoom_check(False, True))
add_case("alt_mmb_diag", 'MIDDLEMOUSE', False, D, D, pan_check(True, True))
add_case("shift_alt_mmb_sideways", 'MIDDLEMOUSE', True, D, D // 2, pan_check(True, False))
add_case("shift_alt_mmb_up", 'MIDDLEMOUSE', True, D // 5, D, pan_check(False, True))


@step
def s_dope():
    C["area"].ui_type = 'DOPESHEET'


step(lambda: None)
add_case("dope_shift_alt_mmb_sideways", 'MIDDLEMOUSE', True, D, D // 2, pan_check(True, False, 0.01))


@step
def s_back():
    C["area"].ui_type = 'FCURVES'


run()
