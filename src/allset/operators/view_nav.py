# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya navigation in the 3D views: Alt+LMB tumble (not in axis-aligned ortho views), Alt+MMB track, Alt+RMB dolly,
Alt+LMB+MMB dolly that carries on as tumble / track when one button is let go (``allset.nav_chord``), Alt+LMB
tumble under Emulate 3 Button Mouse, and Alt+Shift drags locked to one axis. The tumble itself is
``allset.tumble_drag`` (Maya's rates, one axis while Shift is held). Entry points ``start_tumble``,
``start_track``, ``chord_held`` / ``chord_mode``, ``dolly_distance``; the 2D editors are in view_nav_2d.
"""

import math

import bpy
from mathutils import Matrix, Quaternion, Vector

from .. import live_refs

# --- tumble -------------------------------------------------------------------


def tumble_locked(rv3d, lock):
    """Maya top/front/side views do not tumble. A view the tumble itself snapped to an axis view (#737) is still the
    tumbled view, not a top / front / side view: it tumbles on."""
    return (bool(lock) and rv3d.view_perspective == 'ORTHO' and rv3d.is_orthographic_side_view
            and not snapped_by_tumble(rv3d))


# --- #737: Shift during the tumble snaps to the nearest axis view (opt-in) ------------------------------------------
# Blender's rotate snaps on the "View3D Rotate Modal" AXIS_SNAP items (keymap TUMBLE_SNAP: Shift) and, with its Auto
# Perspective preference, makes the snapped view orthographic: an orthographic side view, which the ortho tumble lock
# would then hold still. A watcher in front of the rotate notes the Shift press; when the rotate has ended on such a
# view it keeps the view's pointer and rotation here, and the lock leaves that view alone until it turns elsewhere.
_SNAPPED = {}


def snapped_by_tumble(rv3d):
    rot = _SNAPPED.get(rv3d.as_pointer())
    if rot is None:
        return False
    if max(abs(a - b) for a, b in zip(rot, rv3d.view_rotation)) < 1e-4:
        return True
    del _SNAPPED[rv3d.as_pointer()]
    return False


class ALLSET_OT_tumble_snap_watch(bpy.types.Operator):
    """Note a tumble that Shift snapped to an axis view"""
    bl_idname = "allset.tumble_snap_watch"
    bl_label = "Tumble Snap Watch"
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        self._snapped = False
        self._rv3d = context.region_data
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.type in {'LEFT_SHIFT', 'RIGHT_SHIFT'} and event.value == 'PRESS':
            self._snapped = True
        window = context.window
        if window is not None and any(op.bl_idname == "VIEW3D_OT_rotate" for op in live_refs.running_modals(window)):
            return {'PASS_THROUGH'}
        try:
            rv3d = self._rv3d
            if self._snapped and rv3d.view_perspective == 'ORTHO' and rv3d.is_orthographic_side_view:
                _SNAPPED[rv3d.as_pointer()] = tuple(rv3d.view_rotation)
        except ReferenceError:
            pass
        return {'FINISHED', 'PASS_THROUGH'}


def camera_navigation(context):
    """Maya: tumbling a view that looks through a camera moves that camera (#9). Blender leaves the camera view
    unless the view's Lock Camera to View is on, so turn it on there; a Maya-locked camera (locked channels) stays
    put because Blender's camera lock keeps locked channels."""
    space, rv3d = context.space_data, context.region_data
    if space is not None and space.type == 'VIEW_3D' and rv3d is not None and rv3d.view_perspective == 'CAMERA':
        space.lock_camera = True


class ALLSET_OT_tumble(bpy.types.Operator):
    """Tumble the view (Maya Alt+LMB); locked in axis-aligned ortho views"""
    bl_idname = "allset.tumble"
    bl_label = "Tumble"

    @classmethod
    def poll(cls, context):
        return context.region_data is not None

    def invoke(self, context, event):
        start_tumble(context, chord=event.type == 'LEFTMOUSE', button=nav_button(event, 'LEFTMOUSE'))
        return {'FINISHED'}


class ALLSET_OT_track_view(bpy.types.Operator):
    """Track the view (Maya Alt+MMB); pressing LMB as well dollies"""
    bl_idname = "allset.track_view"
    bl_label = "Track"

    @classmethod
    def poll(cls, context):
        return context.region_data is not None

    def invoke(self, context, event):
        start_track(context, chord=event.type == 'MIDDLEMOUSE', button=nav_button(event, 'MIDDLEMOUSE'))
        return {'FINISHED'}


# --- Alt+LMB+MMB dolly (#325, #343) ------------------------------------------------------------------
# Maya dollies while both the left and the middle button are held with Alt (handy on a tablet pen), and letting go of
# one of them carries on with the button still held: LMB tumbles, MMB tracks. Blender's tumble / track modals run on;
# a watcher sits in front of the running navigation and, on each press / release of these two buttons, starts the
# navigation of the buttons now held with a new watcher in front of it, then passes the event on: the modal keymaps
# end Blender's tumble / track / zoom on it ("View3D Rotate / Move / Zoom Modal" CONFIRM items) and the chord dolly
# ends on either release.
NAV_MODALS = {"VIEW3D_OT_rotate", "VIEW3D_OT_move", "VIEW3D_OT_zoom", "ALLSET_OT_dolly", "ALLSET_OT_tumble_drag"}
CHORD_BUTTONS = ('LEFTMOUSE', 'MIDDLEMOUSE')
CHORD_MODES = {frozenset({'LEFTMOUSE'}): 'TUMBLE', frozenset({'MIDDLEMOUSE'}): 'TRACK',
               frozenset(CHORD_BUTTONS): 'DOLLY'}


def chord_held(held, event_type, value):
    """The navigation buttons held after a mouse event, or None when the event does not change them (a quick
    second press can arrive as a double click)."""
    held = frozenset(held)
    if event_type not in CHORD_BUTTONS:
        return None
    if value in {'PRESS', 'DOUBLE_CLICK'} and event_type not in held:
        return held | {event_type}
    if value == 'RELEASE' and event_type in held:
        return held - {event_type}
    return None


def chord_mode(held):
    """Maya's Alt navigation for the held buttons: LMB tumble, MMB track, both dolly; None once both are let go."""
    return CHORD_MODES.get(frozenset(held))


def nav_button(event, default):
    """The mouse button that drives a navigation started by ``event`` (a middle press under Emulate 3 Button Mouse)."""
    return event.type if event.type in {'LEFTMOUSE', 'MIDDLEMOUSE'} else default


def start_tumble(context, chord=False, button='LEFTMOUSE', shift_lock=False):
    """Start the Maya tumble (not in a locked ortho view): every tumble entry comes here (Alt+LMB, the emulated
    3-button Alt+LMB, the Tumble Tool, Alt+Shift+LMB, the chord carrying on as a tumble). ``chord``: LMB is held,
    watch the middle button. ``button``: the button held for it. ``shift_lock``: Shift is down, the drag starts on
    one axis (Alt+Shift+LMB). With Snap Tumble to Axis Views on, a free tumble is Blender's (its Shift snaps)."""
    from .. import preferences
    prefs = preferences.get(context)
    if tumble_locked(context.region_data, prefs.lock_ortho_tumble):
        return
    _SNAPPED.pop(context.region_data.as_pointer(), None)    # the tumble turns it away from the snapped view
    camera_navigation(context)
    if prefs.tumble_snap and not shift_lock:
        _start_blender_tumble(context, chord)
        return
    if not bpy.ops.allset.tumble_drag.poll():
        return                  # a quad view's locked panel
    started = bpy.ops.allset.tumble_drag('INVOKE_DEFAULT', button=button, shift_lock=shift_lock)
    if 'RUNNING_MODAL' in started and chord and not shift_lock:
        bpy.ops.allset.nav_chord('INVOKE_DEFAULT', held={'LEFTMOUSE'})


def _start_blender_tumble(context, chord):
    """Blender's tumble, for Snap Tumble to Axis Views (#737): its Shift snaps to the nearest axis view."""
    started = bpy.ops.view3d.rotate('INVOKE_DEFAULT')
    if 'RUNNING_MODAL' not in started:
        return
    from . import camera_nav_undo
    camera_nav_undo.watch(context)       # #775: through a camera no undo step (in front of Blender's, behind ours)
    bpy.ops.allset.tumble_snap_watch('INVOKE_DEFAULT')
    if chord:
        bpy.ops.allset.nav_chord('INVOKE_DEFAULT', held={'LEFTMOUSE'})


def start_track(context, chord=False, button='MIDDLEMOUSE'):
    """Start Blender's track; ``chord``: MMB is held, watch the left button."""
    started = bpy.ops.view3d.move('INVOKE_DEFAULT')
    if 'RUNNING_MODAL' not in started:
        return
    from . import camera_nav_undo
    camera_nav_undo.watch(context)
    bpy.ops.allset.nav_shift_watch('INVOKE_DEFAULT', mode='TRACK', button=button)
    if chord:
        bpy.ops.allset.nav_chord('INVOKE_DEFAULT', held={'MIDDLEMOUSE'})


# --- #737: Shift during an Alt+LMB tumble / Alt+MMB track: one axis while it is held ----------------------------------
# Maya keeps a tumble / track on one axis for as long as Shift is held, whether Shift came before the click (Alt+Shift
# drag) or in the middle of the drag; the axis is the direction the mouse moves after Shift went down, and letting go
# of Shift tumbles / tracks freely again. This watcher sits in front of Blender's tumble / track: on the Shift press it
# starts the kit's one-axis drag from there and passes the press on, which ends Blender's ("View3D Rotate / Move
# Modal" CONFIRM on Shift). The one-axis drag starts Blender's again when Shift is let go. Those CONFIRM items are on
# only while a watcher runs: a drag of Blender's navigation gizmo (no watcher) goes on when Shift is pressed.
SHIFT_KEYS = {'LEFT_SHIFT', 'RIGHT_SHIFT'}
SHIFT_WATCHED = {"VIEW3D_OT_rotate", "VIEW3D_OT_move"}


def _shift_confirm(on):
    from .. import keymap
    keymap.nav_shift_confirm(on)


def _shift_confirm_off_later():
    """Switch the Shift CONFIRM items off once no watcher runs. Later, not at once: the Shift press that ends a watcher
    still has to end Blender's tumble / track behind it."""
    def off():
        wm = bpy.context.window_manager
        if not any(op.bl_idname == "ALLSET_OT_nav_shift_watch"
                   for w in (wm.windows if wm is not None else ()) for op in live_refs.running_modals(w)):
            _shift_confirm(False)
    bpy.app.timers.register(off, first_interval=0.0)


class ALLSET_OT_nav_shift_watch(bpy.types.Operator):
    """Keep a running tumble / track on one axis while Shift is held"""
    bl_idname = "allset.nav_shift_watch"
    bl_label = "Navigation Shift Watch"
    bl_options = {'INTERNAL'}

    mode: bpy.props.EnumProperty(items=(("TUMBLE", "Tumble", ""), ("TRACK", "Track", "")), options={'SKIP_SAVE'})
    button: bpy.props.EnumProperty(items=[(b, b, "") for b in CHORD_BUTTONS], options={'SKIP_SAVE'})

    def invoke(self, context, event):
        context.window_manager.modal_handler_add(self)
        _shift_confirm(True)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        window = context.window
        if window is not None and not any(op.bl_idname in SHIFT_WATCHED for op in live_refs.running_modals(window)):
            _shift_confirm_off_later()
            return {'FINISHED', 'PASS_THROUGH'}      # the tumble / track ended (button let go, chord, cancel)
        if event.type in SHIFT_KEYS and event.value == 'PRESS':
            bpy.ops.allset.view_axis_lock('INVOKE_DEFAULT', mode=self.mode, button=self.button)
            _shift_confirm_off_later()
            return {'FINISHED', 'PASS_THROUGH'}
        return {'PASS_THROUGH'}

    def cancel(self, context):
        _shift_confirm_off_later()


def start_chord_dolly(context):
    """Start the dolly of both buttons and watch for either release."""
    bpy.ops.allset.dolly('INVOKE_DEFAULT', chord=True)
    bpy.ops.allset.nav_chord('INVOKE_DEFAULT', held=set(CHORD_BUTTONS))


CHORD_STARTS = {'TUMBLE': lambda context: start_tumble(context, chord=True),
                'TRACK': lambda context: start_track(context, chord=True),
                'DOLLY': start_chord_dolly}


class ALLSET_OT_nav_chord(bpy.types.Operator):
    """Turn a running tumble / track into a dolly when the other mouse button is pressed too"""
    bl_idname = "allset.nav_chord"
    bl_label = "Navigation Chord"
    bl_options = {'INTERNAL'}

    held: bpy.props.EnumProperty(items=[(b, b, "") for b in CHORD_BUTTONS], default={'LEFTMOUSE'},
                                 options={'ENUM_FLAG', 'SKIP_SAVE'})

    def invoke(self, context, event):
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        window = context.window
        if window is not None and not any(op.bl_idname in NAV_MODALS for op in live_refs.running_modals(window)):
            return {'FINISHED', 'PASS_THROUGH'}      # the navigation ended some other way
        if event.type in {'ESC', 'RIGHTMOUSE'} and event.value == 'PRESS':
            return {'FINISHED', 'PASS_THROUGH'}
        held = chord_held(self.held, event.type, event.value)
        if held is None:
            return {'PASS_THROUGH'}
        mode = chord_mode(held)
        if mode is not None:
            CHORD_STARTS[mode](context)
        return {'FINISHED', 'PASS_THROUGH'}


def emulated_alt_drag(context):
    """True when a middle press is really Alt+LMB turned into a middle drag by Blender's Emulate 3 Button Mouse
    (with Alt as its modifier): the converted press carries no Alt, but the Alt key is still held. Asked of the OS
    where it can tell; elsewhere (macOS, Linux) of the window's key state, which the converted press leaves holding
    Alt, so a real middle drag is never taken."""
    inputs = context.preferences.inputs
    if not getattr(inputs, "use_mouse_emulate_3_button", False):
        return False
    if getattr(inputs, "mouse_emulate_3_button_modifier", 'ALT') != 'ALT':
        return False
    from . import keystate
    states = (keystate.is_down('LEFT_ALT'), keystate.is_down('RIGHT_ALT'))
    if any(states):
        return True
    if None not in states:
        return False
    from ..ui import option_click
    return bool(option_click.latest_modifiers().get("alt"))


class ALLSET_OT_emulated_tumble(bpy.types.Operator):
    """Alt+LMB tumble while Emulate 3 Button Mouse is on (Blender delivers that drag as a middle drag)"""
    bl_idname = "allset.emulated_tumble"
    bl_label = "Tumble (Emulated Middle Mouse)"
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return context.region_data is not None

    def invoke(self, context, event):
        if event.alt or not emulated_alt_drag(context):
            return {'PASS_THROUGH'}
        return ALLSET_OT_tumble.invoke(self, context, event)


# --- Alt navigation in front of the select tools' keymaps (#399) --------------------------------------
# Maya's Alt+LMB / MMB / RMB navigate whatever the tool. Blender runs the active tool's keymap before "3D View",
# so an Alt+mouse press item there (added by another add-on or by hand in Preferences > Keymap) took the press
# under that one tool only: the view stopped tumbling with the Lasso while the Box still tumbled. In front of the
# select tools' keymaps this hands the press to what "3D View" would run for it, when that is the kit's navigation
# (a kit item the user switched off or bound elsewhere passes the press on).
TOOL_NAV = {'LEFTMOUSE': "allset.tumble", 'MIDDLEMOUSE': "allset.track_view", 'RIGHTMOUSE': "allset.dolly"}


def view_nav_for(event):
    """The kit navigation operator "3D View" runs first for this Alt press, or None."""
    from .. import keymap
    from ..keymap import maya_patches
    kc = bpy.context.window_manager.keyconfigs.user
    km = kc.keymaps.get("3D View") if kc is not None else None
    if km is None:
        return None
    sig = (event.type, 'PRESS', False, int(event.shift), int(event.ctrl), int(event.alt), int(event.oskey), 'NONE')
    passing = set(maya_patches.PASS_THROUGH_FIRST)
    for kmi in km.keymap_items:
        if kmi.active and kmi.idname not in passing and keymap.same_press(keymap._event_sig(kmi), sig):
            return kmi.idname if kmi.idname == TOOL_NAV.get(event.type) else None
    return None


class ALLSET_OT_tool_nav(bpy.types.Operator):
    """Maya Alt+mouse navigation, also with a tool whose keymap has its own Alt+mouse key"""
    bl_idname = "allset.tool_nav"
    bl_label = "Navigate (Alt + Mouse)"
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return context.region_data is not None

    def invoke(self, context, event):
        if not event.alt or context.mode in {'SCULPT', 'PAINT_VERTEX', 'PAINT_TEXTURE'} and event.type == 'RIGHTMOUSE':
            return {'PASS_THROUGH'}      # their Alt+RMB stencil control stays (as the "3D View" dolly)
        idname = view_nav_for(event)
        if idname is None:
            return {'PASS_THROUGH'}
        if idname == "allset.dolly":
            # an operator run from here gets the window's latest mouse state, not this press: hand the press on
            bpy.ops.allset.dolly('INVOKE_DEFAULT', press_x=event.mouse_x, press_y=event.mouse_y,
                                 press_button=event.type)
            return {'FINISHED'}
        group, name = idname.split(".")
        getattr(getattr(bpy.ops, group), name)('INVOKE_DEFAULT')
        return {'FINISHED'}


# --- Alt+RMB dolly (#51) -----------------------------------------------------------------
# Maya dollies with a left / right drag. Blender's view3d.zoom reads the drag axis from the
# user preferences (Vertical by default), which the kit no longer writes (#40), so the drag is read here.
DOLLY_PX_PER_DOUBLING = 150.0     # px of drag (at UI scale 1) that halve / double the view distance


DOLLY_MIN_FACTOR = 1e-4            # an orthographic width never drops below this part of its start width


def dolly_distance(distance0, dx, dy, ui_scale=1.0, invert=False, width=None, ortho=False):
    """View distance after a dolly drag of (dx, dy) px (y up) from ``distance0``: right or down = in, left or up =
    out, so a right-and-up drag cancels, like Maya; reversed with ``invert`` (Blender's Invert Zoom Direction
    preference).

    With ``width`` (the view's width in px) the speed follows the view like Maya: a drag of s = (dx - dy) / width
    multiplies a perspective distance by exp(-2 s) and an orthographic width (``ortho``) by (1 - s), so a drag
    across the whole view is the same hand move in a small or a large view. Without it, every
    ``DOLLY_PX_PER_DOUBLING`` px halve / double the distance."""
    if width:
        s = (dx - dy) / float(max(width, 1))
        if invert:
            s = -s
        if ortho:
            return distance0 * max(1.0 - s, DOLLY_MIN_FACTOR)
        return distance0 * math.exp(-2.0 * s)
    step = (dx - dy) / (DOLLY_PX_PER_DOUBLING * max(ui_scale, 0.1))
    return distance0 * (2.0 ** (step if invert else -step))


def drag_jump(region, dx, dy):
    """True when one mouse step of (dx, dy) px is a cursor warp (GRAB_CURSOR wrap at the edge, a pen tablet's
    absolute position) rather than a hand move: over half the region in one event. Such a step is dropped, or the
    dolly snaps the wrong way."""
    w = getattr(region, "width", 0) or 1000
    h = getattr(region, "height", 0) or 1000
    return abs(dx) > w / 2 or abs(dy) > h / 2


def invert_zoom(context):
    """Blender's Preferences > Input > Invert Zoom Direction (drag zoom), read only (#295)."""
    return bool(getattr(context.preferences.inputs, "invert_mouse_zoom", False))


class CameraDolly:
    """Alt+RMB in a view that looks through a camera, or through a light (Look Through Selected), moves that object
    like the dolly of the perspective view (#371): along its view axis toward the point the view turns around, by the
    same left / right or up / down drag. An orthographic camera changes its width instead (Maya Orthographic Width).
    Its top parent moves when the camera's Camera Parent Lock is on, locked Translate channels stay. Every step is
    taken from the press, so Esc puts it back exactly."""

    def __init__(self, context, ob):
        rv = context.region_data
        self.view = (rv.view_location.copy(), rv.view_distance)
        self.d0 = max(rv.view_distance, 1e-4)
        self.ortho = ob.type == 'CAMERA' and ob.data.type == 'ORTHO'
        self.camera = ob.name
        self.width0 = ob.data.ortho_scale if self.ortho else None
        m = ob.matrix_world.normalized()
        self.forward = (m.to_quaternion() @ Vector((0.0, 0.0, -1.0))).normalized()
        self.pivot = m.translation + self.forward * self.d0
        target = ob
        if ob.use_camera_lock_parent:
            while target.parent is not None:
                target = target.parent
        self.name = target.name
        self.location = target.location.copy()
        # world -> the target's own Translate channels (parents, parent inverse)
        above = target.matrix_world @ target.matrix_basis.inverted_safe()
        self.to_local = above.to_3x3().inverted_safe()

    def apply(self, context, distance):
        """The camera (or its width) for the view distance ``distance`` (``dolly_distance`` of the drag)."""
        ob = bpy.data.objects.get(self.camera)
        if ob is None:
            return
        if self.ortho:
            ob.data.ortho_scale = self.width0 * distance / self.d0
            return
        target = bpy.data.objects.get(self.name)
        if target is None:
            return
        step = self.to_local @ (self.forward * (self.d0 - distance))
        for i in range(3):
            if not target.lock_location[i]:
                target.location[i] = self.location[i] + step[i]
        # the point the view turns around stays where it was (Alt+LMB after the dolly turns around it)
        rv = context.region_data
        rv.view_location, rv.view_distance = self.pivot, distance

    def moved(self):
        ob = bpy.data.objects.get(self.camera)
        if ob is None:
            return False
        if self.ortho:
            return ob.data.ortho_scale != self.width0
        target = bpy.data.objects.get(self.name)
        return target is not None and target.location != self.location

    def cancel(self, context):
        ob = bpy.data.objects.get(self.camera)
        if ob is not None and self.ortho:
            ob.data.ortho_scale = self.width0
        target = bpy.data.objects.get(self.name)
        if target is not None and not self.ortho:
            target.location = self.location
        rv = context.region_data
        rv.view_location, rv.view_distance = self.view


class ALLSET_OT_dolly(bpy.types.Operator):
    """Dolly the view in / out with a left / right drag (Maya Alt+RMB)"""
    bl_idname = "allset.dolly"
    bl_label = "Dolly"
    bl_options = {'BLOCKING'}     # the cursor follows the mouse, never wraps at the view's edge (Maya)

    # started from Alt+LMB+MMB: letting go of either button ends it
    chord: bpy.props.BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})
    # the press that started it, when another operator starts the dolly for that press (allset.tool_nav)
    press_x: bpy.props.IntProperty(default=-1, options={'HIDDEN', 'SKIP_SAVE'})
    press_y: bpy.props.IntProperty(default=-1, options={'HIDDEN', 'SKIP_SAVE'})
    press_button: bpy.props.StringProperty(default="", options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.region_data is not None

    def invoke(self, context, event):
        rv3d = context.region_data
        self._camera = None
        if rv3d.view_perspective == 'CAMERA':
            # through a camera: Maya's dolly moves it, with the same drag as in the perspective view (#9, #371)
            from .view_frame import view_camera
            camera_navigation(context)
            ob = view_camera(context, context.space_data)
            if ob is None:
                return {'CANCELLED'}
            self._camera = CameraDolly(context, ob)
            from . import camera_nav_undo
            camera_nav_undo.begin(ob)
        handed = self.press_x >= 0 and self.press_y >= 0
        self._last = (self.press_x, self.press_y) if handed else (event.mouse_x, event.mouse_y)
        self._drag = [0, 0]
        self._d0 = self._camera.d0 if self._camera is not None else rv3d.view_distance
        # Maya's dolly speed follows the view's width; an orthographic view / camera changes its width linearly
        self._width = context.region.width if context.region is not None else None
        self._ortho = self._camera.ortho if self._camera is not None else not rv3d.is_perspective
        # the button that started it: RMB for Alt+RMB, LMB for the Dolly Tool (ui/camera_tools.py)
        button = self.press_button if handed else event.type
        self._button = button if button in {'LEFTMOUSE', 'MIDDLEMOUSE', 'RIGHTMOUSE'} else 'RIGHTMOUSE'
        self._ends = {'LEFTMOUSE', 'MIDDLEMOUSE'} if self.chord else {self._button}
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        rv3d = context.region_data
        if event.type == 'MOUSEMOVE':
            dx = event.mouse_x - self._last[0]
            dy = event.mouse_y - self._last[1]
            self._last = (event.mouse_x, event.mouse_y)
            if not drag_jump(context.region, dx, dy):
                self._drag[0] += dx
                self._drag[1] += dy
            distance = dolly_distance(self._d0, self._drag[0], self._drag[1], invert=invert_zoom(context),
                                      width=self._width, ortho=self._ortho)
            if self._camera is not None:
                self._camera.apply(context, distance)
            else:
                rv3d.view_distance = distance
            context.area.tag_redraw()
        elif event.type in self._ends and event.value == 'RELEASE':
            if self._camera is not None:
                # Maya: a camera move is no undo step (#775); an undo of anything else leaves the camera here
                from . import camera_nav_undo
                camera_nav_undo.end(bpy.data.objects.get(self._camera.camera))
            return {'FINISHED'}
        elif event.type == 'ESC' and event.value == 'PRESS':
            if self._camera is not None:
                self._camera.cancel(context)
            else:
                rv3d.view_distance = self._d0
            context.area.tag_redraw()
            return {'CANCELLED'}
        return {'RUNNING_MODAL'}


# --- Alt+Shift drag: tumble / track locked to one axis ---------------------
# Maya: the first dominant drag direction (horizontal or vertical) is kept while Shift is held; Shift let go = the
# free tumble / track again (#737).

AXIS_THRESHOLD = 4   # px of movement before the axis is chosen


def choose_axis(dx, dy, threshold=AXIS_THRESHOLD):
    """'H', 'V' or None (not moved far enough yet)."""
    if max(abs(dx), abs(dy)) < threshold:
        return None
    return 'H' if abs(dx) >= abs(dy) else 'V'


def locked_offset(axis, dx, dy):
    """The drag offset kept for ``axis``."""
    return (dx, 0) if axis == 'H' else (0, dy)


class ALLSET_OT_view_axis_lock(bpy.types.Operator):
    """Tumble or track the view along one axis only (Maya Alt+Shift+drag)"""
    # the tumble is ``allset.tumble_drag`` (one axis while Shift is held); this modal is the one-axis track
    bl_idname = "allset.view_axis_lock"
    bl_label = "Axis-Locked Tumble/Track"
    bl_options = {'BLOCKING'}

    mode: bpy.props.EnumProperty(items=(("TUMBLE", "Tumble", ""), ("TRACK", "Track", "")))
    # the button held for the drag when it starts in the middle of a tumble / track (on the Shift press)
    button: bpy.props.EnumProperty(items=(("NONE", "None", ""),) + tuple((b, b, "") for b in CHORD_BUTTONS),
                                   default="NONE", options={'SKIP_SAVE', 'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return context.region_data is not None and context.area is not None and context.area.type == 'VIEW_3D'

    def invoke(self, context, event):
        rv3d = context.region_data
        if self.mode == "TUMBLE":       # Alt+Shift+LMB: the Maya tumble, on one axis while Shift is held
            button = event.type if event.type in CHORD_BUTTONS else 'LEFTMOUSE'
            start_tumble(context, button=self.button if self.button in CHORD_BUTTONS else button, shift_lock=True)
            return {'FINISHED'}
        self._button = event.type if self.button == "NONE" else self.button
        self._start = (event.mouse_region_x, event.mouse_region_y)
        self._rot0 = rv3d.view_rotation.copy()
        self._loc0 = rv3d.view_location.copy()
        self._axis = None
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _apply(self, context, x, y):
        rv3d = context.region_data
        dx, dy = x - self._start[0], y - self._start[1]
        if self._axis is None:
            self._axis = choose_axis(dx, dy)
            if self._axis is None:
                return
        ox, oy = locked_offset(self._axis, dx, dy)
        from bpy_extras.view3d_utils import region_2d_to_location_3d
        sx, sy = self._start
        a = region_2d_to_location_3d(context.region, rv3d, (sx, sy), self._loc0)
        b = region_2d_to_location_3d(context.region, rv3d, (sx + ox, sy + oy), self._loc0)
        rv3d.view_location = self._loc0 - (b - a)

    def modal(self, context, event):
        if event.type == 'MOUSEMOVE':
            self._apply(context, event.mouse_region_x, event.mouse_region_y)
            context.area.tag_redraw()
        elif event.type == self._button and event.value == 'RELEASE':
            return {'FINISHED'}
        elif event.type in SHIFT_KEYS and event.value == 'RELEASE' and self._button in CHORD_BUTTONS:
            # Maya: letting go of Shift tracks freely again, the button still held (#737)
            start_track(context, chord=self._button == 'MIDDLEMOUSE', button=self._button)
            return {'FINISHED'}
        elif event.type in {'ESC', 'RIGHTMOUSE'} and event.value == 'PRESS':
            rv3d = context.region_data
            rv3d.view_rotation, rv3d.view_location = self._rot0, self._loc0
            context.area.tag_redraw()
            return {'CANCELLED'}
        return {'RUNNING_MODAL'}


# --- the Maya tumble: one owner for every tumble entry ----------------------------------------------------------
# Maya tumbles a view 1.5 times as far up / down (around the view's own sideways axis) as sideways (around the world
# up axis) for the same mouse distance, whatever the panel size, around the center of interest. Blender's rotate turns
# both ways by its one turntable sensitivity (Preferences > Navigation), so the kit tumbles the view itself: sideways
# by that sensitivity (Blender's default is Maya's sideways speed), up / down by 1.5 times it. Like Blender's rotate
# it turns around the selection with Orbit Around Selection on, leaves an axis-aligned orthographic view with Auto
# Perspective on, wraps the cursor at the view's edge (Continuous Grab) and is no undo step; through a camera it moves
# the camera.
# Shift held at any time keeps the drag on one axis, chosen by the movement after Shift went down; Shift let go
# tumbles freely again (#737). Esc / RMB put the view back where the drag began.
TUMBLE_PITCH_RATIO = 1.5


def tumble_rates(context):
    """(sideways, up / down) radians per pixel of the Maya tumble: Blender's turntable sensitivity per UI-scaled
    pixel sideways, TUMBLE_PITCH_RATIO times it up / down."""
    prefs = context.preferences
    rate = prefs.inputs.view_rotate_sensitivity_turntable / max(prefs.system.ui_scale or 1.0, 0.1)
    return rate, rate * TUMBLE_PITCH_RATIO


def upside_down(q):
    """-1.0 when the view ``q`` is upside down (the sideways turn goes the other way round, as in Blender), else 1."""
    return -1.0 if (q @ Vector((0.0, 1.0, 0.0))).z < 0.0 else 1.0


def turntable(q, dx, dy, rate, reverse=None):
    """``q`` (a view rotation) turned by a drag of (dx, dy) px: around the world Z axis by dx and around the view's
    own X axis by dy. ``rate``: radians per pixel, one number or (sideways, up / down); ``reverse``: the sideways
    direction (default: from ``q``, reversed while the view is upside down)."""
    rx, ry = rate if isinstance(rate, tuple) else (rate, rate)
    if reverse is None:
        reverse = upside_down(q)
    x_axis = q @ Vector((1.0, 0.0, 0.0))
    turned = Quaternion((0.0, 0.0, 1.0), -dx * rx * reverse) @ Quaternion(x_axis, dy * ry) @ q
    turned.normalize()
    return turned


class CameraTumble:
    """A tumble in a camera view moves the camera (Lock Camera to View): the camera turns like ``turntable``
    around the point on its axis at the depth of the view centre, its top parent moves instead when the camera's
    Camera Parent Lock is on, and locked channels stay. Every step is taken from the press, so the drag can be put
    back exactly."""

    def __init__(self, context, camera):
        rv = context.region_data
        m = camera.matrix_world.normalized()
        self.camera = camera.name
        self.rotation = m.to_quaternion()
        eye = m.translation
        forward = self.rotation @ Vector((0.0, 0.0, -1.0))
        depth = forward.dot(rv.view_location - eye)
        if depth < 1e-6:                           # the view centre behind the camera
            depth = 1.0
        self.pivot = eye + forward * depth
        self.view = (rv.view_location.copy(), rv.view_distance)
        rv.view_location, rv.view_distance = self.pivot, depth     # the view centre on the camera's axis
        target = camera
        if camera.use_camera_lock_parent:
            while target.parent is not None:
                target = target.parent
        self.name = target.name
        self.world = target.matrix_world.copy()
        self.basis = target.matrix_basis.copy()
        self.channels = (target.location.copy(), target.rotation_euler.copy(), target.rotation_quaternion.copy(),
                         tuple(target.rotation_axis_angle), target.scale.copy())

    def turn(self, dx, dy, rate):
        """The camera after a drag of (dx, dy) px from the press (``rate`` as for ``turntable``)."""
        ob = bpy.data.objects.get(self.name)
        if ob is None:
            return
        spin = (turntable(self.rotation, dx, dy, rate) @ self.rotation.inverted()).to_matrix().to_4x4()
        ob.matrix_world = Matrix.Translation(self.pivot) @ spin @ Matrix.Translation(-self.pivot) @ self.world
        loc, eul, quat, axis_angle, scale = self.channels
        if ob.rotation_mode not in {'QUATERNION', 'AXIS_ANGLE'}:     # the Euler angles nearest the old ones
            ob.rotation_euler = ob.rotation_euler.to_matrix().to_euler(ob.rotation_mode, eul)
        for i in range(3):
            if ob.lock_location[i]:
                ob.location[i] = loc[i]
            if ob.lock_rotation[i]:
                ob.rotation_euler[i] = eul[i]
                ob.rotation_quaternion[i + 1] = quat[i + 1]
                ob.rotation_axis_angle[i + 1] = axis_angle[i + 1]
            if ob.lock_scale[i]:
                ob.scale[i] = scale[i]
        if ob.lock_rotations_4d and ob.lock_rotation_w:
            ob.rotation_quaternion[0] = quat[0]
            ob.rotation_axis_angle[0] = axis_angle[0]

    def cancel(self, context):
        ob = bpy.data.objects.get(self.name)
        if ob is not None:
            ob.matrix_basis = self.basis
        rv = context.region_data
        rv.view_location, rv.view_distance = self.view


def orbit_pivot(context):
    """The point the tumble turns around when Blender's Orbit Around Selection is on (read, never written): the
    middle of the selected points in edit mode, of the selected bones in pose mode, of the selected objects'
    origins otherwise; None (the view centre, Maya's center of interest) when it is off or nothing is selected."""
    if not context.preferences.inputs.use_rotate_around_active:
        return None
    points = []
    ob = context.active_object
    if context.mode == 'EDIT_MESH' and ob is not None and ob.type == 'MESH':
        import bmesh
        mw = ob.matrix_world
        points = [mw @ v.co for v in bmesh.from_edit_mesh(ob.data).verts if v.select and not v.hide]
    elif context.mode == 'POSE' and ob is not None and ob.pose is not None:
        mw = ob.matrix_world
        points = [mw @ pb.head for pb in ob.pose.bones if pb.bone.select]
    if not points:
        points = [o.matrix_world.translation for o in (context.selected_objects or ())]
    if not points:
        return None
    return sum(points, Vector()) / len(points)


class ALLSET_OT_tumble_drag(bpy.types.Operator):
    """Tumble the view (Maya Alt+LMB); locked in axis-aligned ortho views"""
    bl_idname = "allset.tumble_drag"
    bl_label = "Tumble"
    bl_options = {'BLOCKING', 'GRAB_CURSOR', 'INTERNAL'}

    button: bpy.props.EnumProperty(items=[(b, b, "") for b in CHORD_BUTTONS], options={'SKIP_SAVE'})
    shift_lock: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE', 'HIDDEN'})

    @classmethod
    def poll(cls, context):
        rv3d = context.region_data
        return rv3d is not None and context.area is not None and context.area.type == 'VIEW_3D' \
            and not rv3d.lock_rotation

    def invoke(self, context, event):
        rv3d = context.region_data
        self._rates = tumble_rates(context)
        self._last = (event.mouse_x, event.mouse_y)
        self._total = [0.0, 0.0]          # the drag that turns the view, from the press (one axis while Shift)
        self._view0 = (rv3d.view_perspective, rv3d.view_rotation.copy(), rv3d.view_location.copy(),
                       rv3d.view_distance)
        self._camera = None
        if rv3d.view_perspective == 'CAMERA':
            from . import camera_nav_undo
            cam = camera_nav_undo.view_camera(context)
            if cam is not None:
                self._camera = CameraTumble(context, cam)
                camera_nav_undo.begin(cam)
            else:
                rv3d.view_perspective = 'PERSP'
        elif (rv3d.view_perspective == 'ORTHO' and rv3d.is_orthographic_side_view
              and context.preferences.inputs.use_auto_perspective):
            rv3d.view_perspective = 'PERSP'           # Blender's Auto Perspective, as its rotate does
        self._rot0 = rv3d.view_rotation.copy()
        self._loc0 = rv3d.view_location.copy()
        self._reverse = upside_down(self._camera.rotation if self._camera is not None else self._rot0)
        self._pivot = orbit_pivot(context) if self._camera is None else None
        self._shift = self.shift_lock or bool(event.shift)
        self._axis = None
        self._since_shift = [0.0, 0.0]
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _move(self, dx, dy):
        if not self._shift:
            self._total[0] += dx
            self._total[1] += dy
            return
        if self._axis is None:
            self._since_shift[0] += dx
            self._since_shift[1] += dy
            self._axis = choose_axis(*self._since_shift)
            if self._axis is None:
                return
            dx, dy = self._since_shift
        ox, oy = locked_offset(self._axis, dx, dy)
        self._total[0] += ox
        self._total[1] += oy

    def _apply(self, context):
        tx, ty = self._total
        if self._camera is not None:
            self._camera.turn(tx, ty, self._rates)
            return
        rv3d = context.region_data
        rot = turntable(self._rot0, tx, ty, self._rates, self._reverse)
        rv3d.view_rotation = rot
        if self._pivot is not None:      # the view centre turns around the selection with the view
            turn = rot @ self._rot0.inverted()
            rv3d.view_location = self._pivot + turn @ (self._loc0 - self._pivot)

    def _restore(self, context):
        rv3d = context.region_data
        if self._camera is not None:
            self._camera.cancel(context)
            return
        persp, rot, loc, dist = self._view0
        rv3d.view_rotation, rv3d.view_location, rv3d.view_distance = rot, loc, dist
        rv3d.view_perspective = persp

    def _end(self):
        if self._camera is not None:
            # Maya: a camera move is no undo step (#775); an undo of anything else leaves the camera here
            from . import camera_nav_undo
            camera_nav_undo.end(bpy.data.objects.get(self._camera.camera))

    def modal(self, context, event):
        if context.region_data is None:
            self._end()
            return {'CANCELLED'}
        if event.type in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'}:
            x, y = event.mouse_x, event.mouse_y
            dx, dy = x - self._last[0], y - self._last[1]
            self._last = (x, y)
            if dx or dy:
                self._move(dx, dy)
                self._apply(context)
                context.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if event.type in SHIFT_KEYS and event.value in {'PRESS', 'RELEASE'}:
            shift = event.value == 'PRESS'
            if shift != self._shift:
                self._shift, self._axis, self._since_shift = shift, None, [0.0, 0.0]
                if not shift:
                    return self._shift_released(context)
            return {'RUNNING_MODAL'}
        if event.type == self.button and event.value == 'RELEASE':
            self._end()
            return {'FINISHED'}
        if (event.type in CHORD_BUTTONS and event.type != self.button and event.value in {'PRESS', 'DOUBLE_CLICK'}
                and any(op.bl_idname in {"ALLSET_OT_dolly", "ALLSET_OT_nav_chord"}
                        for op in live_refs.running_modals(context.window))):
            self._end()          # Alt+LMB+MMB: the chord watcher in front has started the dolly
            return {'FINISHED'}
        if (event.type == 'ESC' or event.type == 'RIGHTMOUSE') and event.value == 'PRESS':
            self._restore(context)
            self._end()
            context.area.tag_redraw()
            return {'CANCELLED'}
        return {'RUNNING_MODAL'}

    def _shift_released(self, context):
        """Shift let go: free again; an Alt+Shift drag gets the chord watcher of a free tumble now."""
        if not self.shift_lock:
            return {'RUNNING_MODAL'}
        self.shift_lock = False
        from .. import preferences
        if preferences.get(context).tumble_snap:      # the free tumble of Snap Tumble to Axis Views is Blender's
            self._end()
            _start_blender_tumble(context, self.button == 'LEFTMOUSE')
            return {'FINISHED'}
        if self.button == 'LEFTMOUSE':
            bpy.ops.allset.nav_chord('INVOKE_DEFAULT', held={'LEFTMOUSE'})
        return {'RUNNING_MODAL'}
