# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya key moves in the Graph Editor: Shift axis lock and time snap to whole frames (#192).

Maya moves the selected keys linearly with the drag (time = dx / pixels per frame, value = -dy / pixels per value).
With Shift held the axis is decided by the first mouse move whose offset from the press reaches 3 px in x or y:
``|dx| >= |dy|`` = time only (a tie goes to time), else value only. The motion up to and including that move is
dropped; the move counts from that point, so a single long move followed by the release moves nothing.

With Maya's time snap on (the Graph Editor toolbar button, ``tool_settings.use_snap_anim``) the time delta is rounded
to whole frames and the moved key lands on a whole frame: a key at 10.3 moved by 0.38 frames lands on 10, by 0.59 on
11. Blender's frame snap rounds only the delta (10.3 keeps its fraction), so ``ALLSET_OT_graph_move_snap`` watches
Blender's own key moves (MMB / LMB drags) and drops the fraction afterwards.

Maya's Dope Sheet moves keys by whole frames whether its time snap is on or off, and keeps a fraction (10.3 goes to
11.3); a key dropped on another key's frame replaces it. ``watch_move`` finishes every Dope Sheet move that way
(``whole_frame_steps``): Blender's W / MMB / LMB moves, the Move Tool button and menu item
(``ALLSET_OT_dope_move_keys``), the locked-layer drag.

``ALLSET_OT_graph_axis_drag`` = Shift+MMB anywhere in the canvas and Shift+LMB drag on a selected key: the kit applies
the move itself (Blender's transform would read the held Shift as precision mode). Pure rules: ``decide``,
``snapped_time``, ``whole_frame``, ``normalization``.

With only tangents selected a middle drag with the Move Keys or Rotate Tangents tool turns them and the keys stay
(``operators/graph_handle_drag.py``); with Shift only a weighted tangent changes, in length. With keys selected and
the tangent handles of other keys picked, one Move Keys drag (without Shift) moves the keys and turns those tangents by
the same mouse motion, like Maya. The Scale Keys tool scales
the keys those tangents belong to, with and without Shift. The keys of a locked animation layer don't move
(``key_nodes.may_edit``).
"""

import math

import bpy
from bpy.props import BoolProperty, EnumProperty

from .. import live_refs

DECIDE_PX = 3          # Maya: the first move reaching 3 px from the press decides the axis
WHOLE_EPS = 1e-4       # a time this close to a whole frame counts as that frame
SCALE_PX = 100.0       # Scale Keys tool: px of drag per 1.0 of scale
ROTATE_DEG_PER_PX = 0.5   # rotate tool on keys: tangent turn per px of drag

TOOLS = (('MOVE', "Move Keys", "Middle-mouse drags move the selected keys (w)"),
         ('ROTATE', "Rotate Tangents", "Middle-mouse drags turn the selected keys' tangents (e)"),
         ('SCALE', "Scale Keys", "Middle-mouse drags scale the selected keys around the press point (r)"),
         ('REGION', "Region Keys", "A marquee leaves its region as a box: drag a side or corner to scale the keys "
          "inside, drag inside it to move them"))


# --- pure rules -------------------------------------------------------------------------------------------------

def decide(dx, dy, threshold=DECIDE_PX):
    """'TIME' / 'VALUE' for a move (dx, dy) px from the press, None while it hasn't reached the threshold."""
    if abs(dx) < threshold and abs(dy) < threshold:
        return None
    return 'TIME' if abs(dx) >= abs(dy) else 'VALUE'


def whole_frame(x):
    """Maya drops the fraction of a moved key's time (a time within WHOLE_EPS of a frame is that frame)."""
    r = round(x)
    if abs(x - r) < WHOLE_EPS:
        return float(r)
    return float(math.floor(x))


def snapped_time(x0, dt, snap):
    """New time of a key at ``x0`` moved by ``dt`` frames: Maya time snap rounds the delta (half up) and lands the
    key on a whole frame; without snap the delta is free."""
    if not snap:
        return x0 + dt
    return whole_frame(x0 + math.floor(dt + 0.5))


def normalization(points):
    """(factor, offset) of Blender's normalized Graph Editor view for one curve: display = (value + offset) x factor.
    ``points`` = [(co_y, left handle y, right handle y, interpolation)] in key order; Bezier segments count their
    handles, the curve's ends only their control points."""
    lo, hi = math.inf, -math.inf
    prev = None
    for co, left, right, interp in points:
        vals = [co]
        if prev is not None and prev[3] == 'BEZIER':
            vals += [prev[2], left]
        lo, hi = min(lo, *vals), max(hi, *vals)
        prev = (co, left, right, interp)
    if not points:
        return 1.0, 0.0
    rng = hi - lo
    if rng > 1.2e-7:
        return 2.0 / rng, -lo - rng / 2.0
    return 1.0, -lo


def scaled(v, pivot, factor):
    return pivot + (v - pivot) * factor


def scale_factor(d_px, px=None):
    """Scale Keys tool: a drag of ``d_px`` pixels from the press scales by 1 + d / SCALE_PX (0 at -SCALE_PX, then
    the keys flip over the press point)."""
    return 1.0 + d_px / (SCALE_PX if px is None else px)


def rotate_angle(dx, dy):
    """Rotate tool on keys: the tangents turn ROTATE_DEG_PER_PX per pixel the mouse moves up or right
    (counter-clockwise)."""
    return math.radians((dx + dy) * ROTATE_DEG_PER_PX)


def rotate_offset(x, y, c, s):
    return c * x - s * y, s * x + c * y


def rotated_type(handle_type):
    """A turned tangent keeps its direction: automatic / vector handles become aligned ones."""
    return 'ALIGNED' if handle_type in {'AUTO', 'AUTO_CLAMPED', 'VECTOR'} else handle_type


def time_snap_on(scene):
    ts = scene.tool_settings
    return bool(getattr(ts, "use_snap_anim", False)) and getattr(ts, "snap_anim_element", 'FRAME') == 'FRAME'


# --- curves -----------------------------------------------------------------------------------------------------

def _value_scales(context, fcurves):
    """Per curve: stored value per display value of the Graph Editor's value axis (rotation in degrees, lengths in the
    scene's length unit where Blender draws them so, normalized view)."""
    from ..ui import graph_units
    units = graph_units.curve_units(fcurves)
    degrees = getattr(context.scene.unit_settings, "system_rotation", 'DEGREES') == 'DEGREES'
    length = graph_units.display_factor(context.scene, 'LENGTH')
    normalized = bool(getattr(context.space_data, "use_normalization", False))
    out = []
    for fc, unit in zip(fcurves, units):
        k = 1.0
        if unit == 'ROTATION' and degrees:
            k *= math.pi / 180.0
        elif unit == 'LENGTH' and length != 1.0:
            k /= length
        if normalized:
            pts = [(kp.co.y, kp.handle_left.y, kp.handle_right.y, kp.interpolation) for kp in fc.keyframe_points]
            f, _off = normalization(pts)
            k /= f
        out.append(k)
    return out


def _recalc(fc):
    pts = fc.keyframe_points
    if hasattr(pts, "handles_recalc"):
        pts.handles_recalc()


def _offset(context, fc):
    """Blender's normalized-view offset of one curve (0 in an absolute view): display = (value + offset) / scale."""
    if not getattr(context.space_data, "use_normalization", False):
        return 0.0
    pts = [(kp.co.y, kp.handle_left.y, kp.handle_right.y, kp.interpolation) for kp in fc.keyframe_points]
    return normalization(pts)[1]


SAME_TIME = 2e-4            # keys closer than this (in frames) are at the same time


def _key_picked(kp):
    return kp.select_control_point


def _tangent_picked(kp):
    return kp.select_left_handle or kp.select_right_handle


class KeySet:
    """The selected keys of the editable curves with their positions at the press. ``tool`` = what the drag does; with
    'SCALE' and only tangents selected these are the tangents' keys. ``held`` = a lock keeps selected keys out."""

    auto = ()                   # (driven-key curve, indices of its keys with Maya auto tangents)
    held = False

    def __init__(self, context, tool='MOVE'):
        from . import key_nodes
        curves = list(getattr(context, "editable_fcurves", None) or ())
        picked = _key_picked
        fcs = [fc for fc in curves if any(picked(kp) for kp in fc.keyframe_points)]
        if not fcs and tool == 'SCALE':
            picked = _tangent_picked
            fcs = [fc for fc in curves if any(picked(kp) for kp in fc.keyframe_points)]
        allowed = key_nodes.editable(fcs, 'TANGENT' if tool == 'ROTATE' else 'KEYS')
        self.held = len(allowed) < len(fcs)
        fcs = allowed
        self.curves = []
        self.offsets = []
        self.types = {}
        for fc, scale in zip(fcs, _value_scales(context, fcs) if fcs else ()):
            keys = [(i, tuple(kp.co), tuple(kp.handle_left), tuple(kp.handle_right))
                    for i, kp in enumerate(fc.keyframe_points) if picked(kp)]
            self.curves.append((fc, scale, keys))
            self.offsets.append(_offset(context, fc))
            for i, *_rest in keys:
                kp = fc.keyframe_points[i]
                self.types[(fc.as_pointer(), i)] = (kp.handle_left_type, kp.handle_right_type)
        from ..ui import graph_driven
        from . import graph_driven_keys
        self.auto = []
        for fc, chan, pts in graph_driven.selected_keys(context):      # driven-key curves the kit draws
            self.auto.append((fc, graph_driven_keys.auto_indices(fc)))
            off, k = graph_driven.mapping(context, fc, chan)
            keys = [(i, tuple(kp.co), tuple(kp.handle_left), tuple(kp.handle_right))
                    for i, kp in enumerate(fc.keyframe_points) if kp.select_control_point]
            self.curves.append((fc, 1.0 / (k or 1.0), keys))
            self.offsets.append(off)
            for i, *_rest in keys:
                kp = fc.keyframe_points[i]
                self.types[(fc.as_pointer(), i)] = (kp.handle_left_type, kp.handle_right_type)

    def __bool__(self):
        return bool(self.curves)

    def apply(self, dt, dv, snap, time_axis=True):
        """Every key = its press position moved by ``dt`` frames and ``dv`` display units; handles move along."""
        for fc, scale, keys in self.curves:
            for i, co, left, right in keys:
                nx = snapped_time(co[0], dt, snap) if time_axis else co[0]
                ox, oy = nx - co[0], dv * scale
                kp = fc.keyframe_points[i]
                kp.co = (nx, co[1] + oy)
                kp.handle_left = (left[0] + ox, left[1] + oy)
                kp.handle_right = (right[0] + ox, right[1] + oy)
            _recalc(fc)
        self._keep_auto()

    def _keep_auto(self):
        from . import graph_driven_keys
        for fc, indices in self.auto:
            graph_driven_keys.keep_auto(fc, indices)

    def apply_scale(self, pivot, sx, sy, snap):
        """Every key and its handles scaled by (``sx`` in time, ``sy`` in display value) around ``pivot`` = (frame,
        display value); with time snap the keys land on whole frames."""
        pt, pv = pivot
        for (fc, scale, keys), off in zip(self.curves, self.offsets):
            for i, co, left, right in keys:
                nx = scaled(co[0], pt, sx)
                if snap:
                    nx = float(round(nx))
                shift = nx - scaled(co[0], pt, sx)
                kp = fc.keyframe_points[i]

                def value(y):
                    return scaled((y + off) / scale, pv, sy) * scale - off
                kp.co = (nx, value(co[1]))
                kp.handle_left = (scaled(left[0], pt, sx) + shift, value(left[1]))
                kp.handle_right = (scaled(right[0], pt, sx) + shift, value(right[1]))
            _recalc(fc)
        self._keep_auto()

    def apply_rotate(self, angle, px_frame, px_value):
        """Every key's tangents turned by ``angle`` radians on screen (counter-clockwise), the key itself stays.
        ``px_frame`` / ``px_value`` = region pixels per frame / per display unit. Automatic tangents become aligned
        ones so the new direction is kept."""
        c, s = math.cos(angle), math.sin(angle)
        for fc, scale, keys in self.curves:
            for i, co, left, right in keys:
                kp = fc.keyframe_points[i]
                lt, rt = self.types[(fc.as_pointer(), i)]
                kp.handle_left_type = rotated_type(lt)
                kp.handle_right_type = rotated_type(rt)
                for attr, h in (("handle_left", left), ("handle_right", right)):
                    hx, hy = rotate_offset((h[0] - co[0]) * px_frame, (h[1] - co[1]) / scale * px_value, c, s)
                    setattr(kp, attr, (co[0] + hx / px_frame, co[1] + hy * scale / px_value))
                kp.co = co
            _recalc(fc)

    def restore(self):
        for fc, _scale, keys in self.curves:
            for i, *_rest in keys:
                kp = fc.keyframe_points[i]
                kp.handle_left_type, kp.handle_right_type = self.types[(fc.as_pointer(), i)]
        self.apply(0.0, 0.0, False)

    def finish(self):
        """Ends the drag: a key dropped on another key's time replaces it (``time_range.clashes``)."""
        from .time_range import clashes
        for fc, _scale, keys in self.curves:
            pts = fc.keyframe_points
            moved = [i for i, co, *_rest in keys if abs(pts[i].co.x - co[0]) > SAME_TIME]
            for i in clashes([kp.co.x for kp in pts], moved, 2.0 * SAME_TIME) if moved else ():
                pts.remove(pts[i], fast=True)
            fc.update()
            fc.id_data.update_tag()
        from . import maya_tangents
        for fc, _indices in self.auto:
            maya_tangents.apply(fc)             # a driver curve's other Maya tangent types (no watcher runs there)


def _redraw(context):
    for area in context.screen.areas if context.screen else ():
        if area.type in {'GRAPH_EDITOR', 'DOPESHEET_EDITOR', 'VIEW_3D'}:
            area.tag_redraw()


def drag_cancelled(event, keys=('ESC', 'RIGHTMOUSE')):
    """True when ``event`` ends a kit drag without its result: one of ``keys`` pressed, or Blender's window lost the
    focus (the button's release then goes to another program and never comes)."""
    return event.type == 'WINDOW_DEACTIVATE' or (event.type in keys and event.value == 'PRESS')


def _graph_window(context):
    space, region = getattr(context, "space_data", None), getattr(context, "region", None)
    return (space is not None and space.type == 'GRAPH_EDITOR' and getattr(space, "mode", 'FCURVES') == 'FCURVES'
            and region is not None and region.type == 'WINDOW')


def _say_nothing_picked(op, context):
    """A drag or a key tool of the key editors with nothing selected does nothing: the Help Line says so."""
    from . import graph_key_edits
    return graph_key_edits.say_nothing_picked(op, context)


def near_selected_key(context, x, y):
    """True when region pixel (x, y) is within Blender's key pick distance of a selected key's control point."""
    region = context.region
    tol = 10.0 * getattr(context.preferences.system, "pixel_size", 1.0)
    fcs = [fc for fc in (getattr(context, "editable_fcurves", None) or ())
           if any(kp.select_control_point for kp in fc.keyframe_points)]
    if not fcs:
        return False
    for fc, scale in zip(fcs, _value_scales(context, fcs)):
        off = 0.0
        if getattr(context.space_data, "use_normalization", False):
            pts = [(kp.co.y, kp.handle_left.y, kp.handle_right.y, kp.interpolation) for kp in fc.keyframe_points]
            _f, off = normalization(pts)
        for kp in fc.keyframe_points:
            if not kp.select_control_point:
                continue
            vy = (kp.co.y + off) / scale
            px, py = region.view2d.view_to_region(kp.co.x, vy, clip=False)
            if abs(px - x) <= tol and abs(py - y) <= tol:
                return True
    return False


class ALLSET_OT_graph_axis_drag(bpy.types.Operator):
    """Maya Shift+drag in the Graph Editor: move the selected keys along time or value only (the first 3 px of the
    drag pick the axis)"""
    bl_idname = "allset.graph_axis_drag"
    bl_label = "Move Keys (Axis Lock)"
    bl_options = {'UNDO', 'INTERNAL'}

    button: EnumProperty(items=[('MIDDLE', "Middle", ""), ('LEFT', "Left", "")], default='MIDDLE',
                         options={'SKIP_SAVE'})

    def invoke(self, context, event):
        if not _graph_window(context):
            return {'PASS_THROUGH'}
        region = context.region
        if self.button == 'LEFT':
            px = getattr(event, "mouse_prev_press_x", event.mouse_x) - region.x
            py = getattr(event, "mouse_prev_press_y", event.mouse_y) - region.y
            undo_shift_toggle(context, px, py)
            if not near_selected_key(context, px, py):
                return {'PASS_THROUGH'}             # Blender's Shift marquee
        else:
            px, py = event.mouse_x - region.x, event.mouse_y - region.y
        self._keys = KeySet(context)
        if not self._keys:
            if self._keys.held:
                return {'CANCELLED'}                # locked keys stay
            if self.button == 'LEFT':
                return {'PASS_THROUGH'}
            if _say_nothing_picked(self, context):
                return {'CANCELLED'}
            return self._drag_tangents(context)
        self._region = region
        self._press = (px, py)
        self._axis = None
        self._origin = None
        if self.button == 'LEFT':
            # Blender sends the drag on the move that crossed its drag threshold: that move decides when it is 3 px
            x, y = event.mouse_x - region.x, event.mouse_y - region.y
            self._axis = decide(x - px, y - py)
            if self._axis is not None:
                self._origin = (x, y)
        self._moved = False
        self._snap = time_snap_on(context.scene)
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _drag_tangents(self, context):
        """No key selected: Shift+middle drag of the selected tangents. The operator that runs the drag makes the undo
        step."""
        if key_tool(context) == 'SCALE':
            bpy.ops.allset.graph_key_drag('INVOKE_DEFAULT', axis=True)
        else:
            bpy.ops.allset.graph_handle_drag('INVOKE_DEFAULT', button='MIDDLE', length=True)
        return {'CANCELLED'}

    def _view(self, x, y):
        return self._region.view2d.region_to_view(x, y)

    def modal(self, context, event):
        release = 'MIDDLEMOUSE' if self.button == 'MIDDLE' else 'LEFTMOUSE'
        if drag_cancelled(event):
            self._keys.restore()
            self._keys.finish()
            _redraw(context)
            return {'CANCELLED'}
        if event.type in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'}:
            x, y = event.mouse_x - self._region.x, event.mouse_y - self._region.y
            if self._axis is None:
                self._axis = decide(x - self._press[0], y - self._press[1])
                if self._axis is not None:
                    self._origin = (x, y)               # the deciding move itself is dropped
                return {'RUNNING_MODAL'}
            t0, v0 = self._view(*self._origin)
            t1, v1 = self._view(x, y)
            if self._axis == 'TIME':
                self._keys.apply(t1 - t0, 0.0, self._snap, time_axis=True)
            else:
                self._keys.apply(0.0, v1 - v0, self._snap, time_axis=False)
            self._moved = True
            _redraw(context)
            return {'RUNNING_MODAL'}
        if event.type == release and event.value == 'RELEASE':
            if not self._moved:
                return {'CANCELLED'}
            self._keys.finish()
            _redraw(context)
            return {'FINISHED'}
        return {'RUNNING_MODAL'}


# --- Shift+LMB press on a selected key ---------------------------------------------------------------------------
# Blender's Shift+click toggles the key off on the press, so the drag that follows found no selected key under the
# mouse and ran the marquee. The press remembers the selection; a drag from it puts the selection back and moves
# the keys along one axis, a plain Shift+click keeps Blender's toggle.

_SHIFT_PRESS = {}
PRESS_EPS = 1.5        # px: the drag's press position is the remembered press


def undo_shift_toggle(context, px, py):
    """Put back the selection a Shift press on a selected key toggled (the drag starting at (px, py) moves it)."""
    p = _SHIFT_PRESS.pop("press", None)
    if p is None or context.area is None or p["area"] != context.area.as_pointer():
        return False
    if abs(p["pos"][0] - px) > PRESS_EPS or abs(p["pos"][1] - py) > PRESS_EPS:
        return False
    from . import select_2d
    select_2d.set_key_state(p["state"])
    return True


class ALLSET_OT_graph_shift_press(bpy.types.Operator):
    """Shift+press on a selected key: remember the key selection for a Shift+drag that moves the keys"""
    bl_idname = "allset.graph_shift_press"
    bl_label = "Shift Press on Keys"
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        _SHIFT_PRESS.pop("press", None)
        if not _graph_window(context):
            return {'PASS_THROUGH'}
        region = context.region
        x, y = event.mouse_x - region.x, event.mouse_y - region.y
        if near_selected_key(context, x, y):
            from . import select_2d
            _SHIFT_PRESS["press"] = {"state": select_2d.key_state(), "pos": (x, y),
                                     "area": context.area.as_pointer()}
        return {'PASS_THROUGH'}


# --- Graph Editor key tools (w / e / r) and plain middle drags -----------------------------------------------------

def key_tool(context):
    return getattr(context.window_manager, "allset_graph_key_tool", 'MOVE')


def unconstrained(context):
    from .. import preferences
    try:
        return bool(preferences.get(context).graph_unconstrained_drag)
    except KeyError:
        return True


def _tag_headers(context):
    for area in context.screen.areas if context.screen else ():
        if area.type == 'GRAPH_EDITOR':
            area.tag_redraw()


class ALLSET_OT_graph_key_tool(bpy.types.Operator):
    """Pick what a middle-mouse drag does to the selected keys: move, turn their tangents or scale them
    (w / e / r in the Graph Editor, like Maya)"""
    bl_idname = "allset.graph_key_tool"
    bl_label = "Graph Editor Key Tool"
    bl_options = {'INTERNAL'}

    tool: EnumProperty(items=TOOLS, name="Tool", options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        area = context.area
        return area is None or area.type == 'GRAPH_EDITOR'   # scripts may run it without an editor

    def execute(self, context):
        context.window_manager.allset_graph_key_tool = self.tool
        from .. import results
        results.result(self, next(label for k, label, _d in TOOLS if k == self.tool) + " Tool")
        _tag_headers(context)
        return {'FINISHED'}


class ALLSET_OT_graph_key_drag(bpy.types.Operator):
    """Middle-mouse drag in the Graph Editor: move / turn / scale the selected keys with the current key tool,
    counted from the press"""
    bl_idname = "allset.graph_key_drag"
    bl_label = "Drag Keys"
    bl_options = {'UNDO', 'INTERNAL'}

    axis: BoolProperty(options={'SKIP_SAVE', 'HIDDEN'})     # along time or value only (Shift)

    def invoke(self, context, event):
        if not _graph_window(context):
            return {'PASS_THROUGH'}
        self._keys = KeySet(context, key_tool(context))
        if not self._keys:
            if self._keys.held:
                return {'CANCELLED'}        # locked keys stay
            # nothing to drag: Blender's own drag (selected handles) still runs, and the press may be on a scroll bar;
            # ``ALLSET_OT_graph_move_snap`` says so when a drag follows
            return {'PASS_THROUGH'}
        region = self._region = context.region
        self._press = (event.mouse_x - region.x, event.mouse_y - region.y)
        self._tool = key_tool(context)
        if self._tool == 'REGION':
            self._tool = 'MOVE'                 # the Region Keys tool's middle drag moves the keys
        self._lock = self.axis or (not unconstrained(context) and self._tool != 'ROTATE')
        self._handles = None                    # the picked tangent handles of other keys go along (Maya)
        if self._tool == 'MOVE' and not self.axis:
            from . import graph_handle_drag
            self._handles = graph_handle_drag.picked_drag(context) or None
        self._axis = None
        self._origin = self._press
        self._moved = False
        self._snap = time_snap_on(context.scene)
        v2d = region.view2d
        x0, y0 = v2d.view_to_region(0.0, 0.0, clip=False)
        x1, y1 = v2d.view_to_region(1.0, 1.0, clip=False)
        self._px_frame = (x1 - x0) or 1.0
        self._px_value = (y1 - y0) or 1.0
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _view(self, x, y):
        return self._region.view2d.region_to_view(x, y)

    def _update(self, x, y):
        if self._lock and self._axis is None:
            self._axis = decide(x - self._press[0], y - self._press[1])
            if self._axis is None:
                return False
            if self._tool == 'MOVE':
                self._origin = (x, y)               # like Shift: the deciding move itself is dropped
                return False
        if self._tool == 'MOVE':
            t0, v0 = self._view(*self._origin)
            t1, v1 = self._view(x, y)
            dt, dv = t1 - t0, v1 - v0
            if self._axis == 'TIME':
                dv = 0.0
            elif self._axis == 'VALUE':
                dt = 0.0
            self._keys.apply(dt, dv, self._snap, time_axis=self._axis != 'VALUE')
            if self._handles:
                self._handles.apply(0.0 if self._axis == 'VALUE' else x - self._origin[0],
                                    0.0 if self._axis == 'TIME' else y - self._origin[1])
        elif self._tool == 'SCALE':
            sx = scale_factor(x - self._press[0])
            sy = scale_factor(y - self._press[1])
            if self._axis == 'TIME':
                sy = 1.0
            elif self._axis == 'VALUE':
                sx = 1.0
            self._keys.apply_scale(self._view(*self._press), sx, sy, self._snap)
        else:
            self._keys.apply_rotate(rotate_angle(x - self._press[0], y - self._press[1]),
                                    self._px_frame, self._px_value)
        return True

    def modal(self, context, event):
        if drag_cancelled(event):
            self._keys.restore()
            self._keys.finish()
            if self._handles:
                self._handles.restore()
            _redraw(context)
            return {'CANCELLED'}
        if event.type in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'}:
            if self._update(event.mouse_x - self._region.x, event.mouse_y - self._region.y):
                self._moved = True
                _redraw(context)
            return {'RUNNING_MODAL'}
        if event.type == 'MIDDLEMOUSE' and event.value == 'RELEASE':
            if not self._moved:
                return {'CANCELLED'}
            self._keys.finish()
            if self._handles:
                self._handles.finish()
            _redraw(context)
            return {'FINISHED'}
        return {'RUNNING_MODAL'}


# --- Blender's own key moves: drop the fraction when time snap is on ------------------------------------------

_PENDING = {}


def drop_fractions(fcurves):
    """Selected keys of these curves onto whole frames (handles move along); returns how many keys moved."""
    n = 0
    for fc in fcurves:
        hit = 0
        for kp in fc.keyframe_points:
            if not kp.select_control_point:
                continue
            x = whole_frame(kp.co.x)
            d = x - kp.co.x
            if abs(d) > 1e-9:
                kp.co.x = x
                kp.handle_left.x += d
                kp.handle_right.x += d
                hit += 1
        if hit:
            fc.update()
            fc.id_data.update_tag()
        n += hit
    return n


def whole_frame_steps(fcurves, press):
    """Maya's Dope Sheet key move, time snap on or off: the selected keys of each curve end a whole number of frames
    from where they were at the press (``press``: {curve pointer: its first selected key's time then}), a fraction
    kept (10.3 goes to 14.3), and replace an other key they land on. Returns how many curves changed."""
    from .time_range import clashes
    n = 0
    for fc in fcurves:
        t0 = press.get(fc.as_pointer())
        pts = fc.keyframe_points
        picked = [i for i, kp in enumerate(pts) if kp.select_control_point]
        if t0 is None or not picked:
            continue
        delta = pts[picked[0]].co.x - t0
        shift = math.floor(delta + 0.5) - delta
        if abs(shift) < SAME_TIME:
            continue                    # Blender's time snap moved them by whole frames and merged them already
        for i in picked:
            kp = pts[i]
            kp.co.x += shift
            kp.handle_left.x += shift
            kp.handle_right.x += shift
        for i in clashes([kp.co.x for kp in pts], picked, 2.0 * SAME_TIME):
            pts.remove(pts[i], fast=True)
        fc.update()
        fc.id_data.update_tag()
        n += 1
    return n


def _dope_window(context):
    space, region = getattr(context, "space_data", None), getattr(context, "region", None)
    return (space is not None and space.type == 'DOPESHEET_EDITOR' and region is not None
            and region.type == 'WINDOW')


def watch_move(context):
    """Before Blender's key move starts: the Graph Editor with Maya's time snap on (the moved keys land on whole
    frames, ``drop_fractions``) and every Dope Sheet move (whole-frame steps, ``whole_frame_steps``) are finished
    when the move ends. Every Dope Sheet move entry calls this (the W / left / middle drags, the Move Tool button
    and menu item, the locked-layer drag). False when there is nothing to watch."""
    if _graph_window(context):
        if not time_snap_on(context.scene):
            return False
        dope = None
    elif _dope_window(context):
        dope = {}
    else:
        return False
    curves = [fc for fc in (getattr(context, "editable_fcurves", None) or ())
              if any(kp.select_control_point for kp in fc.keyframe_points)]
    if not curves:
        return False
    if dope is not None:
        for fc in curves:
            dope[fc.as_pointer()] = next(kp.co.x for kp in fc.keyframe_points if kp.select_control_point)
    wm = context.window_manager
    _PENDING["move"] = {"curves": curves, "last": wm.operators[-1].as_pointer() if len(wm.operators) else 0,
                        "started": False, "ticks": 0, "window": context.window.as_pointer(), "dope": dope}
    if not bpy.app.timers.is_registered(_finish_move):
        bpy.app.timers.register(_finish_move, first_interval=0.02)
    return True


def _transform_running(wm):
    return any(op.bl_idname.startswith("TRANSFORM_OT") for w in wm.windows for op in live_refs.running_modals(w))


def _finish_move():
    p = _PENDING.get("move")
    if p is None:
        return None
    wm = bpy.context.window_manager
    if not p["started"]:
        last = wm.operators[-1].as_pointer() if len(wm.operators) else 0
        p["started"] = _transform_running(wm) or last != p["last"]
        p["ticks"] += 1
        if not p["started"] and p["ticks"] < 40:
            return 0.02
    if _transform_running(wm):
        return 0.02
    _PENDING.pop("move", None)
    last = wm.operators[-1] if len(wm.operators) else None
    if last is None or last.as_pointer() == p["last"] or not last.bl_idname.startswith("TRANSFORM_OT"):
        return None                                     # cancelled, or a marquee ran instead
    # a confirmed move: Maya drops the fraction even when the time delta rounds to 0 (nothing moved in Blender)
    moved = []
    for fc in p["curves"]:
        try:
            fc.keyframe_points
        except ReferenceError:
            continue
        moved.append(fc)
    dope = p.get("dope")
    if moved and (whole_frame_steps(moved, dope) if dope is not None else drop_fractions(moved)):
        win = p.get("window")
        windows = [w for w in wm.windows if w.as_pointer() == win] or list(wm.windows)
        if windows:
            with bpy.context.temp_override(window=windows[0]):
                if not _fold_into_move(moved, last.bl_label, dope is not None):
                    bpy.ops.ed.undo_push(message="Snap Keys To Frames")
                _redraw(bpy.context)
    return None


def _key_record(fcurves):
    """The keys of these curves by (action name, curve index in the action, data path, array index), or None when
    a curve doesn't belong to an action."""
    from .. import compat
    rec = []
    for fc in fcurves:
        act = fc.id_data
        if not isinstance(act, bpy.types.Action):
            return None
        index = next((i for i, f in enumerate(compat.action_fcurves(act)) if f == fc), None)
        if index is None:
            return None
        keys = [(tuple(kp.co), tuple(kp.handle_left), tuple(kp.handle_right), kp.handle_left_type,
                 kp.handle_right_type, kp.select_control_point, kp.select_left_handle, kp.select_right_handle,
                 kp.interpolation, kp.type, kp.easing)
                for kp in fc.keyframe_points]
        rec.append((act.name, index, fc.data_path, fc.array_index, keys))
    return rec


def _write_record(rec, resize=False):
    """Puts recorded keys back; False when a curve is missing or (without ``resize``) its key count differs (nothing
    is written then). ``resize``: a curve gets the recorded number of keys first (a Dope Sheet move replaced one)."""
    from .. import compat
    found = []
    for name, index, path, array_index, keys in rec:
        act = bpy.data.actions.get(name)
        fcs = compat.action_fcurves(act) if act is not None else []
        fc = fcs[index] if index < len(fcs) else None
        if fc is None or fc.data_path != path or fc.array_index != array_index:
            return False
        if len(fc.keyframe_points) != len(keys) and not resize:
            return False
        found.append((fc, keys))
    for fc, keys in found:
        pts = fc.keyframe_points
        while len(pts) > len(keys):
            pts.remove(pts[-1], fast=True)
        if len(pts) < len(keys):
            pts.add(len(keys) - len(pts))
        for kp, (co, hl, hr, tl, tr, sc, sl, sr, interp, ktype, easing) in zip(fc.keyframe_points, keys):
            kp.interpolation, kp.type, kp.easing = interp, ktype, easing
            kp.handle_left_type, kp.handle_right_type = tl, tr
            kp.co, kp.handle_left, kp.handle_right = co, hl, hr
            kp.select_control_point, kp.select_left_handle, kp.select_right_handle = sc, sl, sr
        fc.update()
        fc.id_data.update_tag()
    return True


def _fold_into_move(fcurves, label, dope=False):
    """The whole-frame clean-up becomes part of the move's own undo step: step back to before the move, write the
    final keys and push one step under the move's name. False (nothing changed) when that can't be done safely.
    ``dope``: a Dope Sheet move, whose clean-up may have replaced keys (the keys are written whatever their count)."""
    if bpy.context.mode not in {'OBJECT', 'POSE'}:     # edit-mode undo steps don't hold the keys
        return False
    rec = _key_record(fcurves)
    if not rec:
        return False
    try:
        if bpy.ops.ed.undo() != {'FINISHED'}:
            return False
    except RuntimeError:
        return False
    if _write_record(rec, resize=dope):
        bpy.ops.ed.undo_push(message=label or "Move")
        return True
    # the move merged keys: go forward to the move again and clean up in a step of its own
    try:
        bpy.ops.ed.redo()
    except RuntimeError:
        return True                                     # nothing sensible left to do
    curves = _record_curves(rec)
    if curves and not dope and drop_fractions(curves):
        bpy.ops.ed.undo_push(message="Snap Keys To Frames")
    return True


def _record_curves(rec):
    from .. import compat
    out = []
    for name, index, path, array_index, _keys in rec:
        act = bpy.data.actions.get(name)
        fcs = compat.action_fcurves(act) if act is not None else []
        fc = fcs[index] if index < len(fcs) else None
        if fc is not None and fc.data_path == path and fc.array_index == array_index:
            out.append(fc)
    return out


class ALLSET_OT_graph_move_snap(bpy.types.Operator):
    """Maya time snap for Blender's key moves: after the move, the moved keys land on whole frames"""
    bl_idname = "allset.graph_move_snap"
    bl_label = "Maya Time Snap"
    bl_options = {'INTERNAL'}

    scale: BoolProperty(options={'SKIP_SAVE', 'HIDDEN'})        # a key scale: its times stay as they are

    def invoke(self, context, event):
        # a left drag selects the key under the mouse and moves it
        if event.type != 'LEFTMOUSE' and _say_nothing_picked(self, context):
            return {'CANCELLED'}
        if not self.scale:
            watch_move(context)
        return {'PASS_THROUGH'}


class ALLSET_OT_dope_move_keys(bpy.types.Operator):
    """Move the selected keys in time by whole frames, or scale their times"""
    bl_idname = "allset.dope_move_keys"
    bl_label = "Move Keys"
    bl_options = {'INTERNAL'}

    scale: BoolProperty(name="Scale", options={'SKIP_SAVE', 'HIDDEN'})

    def invoke(self, context, event):
        from . import key_nodes
        if _say_nothing_picked(self, context):
            return {'CANCELLED'}
        with key_nodes.locks_held('KEYS'):
            if not self.scale:
                watch_move(context)
            try:
                return bpy.ops.transform.transform('INVOKE_DEFAULT', mode='TIME_SCALE' if self.scale
                                                   else 'TIME_TRANSLATE')
            except RuntimeError:
                return {'CANCELLED'}


class ALLSET_OT_locked_key_drag(bpy.types.Operator):
    """Blender's own drag of the selected keys, while keys of a locked animation layer are selected too: those stay"""
    bl_idname = "allset.locked_key_drag"
    bl_label = "Move Keys"
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        from . import graph_key_edits, key_nodes
        space = graph_key_edits._space(context)
        if space is None or not key_nodes.layer_keys_picked():
            return {'PASS_THROUGH'}
        with key_nodes.locks_held('KEYS'):
            try:
                if space.type == 'GRAPH_EDITOR':
                    bpy.ops.transform.translate('INVOKE_DEFAULT')
                else:
                    watch_move(context)
                    bpy.ops.transform.transform('INVOKE_DEFAULT', mode='TIME_TRANSLATE')
            except RuntimeError:
                return {'CANCELLED'}
        return {'FINISHED'}


classes = (ALLSET_OT_locked_key_drag, ALLSET_OT_graph_axis_drag, ALLSET_OT_graph_move_snap, ALLSET_OT_graph_shift_press,
           ALLSET_OT_graph_key_tool, ALLSET_OT_graph_key_drag, ALLSET_OT_dope_move_keys)


def register_props():
    bpy.types.WindowManager.allset_graph_key_tool = EnumProperty(
        items=TOOLS, name="Key Tool", default='MOVE',
        description="What a middle-mouse drag does to the selected keys in the Graph Editor")


def unregister_props():
    _SHIFT_PRESS.clear()
    if hasattr(bpy.types.WindowManager, "allset_graph_key_tool"):
        del bpy.types.WindowManager.allset_graph_key_tool


def unregister_timers():
    _PENDING.clear()
    if bpy.app.timers.is_registered(_finish_move):
        bpy.app.timers.unregister(_finish_move)
