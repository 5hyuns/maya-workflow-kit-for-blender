"""Keys of a locked animation layer stay with the mouse and keys of the Graph Editor and the Dope Sheet: a left drag on
a selected key, Delete, Ctrl+C / Ctrl+V and Ctrl+Shift+V. With the layer unlocked the same events change them, and a paste skips a
channel locked in the Channel Box."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim  # noqa: E402
from sim import MODULE, check, ev, run, setup, step, tap, view3d, win  # noqa: E402

GUI_TIMEOUT = 300
START = [(1, 0), (10, 2), (20, 4)]
C = {}


def mod(name):
    return import_module(f"{MODULE}.{name}")


def cube():
    return bpy.data.objects["Cube"]


def curve():
    act = cube().animation_data.action
    return next(iter(mod("compat").action_fcurves(act)), None) if act is not None else None


def keys():
    fc = curve()
    return [(round(kp.co.x, 2), round(kp.co.y, 2)) for kp in fc.keyframe_points] if fc is not None else []


def region():
    return next(r for r in C["area"].regions if r.type == 'WINDOW')


def key_point():
    """Window pixel of the key at frame 10."""
    r = region()
    y = sim.graph_value(curve(), 2.0) if C["ui"] == 'FCURVES' else 0.0
    x, y = r.view2d.view_to_region(10.0, y, clip=False)
    if C["ui"] == 'DOPESHEET':              # the object's Translate X row, found by clicking (below)
        y = C.get("row", r.height // 2)
    return r.x + int(x), r.y + int(y)


def reset(ui, lock):
    def f():
        C["ui"] = ui
        C["area"].ui_type = ui
        sc = bpy.context.scene
        sc.allset_anim_layers.clear()
        ob = cube()
        ob.animation_data_clear()
        ob.lock_location = (False, False, False)
        for frame, x in START:
            ob.location.x = x
            ob.keyframe_insert("location", index=0, frame=frame)
        sc.frame_set(15)
        if lock == "layer" or lock == "open":
            with bpy.context.temp_override(window=win()):
                bpy.ops.allset.anim_layer_create(from_selected=True)
            layers = mod("operators.anim_layers")
            sc.allset_anim_layer_index = 0
            sc.allset_anim_layers[layers.BASE].lock = lock == "layer"
            layers.sync(sc)
        elif lock == "channel":
            mod("ui.channel_box").set_locked(ob, "tx", True)
        sc.tool_settings.use_snap_anim = False
        for kp in curve().keyframe_points:
            kp.select_control_point = kp.select_left_handle = kp.select_right_handle = kp.co.x == 10
        curve().select = True
    return f


def frame_view():
    with bpy.context.temp_override(window=win(), area=C["area"], region=region()):
        (bpy.ops.graph if C["ui"] == 'FCURVES' else bpy.ops.action).view_all()


def hover():
    x, y = key_point()
    C["xy"] = (x, y)
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)


def find_row():
    """The key's height in the Dope Sheet: the middle of the lowest row whose click selects it alone."""
    hits = []
    r = region()
    with bpy.context.temp_override(window=win(), area=C["area"], region=r):
        x, _y = r.view2d.view_to_region(10.0, 0.0, clip=False)
        for y in range(r.height - 30, 20, -4):
            for kp in curve().keyframe_points:
                kp.select_control_point = False
            try:
                bpy.ops.action.clickselect(mouse_x=int(x), mouse_y=y, deselect_all=True)
            except RuntimeError:
                continue
            if [kp.co.x for kp in curve().keyframe_points if kp.select_control_point] == [10]:
                hits.append(y)
    row = [y for y in hits if y < hits[-1] + 16]
    check(f"the key's row found ({hits})", row)
    for kp in curve().keyframe_points:              # the last click missed: pick the key again
        kp.select_control_point = kp.select_left_handle = kp.select_right_handle = kp.co.x == 10
    C["row"] = sum(row) // len(row) if row else r.height // 2


@step
def s_setup():
    setup()
    bpy.ops.allset.keymap_activate()
    C["area"], _r = view3d()
    for o in bpy.context.view_layer.objects:
        o.select_set(o.name == "Cube")
    bpy.context.view_layer.objects.active = cube()


def press():
    ev('LEFTMOUSE', 'PRESS', x=C["xy"][0], y=C["xy"][1])


def drag(k):
    def f():
        ev('MOUSEMOVE', 'NOTHING', x=C["xy"][0] + 40 * k, y=C["xy"][1])
    return f


def release():
    ev('LEFTMOUSE', 'RELEASE', x=C["xy"][0] + 160, y=C["xy"][1])


def key(name, ctrl=False, shift=False):
    def down():
        ev(name, 'PRESS', x=C["xy"][0], y=C["xy"][1], ctrl=ctrl, shift=shift)

    def up():
        ev(name, 'RELEASE', x=C["xy"][0], y=C["xy"][1], ctrl=ctrl, shift=shift)
    return [down, up]


def result(label, changed):
    def f():
        now = keys()
        check(f"{C['ui']}, {label}: the keys {'change' if changed else 'stay'} ({now})", (now != START) == changed)
        check(f"{C['ui']}, {label}: no lock is left on the curve", curve() is None or not curve().lock)
        if C.setdefault("rows", set()) != C["rows"] | {C["ui"]}:     # once per editor: the area switched editors
            C["rows"].add(C["ui"])
            check(f"{C['ui']}: one toolbar row, on top under the menus",
                  mod("ui.editor_headers").toolbar_row(C["area"]))
    return f


DRAG = [press, *(drag(k) for k in range(1, 5)), release]
DELETE = key('DEL')
PASTE = [lambda: ev('LEFT_CTRL', 'PRESS', ctrl=True), *key('C', ctrl=True), *key('V', ctrl=True),
         lambda: ev('LEFT_CTRL', 'RELEASE')]
FLIPPED = [lambda: ev('LEFT_CTRL', 'PRESS', ctrl=True), *key('C', ctrl=True),
           lambda: ev('LEFT_SHIFT', 'PRESS', ctrl=True, shift=True), *key('V', ctrl=True, shift=True),
           lambda: ev('LEFT_SHIFT', 'RELEASE', ctrl=True), lambda: ev('LEFT_CTRL', 'RELEASE')]
for _ui in ('FCURVES', 'DOPESHEET'):
    for _lock, _name, _acts, _changed in (
            ("open", "unlocked layer, drag", DRAG, True), ("layer", "locked layer, drag", DRAG, False),
            ("open", "unlocked layer, Delete", DELETE, True), ("layer", "locked layer, Delete", DELETE, False),
            ("open", "unlocked layer, paste", PASTE, True), ("layer", "locked layer, paste", PASTE, False),
            ("channel", "Channel Box lock, paste", PASTE, False),
            ("open", "unlocked layer, Ctrl+Shift+V", FLIPPED, True),
            ("layer", "locked layer, Ctrl+Shift+V", FLIPPED, False),
            ("channel", "Channel Box lock, Ctrl+Shift+V", FLIPPED, False)):
        for _f in (reset(_ui, _lock), lambda: None, frame_view, lambda: None,
                   *((find_row,) if _ui == 'DOPESHEET' else ()), hover, lambda: None, *_acts, lambda: None,
                   result(_name, _changed)):
            step(_f)

run()
