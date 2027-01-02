# SPDX-License-Identifier: GPL-3.0-or-later
"""The 3D View that has the focus, like Maya's panel with the focus: the one last clicked in, or where a view key was last
pressed; a mouse that only crosses a view doesn't change it. The view keys (A, 4 - 7) pressed over a part of the window
that is no panel act on it. Before any click, or when that view is gone, it is the largest 3D View."""

import bpy

from .. import live_refs

_focus = [0]                    # the area's pointer


def note(context):
    """The view the event is in has the focus now."""
    area = context.area
    if area is not None and area.type == 'VIEW_3D':
        from ..ui.toolbox_column import is_toolbox
        if not is_toolbox(area.spaces.active):
            _focus[0] = live_refs.pointer(area)


def focus_view(context):
    """(window, area, WINDOW region) of the 3D View with the focus; (None, None, None) without a 3D View."""
    from ..ui.toolbox_column import is_toolbox
    window, area = live_refs.find_area(_focus[0])
    if area is not None and area.type == 'VIEW_3D' and not is_toolbox(area.spaces.active):
        return window, area, next(r for r in area.regions if r.type == 'WINDOW')
    from ..ui.menu_item_ops import _view3d
    return _view3d(context)


def key_view(context):
    """(window, area, WINDOW region) a view key pressed here acts on: the 3D View under the mouse (its menu bar and icon
    row are part of it), which gets the focus, else the one with the focus. The Tool Box, a 3D View too, is no view."""
    from ..ui.toolbox_column import is_toolbox
    area = context.area
    if area is None or area.type != 'VIEW_3D' or is_toolbox(area.spaces.active):
        return focus_view(context)
    note(context)
    return context.window, area, next(r for r in area.regions if r.type == 'WINDOW')


def forget():
    _focus[0] = 0


class ALLSET_OT_focus_view(bpy.types.Operator):
    """A click in a 3D View gives it the focus"""
    bl_idname = "allset.focus_view"
    bl_label = "Focus View"
    bl_options = {'INTERNAL'}

    def invoke(self, context, _event):
        note(context)
        return {'PASS_THROUGH'}


classes = (ALLSET_OT_focus_view,)
