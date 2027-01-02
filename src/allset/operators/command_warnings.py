# SPDX-License-Identifier: GPL-3.0-or-later
"""The warnings and Errors of a Maya command show in the Help Line whichever entry ran it.

Blender shows an operator's report (the status bar banner and the Script Editor's history) only when a key or a click
runs the operator itself. A command run by another operator (a menu item, a marking menu, hotbox or shelf entry, G)
is called from Python: its warnings only reach Python's standard output, one ``Warning: <text>`` write per report,
made in the name of the function that called the operator. ``heard`` listens to those writes while a command runs and
shows its warnings the way Blender shows them for a key.

The command's own warnings are those of the operators the kit's run code calls (``RUNNERS``). A warning of an operator
that the command calls for its own work stays where it is, as when a key runs the command.

An Error is raised by Blender in the caller, and ``maya_errors.report_nested`` reports it on. When Blender itself runs
the operator that reports it, Blender would open a "Report: Error" box at the pointer, which takes the next keys and
clicks. ``set_reports`` keeps the hands going, with a red line only: it gives the kit's operators a ``report``
whose Errors show like the warnings, without the box. Called from Python the operator still raises its Error.
"""

import sys
from contextlib import contextmanager

import bpy

from .. import live_refs

# The modules whose operator calls run a command for an entry: the run itself, the menu item's mode rules, the saved
# option values, the option box, a panel menu row, a hotkey of a command without a menu item, a hotkey over the
# Hypergraph, the option box row, a global hotkey outside the 3D View. A prefix takes in the modules that start with it.
RUNNERS = ("marking.modal", "marking.rmb_items", "ui.menu_item_ops", "ui.shelf", "operators.option_windows",
           "operators.op_option_windows", "ui.option_editor", "ui.panel_menus", "ui.hotkey_editor", "ui.hypergraph",
           "ui.menu_option_box", "operators.global_key")
_PACKAGE = __package__.rsplit(".", 1)[0] + "."
_listening = []             # the texts heard by the outermost ``heard``
_timers = []                # the timers of the running ``ALLSET_OT_command_warnings``
_waiting = []               # (kind, text) of the reports that the running operator shows on its next event, in order


class _Out:
    """Python's standard output while a command runs: passes everything on and notes the command's warnings."""

    def __init__(self, out, texts):
        self._out, self._texts = out, texts
        self._head = bpy.app.translations.pgettext_rpt("Warning") + ": "     # Blender translates it

    def write(self, text):
        if text.startswith(self._head) and _runner(sys._getframe(1)):
            line = text[len(self._head):].rstrip("\n")
            if line and line not in self._texts:
                self._texts.append(line)
        return self._out.write(text) if self._out is not None else len(text)

    def flush(self):
        if self._out is not None:
            self._out.flush()

    def __getattr__(self, name):
        return getattr(self._out, name)


def _runner(frame):
    """Does the function that called the operator belong to the kit's run code?"""
    while frame is not None and frame.f_globals.get("__name__") == "bpy.ops":      # Blender's own call wrapper
        frame = frame.f_back
    name = frame.f_globals.get("__name__", "") if frame is not None else ""
    return name.startswith(_PACKAGE) and name[len(_PACKAGE):].startswith(RUNNERS)


@contextmanager
def heard():
    """Run a command inside: when the outermost one ends, its warnings are shown."""
    if _listening:
        yield
        return
    texts = []
    _listening.append(texts)
    before = sys.stdout
    out = sys.stdout = _Out(before, texts)
    try:
        yield
    finally:
        if sys.stdout is out:
            sys.stdout = before
        _listening.clear()
        if texts:
            show(texts)


def show(texts, kind='WARNING'):
    """Report ``texts`` (``kind``: WARNING or an ERROR kind) in the Help Line and the Script Editor's history. A report
    shows only from an operator that Blender itself runs, so a small modal operator makes it on the next event; what
    comes while one waits is added to it, so the reports keep their order. False when it could not be started."""
    wm = bpy.context.window_manager
    if bpy.app.background or not wm.windows:
        return False
    started = _is_waiting()
    if not started:
        _waiting.clear()            # left by one that never got its event (its window was closed)
    _waiting.extend((kind, text) for text in texts)
    if started:
        return True
    window = bpy.context.window or wm.windows[0]
    try:
        with bpy.context.temp_override(window=window):
            bpy.ops.allset.command_warnings('INVOKE_DEFAULT')
    except (RuntimeError, AttributeError) as ex:      # AttributeError: the command switched Maya mode off
        print(f"Command warnings: {ex}")
        _waiting.clear()
        return False
    return True


def _is_waiting():
    """Are there reports that a running ``ALLSET_OT_command_warnings`` still has to show?"""
    return bool(_waiting) and any(op.bl_idname == "ALLSET_OT_command_warnings"
                                  for window in bpy.context.window_manager.windows
                                  for op in live_refs.running_modals(window))


def _run_by_blender(op):
    """Did Blender itself (a key, a click, a modal event) start ``op``'s running method, not a Python call? Then that
    method is the outermost Python frame."""
    frame = sys._getframe(1)
    while frame.f_back is not None:
        frame = frame.f_back
    first = next(iter(frame.f_locals.values()), None)
    if isinstance(first, tuple) and first:          # a wrapper that takes ``*args``
        first = first[0]
    return first is op or isinstance(first, bpy.types.Operator) and first.as_pointer() == op.as_pointer()


_attribute = bpy.types.Operator.__getattribute__


def _with_report(op, name):
    """``__getattribute__`` of the kit's operators (Blender finds its own ``report`` before one of the class): the
    ``report`` of an operator that Blender runs shows an Error without the box, and what it reports after the Error
    behind it."""
    value = _attribute(op, name)
    if name != "report" or bpy.app.background or not _run_by_blender(op):
        return value

    def report(type, message):
        kind = next(iter(type))
        if not ((kind.startswith("ERROR") or _is_waiting()) and show([message], kind)):
            value(type, message)
    return report


def set_reports(prefixes):
    """Give the operators defined in the modules under ``prefixes`` the ``report`` above."""
    from .. import safe_reg
    for cls in safe_reg.own_operators(prefixes):
        if cls is not ALLSET_OT_command_warnings:
            cls.__getattribute__ = _with_report


def clear_reports(prefixes):
    from .. import safe_reg
    for cls in safe_reg.own_operators(prefixes):
        if cls.__dict__.get("__getattribute__") is _with_report:
            del cls.__getattribute__


class ALLSET_OT_command_warnings(bpy.types.Operator):
    """Show the warnings of the command that just ran"""
    bl_idname = "allset.command_warnings"
    bl_label = "Command Warnings"
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        self._told = False
        self._timer = context.window_manager.event_timer_add(0.01, window=context.window)     # an event comes soon
        _timers.append(self._timer)
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if self._told:
            self.cancel(context)
            return {'CANCELLED', 'PASS_THROUGH'}
        self._told = True
        for kind, text in _waiting:
            self.report({kind}, text)
        _waiting.clear()
        return {'PASS_THROUGH'}          # still running: Blender opens its Error box only for an operator that ends

    def cancel(self, context):
        if self._timer in _timers:
            _timers.remove(self._timer)
            context.window_manager.event_timer_remove(self._timer)
        self._timer = None


def unregister():
    """Maya mode goes off while a report waits: Blender drops the operator without its ``cancel``."""
    _waiting.clear()
    while _timers:
        bpy.context.window_manager.event_timer_remove(_timers.pop())


classes = (ALLSET_OT_command_warnings,)
