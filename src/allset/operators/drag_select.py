# SPDX-License-Identifier: GPL-3.0-or-later
"""Tab held + LMB drag in component mode = drag selection, like Maya (#687, #797).

While Tab is held, an LMB drag picks the components the cursor passes over, only the ones that are visible (the drag
selection of Maya's Select Tool). The selection goes on from stroke to stroke, also after Tab was let go and the
camera moved: a component that wasn't selected is added, one that was selected before the stroke is taken out (Shift
does the same), Ctrl only removes and Ctrl+Shift only adds. A component changes once per stroke, and a stroke over
nothing clears the selection. Alt + mouse keeps moving the camera while Tab is held. A Tab tap without a click keeps
the Tab key's own action (the operator search, or the Edit Mode toggle when "Keep Blender Keys > Tab" is on). The
picking is Blender's own click select (``view3d.select``) run along the stroke.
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


def mode_from_mods(shift, ctrl):
    """'TOGGLE', 'ADD' or 'SUB'."""
    if ctrl:
        return 'ADD' if shift else 'SUB'
    return 'TOGGLE'


def wanted(mode, was_selected, touched):
    """Is a component selected now: ``was_selected`` before the stroke, ``touched`` by the stroke."""
    if not touched:
        return was_selected
    return {'ADD': True, 'SUB': False}.get(mode, not was_selected)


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
        self._mode = mode_from_mods(event.shift, event.ctrl)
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
        if not self._touched and self._mode == 'TOGGLE':
            bpy.ops.mesh.select_all(action='DESELECT')      # a click or drag over nothing
        bpy.ops.ed.undo_push(message="Drag Select")

    def drag_cancel(self, context):
        bpy.ops.ed.undo_push(message="Drag Select")

    def _pick(self, context, p):
        x, y = int(round(p[0])), int(round(p[1]))
        if not (0 <= x < self._region.width and 0 <= y < self._region.height):
            return
        # The click select always adds; the component it took is then the last one of the selection history.
        meshes = [ob for ob in context.objects_in_mode_unique_data if ob.type == 'MESH']
        for ob in meshes:
            bmesh.from_edit_mesh(ob.data).select_history.clear()
        from . import cull_pick
        with cull_pick.off(context):           # back faces too (#802)
            bpy.ops.view3d.select(extend=True, deselect=False, toggle=False, deselect_all=False,
                                  select_passthrough=False, location=(x, y))
        for ob in meshes:
            bm = bmesh.from_edit_mesh(ob.data)
            elem = bm.select_history.active
            if elem is None:
                continue
            key = (ob.data.name, _kind(elem), elem.index)
            if self._under(context, ob, elem, (x, y)):
                self._touched.add(key)
            if not wanted(self._mode, key in self._before, key in self._touched):
                bm.select_history.clear()
                elem.select_set(False)
                bm.select_flush_mode()
                bmesh.update_edit_mesh(ob.data, loop_triangles=False, destructive=False)

    def _under(self, context, ob, elem, p):
        """Is the picked component under the cursor (the click select also takes vertices and edges far away)."""
        if isinstance(elem, bmesh.types.BMFace):
            return True
        verts = (elem,) if isinstance(elem, bmesh.types.BMVert) else elem.verts
        rv3d = context.region_data
        pts = [view3d_utils.location_3d_to_region_2d(self._region, rv3d, ob.matrix_world @ v.co) for v in verts]
        if None in pts:
            return True
        return segment_distance(p, pts[0], pts[-1]) <= NEAR_PX * context.preferences.system.ui_scale


def register_bindings():
    taphold.register_binding(DragSelectBinding())


def unregister_bindings():
    taphold.unregister_binding(DragSelectBinding.name)
