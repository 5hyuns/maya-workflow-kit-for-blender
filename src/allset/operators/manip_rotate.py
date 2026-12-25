# SPDX-License-Identifier: GPL-3.0-or-later
"""The Rotate manipulator's ring drag, run by the kit so that nothing but the manipulator is drawn, like the Move
drag (#601, #623).

Blender's ``transform.rotate`` draws a long line through the pivot along the rotation axis (and a dashed line to the
cursor) for as long as a constrained rotation runs, and takes every key while it runs. Maya draws only the
manipulator. ``allset.manip_rotate`` turns the selection itself about the ring's axis, like Maya: a left drag by the
angle about the axis between the points of the manipulator's sphere under the press and under the mouse (the point
of a ring stays under the mouse that follows it; a ring seen face on turns by the angle the mouse goes round the
pivot), a middle drag by the length of the mouse move (``middle_turn``); a tenth while Shift is held; applied with
``transform.rotate`` EXEC from the saved state (no undo step until the release).

- J (step snap, or the Status Line step snap / Ctrl inverting it, as in Blender's rotate) rounds the angle to the
  rotate step; pressed or released during the drag it takes effect at once;
- a press with another snap kind on (points, edges, grid, ...) runs Blender's rotate from the start, and any other key
  or button during the drag hands the drag on to Blender's interactive rotate from where the selection is;
- the release registers one ``transform.rotate`` (one undo step, the active handle and G repeat read it).
It runs in object mode and in the edit modes of meshes, curves, surfaces and lattices; elsewhere Blender's rotate
runs, as before.
"""

import math

import bpy
from bpy_extras import view3d_utils
from mathutils import Matrix, Quaternion, Vector

from . import group, manip_move, manip_scale

PRECISION = 0.1             # Shift: a tenth of the mouse turn (Blender's precision)
TRACKBALL_OP = [None]       # the transform.rotate a trackball drag registered (its op pointer)


def sweep(prev, cur, center):
    """Angle the mouse turned around ``center`` from ``prev`` to ``cur`` (screen points), with Blender's rotate sign
    (counter-clockwise on screen is negative); None when either point is on the centre."""
    a = Vector((prev[0] - center[0], prev[1] - center[1]))
    b = Vector((cur[0] - center[0], cur[1] - center[1]))
    if a.length < 1e-6 or b.length < 1e-6:
        return None
    a.normalize()
    b.normalize()
    d = math.acos(max(-1.0, min(1.0, a.dot(b))))
    return -d if a.x * b.y - a.y * b.x > 0.0 else d


def sphere_point(region, rv3d, center, radius, mouse):
    """The point of the manipulator's sphere (``radius`` round ``center``, world) under the region position
    ``mouse``, as an offset from ``center``: where the view ray meets its front, or, when the ray passes outside it,
    the point of its outline nearest the ray. None when the view gives no ray."""
    origin = view3d_utils.region_2d_to_origin_3d(region, rv3d, mouse)
    direction = view3d_utils.region_2d_to_vector_3d(region, rv3d, mouse)
    if origin is None or direction is None or direction.length < 1e-12:
        return None
    direction = direction.normalized()
    oc = origin - center
    b = oc.dot(direction)
    disc = b * b - (oc.dot(oc) - radius * radius)
    if disc >= 0.0:
        return oc + direction * (-b - math.sqrt(disc))
    p = oc - direction * b                      # the point of the ray nearest the centre
    return p.normalized() * radius if p.length > 1e-12 else None


def ring_turn(prev, cur, axis):
    """Right-handed angle about ``axis`` from sphere point ``prev`` to ``cur`` (offsets from the centre); None when
    either lies on the axis."""
    axis = axis.normalized()
    a = prev - axis * prev.dot(axis)
    b = cur - axis * cur.dot(axis)
    if a.length < 1e-9 or b.length < 1e-9:
        return None
    return math.atan2(a.cross(b).dot(axis), a.dot(b))


MIDDLE_DEG_PER_PX = 0.36   # the middle drag with an active ring: degrees per pixel of mouse travel


def middle_turn(prev, cur):
    """Right-handed turn about the active ring's axis for a middle drag pressed at window point ``prev`` with the
    mouse now at ``cur``, like Maya: the length of the move from the press at a fixed rate, positive when it goes
    mostly right or down, negative when mostly left or up (as far across as up or down counts as up or down); the
    same in every view, at every manipulator size and distance."""
    dx, dy = cur[0] - prev[0], cur[1] - prev[1]
    length = math.hypot(dx, dy)
    if length < 1e-9:
        return 0.0
    sign = (1.0 if dx > 0 else -1.0) if abs(dx) > abs(dy) else (1.0 if dy < 0 else -1.0)    # window y goes up
    return sign * math.radians(MIDDLE_DEG_PER_PX) * length


def ring_radius(context, center):
    """World radius of the Rotate manipulator's rings at ``center`` (their size on screen at the pivot's depth)."""
    from ..ui import manipulator
    region, rv3d = context.region, context.region_data
    prefs = context.preferences
    px_r = (manipulator.ARROW_PX * prefs.view.gizmo_size / 75.0 * (prefs.system.ui_scale or 1.0)
            * manipulator.SIZE[0] * manipulator.ROTATE_RING_R)
    c2d = view3d_utils.location_3d_to_region_2d(region, rv3d, center)
    if c2d is None:
        return None
    w = view3d_utils.region_2d_to_location_3d(region, rv3d, c2d + Vector((1.0, 0.0)), center)
    return (w - center).length * px_r


def facing(rv3d, center, axis):
    """True when ``axis`` points towards the viewer at ``center`` (Blender's rotate then turns the other way)."""
    view = rv3d.view_matrix.inverted()
    if rv3d.is_perspective:
        vec = view.translation - center
    else:
        vec = view.col[2].to_3d()
    return axis.dot(vec) > 0.0


def snap_kinds(ts, ctrl=False):
    """The snapping a Rotate drag does now (``snap_align.tool_snap_kinds``): {"step"} or an empty set, like Maya the
    grid / curve / point snaps don't turn a rotation."""
    from . import snap_align
    return snap_align.tool_snap_kinds(ts, 'ROTATE', ctrl)


def step_angle(angle, step, mode='RELATIVE', start=0.0):
    """The turn ``angle`` of a stepped Rotate drag, the one rule for every Rotate step: like Maya, Relative (the
    Rotate tool's snap relative on) rounds the turn to whole ``step``s; Absolute rounds the value reached,
    ``start + angle``, to a whole step and returns the turn that gets there."""
    if step <= 0.0:
        return angle
    if mode == 'ABSOLUTE':
        return round((start + angle) / step) * step - start
    return round(angle / step) * step


def start_angle(context, ring):
    """The value an Absolute step puts on whole steps for a drag of the ``ring`` ('X' / 'Y' / 'Z') ring: the active
    object's rotate channel of that letter, whatever the axis setting (Object, World, Gimbal) and also when its
    components are rotated, like Maya (the turn is stepped so that channel + turn lands on a whole step); 0 when the
    object has no Euler rotation."""
    ob = context.active_object
    if ob is None or ob.rotation_mode not in ('XYZ', 'XZY', 'YXZ', 'YZX', 'ZXY', 'ZYX'):
        return 0.0
    if context.mode == 'OBJECT' and not ob.select_get():
        return 0.0
    return ob.rotation_euler['XYZ'.index(ring)]


class ALLSET_OT_manip_rotate(bpy.types.Operator):
    """Drag a Rotate manipulator ring: only the manipulator is drawn and J during the drag steps the angle, like
    Maya"""
    bl_idname = "allset.manip_rotate"
    bl_label = "Rotate Manipulator Drag"
    bl_options = {'INTERNAL'}

    orient_axis: bpy.props.EnumProperty(items=[(a, a, "") for a in 'XYZ'], default='Z', options={'SKIP_SAVE'})
    # the ring's own transform.rotate settings (ui/manipulator.py _bind_ops), used as they are by the transform
    constraint_axis: bpy.props.BoolVectorProperty(size=3, options={'SKIP_SAVE'})
    orient_type: bpy.props.StringProperty(default="", options={'SKIP_SAVE'})
    orient_matrix_type: bpy.props.StringProperty(default="", options={'SKIP_SAVE'})
    orient_matrix: bpy.props.FloatVectorProperty(size=(3, 3), subtype='MATRIX', options={'SKIP_SAVE'})
    release_confirm: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    ctrl_kept: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})
    button: bpy.props.EnumProperty(items=(('LEFTMOUSE', "Left", ""), ('MIDDLEMOUSE', "Middle", "")),
                                   default='LEFTMOUSE', options={'SKIP_SAVE'})
    # the free rotate inside the rings: the turn that takes the sphere point under the press to the one under the mouse
    trackball: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.area is not None and context.area.type == 'VIEW_3D'

    def _matrix(self):
        """The ring's orient_matrix (identity when none was given)."""
        m = Matrix(self.orient_matrix)
        return m if any(any(row) for row in m) else Matrix.Identity(3)

    def _kwargs(self):
        if getattr(self, "trackball", False):
            axis = getattr(self, "_tb_axis", None) or Vector((0.0, 0.0, 1.0))
            frame = axis.normalized().to_track_quat('Z', 'Y').to_matrix()
            return {"orient_axis": 'Z', "constraint_axis": (False, False, True), "orient_type": 'GLOBAL',
                    "orient_matrix": frame, "orient_matrix_type": 'GLOBAL'}
        kw = {"orient_axis": self.orient_axis, "constraint_axis": tuple(self.constraint_axis)}
        if self.orient_type:
            kw["orient_type"] = self.orient_type
            kw["orient_matrix"] = self._matrix()
            kw["orient_matrix_type"] = self.orient_matrix_type or 'GLOBAL'
        return kw

    def _blender(self, context, ctrl_kept=False):
        """Blender's interactive rotate with this ring's settings (from the current mouse and selection)."""
        kw = self._kwargs()
        kw["release_confirm"] = self.release_confirm

        def start():
            if self.trackball:
                return bpy.ops.transform.trackball('INVOKE_DEFAULT', release_confirm=self.release_confirm)
            return bpy.ops.transform.rotate('INVOKE_DEFAULT', **kw)
        try:
            if ctrl_kept:
                from .manip import without_ctrl_snap
                return without_ctrl_snap(context, start)
            return start()
        except (RuntimeError, TypeError):
            return {'CANCELLED'}

    def invoke(self, context, event):
        with group.selection_context(context):
            return self._invoke(context, event)

    def _kinds(self, ts):
        return snap_kinds(ts, self._ctrl)

    def _invoke(self, context, event):
        from ..ui import manipulator
        ts = context.scene.tool_settings
        region, rv3d = context.region, context.region_data
        self._ctrl = bool(event.ctrl and not self.ctrl_kept)
        kinds = self._kinds(ts)
        if (region is None or rv3d is None or not manip_scale.supported(context) or kinds is None
                or kinds - {"step"}):
            # a snap kind only Blender's rotate does (it turns towards a snapped point): its rotate from the start
            return self._blender(context, ctrl_kept=event.ctrl and self.ctrl_kept)
        center, frame, _otype = manipulator.pivot_frame(context, 'ROTATE')
        if center is None:
            return self._blender(context, ctrl_kept=event.ctrl and self.ctrl_kept)
        if self.trackball:
            radius = ring_radius(context, center)
            self._sphere = (center.copy(), radius, None, (region.x, region.y), rv3d) if radius else None
            self._prev_point = self._sphere_at((event.mouse_x, event.mouse_y), region) if radius else None
            if self._prev_point is None or self._prev_point.length < 1e-12:
                return self._blender(context)
            self._rot = Quaternion()
            self._tb_axis = None
            self._flip = False
            return self._begin(context, event)
        i = 'XYZ'.index(self.orient_axis)
        if self.orient_type in ('', 'GLOBAL'):
            axis = self._matrix().col[i].to_3d()
        else:
            axis = frame.to_3x3().col[i].to_3d()
        if axis.length < 1e-9:
            return self._blender(context)
        c2d = view3d_utils.location_3d_to_region_2d(region, rv3d, center)
        if c2d is None:
            return self._blender(context)
        self._center2d = (c2d.x + region.x, c2d.y + region.y)
        self._flip = facing(rv3d, center, axis.normalized())
        # like Maya, the left drag turns by the angle about the axis between the points of the manipulator's sphere
        # under the press and under the mouse (seen face on: the turn of the mouse round the pivot on screen)
        self._sphere = None
        if self.button == 'LEFTMOUSE':
            radius = ring_radius(context, center)
            if radius is not None and radius > 1e-12:
                self._sphere = (center.copy(), radius, axis.normalized(), (region.x, region.y), rv3d)
                self._prev_point = self._sphere_at((event.mouse_x, event.mouse_y), region)
                if self._prev_point is None:
                    self._sphere = None
        return self._begin(context, event)

    def _begin(self, context, event):
        self._start = start_angle(context, self.orient_axis) if not self.trackball else 0.0
        self._prev = self._press_mouse = (event.mouse_x, event.mouse_y)
        self._middle = 0.0
        self._turn = 0.0
        self._precise = False
        self._state = manip_scale.save_state(context)
        self._angle = 0.0
        self._holds = manip_move.hold_items(context)
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _value(self, context):
        """The rotation angle of the drag now: the mouse turn, stepped while step snapping is on."""
        if getattr(self, "trackball", False):
            axis, angle = self._rot.to_axis_angle()
            self._tb_axis = axis if angle > 1e-12 else None
            return angle if angle > 1e-12 else 0.0
        angle = self._turn
        if self._flip:
            angle = -angle
        kinds = self._kinds(context.scene.tool_settings) or set()
        if "step" in kinds:
            ts = context.scene.tool_settings
            step = ts.snap_angle_increment_3d_precision if self._precise else ts.snap_angle_increment_3d
            from .snap_align import step_kind
            angle = step_angle(angle, step, step_kind(ts, 'ROTATE'), self._start)
        return angle

    def _apply(self, context, angle, final=False):
        kw = self._kwargs()
        kw.update(value=angle, snap=False)
        kw.update(manip_scale.edit_kwargs(context))
        if final:
            return bpy.ops.transform.rotate('EXEC_DEFAULT', True, **kw)
        with manip_scale._Quiet(context.scene.tool_settings):
            return bpy.ops.transform.rotate('EXEC_DEFAULT', **kw)

    def _update(self, context, force=False):
        angle = self._value(context)
        if not force and not self.trackball and abs(angle - self._angle) < 1e-12:
            return
        self._angle = angle
        manip_scale.restore(self._state)
        try:
            self._apply(context, angle)
        except RuntimeError as ex:
            print("allset: rotate preview failed", ex)
        if context.area is not None:
            context.area.header_text_set(f"Rotation: {math.degrees(angle):.2f}")
            context.area.tag_redraw()

    def _end(self, context):
        if context.area is not None:
            context.area.header_text_set(None)
            context.area.tag_redraw()

    def modal(self, context, event):
        with group.selection_context(context):
            return self._modal(context, event)

    def _hand_over(self, context):
        self._end(context)
        self._blender(context)
        return {'FINISHED'}

    def _sphere_at(self, mouse, region):
        center, radius, _axis, (rx, ry), rv3d = self._sphere
        return sphere_point(region, rv3d, center, radius, (mouse[0] - rx, mouse[1] - ry))

    def _follow(self, event, context=None):
        """Add the turn of the mouse from the previous event to this one."""
        cur = (event.mouse_x, event.mouse_y)
        if self.trackball:
            p = self._sphere_at(cur, context.region) if context is not None and context.region is not None else None
            if p is not None and p.length > 1e-12:
                q = self._prev_point.rotation_difference(p)
                if self._precise:
                    q = Quaternion().slerp(q, PRECISION)
                self._rot = q @ self._rot
                self._prev_point = p
                self._prev = cur
            return
        if self._sphere is not None and context is not None and context.region is not None:
            p = self._sphere_at(cur, context.region)
            if p is not None:
                d = ring_turn(self._prev_point, p, self._sphere[2])
                if d is not None:
                    # the turn as a value of the ring's transform.rotate (``_value`` turns it back where it faces)
                    self._turn += (-d if self._flip else d) * (PRECISION if self._precise else 1.0)
                    self._prev_point = p
                    self._prev = cur
            return
        if self.button == 'MIDDLEMOUSE':
            # the move from the press sets the turn; what it adds since the last event counts a tenth with Shift
            d = middle_turn(self._press_mouse, cur)
            step, self._middle = d - self._middle, d
            self._turn += (-step if self._flip else step) * (PRECISION if self._precise else 1.0)
            self._prev = cur
            return
        d = sweep(self._prev, cur, self._center2d)
        if d is not None:
            self._turn += d * (PRECISION if self._precise else 1.0)
            self._prev = cur

    def _modal(self, context, event):
        if event.type in manip_move.MOVES or event.type.startswith('TIMER'):
            if event.type in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'}:
                self._follow(event, context)
                if event.type == 'MOUSEMOVE':
                    # the in-between moves only add their turn: one preview for the newest mouse position (#741)
                    self._update(context)
            return {'RUNNING_MODAL'}
        if event.type == self.button and event.value == 'RELEASE':
            self._follow(event, context)
            self._angle = self._value(context)
            manip_scale.restore(self._state)
            self._end(context)
            if abs(self._angle) < 1e-9:
                return {'CANCELLED'}
            try:
                self._apply(context, self._angle, final=True)
            except RuntimeError as ex:
                print("allset: rotate failed", ex)
                return {'CANCELLED'}
            ops = context.window_manager.operators
            if self.trackball and len(ops):
                TRACKBALL_OP[0] = ops[-1].as_pointer()      # not a ring: the active handle stays (manip.remember_last_op)
            return {'FINISHED'}
        if event.type in {'ESC', 'RIGHTMOUSE'} and event.value == 'PRESS':
            manip_scale.restore(self._state)
            self._end(context)
            return {'CANCELLED'}
        ts = context.scene.tool_settings
        if event.type in manip_move.CTRL_KEYS and event.value in {'PRESS', 'RELEASE'}:
            # Ctrl inverts the snapping while it is held, as in Blender's rotate
            self._ctrl = event.value == 'PRESS'
            kinds = self._kinds(ts)
            if kinds is None or kinds - {"step"}:
                return self._hand_over(context)
            self._update(context, force=True)
            return {'RUNNING_MODAL'}
        if event.type in manip_move.SHIFT_KEYS and event.value in {'PRESS', 'RELEASE'}:
            self._precise = event.value == 'PRESS'
            self._update(context, force=True)
            return {'RUNNING_MODAL'}
        if event.type in manip_move.ALT_KEYS:
            return {'RUNNING_MODAL'}
        if event.value == 'RELEASE':
            name = manip_move.hold_for(self._holds, event, release=True)
            if name is not None:
                from . import hold
                hold.end(ts, name)
                self._update(context, force=True)
                return {'PASS_THROUGH'}
            return {'RUNNING_MODAL'}
        if event.value != 'PRESS' or event.is_repeat:
            return {'RUNNING_MODAL'}
        name = manip_move.hold_for(self._holds, event)
        if name is not None:
            if name != "step":
                return {'RUNNING_MODAL'}     # grid / curve / point snapping turn no rotation, as in Maya
            try:
                bpy.ops.allset.hold('INVOKE_DEFAULT', name=name)
            except RuntimeError:
                pass
            self._update(context, force=True)
            return {'RUNNING_MODAL'}
        # any other key or button: Blender's rotate carries the drag on from here
        self._end(context)
        self._blender(context)
        return {'FINISHED', 'PASS_THROUGH'}


classes = (ALLSET_OT_manip_rotate,)
