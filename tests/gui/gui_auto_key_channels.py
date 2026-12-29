"""Auto Key with several channels picked in the Channel Box, in a real UI: a cube with keys on Translate X, Y and Z at
frame 1, the current frame 5. Every picked channel gets a key at frame 5 whichever way the values are entered:
- a drag down the three value fields, then 5 and Enter;
- +=2 and Enter in one of the picked fields;
- a left drag across one of the picked fields;
- a middle drag in the view after the three channel names were picked.
The values are still there after the current frame went away and came back, and one Undo takes back an entry's values
and keys together. A middle drag in the view that ends with Esc, the right button or a change of the current frame
leaves no key and no value."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, dock_area, dock_region, ev, find_button, run, setup, step, tap, view3d, win  # noqa: E402,E501

C = {}
GUI_TIMEOUT = 300
THREE = ["tx", "ty", "tz"]


def dock():
    return dock_area(), dock_region()


def cb():
    return import_module(MODULE + ".ui.channel_box")


def cube():
    return bpy.data.objects["Cube"]


def values():
    return tuple(round(v, 3) for v in cube().location)


def key_frames():
    out = {fc.array_index: [round(k.co.x) for k in fc.keyframe_points]
           for fc in import_module(MODULE + ".compat").id_fcurves(cube()) if fc.data_path == "location"}
    return [out.get(i) for i in range(3)]


def go_and_come_back():
    scene = bpy.context.scene
    scene.frame_set(1)
    scene.frame_set(5)


@step
def s_setup():
    setup()
    ob = cube()
    ob.location = (0.0, 0.0, 0.0)
    for o in bpy.context.view_layer.objects:
        o.select_set(o == ob)
    bpy.context.view_layer.objects.active = ob
    bpy.context.scene.frame_set(1)
    ob.keyframe_insert("location", frame=1)
    bpy.context.scene.frame_set(5)
    bpy.context.scene.allset_auto_key = True
    cb().set_selected_channels([])
    dock_area('CHANNEL_BOX')


@step
def s_wait():
    for a in win().screen.areas:
        a.tag_redraw()
    bpy.ops.ed.undo_push(message="test start")


for _key in ("tx", "tz"):
    step(find_button(dock, lambda p, _c, k=_key: p.endswith(f"allset_cb.{k}_text"), C, _key, x_frac=0.7, step_px=4))


@step
def s_found():
    check(f"Translate X / Z fields found ({C.get('tx')}, {C.get('tz')})", C.get("tx") and C.get("tz"))
    if not (C.get("tx") and C.get("tz")):
        raise RuntimeError("fields not found")


def wait(tag, n=2):
    for i in range(n):
        def idle():
            pass
        idle.__name__ = f"s_{tag}_wait{i}"
        step(idle)


def drag(tag, button, start, end, moves=8):
    """Hover, press ``button`` at ``start()``, move to ``end()`` one step per tick, release."""
    def hover():
        x, y = start()
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
    hover.__name__ = f"s_{tag}_hover"
    step(hover)

    def hover2():
        x, y = start()
        ev('MOUSEMOVE', 'NOTHING', x=x + 1, y=y)
    hover2.__name__ = f"s_{tag}_hover2"
    step(hover2)

    def press():
        x, y = start()
        ev(button, 'PRESS', x=x, y=y)
    press.__name__ = f"s_{tag}_press"
    step(press)
    for i in range(1, moves + 1):
        def move(i=i):
            (x0, y0), (x1, y1) = start(), end()
            ev('MOUSEMOVE', 'NOTHING', x=round(x0 + (x1 - x0) * i / moves), y=round(y0 + (y1 - y0) * i / moves))
        move.__name__ = f"s_{tag}_move{i}"
        step(move)

    def release():
        ev(button, 'RELEASE')
    release.__name__ = f"s_{tag}_release"
    step(release)
    wait(tag)


def type_text(tag, text):
    def clear():
        ev('A', 'PRESS', ctrl=True)
        ev('A', 'RELEASE', ctrl=True)
    clear.__name__ = f"s_{tag}_clear"
    step(clear)
    for i, char in enumerate(text):
        def one(char=char):
            ev('TEXTINPUT', 'PRESS', unicode=char)
        one.__name__ = f"s_{tag}_char{i}"
        step(one)

    def enter():
        tap('RET')
    enter.__name__ = f"s_{tag}_enter"
    step(enter)
    wait(tag + "_enter")


def expect(tag, what, want=None):
    """After an entry: the three values, a key on each at frame 5, the values kept over a frame change, one Undo."""
    def look():
        now = values()
        if want is None:
            check(f"{what}: the three values moved ({now})", 0.0 not in now)
        else:
            check(f"{what}: Translate X Y Z = {want} ({now})", now == want)
        check(f"{what}: a key at frame 5 on each ({key_frames()})", key_frames() == [[1, 5], [1, 5], [1, 5]])
        go_and_come_back()
        check(f"{what}: the values stay after a frame change ({values()})", values() == now)
    look.__name__ = f"s_{tag}_look"
    step(look)

    def undo():
        with bpy.context.temp_override(window=win()):
            bpy.ops.ed.undo()
    undo.__name__ = f"s_{tag}_undo"
    step(undo)
    wait(tag + "_undo")

    def undone():
        check(f"{what}: one Undo takes back the keys ({key_frames()})", key_frames() == [[1], [1], [1]])
        check(f"{what}: ... and the values ({values()})", values() == (0.0, 0.0, 0.0))
        bpy.context.scene.frame_set(5)
        bpy.context.scene.allset_auto_key = True
    undone.__name__ = f"s_{tag}_undone"
    step(undone)


# a drag down the three fields picks them and opens the editor: 5, Enter
drag("pick", 'LEFTMOUSE', lambda: C["tx"], lambda: C["tz"])


@step
def s_picked():
    check(f"a drag down the fields picks Translate X Y Z ({cb().selected_channels()})",
          cb().selected_channels() == THREE)


type_text("typed", "5")
expect("typed", "5 typed", (5.0, 5.0, 5.0))


# a click on one of the picked fields edits it: +=2, Enter
@step
def s_again():
    cb().set_selected_channels(THREE)


@step
def s_rel_hover():
    x, y = C["tx"]
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)


@step
def s_rel_hover2():
    x, y = C["tx"]
    ev('MOUSEMOVE', 'NOTHING', x=x + 1, y=y)


@step
def s_rel_click():
    ev('LEFTMOUSE', 'PRESS')
    ev('LEFTMOUSE', 'RELEASE')


type_text("relative", "+=2")
expect("relative", "+=2 typed", (2.0, 2.0, 2.0))


@step
def s_again2():
    cb().set_selected_channels(THREE)


# a left drag across one of the picked fields
drag("field", 'LEFTMOUSE', lambda: C["tx"], lambda: (C["tx"][0] + 40, C["tx"][1]))
expect("field", "field dragged")


# the channel names picked, then a middle drag in the view
@step
def s_again3():
    cb().set_selected_channels([])


for _key in ("tx", "tz"):
    step(find_button(dock, lambda p, _c, k=_key: p.endswith((f"allset_cb.{k}_sel", f"allset_cb.{k}_sel_on")), C,
                     _key + "_name", x_frac=0.25, step_px=4))


@step
def s_names():
    check("Translate X / Z names found", C.get("tx_name") and C.get("tz_name"))
    if not (C.get("tx_name") and C.get("tz_name")):
        raise RuntimeError("names not found")


drag("names", 'LEFTMOUSE', lambda: C["tx_name"], lambda: C["tz_name"])


@step
def s_names_picked():
    check(f"a drag down the names picks Translate X Y Z ({cb().selected_channels()})",
          cb().selected_channels() == THREE)


def view_point(dx=0, dy=0):
    _area, region = view3d()
    return region.x + region.width // 2 + dx, region.y + region.height // 3 + dy


drag("slider", 'MIDDLEMOUSE', view_point, lambda: view_point(80, 60))
expect("slider", "middle drag in the view")


# the same drag cancelled while the button is down
def cancelled(tag, what, end):
    def pick():
        # start from the scene of the beginning, whatever the entry before left
        for fc in import_module(MODULE + ".compat").id_fcurves(cube()):
            for i in reversed(range(len(fc.keyframe_points))):
                if round(fc.keyframe_points[i].co.x) != 1:
                    fc.keyframe_points.remove(fc.keyframe_points[i])
        bpy.context.scene.frame_set(1)
        bpy.context.scene.frame_set(5)
        check(f"{what}: starts at 0 0 0 with a key at frame 1 ({values()}, {key_frames()})",
              values() == (0.0, 0.0, 0.0) and key_frames() == [[1], [1], [1]])
        cb().set_selected_channels(THREE)
    pick.__name__ = f"s_{tag}_pick"
    step(pick)

    def press():
        x, y = view_point()
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
        ev('MIDDLEMOUSE', 'PRESS', x=x, y=y)
    press.__name__ = f"s_{tag}_press"
    step(press)
    for i in range(1, 6):
        def move(i=i):
            x, y = view_point(16 * i, 12 * i)
            ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
        move.__name__ = f"s_{tag}_move{i}"
        step(move)

    def stop():
        check(f"{what}: the drag moved the three values first ({values()})", 0.0 not in values())
        end()
    stop.__name__ = f"s_{tag}_stop"
    step(stop)

    def release():
        x, y = view_point(100, 80)
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
        ev('MIDDLEMOUSE', 'RELEASE', x=x, y=y)
    release.__name__ = f"s_{tag}_release"
    step(release)
    wait(tag)

    def look():
        check(f"{what}: no key is left ({key_frames()})", key_frames() == [[1], [1], [1]])
        check(f"{what}: the values are back ({values()})", values() == (0.0, 0.0, 0.0))
        bpy.context.scene.frame_set(5)
    look.__name__ = f"s_{tag}_look"
    step(look)


cancelled("esc", "Esc in a middle drag", lambda: tap('ESC'))
cancelled("rmb", "right button in a middle drag", lambda: tap('RIGHTMOUSE'))
cancelled("frame", "frame change in a middle drag", lambda: bpy.context.scene.frame_set(8))


run()
