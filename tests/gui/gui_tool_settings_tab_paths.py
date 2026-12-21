"""With Preferences > Tool Settings Tab on, every way of opening the Tool Settings (the Status Line button,
Windows > General Editors > Tool Settings, a tool's option box, a Tool Box double-click) shows the tab of the Maya
dock on the right and opens no window of its own; the Status Line button reads the tab as shown."""
import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, load_maya_layout, run, setup, step, view3d, win  # noqa: E402

C = {}


def mod(name):
    return import_module(MODULE + '.' + name)


def main_context():
    area, region = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=region)


def wait(n=5):
    for _i in range(n):
        step(lambda: None)


def tab_shown():
    return mod('ui.maya_dock').kind_visible(bpy.context.window_manager, 'TOOL_SETTINGS')


def own_area():
    return mod('ui.tool_dock').find_any(bpy.context.window_manager)[1]


@step
def s_setup():
    setup()
    load_maya_layout()
    mod('preferences').get().tool_settings_tab = True


wait()


@step
def s_layout():
    main = mod('ui.maya_dock').main_window(bpy.context.window_manager)
    check("the Maya layout has the dock on the right", main is not None
          and mod('ui.maya_dock').find_stack(main.screen) is not None)
    C["windows"] = len(bpy.context.window_manager.windows)
    bpy.context.window_manager.allset_dock = 'CHANNEL_BOX'


def opens(label, run_it):
    @step
    def s_run():
        with main_context():
            run_it()

    wait()

    @step
    def s_check():
        wm = bpy.context.window_manager
        check(f"{label}: the Tool Settings tab shows", tab_shown())
        check(f"{label}: no window or dock of its own ({len(wm.windows)} windows)",
              own_area() is None and len(wm.windows) == C["windows"])
        check(f"{label}: the Status Line button reads it as shown", mod('ui.tool_dock').shown_anywhere(wm))
        wm.allset_dock = 'CHANNEL_BOX'


opens("Status Line / Windows menu (show)", lambda: bpy.ops.allset.editor_toggle(editor='TOOL_SETTINGS', show=True))
opens("Tool Box double-click", lambda: mod('ui.tool_dock').show(bpy.context))
opens("a tool's option box", lambda: mod('marking.modal').run_action(
    bpy.context, ("item", "Mesh Tools/Create Polygon"), option=True))


@step
def s_done():
    mod('preferences').get().tool_settings_tab = False


run()
