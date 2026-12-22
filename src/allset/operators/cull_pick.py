# SPDX-License-Identifier: GPL-3.0-or-later
"""Backface Culling hides back faces, it never protects them: like Maya, a click and a marquee pick them with the
view's Backface Culling on as with it off (#802). Blender's own pick draws the view to see what is under the mouse, so
it misses what the culling leaves out: the view's flag goes off for the pick alone and comes back before anything is
drawn.

- ``begin``: for a click that Blender's own operator takes after a PASS_THROUGH. A timer puts the flag back (timers
  run after the events of a main loop pass and before its drawing).
- ``off``: for a pick the kit runs itself (a double-click too), as a ``with`` block.
- A box or lasso: ``marquee`` (the release that ends the drag) uses ``on``.
"""

from contextlib import contextmanager

import bpy

from .. import live_refs

# space pointer -> window pointer of the views whose culling is off for the click being handled
_off = {}


def on(context):
    """Backface Culling hides faces in this 3D View (wireframe draws them all)."""
    space = getattr(context, "space_data", None)
    if space is None or space.type != 'VIEW_3D':
        return False
    shading = space.shading
    return shading.type != 'WIREFRAME' and bool(shading.show_backface_culling)


@contextmanager
def off(context):
    """Pick with Backface Culling off in this view."""
    if not on(context):
        yield
        return
    shading = context.space_data.shading
    shading.show_backface_culling = False
    try:
        yield
    finally:
        shading.show_backface_culling = True


def begin(context):
    """Backface Culling off in this view until the click being handled is done."""
    if not on(context):
        return False
    space = context.space_data
    _off[space.as_pointer()] = live_refs.pointer(context.window)
    space.shading.show_backface_culling = False
    if not bpy.app.timers.is_registered(restore):
        bpy.app.timers.register(restore, first_interval=0.0)
    return True


def restore():
    for space_ptr, win_ptr in list(_off.items()):
        space = live_refs.find_space(space_ptr, win_ptr or None)[2]
        if space is not None:
            space.shading.show_backface_culling = True
    _off.clear()


def cancel():
    """Maya mode goes off: nothing stays switched."""
    restore()
    if bpy.app.timers.is_registered(restore):
        bpy.app.timers.unregister(restore)
