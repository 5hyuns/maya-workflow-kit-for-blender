"""``undo_steps.joins``: a command whose undo step joins the step before it hands the push to its own function; every
other command pushes one step named after it."""

from importlib import import_module

import bpy

import kit

undo_steps = import_module(kit.MODULE + ".undo_steps")
undo_text = import_module(kit.MODULE + ".command_line.undo_text")


def _start():
    bpy.ops.ed.undo_push(message="start")
    undo_text.reset()


def test_outside_a_command_nothing_joins():
    assert undo_steps.joins(lambda label: 1) is False
    _start()
    assert undo_steps.command("Plain", lambda: {'FINISHED'}) == {'FINISHED'}
    assert undo_text._stack == ["Plain"], undo_text._stack


def test_a_joining_command_pushes_through_its_function_once():
    _start()
    calls, told = [], []

    def body():
        assert undo_steps.joins(lambda label: calls.append(label) or 41) is True
        undo_steps.with_step(None, told.append)
        return {'FINISHED'}

    assert undo_steps.command("Outer", lambda: undo_steps.command("Inner", body)) == {'FINISHED'}
    assert calls == ["Outer"], calls                 # the outermost command's name, one push
    assert told == [41], told
    assert undo_text._stack == [], undo_text._stack   # no step of the command's own


def test_the_next_command_pushes_its_own_step_again():
    _start()
    calls = []
    undo_steps.command("Joined", lambda: (undo_steps.joins(calls.append), {'FINISHED'})[1])
    undo_steps.command("Plain", lambda: {'FINISHED'})
    assert calls == ["Joined"] and undo_text._stack == ["Plain"], (calls, undo_text._stack)


def test_a_cancelled_command_pushes_nothing():
    _start()
    calls = []
    undo_steps.command("Cancelled", lambda: (undo_steps.joins(calls.append), {'CANCELLED'})[1])
    assert calls == [] and undo_text._stack == [], (calls, undo_text._stack)
    assert undo_steps.command("Plain", lambda: {'FINISHED'}) == {'FINISHED'}
    assert undo_text._stack == ["Plain"], undo_text._stack
