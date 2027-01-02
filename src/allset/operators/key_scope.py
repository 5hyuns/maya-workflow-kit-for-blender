# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya's Key menu commands with their option window values: Cut / Copy / Paste / Delete / Scale / Snap Keys on a
``KeyScope`` (which nodes, hierarchy, channels, driven and shape curves, time range) and the kit's animation clipboard
(``_CLIPBOARD``). Entry points ``copy_scope``, ``paste_scope``, ``delete_scope``, ``scale_scope``, ``snap_scope``;
used by option_windows_edit, graph_key_menu and time_keys (which re-exports these names).
"""

import functools
import math
from contextlib import contextmanager
from typing import Callable, NamedTuple

from .key_nodes import (_cb, channel_box_locked, channel_box_nonkeyable, _in, may_edit, _move, node_fcurves, nodes,
                        prefix, slider_fcurves)

# written by ``_fill_clipboard`` only. "up_to_end": the copied range runs up to, not onto, its last time: a Time Slider
# range (``key_nodes.slider_times``); any other copy has its last time in it
# "from": per copied node a ``Copied``, for a paste from a key editor's own buffer (``graph_key_edits.kit_pairs``)
# "whole": per copied node {channel path: (``Group.mark``, curve path, {curve index: key records})} of the channels
# several curves hold together, copied whole: a node whose curves hold them the same way takes the curves' own keys
# "slots": the names (``_name``) of the nodes copied, those without keys too; "places": {place in the order they were
# picked: index in "nodes"}; "picked": the names of the nodes picked at a key editor's copy, whose keys are the ones
# selected there and not the picked nodes'; None for every other copy (all three: ``node_pairs``)
# "notes": the key selections a key editor's copy and the last pastes after it left (``Note``; more than one, since an
# Undo leads back to them)
# "others": {(action name, data path, index): key records} of the copied curves of no node (a material's), which only a
# paste in a key editor takes
# "shown": {channel path: its ``cb_nodes.shown_turn``} of every copied channel (``onto_another``)
_CLIPBOARD = {"nodes": [], "span": 0.0, "start": 0.0, "up_to_end": False, "from": [], "whole": [], "others": {},
              "shown": {}, "slots": set(), "places": {}, "picked": None, "notes": []}


class Copied(NamedTuple):
    """Where a copied node's keys came from: its owner's name, its name, a joint; ``turned``: its curves are not its
    channels by name (a joint, a quaternion); ``plain``: they hold the channels' values
    (``cb_nodes.curves_are_channels``)."""
    owner: str
    name: str
    bone: bool
    turned: bool
    plain: bool


def _note_kit_copy():
    from . import graph_key_menu
    graph_key_menu.note_kit_copy()


# --- Maya Key menu commands with their options (issue #35) ------------------------------
# Maya's Key > Delete / Cut / Copy / Paste / Scale / Snap Keys run cutKey / copyKey / pasteKey / scaleKey / snapKey with
# the option window's values (Time range All = every key, Time
# Slider = the playback range, Start/End = the fields). Results:
# Values (pivots, offsets, multiples) are Maya values: display units for
# translations, degrees for rotations.

class KeyScope:
    """The common Maya key window fields: which nodes, channels and times a key command acts on."""

    NAMES = ("objects", "hierarchy", "channels", "driven", "shapes", "time_range", "start", "end")

    def __init__(self, objects="Selected", hierarchy="Selected", channels="All keyable", driven=False, shapes=True,
                 time_range="All", start=0.0, end=10.0, slider=False):
        self.objects, self.hierarchy, self.channels = objects, hierarchy, channels
        self.driven, self.shapes = driven, shapes
        self.time_range, self.start, self.end = time_range, start, end
        # a Time Slider edit: the curves the Time Slider shows (no deformer node's, no blendShape weight's); its
        # Start/End are ``key_nodes.slider_times``, up to and not onto the end
        self.slider = slider

    @classmethod
    def of(cls, values):
        return cls(**{k: values[k] for k in cls.NAMES if k in values})


class CurveRef:
    """One F-curve in scope: ``part`` "node" (the node's own), "driver" (a set-driven-key curve), "data" / "shape"
    (Maya Shapes: the object data's and its shape keys' curves)."""

    def __init__(self, node, part, coll, fc, rel):
        self.node, self.part, self.coll, self.fc, self.rel = node, part, coll, fc, rel

    @property
    def key(self):
        return (self.part, self.rel, self.fc.array_index)


def scope_nodes(context, scope):
    if scope.objects == "All":
        return [ob for ob in context.scene.objects if ob is not None]
    return _with_below(scope, nodes(context))


def _with_below(scope, ns):
    """``ns`` with the nodes below each when the scope's Hierarchy is Below."""
    if scope.hierarchy != "Below":
        return ns
    from .freeze import hierarchy
    out = []
    for n in ns:
        if _cb().is_bone(n):
            pose = n.id_data.pose
            chain = [n] + [pose.bones[b.name] for b in n.bone.children_recursive if b.name in pose.bones]
        else:
            chain = hierarchy([n])
        out.extend(x for x in chain if x not in out)
    return out


def picked_channels(context, scope):
    """The channels picked in the Channel Box that a node of the scope has."""
    cb = _cb()
    ns = scope_nodes(context, scope)
    return [k for k in cb.selected_channels(context) if any(cb.has_channel(node, k) for node in ns)]


def _channel_filter(context, node):
    """The curves of ``node`` behind the channels picked in the Channel Box (From Channel Box): {(data path, index) of a
    curve of the node itself, pointer of one of its shape or blendShape node}. Nothing picked: none."""
    cb = _cb()
    allowed = set()
    for k in cb.selected_channels(context):
        if cb.is_shape_key(k) or cb.is_blend_key(k) or cb.is_history_key(k):    # on the object data / Key datablock
            allowed.update(fc.as_pointer() for fc in cb.channel_fcurves(node, k))
            continue
        if cb.is_input_key(k):      # an INPUTS channel: the modifier's property / the constraint's weight, on the node
            allowed.update((p, max(i, 0)) for p, i in cb.input_curve_paths(node, k))
            continue
        try:
            path, idx, _kind = cb.channel_path(k)
        except KeyError:
            continue
        full = cb.full_path(node, path)
        if full:
            # a joint's Translate: the bone location components it reads (cb_values.joint_curve_indices)
            allowed.update((full, i) for i in cb.joint_curve_indices(node, k) or (max(idx, 0),))
    return allowed


def scope_curves(context, scope, on=None):
    """The curves in ``scope``; ``on``: of these nodes instead of the scope's own."""
    from .. import compat
    out, seen = [], set()

    def add(node, part, coll, fc, rel):
        if fc.as_pointer() not in seen:
            seen.add(fc.as_pointer())
            out.append(CurveRef(node, part, coll, fc, rel))

    for node in scope_nodes(context, scope) if on is None else on:
        pre = prefix(node)
        allowed = _channel_filter(context, node) if scope.channels == "From Channel Box" else None
        coll = _cb()._fcurves(node)
        for fc in (slider_fcurves(node) if scope.slider else node_fcurves(node)):
            if allowed is None or (fc.data_path, fc.array_index) in allowed:
                add(node, "node", coll, fc, fc.data_path[len(pre):])
        ad = node.id_data.animation_data
        if scope.driven and ad is not None:
            for fc in ad.drivers:
                if len(fc.keyframe_points) and (not pre or fc.data_path.startswith(pre)) and (
                        allowed is None or (fc.data_path, fc.array_index) in allowed):
                    add(node, "driver", None, fc, fc.data_path[len(pre):])
        if scope.shapes and not _cb().is_bone(node):
            data = getattr(node, "data", None)
            for part, idb in (("data", data), ("shape", getattr(data, "shape_keys", None))):
                if idb is None or (part == "shape" and scope.slider):    # Time Slider: not the blendShape node's
                    continue
                for fc in compat.id_fcurves(idb):
                    if allowed is None or fc.as_pointer() in allowed:
                        add(node, part, compat.id_fcurve_collection(idb), fc, fc.data_path)
    return out


def _edit_curves(context, scope):
    """``scope_curves`` without those a lock keeps from being edited (``key_nodes.may_edit``)."""
    held, out = {}, []
    for ref in scope_curves(context, scope):
        node = ref.node.as_pointer()
        if node not in held:
            held[node] = channel_box_locked(ref.node)
        if may_edit(ref.fc, 'CHANNEL', held[node]):
            out.append(ref)
    return out


def keyable_curves(scope, refs):
    """``refs`` as a key command that names no channel takes them (Channels All keyable: Key > Cut / Copy / Delete /
    Scale / Snap Keys with their option windows, and the Time Slider's Cut / Copy / Delete / Snap): without the
    nodes' own curves that only nonkeyable channels read, so a channel shown grey in the Channel Box or hidden from
    it keeps its keys and is not copied, like Maya. From Channel Box takes the picked rows as they are (a grey row
    picked there is taken). A script command works on channels: ``keyable_channels``."""
    if scope.channels == "From Channel Box":
        return refs
    off, out = {}, []
    for ref in refs:
        if ref.part == "node":
            node = ref.node.as_pointer()
            if node not in off:
                off[node] = channel_box_nonkeyable(ref.node)
            if ref.fc.as_pointer() in off[node]:
                continue
        out.append(ref)
    return out


def keyable_channels(node, keys):
    """The channels ``keys`` of ``node`` as a script key command given only nodes takes them (cutKey, keyframe -query
    and -edit on a node or on the selection): without the nonkeyable ones, so a channel shown grey in the Channel
    Box or hidden from it is left alone, like Maya. The same rule as ``keyable_curves``, by channel; a command that
    names the channel does not come here."""
    cb = _cb()
    return [key for key in keys if cb.is_keyable(node, key)]


def slider_keys(context, a, b):
    """[(fcurve, [keyframe points])] the Time Slider's Delete, Cut and Snap take in its range a..b (the frame cells,
    ``key_nodes._in``): the keys of the selection's Time Slider curves that no lock holds, without those of a
    nonkeyable or hidden channel (``keyable_curves``, like Maya)."""
    scope = KeyScope(shapes=False, slider=True)
    out = []
    for ref in keyable_curves(scope, _edit_curves(context, scope)):
        pts = [kp for kp in ref.fc.keyframe_points if _in(kp, a, b)]
        if pts:
            out.append((ref.fc, pts))
    return out


def scope_range(context, scope):
    """(a, b) of a key command, or None = every key (Maya Time range All)."""
    if scope.time_range == "Start/End":
        return min(scope.start, scope.end), max(scope.start, scope.end)
    if scope.time_range == "Time Slider":     # Maya: the playback range
        sc = context.scene
        if sc.use_preview_range:
            return float(sc.frame_preview_start), float(sc.frame_preview_end)
        return float(sc.frame_start), float(sc.frame_end)
    return None


EPS = 1e-4


def _within(x, rng):
    return rng is None or rng[0] - EPS <= x <= rng[1] + EPS


def value_unit(fc):
    """Blender value per Maya value of a curve: the display length unit for translations, radians per degree."""
    return path_unit(fc.data_path)


def path_unit(path):
    """``value_unit`` of a channel's data path (with or without its index)."""
    from . import units
    path = path.rsplit(".", 1)[-1].split("[")[0]
    if path in ("location", "delta_location"):
        return units.maya_unit()
    if path in ("rotation_euler", "delta_rotation_euler"):
        return math.radians(1.0)
    return 1.0


def _remove_points(fc, pts):
    for kp in sorted(pts, key=lambda p: -p.co.x):
        fc.keyframe_points.remove(kp, fast=True)


def drop_empty(fc):
    """Remove animation curve ``fc`` when it lost its last key: like Maya its channel is no longer animated, so Auto
    Key leaves it alone. True when it went (a driven-key curve stays: ``graph_driven_keys.drop_curve``)."""
    import bpy
    from .. import compat
    if len(fc.keyframe_points) or not isinstance(fc.id_data, bpy.types.Action):
        return False
    for owner in compat.fcurve_owners(fc.id_data):
        if any(other == fc for other in owner.fcurves):
            owner.fcurves.remove(fc)
            return True
    return False


def after_removal(fc):
    """After keys left ``fc`` (every Delete entry: Time Slider, Edit Keys, Graph Editor, maya.cmds cutKey): the curve
    goes when it has no key left, else the keys left take Maya's tangent shapes again (an auto key next to the removed
    one stays auto, like Maya)."""
    if drop_empty(fc) or not len(fc.keyframe_points):
        return
    fc.update()
    from . import maya_tangents
    maya_tangents.apply(fc)


def remove_keys(fc, pts):
    """Delete the keyframe points ``pts`` of ``fc`` the way every Delete entry does (Time Slider, Key > Delete, the
    Graph Editor and Dope Sheet Delete key and Edit > Delete, the script command cutKey): the keys go, then
    ``after_removal`` (the curve goes when empty, else the keys next to the removed ones take Maya's tangents again
    right away). Returns how many keys went."""
    ids = {kp.as_pointer() for kp in pts}
    # by index, last first: removing a key moves the ones after it
    idx = [i for i, kp in enumerate(fc.keyframe_points) if kp.as_pointer() in ids]
    for i in reversed(idx):
        fc.keyframe_points.remove(fc.keyframe_points[i], fast=True)
    if idx:
        after_removal(fc)
    return len(idx)


def ids_of(nodes_):
    """The IDs whose animation plays the channels of ``nodes_``: the objects (a joint's skeleton), their data and their
    shape keys (``_part_id``)."""
    ids = (_part_id(node, part) for node in nodes_ for part in ("object", "data", "shape"))
    return list(dict.fromkeys(anim_id for anim_id in ids if anim_id is not None))


def cut_channels(context, per_node, a=-math.inf, b=math.inf, clipboard=False, channels=None):
    """Maya cutKey on channels: ``per_node`` = [(node, its channels' F-curves)], the keys in ``a``..``b`` go
    (``remove_keys``); a channel locked in the Channel Box keeps its keys (``key_nodes.may_edit``). ``clipboard``
    (cutKey without -clear, Channel Box Cut Selected): the removed keys go onto the animation clipboard first, as
    ``channels`` (see ``copy_picked``).
    The other channels keep their values (``time_hold.values_kept``).
    Entries: the script command cutKey, Channel Box Delete Selected / Cut Selected. Returns the pointers of the
    curves that lost keys."""
    from . import time_hold
    picked, owners, seen = [], [], set()
    for node, curves in per_node:
        held = channel_box_locked(node)
        for fc in curves:
            if fc.as_pointer() in seen or not may_edit(fc, 'CHANNEL', held):
                continue
            seen.add(fc.as_pointer())       # a curve behind several channels (a quaternion) once
            pts = [kp for kp in fc.keyframe_points if a - EPS <= kp.co.x <= b + EPS]
            if pts:
                picked.append((fc, pts))
                if node not in owners:
                    owners.append(node)
    if clipboard and picked:
        copy_picked(context, picked, on=owners, start=None if math.isinf(a) else a,
                    end=None if math.isinf(b) else b, channels=channels)
    cut = set()
    if not picked:
        return cut
    with time_hold.values_kept(context, ids_of([node for node, _c in per_node])) as touch:
        for fc, pts in picked:
            ptr = fc.as_pointer()           # read first: a curve that loses its last key goes
            touch(fc)
            if remove_keys(fc, pts):
                cut.add(ptr)
    return cut


def after_move(fc):
    """After keys of ``fc`` moved in time (Nudge Keys, the script command keyframe -timeChange): the keys are sorted
    and take Maya's tangent shapes again; each key keeps its tangent type, like Maya."""
    fc.update()
    from . import maya_tangents
    maya_tangents.apply(fc)


def _drop_empty(ref):
    after_removal(ref.fc)


def _offset_value(kp, dv):
    kp.co.y += dv
    kp.handle_left.y += dv
    kp.handle_right.y += dv


def _points(ref, rng, pad=0.0, inside=None):
    """The curve's keys in ``rng`` (``pad`` wider on both sides), or those ``inside(key)`` picks."""
    if inside is not None:
        return [kp for kp in ref.fc.keyframe_points if inside(kp)]
    if rng is None:
        return list(ref.fc.keyframe_points)
    return [kp for kp in ref.fc.keyframe_points if rng[0] - pad - EPS <= kp.co.x <= rng[1] + pad + EPS]


def _key_record(kp, origin):
    """One clipboard key: time from ``origin``, value, type, interpolation, handle types and offsets, easing."""
    return (kp.co.x - origin, kp.co.y, kp.type, kp.interpolation, kp.handle_left_type, kp.handle_right_type,
            (kp.handle_left.x - kp.co.x, kp.handle_left.y - kp.co.y),
            (kp.handle_right.x - kp.co.x, kp.handle_right.y - kp.co.y), (kp.easing, kp.back, kp.amplitude, kp.period))


def _segment_record(fc, t, origin):
    """Maya Method Segments: a key where the curve crosses a range end (its value on the curve, linear)."""
    return (t - origin, fc.evaluate(t), 'KEYFRAME', 'LINEAR', 'VECTOR', 'VECTOR', (0.0, 0.0), (0.0, 0.0))


def _set_easing(kp, rec):
    if len(rec) > 8:
        kp.easing, kp.back, kp.amplitude, kp.period = rec[8]


def _insert(fc, t, value, rec=None):
    kp = fc.keyframe_points.insert(t, value, keyframe_type=rec[2] if rec else 'KEYFRAME')
    if rec is not None:
        kp.interpolation = rec[3]
        _set_easing(kp, rec)
        kp.handle_left_type, kp.handle_right_type = rec[4], rec[5]
        if rec[4] in ('FREE', 'ALIGNED'):
            kp.handle_left = (t + rec[6][0], value + rec[6][1])
        if rec[5] in ('FREE', 'ALIGNED'):
            kp.handle_right = (t + rec[7][0], value + rec[7][1])
    return kp


def copy_scope(context, scope, method="Keys", pad=0.0, inside=None):
    """Maya copyKey: the scope's keys onto the animation clipboard. ``method`` Keys / Segments (Segments adds keys
    where the curve crosses the range ends). The clipboard's time origin is the range start, or the first key with
    Time range All (a copy of 4..12 pasted at 30 puts the key at 5 on 31). With Channels All keyable a nonkeyable or
    hidden channel is not copied (``keyable_curves``).
    Returns the number of keys copied."""
    _note_kit_copy()
    rng = scope_range(context, scope)
    refs = keyable_curves(scope, scope_curves(context, scope))
    if rng is None:
        frames = [kp.co.x for r in refs for kp in r.fc.keyframe_points]
        if not frames:
            return _fill_clipboard([], 0.0, 0.0)
        origin, span = min(frames), max(frames) - min(frames)
    else:
        origin, span = rng[0], rng[1] - rng[0]
    copied = []
    for ref in refs:
        pts = _points(ref, rng, pad, inside)
        recs = [_key_record(kp, origin) for kp in pts]
        if method == "Segments" and rng is not None and len(ref.fc.keyframe_points):
            have = {round(kp.co.x, 4) for kp in pts}
            for t in rng:
                if round(t, 4) not in have:
                    recs.append(_segment_record(ref.fc, t, origin))
            recs.sort(key=lambda r: r[0])
        copied.append((ref, recs))
    cb = _cb()
    if scope.channels == "From Channel Box":
        picks = cb.selected_channels(context)
        channels = {r.node.as_pointer(): picks for r in refs} if picks else {}
    else:
        channels = {r.node.as_pointer(): keyable_channels(r.node, GROUP_KEYS) for r in refs if _group(r) is not None}
    if scope.objects == "All":
        slots = scope_nodes(context, scope)
    else:
        slots = _with_below(scope, in_pick_order(context, nodes(context)))
    return _fill_clipboard(copied, span, origin, scope.slider and rng is not None, channels, slots)


GROUP_KEYS = ("tx", "ty", "tz", "rx", "ry", "rz")


def _group(ref):
    """The channels curve ``ref`` holds together with others (``cb_channel_groups.of_curve``), or None."""
    from ..ui import cb_channel_groups
    from .anim_layer_tracks import adds
    if ref.part != "node":
        return None
    return cb_channel_groups.of_curve(ref.node, ref.rel, adds(ref.node.id_data, ref.fc.id_data))


def curve_channels(ref):
    """(group or None, part, relative path, channel axes, turn of the channel's values) of the channels curve ``ref``
    keys: one, or every one of a quaternion's (``cb_channel_groups``)."""
    from ..ui import cb_nodes
    from .anim_layer_tracks import adds
    (part, rel, index), group = ref.key, _group(ref)
    if group is not None:
        return group, part, rel[:len(rel) - len(group.path)] + group.rel, (range(3) if group.size == 4 else [next(
            axis for axis in range(3) if group.component(axis) == index)]), cb_nodes.SAME
    if part != "node":
        return None, part, rel, (index,), cb_nodes.SAME
    on_top = adds(ref.node.id_data, ref.fc.id_data)
    axis = cb_nodes.curve_channel(ref.node, rel, index, on_top)[0]
    return None, part, rel, (axis,), cb_nodes.channel_curve(ref.node, rel, axis, on_top)[1]


def _note_shown(path, fc):
    from ..ui import cb_nodes
    path = path.lstrip(".")
    if path not in _CLIPBOARD["shown"]:
        _CLIPBOARD["shown"][path] = cb_nodes.shown_turn(path, fc)


def onto_another(records, copied, path, fc):
    """The copied key ``records`` of channel ``copied`` (its path on the animation clipboard) for another channel
    ``path``, of F-curve ``fc``: the numbers the Channel Box shows stay (Rotate 10 degrees onto Translate is 10, a
    Visibility that is on is 1 there). An on / off channel is on or off as the number says, its keys stepped."""
    from ..ui import cb_nodes
    shown = _CLIPBOARD["shown"][copied.lstrip(".")]
    if cb_nodes.on_off(path, fc):
        return [(r[0], cb_nodes.on_off_value(path, r[1]), r[2], 'CONSTANT', *r[4:6], (r[6][0], 0.0), (r[7][0], 0.0),
                 *r[8:]) for r in turned_records(records, shown)]
    return turned_records(records, cb_nodes.same_number(shown, cb_nodes.shown_turn(path, fc)))


def turned_records(recs, turn):
    """Key records with their values (and handle heights) turned by ``turn`` = (factor, offset)."""
    factor, offset = turn
    if factor == 1.0 and offset == 0.0:
        return recs
    return [(r[0], factor * r[1] + offset) + tuple(r[2:6])
            + ((r[6][0], factor * r[6][1]), (r[7][0], factor * r[7][1])) + tuple(r[8:]) for r in recs]


def _stretched(recs, factor):
    """Key records with their times (and handle lengths) times ``factor``."""
    if factor == 1.0:
        return recs
    return [(r[0] * factor,) + tuple(r[1:6]) + ((r[6][0] * factor, r[6][1]), (r[7][0] * factor, r[7][1]))
            + tuple(r[8:])
            for r in recs]


def clip_curve(node, part, rel, axis, adds=False):
    """(component index, turn of its values) of ``node``'s curve that a clipboard curve ``(part, rel, axis)`` pastes
    into: the clipboard holds channels, like Maya (a joint's Rotate X keys paste onto Rotate X, with its values,
    ``cb_nodes.channel_curve``)."""
    from ..ui import cb_nodes
    return cb_nodes.channel_curve(node, rel, axis, adds) if part == "node" else (axis, cb_nodes.SAME)


def _group_channels(group, fcs, picked, origin, channels):
    """({channel axis: key records in the channel's values}, ``_CLIPBOARD`` "whole" entry or None) of the copied curves
    ``fcs`` = {curve index: F-curve}, ``picked`` = {curve index: key records} of ``group``. ``channels``: the channel
    keys copied, None = the picked curves' own."""
    from ..ui import cb_channel_groups
    axes = None if channels is None else [i for i, key in enumerate(group.keys) if key in channels]
    path, coll = f"{prefix(group.node)}.{group.path}".lstrip("."), _cb()._fcurves(group.node)
    curves = [fcs[i] if i in fcs else coll.find(path, index=i) for i in range(group.size)]
    plan = cb_channel_groups.copy_plan(group, curves, picked, axes, origin)
    whole, times = None, {r[0] for recs in picked.values() for r in recs}
    if (len(plan) == 3 and all(i in picked for i, fc in enumerate(curves) if fc is not None)
            and all(set(keys) == times for keys in plan.values())):
        whole = (group.mark(), group.path, picked)
    return cb_channel_groups.channel_records(group, curves, plan, origin), whole


def _fill_clipboard(copied, span, origin, up_to_end=False, channels=None, slots=()):
    """``copied`` = [(CurveRef, key records)] becomes the animation clipboard: per node {(part, relative path,
    channel axis): key records in the channel's values} (``clip_curve``). ``up_to_end``: see ``_CLIPBOARD``;
    ``channels``: see ``copy_picked``; ``slots``: the nodes copied, in the order they were picked. Count of keys."""
    from ..ui import cb_nodes
    from .anim_layer_tracks import adds
    per_node, owners, groups, whole = {}, {}, {}, {}
    n = 0
    copied = [(ref, recs, ref.node.as_pointer(), _group(ref)) for ref, recs in copied if recs]
    grouped = {node for _ref, _recs, node, group in copied if group is not None}
    for ref, recs, node, group in copied:
        if group is not None:
            fcs, picked = groups.setdefault((node, group.rel), ({}, {}))
            fcs[ref.fc.array_index], picked[ref.fc.array_index] = ref.fc, recs
    for ref, recs, node, group in copied:
        part, rel, index = ref.key
        owners.setdefault(node, ref.node)
        if group is None:
            turn = cb_nodes.SAME
            if part == "node":
                index, turn = cb_nodes.curve_channel(ref.node, rel, index,
                                                    adds(ref.node.id_data, ref.fc.id_data))
            found = {index: turned_records(recs, turn)}
        else:                       # its curves are read together, once
            fcs, picked = groups.pop((node, group.rel), (None, None))
            if picked is None:
                continue
            rel = rel[:len(rel) - len(group.path)] + group.rel
            found, kept = _group_channels(group, fcs, picked, origin,
                                          None if channels is None else channels.get(node))
            if kept is not None:
                whole.setdefault(node, {})[group.rel] = kept
        for axis, keys in found.items():
            if keys:
                per_node.setdefault(node, {})[(part, rel, axis)] = keys
                n += len(keys)
    came = []
    for p, clip in per_node.items():
        node = owners[p]
        came.append(Copied(node.id_data.name, node.name, cb_nodes.is_bone(node), cb_nodes.is_bone(node) or p in grouped,
                           all(cb_nodes.curves_are_channels(node, rel, (axis,)) for part, rel, axis in clip
                               if part == "node")))
    _CLIPBOARD.update({"nodes": list(per_node.values()), "span": span, "start": origin, "up_to_end": up_to_end,
                       "from": came, "whole": [whole.get(p, {}) for p in per_node], "others": {}, "shown": {}})
    for ref, _recs, _node, group in copied:
        _note_shown(ref.key[1] if group is None else group.rel, ref.fc)
    slots = {node.as_pointer(): node for node in slots}
    if not set(per_node) <= set(slots):
        slots = {p: owners[p] for p in per_node}
    order = list(slots)
    _CLIPBOARD.update({"slots": {_name(node) for node in slots.values()}, "picked": None, "notes": [],
                       "places": {order.index(p): k for k, p in enumerate(per_node)}})
    return n


def copy_picked(context, picked, on=None, start=None, end=None, channels=None):
    """The keys ``picked`` = [(F-curve, keys)] onto the animation clipboard, Maya's one clipboard: a copy in a key
    editor, the Channel Box's Copy / Cut Selected and the script command cutKey all fill it, and every paste reads it.
    ``on``: the nodes the curves belong to (default: the selected nodes, then every object). ``start`` / ``end``:
    the time range copied (default: the first and last picked key). The curves keep the order of ``picked``.
    ``channels`` = {node pointer: the channel keys copied}: which Rotate channels the curves of a joint that holds its
    Rotate in all three stand for; without it (keys picked in a key editor) the ones the curves are named after.
    Count of keys."""
    _note_kit_copy()        # a key editor's copy marks itself afterwards
    want = {fc.as_pointer(): pts for fc, pts in picked}
    if on is None:
        by_curve = curve_refs(context, [fc for fc, _pts in picked])
    else:
        by_curve = {r.fc.as_pointer(): r for r in scope_curves(context, KeyScope(), on) if r.fc.as_pointer() in want}
    frames = [kp.co.x for pts in want.values() for kp in pts]
    if not frames:
        return _fill_clipboard([], 0.0, 0.0)
    origin = min(frames) if start is None else min(start, min(frames))
    copied = [(by_curve[fc.as_pointer()], [_key_record(kp, origin) for kp in pts])
              for fc, pts in picked if fc.as_pointer() in by_curve]
    last = max(frames) if end is None else max(end, max(frames))
    order = in_pick_order(context, nodes(context))
    if on is None:          # a key editor copies curves: a picked node without copied ones is not among them
        with_keys = {by_curve[p].node.as_pointer() for p in want if p in by_curve}
        order = [node for node in order if node.as_pointer() in with_keys]
    n = _fill_clipboard(copied, last - origin, origin, channels=channels, slots=order)
    _CLIPBOARD["others"] = {(fc.id_data.name, fc.data_path, fc.array_index): [_key_record(kp, origin) for kp in pts]
                            for fc, pts in picked if fc.as_pointer() not in by_curve}
    for fc, _pts in picked:
        if fc.as_pointer() not in by_curve:
            _note_shown(fc.data_path, fc)
    if on is None:
        _CLIPBOARD["picked"] = {_name(node) for node in _really_picked(context, nodes(context))}
        _CLIPBOARD["notes"] = [_note(context)]
    return n


def clipboard_nodes():
    """The animation clipboard every paste reads (Key menu, Time Slider, key editors, Channel Box Paste Selected):
    one {(part, relative path, index): key records} per copied node."""
    return _CLIPBOARD.get("nodes") or []


def in_pick_order(context, targets):
    """``targets`` in the order they were picked, first pick first (``dag.picked_in_order``: a hidden object at its
    place). The joints of one skeleton come in the skeleton's order whichever is active: Blender keeps no pick order
    among them. Nodes whose place is not known come last, by name."""
    from . import dag, picked_nodes
    owners = dag.picked_in_order(context)
    for ob, _name in picked_nodes.nodes(context):
        if ob not in owners:
            owners.append(ob)

    def place(node):
        ob = node.id_data
        return (owners.index(ob) if ob in owners else len(owners), ob.name_full,
                ob.data.bones.find(node.name) if _cb().is_bone(node) else -1)
    return sorted(targets, key=place)


def part_curves(node, part):
    """The curves of ``node``'s own channels ("node"), its object data's ("data") or its shape keys' ("shape")."""
    from .. import compat
    if part == "node":
        return node_fcurves(node)
    owner = None if _cb().is_bone(node) else _part_id(node, part)
    return [] if owner is None else compat.id_fcurves(owner)


def has_keys(node):
    return any(len(part_curves(node, part)) for part in ("node", "data", "shape"))


def _name(node):
    """What a node is known by across an Undo and a file opened again: (its ID's name, its name, is it a joint)."""
    return node.id_data.name, node.name, _cb().is_bone(node)


def _really_picked(context, targets):
    """``targets`` without an active node that is not selected."""
    from . import dag, picked_nodes
    picked = {(ob, name) for ob, name in picked_nodes.nodes(context)}
    picked |= {(ob, "") for ob in dag.hidden_picks(context)}
    return [n for n in targets if (n.id_data, n.name if _cb().is_bone(n) else "") in picked]


def _copied_nodes(context):
    """The copied nodes that are still in the scene."""
    out = []
    for owner, name, bone, *_rest in _CLIPBOARD["from"]:
        node = context.scene.objects.get(owner)
        if node is not None and bone:
            node = node.pose.bones.get(name) if node.pose is not None else None
        if node is not None:
            out.append(node)
    return out


def curve_refs(context, curves):
    """{pointer: ``CurveRef``} of ``curves``: of the picked nodes, of the joints they are named after, of the other
    objects. A curve of no node (a material's) has none."""
    want = {fc.as_pointer(): fc for fc in curves}
    out = {}

    def look(on):
        if len(out) < len(want):
            for ref in scope_curves(context, KeyScope(), on):
                if ref.fc.as_pointer() in want:
                    out.setdefault(ref.fc.as_pointer(), ref)
    look(None)
    heads = {fc.data_path.partition('"]')[0] + '"]' for fc in want.values() if fc.data_path.startswith("pose.bones[")}
    if heads:
        look([pb for ob in context.scene.objects if ob.pose is not None for pb in ob.pose.bones
              if prefix(pb) in heads])
    look(list(context.scene.objects))
    return out


def _with_node_mates(owners):
    """``owners`` (IDs) and, of the deformer nodes on or driven by the objects among them, the handle and every object
    deformed: a key on the node's attribute goes on each (``cb_values.input_curve_sets``)."""
    import bpy
    from . import deformers
    links = [(deformers.handle_of(md), ob) for ob in bpy.data.objects for md in ob.modifiers
             if deformers.base_of(md) is not None]
    handles = {handle for handle, ob in links if handle is not None and (handle in owners or ob in owners)}
    return owners | {idb for handle, ob in links if handle in handles for idb in (handle, ob)}


DRIVEN = ("driven",)         # stands where the name of a curve has its animation layer: a driven-key curve


@functools.cache
def _id_collections():
    """The names of the bpy.data collections whose IDs can have animation, without objects and scenes."""
    import bpy
    return tuple(p.identifier for p in bpy.data.bl_rna.properties
                 if p.type == 'COLLECTION' and p.identifier not in {"objects", "scenes"}
                 and "animation_data" in p.fixed_type.bl_rna.properties)


def _animated_ids(context, owners=None):
    """{name: ID} of the IDs a key editor of the scene can show: the scene, its objects, every other ID with animation
    (worlds, lights, materials, node groups, ...) and the node tree inside each; of ``owners`` (IDs) only these, of an
    object its data, shape keys and materials too. The name stays through a rename and an Undo: the session uid; a node
    tree inside an ID has none of its own."""
    import bpy
    if owners is None:
        roots = [context.scene, *context.scene.objects]
        roots += (idb for name in _id_collections() for idb in getattr(bpy.data, name))
    else:
        roots = []
        for idb in owners:
            roots.append(idb)
            if isinstance(idb, bpy.types.Object):
                roots += (idb.data, getattr(idb.data, "shape_keys", None), *(s.material for s in idb.material_slots))
    ids = {}
    for idb in roots:
        if idb is None:
            continue
        name = ("nodes", idb.as_pointer()) if idb.is_embedded_data else idb.session_uid
        ids[name] = idb
        tree = getattr(idb, "node_tree", None)
        if tree is not None:
            ids[name, "nodes"] = tree
    return ids


def _scene_curves(context, owners=None):
    """(name, F-curve) of every curve of ``_animated_ids``: its keys, the weight of an animation layer or a clip and the
    driven keys. The name stays through a rename and an Undo: (name of the ID, animation layer or "" or ("strip", its
    name) or ``DRIVEN``, data path, index)."""
    from .. import compat
    from .anim_layer_tracks import layer_curves, tracks
    for uid, idb in _animated_ids(context, owners).items():
        ad = getattr(idb, "animation_data", None)
        if ad is None:
            continue
        layers = tracks(idb)
        strips = [(("strip", strip.name), strip.fcurves) for tr in ad.nla_tracks for strip in tr.strips]
        for layer, curves in (*([(name, layer_curves(idb, name)) for name in layers] if layers
                                else [("", compat.id_fcurves(idb))]), *strips, (DRIVEN, ad.drivers)):
            for fc in curves:
                yield (uid, layer, fc.data_path, fc.array_index), fc


# --- the key selection over a command ----------------------------------------------------------------------------
# Blender selects every key it makes. Maya doesn't: Set Key, Auto Key, setKeyframe, Bake Simulation, ... leave the keys
# the user selected selected and nothing else, a paste of the Key menu or of a key editor and the key tools select the
# new keys, Bake Channel and Merge Layers leave none selected. A command says which of the three it is; it runs in
# ``selection_kept`` / ``new_keys_selected`` / ``selection_emptied`` whole, inside its undo step. Of nested ones the
# outermost counts.

_command = {"runs": False, "moved": {}}
_SELECT = ("select_control_point", "select_left_handle", "select_right_handle")


def _flags(fc):
    """The selection of the keys of ``fc``: [the keys, their left handles, their right handles]."""
    import numpy as np
    out = np.empty((3, len(fc.keyframe_points)), bool)
    for row, name in zip(out, _SELECT):
        fc.keyframe_points.foreach_get(name, row)
    return out


def _key_times(fc):
    import numpy as np
    co = np.empty(2 * len(fc.keyframe_points), np.float32)
    fc.keyframe_points.foreach_get("co", co)
    return np.round(co[::2].astype(np.float64), 3)


def key_picks(fc):
    """{time of a key: its three flags} of the keys of ``fc`` with something selected."""
    flags = _flags(fc)
    if not flags.any():
        return {}
    return {t: row for t, row in zip(_key_times(fc).tolist(), flags.T.tolist()) if True in row}


def select_picks(fc, picked):
    """The keys of ``fc`` selected as in ``picked`` (``key_picks``; None or empty: none), no other. A function that
    makes keys on one curve keeps its selection with the two."""
    import numpy as np
    flags = _flags(fc)
    if not picked and not flags.any():
        return
    none = (False, False, False)
    want = np.array([picked.get(t, none) for t in _key_times(fc).tolist()], bool).T if picked else flags & False
    if (want != flags).any():
        for row, name in zip(want, _SELECT):
            fc.keyframe_points.foreach_set(name, np.ascontiguousarray(row))


@contextmanager
def _selection_after(which, nodes=None):
    import bpy
    context = bpy.context
    if _command["runs"] or getattr(context, "scene", None) is None:
        yield
        return
    owners = None if nodes is None else _with_node_mates({node.id_data for node in nodes})
    before = {name: picked for name, fc in _scene_curves(context, owners) if (picked := key_picks(fc))}
    _command.update(runs=True, moved={})
    try:
        if which == 'NEW':
            for _name, fc in _scene_curves(context):
                select_picks(fc, None)
        yield
        if which == 'NONE':
            before = {}
    finally:
        _command["runs"] = False
        moved = _command["moved"]
        if which != 'NEW' or not any(_flags(fc).any() for _name, fc in _scene_curves(context)):
            for name, fc in _scene_curves(context, owners):
                select_picks(fc, moved.get(_place(fc), before.get(name)))


def selection_kept(nodes=None):
    """For the time of a command that makes keys: the keys selected before it are selected after it, the new ones are
    not; a key set where one was keeps that one's state. Also a decorator (not of an operator's ``execute``: Blender
    counts its arguments). ``nodes``: the only ones it keys (objects, joints, other IDs or structs of one); their
    curves are looked at then, not all of the scene's."""
    return _selection_after('KEPT', nodes)


def new_keys_selected():
    """The keys the command makes are the ones selected after it; when it makes none, those selected before it."""
    return _selection_after('NEW')


def selection_emptied():
    """No key is selected after the command (when it fails, those selected before it)."""
    return _selection_after('NONE')


def _place(fc):
    return fc.id_data.session_uid, fc.as_pointer()


def _keys_moved(fc):
    """A command moved keys of ``fc`` and makes its new ones next: the selected ones keep their selection at their new
    times (``selection_kept``)."""
    if _command["runs"]:
        _command["moved"][_place(fc)] = key_picks(fc)


# --- whose the selection is ----------------------------------------------------------------------------------------

class Note(NamedTuple):
    """The key selection a copy or a paste left: ``curves`` = {name (``_scene_curves``): times of its selected keys}
    in the ``scene`` of that session uid (another one, or the file opened again, is another scene). ``chosen``: the
    names of the curves the paste was aimed at; ``picked``: the nodes picked then (``_picked_now``)."""
    scene: int
    curves: dict
    chosen: set
    picked: set


def _picked_now(context):
    """The nodes really picked, by names that stay through a rename of the object: (its session uid, the bone)."""
    from ..ui import cb_nodes
    return {(node.id_data.session_uid, node.name if cb_nodes.is_bone(node) else "")
            for node in _really_picked(context, nodes(context))}


def _selected_curves(context):
    """({name: F-curve} of the scene's curves with a selected key, {name: the times of those keys})."""
    curves, times = {}, {}
    for name, fc in _scene_curves(context):
        picked = _flags(fc)[0]
        if picked.any():
            curves[name], times[name] = fc, tuple(_key_times(fc)[picked].tolist())
    return curves, times


def _note(context, aimed=()):
    curves, times = _selected_curves(context)
    return Note(context.scene.session_uid, times, {name for name, fc in curves.items() if fc.as_pointer() in aimed},
                _picked_now(context) if aimed else set())


def note_keys(context, aimed=()):
    """After a key editor's copy: note the key selection a paste, or Blender's own Insert Keyframe, left. The last six
    notes stay, for an Undo leads back to them. ``aimed``: the pointers of the curves the paste was aimed at."""
    if _CLIPBOARD["notes"]:
        _CLIPBOARD["notes"] = [*_CLIPBOARD["notes"][-5:], _note(context, aimed)]


def forget_notes():
    _CLIPBOARD["notes"] = []


def chosen_curves(context, curves):
    """(the pointers of those of ``curves`` with keys the user selected, is it known). The selection is the user's
    unless it is one a copy or a paste left; that one stands for the curves the paste was aimed at, while the same nodes
    are picked. Another scene, or the file opened again: every curve with selected keys, and it is not known."""
    now, times = _selected_curves(context)
    notes = [note for note in reversed(_CLIPBOARD["notes"]) if note.scene == context.scene.session_uid]
    note = next((note for note in notes if note.curves == times), None)
    if note is not None:
        same = note.picked == _picked_now(context)
        now = {name: fc for name, fc in now.items() if same and name in note.chosen}
    return {fc.as_pointer() for fc in curves} & {fc.as_pointer() for fc in now.values()}, bool(notes)


class EditorView(NamedTuple):
    """What a key editor shows at a paste: its curves, whether it is a Dope Sheet and whether it shows the curves of
    nodes that aren't picked too (Only Show Selected off)."""
    shown: list
    dope: bool
    all_nodes: bool


def editor_targets(context, view):
    """(nodes, are they the copied ones) for a paste in a key editor. Asked before ``node_pairs``; the first rule that
    fits:

    1. Nothing picked in a Dope Sheet or in an editor that shows only picked nodes: nothing. (An active node that is not
       selected is not picked.)
    2. Home: nothing picked, the nodes picked at the copy, or the copied nodes: the copied nodes.
    3. Away: the picked nodes."""
    picked = _really_picked(context, nodes(context))
    if not picked and (view.dope or not view.all_nodes):
        return [], False
    names = {_name(n) for n in picked}
    if not picked or names == _CLIPBOARD["picked"] or names == {c[:3] for c in _CLIPBOARD["from"]}:
        return _copied_nodes(context), True
    return picked, False


def node_pairs(context, targets, editor=None):
    """[(node, index of the copied node it takes)] for a paste onto ``targets``, like Maya: which copied node goes onto
    which is said here and nowhere else. ``editor``: the ``EditorView`` of a paste in a key editor of its own copy
    (``targets`` from ``editor_targets``). The first rule that fits:

    1. The targets are the copied nodes: each takes its own keys, in whatever order they were picked (the kit can't
       always know it: an Undo or a file opened again brings the selection back without its order).
    2. Key editor: the targets with keys (none has, or one node copied and a Dope Sheet: all of them). One that was
       copied takes its own keys, the others the copied ones in the order picked; with one node copied, every other one
       takes its keys.
    3. One node copied, with or without others: every target takes its keys.
    4. The order picked (``in_pick_order``), first to first. A copied node without keys keeps its place; targets left
       over get nothing."""
    copied, places = clipboard_nodes(), _CLIPBOARD["places"]
    own = {(c.owner, c.name, c.bone): k for k, c in enumerate(_CLIPBOARD["from"])}
    for same in (targets, () if editor else _really_picked(context, targets)):
        if set(own) <= {_name(n) for n in same} <= _CLIPBOARD["slots"]:
            return [(n, own[_name(n)]) for n in same if _name(n) in own]
    targets = in_pick_order(context, targets)
    if editor:
        if any(map(has_keys, targets)) and not (editor.dope and len(copied) == 1):
            targets = [n for n in targets if has_keys(n) or _name(n) in own]
        rest = iter([places[i] for i in sorted(places)])
        out = [(n, own[_name(n)] if _name(n) in own else 0 if len(copied) == 1 else next(rest, None)) for n in targets]
        return [(n, k) for n, k in out if k is not None]
    if len(_CLIPBOARD["slots"]) == 1:
        return [(n, 0) for n in targets]
    return [(n, places[i]) for i, n in enumerate(targets) if i in places]


def _target_layer(ob, path, index, edit):
    """The animation layer a paste onto channel ``path`` ``index`` of ``ob`` (an object, a mesh's shape keys) goes to,
    like Maya: the one whose keys ``ob`` shows when the channel is in it, else BaseAnimation; None without layers. A key
    editor's paste (``edit`` 'CHANNEL') goes to BaseAnimation when only that layer has a curve of ``path``."""
    import bpy
    from . import anim_layers
    if not anim_layers.has_layers(ob):
        return None
    layer = anim_layers.display_layer(bpy.context.scene, ob)
    if not anim_layers.is_member(ob, layer, path, index):
        return anim_layers.BASE
    if edit == 'CHANNEL':
        keyed = [name for name in (layer, anim_layers.BASE)
                 if any(fc.data_path == path for fc in anim_layers.layer_curves(ob, name))]
        return keyed[0] if keyed else layer
    return layer


def target_adds(node, rel, edit):
    """True when a paste onto ``node``'s channels ``rel`` goes to an additive animation layer."""
    from .anim_layer_tracks import adds, _strip, tracks
    layer = _target_layer(node.id_data, f"{prefix(node)}.{rel.lstrip('.')}".lstrip("."), 0, edit)
    return layer is not None and adds(node.id_data, _strip(tracks(node.id_data)[layer]).action)


def clip_onto(node, k, edit, value_offset=0.0):
    """[((part, relative path, axis), key records)] of the ``k``-th copied node for a paste onto ``node``: its
    channels; where ``node``'s curves hold a group of channels as the copied node's did and no lock is on them, those
    curves' own keys (part "whole", the motion between the keys stays exact)."""
    from ..ui import cb_channel_groups
    clip = dict(clipboard_nodes()[k])
    kept = _CLIPBOARD["whole"][k] if k < len(_CLIPBOARD["whole"]) and abs(value_offset) < 1e-12 else {}
    for rel, (mark, path, curves) in kept.items():
        group = cb_channel_groups.of_channels(node, rel, target_adds(node, rel, edit))
        named = [key for key in clip if key[0] == "node" and key[1].lstrip(".") == rel]
        if (group is None or len(named) != 3 or not group.same_curves(mark)
                or any(_cb().is_locked(node, key) for key in group.keys)):
            continue
        lead = named[0][1][:-len(rel)]
        for key in named:
            del clip[key]
        clip.update({("whole", lead + path, i): recs for i, recs in curves.items()})
    return list(clip.items())


def _target_curve(node, part, rel, index, t0, edit, only=None):
    """The F-curve a clipboard curve pastes into (made when missing, except driver curves). ``only``: the pointers of
    the curves it may be, none is made."""
    fc = _find_curve(node, part, rel, index, t0, edit, only is None)
    return fc if fc is None or only is None or fc.as_pointer() in only else None


def _find_curve(node, part, rel, index, t0, edit, make):
    pre = prefix(node) if part in ("node", "driver") else ""
    owner = node.id_data if part in ("node", "driver") else (
        getattr(node, "data", None) if part == "data" else getattr(getattr(node, "data", None), "shape_keys", None))
    if owner is None:
        return None
    # a joint's curve (".rotation_euler" after its bone path) onto an object and back: the same attribute, like Maya
    path = (pre + (rel if rel[:1] in (".", "[") else "." + rel)) if pre else rel.lstrip(".")
    if part == "driver":
        ad = owner.animation_data
        return ad.drivers.find(path, index=index) if ad is not None else None
    layer = _target_layer(owner, path, index, edit)
    if layer is not None:       # Blender's keying makes no curve on a node in animation layers
        from . import anim_layer_keys, anim_layer_tracks
        action = anim_layer_tracks._strip(anim_layer_tracks.tracks(owner)[layer]).action
        fc = anim_layer_tracks._fcurve(action, path, index)
        return fc if fc is not None or not make else anim_layer_keys._new_fcurve(owner, action, path, index)
    from .. import compat
    coll = compat.id_fcurve_collection(owner)
    fc = coll.find(path, index=index) if coll is not None else None
    if fc is not None or not make:
        return fc
    from . import point_key_guard
    point_key_guard.ready(owner)
    try:
        owner.keyframe_insert(path, index=index, frame=t0)
    except (TypeError, RuntimeError):
        return None
    coll = compat.id_fcurve_collection(owner)
    fc = coll.find(path, index=index) if coll is not None else None
    if fc is not None:
        while len(fc.keyframe_points):        # only the pasted keys
            fc.keyframe_points.remove(fc.keyframe_points[0], fast=True)
    return fc


class KeyEdit(NamedTuple):
    """What a paste does to one channel's keys: the keys at the times ``drop`` is true for go, the others move by
    ``shift`` (time -> frames), then ``keys`` = [(time, value, key record)] go in. Every other key stays as it is."""
    drop: Callable
    shift: Callable
    keys: list
    together: bool = False      # the keys go in first and their tangents are fitted once, not key by key


def _change(fc, edit):
    """``edit`` (``KeyEdit``) on F-curve ``fc``."""
    _remove_points(fc, [kp for kp in fc.keyframe_points if edit.drop(kp.co.x)])
    shifts = [edit.shift(kp.co.x) for kp in fc.keyframe_points]
    if any(shifts):
        for kp, dx in zip(fc.keyframe_points, shifts):
            _move(kp, dx)
        _keys_moved(fc)
    if edit.together:
        for t, value, rec in edit.keys:
            kp = fc.keyframe_points.insert(t, value, options={'FAST'})
            kp.type, kp.interpolation, kp.handle_left_type, kp.handle_right_type = rec[2:6]
            _set_easing(kp, rec)
            kp.handle_left = (t + rec[6][0], value + rec[6][1])
            kp.handle_right = (t + rec[7][0], value + rec[7][1])
    else:
        for t, value, rec in edit.keys:
            _insert(fc, t, value, rec)
    fc.update()


class PasteTarget(NamedTuple):
    """One channel a paste changes. ``turn``: the clipboard's values as its own; ``made``: it had no keys; ``unit``:
    its stored value per Maya value; ``value`` (time) -> its value; ``change`` (``KeyEdit``) writes."""
    turn: tuple
    made: bool
    unit: float
    value: Callable
    change: Callable


def curve_target(fc, turn, made):
    """The ``PasteTarget`` of a channel that has F-curve ``fc`` to itself."""
    return PasteTarget(turn, made, value_unit(fc), fc.evaluate, lambda edit: _change(fc, edit))


class _GroupPaste:
    """A paste into channels of ``group``. The edits of its channels come first (``change``); ``write`` then puts keys
    on the curves at the times those edits touch, and only there. ``channels``: the three channels as curves of their
    own, for their values between the pasted keys; ``was``: the same before any edit."""

    def __init__(self, group, curves):
        import bpy
        from ..ui import cb_channel_groups
        self.group, self.curves, self.edits = group, curves, {}
        self.made = not any(len(fc.keyframe_points) for fc in curves)
        self.action = bpy.data.actions.new("Pasted channels")
        slot = self.action.slots.new('OBJECT', "Channels")
        strip = self.action.layers.new("Channels").strips.new(type='KEYFRAME')
        bag = strip.channelbag(slot, ensure=True).fcurves
        picked = {i: [_key_record(kp, 0.0) for kp in fc.keyframe_points] for i, fc in enumerate(curves)}
        plan = cb_channel_groups.copy_plan(group, curves, picked, (0, 1, 2))
        records = cb_channel_groups.channel_records(group, curves, plan)
        self.channels, self.was = ([bag.new(path, index=axis) for axis in range(3)] for path in (group.rel, "was"))
        for made in (self.channels, self.was):
            for axis, fc in enumerate(made):
                for rec in records[axis]:
                    _insert(fc, rec[0], rec[1], rec)
                fc.update()

    def target(self, axis):
        from ..ui import cb_nodes
        shown = self._shown(axis)
        return PasteTarget(cb_nodes.SAME, self.made, path_unit(self.group.rel),
                           shown.evaluate, lambda edit: self.change(axis, edit))

    def _shown(self, axis):
        from ..ui import cb_channel_groups
        return cb_channel_groups.Shown(self.group, self.curves, axis, lambda t: (
            None if self.made else [fc.evaluate(t) for fc in self.was]))

    def change(self, axis, edit):
        self.edits[axis] = edit
        _change(self.channels[axis], edit)

    def write(self):
        """The edits onto the group's curves. A key all three channels lose goes and one all three move by the same
        moves as it is; a key some of them lose or move is set anew, for it holds the other channels too."""
        from ..ui import cb_channel_groups
        own = [{kp.co.x: _key_record(kp, 0.0) for kp in fc.keyframe_points} for fc in self.curves]
        times = {t: rec for recs in own for t, rec in recs.items()}
        stay, put = {}, {}      # {time of a key: its time after the paste}, {time to set a key: a record}
        for t, rec in times.items():
            ends = {None if e.drop(t) else round(t + e.shift(t), 4) for e in self.edits.values()}
            if len(self.edits) < 3:
                ends.add(round(t, 4))
            if len(ends) == 1:
                if None not in ends:
                    stay[t] = t + next(iter(self.edits.values())).shift(t)
                continue
            if round(t, 4) in ends:
                stay[t] = t
            put.update({t if end == round(t, 4) else end: rec for end in ends if end is not None})
        pasted = [{t: rec for t, _value, rec in self.edits[axis].keys} if axis in self.edits else {}
                  for axis in range(3)]
        for recs in pasted:
            for t, rec in recs.items():
                put[t] = rec
        named = {self.group.component(axis): axis for axis in range(3)}

        def record(i, t):
            """What a key of curve ``i`` at ``t`` takes its tangents from: the pasted key of the channel it is named
            after, its own key there for a channel not pasted, else any key pasted or found there."""
            axis, here = named.get(i), any(t in recs for recs in pasted)
            if here and (axis is None or axis in self.edits):
                found = pasted[axis].get(t) if axis is not None else None
            else:
                found = own[i].get(t)
            return found or put[t]

        plan = {i: {t: record(i, t) for t in put} for i in range(self.group.size)}
        now, rest = self.group.now(), sorted((new, t) for t, new in stay.items() if new not in put)

        def before(t, last):
            """The curves' values a key at ``t`` follows on from: those of the key before it, and its time."""
            old = [pair for pair in rest if pair[0] < t]
            set_ = [x for x in put if x < t]
            if last is not None and (not old or old[-1][0] < max(set_)):
                return last, max(set_)
            new, at = old[-1] if old else (None, t)
            return [fc.evaluate(at) if len(fc.keyframe_points) else now[i] for i, fc in enumerate(self.curves)], new

        channels = [self.channels[axis] if axis in self.edits else self._shown(axis) for axis in range(3)]
        records = cb_channel_groups.curve_records(self.group, channels, plan, before)
        for i, fc in enumerate(self.curves):
            if not len(fc.keyframe_points) and not self.made:       # its value holds at the keys that stay
                records[i] += [(new, now[i]) + times[t][2:] for new, t in rest]
            _change(fc, KeyEdit(lambda t: t not in stay, lambda t: stay[t] - t,
                                [(rec[0], rec[1], rec) for rec in records[i]]))

    def close(self):
        import bpy
        bpy.data.actions.remove(self.action)


def _locked(node, rel, axis):
    """True when channel ``rel`` ``axis`` of ``node`` is locked in the Channel Box."""
    cb = _cb()
    return any(cb.is_locked(node, c[0]) for c in cb.MAIN
               if cb.channel_prop(node, c[2]) == rel.lstrip(".") and max(c[3], 0) == axis)


@contextmanager
def paste_curves(node, edit, touch, only=None):
    """The channels a paste of the clipboard changes on ``node``: gives ``curve(part, rel, axis, t0)`` -> its
    ``PasteTarget``, or None when there is no curve or a lock keeps it out (``key_nodes.may_edit``). Every paste of the
    animation clipboard goes through here.

    A channel locked in the Channel Box gets no new curve, like Maya; one that has keys takes a paste that names only
    the node (``edit`` 'KEYS': Key menu, Time Slider), not one that names its channel ('CHANNEL': a key editor,
    'PICKED': its Channel Box row).

    ``only``: the pointers of the curves it may change; None = any, made when missing. Channels several curves hold
    together (``cb_channel_groups``) are written together when the paste is done (``_GroupPaste``)."""
    from ..ui import cb_channel_groups
    groups, adds = {}, {}

    def open_group(group, rel, t0):
        path = rel[:len(rel) - len(group.rel)] + group.path
        if only is not None and not any(_target_curve(node, "node", path, i, t0, edit, only)
                                        for i in range(group.size)):
            return None
        curves = [_target_curve(node, "node", path, i, t0, edit) for i in range(group.size)]
        if None in curves:
            for fc in curves:
                if fc is not None:
                    drop_empty(fc)
            return None
        return _GroupPaste(group, curves)

    def curve(part, rel, axis, t0):
        if part == "node" and rel not in adds:
            adds[rel] = target_adds(node, rel, edit)
        group = cb_channel_groups.of_channels(node, rel, adds[rel]) if part == "node" else None
        if group is not None:
            paste = groups[group.rel] if group.rel in groups else groups.setdefault(group.rel,
                                                                                    open_group(group, rel, t0))
            if paste is None or not all(may_edit(fc, edit) for fc in paste.curves):
                return None
            if (paste.made or edit != 'KEYS') and _locked(node, rel, axis):
                return None
            return paste.target(axis)
        index, turn = clip_curve(node, part, rel, axis, adds.get(rel, False))
        fc = _target_curve(node, "node" if part == "whole" else part, rel, index, t0, edit, only)
        if fc is None:
            return None
        made = not len(fc.keyframe_points)
        if not may_edit(fc, edit) or part == "node" and (made or edit != 'KEYS') and _locked(node, rel, axis):
            drop_empty(fc)                  # made just now
            return None
        touch(fc)
        return curve_target(fc, turn, made)

    try:
        yield curve
        for paste in groups.values():
            if paste is not None:
                if paste.edits:
                    for fc in paste.curves:
                        touch(fc)
                    paste.write()
                for fc in paste.curves:
                    drop_empty(fc)
    finally:
        for paste in groups.values():
            if paste is not None:
                paste.close()


def copied_curves(node, k, edit):
    """The curves on ``node`` of the copied channels of the ``k``-th copied node; None for one that has none."""
    from ..ui import cb_channel_groups
    out = []
    for part, rel, axis in clipboard_nodes()[k]:
        adds = part == "node" and target_adds(node, rel, edit)
        group = cb_channel_groups.of_channels(node, rel, adds) if part == "node" else None
        if group is not None:
            rel, wanted = rel[:len(rel) - len(group.rel)] + group.path, range(group.size)
        else:
            wanted = (clip_curve(node, part, rel, axis, adds)[0],)
        out += [_find_curve(node, part, rel, i, 0.0, edit, False) for i in wanted]
    return out


PASTE_METHODS = ("Insert", "Replace", "Merge")


def paste_scope(context, frame=None, time_range="Current", start=0.0, end=10.0, time_offset=0.0, value_offset=0.0,
                copies=1, method="Merge", replace_region="Time range", edit='KEYS', picked=False, pairs=None,
                others=()):
    """Maya pasteKey with the Paste Keys Options values:

    * time: Current = the current frame (or ``frame``), Start / Start/End = the Start time field, Clipboard = where
      the keys were copied; copy k (0-based) lands at time + offset + k * (clipboard span + offset).
    * Merge: the pasted keys go in, replacing keys at the same times, every other key stays. With Start/End a copied
      key that would land after the End time is left out, like Maya.
    * Insert: the key at the paste time goes, keys after it move right by the pasted length; where two copies meet,
      the earlier copy's key stays.
    * Replace: keys in the pasted region (Start/End: the fields' range) go first; Entire curve: every key goes.

    ``pairs`` = [(node, index of the copied node it takes or {channel: key records}, ``only`` of ``paste_curves``)]:
    default ``node_pairs`` of the selected nodes; ``others`` = [(F-curve, key records, turn)] pasted along;
    ``edit`` = the locks that keep a curve out (``key_nodes.may_edit``). The channels not pasted into keep their values
    (``time_hold.values_kept``).
    ``picked``: ``start``..``end`` are the times of the range picked in the Time Slider (``key_nodes.slider_times``).
    The copied time range is stretched or squeezed onto it, like Maya; the keys from its start up to its end go
    (Replace).
    Returns the number of pasted keys."""
    from . import point_key_guard, time_hold
    copied = clipboard_nodes()
    if not copied and not others:
        return 0
    span = float(_CLIPBOARD.get("span", 0.0))
    if time_range == "Clipboard":
        t = float(_CLIPBOARD.get("start", 0.0))
    elif time_range in ("Start", "Start/End"):
        t = float(start)
    else:
        t = float(context.scene.frame_current if frame is None else frame)
    copies = max(1, int(copies))
    fit = (end - start) / span if picked and span > EPS else 1.0
    span *= fit
    length = copies * (span + time_offset)
    last = max(start, end) if time_range == "Start/End" and method == "Merge" else math.inf
    # Replace: the times that lose their keys. A range that runs up to its end leaves the key at the end
    if time_range == "Start/End":
        lo, hi, up_to_end = min(start, end), max(start, end), picked
    else:
        lo, hi, up_to_end = t, t + length, _CLIPBOARD["up_to_end"]
    hi += -EPS if up_to_end else EPS

    def goes(x):
        if method == "Insert":
            return abs(x - t) <= EPS
        return method == "Replace" and (replace_region == "Entire curve" or lo - EPS <= x <= hi)

    def moves(x):
        return length if method == "Insert" and x > t + EPS else 0.0

    def put(target, recs):
        dv = target.turn[0] * value_offset * target.unit
        keys, placed = [], []
        for c in range(copies):
            base = t + time_offset + c * (span + time_offset)
            for rec in _stretched(turned_records(recs, target.turn), fit):
                at = base + rec[0]
                if method == "Insert" and any(abs(at - x) <= EPS for x in placed):
                    continue    # Insert: where two copies meet, the earlier copy's key stays (like Maya)
                if at > last + EPS:
                    continue
                keys.append((at, rec[1] + dv, rec))
                placed.append(at)
        target.change(KeyEdit(goes, moves, keys))
        return len(keys)

    n = 0
    if pairs is None:
        pairs = [(node, k, None) for node, k in node_pairs(context, nodes(context))]
    ids = ids_of([node for node, _k, _only in pairs]) + time_hold.owners_of([fc for fc, _recs, _turn in others])
    with time_hold.values_kept(context, dict.fromkeys(ids)) as touch:
        for fc, recs, turn in others:
            if may_edit(fc, edit):
                touch(fc)
                n += put(curve_target(fc, turn, False), recs)
        for node, k, only in pairs:
            shape_keys = False
            with paste_curves(node, edit, touch, only) as curve:
                clip = k.items() if isinstance(k, dict) else clip_onto(node, k, edit, value_offset)
                for (part, rel, axis), recs in clip:
                    shape_keys = shape_keys or part == "data"
                    target = curve(part, rel, axis, t + time_offset + recs[0][0] * fit)
                    if target is not None:
                        n += put(target, recs)
            if shape_keys:
                point_key_guard.pasted(getattr(node, "data", None))
    return n


def paste_menu(context, **options):
    """Paste of the Key menu and its option box: ``paste_scope``, the new keys selected."""
    with new_keys_selected():
        n = paste_scope(context, **options)
    note_keys(context)
    return n


def delete_scope(context, scope, method="Keys", adjustment="None", connect=False, clipboard=False):
    """Maya cutKey / cutKey -clear with the Delete / Cut Keys Options values:
    Keys = the keys in the range; Segments = also a key where the curve crosses each
    range end; Collapse = keys after the range move left by its length; Segments + Connect = the curve after the range
    joins the start key (later keys move left and by the value difference). ``clipboard`` (Cut) copies first.
    With Channels All keyable a nonkeyable or hidden channel keeps its keys (``keyable_curves``).
    The other channels keep their values (``time_hold.values_kept``). Returns the number of keys removed."""
    from . import time_hold
    if clipboard:
        copy_scope(context, scope, method)
    rng = scope_range(context, scope)
    n = 0
    refs = list(keyable_curves(scope, _edit_curves(context, scope)))
    with time_hold.values_kept(context, ids_of([ref.node for ref in refs])) as touch:
        for ref in refs:
            fc = ref.fc
            if not _changes(ref, rng, method):
                continue
            touch(fc)
            if rng is None:
                n += remove_keys(fc, list(fc.keyframe_points))
                continue
            a, b = rng
            if method == "Segments" and len(fc.keyframe_points):
                va, vb = fc.evaluate(a), fc.evaluate(b)
                inner = [kp for kp in fc.keyframe_points if a + EPS < kp.co.x < b - EPS]
                n += len(inner)
                _remove_points(fc, inner)
                for t, v in ((a, va), (b, vb)):
                    if not any(abs(kp.co.x - t) <= EPS for kp in fc.keyframe_points):
                        kp = fc.keyframe_points.insert(t, v)
                        kp.interpolation = 'LINEAR'
                        kp.select_control_point = kp.select_left_handle = kp.select_right_handle = False
                if connect:
                    _remove_points(fc, [kp for kp in fc.keyframe_points if abs(kp.co.x - b) <= EPS])
                    for kp in fc.keyframe_points:
                        if kp.co.x > b + EPS:
                            _move(kp, a - b)
                            _offset_value(kp, va - vb)
                elif adjustment == "Collapse":
                    for kp in fc.keyframe_points:
                        if kp.co.x >= b - EPS and kp.co.x > a + EPS:
                            _move(kp, a - b)
            elif adjustment != "Collapse":
                n += remove_keys(fc, _points(ref, rng))
                continue
            else:
                pts = _points(ref, rng)
                n += len(pts)
                _remove_points(fc, pts)
                for kp in fc.keyframe_points:
                    if kp.co.x > b + EPS:
                        _move(kp, a - b)
            _drop_empty(ref)
    return n


def _changes(ref, rng, method):
    """``delete_scope`` changes the curve: it has keys in the range, or gets some at the range's ends."""
    if rng is None or _points(ref, rng):
        return True
    return method == "Segments" and len(ref.fc.keyframe_points) > 0


def _part_id(node, part):
    """The ID whose animation plays a curve ``part`` (``CurveRef``) of ``node``: the node's (an object, a joint's
    skeleton), the object data's or its shape keys'."""
    if part == "data":
        return getattr(node, "data", None)
    if part == "shape":
        return getattr(getattr(node, "data", None), "shape_keys", None)
    return node.id_data


def scale_points(fc, pts, tmap, value_pivot=0.0, value_scale=1.0, update=True, method="Scale/Pivot"):
    """Maya scaleKey on the keys ``pts`` of ``fc``: times through ``tmap``, values about ``value_pivot`` (Maya
    units) by ``value_scale``, handles with them. Method Start/End only moves times (Maya: the values stay, the
    option window greys the value fields). Every Scale Keys entry (Key menu window, Graph Editor / Dope Sheet
    Edit > Scale) runs this. Returns the number of keys."""
    if method == "Start/End":
        value_scale = 1.0
    vp = value_pivot * value_unit(fc)
    for kp in pts:
        x, y = kp.co.x, kp.co.y
        nx, ny = tmap(x), vp + (y - vp) * value_scale
        ks = tmap(x + 1.0) - nx
        for h in (kp.handle_left, kp.handle_right):
            h.x, h.y = nx + (h.x - x) * ks, ny + (h.y - y) * value_scale
        kp.co.x, kp.co.y = nx, ny
    if update:
        fc.update()
    return len(pts)


def scale_scope(context, scope, method="Scale/Pivot", only_specified=True, time_scale=1.0, time_pivot=0.0,
                value_scale=1.0, value_pivot=0.0, new_start=1.0, new_end=10.0):
    """Maya scaleKey with the Scale Keys Options values: Scale/Pivot
    scales key times about the time pivot and values about the value pivot (Maya units); Start/End maps the range
    (All: first..last key) onto New start / end. With Only scale specified keys off, keys before / after the range
    move with the first / last scaled key. With Channels All keyable a nonkeyable or hidden channel keeps its keys
    as they are (``keyable_curves``), like Maya. Returns the number of keys scaled."""
    rng = scope_range(context, scope)
    refs = keyable_curves(scope, _edit_curves(context, scope))
    if method == "Start/End":
        if rng is None:
            frames = [kp.co.x for r in refs for kp in r.fc.keyframe_points]
            if not frames:
                return 0
            span_rng = (min(frames), max(frames))
        else:
            span_rng = rng
        width = span_rng[1] - span_rng[0]
        k = (new_end - new_start) / width if abs(width) > EPS else 1.0

        def tmap(x):
            return new_start + (x - span_rng[0]) * k
    else:
        def tmap(x):
            return time_pivot + (x - time_pivot) * time_scale
    n = 0
    for ref in refs:
        fc = ref.fc
        inside = _points(ref, rng)
        if not inside:
            continue
        ids = {kp.as_pointer() for kp in inside}
        first = min(inside, key=lambda p: p.co.x)
        last = max(inside, key=lambda p: p.co.x)
        d_first, d_last = tmap(first.co.x) - first.co.x, tmap(last.co.x) - last.co.x
        n += scale_points(fc, inside, tmap, value_pivot, value_scale, update=False, method=method)
        if not only_specified and rng is not None:
            for kp in fc.keyframe_points:
                if kp.as_pointer() in ids:
                    continue
                if kp.co.x < rng[0] - EPS:
                    _move(kp, d_first)
                elif kp.co.x > rng[1] + EPS:
                    _move(kp, d_last)
        fc.update()
    return n


def _snap(x, m):
    """``x`` to the nearest multiple of ``m``; a half goes away from zero (Maya: 10.5 -> 11, -0.5 -> -1)."""
    if m <= 0:
        return x
    q = math.floor(abs(x) / m + 0.5) * m
    return math.copysign(q, x) if q else 0.0


SNAP_SKIPPED = ("Had to skip snapping some keys: more than one key would land on the same time. They were left "
                "where they are.")
_snap_skips = [0]       # keys left where they were by the snap commands since ``take_snap_skips``


def snap_points(fc, pts, snap="Times", time_multiple=1.0, value_multiple=1.0):
    """Maya snapKey on the keys ``pts`` of ``fc``: times to the nearest multiple of ``time_multiple`` (a half
    goes away from zero), values (Maya units) to multiples of ``value_multiple``. Keys that would land on one time
    (with each other or with a key already there) all stay where they are: nothing merges (``take_snap_skips``
    counts them). Every Snap entry (Key menu, its option box, Time Slider, Graph Editor / Dope Sheet Edit > Snap,
    ``snap_curves``) runs this. Returns the number of keys that moved."""
    n = 0
    u = value_unit(fc)
    skip = set()
    if snap in ("Times", "Both"):
        ids = {kp.as_pointer() for kp in pts}
        landing = {}
        for kp in pts:
            landing.setdefault(round(_snap(kp.co.x, time_multiple), 6), []).append(kp)
        for kp in fc.keyframe_points:           # a key left out stays put, so one already on a landing time counts
            if kp.as_pointer() not in ids:
                landing.get(round(kp.co.x, 6), []).append(kp)
        skip = {kp.as_pointer() for group in landing.values() if len(group) > 1 for kp in group
                if abs(_snap(kp.co.x, time_multiple) - kp.co.x) > 1e-9 and kp.as_pointer() in ids}
    for kp in pts:
        if kp.as_pointer() in skip:
            continue
        hit = False
        if snap in ("Times", "Both"):
            dx = _snap(kp.co.x, time_multiple) - kp.co.x
            if abs(dx) > 1e-9:
                _move(kp, dx)
                hit = True
        if snap in ("Values", "Both"):
            dv = _snap(kp.co.y / u, value_multiple) * u - kp.co.y
            if abs(dv) > 1e-12:
                _offset_value(kp, dv)
                hit = True
        n += hit
    _snap_skips[0] += len(skip)
    fc.update()
    return n


def take_snap_skips():
    """How many keys the snap commands left where they were since the last call (and start counting again)."""
    n, _snap_skips[0] = _snap_skips[0], 0
    return n


def snap_curves(pairs, snap="Times", time_multiple=1.0, value_multiple=1.0):
    """One Snap Keys command on [(fcurve, [keyframe points])] (``snap_points`` on each): Maya's warning once when
    keys had to stay where they were. Returns the number of keys that moved."""
    take_snap_skips()
    n = sum(snap_points(fc, pts, snap, time_multiple, value_multiple) for fc, pts in pairs)
    if take_snap_skips():
        from ..command_line import runner
        from ..ui import notices
        runner.message("WARNING", SNAP_SKIPPED)
        notices.show(SNAP_SKIPPED)
    return n


def snap_scope(context, scope, snap="Times", time_multiple=1.0, value_multiple=1.0):
    """Maya snapKey with the Snap Keys Options values on the keys of the scope (``snap_points``). With Channels All
    keyable a nonkeyable or hidden channel keeps its keys where they are (``keyable_curves``). Returns the number of
    keys that moved."""
    rng = scope_range(context, scope)
    return snap_curves([(ref.fc, _points(ref, rng)) for ref in keyable_curves(scope, _edit_curves(context, scope))],
                       snap, time_multiple, value_multiple)
