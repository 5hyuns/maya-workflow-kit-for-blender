# SPDX-License-Identifier: GPL-3.0-or-later
"""One undo step per Maya command, and no Blender redo panel (#88 #92 #86).

A Python ``bpy.ops`` call without ``undo=True`` raises Blender's undo depth (wm_event_system.cc WM_operator_call_py),
so every operator a menu / shelf / marking-menu item runs pushes no undo step and is not registered. ``command``
pushes one step named after the Maya item once the outermost command finished; ``ed.undo_push`` ignores the depth
(ed_undo.cc ED_undo_push) and does nothing in background unless a script made an undo stack.

Blender opens Adjust Last Operation for the last registered REGISTER + UNDO operator that has a visible property or a
draw method (interface_region_hud.cc last_redo_poll, WM_operator_ui_poll). Maya has no such panel: ``no_redo_panel``
hides a class's properties (keymap items and Repeat Last still set them) for commands that stay registered.
"""

from contextlib import contextmanager

import bpy

_depth = [0]
_pushed = [False]          # the command's operator already pushed its own step (option box "redo" runs)
_waiting = []              # functions that want the serial number of the running command's step (``with_step``)
_joined = [None]           # the running command's step joins the step before it: what pushes it (``joins``)


def push(label):
    """Push an undo step named ``label``; returns its serial number in the kit's undo order (or None)."""
    try:
        bpy.ops.ed.undo_push(message=label or "Maya Command")
    except RuntimeError:          # no window manager context (a timer in a closing window)
        return None
    from .command_line import undo_text       # Maya's "Undo: <command>" after Ctrl+Z names this step
    return undo_text.pushed(label or "Maya Command")


def with_step(op, fn):
    """Call ``fn(serial number)`` with the undo step the kit operator ``op`` ends in: its own, or the one the Maya
    command that runs it pushes when it finished."""
    if _depth[0]:
        _waiting.append(fn)
        return
    from .command_line import undo_text
    sid = undo_text.operator_step(op)
    if sid is not None:
        fn(sid)


def joins(push_step):
    """The running command's undo step joins the step before it where that is of the same kind (time steps that
    follow each other are one undo entry, like Maya): when the command finished, ``push_step(label)`` pushes its step
    in place of ``push`` and returns the step's serial number. False outside a command."""
    if not _depth[0]:
        return False
    _joined[0] = push_step
    return True


def mark_pushed():
    """The operator was called with undo=True: it made its own step (and is registered for Adjust Last Operation)."""
    _pushed[0] = True


@contextmanager
def nested():
    """Run commands inside an operator that pushes its own undo step: no extra step from ``command``."""
    _depth[0] += 1
    try:
        yield
    finally:
        _depth[0] -= 1


def command(label, fn):
    """Run ``fn`` (a Maya command) and make it one undo step when it finished."""
    outer = _depth[0] == 0
    if outer:
        _pushed[0] = False
        _joined[0] = None
        _waiting.clear()
    _depth[0] += 1
    try:
        res = fn()
    finally:
        _depth[0] -= 1
    if outer and not _pushed[0] and isinstance(res, set) and 'FINISHED' in res:
        _follow_lead()
        sid = (_joined[0] or push)(label)
        for told in _waiting if sid is not None else ():
            told(sid)
    if outer:
        _waiting.clear()
        _joined[0] = None
    return res


def _follow_lead():
    """A command that picked objects (Select All, the Select menu ...): the last pick is the lead, in this step."""
    try:
        from .operators import pick_order
        pick_order.follow(bpy.context)
    except (ImportError, ReferenceError, RuntimeError, AttributeError):
        pass


def depth():
    return _depth[0]


def _hidden(deferred):
    fn = getattr(deferred, "function", None)
    kw = getattr(deferred, "keywords", None)
    if fn is None or kw is None:
        return deferred
    kw = dict(kw)
    kw["options"] = set(kw.get("options", set())) | {'HIDDEN'}
    return fn(**kw)


def no_redo_panel(cls):
    """Class decorator: every property hidden (inherited ones too), so Blender's redo panel has nothing to show; the
    class keeps REGISTER, so Repeat Last (Maya G) still repeats it with the same values."""
    from . import compat
    merged = {}
    for base in reversed(cls.__mro__):
        if base is object:
            continue
        merged.update(compat.own_annotations(base))
    cls.__annotations__ = {k: _hidden(v) for k, v in merged.items()}
    return cls
