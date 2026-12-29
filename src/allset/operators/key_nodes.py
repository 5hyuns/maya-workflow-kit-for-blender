# SPDX-License-Identifier: GPL-3.0-or-later
"""The nodes the kit's key commands act on and their keys: the picked nodes (``nodes``: selected objects, pose bones in
pose mode, both when objects and joints are picked together), a node's F-curves (``node_fcurves``; a bone: its own ``pose.bones["n"]`` curves), the Time
Slider range (``time_range``), the curves the Time Slider shows and edits (``slider_fcurves``), the keys in it
(``keys_in``) and ``_move`` (a key and its handles in time).

Who may edit a key (``may_edit``, ``editable``), like Maya:

| lock | CHANNEL edits | KEYS edits | PLUG edits | TANGENT edits |
|---|---|---|---|---|
| Channel Box lock (the node's lock flags) | no | yes | no | yes |
| locked animation layer (the layer list) | no | no | yes | yes |
| Lock Channel (the F-curve's or its group's lock) | no | no | no | no |

CHANNEL = edits that name a node's channels: the Time Slider's drag / Delete / Cut / Snap / Inbetween and the Key menu.
KEYS = moving, adding or deleting picked keys: the Graph Editor (drag, Stats fields), Nudge Keys. PLUG = the script
command ``keyframe -edit`` on a node's attribute (``pCube1.tx``): the Channel Box lock keeps it out, a layer lock does
not (it edits the BaseAnimation curve then: ``plug_curve``). TANGENT = tangent and key types (key types also stay
on a channel locked in the Channel Box: ``time_keys.convert_keys``).
Paste: in a key editor CHANNEL, from the Time Slider and the Key menu KEYS.
Blender's own key commands know only Lock Channel: ``locks_held`` puts the other locks on the curves while one runs.
Used by key_scope and time_keys (which re-exports these names for key_insert, graph_key_menu and ui/time_slider).
"""

from contextlib import contextmanager

import bpy


def _cb():
    from ..ui import channel_box
    return channel_box


# --- nodes and their curves ---------------------------------------------------------------

def nodes(context=None, make=False):
    """The nodes every key command keys, shows and edits, the lead first: the Channel Box's key targets
    (``cb_nodes.key_targets``: its targets, in skeleton Edit mode the joints picked there; ``make``: for a command
    that sets keys) and, with objects and joints picked together, both, like Maya's one selection list (pCube1 +
    joint1 selected: S keys the cube's and the joint's channels). A skeleton that stands for its picked joints in
    Object Mode gives those joints, and the objects picked beside the joints in Pose Mode come along
    (``picked_nodes.nodes``)."""
    targets = _cb().key_targets(context, make)
    context = context or bpy.context
    mixed = _mixed_picks(context)
    if mixed is None:
        return targets
    picks, skeletons = mixed
    lead = next(iter(targets), None)
    out = [lead] if lead is not None and lead in picks else []
    out += [n for n in picks if n not in out]
    # the hidden objects picked too (``cb_nodes.targets``), not a skeleton that stands for its joints
    return out + [n for n in targets if n not in out and n not in skeletons]


def _mixed_picks(context):
    """(the picked nodes (Object / PoseBone, pick order), the skeletons whose joints are among them) when objects
    and joints are picked together, else None (the Channel Box's targets are the nodes then)."""
    cb = _cb()
    arm = cb.pose_armature(context)
    if arm is not None:
        if not any(ob.mode != 'POSE' for ob in context.selected_objects):
            return None
    elif context.mode != 'OBJECT' or not any(ob.type == 'ARMATURE' for ob in context.selected_objects):
        return None
    from . import picked_nodes
    picks = picked_nodes.nodes(context)
    if not any(name for _ob, name in picks):
        return None
    return [picked_nodes.resolve(node) for node in picks], [ob for ob, name in picks if name]


def prefix(node):
    """Animation path prefix of a node: ``pose.bones["n"]`` for a bone, "" for an object."""
    return node.path_from_id() if _cb().is_bone(node) else ""


def node_fcurves(node):
    """The node's F-curves (a bone: only its own ``pose.bones["n"]`` curves)."""
    fcs = _cb()._fcurves(node)
    if fcs is None:
        return []
    pre = prefix(node)
    if not pre:
        return list(fcs)
    return [fc for fc in fcs if fc.data_path.startswith(pre + ".") or fc.data_path.startswith(pre + "[")]


def without_deformer_curves(node, curves):
    """``curves`` without those of an object's deformer nodes (``modifiers["squash1"].factor``): in Maya they are the
    deformer node's keys, which the Time Slider shows, steps through and edits while that node is selected, not with
    the deformed object or the handle."""
    mods = getattr(node, "modifiers", None)
    if not mods or not curves:
        return curves
    from . import deformers
    heads = tuple(f'modifiers["{bpy.utils.escape_identifier(md.name)}"]' for md in mods
                  if deformers.base_of(md) is not None)
    if not heads:
        return curves
    return [fc for fc in curves if not fc.data_path.startswith(heads)]


def slider_fcurves(node):
    """The node's curves the Time Slider shows and edits: ``node_fcurves`` without its deformer nodes' curves."""
    return without_deformer_curves(node, node_fcurves(node))


def time_range(context=None):
    """(start, end) the time slider edits act on: the Shift range, else the current frame."""
    context = context or bpy.context
    wm = context.window_manager
    if getattr(wm, "allset_time_range_on", False):
        a, b = wm.allset_time_range
        return min(a, b), max(a, b)
    f = context.scene.frame_current
    return f, f


def slider_times(a, b):
    """(start, end) times of the Time Slider range of whole frames a..b, like Maya: from frame a up to (not including)
    frame b + 1, the cells the frames are drawn in. The one place that says it: which keys are in the range (``_in``),
    how long its copy is and what a paste into it fills."""
    return a, b + 1


def _in(kp, a, b):
    """A key in the Time Slider range of whole frames a..b (``slider_times``): a key between frames belongs to the
    frame before it."""
    start, end = slider_times(a, b)
    return start - 1e-4 <= kp.co.x < end - 1e-4


# --- locks --------------------------------------------------------------------------------

def channel_locked(fc):
    """True with the Graph Editor's Lock Channel on the curve or its group."""
    group = getattr(fc, "group", None)
    return bool(getattr(fc, "lock", False) or (group is not None and group.lock))


def channel_box_locked(node):
    """{curve pointer} of the node's curves whose channels are locked in the Channel Box. A curve that holds several
    channels (a quaternion shown as Rotate X / Y / Z) counts once all of them are locked."""
    cb = _cb()
    keys = {True: [], False: []}
    for key in cb.MAIN_BY_KEY:
        keys[bool(cb.is_locked(node, key))].append(key)
    if not keys[True]:
        return set()
    held, free = ({fc.as_pointer() for key in keys[on] for fc in cb.channel_fcurves(node, key)}
                  for on in (True, False))
    return held - free


def channel_box_nonkeyable(node):
    """{curve pointer} of the node's curves that only nonkeyable channels read (a channel shown grey in the Channel
    Box or hidden from it; custom attributes too). A curve that holds several channels (a quaternion shown as Rotate
    X / Y / Z) counts once none of them is keyable."""
    cb = _cb()
    keys = {True: [], False: []}
    for key in list(cb.MAIN_BY_KEY) + [cb.CUSTOM_PREFIX + k for k in cb.custom_keys(node)]:
        keys[bool(cb.is_keyable(node, key))].append(key)
    if not keys[False]:
        return set()
    free, off = ({fc.as_pointer() for key in keys[on] for fc in cb.channel_fcurves(node, key)}
                 for on in (True, False))
    return off - free


def may_edit(fc, edit, held=()):
    """True when ``edit`` ('CHANNEL' / 'KEYS' / 'PLUG' / 'TANGENT', see the table above) may change the keys of
    ``fc``. ``held`` = ``channel_box_locked`` of the curve's node, for 'CHANNEL' and 'PLUG'."""
    if channel_locked(fc):
        return False
    if edit == 'TANGENT':
        return True
    if edit in ('CHANNEL', 'PLUG') and held and fc.as_pointer() in held:
        return False
    if edit == 'PLUG':
        return True
    from .anim_layer_keys import layer_locked
    return not layer_locked(fc)


def plug_curve(node, key):
    """The curve a script command naming the node's attribute (``keyframe -edit pCube1.tx``) edits, like Maya: the
    channel's curve on the selected animation layer when the attribute is in that layer and the layer isn't locked,
    else its BaseAnimation curve (None when that has none); without layers the channel's curve."""
    return _plug_layer_curve(node, _cb().fcurve(node, key))


def plug_curves(node, key):
    """Every curve a script command naming the node's attribute edits (``plug_curve`` for each): a joint's
    Translate / Rotate / Scale reads more than one bone curve (``cb_values.channel_fcurves``), like Maya's one curve
    of that plug; any other channel its one ``plug_curve``."""
    cb = _cb()
    if cb.joint_curve_indices(node, key) is None:
        fc = plug_curve(node, key)
        return [] if fc is None else [fc]
    return [c for fc in cb.channel_fcurves(node, key) for c in [_plug_layer_curve(node, fc)] if c is not None]


def _plug_layer_curve(node, fc):
    """``fc``, or its BaseAnimation curve when ``fc`` is on a locked animation layer (``plug_curve``)."""
    if fc is None:
        return None
    from .anim_layer_keys import layer_locked
    if not layer_locked(fc):
        return fc
    from . import anim_layers
    act = fc.id_data
    for owner in (node, getattr(node, "id_data", None), anim_layers.blend_node(node)):
        if owner is None or not hasattr(owner, "animation_data"):
            continue
        if any(tr.strips[0].action == act for tr in anim_layers.tracks(owner).values()):
            return anim_layers.base_curve(owner, fc.data_path, fc.array_index)
    return fc


def _held_curves(edit, context=None):
    """The curves a lock Blender doesn't know keeps from ``edit``: those of the locked animation layers and, for
    'CHANNEL', the selected nodes' channels locked in the Channel Box."""
    from .. import compat
    from .anim_layer_keys import action_locked
    out = [fc for act in bpy.data.actions if action_locked(act) for fc in compat.action_fcurves(act)]
    if edit == 'CHANNEL':
        for node in nodes(context):
            held = channel_box_locked(node)
            out += [fc for fc in node_fcurves(node) if fc.as_pointer() in held]
    return out


@contextmanager
def locks_held(edit, context=None):
    """Lock Channel on every curve another lock keeps from ``edit``, for the time one of Blender's own key commands
    takes its keys: they stay out of it. A drag reads its keys when it starts, so it only needs this at its start."""
    held = [fc for fc in _held_curves(edit, context) if not fc.lock]
    for fc in held:
        fc.lock = True
    try:
        yield held
    finally:
        # a command may have removed curves: only those still there
        for fc in _held_curves(edit, context):
            if fc in held:
                fc.lock = False


def has_held_curves(context=None):
    """True when some curve is kept from a paste in a key editor by a lock Blender doesn't know."""
    return bool(_held_curves('CHANNEL', context))


def layer_keys_picked():
    """True when keys of a locked animation layer are selected."""
    return any(kp.select_control_point for fc in _held_curves('KEYS') for kp in fc.keyframe_points)


def editable(curves, edit, node=None):
    """The ``curves`` (of ``node``) that ``edit`` may change."""
    held = channel_box_locked(node) if edit == 'CHANNEL' and node is not None else ()
    return [fc for fc in curves if may_edit(fc, edit, held)]


def keys_in(node, a, b, edit=None):
    """[(fcurve, [keyframe points in a..b])] of a node's Time Slider curves (``slider_fcurves``); with ``edit`` only
    those that edit may change (``may_edit``)."""
    out = []
    curves = slider_fcurves(node)
    for fc in curves if edit is None else editable(curves, edit, node):
        pts = [kp for kp in fc.keyframe_points if _in(kp, a, b)]
        if pts:
            out.append((fc, pts))
    return out


def _move(kp, dx):
    kp.co.x += dx
    kp.handle_left.x += dx
    kp.handle_right.x += dx
