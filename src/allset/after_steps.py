# SPDX-License-Identifier: GPL-3.0-or-later
"""What a finished Maya command leaves behind, the same from every entry: the name of its undo step (Maya's
"Undo: <command>"), the record G / Edit > Repeat / Recent Commands repeats, and its line for Echo All Commands.

A menu, shelf, marking menu or hotbox item runs through ``marking.modal.run_action``, which names the step after the
menu item and calls ``finished``. A key (or a button) runs the command's operator itself: ``route`` wraps the kit
operators that a menu item runs, so a run from outside a Maya command (undo depth 0, invoked) that finishes is
matched to its menu item (``item_of``) and leaves the item's after-steps: Blender's own undo step of the operator is
named after the item, and ``finished`` makes the same record and echo. A script call (``bpy.ops.allset.x()``) is not
an entry: like in Maya, a command run by a script is not recorded.

A tool, a modal or a hold key is not a one-shot command: its operator ends later (or never returns FINISHED from
the call), so it leaves what it left before.
"""

import functools
import types
from contextlib import contextmanager

import bpy

_ROUTED = {}              # operator class -> {"execute": its own function or None, "invoke": ...}
_ITEMS = {}               # operator idname -> [(menu path, props)], and "keys" -> {idname: property names used}
_as_key = [0]             # ``as_key`` is open
_modal = set()            # pointers of routed operators whose invoke went modal (they end later, on their own)
_running = [0]            # inside a routed call (an invoke that calls execute: one command)


def label_of(path):
    """The name of menu item ``path`` (its undo step, its G record)."""
    from .marking.modal import _label
    return _label(("item", path), path)


def finished(context, label, action, path, res, option=False, operator=None):
    """The outermost run of a Maya command returned ``res``: echo it (Echo All Commands) and record it for G.
    ``option``: its option box was opened (no record: Apply records the command with its values). ``operator``: the
    key's operator instance that ran it, which Blender lists as registered after it finishes."""
    if not isinstance(res, set):
        return
    if 'FINISHED' in res:
        from .command_line import runner          # Script Editor History > Echo All Commands
        runner.echo_action(action)
    if not option and res & {'FINISHED', 'RUNNING_MODAL'}:
        from .operators import repeat_maya        # Maya G / Recent Commands
        repeat_maya.record(label, action, path, context, operator=operator)


# --- the menu item of an operator run --------------------------------------------------------------------------------

def _table():
    if not _ITEMS:
        from .ui import menu_map
        keys = {}
        for path, action in menu_map.MAP.items():
            try:
                spec = menu_map.normalize(action)
            except (TypeError, ValueError, IndexError, KeyError, AttributeError):
                continue
            if spec is None or spec[0] not in ("op", "v3d") or not spec[1].startswith("allset."):
                continue
            _ITEMS.setdefault(spec[1], []).append((path, spec[2]))
            keys.setdefault(spec[1], set()).update(spec[2])
        _ITEMS["keys"] = keys
    return _ITEMS


def _same(a, b):
    if isinstance(b, (list, tuple)) or (hasattr(a, "__len__") and not isinstance(a, (str, set, frozenset))):
        try:
            return tuple(a) == tuple(b)
        except TypeError:
            return False
    return a == b


def _default(op, name):
    prop = op.properties.bl_rna.properties.get(name)
    if prop is None:
        return None
    if getattr(prop, "is_enum_flag", False):
        return set(prop.default_flag)
    if getattr(prop, "is_array", False):
        return tuple(prop.default_array)
    return prop.default


def _class_name(op):
    """'ALLSET_OT_set_key' for an operator instance (running: "allset.set_key", registered: the class name)."""
    idname = op.bl_idname
    if "_OT_" in idname:
        return idname
    mod, _dot, name = idname.partition(".")
    return f"{mod.upper()}_OT_{name}"


def item_of(op, area_type=None):
    """The menu item that runs operator ``op`` with the values it has now, or None: every property the item sets has
    the item's value, and every other property by which menu items of this operator differ has its start value
    (Set Key on Translate is not Set Key). Of several the editor's own menu wins (``marking.modal.EDITOR_MENUS``),
    then the item that shows a key (Ctrl+H is Display > Hide > Hide Selection), then the main menu bar's, like
    ``marking.modal.menu_item_of``."""
    table = _table()
    idname = _class_name(op).replace("_OT_", ".").lower()
    rows = table.get(idname)
    if not rows:
        return None
    found = []
    for path, props in rows:
        try:
            if not all(_same(getattr(op, k), v) for k, v in props.items()):
                continue
            if not all(_same(getattr(op, k), _default(op, k)) for k in table["keys"][idname] if k not in props):
                continue
        except AttributeError:
            continue
        found.append(path)
    if not found:
        return None
    from .marking import modal
    modal.menu_item_of(None)                      # fills the list of main menu names
    want = modal.EDITOR_MENUS.get(area_type)
    for path in found:
        if want and path.startswith(want + "/"):
            return path
    from .ui import menu_hotkeys
    for path in found:
        if path in menu_hotkeys.HOTKEYS:
            return path
    return next((p for p in found if any(p.startswith(m + "/") for m in modal._ITEMS["main"])), None)


# --- a key's run -----------------------------------------------------------------------------------------------------

@contextmanager
def as_key():
    """Operators called inside run as a key runs them. Without a window event (background) Blender does not mark
    a call as invoked, so nothing else tells a key's run from a script's there."""
    _as_key[0] += 1
    try:
        yield
    finally:
        _as_key[0] -= 1


def _entry(op):
    """Is this call of ``op`` an entry of its own (a key, a button): invoked, not inside a Maya command, not a
    repeat by Blender?"""
    from . import undo_steps
    if _running[0] or undo_steps.depth() > 0:
        return False
    if _as_key[0]:
        return True
    try:
        return bool(op.options.is_invoke) and not op.options.is_repeat
    except (AttributeError, ReferenceError):
        return False


def _done(op, context, res):
    """``op`` finished as its own entry: leave its menu item's after-steps."""
    if not isinstance(res, set) or 'FINISHED' not in res:
        return
    try:
        path = item_of(op, getattr(getattr(context, "area", None), "type", None))
    except (AttributeError, ReferenceError, RuntimeError, TypeError):
        return
    from .operators import repeat_maya
    if path is None or path in repeat_maya.NO_RECORD:     # G, Undo, Redo: the step and the record are another command's
        return
    from .ui import menu_map
    from .command_line import undo_text
    label = label_of(path)
    undo_text.operator_step(op, label)            # the step Blender pushes when the operator returns
    if _class_name(op) in repeat_maya.MENU_ONLY:     # like Maya, these keys leave what G repeats as it was
        from .command_line import runner
        runner.echo_action(menu_map.MAP[path])
        return
    finished(context, label, menu_map.MAP[path], path, res, operator=op)


def _wrap_execute(fn):
    @functools.wraps(fn)          # the operator's own source and text for whoever reads them
    def execute(self, context):
        if not _entry(self) or self.as_pointer() in _modal:
            return fn(self, context)
        _running[0] += 1
        try:
            res = fn(self, context)
        finally:
            _running[0] -= 1
        _done(self, context, res)
        return res
    execute._after_steps = fn
    return execute


def _wrap_invoke(fn):
    @functools.wraps(fn)
    def invoke(self, context, event):
        if not _entry(self):
            return fn(self, context, event)
        _modal.discard(self.as_pointer())
        _running[0] += 1
        try:
            res = fn(self, context, event)
        finally:
            _running[0] -= 1
        if isinstance(res, set) and 'RUNNING_MODAL' in res:
            if len(_modal) > 256:
                _modal.clear()
            _modal.add(self.as_pointer())         # a modal, a tool or a dialog: not a one-shot command
        else:
            _done(self, context, res)
        return res
    invoke._after_steps = fn
    return invoke


def route():
    """Wrap every registered kit operator that a menu item runs (see the module text). ``unroute`` takes it back."""
    unroute()
    for idname in _table():
        if idname == "keys":
            continue
        cls = getattr(bpy.types, "ALLSET_OT_" + idname.split(".", 1)[1], None)
        if cls is None or cls in _ROUTED:
            continue
        own = {}
        for name, wrap in (("execute", _wrap_execute), ("invoke", _wrap_invoke)):
            fn = getattr(cls, name, None)
            if not isinstance(fn, types.FunctionType) or hasattr(fn, "_after_steps"):
                continue
            own[name] = cls.__dict__.get(name)
            setattr(cls, name, wrap(fn))
        if own:
            _ROUTED[cls] = own


def unroute():
    for cls, own in _ROUTED.items():
        for name, fn in own.items():
            try:
                if fn is None:
                    delattr(cls, name)
                else:
                    setattr(cls, name, fn)
            except (AttributeError, TypeError):
                pass
    _ROUTED.clear()
    _ITEMS.clear()
    _modal.clear()
