"""Windows > Playblast in a real view: the picture is the view's size times Scale (0.5), like Maya's Display Size
From Window, whatever the scene's render resolution; the render settings come back afterwards. The panel Show menu's
Viewport submenu opens (screenshot with ``--shots``)."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, run, screenshot, setup, step, tap, view3d, win  # noqa: E402

SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")
C = {}


def mod(name):
    return import_module(MODULE + name)


@step
def s_setup():
    setup()
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1920, 1080, 100
    sc.frame_start, sc.frame_end = 1, 1
    pb = mod(".operators.playblast")
    C["folder"] = pb.output_dir()
    C["before"] = set(os.listdir(C["folder"])) if os.path.isdir(C["folder"]) else set()


@step
def s_playblast():
    area, region = view3d()
    C["view"] = (region.width, region.height)
    with bpy.context.temp_override(window=win(), area=area, region=region):
        C["res"] = bpy.ops.allset.playblast('EXEC_DEFAULT', format='IMAGE', view=False, scale=0.5)


@step
def s_check():
    sc = bpy.context.scene
    pb = mod(".operators.playblast")
    files = sorted(f for f in os.listdir(C["folder"]) if f.lower().endswith(".jpg") and f not in C["before"]) \
        if os.path.isdir(C["folder"]) else []
    size = None
    if files:
        img = bpy.data.images.load(os.path.join(C["folder"], files[0]))
        size = tuple(img.size)
        bpy.data.images.remove(img)
    want = pb.window_size(C["view"][0], C["view"][1], 0.5)
    check(f"Playblast ({C['res']}): the picture is the view {C['view']} x 0.5 = {want} (got {size}, {files})",
          C["res"] == {'FINISHED'} and size == want)
    check(f"... the render resolution is back ({sc.render.resolution_x} x {sc.render.resolution_y}, "
          f"{sc.render.resolution_percentage} %)",
          (sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage) == (1920, 1080, 100))



@step
def s_show_viewport_menu():
    area, region = view3d()
    ev('MOUSEMOVE', 'NOTHING', x=region.x + region.width // 3, y=region.y + region.height - 40)
    with bpy.context.temp_override(window=win(), screen=win().screen, area=area, region=region):
        C["menu"] = bpy.ops.wm.call_menu(name="ALLSET_MT_panel_show_viewport")


@step
def s_show_viewport_shot():
    if SHOTS:
        screenshot(os.path.join(SHOTS, "gui_display_scene_show_viewport.png"))
    tap('ESC')
    check(f"panel Show > Viewport menu opened ({C['menu']})", C["menu"] & {'FINISHED', 'INTERFACE'})


run()
