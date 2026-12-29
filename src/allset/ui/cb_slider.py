# SPDX-License-Identifier: GPL-3.0-or-later
"""The virtual slider: a middle drag in a view changes the selected channels (translate along the axis as drawn,
rotate along the drag's first direction, other channels by step and speed).
Entry points: ALLSET_OT_cb_virtual_slider, slider_targets, slider_apply, drag_limit.
Related: cb_selection.py (arming), cb_values.py."""

import math

import bpy

from ..operators import auto_key

from .cb_nodes import constraint_turns, targets, translate_frame
from .cb_keys import (MAIN_BY_KEY, MODEL_PREFIX, channel_path, input_parts, is_constraint_key, is_hidden,
                      is_history_key, is_input_key, is_locked)
from .cb_values import (_non_euler_rot, channel_label, edited_as_shown, entry_kind, get_value, has_channel,
                        held_in_drag, input_owner, model_node, set_value, start_value, write_held)
from .cb_selection import _slider, _view3d_tool, selected_channels, slider_armed


# MMB slider: value change per pixel at speed Medium (a custom attribute moves 0.1 per px, like Maya).
SLIDER_STEP = {"LOC": 0.01, "ROT": math.radians(0.5), "SCALE": 0.01, "CUSTOM": 0.1, "SHAPE": 0.01, "INPUT": 0.01,
               "HISTORY": 0.01, "BLEND": 0.01, "MODEL": 0.01}
SPEEDS = (("SLOWEST", "Slowest", "x0.01", 0.01), ("SLOW", "Slow", "x0.1", 0.1),
          ("MEDIUM", "Medium", "x1", 1.0), ("FAST", "Fast", "x10", 10.0))
SPEED_FACTOR = {s[0]: s[3] for s in SPEEDS}


# --- MMB virtual slider ---------------------------------------------------------------------------

def slider_delta(dx, kind, speed=1.0, ctrl=False, shift=False, hyperbolic=False):
    from . import attribute_edit
    return attribute_edit.delta(dx, SLIDER_STEP[kind], speed, ctrl, shift, hyperbolic)


def slider_targets(context):
    """[(object, key)] the slider would change: selected numeric channels on targets."""
    out = []
    for key in selected_channels(context):
        if key in MAIN_BY_KEY and MAIN_BY_KEY[key][4] == "VIS":
            continue
        for ob in targets(context):
            if has_channel(ob, key) and not is_locked(ob, key) and not is_hidden(ob, key):
                value = get_value(ob, key)
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    continue
                if entry_kind(ob, key) in {None, 'ENUM'}:
                    continue     # an enum attribute (Maya's slider skips it)
                if key.startswith(MODEL_PREFIX):
                    from . import node_attributes
                    if not node_attributes.editable(model_node(ob, key), key.rsplit(':', 1)[1]):
                        continue
                out.append((ob, key))
    return out


def drag_limit(ob, key, value):
    """A dragged INPUTS value stays in the property's soft range, like Blender's own field drag (a Subdivision's
    Levels stops at 6; typing can go to the hard limit); a constraint's target weight stays at 0 or more."""
    if key.startswith(MODEL_PREFIX):
        node = model_node(ob, key)
        return node.descriptor(key.rsplit(':', 1)[1], soft=True).limit(value)
    if not is_input_key(key):
        return value
    owner = input_owner(ob, key)
    if is_constraint_key(key) and owner is not None:
        from ..operators import constrain_multi
        if constrain_multi.single_applies(owner, ob):
            return max(0.0, value)      # a Maya target weight: 0 or more (any weight above 0 = on the target)
    rna = owner.bl_rna.properties.get(input_parts(key)[2]) if owner is not None else None
    if rna is None or rna.type not in {'INT', 'FLOAT'}:
        return value
    return max(rna.soft_min, min(rna.soft_max, value))


ROT_DEG_PER_PX = 0.36     # degrees per px of a middle drag on a selected rotate channel (rotate_delta)
AXIS_MIN_SHARE = 0.15     # (kept for callers) share of the longest axis below which an axis counts as end-on
SCALE_PX = 180.0          # a selected scale channel grows by its value once per this many px along its axis


def node_axes(ob, key):
    """(world origin, world direction moved by one unit of the translate channel ``key``) of an object or pose
    bone, None for other channels."""
    path, index, kind = channel_path(key) if key in MAIN_BY_KEY else (None, -1, None)
    if kind != "LOC" or index < 0:
        return None
    from mathutils import Vector
    if isinstance(ob, bpy.types.PoseBone):
        arm = ob.id_data
        world = arm.matrix_world @ ob.matrix
        basis = ob.matrix_basis
    else:
        world, basis = ob.matrix_world, ob.matrix_basis
    try:
        parent = world.to_3x3() @ basis.to_3x3().inverted()
    except ValueError:
        return None
    axis = Vector((0.0, 0.0, 0.0))
    axis[index] = 1.0
    if constraint_turns(ob):
        parent = translate_frame(ob)        # the turn its constraint gives it is not above it
    return world.translation.copy(), parent @ axis


def scale_axes(ob, key):
    """(world origin, unit world direction) of the scale channel ``key`` of an object: its own axis, the way the
    Scale manipulator draws it. None for other channels and for joints."""
    _path, index, kind = channel_path(key) if key in MAIN_BY_KEY else (None, -1, None)
    if kind != "SCALE" or index < 0 or not isinstance(ob, bpy.types.Object):
        return None
    axis = ob.matrix_world.to_3x3().col[index].copy()
    return (ob.matrix_world.translation.copy(), axis.normalized()) if axis.length > 1e-12 else None


def screen_axis(region, rv3d, origin, direction):
    """Region px moved per unit along ``direction`` at ``origin`` (None when it can't be projected)."""
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    eps = 1e-3
    a = location_3d_to_region_2d(region, rv3d, origin)
    b = location_3d_to_region_2d(region, rv3d, origin + direction * eps)
    if a is None or b is None:
        return None
    return (b - a) / eps


def projected_delta(axis_px, dx, dy, px_per_unit=None):
    """Units along an axis for a mouse move (dx, dy), like dragging that axis of the Move manipulator (vertical moves
    count): the move counted along the axis's screen direction ``axis_px`` (px per unit), turned into units at
    ``px_per_unit`` px per unit (Maya: a length across the view at the node, so an axis leaning away from the view
    moves as far as one across it; default the axis's own px per unit, the same in an orthographic view). An axis seen
    end-on doesn't move."""
    ax, ay = axis_px
    n = math.hypot(ax, ay)
    if n <= 0.0:
        return 0.0
    return (dx * ax + dy * ay) / n / (px_per_unit or n)


def scale_factor(axis_px, dx, dy, ui_scale=1.0):
    """Factor of a selected scale channel for a mouse move (dx, dy), like dragging that axis of the Scale manipulator:
    the move counted along the axis's screen direction, the value once more per ``SCALE_PX`` px (left = less). An axis
    seen end-on doesn't scale."""
    ax, ay = axis_px
    n = math.hypot(ax, ay)
    if n <= 0.0:
        return 1.0
    return 1.0 + (dx * ax + dy * ay) / n / (SCALE_PX * ui_scale)


def rotate_delta(dx, dy, tangent=None, direction=None):
    """Radians for a mouse move (dx, dy) from the press point on a selected rotate channel, like a middle drag with
    that axis of the Rotate manipulator: 0.36 degrees per px counted along the drag's first direction ``direction``
    (moves across it don't count, back to the press point = no change), plus when that direction goes the way the
    node turns on screen for a plus change (``tangent``, rotate_tangent), minus otherwise. Without a tangent:
    right and down turn it up, left and up down."""
    if tangent is None:
        return math.radians(ROT_DEG_PER_PX) * (dx - dy)
    if direction is None:
        return 0.0
    ux, uy = direction
    return math.radians(ROT_DEG_PER_PX) * rotate_sign(tangent, direction) * (dx * ux + dy * uy)


def rotate_sign(tangent, direction):
    """+1 when a drag in ``direction`` (region px, y up) goes with ``tangent``, -1 against it, 0 with no tangent. A
    drag square to the tangent counts as if the tangent were turned a little clockwise on screen."""
    tx, ty = tangent
    if tx == 0.0 and ty == 0.0:
        return 0
    ux, uy = direction
    dot = ux * tx + uy * ty
    if abs(dot) < 1e-6 * math.hypot(tx, ty):
        dot = ux * ty - uy * tx
    return 1 if dot > 0.0 else -1 if dot < 0.0 else 0


ROT_NEAR_PX = 6.0         # a press closer than this to the node (or to an axis seen edge-on) uses the axis' turn
ROT_LOCK_PX = 3.0         # the drag's direction is taken once the mouse is this far from the press point


def rotate_axis(ob, key, eps=1e-3):
    """(world centre, unit world axis) that a plus change of the rotate channel ``key`` of an object or joint turns
    it about (Euler order, parent and joint orient included), None when it can't be told. The channel is written
    and put back without the Channel Box's write hooks."""
    from . import cb_values
    is_pose = isinstance(ob, bpy.types.PoseBone)
    try:
        world = (ob.id_data.matrix_world @ ob.matrix) if is_pose else ob.matrix_world.copy()
        saved = {n: tuple(getattr(ob, n)) for n in ("rotation_euler", "rotation_quaternion", "rotation_axis_angle",
                                                    "location", "scale")}
        mode = ob.rotation_mode
        shown = {k: start_value(ob, k) for k in ("rx", "ry", "rz") if edited_as_shown(ob, k)}
        hooks = cb_values.WRITE_HOOKS[:]
        cb_values.WRITE_HOOKS[:] = []
        try:
            for k, value in shown.items():          # a constrained node turns about the axes of the Rotate it shows
                set_value(ob, k, value)
            basis0 = ob.matrix_basis.copy()
            set_value(ob, key, get_value(ob, key) + eps)
            basis1 = ob.matrix_basis.copy()
        finally:
            cb_values.WRITE_HOOKS[:] = hooks
            ob.rotation_mode = mode
            for n, v in saved.items():
                setattr(ob, n, v)
        moved = world @ basis0.inverted() @ basis1
    except (ValueError, AttributeError, TypeError, KeyError, RuntimeError):
        return None
    turn = moved.to_3x3().normalized().to_quaternion() @ world.to_3x3().normalized().to_quaternion().inverted()
    axis, angle = turn.to_axis_angle()
    if angle < 1e-9 or axis.length < 1e-9:
        return None
    if angle > math.pi:
        axis = -axis
    return world.translation.copy(), axis.normalized()


def rotate_tangent(region, rv3d, centre, axis, mouse):
    """Region px a point under the press point ``mouse`` (region px) moves per radian of a plus turn about ``axis``
    through ``centre`` (the point taken on the view plane through the centre). A press near the centre, or an axis
    lying in the view, uses the turn of the point on the ring nearest the viewer instead; (0, 0) for an axis that
    faces the view there."""
    from bpy_extras.view3d_utils import location_3d_to_region_2d, region_2d_to_location_3d
    from mathutils import Vector
    c2 = location_3d_to_region_2d(region, rv3d, centre)
    if c2 is None:
        return 0.0, 0.0
    p = region_2d_to_location_3d(region, rv3d, Vector(mouse), centre)
    t = screen_axis(region, rv3d, centre, axis.cross(p - centre)) if p is not None else None
    if t is None or t.length < ROT_NEAR_PX:
        toward = rv3d.view_rotation @ Vector((0.0, 0.0, 1.0))
        across = screen_axis(region, rv3d, centre, rv3d.view_rotation @ Vector((1.0, 0.0, 0.0)))
        t = screen_axis(region, rv3d, centre, axis.cross(toward))
        if t is None or across is None or t.length < 1e-3 * across.length:
            return 0.0, 0.0
    return t.x, t.y


def slider_apply(starts, dx, speed=1.0, ctrl=False, shift=False, hyperbolic=False):
    """starts: {(ob, key): start value}. Sets each to start + delta."""
    for (ob, key), start in starts.items():
        kind = channel_path(key)[2]
        set_value(ob, key, drag_limit(ob, key, start + slider_delta(dx, kind, speed, ctrl, shift, hyperbolic)))


def _unit_dirs(direction):
    """``direction`` and two directions of the same length square to it (to tell an end-on axis)."""
    from mathutils import Vector
    n = direction.normalized()
    side = n.orthogonal().normalized()
    return [direction, side * direction.length, n.cross(side) * direction.length]


class ALLSET_OT_cb_virtual_slider(bpy.types.Operator):
    """MMB-drag in the viewport changes the channels selected in the Channel Box"""
    bl_idname = "allset.cb_virtual_slider"
    bl_label = "Channel Box Virtual Slider"
    bl_options = {'REGISTER', 'GRAB_CURSOR', 'BLOCKING'}

    def invoke(self, context, event):
        from . import attribute_edit
        from .. import preferences
        if (_slider['armed'] and _view3d_tool(context) == _slider['tool']
                and preferences.get(context).cb_manipulators == 'NONE'):
            return {'CANCELLED'}
        if context.mode not in {'OBJECT', 'POSE', 'EDIT_MESH'} or not slider_armed(context):
            return self._pass(context, event)  # another tool was picked after the channels: its own middle drag
        pairs = slider_targets(context)
        if context.mode == 'EDIT_MESH':
            pairs = [(ob, key) for ob, key in pairs if key.startswith(MODEL_PREFIX)]
        if not pairs:
            return self._pass(context, event)  # let the tool's MMB drag run
        if attribute_edit.busy(context):
            return {'PASS_THROUGH'}
        self._starts = {(ob, key): start_value(ob, key) for ob, key in pairs}
        self._held = held_in_drag(self._starts)
        self._nodes = {ob: model_node(ob, key) for ob, key in pairs if key.startswith(MODEL_PREFIX)}
        self._node_starts = {ob: dict(node.params) for ob, node in self._nodes.items()}
        self._drags = {}
        self._axes = {}
        self._dx = self._dy = 0
        self._dir = None
        self._last = event.mouse_x, event.mouse_y
        self._scene, self._frame = context.scene, context.scene.frame_current
        self._object = context.active_object
        self._leads = [n for n in (context.active_object, getattr(context, "active_pose_bone", None)) if n is not None]
        self._window = context.window.as_pointer()
        self._mode = context.mode
        self._tool = _view3d_tool(context)
        region, rv3d = context.region, context.region_data
        from mathutils import Vector
        for ob, key in pairs:
            kind = channel_path(key)[2]
            if key.startswith(MODEL_PREFIX):
                descriptor = self._nodes[ob].descriptor(channel_path(key)[0], soft=True)
            else:
                descriptor = attribute_edit.Field(entry_kind(ob, key), SLIDER_STEP[kind])
            self._drags[(ob, key)] = attribute_edit.Drag(self._starts[(ob, key)], descriptor)
            if rv3d is None or context.area.type != 'VIEW_3D':
                continue
            if kind == "ROT" and not _non_euler_rot(ob, kind):
                found = rotate_axis(ob, key)
                tangent = (rotate_tangent(region, rv3d, found[0], found[1], (event.mouse_region_x,
                                                                             event.mouse_region_y))
                           if found is not None else None)
                self._axes[(ob, key)] = ("ROT", tangent)
                continue
            axes = scale_axes(ob, key) if kind == "SCALE" else node_axes(ob, key)
            if axes is None:
                continue
            px = screen_axis(region, rv3d, *axes)
            # a length across the view at the node: px per unit of a channel whose axis lies in the view
            across = screen_axis(region, rv3d, axes[0], rv3d.view_rotation @ Vector((axes[1].length, 0.0, 0.0)))
            if px is None or across is None:
                continue
            if px.length < 1e-4 * across.length:
                px.x = px.y = 0.0                       # seen end-on: Maya's drag doesn't move it
            self._axes[(ob, key)] = ("SCALE", px.x, px.y) if kind == "SCALE" else (px.x, px.y, across.length)
        if not attribute_edit.claim(context, self):
            return {'CANCELLED'}
        self._finished = False
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _rot_sign(self, pair, tangent):
        """(tangent, direction) for rotate_delta: the tangent of the lead's same channel (one manipulator turns every
        selected node the same way), a pair's own when the lead has none."""
        if tangent is None:
            return None, None
        lead = next((p for p in self._starts if p[1] == pair[1] and p[0] in self._leads
                     and isinstance(self._axes.get(p), tuple) and self._axes[p][0] == "ROT"
                     and self._axes[p][1] is not None), None)
        return (self._axes[lead][1] if lead is not None else tangent), self._dir

    @staticmethod
    def _pass(context, event):
        """No channel to drive: the In-View Editor's row drag where the view shows one (it runs as its own modal;
        CANCELLED ends this one without an undo step), else the event goes on to the tool's middle drag."""
        from . import in_view
        return {'CANCELLED'} if in_view.mmb_drag(context, event) else {'PASS_THROUGH'}

    def _header(self, context, text):
        if context.area:
            context.area.header_text_set(text)

    def _finish(self, context, cancel=False):
        from . import attribute_edit
        if getattr(self, '_finished', True):
            return {'CANCELLED'}
        self._finished = True
        changed = False
        histories = {}
        written = set()
        try:
            if not cancel:
                changed = any(value != self._starts[pair] for pair, value in self._held.items())
                written = write_held(self._held, self._starts)
            for ob, node in self._nodes.items():
                if node.valid():
                    if cancel:
                        node.preview(context, self._node_starts[ob])
                    node_changed = node.params != self._node_starts[ob]
                    changed |= node_changed
                    if not cancel and node_changed:
                        node.commit(context, node.params)
                    node.finish()
            for (ob, key), start in self._starts.items():
                if key.startswith(MODEL_PREFIX):
                    continue
                try:
                    if (ob, key) in self._held:
                        if (ob, key) in written:
                            auto_key.key_channels(ob, [key], context.scene)
                        continue
                    changed |= get_value(ob, key) != start
                    if cancel:
                        set_value(ob, key, start)
                    elif get_value(ob, key) != start:
                        if is_history_key(key):
                            histories.setdefault(ob, []).append(key)
                        else:
                            auto_key.key_channels(ob, [key], context.scene)
                except (ReferenceError, RuntimeError, AttributeError):
                    pass
            from . import channel_box
            for ob, keys in histories.items():      # the creation node's writer: write hooks, Auto Key
                try:
                    channel_box.write_history_keys(ob, keys, context)
                except (ReferenceError, RuntimeError, ValueError):
                    pass
        finally:
            self._header(context, None)
            attribute_edit.release(self._window, self)
        if not cancel and changed:
            from .. import undo_steps
            undo_steps.push('Edit Channel Attributes')
        return {'CANCELLED'} if cancel or not changed else {'FINISHED'}

    def modal(self, context, event):
        try:
            if (context.scene != self._scene or context.scene.frame_current != self._frame
                    or context.active_object != self._object or context.mode != self._mode
                    or _view3d_tool(context) != self._tool):
                return self._finish(context, cancel=True)
            if event.type == 'MOUSEMOVE':
                sx, sy = event.mouse_x-self._last[0], event.mouse_y-self._last[1]
                self._last = event.mouse_x, event.mouse_y
                if context.region and abs(sx) > context.region.width//2:
                    sx = 0
                if context.region and abs(sy) > context.region.height//2:
                    sy = 0
                self._dx += sx
                self._dy += sy
                if self._dir is None and math.hypot(self._dx, self._dy) >= ROT_LOCK_PX:
                    n = math.hypot(self._dx, self._dy)
                    self._dir = (self._dx / n, self._dy / n)      # the first direction of the drag (rotate)
                from .. import preferences
                prefs = preferences.get(context)
                pending = {ob: dict(node.params) for ob, node in self._nodes.items()}
                for pair, start in self._starts.items():
                    ob, key = pair
                    how = self._axes.get(pair)
                    if how is not None and how[0] == "ROT":
                        value = start+rotate_delta(self._dx, self._dy, *self._rot_sign(pair, how[1]))
                    elif how is not None and how[0] == "SCALE":
                        value = start*scale_factor(how[1:], self._dx, self._dy,
                                                   context.preferences.system.ui_scale or 1.0)
                    elif how is not None:
                        value = start+projected_delta(how[:2], self._dx, self._dy, how[2])
                    else:
                        value = self._drags[pair].move(sx/(context.preferences.system.ui_scale or 1.0),
                                                      SPEED_FACTOR[prefs.cb_speed], event.ctrl,
                                                      event.shift, prefs.cb_hyperbolic)
                        value = drag_limit(ob, key, value)
                    if key.startswith(MODEL_PREFIX):
                        pending[ob][channel_path(key)[0]] = value
                    elif pair in self._held:
                        self._held[pair] = value
                    elif get_value(ob, key) != value:
                        set_value(ob, key, value)
                for ob, params in pending.items():
                    if self._nodes[ob].params != params:
                        self._nodes[ob].preview(context, params)
                ob, key = next(iter(self._starts))
                self._header(context, f"{channel_label(key)}: "
                                      f"{self._held.get((ob, key), get_value(ob, key)):.3f}")
                context.area.tag_redraw()
            elif event.type == 'MIDDLEMOUSE' and event.value == 'RELEASE':
                return self._finish(context)
            elif event.type in {'ESC', 'RIGHTMOUSE', 'WINDOW_DEACTIVATE'}:
                return self._finish(context, cancel=True)
            elif event.value == 'PRESS' and event.type in {'Q', 'W', 'E', 'R', 'T', 'Z'}:
                self._finish(context, cancel=True)
                return {'CANCELLED', 'PASS_THROUGH'}
        except (ReferenceError, RuntimeError, AttributeError, TypeError, ValueError) as error:
            self.report({'WARNING'}, str(error))
            return self._finish(context, cancel=True)
        return {'RUNNING_MODAL'}

    def cancel(self, context):
        self._finish(context, cancel=True)
