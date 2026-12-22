"""A right press in the key area of the Graph Editor and the Dope Sheet opens Maya's key menu (a plain list), not
Blender's context menu; the Graph Editor's Insert Key in it takes the frame that was clicked. Over the channel list
the press goes on to Blender."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, run, screenshot, setup, step, tap, view3d  # noqa: E402

SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")

GUI_TIMEOUT = 300
C = {"drawn": []}


def mod(name):
    return import_module(f"{MODULE}.{name}")


def _recorder(name):
    def draw(self, context):
        C["drawn"].append(name)
    return draw


def s_setup():
    setup()
    bpy.ops.allset.keymap_activate()
    C["area"], _r = view3d()
    ob = bpy.data.objects["Cube"]
    for o in bpy.context.view_layer.objects:
        o.select_set(o is ob)
    bpy.context.view_layer.objects.active = ob
    for frame, x in ((1, 0.0), (10, 2.0), (20, 4.0)):
        ob.location.x = x
        ob.keyframe_insert("location", index=0, frame=frame)
    rmb = mod("ui.key_editor_menu")
    C["draws"] = []
    for name in (*rmb.MENU_IDS.values(), "GRAPH_MT_context_menu", "DOPESHEET_MT_context_menu",
                 "DOPESHEET_MT_channel_context_menu", "GRAPH_MT_channel_context_menu"):
        cls = getattr(bpy.types, name, None)
        if cls is not None:
            f = _recorder(name)
            cls.append(f)
            C["draws"].append((cls, f))


def region(kind='WINDOW'):
    return next(r for r in C["area"].regions if r.type == kind)


def show(ui):
    def f():
        C["ui"] = ui
        C["area"].ui_type = ui
    return f


def frame_view():
    with bpy.context.temp_override(area=C["area"], region=region()):
        (bpy.ops.graph if C["ui"] == 'FCURVES' else bpy.ops.action).view_all()


def press(kind, frame=None):
    def f():
        C["drawn"].clear()
        r = region(kind)
        if frame is None:
            x, y = r.x + r.width // 2, r.y + r.height // 2
        else:
            vx, _vy = r.view2d.view_to_region(frame, 0.0, clip=False)
            x, y = r.x + int(vx), r.y + r.height // 2
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
        ev('RIGHTMOUSE', 'PRESS', x=x, y=y)
        ev('RIGHTMOUSE', 'RELEASE', x=x, y=y)
    return f


def opened(label, want):
    def f():
        drawn = set(C["drawn"])
        kit_menus = set(mod("ui.key_editor_menu").MENU_IDS.values())
        if want:
            check(f"{label}: the Maya key menu opens ({sorted(drawn)})", want in drawn)
        else:
            check(f"{label}: the press goes on to Blender ({sorted(drawn)})", not drawn & kit_menus)
        if SHOTS and want:
            screenshot(os.path.join(SHOTS, f"gui_key_editor_menu_{C['ui'].lower()}.png"))
        check(f"{label}: Blender's key context menu stays closed",
              not drawn & {"GRAPH_MT_context_menu", "DOPESHEET_MT_context_menu"})
        tap('ESC')
    return f


def clicked_frame(want):
    def f():
        got = mod("ui.key_editor_menu")._CLICK["frame"]
        check(f"Insert Key takes the clicked frame ({got})", got == want)
    return f


def s_done():
    for cls, f in C["draws"]:
        cls.remove(f)


for _f in (s_setup,
           show('FCURVES'), lambda: None, frame_view, lambda: None,
           press('WINDOW', 15), lambda: None, opened("Graph Editor key area", "ALLSET_MT_rmb_grapheditor"),
           clicked_frame(15), lambda: None,
           press('CHANNELS'), lambda: None, opened("Graph Editor channel list", None), lambda: None,
           show('DOPESHEET'), lambda: None, frame_view, lambda: None,
           press('WINDOW', 15), lambda: None, opened("Dope Sheet key area", "ALLSET_MT_rmb_dopesheet"), lambda: None,
           press('CHANNELS'), lambda: None, opened("Dope Sheet channel list", None), lambda: None,
           s_done):
    step(_f)

run()
