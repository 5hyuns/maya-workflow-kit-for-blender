"""Issue #735: in a real UI: the Game Exporter window draws its preset row (the tab's preset list, New / Rename /
Load / Save / Delete), the window makes "Model Default" / "Anim Default", the Create Preset dialog adds
"New Model Default" with Enter, and Delete asks first, then deletes with Enter."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, _steps, check, ev, run, step, setup, view3d, win  # noqa: E402

SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")
C = {"drawn": 0, "draw_error": None}


def mw():
    return import_module(MODULE + ".ui.marked_window")


def ge():
    return import_module(MODULE + ".operators.game_exporter")


def exporter():
    return mw().find_window(bpy.context, "GAME_EXPORTER")


def names(kind='MODEL'):
    return [p.name for p in ge().presets_of(bpy.context.scene.allset_game_exporter, kind)]


@step
def s_setup():
    C["x"], C["y"] = setup()
    mod = ge()
    real = mod.draw_presets

    def watched(layout, context):           # the window's draw reaches the preset row without an error
        try:
            real(layout, context)
            C["drawn"] += 1
        except Exception as ex:             # noqa: BLE001 - reported as a check
            C["draw_error"] = repr(ex)
            raise
    mod.draw_presets = watched
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.allset.menu_item(item="File/Game Exporter")


@step
def s_wait():
    if exporter() is None and C.setdefault("waits", 0) < 10:
        C["waits"] += 1
        _steps.insert(0, s_wait)


@step
def s_open():
    w = exporter()
    check("File > Game Exporter opened a kit window", w is not None)
    check(f"the window made the default presets ({names()} / {names('ANIMATION')})",
          names() == ["Model Default"] and names('ANIMATION') == ["Anim Default"])
    if w is not None:
        for a in w.screen.areas:
            a.tag_redraw()


@step
def s_drawn():
    check(f"the preset row is drawn without an error ({C['draw_error']})",
          C["drawn"] > 0 and C["draw_error"] is None)
    w = exporter()
    if w is not None and SHOTS:
        with bpy.context.temp_override(window=w):
            bpy.ops.screen.screenshot(filepath=os.path.join(SHOTS, "gui_issue735_game_exporter_presets.png"))
    area, region = view3d()
    ev('MOUSEMOVE', 'NOTHING', x=C["x"], y=C["y"])
    with bpy.context.temp_override(window=win(), area=area, region=region):
        C["new"] = bpy.ops.allset.game_preset_new('INVOKE_DEFAULT')


@step
def s_new_dialog():
    check(f"New Preset opens the Create Preset dialog ({C['new']})", C["new"] == {'RUNNING_MODAL'})
    if SHOTS:
        with bpy.context.temp_override(window=win()):
            bpy.ops.screen.screenshot(filepath=os.path.join(SHOTS, "gui_issue735_create_preset.png"))
    ev('RET', 'PRESS', x=C["x"], y=C["y"])
    ev('RET', 'RELEASE', x=C["x"], y=C["y"])


@step
def s_new_done():
    s = bpy.context.scene.allset_game_exporter
    check(f"Enter adds \"New Model Default\" and shows it ({names()})",
          names() == ["Model Default", "New Model Default"]
          and ge().active_preset(s, 'MODEL').name == "New Model Default")
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        C["del"] = bpy.ops.allset.game_preset_delete('INVOKE_DEFAULT')


@step
def s_del_dialog():
    check(f"Delete asks first ({C['del']}, {names()})",
          C["del"] == {'RUNNING_MODAL'} and len(names()) == 2)
    ev('RET', 'PRESS', x=C["x"], y=C["y"])
    ev('RET', 'RELEASE', x=C["x"], y=C["y"])


@step
def s_del_done():
    check(f"Enter deletes the preset ({names()})", names() == ["Model Default"])
    w = exporter()
    if w is not None:
        mw().close_later(w)


run()
