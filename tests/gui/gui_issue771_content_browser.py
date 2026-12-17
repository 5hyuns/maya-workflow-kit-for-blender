"""#771: Windows > Content Browser (shelf Base Meshes) opened at its remembered place leaves the main layout as it
was: the pieces split off to carve the place are joined back."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, run, step, setup, win, load_maya_layout  # noqa: E402

GUI_GEOMETRY = "0 0 1920 1017"
C = {}
TOL = 4


def mod(name):
    return import_module(f"{MODULE}.{name}")


def layout():
    return sorted((a.type, a.x, a.y, a.width, a.height) for a in win().screen.areas)


def close_others():
    for w in list(bpy.context.window_manager.windows):
        if w != win():
            with bpy.context.temp_override(window=w):
                bpy.ops.wm.window_close()


def new_window():
    return next((w for w in bpy.context.window_manager.windows if w not in C["before"]), None)


@step
def s_setup():
    setup()
    load_maya_layout()


for _i in range(8):
    step(lambda: None)


for ui_type in ('ASSETS', 'FCURVES', 'ASSETS'):
    @step
    def s_open(ui_type=ui_type):
        main = win()
        C["layout"] = layout()
        area = max(main.screen.areas, key=lambda a: a.width * a.height)
        # inside the viewport with a margin left, right and top (bottom flush), as in the report
        mod("ui.window_places").remember(f"editor:{ui_type}", (main.x + area.x + 200, main.y + area.y,
                                                                 area.width - 400, area.height - 150))
        C["before"] = set(bpy.context.window_manager.windows[:])
        with bpy.context.temp_override(window=main, area=area):
            bpy.ops.allset.open_editor(ui_type=ui_type)

    for _i in range(8):
        step(lambda: None)

    @step
    def s_check(ui_type=ui_type):
        w = new_window()
        check(f"{ui_type} window opened", w is not None)
        after = layout()
        print("ISSUE771", ui_type, "before", C["layout"], flush=True)
        print("ISSUE771", ui_type, "after ", after, flush=True)
        check(f"{ui_type}: main layout as before ({len(after)} areas, was {len(C['layout'])})",
              after == C["layout"])
        close_others()

    for _i in range(3):
        step(lambda: None)


run()
