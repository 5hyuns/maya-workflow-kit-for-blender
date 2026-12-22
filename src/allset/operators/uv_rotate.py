# SPDX-License-Identifier: GPL-3.0-or-later
"""UV Editor Rotate (Modify > Rotate, the Shift+RMB Rotate Clockwise / Counterclockwise items): the selected UVs turn
by 90 degrees at once, about the UV Editor's pivot, and nothing stays interactive (#784)."""

import math

import bpy
from bpy.props import BoolProperty

QUARTER_TURN = math.pi / 2       # transform.rotate in the UV Editor: a positive angle turns clockwise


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
        value = QUARTER_TURN if self.clockwise else -QUARTER_TURN
        from .uv_selection import ForTransform
        with context.temp_override(area=area, region=region), ForTransform(context):
            bpy.ops.transform.rotate('EXEC_DEFAULT', value=value)
        return {'FINISHED'}


classes = (ALLSET_OT_uv_rotate,)
