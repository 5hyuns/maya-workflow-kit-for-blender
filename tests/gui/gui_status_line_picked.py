"""In the Maya Workflow Kit layout, typed into the Status Line input field like a Maya user: Absolute X 5 moves every
picked node, the one hidden while picked too, and a second value (X 7) lands at 7
on both; Rename "box" names three picked cubes in pick order (the first pick is
box, the lead box2) and the field then shows the lead's new name; "my-box", which the field refuses, renames nothing,
shows the lead's name again and leaves one undo step that changes nothing (a known limit, OPEN in
tests/test_hard_scenes_rename_one_rule.py)."""

import ctypes
import os
import sys
import tempfile
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, find_button, load_maya_layout, run, screenshot, setup, step, tap, view3d, win  # noqa: E402

SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")
C = {}
GUI_TIMEOUT = 600


def shot(name):
    if SHOTS:
        screenshot(os.path.join(SHOTS, name))


def strip():
    shelf = import_module(MODULE + ".ui.shelf")
    area = shelf.strip_area(win().screen)
    return area, next(r for r in area.regions if r.type == 'HEADER')


def inp():
    return bpy.context.scene.allset_input


def redraw():
    for a in win().screen.areas:
        a.tag_redraw()


def wait(tag, n=3):
    for i in range(n):
        def w():
            redraw()
        w.__name__ = f"s_{tag}_wait{i}"
        step(w)


def hover(key):
    x, y = C[key]
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)


def click(key):
    x, y = C[key]
    ev('LEFTMOUSE', 'PRESS', x=x, y=y)
    ev('LEFTMOUSE', 'RELEASE', x=x, y=y)


def undo_steps():
    """How many undo steps Blender holds (it prints them to the C stdout only)."""
    crt = ctypes.cdll.ucrtbase
    crt.fflush(None)
    sys.stdout.flush()
    fd, path = tempfile.mkstemp(suffix=".txt")
    saved = os.dup(1)
    try:
        os.dup2(fd, 1)
        bpy.context.window_manager.print_undo_steps()
        crt.fflush(None)
    finally:
        os.dup2(saved, 1)
        os.close(saved)
        os.close(fd)
    with open(path, encoding="utf-8", errors="replace") as f:
        count = sum("name=" in line for line in f)
    os.remove(path)
    return count


def cm(ob):
    return tuple(round(v * 100.0, 4) for v in ob.location)


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_scene():
    bpy.ops.allset.keymap_activate()
    # the Status Line starts with the input line collapsed, like Maya: open it, as a user would
    bpy.ops.allset.status_group(group="INPUT")
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        for _i in range(3):
            bpy.ops.allset.create(kind='CUBE')
        bpy.ops.wm.tool_set_by_id(name="builtin.move")
    cubes = [bpy.data.objects[f"pCube{n}"] for n in (1, 2, 3)]
    for ob, loc in zip(cubes, ((0.01, 0.02, 0.03), (0.04, 0.05, 0.06), (0.07, 0.08, 0.09))):
        ob.location = loc
    bpy.context.view_layer.update()
    cubes[1].hide_viewport = True
    bpy.context.view_layer.update()
    dag = import_module(MODULE + ".operators.dag")
    dag.set_picked(bpy.context, [cubes[1], cubes[0]])       # pCube1 and the hidden pCube2 picked, pCube3 not
    C["cubes"] = cubes
    inp().mode = 'ABS'
    redraw()


wait("scene", 3)
step(find_button(strip, lambda p, _c: p.endswith("allset_input.x"), C, "x"))


@step
def s_click_x():
    check(f"the X field found in the Status Line ({C.get('x')})", C.get("x"))
    if not C.get("x"):
        raise RuntimeError("X field not found")
    hover("x")


wait("x_hover", 2)
step(lambda: click("x"))
wait("x", 2)


@step
def s_type_x():
    ev('TEXTINPUT', 'PRESS', unicode="5")
    redraw()


@step
def s_enter_x():
    shot("gui_status_line_picked_x.png")
    tap('RET')


wait("x_done", 2)


@step
def s_moved_once():
    a, b, c = C["cubes"]
    check(f"Absolute X 5: pCube1 is at 5 2 3 ({cm(a)})", cm(a) == (5.0, 2.0, 3.0))
    check(f"the hidden picked pCube2 is at 5 5 6 ({cm(b)})", cm(b) == (5.0, 5.0, 6.0))
    check(f"pCube3, not picked, stays at 7 8 9 ({cm(c)})", cm(c) == (7.0, 8.0, 9.0))
    hover("x")


wait("x2_hover", 2)
step(lambda: click("x"))
wait("x2", 2)


@step
def s_type_x_again():
    ev('TEXTINPUT', 'PRESS', unicode="7")
    redraw()


@step
def s_enter_x_again():
    tap('RET')


wait("x2_done", 2)


@step
def s_moved():
    a, b, c = C["cubes"]
    check(f"then Absolute X 7: pCube1 is at 7 2 3 ({cm(a)})", cm(a) == (7.0, 2.0, 3.0))
    check(f"the hidden picked pCube2 is at 7 5 6 ({cm(b)})", cm(b) == (7.0, 5.0, 6.0))
    b.hide_viewport = False
    bpy.context.view_layer.update()
    dag = import_module(MODULE + ".operators.dag")
    pick_order = import_module(MODULE + ".operators.pick_order")
    dag.set_picked(bpy.context, [c, a, b])                  # picked in the order pCube3, pCube1, pCube2 (the lead)
    pick_order.set_order(bpy.context, [c, a, b])
    inp().mode = 'RENAME'
    redraw()


wait("rename", 3)
step(find_button(strip, lambda p, _c: p.endswith("allset_input.text"), C, "text"))


@step
def s_click_text():
    check(f"the Rename field found ({C.get('text')}) and shows the lead ({inp().text})",
          C.get("text") and inp().text == "pCube2")
    if not C.get("text"):
        raise RuntimeError("Rename field not found")
    hover("text")


wait("text_hover", 2)
step(lambda: click("text"))
wait("text", 2)


@step
def s_type_name():
    for ch in "box":                  # (a click on the field selects its whole text: typing replaces it)
        ev('TEXTINPUT', 'PRESS', unicode=ch)
    redraw()


@step
def s_enter_name():
    shot("gui_status_line_picked_rename.png")
    tap('RET')


wait("renamed", 2)


@step
def s_renamed():
    a, b, c = C["cubes"]
    check(f"Rename box in pick order: pCube3 = box, pCube1 = box1, pCube2 = box2 ({c.name}, {a.name}, {b.name})",
          (c.name, a.name, b.name) == ("box", "box1", "box2"))
    check(f"the shapes follow ({c.data.name}, {a.data.name}, {b.data.name})",
          (c.data.name, a.data.name, b.data.name) == ("boxShape", "boxShape1", "boxShape2"))
    check(f"the field shows the lead's new name ({inp().text})", inp().text == "box2")
    hover("text")


wait("refused_hover", 2)
step(lambda: click("text"))
wait("refused", 2)


@step
def s_type_refused():
    C["steps"] = undo_steps()
    for ch in "my-box":
        ev('TEXTINPUT', 'PRESS', unicode=ch)
    redraw()


@step
def s_enter_refused():
    tap('RET')


wait("refused_done", 2)


@step
def s_refused():
    notices = import_module(MODULE + ".ui.notices")
    names = [ob.name for ob in C["cubes"]]
    check(f"my-box renames nothing ({names})", names == ["box1", "box2", "box"])
    check(f"the Help Line says why ({notices.current()!r})", '"my-box" is not a name' in notices.current())
    check(f"the field shows the lead's name again ({inp().text})", inp().text == "box2")
    steps = undo_steps() - C["steps"]
    check(f"the refused name leaves one undo step, a known limit ({steps})", steps == 1)
    area, region = view3d()
    ev('MOUSEMOVE', 'NOTHING', x=region.x + region.width // 2, y=region.y + region.height // 2)


wait("undo_hover", 2)


@step
def s_undo():
    ev('Z', 'PRESS', ctrl=True)
    ev('Z', 'RELEASE', ctrl=True)


wait("undone", 2)


@step
def s_undone():
    names = sorted(ob.name for ob in bpy.data.objects if ob.type == 'MESH')
    check(f"one Undo takes back only that step, the names stay ({names})", names == ["box", "box1", "box2"])
    inp().mode = 'ABS'


run()
