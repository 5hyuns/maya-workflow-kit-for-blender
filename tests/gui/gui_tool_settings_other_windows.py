"""Another kit editor window (Hotkey Editor, Maya Preferences) is not the Tool Settings: with them open and the Tool
Settings closed, the Status Line Tool Settings button opens the Tool Settings and leaves those windows open."""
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


def wait(n=6):
    for _i in range(n):
        step(lambda: None)


def kinds():
    mw = mod('ui.marked_window')
    return {mw.kind_of(a) for w in bpy.context.window_manager.windows for a in w.screen.areas} - {None}


@step
def s_setup():
    setup()
    mod('preferences').get().tool_settings_tab = False
    with main_context():
        bpy.ops.allset.hotkey_editor()


wait()


@step
def s_open_prefs():
    with main_context():
        bpy.ops.allset.maya_preferences()


wait()


@step
def s_check():
    td = mod('ui.tool_dock')
    C["before"] = kinds()
    check(f"the Hotkey Editor and Preferences are open ({sorted(C['before'])})",
          {"HOTKEY_EDITOR", "PREFERENCES"} <= C["before"])
    check("neither counts as the Tool Settings", td.find_any(bpy.context.window_manager) == (None, None))
    with main_context():
        C["shown"] = td.toggle(bpy.context)


wait()


@step
def s_after():
    td = mod('ui.tool_dock')
    check(f"the Status Line button opens the Tool Settings ({C['shown']})",
          bool(C["shown"]) and td.find_any(bpy.context.window_manager)[1] is not None)
    check(f"the other windows stay open ({sorted(kinds())})", C["before"] <= kinds())


run()
