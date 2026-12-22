# SPDX-License-Identifier: GPL-3.0-or-later
"""UV Editor Rotate (Modify > Rotate, the Shift+RMB Rotate Clockwise / Counterclockwise items): the selected UVs turn
by 90 degrees at once, about the UV pivot, and nothing stays interactive (#784). The turn itself is the UV Toolkit's
(``uv_transform.rotate_selected``)."""

import bpy
from bpy.props import BoolProperty

QUARTER_TURN = 90.0


def _uv_area(context):
    if context.area is not None and context.area.type == 'IMAGE_EDITOR':
        return context.area, context.region
    window = context.window or (context.window_manager.windows[0] if context.window_manager.windows else None)
    if window is None:
        return None, None
    for area in window.screen.areas:
        if area.type == 'IMAGE_EDITOR' and area.ui_type == 'UV':
            return area, next((r for r in area.regions if r.type == 'WINDOW'), None)
    return None, None


class ALLSET_OT_uv_rotate(bpy.types.Operator):
    """Turn the selected UVs by 90 degrees at once"""
    bl_idname = "allset.uv_rotate"
    bl_label = "Rotate UVs"
    bl_options = {'REGISTER', 'UNDO'}

    clockwise: BoolProperty(name="Clockwise", default=False, options={'SKIP_SAVE'})

    poll = classmethod(lambda cls, context: context.mode == 'EDIT_MESH')

    def execute(self, context):
        area, region = _uv_area(context)
        if area is None:
            self.report({'WARNING'}, "Open the UV Editor to rotate UVs")
            return {'CANCELLED'}
        from .uv_transform import rotate_selected
        with context.temp_override(area=area, region=region):
            if not rotate_selected(context, -QUARTER_TURN if self.clockwise else QUARTER_TURN):
                self.report({'WARNING'}, "Select UVs to rotate")
                return {'CANCELLED'}
        return {'FINISHED'}


classes = (ALLSET_OT_uv_rotate,)
