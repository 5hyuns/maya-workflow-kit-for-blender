# SPDX-License-Identifier: GPL-3.0-or-later
"""Key edits on the keys a Graph Editor / Dope Sheet shows: the selected keys (``selected_keys``, ``editor_curves``),
Cut / Copy / Paste / Delete / Scale / Snap Keys on them (``*_selected``, ``paste_editor``), Add / Remove Inbetween
(``inbetween``), Mute / Unmute Key (``mute_selected``), Remove Key by time (``remove_keys``) and Clamp / Offset
Curves (``clamp_keys``, ``offset_keys``). The operators that run them are in graph_key_menu, which re-exports them.
"""

import bpy

from . import key_nodes, key_scope, time_hold, time_keys

MUTE_NAME = "Maya mute"
EPS = 1e-4
_END_GAP = 1e-3      # the hold stops just before the next unmuted key (Maya: that key's own value at its time)
_FAR = 1e7           # a muted last key holds to the end


def _space(context):
    space = getattr(context, "space_data", None)
    if space is None:
        return None
    if space.type == 'GRAPH_EDITOR' or (space.type == 'DOPESHEET_EDITOR' and space.mode != 'TIMELINE'):
        return space
    return None


def in_key_editor(context):
    return _space(context) is not None


def editor_curves(context):
    """The editable curves a Graph Editor / Dope Sheet shows."""
    if not in_key_editor(context):
        return []
    curves = getattr(context, "editable_fcurves", None)
    if curves is None:
        curves = getattr(context, "visible_fcurves", None) or ()
    return list(curves)


def selected_keys(context):
    """[(fcurve, [selected keyframe points])] in the key editor (in the Graph Editor the driven-key curves the kit
    draws too)."""
    from ..ui import graph_driven
    out = []
    for fc in editor_curves(context) + [fc for fc, _chan in graph_driven.editable(context)]:
        pts = [kp for kp in fc.keyframe_points if kp.select_control_point]
        if pts:
            out.append((fc, pts))
    return out


def edit_keys(context):
    """``selected_keys`` without the curves a lock keeps from being edited (``key_nodes.may_edit``)."""
    return [(fc, pts) for fc, pts in selected_keys(context) if key_nodes.may_edit(fc, 'KEYS')]


def held_keys(context):
    """True when a lock keeps some of the selected keys from being edited."""
    return any(not key_nodes.may_edit(fc, 'KEYS') for fc, _pts in selected_keys(context))


def has_selected_keys(context):
    return bool(selected_keys(context))


# --- selected-key versions of the key windows ---------------------------------------------------------------

def _remove(fc, pts):
    """Remove the keyframe points ``pts`` of ``fc``: by index, last first (removing a key moves the ones after it, so
    a point taken before the first removal can name another key afterwards)."""
    ids = {kp.as_pointer() for kp in pts}
    idx = [i for i, kp in enumerate(fc.keyframe_points) if kp.as_pointer() in ids]
    for i in reversed(idx):
        fc.keyframe_points.remove(fc.keyframe_points[i])
    fc.update()


def delete_selected(context):
    """Delete Keys in a Graph Editor or a Dope Sheet (the Delete key and Edit > Delete in both): the selected keys
    (in a Dope Sheet those of folded rows too), with ``key_scope.remove_keys``: a curve that lost its last key goes,
    the keys next to the removed ones take Maya's tangents again right away; a locked channel's or animation layer's
    keys stay. The other channels keep their values (``time_hold.values_kept``). Count removed."""
    from . import graph_driven_keys
    with time_hold.values_kept(context, time_hold.owners_of([fc for fc, _pts in edit_keys(context)])) as touch:
        n = graph_driven_keys.delete_selected(context)     # driven-key curves first: a curve without keys goes
        for fc, pts in edit_keys(context):
            touch(fc)
            n += key_scope.remove_keys(fc, pts)
    return n


# Where the last copy was made: "editor" (a key editor: Blender's key buffer, and the kit's clipboard for a paste
# outside the editor) or "kit" (the Time Slider, the Key menu: the kit's clipboard). Every paste gives the last copy.
_clip = {"from": None}


def _picked_curves(context):
    """[(F-curve, selected keys)] of the editor's animation curves. A Dope Sheet's own copy takes the selected keys of
    folded rows too, so there the selected nodes' curves are looked through as well."""
    curves = {fc.as_pointer(): fc for fc in editor_curves(context)}
    if _space(context).type == 'DOPESHEET_EDITOR':
        for ref in key_scope.scope_curves(context, key_scope.KeyScope()):
            curves.setdefault(ref.fc.as_pointer(), ref.fc)
    picked = [(fc, [kp for kp in fc.keyframe_points if kp.select_control_point]) for fc in curves.values()]
    return [(fc, pts) for fc, pts in picked if pts]


def copy_selected(context):
    """Copy Keys from a key editor: the selected keys to the editor's own key buffer and to the kit's clipboard; in
    the Graph Editor the selected driven keys go to theirs (``graph_driven_keys``) along. Count of keys."""
    space = _space(context)
    if space is None:
        return 0
    from . import graph_driven_keys
    graph = space.type == 'GRAPH_EDITOR'
    picked = _picked_curves(context)
    if not picked and not (graph and has_selected_keys(context)):
        return 0
    if picked:
        try:
            (bpy.ops.graph.copy if graph else bpy.ops.action.copy)()
        except RuntimeError:
            picked = []
    if graph:
        n = graph_driven_keys.copy_selected(context, bool(picked))
    else:
        graph_driven_keys.clear_clip()
        n = 0
    if not (n or picked):
        return 0
    key_scope.copy_picked(context, picked)
    _clip["from"] = "editor"
    return n + sum(len(pts) for _fc, pts in picked)


def cut_selected(context):
    n = copy_selected(context)
    if n:
        delete_selected(context)
    return n


def note_kit_copy():
    _clip["from"] = "kit"


def editor_clipboard():
    return _clip["from"] == "editor"


def kit_clipboard():
    """The last copy was made outside the key editors (Time Slider, Key menu): a key editor pastes it too."""
    return _clip["from"] == "kit" and bool(key_scope._CLIPBOARD["nodes"])


def paste_editor(context, time_range="Current", time_offset=0.0, value_offset=0.0, copies=1, method="Merge"):
    """Paste Keys into a key editor from its buffer: Current = at the current time, Clipboard = at the copied
    times; Merge mixes, Replace replaces the pasted range, Insert pushes later keys right by the pasted length.
    Time / value offsets move the pasted keys; Copies repeats them end to end. A newer copy made outside the key
    editors is what gets pasted, onto the selected nodes."""
    space = _space(context)
    if space is None:
        return 0
    if kit_clipboard():
        return key_scope.paste_scope(context, time_range=time_range, time_offset=time_offset,
                                     value_offset=value_offset, copies=copies, method=method, edit='CHANNEL')
    graph = space.type == 'GRAPH_EDITOR'
    from . import graph_driven_keys
    if graph and graph_driven_keys.has_clip():      # driven keys copied: the kit's clipboard (time keys along)
        n = graph_driven_keys.paste(context, time_range, time_offset, value_offset, copies, method)
        if not graph_driven_keys.clip_native():
            return n
        return n + paste_editor_native(context, time_range, time_offset, value_offset, copies, method)
    return paste_editor_native(context, time_range, time_offset, value_offset, copies, method)


def _own_target(context):
    """False when the one curve a lock leaves in the editor isn't one of the copied channels: Blender pastes a single
    copied curve into a single target whatever its channel."""
    free = [fc for fc in editor_curves(context) if not key_nodes.channel_locked(fc)]
    copied = [key for node in key_scope._CLIPBOARD["nodes"] for key in node]
    if len(free) != 1 or not copied:
        return True
    from ..ui import graph_channels
    axis = graph_channels.clip_axis(free[0])        # the clipboard names channels (``key_scope.clip_curve``)
    return any(free[0].data_path.endswith(rel) and axis == index for _part, rel, index in copied)


def paste_editor_native(context, time_range="Current", time_offset=0.0, value_offset=0.0, copies=1, method="Merge",
                        flipped=False):
    """Paste Keys from the editor's own key buffer; ``flipped`` = the mirrored pose (left and right swapped). The
    channels not pasted into keep their values (``time_hold.values_kept``)."""
    with time_hold.values_kept(context, time_hold.owners_of(editor_curves(context))) as touch:
        return _paste_buffer(context, time_range, time_offset, value_offset, copies, method, flipped, touch)


def _paste_buffer(context, time_range, time_offset, value_offset, copies, method, flipped, touch):
    space = _space(context)
    graph = space.type == 'GRAPH_EDITOR'
    paste = bpy.ops.graph.paste if graph else bpy.ops.action.paste
    offset = 'NONE' if time_range == "Clipboard" else 'START'
    merge = 'OVER_RANGE' if method == "Replace" else 'MIX'
    n = 0
    shift = 0.0
    for _i in range(max(1, int(copies))):
        before = {fc.as_pointer(): {kp.as_pointer() for kp in fc.keyframe_points} for fc in editor_curves(context)}
        try:
            with key_nodes.locks_held('CHANNEL', context) as held:
                if held and not _own_target(context):
                    return n
                paste(offset=offset, merge=merge, flipped=flipped)
        except RuntimeError:
            return n
        pasted = []
        for fc in editor_curves(context):
            if fc in held:
                continue
            old = before.get(fc.as_pointer(), set())
            pasted += [(fc, kp) for kp in fc.keyframe_points if kp.as_pointer() not in old or kp.select_control_point]
        if not pasted:
            return n
        span = max(kp.co.x for _f, kp in pasted) - min(kp.co.x for _f, kp in pasted)
        dx = time_offset + shift
        for fc, kp in pasted:
            u = time_keys.value_unit(fc)
            if abs(dx) > 1e-9:
                time_keys._move(kp, dx)
            if abs(value_offset) > 1e-12:
                time_keys._offset_value(kp, value_offset * u)
        if method == "Insert":
            start = min(kp.co.x for _f, kp in pasted)
            ids = {kp.as_pointer() for _f, kp in pasted}
            for fc in {f.as_pointer(): f for f, _k in pasted}.values():
                for kp in fc.keyframe_points:
                    if kp.as_pointer() not in ids and kp.co.x >= start - EPS:
                        time_keys._move(kp, span + 1.0)
        for fc in {f.as_pointer(): f for f, _k in pasted}.values():
            touch(fc)
            fc.update()
        n += len(pasted)
        shift += span + 1.0
    return n


def scale_selected(context, method="Scale/Pivot", time_scale=1.0, time_pivot=0.0, value_scale=1.0, value_pivot=0.0,
                   new_start=1.0, new_end=10.0):
    """Scale Keys from a key editor: the selected keys (time about the pivot, values about the value pivot in Maya
    units; Start/End maps the selected keys' span onto New start / end)."""
    sel = edit_keys(context)
    if not sel:
        return 0
    if method == "Start/End":
        xs = [kp.co.x for _f, pts in sel for kp in pts]
        a, b = min(xs), max(xs)
        k = (new_end - new_start) / (b - a) if b - a > EPS else 1.0

        def tmap(x):
            return new_start + (x - a) * k
    else:
        def tmap(x):
            return time_pivot + (x - time_pivot) * time_scale
    return sum(key_scope.scale_points(fc, pts, tmap, value_pivot, value_scale, method=method) for fc, pts in sel)


def snap_selected(context, snap="Times", time_multiple=1.0, value_multiple=1.0):
    """Snap Keys from a key editor: the selected keys (``key_scope.snap_curves``)."""
    return key_scope.snap_curves(edit_keys(context), snap, time_multiple, value_multiple)


# --- Add / Remove Inbetween ---------------------------------------------------------------------------------

def inbetween_curves(curves, frame, delta):
    """Add (+1) / Remove (-1) Inbetween on ``curves``: every key at or after ``frame`` (the key on it included)
    moves by ``delta`` frames, the key selection not looked at. A key moved onto another stays a separate key (Maya
    ``-option over``). Every entry (Time Slider, Graph Editor / Dope Sheet Keys menu, marking menu) runs this.
    Count moved."""
    n = 0
    for fc in curves:
        pts = [kp for kp in fc.keyframe_points if kp.co.x >= frame - EPS]
        if delta < 0:
            pts.sort(key=lambda kp: kp.co.x)
        else:
            pts.sort(key=lambda kp: -kp.co.x)
        for kp in pts:
            time_keys._move(kp, delta)
        if pts:
            # sort without merging keys on the same time (FCurve.update would merge them)
            fc.keyframe_points.sort()
            fc.keyframe_points.handles_recalc()
            n += len(pts)
    return n


def inbetween(context, delta):
    """Add / Remove Inbetween on the curves the Graph Editor / Dope Sheet shows (``inbetween_curves``)."""
    frame = context.scene.frame_current + context.scene.frame_subframe
    return inbetween_curves(key_nodes.editable(editor_curves(context), 'KEYS'), frame, delta)


# --- Mute / Unmute Key --------------------------------------------------------------------------------------

def mute_modifiers(fc):
    return [m for m in fc.modifiers if m.type == 'STEPPED' and m.name == MUTE_NAME]


def muted_times(fc):
    """Times of the keys the kit's mute modifiers hold (key times inside a [start, end) range)."""
    spans = [(m.frame_start, m.frame_end) for m in mute_modifiers(fc)]
    return sorted(kp.co.x for kp in fc.keyframe_points
                  if any(a - EPS <= kp.co.x <= b + EPS for a, b in spans))


def set_muted(fc, times):
    """Rebuild the mute modifiers: each run of consecutive muted keys holds its first key's value until the next
    unmuted key (to the end after the last key)."""
    for m in mute_modifiers(fc):
        fc.modifiers.remove(m)
    keys = sorted(kp.co.x for kp in fc.keyframe_points)
    muted = [any(abs(x - t) <= EPS for t in times) for x in keys]
    i = 0
    while i < len(keys):
        if not muted[i]:
            i += 1
            continue
        j = i
        while j + 1 < len(keys) and muted[j + 1]:
            j += 1
        start = keys[i]
        end = keys[j + 1] - _END_GAP if j + 1 < len(keys) else _FAR
        m = fc.modifiers.new('STEPPED')
        m.name = MUTE_NAME
        m.frame_step = max(1.0, end - start + 1.0)
        m.frame_offset = start
        m.use_restricted_range = True
        m.frame_end = end            # end before start: Blender clamps start to end otherwise
        m.frame_start = start
        m.blend_in = m.blend_out = 0.0
        m.show_expanded = False
        i = j + 1
    fc.update()


def mute_selected(context, mute=True):
    """Maya Keys > Mute / Unmute Key on the selected keys. Count of keys changed."""
    n = 0
    for fc, pts in selected_keys(context):
        times = muted_times(fc)
        sel = [kp.co.x for kp in pts]
        if mute:
            new = sorted(set(times) | set(sel))
        else:
            new = [t for t in times if not any(abs(t - s) <= EPS for s in sel)]
        if new != times:
            n += len(sel)
            set_muted(fc, new)
    return n


# --- Keys > Remove Key ----------------------------------------------------------------------------------------
# Maya's Remove Key items act on the curves that hold selected keys. Unsnapped / Before / After Current Frame use
# the editor's shown curves when no key is selected; Outside Selected Range and Ripple Delete need selected keys, whose
# earliest and latest times are the range (on every curve with a selected key).

RIPPLE_GAP = 0.02     # the key from the range's end lands just after the start (Blender merges keys closer than
                      # 0.01 frame), so the curve jumps there like Maya's


def _key_at(fc, t):
    return next((kp for kp in fc.keyframe_points if abs(kp.co.x - t) < EPS), None)


def _ensure_key(fc, t):
    """A key at time ``t`` on ``fc`` holding the curve's value there (the existing one if any)."""
    if _key_at(fc, t) is None:
        fc.keyframe_points.insert(t, fc.evaluate(t))


def _remove_at(fc, times):
    """Remove the keys of ``fc`` at ``times`` (looked up again after each removal: removing a key moves the others)."""
    for t in times:
        kp = _key_at(fc, t)
        if kp is not None:
            fc.keyframe_points.remove(kp)
    if times:
        fc.update()


def selected_range(context):
    """(first, last) time of the selected keys in the editor, or None."""
    times = [kp.co.x for _fc, pts in selected_keys(context) for kp in pts]
    return (min(times), max(times)) if times else None


def remove_keys(context, mode):
    """Maya Keys > Remove Key items. Count of removed keys, or None when the mode needs selected keys and has none. The
    other channels keep their values (``time_hold.values_kept``)."""
    picked = [fc for fc, _pts in selected_keys(context)]
    a = b = None
    if mode in {"OUTSIDE", "RIPPLE"}:
        rng = selected_range(context)
        if rng is None:
            return None
        a, b = rng
    curves = picked or (editor_curves(context) if mode in {"UNSNAPPED", "BEFORE", "AFTER"} else [])
    frame = context.scene.frame_current + context.scene.frame_subframe
    n = 0
    with time_hold.values_kept(context, time_hold.owners_of(curves)) as touch:
        for fc in key_nodes.editable(curves, 'KEYS'):
            if mode == "UNSNAPPED":
                gone = [kp for kp in fc.keyframe_points if abs(kp.co.x - round(kp.co.x)) > EPS]
            elif mode == "BEFORE":
                gone = [kp for kp in fc.keyframe_points if kp.co.x < frame - EPS]
            elif mode == "AFTER":
                gone = [kp for kp in fc.keyframe_points if kp.co.x > frame + EPS]
            elif mode == "OUTSIDE":
                _ensure_key(fc, a)
                _ensure_key(fc, b)
                gone = [kp for kp in fc.keyframe_points if kp.co.x < a - EPS or kp.co.x > b + EPS]
            else:                                   # RIPPLE
                if b - a < EPS:
                    continue
                _ensure_key(fc, a)
                _ensure_key(fc, b)
                gone = [kp for kp in fc.keyframe_points if a + EPS < kp.co.x < b - EPS]
            if gone or mode == "RIPPLE":        # Ripple moves keys also where it removes none
                touch(fc)
            n += len(gone)
            _remove_at(fc, [kp.co.x for kp in gone])
            if mode == "RIPPLE":
                later = sorted((kp for kp in fc.keyframe_points if kp.co.x >= b - EPS), key=lambda kp: kp.co.x)
                for kp in later:
                    time_keys._move(kp, a - b + (RIPPLE_GAP if abs(kp.co.x - b) < EPS else 0.0))
                fc.update()
            key_scope.drop_empty(fc)
    return n


# --- Curves > Clamp / Offset Curves --------------------------------------------------------------------------

def _curve_keys(context, time_range='SELECTED', start=0.0, end=0.0):
    """(F-curve, keys) to act on, like Maya: the selected keys, else every key of the shown curves; a Playback or
    Custom range keeps only those of them inside it."""
    work = selected_keys(context) or [(fc, list(fc.keyframe_points)) for fc in editor_curves(context)]
    work = [(fc, pts) for fc, pts in work if key_nodes.may_edit(fc, 'KEYS')]
    if time_range == 'SELECTED':
        return work
    if time_range == 'TIME_SLIDER':
        sc = context.scene
        start, end = ((sc.frame_preview_start, sc.frame_preview_end) if sc.use_preview_range
                      else (sc.frame_start, sc.frame_end))
    out = []
    for fc, pts in work:
        pts = [kp for kp in pts if start - EPS <= kp.co.x <= end + EPS]
        if pts:
            out.append((fc, pts))
    return out


def clamp_keys(context, limit, side, time_range='SELECTED', start=0.0, end=0.0):
    """Maya Curves > Clamp Curves: key values past ``limit`` ('ABOVE' = greater, 'BELOW' = smaller) become the limit;
    the tangents keep their shape. Count of changed keys."""
    n = 0
    for fc, pts in _curve_keys(context, time_range, start, end):
        hit = False
        for kp in pts:
            v = kp.co.y
            if (side == 'ABOVE' and v > limit) or (side == 'BELOW' and v < limit):
                dy = limit - v
                kp.co.y = limit
                kp.handle_left.y += dy
                kp.handle_right.y += dy
                hit = True
                n += 1
        if hit:
            fc.update()
    return n


def offset_keys(context, frames, mode, time_range='SELECTED', start=0.0, end=0.0):
    """Maya Curves > Offset Curves: move the keys in time by ``frames`` ('RELATIVE'), or so the first of them lands
    on frame ``frames`` ('START'). Count of moved keys."""
    work = _curve_keys(context, time_range, start, end)
    times = [kp.co.x for _fc, pts in work for kp in pts]
    if not times:
        return 0
    dx = frames if mode == 'RELATIVE' else frames - min(times)
    if abs(dx) < EPS:
        return 0
    n = 0
    for fc, pts in work:
        for kp in sorted(pts, key=lambda kp: kp.co.x, reverse=dx > 0):
            time_keys._move(kp, dx)
            n += 1
        fc.update()
    return n
