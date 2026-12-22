"""A Channel Box torn off into a floating window and closed opens floating again, at that window's place, when it is
asked for (Windows > General Editors > Channel Box / Layer Editor), like Maya; docked again (Dock), it opens docked."""
import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, load_maya_layout, run, setup, step, win  # noqa: E402

C = {}


def mod(name):
    return import_module(MODULE + '.' + name)


def dock():
    return mod('ui.maya_dock')


def floating():
    wm = bpy.context.window_manager
    return [w for w in wm.windows if dock().is_floating(w, wm)]


def wait(n=8):
    for _i in range(n):
        step(lambda: None)


@step
def s_setup():
    setup()
    load_maya_layout()


wait(3)


@step
def s_tear():
    wm = bpy.context.window_manager
    wm.allset_dock = 'CHANNEL_BOX'
    stack = dock().find_stack(win().screen)
    with bpy.context.temp_override(window=win(), area=stack):
        dock().tear_off(bpy.context, stack)


wait()


@step
def s_close():
    fl = floating()
    check("the Channel Box floats", len(fl) == 1 and dock().role(fl[0].screen.areas[0]) == 'CHANNEL_BOX')
    if fl:
        C["rect"] = (fl[0].x, fl[0].y, fl[0].width, fl[0].height)
        with bpy.context.temp_override(window=fl[0]):
            bpy.ops.wm.window_close()


wait()


@step
def s_show_again():
    check("closed", not floating())
    places = mod('ui.window_places')
    C["kept"] = places.place(mod('ui.maya_dock_windows').place_name('CHANNEL_BOX'))
    with bpy.context.temp_override(window=win()):
        bpy.ops.allset.panel_show(panel='CHANNEL_BOX')


wait(12)


@step
def s_floating_again():
    fl = floating()
    check(f"asked for again, it opens floating ({len(fl)})",
          len(fl) == 1 and dock().role(fl[0].screen.areas[0]) == 'CHANNEL_BOX')
    check(f"its last place was kept ({C.get('kept')} for {C.get('rect')})", C.get("kept") is not None)
    if fl:
        got = (fl[0].width, fl[0].height)
        want = tuple(C["rect"][2:]) if "rect" in C else None
        check(f"at that size ({got} vs {want})", want is not None and all(abs(a - b) <= 12 for a, b in zip(got, want)))
        with bpy.context.temp_override(window=fl[0]):
            dock().dock(bpy.context, fl[0])


wait()


@step
def s_docked():
    check("Dock puts it back", not floating())
    with bpy.context.temp_override(window=win()):
        bpy.ops.allset.panel_show(panel='CHANNEL_BOX')


wait()


@step
def s_docked_again():
    wm = bpy.context.window_manager
    check(f"docked, asked for again, it shows docked ({len(floating())} floating, tab {dock().current_tab(wm)})",
          not floating() and dock().current_tab(wm) == 'CHANNEL_BOX')


run()
