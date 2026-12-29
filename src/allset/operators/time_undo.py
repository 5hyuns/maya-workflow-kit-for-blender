# SPDX-License-Identifier: GPL-3.0-or-later
"""The undo entry of a time move: Next / Previous Frame, Next / Previous Key, Play Range Start / End, a click or a
drag in the Time Slider, a frame typed in its current time field, ``currentTime`` in a script, Next / Previous
Bookmark.

Like Maya, time moves that follow each other are one undo entry, however many there are and whichever entry made each
one (a key, a menu item, a Time Slider button, a marking menu or shelf entry, the mouse in the Time Slider, its
current time field, a script):
one Undo goes back to the time before the run, Redo to where the run ended, an edit or a pick in between ends the
run, and the entry keeps the name of the run's first command. A bookmark step is the exception, like Maya: it joins a
run that is there, but does not start one. On its own every press is an undo entry, and a frame step after it starts
a new run.

While playback runs, the moves and the Stop are one run, like Maya. The first move decides where its Undo goes: a
key's run goes back to the time at the press, the run of a click or a drag in the Time Slider to the time the playback
started from (``mouse_moved``). A run that was open when the playback started takes them all in.

Blender has the rule for UNDO_GROUPED operators: a new step takes the place of the newest step when that has the
operator's group name. A key or a button runs the time operator itself, and Blender pushes its grouped step when it
returns. A menu, marking menu, hotbox or shelf item runs it inside a Maya command (``undo_steps.command``), which
pushes one step per run: every time operator calls ``stepped``, which hands that push to ``_push``. ``_push`` runs the
group's step operator, so Blender pushes the same grouped step as for a key; an operator without an undo step of its
own (a bookmark step, the Time Slider's mouse) and a script's ``currentTime`` are pushed the same way. The kit's list
of step names follows in ``command_line.undo_text`` (a step of a group joins the newest entry of that group).

A script that calls a menu item is inside its own operator call, where Blender pushes no operator step: the command
then pushes a step of its own, one per call. A script run by an operator that makes an undo step (the Script Editor)
leaves that operator's step; its Undo goes back to the time before the script. A command typed in the Command Line
joins a run when it is one ``currentTime`` call and nothing else.

The time itself: like Maya, an Undo of anything else leaves the current time where it is (``ui.time_slider`` puts it
back after Blender's undo), so the run has to say where its Undo goes. Every run has a number, kept with the time it
started from in ``Scene.allset_time_run`` / ``allset_time_run_from``: each undo step carries the values of its
moment, so an Undo or Redo that changes the number went over a run (``time_after``).
"""

import ast
from contextlib import contextmanager

import bpy

from .. import undo_steps

FRAMES = "Frame Change"       # the undo group of a run; Blender's own frame jumps are in it too
# the entry of a time move without a menu item (the Time Slider's mouse and current time field, a script)
SCRIPT_NAME = "currentTime"


# It does nothing, and Blender pushes its grouped step when it returns. Never drawn.
class ALLSET_OT_time_undo_step(bpy.types.Operator):
    bl_idname = "allset.time_undo_step"
    bl_label = "Next / Previous Frame"
    bl_options = {'REGISTER', 'UNDO_GROUPED', 'INTERNAL'}     # REGISTER: ``_push`` sees that Blender took the step
    bl_undo_group = FRAMES

    def execute(self, context):
        return {'FINISHED'}


_run = [0]                    # the newest run number given out
_script = {"depth": 0, "moved": None, "run": None}


def run_of(scene):
    """(number of the newest run of time moves in the scene's state, the time that run started from)."""
    try:
        return int(scene.allset_time_run), float(scene.allset_time_run_from)
    except (AttributeError, ReferenceError, TypeError, ValueError):
        return 0, 0.0


def _start_run(scene, before):
    _run[0] = max(_run[0], run_of(scene)[0]) + 1
    scene.allset_time_run = _run[0]
    scene.allset_time_run_from = before


def _joins():
    """Does a time move join the newest undo entry (a run)?"""
    from ..command_line import undo_text
    return undo_text.active_group() == FRAMES


def time_after(scene, run, undo):
    """The time an Undo (``undo``) or Redo that started in the run ``run`` (``run_of`` before it) went to, or None
    when it went over no run of time moves (the time then stays where it was). An Undo that took a run back: the time
    the run started from. A Redo that brought one back: the time Blender restored, where the run ended."""
    if run_of(scene)[0] == run[0]:
        return None
    return run[1] if undo else scene.frame_float


def _newest():
    """(pointer, class name) of the newest operator Blender registered."""
    try:
        ops = bpy.context.window_manager.operators
        n = len(ops)
        return (ops[n - 1].as_pointer(), ops[n - 1].bl_idname) if n else (0, "")
    except (AttributeError, ReferenceError, IndexError):
        return (0, "")


def _grouped_push():
    """Have Blender push a step of the run's group; False where it pushes no operator step (inside the call of
    another operator, as for a script)."""
    before = _newest()
    try:
        bpy.ops.allset.time_undo_step('EXEC_DEFAULT', True)
    except RuntimeError:
        return False
    after = _newest()
    return after != before and after[1] == ALLSET_OT_time_undo_step.__name__


def _push(label, scene, start, starts=True, own_step=True):
    """Push the step of a time move from ``start``, named ``label`` where it starts an entry. ``starts`` False (a
    bookmark step): outside a run it is an entry of its own. ``own_step`` False (a script's command): where Blender
    takes no grouped step, the step of the operator that runs the script is the entry. Returns the step's serial
    number in the kit's undo order, or None."""
    from ..command_line import undo_text
    joined = _joins()
    if not joined and not starts:
        _start_run(scene, start)
        return undo_steps.push(label)
    if not own_step and _script["run"] == (run_of(scene)[0], undo_text.active_step()):
        return None               # a later command of a script whose operator's step is the entry
    if not joined:
        _start_run(scene, start)
    if _grouped_push():
        _script["run"] = None
        return undo_text.pushed(label, group=FRAMES)
    if joined:
        _start_run(scene, start)
    if not own_step:
        _script["run"] = (run_of(scene)[0], undo_text.active_step())
        return None
    return undo_steps.push(label)             # run by a script, inside its operator call: the command's own step


def _name(op, context):
    """The entry's name for ``op``: its menu item's, like every key (``after_steps``)."""
    from .. import after_steps
    try:
        path = after_steps.item_of(op, getattr(getattr(context, "area", None), "type", None))
    except (AttributeError, ReferenceError, RuntimeError, TypeError):
        path = None
    return after_steps.label_of(path) if path else op.bl_label


def stepped(op, scene, start, starts=True, name=None):
    """The time operator ``op`` moved ``scene``'s current time from ``start``. Inside a Maya command, that command's
    step is the entry; run by a key, a button or the mouse, the operator's own grouped step is (``after_steps`` names
    it), or the step pushed here when the operator makes none. A script's call of the operator leaves no step.
    ``starts`` False: a bookmark step. ``name``: the entry's name where the operator has no menu item."""
    if undo_steps.joins(lambda label: _push(label, scene, start, starts)):
        return
    from .. import after_steps
    if not after_steps.invoked(op):
        return
    if 'UNDO_GROUPED' in op.bl_options:
        if not _joins():
            _start_run(scene, start)
        return
    _push(name or _name(op, bpy.context), scene, start, starts)


# --- the mouse in the Time Slider, and the playback it may run in ---------------------------------------------------

_playback = {"from": None}    # (scene name, the time the running playback started from)


def playback_started(scene, start):
    """The kit's Play started a playback of ``scene`` from the time ``start``."""
    _playback["from"] = (scene.name, start)


def playback_ended():
    """The playback stopped, however it did."""
    _playback["from"] = None


def _playing():
    try:
        return any(w.screen is not None and w.screen.is_animation_playing
                   for w in bpy.context.window_manager.windows)
    except (AttributeError, ReferenceError):
        return False


def playback_from(scene):
    """The time the playback that runs now started ``scene`` from, None when none runs (or it is another scene's)."""
    start = _playback["from"]
    if start is None or start[0] != scene.name or not _playing():
        return None
    return start[1]


def mouse_moved(op, scene, start):
    """The mouse in the Time Slider (the operator ``op``) moved ``scene``'s current time from ``start``: a click
    or a drag. No entry when the time is where it was. Like Maya, the run that it starts while playback runs goes
    back to the time the playback started from, not to the time at the press (one that joins a run leaves the run's
    start as it is)."""
    if abs(scene.frame_float - start) <= 1e-6:
        return
    played = playback_from(scene)
    stepped(op, scene, start if played is None else played, name=SCRIPT_NAME)


def field_moved(scene, start):
    """The Time Slider's current time field moved ``scene``'s current time from ``start`` (a frame typed in it, a
    drag on it). Like Maya, it is an entry like the mouse's in the Time Slider: it starts a run named
    ``currentTime`` or joins the run that is there. No entry when the time is where it was."""
    if abs(scene.frame_float - start) <= 1e-6:
        return
    _push(SCRIPT_NAME, scene, start)


# --- script commands ---------------------------------------------------------------------------------------------

@contextmanager
def script():
    """Time moves by script commands inside push nothing: the caller pushes once with ``push_script``. Yields the
    list that gets (scene, start) of the first move."""
    moves = []
    was = _script["moved"]
    _script["depth"] += 1
    _script["moved"] = moves
    try:
        yield moves
    finally:
        _script["depth"] -= 1
        _script["moved"] = was


def script_moved(scene, start):
    """A script command (``currentTime``) moved the time from ``start``."""
    if undo_steps.depth():
        return                    # inside a Maya command: that command's step, as it is
    if _script["depth"]:
        if not _script["moved"]:
            _script["moved"].append((scene, start))
        return
    _push(SCRIPT_NAME, scene, start, own_step=False)


def is_time_command(code):
    """Is ``code`` one ``currentTime`` call and nothing else (a typed command that only moves the time)?"""
    try:
        body = ast.parse(code.strip()).body
    except (SyntaxError, ValueError):
        return False
    if len(body) != 1 or not isinstance(body[0], ast.Expr) or not isinstance(body[0].value, ast.Call):
        return False
    fn = body[0].value.func
    return getattr(fn, "attr", getattr(fn, "id", "")) == SCRIPT_NAME


def push_script(moves, label):
    """Push the step of the typed command ``label`` that only moved the time (``moves`` of ``script``). False when
    it is another command or moved no time: the caller pushes the command's plain step."""
    if not moves or not is_time_command(label):
        return False
    scene, start = moves[0]
    _push(label, scene, start)
    return True


classes = (ALLSET_OT_time_undo_step,)


def register_props():
    bpy.types.Scene.allset_time_run = bpy.props.IntProperty(options={'HIDDEN'})
    bpy.types.Scene.allset_time_run_from = bpy.props.FloatProperty(options={'HIDDEN'})


def unregister_props():
    del bpy.types.Scene.allset_time_run_from
    del bpy.types.Scene.allset_time_run
