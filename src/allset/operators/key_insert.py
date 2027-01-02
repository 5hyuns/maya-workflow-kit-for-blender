# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya Insert Key (Alt+I, Ctrl+Shift+W/E/R), Nudge Keys (Shift+( / )) and Select Previous / Next Key (Ctrl+Alt+, / .).

Maya runtime commands:
InsertKeyTranslate / Rotate / Scale = ``cmds.setKeyframe(insert=True, attribute="translate" / ...)``, InsertKey =
Insert Key (curves with selected Graph Editor keys, else the Graph Editor's curves, else the selection's),
Nudge (a key landing on another key's time stays just beside it, both kept; a driven key moves one frame's worth of
its driver's value) =
``cmds.keyframe(animation="keys", relative=True, option="over", timeChange=±1)``, SelectNext/PreviousKey
(from the last selected key: find the next / previous key, select only it, go there).

An insert keeps the curve's shape: the segment is split here (de Casteljau) and, like Maya, the new key and the keys
on either side get Fixed tangents (aligned handles), so a later edit of other keys doesn't reshape the inserted span.
"""

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty

from .. import results
from .. import undo_steps
from . import key_nodes, key_scope, time_keys, time_range
from .graph_keys import _driven_curves
from .. import i18n

CHANNELS = {"TRANSLATE": ("location",),
            "ROTATE": ("rotation_euler", "rotation_quaternion", "rotation_axis_angle"),
            "SCALE": ("scale",)}
_PIN = {'AUTO': 'ALIGNED', 'AUTO_CLAMPED': 'ALIGNED', 'VECTOR': 'FREE'}
EPS = 1e-4


# --- shape-keeping insert ---------------------------------------------------------------------------

def _lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def bezier_x(p0, p1, p2, p3, t):
    s = 1.0 - t
    return s * s * s * p0[0] + 3 * s * s * t * p1[0] + 3 * s * t * t * p2[0] + t * t * t * p3[0]


def solve_t(p0, p1, p2, p3, x):
    """Bezier parameter whose x is ``x`` (x(t) is monotonic for a valid F-curve segment): bisection."""
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = (lo + hi) * 0.5
        if bezier_x(p0, p1, p2, p3, mid) < x:
            lo = mid
        else:
            hi = mid
    return (lo + hi) * 0.5


def split(p0, p1, p2, p3, t):
    """de Casteljau: (left handle of p0's next ... ) -> (p01, p012, p0123, p123, p23)."""
    p01, p12, p23 = _lerp(p0, p1, t), _lerp(p1, p2, t), _lerp(p2, p3, t)
    p012, p123 = _lerp(p01, p12, t), _lerp(p12, p23, t)
    return p01, p012, _lerp(p012, p123, t), p123, p23


def _pin(kp):
    kp.handle_left_type = _PIN.get(kp.handle_left_type, kp.handle_left_type)
    kp.handle_right_type = _PIN.get(kp.handle_right_type, kp.handle_right_type)


def _at(fc, x):
    return next((kp for kp in fc.keyframe_points if abs(kp.co.x - x) < EPS), None)


def insert_keep_shape(fc, frame):
    """Insert a key at ``frame`` on its current curve value without changing the curve; it is not selected.
    Returns True if added."""
    pts = fc.keyframe_points
    if _at(fc, frame) is not None:
        return False
    picked = key_scope.key_picks(fc)
    value = fc.evaluate(frame)
    before = [kp for kp in pts if kp.co.x < frame]
    after = [kp for kp in pts if kp.co.x > frame]
    prev = max(before, key=lambda k: k.co.x) if before else None
    nxt = min(after, key=lambda k: k.co.x) if after else None
    for kp in (prev, nxt):
        if kp is not None:
            _pin(kp)
    plan = None
    if prev is not None and nxt is not None and prev.interpolation == 'BEZIER':
        p0, p1 = tuple(prev.co), tuple(prev.handle_right)
        p2, p3 = tuple(nxt.handle_left), tuple(nxt.co)
        p01, p012, mid, p123, p23 = split(p0, p1, p2, p3, solve_t(p0, p1, p2, p3, frame))
        value = mid[1]
        plan = (p01, p012, p123, p23)
    interp = (prev or nxt).interpolation if (prev or nxt) else 'BEZIER'
    ref = (prev.co.x if prev else None, nxt.co.x if nxt else None)
    pts.insert(frame, value, options={'FAST'})          # invalidates the old KeyframePoint references
    kp = _at(fc, frame)
    kp.interpolation = interp
    kp.handle_left_type = kp.handle_right_type = 'ALIGNED'
    if plan is not None:
        p01, p012, p123, p23 = plan
        prev, nxt = _at(fc, ref[0]), _at(fc, ref[1])
        prev.handle_right = p01
        nxt.handle_left = p23
        kp.handle_left, kp.handle_right = p012, p123
    else:
        # linear / constant segment or outside the keys: flat handles a third of the way to the neighbours
        dl = (frame - ref[0]) / 3.0 if ref[0] is not None else 1.0
        dr = (ref[1] - frame) / 3.0 if ref[1] is not None else 1.0
        kp.handle_left = (frame - dl, value)
        kp.handle_right = (frame + dr, value)
        if ref[0] is not None and ref[1] is None:            # past the last key: keep that key's right side flat
            last = _at(fc, ref[0])
            last.handle_right = (last.co.x + dl, last.co.y)
        if ref[1] is not None and ref[0] is None:            # before the first key
            first = _at(fc, ref[1])
            first.handle_left = (first.co.x - dr, first.co.y)
    fc.update()
    key_scope.select_picks(fc, picked)
    return True


# --- which curves -------------------------------------------------------------------------------------

def _graph(context):
    sp = getattr(context, "space_data", None)
    return sp is not None and sp.type == 'GRAPH_EDITOR'


def _key_editor(context):
    """Graph Editor or a Dope Sheet that isn't the Time Slider: keys are selected there."""
    sp = getattr(context, "space_data", None)
    if sp is None:
        return False
    return sp.type == 'GRAPH_EDITOR' or (sp.type == 'DOPESHEET_EDITOR' and sp.ui_mode != 'TIMELINE')


def channel_curves(node, channels):
    """The node's existing curves for Maya translate / rotate / scale (bones: their own pose.bones paths)."""
    pre = time_keys.prefix(node)
    props = CHANNELS[channels]
    out = []
    for fc in time_keys.node_fcurves(node):
        path = fc.data_path[len(pre) + 1:] if pre else fc.data_path
        if path in props:
            out.append(fc)
    return out


def node_curves(context):
    return [fc for node in time_keys.nodes(context) for fc in time_keys.node_fcurves(node)]


def insert_curves(context, channels):
    if channels != 'ALL':
        return [fc for node in time_keys.nodes(context) for fc in channel_curves(node, channels)]
    if _graph(context):
        editable = list(getattr(context, "editable_fcurves", None) or ())
        driven = _driven_curves(context)
        chosen = [fc for fc in editable + driven if any(kp.select_control_point for kp in fc.keyframe_points)]
        return chosen or list(getattr(context, "visible_fcurves", None) or editable) + driven
    return node_curves(context)


def insert_keys(context, channels='ALL', hold=False):
    """Insert a key on ``channels``' curves at the current time, keeping their shape. ``hold`` (Key > Hold Current
    Keys, like Maya): every animated channel of the selected nodes, wherever the command is run from, and a channel
    locked in the Channel Box is not keyed (the Set Key rule)."""
    frame = context.scene.frame_current
    if hold:
        held = set()
        for node in time_keys.nodes(context):
            held |= key_nodes.channel_box_locked(node)
        curves = [fc for fc in node_curves(context) if fc.as_pointer() not in held]
    else:
        curves = insert_curves(context, channels)
    added = 0
    for fc in curves:
        if key_nodes.may_edit(fc, 'KEYS') and insert_keep_shape(fc, frame):
            added += 1
            if fc.driver is not None:
                fc.id_data.update_tag()         # a driven-key curve: its channel is evaluated again
    return curves, added


# --- nudge --------------------------------------------------------------------------------------------

def _matches(x, xs):
    return any(abs(x - v) < EPS for v in xs)


BESIDE = 0.011     # frames: the closest two keys stay apart (FCurve.update merges keys nearer than 0.01)


def passes_keys(fc, xs, dx):
    """True when a key at frames ``xs`` moved by dx would pass a key that stays (landing on it doesn't count).
    ``fc`` may be a list of curves read as one channel (a joint's Translate on more than one bone curve)."""
    curves = fc if isinstance(fc, (list, tuple)) else (fc,)
    others = [kp.co.x for c in curves for kp in c.keyframe_points if not _matches(kp.co.x, xs)]
    for x in xs:
        lo, hi = sorted((x, x + dx))
        if any(lo + BESIDE < o < hi - BESIDE for o in others):
            return True
    return False


def move_keys(fc, xs, dx, step=1.0, land='REPLACE', tangents=True):
    """The one owner for moving keys in time (Nudge Keys, the script command keyframe -timeChange): the keys at
    frames ``xs`` move by dx. ``land`` = what a key landing on another key's time does, like Maya: 'REPLACE' (as the
    drags) replaces it (``time_range.clashes``); 'BESIDE' (Nudge, keyframe -timeChange) keeps both, the moved key just
    beside the other on the side it came from. ``step`` = one frame along the curve's axis. Afterwards the keys take
    Maya's tangent shapes again (``key_scope.after_move``) unless ``tangents`` is False (the caller does that)."""
    pts = fc.keyframe_points
    moved = {i for i, kp in enumerate(pts) if _matches(kp.co.x, xs)}
    if land == 'BESIDE':
        others = [kp.co.x for i, kp in enumerate(pts) if i not in moved]
        for i in moved:
            to = pts[i].co.x + dx
            hit = next((o for o in others if abs(o - to) < BESIDE * step), None)
            if hit is not None:
                to = hit - BESIDE * step if dx > 0 else hit + BESIDE * step
            time_keys._move(pts[i], to - pts[i].co.x)
    else:
        for i in moved:
            time_keys._move(pts[i], dx)
        for i in time_range.clashes([kp.co.x for kp in pts], moved, step):
            pts.remove(pts[i])
    if tangents:
        from .key_scope import after_move
        after_move(fc)
    else:
        fc.update()


def driver_frame(fc, scene):
    """What one frame is along a driven-key curve's axis, like Maya: one frame in seconds (1/24 at 24 fps) of the
    driver's value in its Maya unit."""
    from . import driven_key_channels as dkc
    from .key_scope import path_unit
    seconds = (scene.render.fps_base or 1.0) / scene.render.fps
    if not dkc.is_sdk(fc):
        return seconds                  # a driver made elsewhere: its value as it is
    return seconds * path_unit(dkc._target(fc).data_path) * dkc.fcurve_scale(fc)


def _nudge_driven(fc, xs, frames, scene):
    """``move_keys`` on a driven-key curve; its Maya auto tangents stay automatic."""
    from . import graph_driven_keys as gdk
    step = driver_frame(fc, scene)
    dx = frames * step
    auto = [fc.keyframe_points[i].co.x for i in gdk.auto_indices(fc)]
    auto = [x + dx if _matches(x, xs) else x for x in auto]
    move_keys(fc, xs, dx, step, land='BESIDE', tangents=False)
    gdk.keep_auto(fc, {i for i, kp in enumerate(fc.keyframe_points) if _matches(kp.co.x, auto)})
    time_keys._maya_auto(fc)
    fc.update()
    fc.id_data.update_tag()


def nudge(context, dx):
    """Move the selected keys (Graph Editor / Dope Sheet; driven keys too), else the Channel Box nodes' Time Slider keys
    (Shift range or current frame; the range / frame moves with them). Returns the number of keys moved."""
    n = 0
    if _key_editor(context):
        for fc in key_nodes.editable(getattr(context, "editable_fcurves", None) or (), 'KEYS'):
            xs = [kp.co.x for kp in fc.keyframe_points if kp.select_control_point]
            if xs:
                n += len(xs)
                move_keys(fc, xs, dx, land='BESIDE')
        for fc in _driven_curves(context):
            xs = [kp.co.x for kp in fc.keyframe_points if kp.select_control_point]
            if xs:
                n += len(xs)
                _nudge_driven(fc, xs, dx, context.scene)
        return n
    a, b = time_keys.time_range(context)
    for node in time_keys.nodes(context):
        for fc, keys in time_keys.keys_in(node, a, b, 'KEYS'):
            n += len(keys)
            move_keys(fc, [kp.co.x for kp in keys], dx, land='BESIDE')
    if n:
        wm = context.window_manager
        if getattr(wm, "allset_time_range_on", False):
            r0, r1 = wm.allset_time_range
            wm.allset_time_range = (r0 + dx, r1 + dx)
        else:
            context.scene.frame_current = int(round(context.scene.frame_current + dx))
    return n


# --- select previous / next key -------------------------------------------------------------------------

def select_curves(context):
    if _key_editor(context):
        return list(getattr(context, "visible_fcurves", None) or getattr(context, "editable_fcurves", None) or ()) \
            + _driven_curves(context)
    return node_curves(context)


def neighbour_time(times, ref, direction):
    if direction == 'NEXT':
        later = [t for t in times if t > ref + EPS]
        return min(later) if later else None
    earlier = [t for t in times if t < ref - EPS]
    return max(earlier) if earlier else None


def select_key(context, direction):
    """Go to the next / previous key and select only it. Reference time = the selected keys in a Graph Editor /
    Dope Sheet (Maya: the last selected key), else the current frame: elsewhere the key selection isn't visible
    and Blender selects every key it inserts; Maya moves the time to the key it selects, so repeats agree."""
    curves = select_curves(context)
    sel = [kp.co.x for fc in curves for kp in fc.keyframe_points if kp.select_control_point]         if _key_editor(context) else []
    if sel:
        ref = max(sel) if direction == 'NEXT' else min(sel)
    else:
        ref = context.scene.frame_current
    t = neighbour_time([kp.co.x for fc in curves for kp in fc.keyframe_points], ref, direction)
    if t is None:
        return None
    for fc in curves:
        for kp in fc.keyframe_points:
            on = abs(kp.co.x - t) < EPS
            kp.select_control_point = kp.select_left_handle = kp.select_right_handle = on
    context.scene.frame_current = int(round(t))
    return t


# --- operators ----------------------------------------------------------------------------------------

def _redraw(context):
    for area in context.screen.areas if context.screen else ():
        area.tag_redraw()


INSERT_ITEMS = (("ALL", "Insert Key", "Insert a key on the selected curves without changing their shape (Maya Alt+I)"),
                ("TRANSLATE", "Insert Key on Translate", "Insert a key on the translate curves, keeping their shape "
                 "(Maya Ctrl+Shift+W)"),
                ("ROTATE", "Insert Key on Rotate", "Insert a key on the rotate curves, keeping their shape (Maya Ctrl+Shift+E)"),
                ("SCALE", "Insert Key on Scale", "Insert a key on the scale curves, keeping their shape (Maya Ctrl+Shift+R)"))


@undo_steps.no_redo_panel      # no Adjust Last Operation (Maya has none)
class ALLSET_OT_insert_key(bpy.types.Operator):
    """Insert a key at the current time on existing curves without changing their shape (Maya Insert Key)"""
    bl_idname = "allset.insert_key"
    bl_label = "Insert Key"
    bl_options = {'REGISTER', 'UNDO'}

    channels: EnumProperty(items=INSERT_ITEMS, name="Channels", options={'SKIP_SAVE'})
    # Key > Hold Current Keys: every animated channel of the selection (a Channel Box lock keeps its channel out)
    hold: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    @i18n.translated
    def description(cls, context, props):
        return next(d for k, _l, d in INSERT_ITEMS if k == props.channels)

    def execute(self, context):
        curves, added = insert_keys(context, self.channels, self.hold)
        if not curves and self.hold:
            return {'CANCELLED'}        # Maya: nothing animated keys nothing and prints nothing
        if not curves:
            self.report({'WARNING'}, "No animation curves to insert a key on")
            return {'CANCELLED'}
        results.result(self, f"Insert Key: {added} key(s)")
        _redraw(context)
        return {'FINISHED'}


@undo_steps.no_redo_panel      # no Adjust Last Operation (Maya has none)
class ALLSET_OT_nudge_keys(bpy.types.Operator):
    """Move the selected keys one frame (Graph Editor / Dope Sheet), else the selection's keys at the current time
    or in the Time Slider range (Maya Shift+( / Shift+))"""
    bl_idname = "allset.nudge_keys"
    bl_label = "Nudge Keys"
    bl_options = {'REGISTER', 'UNDO'}

    delta: IntProperty(name="Frames", default=1, options={'SKIP_SAVE'})

    def execute(self, context):
        if not nudge(context, self.delta):
            self.report({'WARNING'}, "No keys selected" if _key_editor(context) else "No keys at this time")
            return {'CANCELLED'}
        _redraw(context)
        return {'FINISHED'}


@undo_steps.no_redo_panel      # no Adjust Last Operation (Maya has none)
class ALLSET_OT_select_key(bpy.types.Operator):
    """Go to the next / previous key and select it (Maya Ctrl+Alt+. / Ctrl+Alt+,)"""
    bl_idname = "allset.select_key"
    bl_label = "Select Next / Previous Key"
    bl_options = {'REGISTER', 'UNDO'}

    direction: EnumProperty(items=(("NEXT", "Next", "Go to the next key and select it"),
                                   ("PREVIOUS", "Previous", "Go to the previous key and select it")),
                            name="Direction", options={'SKIP_SAVE'})

    def execute(self, context):
        if select_key(context, self.direction) is None:
            results.result(self, "No more keys")
            return {'CANCELLED'}
        _redraw(context)
        return {'FINISHED'}


classes = (ALLSET_OT_insert_key, ALLSET_OT_nudge_keys, ALLSET_OT_select_key)
