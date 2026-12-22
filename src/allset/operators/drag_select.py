# SPDX-License-Identifier: GPL-3.0-or-later
"""Drag selection in component mode, like Maya: Tab held + LMB drag (#687, #797), the Modeling Toolkit's Drag style and
the Paint Selection Tool.

``stroke_mode`` is the one rule for what a stroke does (``RULES``): replace, add or remove, by the style and the Shift /
Ctrl held. Where the first component decides, a stroke that starts on a selected one removes and any other stroke adds.
The Drag style and the Paint Selection Tool are both Blender's circle select tool: ``allset.drag_tool`` picks it in one
of the two styles, and ``allset.circle_stroke`` (first in the tool's keymap) starts ``view3d.select_circle`` in the mode
of the rule.

While Tab is held, an LMB drag picks the components the cursor passes over, only the ones that are visible (the drag
selection of Maya's Select Tool). The selection goes on from stroke to stroke, also after Tab was let go and the
camera moved. A plain or Shift stroke over nothing clears the selection. Alt + mouse keeps moving the camera while Tab
is held. A Tab tap without a click keeps the Tab key's own action (the operator search, or the Edit Mode toggle when
"Keep Blender Keys > Tab" is on). The picking is Blender's own click select (``view3d.select``) run along the stroke.
"""

import bmesh
import bpy
from bpy_extras import view3d_utils

from . import taphold

STEP_PX = 3.0          # stroke samples between two mouse events at most this many pixels apart
NEAR_PX = 10.0         # a vertex / edge farther from the cursor than this (x UI scale) isn't under the stroke


def stroke_points(a, b, step=STEP_PX):
    """Points from ``a`` (exclusive) to ``b`` (inclusive), at most ``step`` pixels apart."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = max(1, int((dx * dx + dy * dy) ** 0.5 // step) + 1)
    return [(a[0] + dx * i / n, a[1] + dy * i / n) for i in range(1, n + 1)]


FIRST = 'FIRST'        # the first component of the stroke decides
RULES = {              # style -> what a stroke does plain, with Shift, with Ctrl, with Ctrl+Shift
    'TAB': (FIRST, FIRST, 'ADD', 'ADD'),
    'DRAG': ('SET', FIRST, 'SUB', 'ADD'),
    'PAINT': ('ADD', 'ADD', 'SUB', 'SUB'),
}


def first_decides(style, shift, ctrl):
    return RULES[style][bool(shift) + 2 * bool(ctrl)] == FIRST


def stroke_mode(style, shift, ctrl, first_selected):
    """'SET' (replace), 'ADD' or 'SUB' for a stroke of ``style``; ``first_selected``: the first component of the stroke
    was selected before it."""
    mode = RULES[style][bool(shift) + 2 * bool(ctrl)]
    if mode == FIRST:
        return 'SUB' if first_selected else 'ADD'
    return mode


def segment_distance(p, a, b):
    """Distance of the point ``p`` to the segment ``a`` - ``b`` (2D)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    len2 = dx * dx + dy * dy
    t = 0.0 if len2 == 0.0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / len2))
    return ((p[0] - a[0] - dx * t) ** 2 + (p[1] - a[1] - dy * t) ** 2) ** 0.5


def _kind(elem):
    return type(elem).__name__


def _selected(context):
    """Keys (mesh name, element type, index) of the selected components of every mesh in Edit Mode."""
    keys = set()
    for ob in context.objects_in_mode_unique_data:
        if ob.type != 'MESH':
            continue
        bm = bmesh.from_edit_mesh(ob.data)
        for seq in (bm.verts, bm.edges, bm.faces):
            seq.index_update()
            keys.update((ob.data.name, _kind(e), e.index) for e in seq if e.select)
    return keys


def tab_tap(context):
    """The Tab key's own action when no drag happened."""
    from ..keymap import blender_keys
    if "TAB" in blender_keys():
        bpy.ops.object.mode_set(mode='EDIT', toggle=True)
    else:
        bpy.ops.wm.search_menu('INVOKE_DEFAULT')


class DragSelectBinding(taphold.TapHoldBinding):
    """Tab: tap = the Tab key's action; hold + LMB drag = select the visible components under the stroke."""
    name = "drag_select"
    label = "Drag Select"
    pass_alt = True         # Alt + mouse = the camera, also while Tab is held

    def tap(self, context):
        tab_tap(context)

    def click(self, context, event):
        region = context.region
        if region is None or region.type != 'WINDOW' or context.mode != 'EDIT_MESH':
            return None
        self._region = region
        self._mods = (event.shift, event.ctrl)
        self._mode = None               # known at the first component
        self._before = _selected(context)
        self._touched = set()
        self._last = (event.mouse_x - region.x, event.mouse_y - region.y)
        self._pick(context, self._last)
        return 'DRAG'

    def drag(self, context, event, start):
        p = (event.mouse_x - self._region.x, event.mouse_y - self._region.y)
        for q in stroke_points(self._last, p):
            self._pick(context, q)
        self._last = p

    def drag_end(self, context):
        if not self._touched and first_decides('TAB', *self._mods):
            bpy.ops.mesh.select_all(action='DESELECT')      # a click or drag over nothing
        bpy.ops.ed.undo_push(message="Drag Select")

    def drag_cancel(self, context):
        bpy.ops.ed.undo_push(message="Drag Select")

    def _pick(self, context, p):
        for ob, bm, elem, key, under in pick_under(context, self._region, p):
            if under:
                self._touched.add(key)
                if self._mode is None:
                    self._mode = stroke_mode('TAB', *self._mods, key in self._before)
            on = self._mode == 'ADD' if key in self._touched else key in self._before
            if not on:
                unpick(ob, bm, elem)


def pick_under(context, region, p):
    """Blender's click select at the region point ``p``, adding to the selection: [(object, bmesh, component, key,
    is it under the cursor)] of what it took."""
    x, y = int(round(p[0])), int(round(p[1]))
    if not (0 <= x < region.width and 0 <= y < region.height):
        return []
    # The click select always adds; the component it took is then the last one of the selection history.
    meshes = [ob for ob in context.objects_in_mode_unique_data if ob.type == 'MESH']
    for ob in meshes:
        bmesh.from_edit_mesh(ob.data).select_history.clear()
    from . import cull_pick
    with cull_pick.off(context):           # back faces too (#802)
        bpy.ops.view3d.select(extend=True, deselect=False, toggle=False, deselect_all=False,
                              select_passthrough=False, location=(x, y))
    out = []
    for ob in meshes:
        bm = bmesh.from_edit_mesh(ob.data)
        elem = bm.select_history.active
        if elem is not None:
            out.append((ob, bm, elem, (ob.data.name, _kind(elem), elem.index),
                        _under(context, region, ob, elem, (x, y))))
    return out


def unpick(ob, bm, elem):
    bm.select_history.clear()
    elem.select_set(False)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data, loop_triangles=False, destructive=False)


def _under(context, region, ob, elem, p):
    """Is the picked component under the cursor (the click select also takes vertices and edges far away)."""
    if isinstance(elem, bmesh.types.BMFace):
        return True
    verts = (elem,) if isinstance(elem, bmesh.types.BMVert) else elem.verts
    pts = [view3d_utils.location_3d_to_region_2d(region, context.region_data, ob.matrix_world @ v.co) for v in verts]
    if None in pts:
        return True
    return segment_distance(p, pts[0], pts[-1]) <= NEAR_PX * context.preferences.system.ui_scale


# --- the Drag style and the Paint Selection Tool --------------------------------------------------------------------

CIRCLE = "builtin.select_circle"
_style = ['PAINT']          # the style the circle select tool was picked in last


def style():
    return _style[0]


def set_style(name):
    _style[0] = name


def _circle_options(context):
    """The circle select tool's options (radius, Paint Operations), or None."""
    try:
        tool = context.workspace.tools.from_space_view3d_mode(context.mode, create=False)
        return tool.operator_properties("view3d.select_circle") if tool is not None and tool.idname == CIRCLE else None
    except (AttributeError, RuntimeError):
        return None


def circle_mode(options, name, shift, ctrl, first_selected):
    """``stroke_mode`` of the circle select tool. A plain Paint Selection stroke takes the mode picked under the tool's
    Paint Operations, if one was picked."""
    if (name == 'PAINT' and not shift and not ctrl and options is not None
            and options.is_property_set("mode")):
        return options.mode
    return stroke_mode(name, shift, ctrl, first_selected)


def _starts_on_selected(context, region, p):
    """The component under ``p`` is selected; the selection stays as it is."""
    before = _selected(context)
    found = False
    for ob, bm, elem, key, under in pick_under(context, region, p):
        if key not in before:
            unpick(ob, bm, elem)
        elif under:
            found = True
    return found


class ALLSET_OT_drag_tool(bpy.types.Operator):
    """Pick the tool that selects the components you drag over"""
    bl_idname = "allset.drag_tool"
    bl_label = "Paint Selection Tool"
    bl_options = {'INTERNAL'}

    style: bpy.props.EnumProperty(items=(('DRAG', "Drag", ""), ('PAINT', "Paint Select", "")),
                                  options={'SKIP_SAVE'})

    def execute(self, context):
        from . import tool_keys
        try:
            res = tool_keys.pick(context, CIRCLE)
        except RuntimeError as ex:
            self.report({'WARNING'}, str(ex).strip())
            return {'CANCELLED'}
        set_style(self.style)           # after the pick: a pick by any other button is the Paint Selection Tool
        return res


class ALLSET_OT_circle_stroke(bpy.types.Operator):
    """Select the components you drag over"""
    bl_idname = "allset.circle_stroke"
    bl_label = "Drag Select"
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        region = context.region
        if context.mode != 'EDIT_MESH' or region is None or region.type != 'WINDOW':
            return {'PASS_THROUGH'}
        name = style()
        first = (first_decides(name, event.shift, event.ctrl)
                 and _starts_on_selected(context, region, (event.mouse_region_x, event.mouse_region_y)))
        options = _circle_options(context)
        kwargs = {"radius": options.radius} if options is not None else {}
        bpy.ops.view3d.select_circle('INVOKE_DEFAULT', True, wait_for_input=False,
                                     mode=circle_mode(options, name, event.shift, event.ctrl, first), **kwargs)
        return {'FINISHED'}


_CLASSES = (ALLSET_OT_drag_tool, ALLSET_OT_circle_stroke)


def register_bindings():
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    taphold.register_binding(DragSelectBinding())


def unregister_bindings():
    taphold.unregister_binding(DragSelectBinding.name)
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
    _style[0] = 'PAINT'
