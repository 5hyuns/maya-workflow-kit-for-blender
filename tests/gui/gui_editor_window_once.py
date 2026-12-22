"""Asking for an editor whose window is open keeps that one window, like Maya: Windows > Graph Editor, Render
Settings, the Script Editor and Windows > Outliner asked for twice give one window each. Render Setup and Rendering
Flags (both Properties windows) are separate windows with their own names."""
import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, run, setup, step, view3d, win  # noqa: E402

C = {}


def mod(name):
    return import_module(MODULE + '.' + name)


def main_context():
    area, region = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=region)


def wait(n=8):
    for _i in range(n):
        step(lambda: None)


def count(pred):
    return sum(1 for w in bpy.context.window_manager.windows if pred(w))


def editor(ui_type):
    return lambda w: w != win() and any(a.ui_type == ui_type for a in w.screen.areas)


def twice(label, run_it, pred):
    @step
    def s_first():
        with main_context():
            run_it()

    wait()

    @step
    def s_second():
        C[label] = count(pred)
        with main_context():
            run_it()

    wait()

    @step
    def s_check():
        # the factory layout's Outliner is docked: asking for it opens no window at all
        want = 0 if label == "Outliner" else 1
        check(f"{label}: {want} window(s) after asking twice ({C[label]} then {count(pred)})",
              C[label] == want and count(pred) == want)


@step
def s_setup():
    setup()


wait(3)
twice("Graph Editor", lambda: bpy.ops.allset.open_editor(ui_type='FCURVES'), editor('FCURVES'))
twice("Render Settings", lambda: bpy.ops.allset.render_settings(),
      lambda w: w != win() and mod('ui.window_places').kind_of(w) == "render_settings")
twice("Script Editor", lambda: bpy.ops.allset.script_editor(), editor('TEXT_EDITOR'))
twice("Outliner", lambda: bpy.ops.allset.panel_show(panel='OUTLINER'),
      lambda w: w != win() and len(w.screen.areas) == 1 and w.screen.areas[0].type == 'OUTLINER')


@step
def s_names():
    op = bpy.types.ALLSET_OT_open_editor
    names = {op.window_name(type("P", (), {"ui_type": 'PROPERTIES', "tab": tab, "search": search,
                                           "display_mode": "", "light": False})())
             for tab, search in (('RENDER', ""), ('OBJECT', "Visibility"))}
    check(f"Render Setup and Rendering Flags have their own window names ({sorted(names)})", len(names) == 2)


run()
