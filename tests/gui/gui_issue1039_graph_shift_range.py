"""#1039 in a real UI: pCube1 keyed on Translate X / Y / Z and Rotate X / Y / Z, the Graph Editor open. A click on
the Translate X row, then Shift + click on the Rotate Y row picks the five rows from Translate X to Rotate Y, like
Maya; a Ctrl + click then takes one row out."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, run, setup, step, win, load_maya_layout  # noqa: E402

GUI_TIMEOUT = 240
C = {}
NAMES = ["Translate X", "Translate Y", "Translate Z", "Rotate X", "Rotate Y", "Rotate Z"]


def mod(name):
    return import_module(MODULE + name)


def v3d():
    area = max((a for a in win().screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    return area, next(r for r in area.regions if r.type == 'WINDOW')


def editor(ui_type):
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            if a.ui_type == ui_type:
                return w, a
    return None, None


def redraw():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            a.tag_redraw()


def wev(window, type, value, x, y, **kw):
    window.event_simulate(type=type, value=value, x=x, y=y, **kw)


def row_point(index):
    """Window position of list row ``index`` (0 = the pCube1 node row)."""
    w, a = editor('FCURVES')
    ch = next(r for r in a.regions if r.type == 'CHANNELS')
    top, h = mod(".ui.editor_chrome").metrics(ch)
    return w, ch.x + 60, ch.y + top - int((index + 0.5) * h)


def click(index, **mods):
    w, x, y = row_point(index)
    wev(w, 'MOUSEMOVE', 'NOTHING', x, y)
    for key in ("shift", "ctrl"):
        if mods.get(key):
            wev(w, 'LEFT_' + key.upper(), 'PRESS', x, y, **mods)
    wev(w, 'LEFTMOUSE', 'PRESS', x, y, **mods)
    wev(w, 'LEFTMOUSE', 'RELEASE', x, y, **mods)
    for key in ("shift", "ctrl"):
        if mods.get(key):
            wev(w, 'LEFT_' + key.upper(), 'RELEASE', x, y)


def shown():
    """Names of the channels whose curve is picked and shown, in list order."""
    chrome = mod(".ui.editor_chrome")
    fcs = {chrome.attr_label(fc): fc for fc in chrome.object_curves(bpy.data.objects[C["ob"]])}
    return [n for n in NAMES if fcs[n].select and not fcs[n].hide]


@step
def s_setup():
    setup()
    bpy.ops.allset.make_maya(open_layout=False)
    load_maya_layout()


@step
def s_scene():
    bpy.ops.allset.keymap_activate()
    area, region = v3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.allset.create(kind='CUBE')
        ob = bpy.context.active_object
        ob.rotation_mode = 'XYZ'
        for path in ("location", "rotation_euler"):
            for i in range(3):
                ob.keyframe_insert(path, index=i, frame=1)
                ob.keyframe_insert(path, index=i, frame=24)
        C["ob"] = ob.name
        C["graph"] = bpy.ops.allset.menu_item(item="Windows/Animation Editors/Graph Editor")


@step
def s_graph():
    _w, a = editor('FCURVES')
    check(f"Graph Editor window opened ({C['graph']})", a is not None)
    redraw()


@step
def s_graph_wait():
    redraw()


@step
def s_rows():
    chrome = mod(".ui.editor_chrome")
    w, a = editor('FCURVES')
    ch = next(r for r in a.regions if r.type == 'CHANNELS')
    with bpy.context.temp_override(window=w, area=a, region=ch):
        rows = chrome.rows(bpy.context, a.spaces.active)
    names = [chrome.attr_label(fc) if k == "ATTR" else n.name for k, n, fc in rows]
    check(f"list rows = pCube1 and its six channels ({names})", names == [C["ob"]] + NAMES)
    click(1)                                        # Translate X


@step
def s_first():
    check(f"click Translate X -> only that curve ({shown()})", shown() == ["Translate X"])
    click(5, shift=True)                            # Rotate Y


@step
def s_range():
    check(f"Shift + click Rotate Y -> the five rows from Translate X to Rotate Y ({shown()})",
          shown() == ["Translate X", "Translate Y", "Translate Z", "Rotate X", "Rotate Y"])
    click(3, shift=True)                            # Translate Z: the range counts from Translate X again


@step
def s_shrink():
    check(f"Shift + click Translate Z -> Translate X .. Translate Z ({shown()})",
          shown() == ["Translate X", "Translate Y", "Translate Z"])
    click(2, ctrl=True)                             # Translate Y out


@step
def s_toggle():
    check(f"Ctrl + click Translate Y takes it out ({shown()})", shown() == ["Translate X", "Translate Z"])
    click(6, ctrl=True, shift=True)                 # start row = Translate Y; Ctrl + Shift adds Translate Y .. Rotate Z


@step
def s_range_add():
    check(f"Ctrl + Shift + click Rotate Z adds the rows from Translate Y ({shown()})", shown() == NAMES)
    wm = bpy.context.window_manager
    while len(wm.windows) > 1:
        with bpy.context.temp_override(window=wm.windows[-1]):
            bpy.ops.wm.window_close()


run()
