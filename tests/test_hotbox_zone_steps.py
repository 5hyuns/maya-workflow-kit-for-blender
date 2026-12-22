"""Hotbox zone items, like Maya: a layout or UI element change makes no undo step but G repeats it; a selection mask
is one undo step that G does not repeat (marking.modal.run_action)."""
from importlib import import_module

import bpy

import kit

undo_steps = import_module(kit.MODULE + ".undo_steps")
modal = import_module(kit.MODULE + ".marking.modal")
menus = import_module(kit.MODULE + ".marking.menus")
repeat_maya = import_module(kit.MODULE + ".operators.repeat_maya")


def _run(zone, direction):
    name, action = menus.HOTBOX_ZONES[zone].radial[direction]
    pushed = []
    saved = undo_steps.push
    undo_steps.push = lambda label: pushed.append(label)
    n = len(repeat_maya.HISTORY)
    try:
        res = modal.run_action(bpy.context, action, label=name)
    finally:
        undo_steps.push = saved
    assert 'FINISHED' in res, (name, res)
    return pushed, len(repeat_maya.HISTORY) > n


def test_a_layout_or_ui_element_is_no_undo_step_but_g_repeats_it():
    for zone, direction in (("N", "N"), ("E", "N")):      # Single Perspective, Help Line
        pushed, repeated = _run(zone, direction)
        assert pushed == [] and repeated, (zone, direction, pushed, repeated)


def test_a_selection_mask_is_an_undo_step_that_g_does_not_repeat():
    pushed, repeated = _run("W", "SW")                    # Polygons Mask
    assert pushed == ["Polygons Mask"] and not repeated, (pushed, repeated)
