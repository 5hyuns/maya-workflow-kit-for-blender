# SPDX-License-Identifier: GPL-3.0-or-later
"""Move pivot handles: the offset and snapping of a Move drag (operators/manip_move.py), applied to the pivot."""
import bpy
from mathutils import Vector

from . import freeze, hold, manip_move, pivot, units


class ALLSET_OT_pivot_translate(manip_move.DragOffset, bpy.types.Operator):
    """Move the pivot only, snapping like a Move drag (V / C / X / J held, or the Status Line snap buttons)"""
    bl_idname = "allset.pivot_translate"
    bl_label = "Move Custom Pivot"
    bl_options = {'REGISTER', 'UNDO', 'BLOCKING'}

    constraint_axis: bpy.props.BoolVectorProperty(size=3, default=(False, False, False), options={'HIDDEN', 'SKIP_SAVE'})
    value: bpy.props.FloatVectorProperty(name="Offset", size=3, subtype='TRANSLATION', options={'HIDDEN', 'SKIP_SAVE'})
    # the event type of the button whose release ends the drag (a middle drag moves the pivot too)
    button: bpy.props.StringProperty(default='LEFTMOUSE', options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return ((pivot.pivot_mode(context) and context.active_object is not None)
                or (hold.component_mode(context) and hold.COMPONENT.on))

    def _capture(self, context):
        self._component = hold.component_mode(context)
        self._before = context.scene.cursor.matrix.copy()
        self._frame = context.scene.cursor.matrix.to_3x3() if self._component else pivot.axes_for(context.active_object)
        self._origin = (context.scene.cursor.location.copy() if self._component
                        else context.active_object.matrix_world.translation.copy())
        self._origins = {ob.name: ob.matrix_world.translation.copy() for ob in context.selected_objects} if not self._component else {}
        self._unit = units.maya_unit(context.scene)

    def _apply(self, context, delta):
        self.value = delta
        if self._component:
            context.scene.cursor.location = self._origin + delta
        else:
            objects = [ob for name in self._origins if (ob := bpy.data.objects.get(name)) is not None]
            for ob in freeze.parents_first(objects):
                context.view_layer.update()
                pivot.match_pivot(ob, self._origins[ob.name] + delta)
            context.view_layer.update()
        hold._redraw()

    def execute(self, context):
        self._capture(context)
        self._apply(context, Vector(self.value))
        return {'FINISHED'}

    def invoke(self, context, event):
        # the same snapping as a Move drag (V / C / X / J and the Status Line buttons, operators/manip_move.py), on
        # the pivot's own axes; Blender's move only for a snap kind or option that only it has
        ts = context.tool_settings
        if (context.region is None or context.region_data is None
                or manip_move.snap_kinds(ts, event.ctrl) is None):
            return self._blender(context)
        self._capture(context)
        enabled = [i for i, on in enumerate(self.constraint_axis) if on]
        self._dmode = {1: 'AXIS', 2: 'PLANE'}.get(len(enabled), 'CENTER')
        self._daxis = 'XYZ'[enabled[0]] if len(enabled) == 1 else 'X'
        self._dplane = {(0, 1): 'XY', (1, 2): 'YZ', (0, 2): 'XZ'}.get(tuple(enabled), 'XY')
        self._center = self._origin.copy()
        self._step_frame = self._frame
        self._moves_geometry = False             # the pivot snaps onto its own object's points too
        self._ctrl = bool(event.ctrl)
        self._press = self._anchor = self._base = manip_move.drag_press(context, event)
        self._precise = False
        self._points = self._edges = None
        self._holds = manip_move.hold_items(context)
        self._text = ""
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _blender(self, context):
        component = hold.component_mode(context)
        frame = context.scene.cursor.matrix.to_3x3() if component else pivot.axes_for(context.active_object)
        pivot.origins_for_groups(context)
        if component:          # Ctrl+Z takes the snapped drag back (operators/pivot_follow.py)
            from . import pivot_follow
            pivot_follow.watch_transform(context)
        bpy.ops.transform.translate('INVOKE_DEFAULT', constraint_axis=self.constraint_axis,
                orient_type='GLOBAL', orient_matrix_type='GLOBAL', orient_matrix=frame,
                cursor_transform=component, release_confirm=True)
        # the translate pushes the drag's one undo step when it ends: this call pushes none of its own
        return {'CANCELLED'}

    def _done(self, context):
        if self._component:            # Ctrl+Z takes the component pivot back (operators/pivot_follow.py)
            from . import pivot_follow
            pivot_follow.record_step(self, context, self._before)
        return {'FINISHED'}

    def _follow(self, context, event):
        if not self._text:
            self._apply(context, self._offset(context, event.mouse_x, event.mouse_y))

    def modal(self, context, event):
        if event.type in {'ESC', 'RIGHTMOUSE'} and event.value == 'PRESS':
            self._apply(context, Vector())
            return {'CANCELLED'}
        if (event.type in {'RET', 'NUMPAD_ENTER'} and event.value == 'PRESS') or (
                event.type == self.button and event.value == 'RELEASE'):
            self._follow(context, event)
            return self._done(context)
        if event.type in manip_move.MOVES:
            if event.type == 'MOUSEMOVE':
                self._follow(context, event)
            return {'RUNNING_MODAL'}
        if event.type == 'D':
            return {'RUNNING_MODAL'}
        ts = context.scene.tool_settings
        if event.type in manip_move.CTRL_KEYS and event.value in {'PRESS', 'RELEASE'}:
            self._ctrl = event.value == 'PRESS'      # Ctrl inverts the snapping while it is held
            self._follow(context, event)
            return {'RUNNING_MODAL'}
        if event.type in manip_move.SHIFT_KEYS and event.value in {'PRESS', 'RELEASE'}:
            precise = event.value == 'PRESS'
            if precise != self._precise:
                self._base = self._virtual(event.mouse_x, event.mouse_y)
                self._anchor = (event.mouse_x, event.mouse_y)
                self._precise = precise
            return {'RUNNING_MODAL'}
        if event.value == 'RELEASE':
            name = manip_move.hold_for(self._holds, event, release=True)
            if name is not None:
                # a snap key let go of during the drag: the drag stops snapping that way at once
                hold.end(ts, name)
                self._follow(context, event)
                return {'PASS_THROUGH'}
            return {'RUNNING_MODAL'}
        if event.value != 'PRESS' or event.is_repeat:
            return {'RUNNING_MODAL'}
        name = manip_move.hold_for(self._holds, event)
        if name is not None:
            # X / C / V / J: the drag snaps that way from now on, until the key is released
            try:
                bpy.ops.allset.hold('INVOKE_DEFAULT', name=name)
            except RuntimeError:
                pass
            self._follow(context, event)
            return {'RUNNING_MODAL'}
        char = getattr(event, 'unicode', '')
        if (char and char in '0123456789.-') or event.type == 'BACK_SPACE':
            self._text = self._text[:-1] if event.type == 'BACK_SPACE' else self._text+char
            try:
                axis = next((i for i, value in enumerate(self.constraint_axis) if value), 0)
                self._apply(context, self._frame.col[axis]*(float(self._text)*self._unit))
            except ValueError:
                pass
            return {'RUNNING_MODAL'}
        return {'RUNNING_MODAL'}


classes = (ALLSET_OT_pivot_translate,)
