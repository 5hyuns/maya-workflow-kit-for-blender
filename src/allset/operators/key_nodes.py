# SPDX-License-Identifier: GPL-3.0-or-later
"""The nodes the kit's key commands act on and their keys: the Channel Box's targets (``nodes``: selected objects, or
pose bones in pose mode), a node's F-curves (``node_fcurves``; a bone: its own ``pose.bones["n"]`` curves), the Time
Slider range (``time_range``), the curves the Time Slider shows and edits (``slider_fcurves``), the keys in it
(``keys_in``) and ``_move`` (a key and its handles in time).

Who may edit a key (``may_edit``, ``editable``), like Maya:

| lock | CHANNEL edits | KEYS edits | TANGENT edits |
|---|---|---|---|
| Channel Box lock (the node's lock flags) | no | yes | yes |
| locked animation layer (the layer list) | no | no | yes |
| Lock Channel (the F-curve's or its group's lock) | no | no | no |

CHANNEL = edits that name a node's channels: the Time Slider's drag / Delete / Cut / Snap / Inbetween and the Key menu.
KEYS = moving, adding or deleting picked keys: the Graph Editor, Nudge Keys. TANGENT = tangent and key types.
Used by key_scope and time_keys (which re-exports these names for key_insert, graph_key_menu and ui/time_slider).
"""

import bpy


def _cb():
    from ..ui import channel_box
    return channel_box


# --- nodes and their curves ---------------------------------------------------------------

def nodes(context=None):
    return _cb().targets(context)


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


def _in(kp, a, b):
    return a - 0.5 <= kp.co.x < b + 0.5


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


def may_edit(fc, edit, held=()):
    """True when ``edit`` ('CHANNEL' / 'KEYS' / 'TANGENT', see the table above) may change the keys of ``fc``.
    ``held`` = ``channel_box_locked`` of the curve's node, for 'CHANNEL'."""
    if channel_locked(fc):
        return False
    if edit == 'TANGENT':
        return True
    if edit == 'CHANNEL' and held and fc.as_pointer() in held:
        return False
    from .anim_layer_keys import layer_locked
    return not layer_locked(fc)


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
