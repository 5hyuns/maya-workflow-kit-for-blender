# SPDX-License-Identifier: GPL-3.0-or-later
"""A Paint Skin Weights brush stroke on a skin with Normalize Weights Interactive: Blender's brush paints the influence
(its feel, falloff and spacing stay Blender's), and at the end of the stroke every vertex whose influence weight the
stroke changed gets that weight Maya's way through ``skin_set_weight.set_weights``, the rule the Component Editor,
Flood and the script command skinPercent -tv use: the rest to the other unheld influences in proportion, or by bone
distance / to the end joints when they all weigh 0, held influences kept.

``ALLSET_OT_skin_paint_stroke`` takes the left-mouse press of the "Weight Paint" keymap: it notes the weights, starts
Blender's stroke with Auto Normalize off (so the painted value is the brush's own), and handles the stroke's release
before the stroke does, so the stroke's undo step holds the result: the stroke and the normalization undo together.
"""

import bpy
from bpy.props import StringProperty

from .. import live_refs
from . import skin_cluster, skin_set_weight

STROKE = ("PAINT_OT_weight_paint", "paint.weight_paint")
EPS = 1e-6


def snapshot(mesh):
    """{vertex index: {group index: weight}} of every vertex of ``mesh``."""
    return {v.index: {e.group: e.weight for e in v.groups} for v in mesh.data.vertices}


def finish_stroke(mesh, before):
    """After a stroke painted without normalization: each influence the stroke changed on a vertex goes back to its
    weight in ``before`` (a ``snapshot``) and is given the painted weight with Interactive normalization. Returns the
    number of vertices changed."""
    groups = [g.index for g in skin_cluster.influences(mesh)]
    painted = {}
    for v in mesh.data.vertices:
        old = before.get(v.index, {})
        now = {e.group: e.weight for e in v.groups}
        for g in groups:
            if abs(now.get(g, 0.0) - old.get(g, 0.0)) > EPS:
                painted.setdefault(g, {})[v.index] = now.get(g, 0.0)
    if not painted:
        return 0
    for g, values in painted.items():
        vg = mesh.vertex_groups[g]
        for vi in values:
            w = before.get(vi, {}).get(g, 0.0)
            if w > 0.0:
                vg.add([vi], w, 'REPLACE')
            else:
                vg.remove([vi])
    changed = 0
    for g, values in painted.items():
        changed += skin_set_weight.set_weights(mesh, g, values, mode="INTERACTIVE", warn=False)
    return changed


def stroke_mesh(context):
    """The skinned mesh a brush stroke here normalizes Maya's way, or None (Blender's stroke as it is)."""
    ts = context.tool_settings
    mesh = context.active_object
    if (context.mode != 'PAINT_WEIGHT' or mesh is None or not ts.use_auto_normalize or ts.use_multipaint
            or skin_cluster.armature_modifier(mesh) is None
            or skin_cluster.normalize_mode(mesh) != "INTERACTIVE"):
        return None
    return mesh


class ALLSET_OT_skin_paint_stroke(bpy.types.Operator):
    """Paint the skin weight of the active joint; the other joints share the rest like Maya"""
    bl_idname = "allset.skin_paint_stroke"
    bl_label = "Paint Skin Weights"
    bl_options = {'INTERNAL'}

    # Blender's stroke options of the key (paint.weight_paint mode / brush_toggle)
    mode: StringProperty(default='NORMAL', options={'SKIP_SAVE', 'HIDDEN'})
    brush_toggle: StringProperty(default='None', options={'SKIP_SAVE', 'HIDDEN'})

    def invoke(self, context, event):
        mesh = stroke_mesh(context)
        if mesh is None:
            return {'PASS_THROUGH'}
        before = snapshot(mesh)
        ts = context.tool_settings
        ts.use_auto_normalize = False
        try:
            res = bpy.ops.paint.weight_paint('INVOKE_DEFAULT', mode=self.mode, brush_toggle=self.brush_toggle)
        except RuntimeError:
            res = {'CANCELLED'}
        if 'RUNNING_MODAL' not in res:
            ts.use_auto_normalize = True
            if 'FINISHED' in res and finish_stroke(mesh, before):
                bpy.ops.ed.undo_push(message=self.bl_label)
            return {'FINISHED'} if 'FINISHED' in res else {'PASS_THROUGH'}
        self._mesh = mesh.name
        self._before = before
        self._win = context.window
        context.window_manager.modal_handler_add(self)      # added after the stroke's: it sees the release first
        return {'RUNNING_MODAL'}

    def _end(self, context):
        context.tool_settings.use_auto_normalize = True
        mesh = bpy.data.objects.get(self._mesh)
        if mesh is not None and mesh.mode == 'WEIGHT_PAINT':
            return finish_stroke(mesh, self._before)
        return 0

    def modal(self, context, event):
        if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
            self._end(context)                  # before the stroke ends and pushes its undo step
            return {'FINISHED', 'PASS_THROUGH'}
        if not any(op.bl_idname in STROKE for op in live_refs.running_modals(self._win)):
            if self._end(context):              # the stroke ended some other way: its own undo step is pushed
                bpy.ops.ed.undo_push(message=self.bl_label)
            return {'FINISHED', 'PASS_THROUGH'}
        return {'PASS_THROUGH'}
