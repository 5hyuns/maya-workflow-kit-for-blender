# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya keys: S = Set Key on every keyable channel, Set Breakdown Key, and the Time Slider key edits
(Cut / Copy / Paste / Delete / Snap / Keys / Tangents / Set Range to).

Maya keys (S keys every keyable attribute); Maya
Time Slider menu (the time slider edits act on the Time Slider's highlighted range: the
Shift-dragged range, else the current frame).

Nodes are the Channel Box's (``ui/cb_nodes.targets``): selected objects, or the selected pose bones
in pose mode (a bone's curves are the armature action's ``pose.bones["n"]...`` curves).

Code: key_nodes (nodes, their curves, the Time Slider range), key_scope (Key menu commands with options, the
animation clipboard); this module keeps the tangent table, Set Key, the Time Slider key edits, the operators and
re-exports the other modules' names.
"""

import bpy
from bpy.props import BoolProperty, EnumProperty

from .. import after_steps
from .. import results
from .. import undo_steps
from .. import i18n
from . import key_scope, saved_options, time_undo
from .key_nodes import (_cb, editable, _in, keys_in, may_edit, _move, node_fcurves, nodes, prefix, slider_fcurves,  # noqa: F401
                        slider_times, time_range, without_deformer_curves)
from .key_scope import (_CLIPBOARD, copy_scope, CurveRef, delete_scope, drop_empty, EPS, KeyScope,  # noqa: F401
                        _offset_value, PASTE_METHODS, paste_scope, scale_scope, scope_curves, scope_nodes, scope_range,
                        slider_keys, _snap, snap_curves, snap_points, snap_scope, value_unit)

# Maya tangent -> (interpolation, handle type or None); FLAT also levels the handles.
# (reused by the Graph Editor tangent buttons)
TANGENTS = {
    "SPLINE": ("BEZIER", 'AUTO'),
    # Linear: a Vector handle side points at the neighbouring key; a segment is straight when both of its keys are
    # linear on the sides facing it (operators/maya_tangents.py)
    "LINEAR": ("BEZIER", 'VECTOR'),
    "CLAMPED": ("BEZIER", 'AUTO_CLAMPED'),
    "STEPPED": ("CONSTANT", None),
    "FLAT": ("BEZIER", 'ALIGNED'),
    "PLATEAU": ("BEZIER", 'AUTO_CLAMPED'),
    "AUTO": ("BEZIER", 'AUTO_CLAMPED'),
    # Fixed keeps the handles where they are; Blender has no
    # Stepped Next: Stepped. BREAK / UNIFY only change the handle type (free / aligned).
    "FIXED": ("BEZIER", 'ALIGNED'),
    "STEPPED_NEXT": ("CONSTANT", None),
    "BREAK": (None, 'FREE'),
    "UNIFY": (None, 'ALIGNED'),
}
# Maya names for the menus / buttons
TANGENT_LABELS = {"AUTO": "Auto", "SPLINE": "Spline", "CLAMPED": "Clamped", "LINEAR": "Linear", "FLAT": "Flat",
                  "STEPPED": "Stepped", "STEPPED_NEXT": "Stepped Next", "PLATEAU": "Plateau", "FIXED": "Fixed",
                  "BREAK": "Break Tangents", "UNIFY": "Unify Tangents"}


def apply_tangent(kp, kind, fc=None):
    """One key's Maya tangent (in and out); with the key's curve ``fc`` the Maya type is remembered for
    operators/maya_tangents.py (Clamped / Plateau / Flat share Blender handle types with others)."""
    interp, handle = TANGENTS[kind]
    if interp is not None:
        kp.interpolation = interp
    if handle is not None:
        kp.handle_left_type = kp.handle_right_type = handle
    if kind == "FLAT":
        kp.handle_left.y = kp.handle_right.y = kp.co.y
    if fc is not None:
        from . import maya_tangents
        maya_tangents.mark(fc, kp, kind)


def _maya_auto(fc):
    """Maya tangent shapes after the curve changed (operators/maya_tangents.py)."""
    from . import maya_tangents
    maya_tangents.apply(fc)


TANGENT_ITEMS = [(k, TANGENT_LABELS.get(k, k.title()), "") for k in TANGENTS]


# --- Set Key ----------------------------------------------------------------------------------

def keyable_channels(node):
    """Maya keyable attributes of a node: the Channel Box's shown channels that are keyable."""
    cb = _cb()
    return [k for k in cb._visible_channels(node) if cb.is_keyable(node, k)]


def keyable_shape_channels(node):
    """The keyable attributes of a node's shape: the SHAPES rows the Channel Box shows that are Maya keyable
    attributes (``cb_values.shape_keyable``), in Channel Box order. A camera: Film Aperture, Focal Length, Lens
    Squeeze Ratio, F Stop, Focus Distance, Shutter Angle, Center Of Interest; a light: Color, Intensity, shadow
    rows, a spot light's Cone / Penumbra Angle and Dropoff; a locator or a mesh: none."""
    if not isinstance(node, bpy.types.Object):
        return []
    cb = _cb()
    return [k for k in cb.shape_keys(node) if cb.is_keyable(node, k) and cb.shape_keyable(node, k)]


def keyable_attributes(node, shape=True):
    """What Maya keys on a node when no attribute is named: its keyable channels and, with ``shape`` (the script
    command setKeyframe without -shape 0, Channel Box Key All Keyable), its shape's keyable attributes. The S key and
    Key > Set Key key with -shape 0: the channels only (``set_key``)."""
    return keyable_channels(node) + (keyable_shape_channels(node) if shape else [])


def open_node_keys(node, context=None, deformers=True, constraints=False):
    """Channel keys of ``node`` from the rows the Channel Box shows under the lead's open INPUTS nodes that a key on
    every keyable attribute keys too, like Maya: opening a blendShape or deformer node there picks it (ls -sl lists it
    first), so S, Key > Set Key, the script command setKeyframe and Key All Keyable key its target weights
    (blendShape1 pCube2) and attributes (``deformers``: the shown deformer rows; Key All Keyable and setKeyframe take a
    picked deformer's keyable attributes from ``picked_node_keys`` / the node's name instead). Opening a constraint
    node does not pick it: only Key All Keyable (``constraints``) keys its weights. A hidden, nonkeyable or driven row
    is left out."""
    cb = _cb()
    keys = _shown_blend_keys(context)
    if deformers:
        keys += cb.shown_deformer_keys(context)
    if constraints:
        keys += cb.shown_weight_keys(context)
    return [k for k in keys if cb.has_channel(node, k) and not cb.is_hidden(node, k) and cb.is_keyable(node, k)
            and cb.driver(node, k) is None]


def _shown_blend_keys(context=None):
    """Channel keys of the target weights the Channel Box shows under the lead's open blendShape node."""
    cb = _cb()
    ob = cb.lead(context)
    if ob is None or cb.is_bone(ob):
        return []
    from ..ui import cb_inputs
    return [cb.BLEND_PREFIX + name for kind, name, _t, _n in cb_inputs.wanted_rows(ob) if kind == "BLEND"]


def selection_keys(node, context=None, shape=False, picked=True, deformers=True, constraints=False,
                   shown_only=False):
    """The one rule for what a key with no attribute named keys on a selected node: its keyable attributes
    (``keyable_attributes``; ``shape``: its shape's too, as the script command setKeyframe and Key All Keyable do, not
    the S key and Key > Set Key), the rows of the open INPUTS nodes Maya keys with it (``open_node_keys``) and, with
    ``picked``, the keyable attributes of the nodes picked beside it (``picked_node_keys``; ``shown_only``: of a
    creation node the rows the Channel Box shows, as Key All Keyable). S, Key > Set Key, Set Key on Animated, Key All
    Keyable and setKeyframe ask here."""
    keys = keyable_attributes(node, shape)
    keys += [k for k in open_node_keys(node, context, deformers, constraints) if k not in keys]
    if picked:
        keys += [k for k in picked_node_keys(node, context, shown_only) if k not in keys]
    return keys


def _node_keyable(ob, md):
    from ..command_line import cmds_shim  # noqa: F401 - loads the script look-alike (cmds_node_attrs is part of it)
    from ..command_line import cmds_node_attrs
    return [k for _a, k in cmds_node_attrs.keyable((ob, md))]


def lead_node_keys(context=None):
    """(object, channel keys) of the deformer node picked by name that leads the selection (select ffd1,
    ``cb_nodes.lead_deformer``): its keyable attributes (``cmds_node_attrs.keyable``), what S, Key All Keyable and the
    script command setKeyframe key then, like Maya. None when no such node leads."""
    from ..ui import cb_nodes
    hit = cb_nodes.lead_deformer(context)
    if hit is None:
        return None
    return hit[0], _node_keyable(hit[0], hit[1])


def picked_node_keys(ob, context=None, shown_only=False):
    """Channel keys on ``ob`` of the deformer nodes picked beside the selected objects (a click opening ffd1 in
    pCube1's INPUTS = select -addFirst ffd1, or select -add ffd1): their keyable attributes, which S, Key > Set Key
    and Key All Keyable key along with the object's own channels, like Maya (pCube1's 10 and ffd1's). ``ob``'s
    creation node picked the same way (polyCube1): its keyable attributes (``creation_keys.channel_keys``; S keys
    Axis X / Y / Z too, Key All Keyable, ``shown_only``, only the rows the Channel Box shows)."""
    from ..ui import cb_nodes
    from . import creation_keys, prim_history
    out = []
    _owner, creation = prim_history.node_of(ob) if isinstance(ob, bpy.types.Object) else (None, None)
    for name in cb_nodes.picked_nodes(context):
        if creation is not None and name == creation["name"]:
            out += [k for k in creation_keys.channel_keys(ob, shown_only) if k not in out]
            continue
        hit = cb_nodes.deformer_node(name)
        if hit is None:
            continue
        from . import deformers
        md = next((m for m in deformers.node_modifiers(hit[1]) if m.id_data == ob), None)
        if md is not None:
            out += [k for k in _node_keyable(ob, md) if k not in out]
    return out


# Maya SetKeyTranslate / SetKeyRotate / SetKeyScale (Shift+W / E / R):
# setKeyframe on the translate / rotate / scale attributes of the selection only. Channel Box keys.
CHANNEL_SETS = {"TRANSLATE": ("tx", "ty", "tz"), "ROTATE": ("rx", "ry", "rz"), "SCALE": ("sx", "sy", "sz")}


def group_locked(context, channels):
    """Every Translate / Rotate / Scale channel (``channels`` of CHANNEL_SETS) of every node Set Key keys is locked:
    Shift+W / E / R key nothing then and say nothing, like Maya."""
    cb = _cb()
    keys = [(node, k) for node in shape_key_nodes(context) for k in CHANNEL_SETS.get(channels, ())
            if cb.has_channel(node, k)]
    return bool(keys) and all(cb.is_locked(node, k) for node, k in keys)


def animated(node, key):
    """The channel already has animation: a curve of its own or, in animation layers, a curve on one of its layers
    (BaseAnimation included). A driven channel has none."""
    cb = _cb()
    state = cb.channel_state(node, key)
    if state != 'LAYERED':
        return state not in (None, 'DRIVEN')
    path, idx, kind = cb.channel_path(key)
    if path is None or key not in cb.MAIN_BY_KEY:
        return True
    if cb._non_euler_rot(node, kind):
        from .. import rotation_display
        path, idx = rotation_display.curve_path(node), -1
    path = cb.full_path(node, path)
    # a joint's Translate: the bone location components it reads (cb_values.joint_curve_indices)
    want = cb.joint_curve_indices(node, key) or ((idx,) if idx >= 0 else None)
    from .anim_layer_tracks import layer_curves, tracks
    return any(fc.data_path == path and (want is None or fc.array_index in want)
               for layer in tracks(node.id_data) for fc in layer_curves(node.id_data, layer))


def shape_key_nodes(context, make=False):
    """The nodes S and Key > Set Key key (``setKeyframe -shape 0``): the selection's nodes without the objects that
    stand for a shape picked by name (select cameraShape1, ``cb_nodes.shape_only``). A shape keys nothing then, like
    Maya: Set Key does not key the selected shapes themselves."""
    from ..ui import cb_nodes
    alone = cb_nodes.shape_only(context)
    return [n for n in nodes(context, make) if not (alone and isinstance(n, bpy.types.Object) and n.name in alone)]


def set_key(context, breakdown=False, channels="", animated_only=False):
    """S: key every keyable channel of every node (or the active keying set); ``breakdown`` (Set Breakdown Key):
    breakdown keys, on the shapes' keyable attributes too; ``channels`` = one of CHANNEL_SETS
    (Shift+W / E / R, Key > Set Key on Translate / Rotate / Scale) keys those three channels, like Maya also one
    that is nonkeyable (shown grey in the Channel Box) or hidden from it; a locked one is left out without a
    message. ``animated_only`` (Key > Set Key on Animated): only the selected nodes'
    channels that already have animation, their shapes' animated attributes too (a camera's animated Focal Length),
    with the same rules (a locked channel is not keyed). Count of channels keyed."""
    scene = context.scene
    keytype = 'BREAKDOWN' if breakdown else 'KEYFRAME'
    if animated_only:
        cb = _cb()
        count = 0
        targets = shape_key_nodes(context, True)
        with key_scope.selection_kept(targets):
            for node in targets:
                for key in selection_keys(node, context, shape=True):
                    if cb.is_keyable(node, key) and animated(node, key):
                        count += bool(cb.keyframe(node, key, keytype))
        return count
    if not channels and scene.keying_sets.active is not None:
        # Maya: with a current character set, S, Key > Set Key and Set Breakdown Key key that character's attributes
        # (and its subcharacters'), whatever is selected (rule 3); the script setKeyframe keys the selection
        from . import character_sets
        return character_sets.key_current(context, keytype)
    from . import point_keys
    if point_keys.applies(context):
        if channels:
            # Maya component mode: points have no translate / rotate / scale, so Shift+W / E / R key nothing
            return 0
        # Maya component mode: S keys the selected points' X / Y / Z (edges / faces: their vertices)
        return point_keys.key_points(context, keytype)
    led = lead_node_keys(context)
    if led is not None:
        # a deformer node picked by name: its keyable attributes; it has no translate / rotate / scale
        ob, keys = led
        cb = _cb()
        with key_scope.selection_kept([ob]):
            return 0 if channels else sum(bool(cb.keyframe(ob, k, keytype)) for k in keys)
    from . import creation_keys
    alone = creation_keys.lead_keys(context)
    if alone:
        # a creation node picked by name (select polyCube1): its keyable attributes, its object's channels not
        cb = _cb()
        with key_scope.selection_kept([ob for ob, _keys in alone]):
            return 0 if channels else sum(bool(cb.keyframe(ob, k, keytype)) for ob, keys in alone for k in keys)
    only = CHANNEL_SETS.get(channels)
    from ..ui import cb_channels
    cb = _cb()
    count = 0
    targets = shape_key_nodes(context, True)
    with key_scope.selection_kept(targets):
        for node in targets:
            # Channel Box Sync Selection in Graph Editor on: S keys the selected channels (as in Maya)
            synced = None if only is not None else cb_channels.synced_keys(context, node)
            if synced is not None:
                keys = synced
            elif only is not None:
                # the group's channels by name, whatever their keyable flag (setKeyframe -attribute translate)
                keys = [k for k in only if cb.has_channel(node, k)]
            else:
                # the attributes of the deformer and blendShape nodes open in the Channel Box (#339) and of the nodes
                # picked beside it, on every node that has the same deformer (like a typed value); Set Breakdown Key
                # also keys the shape's keyable attributes (Maya -shape 1: a camera's Focal Length), S and Set Key don't
                keys = selection_keys(node, context, shape=breakdown)
            for key in keys:
                if only is not None or cb.is_keyable(node, key):
                    count += bool(cb.keyframe(node, key, keytype))      # a locked channel takes no key (cb_values)
    return count


# --- Time Slider edits ------------------------------------------------------------------------

def delete_keys(context, a, b):
    """Time Slider Delete (and the removal of its Cut): the keys ``key_scope.slider_keys`` gives for a..b; the other
    channels keep their values (``time_hold.values_kept``)."""
    from . import time_hold
    from .key_scope import ids_of, remove_keys
    picked = slider_keys(context, a, b)
    if not picked:
        return 0
    n = 0
    with time_hold.values_kept(context, ids_of(nodes(context))) as touch:
        for fc, pts in picked:
            touch(fc)
            n += remove_keys(fc, pts)
    return n


def copy_keys(context, a, b):
    """Time Slider copy (and Cut's): the nodes' keys in a..b onto the animation clipboard (see ``copy_scope``), as long
    as the range is (``slider_times``: 1..11 is 11 frames)."""
    start, end = slider_times(a, b)
    return copy_scope(context, KeyScope(time_range="Start/End", start=start, end=end, slider=True),
                      inside=lambda kp: _in(kp, a, b))


def paste_keys(context, frame, span=None):
    """Time Slider paste at ``frame`` (Merge by default, like Maya): one copied node goes to every node, several in
    order. ``span`` (first, last frame of the range picked in the Time Slider): the keys take the place of the keys in
    the range's frame cells (``_in``), what was copied stretched or squeezed onto the range's times
    (``slider_times``), like Maya; a pasted key can land between two frames."""
    with key_scope.selection_kept(nodes(context)):
        if span is None:
            return paste_scope(context, frame=frame)
        start, end = slider_times(*span)
        return paste_scope(context, time_range="Start/End", start=start, end=end, method="Replace", picked=True)


def _find_curve(node, path, index):
    fcs = _cb()._fcurves(node)
    return fcs.find(path, index=index) if fcs is not None else None


def snap_keys(context, a, b):
    """Time Slider Snap: the selection's keys in the range to whole frames (``key_scope.snap_curves``)."""
    return snap_curves(slider_keys(context, a, b))


def convert_keys(pairs, ktype, context=None):
    """Maya Convert to Key / Convert to Breakdown on [(fcurve, [keyframe points])]: ``ktype`` 'KEYFRAME' /
    'BREAKDOWN'; a curve a lock keeps from key-type edits (``key_nodes.may_edit`` 'TANGENT') is left as it is, and so
    is a channel locked in the Channel Box (Maya converts nothing there). Every entry (Time Slider, Graph Editor / Dope
    Sheet Keys menu, Shift+S marking menu) runs this. Count converted."""
    from .key_nodes import channel_box_locked
    held = set()
    for node in nodes(context):
        held |= channel_box_locked(node)
    n = 0
    for fc, pts in pairs:
        if not may_edit(fc, 'TANGENT') or fc.as_pointer() in held:
            continue
        for kp in pts:
            kp.type = ktype
            n += 1
    return n


def set_key_type(context, a, b, ktype):
    """Time Slider Convert to Key / Breakdown: the selection's keys in the range (``convert_keys``)."""
    return convert_keys([p for node in nodes(context) for p in keys_in(node, a, b)], ktype, context)


def inbetween(context, frame, delta):
    """Add (+1) / Remove (-1) Inbetween from the Time Slider on the selected nodes' curves
    (``graph_key_edits.inbetween_curves``)."""
    from . import graph_key_edits
    curves = [fc for node in nodes(context) for fc in editable(slider_fcurves(node), 'CHANNEL', node)]
    return graph_key_edits.inbetween_curves(curves, frame, delta)


def set_tangent(context, a, b, kind):
    n = 0
    for node in nodes(context):
        for fc, pts in keys_in(node, a, b, 'TANGENT'):
            for kp in pts:
                apply_tangent(kp, kind, fc)
                n += 1
            fc.update()
            _maya_auto(fc)
    return n


def key_span(context):
    """(first, last) key frame of the nodes' Time Slider curves, or None."""
    frames = [kp.co.x for node in nodes(context) for fc in slider_fcurves(node) for kp in fc.keyframe_points]
    return (int(round(min(frames))), int(round(max(frames)))) if frames else None


# --- operators ----------------------------------------------------------------------------------

def _redraw(context):
    for area in context.screen.areas if context.screen else ():
        area.tag_redraw()


def global_key_applies(context, channels="ALL"):
    """Shift+W / E / R from any editor key the object / pose selection and the joints picked in skeleton Edit
    mode; the other edit modes and the paint and sculpt modes keep their own keys for them. S from any editor also
    keys the selected points in component mode, like S over the viewport."""
    if context.mode in {'OBJECT', 'POSE', 'EDIT_ARMATURE'}:
        return True
    from . import point_keys
    return channels == 'ALL' and point_keys.applies(context)


@undo_steps.no_redo_panel      # no Adjust Last Operation (Maya has none)
class ALLSET_OT_set_key(bpy.types.Operator):
    """Set a key on every keyable channel of the selection (Maya S); the active keying set if there is one"""
    bl_idname = "allset.set_key"
    bl_label = "Set Key"
    bl_options = {'REGISTER', 'UNDO'}

    breakdown: BoolProperty(name="Breakdown", description="Set a breakdown key (Maya Set Breakdown Key)",
                            options={'SKIP_SAVE'})
    channels: EnumProperty(name="Channels", items=(("ALL", "All Keyable", "Every keyable channel"),
                                                   ("TRANSLATE", "Translate", "Translate X / Y / Z (Maya Shift+W)"),
                                                   ("ROTATE", "Rotate", "Rotate X / Y / Z (Maya Shift+E)"),
                                                   ("SCALE", "Scale", "Scale X / Y / Z (Maya Shift+R)")),
                           default="ALL", options={'SKIP_SAVE'})   # not "": Blender reads it as a separator (QA B)
    global_key: BoolProperty(name="Global Key",
                             description="Run from a global hotkey: only in object / pose mode (S also in component "
                                         "mode)",
                             options={'HIDDEN', 'SKIP_SAVE'})
    # Key > Set Key on Animated: only the channels that already have animation
    animated_only: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    use_saved: saved_options.flag()

    @classmethod
    def poll(cls, context):
        return context.scene.keying_sets.active is not None or _cb().lead(context) is not None

    def invoke(self, context, _event):
        if self.global_key and not global_key_applies(context, self.channels):
            return {'PASS_THROUGH'}
        return saved_options.invoke(self, context, "Key/Set Key")

    def execute(self, context):
        res = saved_options.execute(self, context, "Key/Set Key")
        if res is not None:
            return res
        n = set_key(context, self.breakdown, "" if self.channels == 'ALL' else self.channels, self.animated_only)
        if n == 0 and self.animated_only:
            return {'CANCELLED'}        # Maya: nothing animated keys nothing and prints nothing
        if n == 0:
            from . import point_keys
            # Maya: silent on points, and when the group's channels are all locked
            if not (self.channels != 'ALL' and (point_keys.applies(context)
                                                or group_locked(context, self.channels))):
                self.report({'WARNING'}, "Nothing keyable selected")
            return {'CANCELLED'}
        # Maya prints nothing for a key (#100: Blender's "Successfully added ... keying set" text is gone too)
        _redraw(context)
        return {'FINISHED'}


ACTIONS = (("CUT", "Cut", "Remove keys and place on the animation clipboard"),
           ("COPY", "Copy", "Copy keys and place on the animation clipboard"),
           ("PASTE", "Paste", "Paste keys from the animation clipboard at the current time, or at the start of the "
                            "picked range"),
           ("DELETE", "Delete", "Delete keys but do not place on the animation clipboard"),
           ("SNAP", "Snap", "Snap keys to whole frames"),
           ("TO_KEY", "Convert to Key", "Change existing breakdowns into keys"),
           ("TO_BREAKDOWN", "Convert to Breakdown", "Change existing keys into breakdowns"),
           ("ADD_INBETWEEN", "Add Inbetween", "Move every key after the current time one frame later"),
           ("REMOVE_INBETWEEN", "Remove Inbetween", "Move every key after the current time one frame earlier"),
           ("TANGENT", "Tangent", "Set in and out tangents"))


class ALLSET_OT_time_keys(after_steps.RowEntry, bpy.types.Operator):
    """Edit the selection's keys in the Time Slider range (Shift-drag), else at the current frame (Maya Time Slider menu)"""
    bl_idname = "allset.time_keys"
    bl_label = "Time Slider Keys"
    bl_options = {'REGISTER', 'UNDO'}

    action: EnumProperty(name="Action", items=ACTIONS, options={'SKIP_SAVE'})
    tangent: EnumProperty(name="Tangent", items=TANGENT_ITEMS, options={'SKIP_SAVE'})
    # the Key / Edit > Keys menu items run with the default option values, like Maya (Time range All);
    # the Time Slider menu acts on its range / the current frame
    time_range: EnumProperty(name="Time Range", options={'SKIP_SAVE'}, items=(
        ('SLIDER', "Time Slider", "The Shift-dragged Time Slider range, else the current frame"),
        ('ALL', "All", "Every key of the selection (Maya Key menu, default Time range All)")))

    @classmethod
    @i18n.translated
    def description(cls, context, props):
        return next(d for k, _l, d in ACTIONS if k == props.action)

    @classmethod
    def poll(cls, context):
        return _cb().lead(context) is not None

    def execute(self, context):
        a, b = time_range(context)
        frame = context.scene.frame_current
        act = self.action
        if self.time_range == 'ALL' and act in ("COPY", "CUT", "DELETE", "SNAP"):
            scope = KeyScope()
            if act == "COPY":
                n = copy_scope(context, scope)
            elif act == "SNAP":
                n = snap_scope(context, scope)
            else:
                n = delete_scope(context, scope, clipboard=act == "CUT")
            results.result(self, f"{dict((k, l) for k, l, _d in ACTIONS)[act]}: {n} key(s)")
            _redraw(context)
            return {'FINISHED'}
        if act == "COPY":
            n = copy_keys(context, a, b)
        elif act == "CUT":
            n = copy_keys(context, a, b)
            delete_keys(context, a, b)
        elif act == "PASTE" and self.time_range == 'ALL':
            n = key_scope.paste_menu(context)       # at the current time, whatever range is picked
        elif act == "PASTE":
            n = paste_keys(context, frame, (a, b) if b > a else None)
        elif act == "DELETE":
            n = delete_keys(context, a, b)
            context.window_manager.allset_time_range_on = False     # Maya: the highlight goes with the keys
        elif act == "SNAP":
            n = snap_keys(context, a, b)
        elif act in ("TO_KEY", "TO_BREAKDOWN"):
            n = set_key_type(context, a, b, 'KEYFRAME' if act == "TO_KEY" else 'BREAKDOWN')
        elif act in ("ADD_INBETWEEN", "REMOVE_INBETWEEN"):
            n = inbetween(context, frame, 1 if act == "ADD_INBETWEEN" else -1)
        else:
            n = set_tangent(context, a, b, self.tangent)
        results.result(self, f"{dict((k, l) for k, l, _d in ACTIONS)[act]}: {n} key(s)")
        _redraw(context)
        return {'FINISHED'}


def sound_span(scene):
    """(start, end) of the Time Slider sound: from the sound's offset to the whole frame its end falls in, like Maya.
    Blender has no "displayed" sound: the active sound strip, else the first one."""
    from .. import compat
    if scene.sequence_editor is None:
        return None
    sounds = sorted((s for s in compat.strips(scene.sequence_editor) if s.type == 'SOUND'),
                    key=lambda s: s.frame_final_start)
    if not sounds:
        return None
    act = scene.sequence_editor.active_strip
    s = act if act in sounds else sounds[0]
    return int(s.frame_final_start), int(s.frame_final_end)


class ALLSET_OT_time_set_range(after_steps.RowEntry, bpy.types.Operator):
    """Set the playback range (Maya Time Slider > Set Range to)"""
    bl_idname = "allset.time_set_range"
    bl_label = "Set Range to"
    bl_options = {'REGISTER', 'UNDO'}

    mode: EnumProperty(items=(("START_END", "Start/End", "Playback range = animation range"),
                              ("MIN_MAX", "Min/Max", "Playback range = first and last keys of the selection"),
                              ("SELECTED", "Selected", "Playback range = the Shift-dragged Time Slider range"),
                              ("SOUND", "Sound Length", "Playback range = the sound's start to its end")),
                       options={'SKIP_SAVE'})

    def execute(self, context):
        scene, wm = context.scene, context.window_manager
        if self.mode == "START_END":
            a, b = scene.frame_start, scene.frame_end
        elif self.mode == "MIN_MAX":
            span = key_span(context)
            if span is None:
                self.report({'WARNING'}, "No keys found. Cannot determine min/max of animation range.")
                return {'CANCELLED'}
            a, b = span
        elif self.mode == "SOUND":
            span = sound_span(scene)
            if span is None:
                self.report({'ERROR'}, "No sound to take the range from: import a sound first (Audio > Import "
                                       "Audio...)")
                return {'CANCELLED'}
            a, b = span
        else:
            if not getattr(wm, "allset_time_range_on", False):
                self.report({'WARNING'}, "No range selected. Use Shift-LMB to select a range.")
                return {'CANCELLED'}
            a, b = time_range(context)
        from ..ui import range_bar
        range_bar.set_playback(scene, int(a), int(max(a, b)))
        return {'FINISHED'}


def jump_frame(frames, current, forward, span=None):
    """Maya Next / Previous Key: the first key time after (before) ``current``; past the last (first) key it goes
    round to the first (last). ``span`` (start, end): only the keys the Time Slider shows, those in the playback
    range, count (Maya). A key between frames is gone to where it is. None without keys."""
    times = sorted({round(float(f), 3) for f in frames
                    if span is None or span[0] - 1e-6 <= f <= span[1] + 1e-6})
    if not times:
        return None
    if forward:
        later = [f for f in times if f > current + 1e-6]
        return later[0] if later else times[0]
    earlier = [f for f in times if f < current - 1e-6]
    return earlier[-1] if earlier else times[-1]


def set_time(scene, t):
    """Current time ``t``: a time between frames is kept (frame + subframe), like Maya's current time."""
    scene.frame_float = float(round(t)) if abs(t - round(t)) < 1e-6 else float(t)


class ALLSET_OT_key_jump(bpy.types.Operator):
    """Go to the next / previous key the Time Slider shows (Maya . / ,)"""
    bl_idname = "allset.key_jump"
    bl_label = "Jump to Key"
    bl_options = {'UNDO_GROUPED'}
    bl_undo_group = time_undo.FRAMES

    next: BoolProperty(name="Next", default=True, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.scene is not None

    def execute(self, context):
        from ..ui import time_slider
        from ..ui.time_slider_view import playback_range
        scene = context.scene
        frames = [f for f, _bd in time_slider.key_frames(time_slider.tick_nodes(context))]
        frame = jump_frame(frames, scene.frame_float, self.next, playback_range(scene))
        if frame is None:
            return {'CANCELLED'}
        start = scene.frame_float
        set_time(scene, frame)
        time_undo.stepped(self, scene, start)
        return {'FINISHED'}



def step_frame(current, forward, span):
    """Maya Next / Previous Frame: one frame on inside the playback range ``span`` (start, end), round to the other
    end past it (by the range's length, so a time between frames stays between frames); from a time outside the
    range it goes to the range start (next) or end (previous)."""
    a, b = span
    t = float(current)
    if t < a - 1e-6 or t > b + 1e-6:
        return float(a if forward else b)
    t += 1 if forward else -1
    length = b - a + 1
    if t > b + 1e-6:
        t -= length
    elif t < a - 1e-6:
        t += length
    return t


class ALLSET_OT_frame_step(bpy.types.Operator):
    """Go to the next / previous frame of the playback range (Maya Alt+. / Alt+,)"""
    bl_idname = "allset.frame_step"
    bl_label = "Next / Previous Frame"
    bl_options = {'UNDO_GROUPED'}
    bl_undo_group = time_undo.FRAMES

    next: BoolProperty(name="Next", default=True, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.scene is not None

    def execute(self, context):
        from ..ui.time_slider_view import playback_range
        scene = context.scene
        start = scene.frame_float
        set_time(scene, step_frame(start, self.next, playback_range(scene)))
        time_undo.stepped(self, scene, start)
        return {'FINISHED'}

class ALLSET_OT_range_jump(bpy.types.Operator):
    """Go to the start / end of the playback range (Maya Go to Min / Max Frame)"""
    bl_idname = "allset.range_jump"
    bl_label = "Play Range Start / End"
    bl_options = {'UNDO_GROUPED'}
    bl_undo_group = time_undo.FRAMES

    end: BoolProperty(name="End", options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.scene is not None

    def execute(self, context):
        from ..ui.time_slider_view import playback_range
        scene = context.scene
        start = scene.frame_float
        try:
            bpy.ops.screen.frame_jump(end=self.end)      # Blender's jump (it knows a running playback)
        except RuntimeError:                             # no screen in this context
            set_time(scene, playback_range(scene)[1 if self.end else 0])
        time_undo.stepped(self, scene, start)
        return {'FINISHED'}


classes = (ALLSET_OT_set_key, ALLSET_OT_time_keys, ALLSET_OT_time_set_range, ALLSET_OT_key_jump,
           ALLSET_OT_frame_step, ALLSET_OT_range_jump)
