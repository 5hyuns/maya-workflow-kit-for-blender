# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya mode: a setting changed in Blender's own menus moves the kit's control for it too, so the two always agree
(#792).

- Mirror X / Y / Z / Topology of the active mesh (Sculpt header, Object Data) -> Symmetry (``symmetry.follow``);
- Auto Keying -> the kit's Auto Key, and Blender's goes off, so only one of them keys
  (``auto_key.take_blender_switch``);
- the Viewport Overlays' Grid Scale -> the Maya grid (``units.take_grid_scale``);
- Absolute Grid Snap -> Step Snap Relative / Absolute of the active tool (``snap_align.take_absolute``);
- the Move tool's axis orientation leaving World -> its snap relative on (``snap_align.follow_move_axis``).

Blender tells about such a change through the message bus. A file load drops those subscriptions, and an undo / redo
puts values back without telling anyone: both start the comparison again.
"""

import bpy
from bpy.app.handlers import persistent

from . import auto_key, snap_align, symmetry, units

_OWNER = object()


def _mirror():
    symmetry.follow(bpy.context.scene)


def _auto_keying():
    auto_key.take_blender_switch(bpy.context.scene)


def _grid_scale():
    units.take_grid_scale(bpy.context.scene)


def _absolute():
    snap_align.take_absolute(bpy.context)


def _move_axis():
    if snap_align.follow_move_axis(bpy.context.scene):
        snap_align.apply_active(bpy.context)


WATCHED = (
    ("Mesh", "use_mirror_x", _mirror), ("Mesh", "use_mirror_y", _mirror), ("Mesh", "use_mirror_z", _mirror),
    ("Mesh", "use_mirror_topology", _mirror),
    ("ToolSettings", "use_keyframe_insert_auto", _auto_keying),
    ("View3DOverlay", "grid_scale", _grid_scale),
    ("ToolSettings", "use_snap_grid_absolute", _absolute),
    ("TransformOrientationSlot", "type", _move_axis),
)


def _quiet(fn):
    def notify():
        try:
            fn()
        except (AttributeError, ReferenceError, RuntimeError):      # no scene / a closing window
            pass
    return notify


def _subscribe():
    bpy.msgbus.clear_by_owner(_OWNER)
    for struct, prop, fn in WATCHED:
        bpy.msgbus.subscribe_rna(key=(getattr(bpy.types, struct), prop), owner=_OWNER, args=(), notify=_quiet(fn))


def _start():
    """Timer after Maya mode comes on, a file load, an undo or a redo: Blender's Auto Keying may be on already."""
    _quiet(_auto_keying)()
    return None


def _start_soon():
    if not bpy.app.timers.is_registered(_start):
        bpy.app.timers.register(_start, first_interval=0.0)


@persistent
def _on_load(*_args):
    _subscribe()
    snap_align.forget_absolute()
    _start_soon()


@persistent
def _on_undo_pre(*_args):
    symmetry.forget_flags()
    snap_align.forget_absolute()


@persistent
def _on_undo_post(*_args):
    symmetry.forget_flags()
    _start_soon()


_HANDLERS = (("load_post", _on_load), ("undo_pre", _on_undo_pre), ("redo_pre", _on_undo_pre),
             ("undo_post", _on_undo_post), ("redo_post", _on_undo_post))


def register_handlers():
    for name, fn in _HANDLERS:
        lst = getattr(bpy.app.handlers, name)
        if fn not in lst:
            lst.append(fn)
    _subscribe()
    _start_soon()


def unregister_handlers():
    bpy.msgbus.clear_by_owner(_OWNER)
    for name, fn in _HANDLERS:
        lst = getattr(bpy.app.handlers, name)
        while fn in lst:
            lst.remove(fn)
    if bpy.app.timers.is_registered(_start):
        bpy.app.timers.unregister(_start)
    symmetry.forget_flags()
    snap_align.forget_absolute()
