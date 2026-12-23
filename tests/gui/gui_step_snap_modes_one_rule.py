"""In a real UI: the Move tool's axis orientation set to Object (Tool Settings field, the options marking menu
item) turns the Move tool's snap relative on through the message bus, and it stays on when World comes back, like
Maya."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, run, step, setup, win  # noqa: E402

C = {}


def ts():
    return bpy.context.scene.tool_settings


def snap():
    return import_module(MODULE + ".operators.snap_align")


def slot():
    return bpy.context.scene.transform_orientation_slots[1]


@step
def s_setup():
    C["x"], C["y"] = setup()
    slot().type = 'GLOBAL'
    with bpy.context.temp_override(window=win()):
        bpy.ops.allset.step_snap('EXEC_DEFAULT', True, kind='TRANSLATE', mode='ABSOLUTE')
    check("World: Move Step Snap Absolute", snap().step_snap_mode(ts(), 'TRANSLATE') == 'ABSOLUTE')
    slot().type = 'LOCAL'                       # the Tool Settings field sets the property


@step
def s_object():
    check(f"Object: Move steps relative ({snap().step_snap_mode(ts(), 'TRANSLATE')})",
          snap().step_snap_mode(ts(), 'TRANSLATE') == 'RELATIVE')
    slot().type = 'GLOBAL'


@step
def s_world_again():
    check(f"World again: the snap relative stayed on ({snap().step_snap_mode(ts(), 'TRANSLATE')})",
          snap().step_snap_mode(ts(), 'TRANSLATE') == 'RELATIVE')
    bpy.context.scene.pop(snap().STEP_PROP, None)
    with bpy.context.temp_override(window=win()):
        bpy.ops.allset.step_snap('EXEC_DEFAULT', True, kind='TRANSLATE', mode='ABSOLUTE')
        menus = import_module(MODULE + ".marking.menus")
        modal = import_module(MODULE + ".marking.modal")
        modal.run_action(bpy.context, menus.OPT_MOVE.radial["NW"][1])       # Move options > Object


@step
def s_marking_object():
    check(f"marking menu Object: Move steps relative ({snap().step_snap_mode(ts(), 'TRANSLATE')})",
          slot().type == 'LOCAL' and snap().step_snap_mode(ts(), 'TRANSLATE') == 'RELATIVE')
    slot().type = 'GLOBAL'


@step
def s_marking_world_again():
    check(f"World again after the marking menu: still relative ({snap().step_snap_mode(ts(), 'TRANSLATE')})",
          snap().step_snap_mode(ts(), 'TRANSLATE') == 'RELATIVE')


run()
