# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya's Key menu commands with their option window values: Cut / Copy / Paste / Delete / Scale / Snap Keys on a
``KeyScope`` (which nodes, hierarchy, channels, driven and shape curves, time range) and the kit's animation clipboard
(``_CLIPBOARD``). Entry points ``copy_scope``, ``paste_scope``, ``delete_scope``, ``scale_scope``, ``snap_scope``;
used by option_windows_edit, graph_key_menu and time_keys (which re-exports these names).
"""

import math

from .key_nodes import (_cb, channel_box_locked, channel_box_nonkeyable, _in, may_edit, _move, node_fcurves, nodes,
                        prefix, slider_fcurves)

# written by ``_fill_clipboard`` only. "up_to_end": the copied range runs up to, not onto, its last time: a Time Slider
# range (``key_nodes.slider_times``); any other copy has its last time in it
_CLIPBOARD = {"nodes": [], "span": 0.0, "start": 0.0, "up_to_end": False}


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
    ns = nodes(context)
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


def _channel_filter(context, node):
    """{(data path, index)} of the Channel Box's selected channels on ``node`` (From Channel Box), None = all."""
    cb = _cb()
    allowed = set()
    for k in cb.selected_channels(context):
        if cb.is_shape_key(k) or cb.is_blend_key(k):    # curves on the object data / Key datablock, not the node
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
    return allowed or None      # nothing selected in the Channel Box: every channel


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
        if scope.shapes and allowed is None and not _cb().is_bone(node):
            data = getattr(node, "data", None)
            for part, idb in (("data", data), ("shape", getattr(data, "shape_keys", None))):
                if idb is None or (part == "shape" and scope.slider):    # Time Slider: not the blendShape node's
                    continue
                for fc in compat.id_fcurves(idb):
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


def cut_channels(context, per_node, a=-math.inf, b=math.inf, clipboard=False):
    """Maya cutKey on channels: ``per_node`` = [(node, its channels' F-curves)], the keys in ``a``..``b`` go
    (``remove_keys``); a channel locked in the Channel Box keeps its keys (``key_nodes.may_edit``). ``clipboard``
    (cutKey without -clear, Channel Box Cut Selected): the removed keys go onto the animation clipboard first.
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
                    end=None if math.isinf(b) else b)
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
    """One clipboard key: time from ``origin``, value, type, interpolation, handle types and offsets."""
    return (kp.co.x - origin, kp.co.y, kp.type, kp.interpolation, kp.handle_left_type, kp.handle_right_type,
            (kp.handle_left.x - kp.co.x, kp.handle_left.y - kp.co.y),
            (kp.handle_right.x - kp.co.x, kp.handle_right.y - kp.co.y))


def _segment_record(fc, t, origin):
    """Maya Method Segments: a key where the curve crosses a range end (its value on the curve, linear)."""
    return (t - origin, fc.evaluate(t), 'KEYFRAME', 'LINEAR', 'VECTOR', 'VECTOR', (0.0, 0.0), (0.0, 0.0))


def _insert(fc, t, value, rec=None):
    kp = fc.keyframe_points.insert(t, value, keyframe_type=rec[2] if rec else 'KEYFRAME')
    if rec is not None:
        kp.interpolation = rec[3]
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
    return _fill_clipboard(copied, span, origin, up_to_end=scope.slider and rng is not None)


def signed_records(recs, sign):
    """Key records with their values (and handle heights) times ``sign``."""
    if sign > 0.0:
        return recs
    return [(r[0], -r[1]) + tuple(r[2:6]) + ((r[6][0], -r[6][1]), (r[7][0], -r[7][1])) for r in recs]


def _stretched(recs, factor):
    """Key records with their times (and handle lengths) times ``factor``."""
    if factor == 1.0:
        return recs
    return [(r[0] * factor,) + tuple(r[1:6]) + ((r[6][0] * factor, r[6][1]), (r[7][0] * factor, r[7][1]))
            for r in recs]


def clip_curve(node, part, rel, axis):
    """(component index, sign) of ``node``'s curve that a clipboard curve ``(part, rel, axis)`` pastes into: the
    clipboard holds channels, like Maya (a joint's Rotate X keys paste onto Rotate X, with its values,
    ``cb_nodes.channel_curve``)."""
    if part != "node":
        return axis, 1.0
    from ..ui import cb_nodes
    return cb_nodes.channel_curve(node, rel, axis)


def _fill_clipboard(copied, span, origin, up_to_end=False):
    """``copied`` = [(CurveRef, key records)] becomes the animation clipboard: per node {(part, relative path,
    channel axis): key records in the channel's values} (``clip_curve``). ``up_to_end``: see ``_CLIPBOARD``. Count of
    keys."""
    from ..ui import cb_nodes
    per_node = {}
    n = 0
    for ref, recs in copied:
        if recs:
            part, rel, index = ref.key
            sign = 1.0
            if part == "node":
                index, sign = cb_nodes.curve_channel(ref.node, rel, index)
            per_node.setdefault(ref.node.as_pointer(), {})[(part, rel, index)] = signed_records(recs, sign)
            n += len(recs)
    _CLIPBOARD.update(nodes=list(per_node.values()), span=span, start=origin, up_to_end=up_to_end)
    return n


def copy_picked(context, picked, on=None, start=None, end=None):
    """The keys ``picked`` = [(F-curve, keys)] onto the animation clipboard, Maya's one clipboard: a copy in a key
    editor, the Channel Box's Copy / Cut Selected and the script command cutKey all fill it, and every paste reads it.
    ``on``: the nodes the curves belong to (default: the selected nodes, then every object). ``start`` / ``end``:
    the time range copied (default: the first and last picked key). The curves keep the order of ``picked``. Count
    of keys."""
    _note_kit_copy()        # a key editor's copy marks itself afterwards
    want = {fc.as_pointer(): pts for fc, pts in picked}
    scope = KeyScope()
    refs = [r for r in scope_curves(context, scope, on) if r.fc.as_pointer() in want]
    have = {r.fc.as_pointer() for r in refs}
    if len(have) < len(want):           # curves of nodes that aren't selected (Only Show Selected off)
        refs += [r for r in scope_curves(context, scope, context.scene.objects)
                 if r.fc.as_pointer() in want and r.fc.as_pointer() not in have]
    by_curve = {r.fc.as_pointer(): r for r in refs}
    frames = [kp.co.x for pts in want.values() for kp in pts]
    if not frames:
        return _fill_clipboard([], 0.0, 0.0)
    origin = min(frames) if start is None else min(start, min(frames))
    copied = [(by_curve[fc.as_pointer()], [_key_record(kp, origin) for kp in pts])
              for fc, pts in picked if fc.as_pointer() in by_curve]
    last = max(frames) if end is None else max(end, max(frames))
    return _fill_clipboard(copied, last - origin, origin)


def clipboard_nodes():
    """The animation clipboard every paste reads (Key menu, Time Slider, key editors, Channel Box Paste Selected):
    one {(part, relative path, index): key records} per copied node."""
    return _CLIPBOARD.get("nodes") or []


def _target_curve(node, part, rel, index, t0):
    """The F-curve a clipboard curve pastes into (made when missing, except driver curves)."""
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
    from .. import compat
    coll = compat.id_fcurve_collection(owner)
    fc = coll.find(path, index=index) if coll is not None else None
    if fc is not None:
        return fc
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


PASTE_METHODS = ("Insert", "Replace", "Merge")


def paste_scope(context, frame=None, time_range="Current", start=0.0, end=10.0, time_offset=0.0, value_offset=0.0,
                copies=1, method="Merge", replace_region="Time range", edit='KEYS', picked=False):
    """Maya pasteKey with the Paste Keys Options values:

    * time: Current = the current frame (or ``frame``), Start / Start/End = the Start time field, Clipboard = where
      the keys were copied; copy k (0-based) lands at time + offset + k * (clipboard span + offset).
    * Merge: the pasted keys go in, replacing keys at the same times, every other key stays. With Start/End a copied
      key that would land after the End time is left out, like Maya.
    * Insert: the key at the paste time goes, keys after it move right by the pasted length; where two copies meet,
      the earlier copy's key stays.
    * Replace: keys in the pasted region (Start/End: the fields' range) go first; Entire curve: every key goes.

    One copied node goes onto every target node, several in order; ``edit`` = the locks that keep a curve out
    (``key_nodes.may_edit``). The channels not pasted into keep their values (``time_hold.values_kept``).
    ``picked``: ``start``..``end`` are the times of the range picked in the Time Slider (``key_nodes.slider_times``).
    The copied time range is stretched or squeezed onto it, like Maya; the keys from its start up to its end go
    (Replace).
    Returns the number of pasted keys."""
    from . import time_hold
    copied = clipboard_nodes()
    if not copied:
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
    n = 0
    targets = nodes(context)
    with time_hold.values_kept(context, ids_of(targets)) as touch:
        for i, node in enumerate(targets):
            curves = copied[0] if len(copied) == 1 else (copied[i] if i < len(copied) else None)
            if curves is None:
                break
            held = channel_box_locked(node) if edit == 'CHANNEL' else ()
            for (part, rel, axis), recs in curves.items():
                index, sign = clip_curve(node, part, rel, axis)
                recs = _stretched(signed_records(recs, sign), fit)
                fc = _target_curve(node, part, rel, index, t + time_offset + recs[0][0])
                if fc is None:
                    continue
                if not may_edit(fc, edit, held):
                    drop_empty(fc)          # made just now
                    continue
                dv = sign * value_offset * value_unit(fc)
                touch(fc)
                pts = list(fc.keyframe_points)
                if method == "Insert":
                    _remove_points(fc, [kp for kp in pts if abs(kp.co.x - t) <= EPS])
                    for kp in fc.keyframe_points:
                        if kp.co.x > t + EPS:
                            _move(kp, length)
                elif method == "Replace":
                    if replace_region == "Entire curve":
                        _remove_points(fc, pts)
                    else:
                        _remove_points(fc, [kp for kp in pts if lo - EPS <= kp.co.x <= hi])
                placed = []
                for k in range(copies):
                    base = t + time_offset + k * (span + time_offset)
                    for rec in recs:
                        at = base + rec[0]
                        if method == "Insert" and any(abs(at - x) <= EPS for x in placed):
                            continue        # Insert: where two copies meet, the earlier copy's key stays (like Maya)
                        if at > last + EPS:
                            continue
                        _insert(fc, at, rec[1] + dv, rec)
                        placed.append(at)
                        n += 1
                fc.update()
                if not placed:
                    drop_empty(fc)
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
