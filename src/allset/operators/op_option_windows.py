# SPDX-License-Identifier: GPL-3.0-or-later
"""The option box of a command operator with its own options (an ``option_box`` property): one rule for every such
command, like the kit's option windows (``option_windows``). Its options open in the same floating option window
(``ui/option_editor``: it stays open until Close or the command button, Apply runs and keeps it, the window comes to
the front when asked again), drawn by the operator's own ``draw``; the dialog (``dialog``) only where no window can
open. Each operator names its window with ``option_title`` / ``option_action`` / ``option_width``, may fill values
that live in the scene with ``option_values(context)`` (a classmethod) and lists options that are never kept in
``option_not_kept``."""

import bpy

from . import option_windows
from .option_windows_spec import F, Window

PREFIX = "op_"
_SKIP = {"option_box"}
_VECTORS = {"FloatVectorProperty", "IntVectorProperty", "BoolVectorProperty"}
_KINDS = {"BoolProperty": "bool", "IntProperty": "int", "FloatProperty": "float", "EnumProperty": "enum",
          "StringProperty": "string"}


def _cls(op_id):
    mod, name = op_id.split(".")
    return getattr(bpy.types, f"{mod.upper()}_OT_{name}", None)


def title(cls):
    label = cls.bl_label
    return getattr(cls, "option_title", None) or (label if label.endswith("Options") else f"{label} Options")


def action(cls):
    return getattr(cls, "option_action", None) or cls.bl_label


def width(cls):
    return getattr(cls, "option_width", 360)


def scene_values(cls, context):
    fill = getattr(cls, "option_values", None)
    return dict(fill(context)) if fill is not None else {}


def _op_id(op):
    mod, name = op.bl_rna.identifier.split("_OT_", 1)
    return f"{mod.lower()}.{name}"


def saved_values(op_id):
    """The option values ``op_id``'s option window keeps (like Maya's saved options: its Apply, its command button,
    Save Settings and the option box dialog's button store them, Reset Settings clears them), {} when none."""
    spec = window_for(op_id)
    if spec is None:
        return {}
    names = {f.name for f in spec.fields} - spec.not_kept
    return {k: v for k, v in (option_windows.saved(spec.key) or {}).items() if k in names}


def plain_values(op_id, props=None):
    """The option values a plain run of ``op_id`` takes (menu item, marking menu, shelf, key, button): the saved ones,
    under what the entry gives itself (Soften Edge's angle)."""
    return {**saved_values(op_id), **(props or {})}


def load(op):
    """A plain ``invoke`` (a key, a button in an editor, the dialog): the window's values (the saved ones, else the
    factory ones) into every option the caller didn't give, so it runs like the menu item and not with the values
    Blender kept from the command's last run."""
    spec = window_for(_op_id(op))
    if spec is None:
        return
    for name, value in {**spec.defaults(), **saved_values(spec.op_id)}.items():
        if value is None:
            continue
        if not op.properties.is_property_set(name):
            try:
                setattr(op, name, value)
            except (TypeError, ValueError):
                pass


def remember(op):
    """The start of ``execute``: a run from the option box dialog keeps its values (the floating window's buttons
    store them themselves, ``ui/option_editor``)."""
    spec = window_for(_op_id(op))
    if spec is not None and getattr(op, "option_box", False):
        option_windows.store(spec.key, option_windows.values_of(spec, op))


def invoke(op, context):
    """``invoke`` of a command with its own option window: the option box opens its dialog, a plain run takes the
    saved values."""
    if op.option_box:
        return dialog(op, context)
    load(op)
    return op.execute(context)


def dialog(op, context):
    """The operator's option dialog (``invoke_props_dialog``) with its window's title, button and width, its saved
    and scene values filled in: where no option window can open (and with Option Boxes in Floating Windows off)."""
    load(op)
    for name, value in scene_values(type(op), context).items():
        setattr(op, name, value)
    from .. import i18n
    return context.window_manager.invoke_props_dialog(op, width=width(type(op)), title=i18n.iface(title(type(op))),
                                                      confirm_text=i18n.iface(action(type(op))))


class OpField(F):
    """A field that is one of the operator's own properties (same definition, so its ``draw`` works unchanged)."""

    def __init__(self, name, deferred, kind):
        kw = dict(deferred.keywords)
        default = kw.get("default")
        if default is None and kind == "enum" and isinstance(kw.get("items"), (list, tuple)) and kw["items"]:
            default = kw["items"][0][0]
        if default is None:
            # an option without a default starts where Blender starts it (empty text, off, 0)
            default = {"string": "", "bool": False, "int": 0, "float": 0.0}.get(kind)
        super().__init__(name, kw.get("name", name), kind, default)
        self._deferred = deferred

    def prop(self):
        return self._deferred.function(**self._deferred.keywords)


def _fields(cls):
    out = []
    for name, deferred in getattr(cls, "__annotations__", {}).items():
        fn = getattr(deferred, "function", None)
        if name in _SKIP or fn is None:
            continue
        kw = deferred.keywords
        if "HIDDEN" in kw.get("options", set()) or "ENUM_FLAG" in kw.get("options", set()):
            continue
        kind = "vec3" if fn.__name__ in _VECTORS else _KINDS.get(fn.__name__)
        if kind is not None:
            out.append(OpField(name, deferred, kind))
    return out


class OpWindow(Window):
    op_window = True

    def __init__(self, op_id, cls):
        self.op_id, self.cls = op_id, cls
        super().__init__(PREFIX + op_id.replace(".", "_"), title(cls), action(cls), (op_id, {}), _fields(cls),
                         self._run, width=width(cls))
        # options the window shows but never keeps (``option_not_kept``: Create Set's Name, like Maya: a plain run
        # after the option box named a set still names set1, set2 ...)
        self.not_kept = frozenset(getattr(cls, "option_not_kept", ()))

    def _run(self, context, values):
        mod, name = self.op_id.split(".")
        return getattr(getattr(bpy.ops, mod), name)('EXEC_DEFAULT', **{k: v for k, v in values.items()
                                                                        if v is not None})

    def draw(self, layout, holder, context):
        """The operator's own ``draw`` over the window's values."""
        draw = getattr(self.cls, "draw", None)
        if draw is None:
            option_windows.draw_fields(self, layout, holder)
            return
        me = _Self(self.cls, holder, None)
        object.__setattr__(me, "layout", _Layout(layout, me, holder))
        draw(me, context)


def window_for(op_id):
    """The option window spec of ``op_id`` (made the first time and kept with the kit's windows), or None."""
    key = PREFIX + op_id.replace(".", "_")
    spec = option_windows._BY_KEY.get(key)
    if spec is None:
        cls = _cls(op_id)
        # only a command with an option window of its own (``option_title`` / ``option_window``); another option box keeps what its
        # operator does (a tool's option box = its Tool Settings, like Maya)
        if cls is None or "option_box" not in getattr(cls, "__annotations__", {}) \
                or not (getattr(cls, "option_window", False) or getattr(cls, "option_title", None)):
            return None
        spec = option_windows._BY_KEY[key] = OpWindow(op_id, cls)
    return spec


def window_for_key(key):
    if not key.startswith(PREFIX):
        return None
    op_id = key[len(PREFIX):].replace("_", ".", 1)
    return window_for(op_id)


def open_for(context, op_id, props):
    """Open ``op_id``'s option box as the floating option window: its saved values, the menu's ``props`` and its
    scene values. The result of ``allset.option_editor_open``, or None when it has no such window."""
    import json
    from .. import preferences
    spec = window_for(op_id)
    if spec is None or bpy.app.background or not preferences.get(context).option_boxes_floating:
        return None
    values = saved_values(op_id)
    values.update({k: v for k, v in props.items() if k in {f.name for f in spec.fields}})
    values.update(scene_values(spec.cls, context))
    return bpy.ops.allset.option_editor_open(key=spec.key, values=json.dumps(values, default=list))


class _Self:
    """Stands in for the operator in its ``draw``: its properties are the window's values, its methods its own."""

    def __init__(self, cls, holder, layout):
        object.__setattr__(self, "_cls", cls)
        object.__setattr__(self, "_holder", holder)
        object.__setattr__(self, "layout", layout)

    def __getattr__(self, name):
        holder = object.__getattribute__(self, "_holder")
        if name in getattr(type(holder), "__annotations__", {}):
            return getattr(holder, name)
        cls = object.__getattribute__(self, "_cls")
        deferred = getattr(cls, "__annotations__", {}).get(name)
        if getattr(deferred, "function", None) is not None:      # a hidden property: its default
            return deferred.keywords.get("default")
        attr = getattr(cls, name)
        return attr.__get__(self) if hasattr(attr, "__get__") and callable(attr) else attr

    def __setattr__(self, name, value):
        setattr(object.__getattribute__(self, "_holder"), name, value)


class _Layout:
    """A layout that reads the stand-in operator as the window's values (``layout.prop(self, ...)``)."""

    __slots__ = ("_l", "_s", "_h")

    def __init__(self, layout, me, holder):
        object.__setattr__(self, "_l", layout)
        object.__setattr__(self, "_s", me)
        object.__setattr__(self, "_h", holder)

    def __getattr__(self, name):
        real = getattr(object.__getattribute__(self, "_l"), name)
        if not callable(real):
            return real
        me, holder = object.__getattribute__(self, "_s"), object.__getattribute__(self, "_h")

        def call(*args, **kw):
            args = [holder if a is me else a for a in args]
            kw = {k: (holder if v is me else v) for k, v in kw.items()}
            res = real(*args, **kw)
            return _Layout(res, me, holder) if isinstance(res, bpy.types.UILayout) else res
        return call

    def __setattr__(self, name, value):
        setattr(object.__getattribute__(self, "_l"), name, value)
