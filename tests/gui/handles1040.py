"""Scene and steps shared by the #1040 GUI tests (not a test itself): the Maya Workflow Kit layout with the big view
switched to the Graph Editor, pCube1 Translate X keyed 1 at frame 5 and 3 at frame 25 (0.01 and 0.03 stored, the scene
is in centimetres), non-weighted tangents that rise at the first key and fall at the last one, 45 degrees on screen.

Places a test clicks (region pixels, kept in ``P`` from the start state, so they stay known while a handle is hidden):
"h5" = the end of the first key's left handle, "h25" = the end of the last key's right handle (both point away from
the curve), "empty" = a place with no curve, "curve" = on the curve at frame 15."""

import math
import os
import sys
from importlib import import_module

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, graph_value, step, setup, view3d, win, load_maya_layout  # noqa: E402

C = {}
P = {}
KEYS = ((5, 0.01), (25, 0.03))
THIRD = 20.0 / 3.0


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


def _mine(h):
    return [i for i in range(len(h)) if h.fcurves[int(h.curves[i])] == curve()]


def shown():
    """Keys of the curve whose handles are shown."""
    h = handles()
    return sorted({int(h.keys[i]) for i in _mine(h)})


def picked():
    """(key index, side) of the picked handles: side 0 = left, 1 = right."""
    h = handles()
    return sorted((int(h.keys[i]), int(h.sides[i])) for i in _mine(h) if h.selected[i])


def keys():
    """Per key: is the key itself selected."""
    return [bool(kp.select_control_point) for kp in curve().keyframe_points]


def flags():
    return [(bool(kp.select_control_point), bool(kp.select_left_handle), bool(kp.select_right_handle))
            for kp in curve().keyframe_points]


def values():
    return [round(kp.co[1], 6) for kp in curve().keyframe_points]


def frames():
    return [round(kp.co[0], 4) for kp in curve().keyframe_points]


def view_px(frame, value):
    # the mapping the handles are drawn with: View2D.view_to_region gives whole pixels
    (x, y), = mod(".ui.graph_keys_draw").to_region(region(), np.array(((frame, graph_value(curve(), value)),)))
    return float(x), float(y)


def key_px(i):
    kp = curve().keyframe_points[i]
    return view_px(kp.co[0], kp.co[1])


def angle(i, side):
    """Direction on screen of key ``i``'s tangent side, in degrees (0 = to the right, 90 = up)."""
    kp = curve().keyframe_points[i]
    h = kp.handle_left if side == 0 else kp.handle_right
    kx, ky = view_px(kp.co[0], kp.co[1])
    hx, hy = view_px(h[0], h[1])
    return round(math.degrees(math.atan2(hy - ky, hx - kx)), 1)


def end_px(key, side):
    h = handles()
    r = next(i for i in _mine(h) if h.keys[i] == key and h.sides[i] == side)
    return tuple(float(v) for v in h.end_px[r])


def move_to(rx, ry):
    r = region()
    ev('MOUSEMOVE', 'NOTHING', x=int(round(r.x + rx)), y=int(round(r.y + ry)))


def select(state):
    """Put the curve's selection: ``state`` = per key 'key', 'left', 'right' or None."""
    fc = curve()
    for other in mod(".compat").id_fcurves(bpy.data.objects["pCube1"]):
        other.select = other == fc
        for kp in other.keyframe_points:
            kp.select_control_point = kp.select_left_handle = kp.select_right_handle = False
    for kp, what in zip(fc.keyframe_points, state):
        if what == 'key':                   # Blender sets a selected key's handle flags too
            kp.select_control_point = kp.select_left_handle = kp.select_right_handle = True
        elif what == 'left':
            kp.select_left_handle = True
        elif what == 'right':
            kp.select_right_handle = True
    C["area"].tag_redraw()


def reset(state=('key', 'key')):
    """The start again: the keys at 1 and 3 with their first tangents, the selection ``state``."""
    fc = curve()
    slope = C["slope"]
    for kp, (f, v), s in zip(fc.keyframe_points, KEYS, (slope, -slope)):
        kp.handle_left_type = kp.handle_right_type = 'ALIGNED'
        kp.co = (f, v)
        kp.handle_left = (f - THIRD, v - THIRD * s)
        kp.handle_right = (f + THIRD, v + THIRD * s)
    fc.update()
    select(state)


def install(tangents):
    """The steps that build the scene; ``tangents`` = 'ACTIVE' (On Active Keys) or 'ALWAYS' (View > Tangents)."""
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
        for f, v in KEYS:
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
        with bpy.context.temp_override(window=win(), area=a, region=region()):
            bpy.context.window_manager.allset_graph_tangents = tangents
        fc = curve()
        mod(".operators.graph_weights").set_weighted(fc, False)
        C["slope"] = 0.0
        reset()
        with bpy.context.temp_override(window=win(), area=a, region=region()):
            bpy.ops.graph.view_all()
            bpy.ops.view2d.zoom_out()
        move_to(region().width // 2, 20)

    step(lambda: None)

    @step
    def s_tangents():
        (x0, y0), (x1, y1) = view_px(0.0, 0.0), view_px(1.0, 1.0)
        C["slope"] = (x1 - x0) / (y1 - y0)          # stored value per frame that draws at 45 degrees
        reset()

    for _ in range(2):
        step(lambda: None)

    @step
    def s_places():
        check(f"the scene is in centimetres: Translate X 1 and 3 are stored as {values()}",
              abs(mod(".operators.units").maya_unit() - 0.01) < 1e-9 and values() == [0.01, 0.03])
        check(f"View > Tangents is {tangents}", bpy.context.window_manager is not None
              and space().use_only_selected_keyframe_handles == (tangents == 'ACTIVE'))
        P["h5"] = end_px(0, 0)
        P["h25"] = end_px(1, 1)
        x, _y = view_px(15.0, 0.02)
        P["curve"] = view_px(15.0, curve().evaluate(15.0))
        P["empty"] = (x, key_px(1)[1] + 60.0)
        check(f"the tangents start at 45 degrees on screen ({angle(0, 0)}, {angle(0, 1)}, {angle(1, 0)}, "
              f"{angle(1, 1)})",
              (angle(0, 0), angle(0, 1), angle(1, 0), angle(1, 1)) == (-135.0, 45.0, 135.0, -45.0))


def start(state=('key', 'key')):
    """The start state again, as an undo step of its own (an undo of what follows comes back here)."""
    def go():
        reset(state)
        bpy.ops.ed.undo_push(message="start")
    step(go)
    step(lambda: None)


def click(place, shift=False, ctrl=False):
    """A left click at ``P[place]`` with the held keys."""
    step(lambda: move_to(*P[place]))

    def press():
        if ctrl:
            ev('LEFT_CTRL', 'PRESS', ctrl=True)
        if shift:
            ev('LEFT_SHIFT', 'PRESS', shift=True, ctrl=ctrl)
        ev('LEFTMOUSE', 'PRESS', shift=shift, ctrl=ctrl)
        ev('LEFTMOUSE', 'RELEASE', shift=shift, ctrl=ctrl)
        if shift:
            ev('LEFT_SHIFT', 'RELEASE', ctrl=ctrl)
        if ctrl:
            ev('LEFT_CTRL', 'RELEASE')
    step(press)
    step(lambda: None)


def middle_drag(dy=40, n=6):
    """A middle drag of ``dy`` pixels up from the empty place; the state before it is kept in ``C["before"]``."""
    def go():
        C["before"] = {"angles": [angle(0, 0), angle(1, 1)], "px": [key_px(0), key_px(1)]}
        move_to(*P["empty"])
    step(go)
    step(lambda: ev('MIDDLEMOUSE', 'PRESS'))
    for i in range(1, n + 1):
        def mv(i=i):
            x, y = P["empty"]
            move_to(x, y + dy * i / n)
        step(mv)
    step(lambda: ev('MIDDLEMOUSE', 'RELEASE'))
    step(lambda: None)


def moved_px():
    """How far each key went up on screen since ``middle_drag`` began, in pixels."""
    return [round(key_px(i)[1] - C["before"]["px"][i][1], 1) for i in (0, 1)]


def undo():
    """Ctrl+Z over the Graph Editor."""
    def keys_():
        ev('LEFT_CTRL', 'PRESS', ctrl=True)
        ev('Z', 'PRESS', ctrl=True)
        ev('Z', 'RELEASE', ctrl=True)
        ev('LEFT_CTRL', 'RELEASE')
    step(keys_)
    step(lambda: None)
