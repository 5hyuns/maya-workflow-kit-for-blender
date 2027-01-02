"""Maya's global hotkeys over the Attribute Editor, in a separate window and beside a text field (#1048): Object/Component,
Duplicate and Toggle Visibility run there and leave the undo step they leave over the 3D View; a letter given to one of
them is typed, not run, while a field is edited; and the Outliner's own hotkeys stay the Outliner's."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import (MODULE, check, dock_area, dock_region, ev, find_button, load_maya_layout, run, setup,  # noqa: E402
                 step, tap, view3d, win)

C, UNDO = {}, {}
GUI_TIMEOUT = 600
KEYS = (("F8", 'F8', False), ("Ctrl+D", 'D', True), ("H", 'H', False))
GIVEN = (("F8", 'A', False),)


def mod(name):
    return import_module(MODULE + "." + name)


def scene():
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob)
        bpy.ops.mesh.primitive_cube_add(size=0.02)
        bpy.context.object.name = "box1"
        bpy.ops.ed.undo_push(message="scene")
    mod("command_line.undo_text")._scan()


def done():
    """What the last key did: the name of the command that shows in the scene, "" for none."""
    if bpy.context.mode == 'EDIT_MESH':
        return "F8"
    if len(bpy.data.objects) == 2:
        return "Ctrl+D"
    return "H" if bpy.data.objects["box1"].hide_viewport else ""


def outliner():
    area = next(a for a in win().screen.areas if a.type == 'OUTLINER')
    return next(r for r in area.regions if r.type == 'WINDOW')


def mid(region):
    return region.x + region.width // 2, region.y + region.height // 2


PLACES = {
    "3D View": lambda: (win(), *mid(view3d()[1])),
    "Attribute Editor": lambda: (win(), dock_region().x + dock_region().width - 20, dock_region().y + 80),
    "Outliner": lambda: (win(), outliner().x + int(outliner().width * .93), outliner().y + 60),
    "window": lambda: (C["window"], C["window"].width // 2, 60),
}


def press(place, keys):
    out = []
    for name, kind, ctrl in keys:
        def ready(place=place):
            scene()
            w, x, y = PLACES[place]()
            for dx in (-2, 0):
                w.event_simulate(type='MOUSEMOVE', value='NOTHING', x=int(x) + dx, y=int(y))
            C["serial"] = mod("command_line.undo_text")._serial[0]

        def hit(place=place, kind=kind, ctrl=ctrl):
            w, x, y = PLACES[place]()
            for value in ('PRESS', 'RELEASE'):
                w.event_simulate(type=kind, value=value, x=int(x), y=int(y), ctrl=ctrl)

        def look(place=place, name=name, kind=kind):
            text = mod("command_line.undo_text")
            text._scan()
            steps = text._serial[0] - C["serial"], text._stack[-1] if text._stack else ""
            check(f"{name} on {kind} over the {place}: {done()!r}", done() == name)
            want = UNDO.setdefault((name, kind), steps)
            check(f"{name} on {kind} over the {place}: undo {steps} (3D View {want})", steps == want and steps[0] == 1)
        out += [ready, hit, look]
    for fn in out:
        step(fn)


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_wait():
    bpy.ops.allset.dock_show(dock='ATTRIBUTE_EDITOR')


@step
def s_window():
    # a floating window with an editor that has no F8 and no H of its own
    bpy.ops.wm.window_new()
    C["window"] = next(w for w in bpy.context.window_manager.windows if w != win())
    C["window"].screen.areas[0].ui_type = 'NLA_EDITOR'


@step
def s_wait_2():
    check("the Attribute Editor tab", bpy.context.window_manager.allset_dock == 'ATTRIBUTE_EDITOR')


for _place in ("3D View", "Attribute Editor", "Outliner"):
    press(_place, KEYS)
press("window", (KEYS[0], KEYS[2]))          # Ctrl+D is the NLA Editor's own key


def give(command, kind):
    he = mod("ui.hotkey_editor")
    row = next(r for r in he.rows() if r["command"] == command and r["editable"])
    check(f"{command} on {kind}", he.assign(bpy.context, row, {"type": kind})[0])


@step
def s_give_a():
    give("SelectToggleMode", 'A')


for _place in ("3D View", "Attribute Editor", "Outliner"):
    press(_place, GIVEN)


@step
def s_field():
    scene()
    bpy.ops.allset.dock_show(dock='CHANNEL_BOX')
    dock_area('CHANNEL_BOX').tag_redraw()


@step
def s_field_wait():
    dock_area('CHANNEL_BOX').tag_redraw()


step(find_button(lambda: (dock_area(), dock_region()), lambda _p, c: "allset.cb_rename" in c, C, "name",
                 x_frac=0.08, step_px=4))


@step
def s_field_hover():
    ev('MOUSEMOVE', 'NOTHING', x=C["name"][0], y=C["name"][1])


@step
def s_field_click():
    ev('LEFTMOUSE', 'PRESS', x=C["name"][0], y=C["name"][1])
    ev('LEFTMOUSE', 'RELEASE')


for _i in range(3):
    @step
    def s_field_open():
        dock_area('CHANNEL_BOX').tag_redraw()


@step
def s_field_type():
    ev('A', 'PRESS', ctrl=True)              # select the whole text, then type over it
    ev('A', 'RELEASE', ctrl=True)
    ev('A', 'PRESS')                         # the key itself, then the character it types
    ev('TEXTINPUT', 'PRESS', unicode='a')
    ev('A', 'RELEASE')


@step
def s_field_enter():
    tap('RET')


@step
def s_field_enter_wait():
    pass


@step
def s_field_look():
    names = [ob.name for ob in bpy.data.objects]
    check(f"a letter in a field is typed: {names}, {bpy.context.mode}", names == ["a"] and bpy.context.mode == 'OBJECT')
    mod("ui.hotkey_editor").restore_all(bpy.context)
    give("SelectToggleMode", 'F')            # the Outliner's own hotkey (Reveal Selected)
    scene()
    _w, x, y = PLACES["Outliner"]()
    ev('MOUSEMOVE', 'NOTHING', x=x - 2, y=y)
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)


@step
def s_panel_key():
    tap('F')


@step
def s_panel_key_look():
    check(f"F over the Outliner stays the Outliner's: {done()!r}", done() == "")
    mod("ui.hotkey_editor").restore_all(bpy.context)


run(interval=0.12)
