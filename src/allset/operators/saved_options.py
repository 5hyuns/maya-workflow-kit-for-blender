# SPDX-License-Identifier: GPL-3.0-or-later
"""A Maya command runs with its saved option box values, whichever way it is started.

``run`` is the one place that decides it: a menu, marking menu or shelf item (``marking/modal.run_action``), a command
run on whole meshes (``ui/menu_item_ops.run_whole_mesh``) and a key or a plain button of the command's own operator
(``invoke``) all ask it. It returns None when nothing is saved for the command: the caller then runs its own action.

An operator with a key adds two things: ``use_saved: saved_options.flag()``, and an ``invoke`` that returns
``saved_options.invoke(self, context, path)``. Its ``execute`` starts with::

    res = saved_options.execute(self, context, path)
    if res is not None:
        return res

Only ``invoke`` turns ``use_saved`` on, so ``execute`` called from Python never reads the saved values, and Repeat Last
(which calls ``execute`` again with the operator's own properties) still does.
"""

from bpy.props import BoolProperty

from .. import undo_steps

# Operator properties that say how it was started, not what it should do.
_NOT_ARGUMENTS = {"rna_type", "use_saved", "global_key"}


def flag():
    """The operator property that marks a run with the saved values."""
    return BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})


def _window(action, path):
    """The option window whose values a plain run of ``action`` / the menu item ``path`` takes, or None. An action
    with arguments of its own (Set Key on Translate, Planar Map Y) is another command than the window's."""
    from ..ui import menu_map
    from . import option_windows
    own = menu_map.MAP.get(path) if path else None
    if action is None:
        action = own
    if action is None:
        return None
    spec = menu_map.normalize(action)
    if own is not None and menu_map.normalize(own) == spec:
        window = option_windows.find_path(path)
        if window is None:
            return None
        if path in window.paths or menu_map.TWINS.get(path) in window.paths:
            return window
        if any(menu_map.spec(p) == spec for p in window.paths):
            return window
    else:       # no path, or the item runs another action here (component mode)
        window = option_windows.find(action)
    if window is None or window.match is None or spec[2] != window.match[1]:
        return None
    return window


def _op_window(action, path):
    """(option window, the entry's own properties) of a command with options of its own (``op_option_windows``), or
    (None, {})."""
    from ..ui import menu_map
    from . import op_option_windows
    if action is None:
        action = menu_map.MAP.get(path) if path else None
    try:
        kind, target, props = menu_map.normalize(action)
    except (TypeError, ValueError, IndexError, KeyError, AttributeError):
        return None, {}
    # "v3d": run in a 3D View (Playblast); the command finds its 3D View itself, also from its option window
    if kind not in ("op", "v3d") or not isinstance(target, str) or "." not in target:
        return None, {}
    window = op_option_windows.window_for(target)
    return (window, dict(props)) if window is not None else (None, {})


def window_for(context, action=None, path=None):
    """The option window with saved values that a plain run takes now (a command with options of its own: its option
    window, saved values or not), or None."""
    from . import option_windows
    window = _window(action, path)
    if window is None:
        window = _op_window(action, path)[0]
        if window is not None:
            # a command with options of its own: always its window's values (saved, else factory), so a plain run
            # after Reset Settings takes the factory values, not the ones Blender kept from its last run
            return window
    if window is None or not window.click_saved or option_windows.saved(window.key) is None:
        return None
    if window.click_applies is not None and not window.click_applies(context):
        return None
    return window


def run(context, action=None, path=None):
    """Run the command of ``action`` / ``path`` with its saved option values. Returns the operator result, or None
    when it has none; a command that can't run raises RuntimeError with its text."""
    from . import option_windows
    window = window_for(context, action, path)
    if window is None:
        return None
    if getattr(window, "op_window", False):
        from . import op_option_windows
        res = option_windows.run(window, context, op_option_windows.plain_values(window.op_id,
                                                                                 _op_window(action, path)[1]))
    else:
        res = option_windows.run_saved(window, context)
    if isinstance(res, str):
        raise RuntimeError(res)
    return res


def _has_arguments(op):
    return any(op.properties.is_property_set(p.identifier) for p in op.properties.bl_rna.properties
               if p.identifier not in _NOT_ARGUMENTS)


def invoke(op, context, path):
    """``invoke`` of the operator behind menu item ``path``: with the saved option values, unless the caller gave the
    operator arguments of its own."""
    op.use_saved = not _has_arguments(op) and window_for(context, path=path) is not None
    return op.execute(context)


def execute(op, context, path):
    """The run with saved values that ``invoke`` asked for, or None: the operator then runs itself."""
    if not op.use_saved:
        return None
    from . import command_warnings, maya_errors
    try:
        with command_warnings.heard(), undo_steps.nested():        # the operator is the undo step
            return run(context, path=path)
    except RuntimeError as ex:
        maya_errors.report_nested(op, ex)
        return {'CANCELLED'}
