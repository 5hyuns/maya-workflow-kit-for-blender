# SPDX-License-Identifier: GPL-3.0-or-later
"""Key edits on the keys a Graph Editor / Dope Sheet shows: the selected keys (``selected_keys``, ``editor_curves``),
Cut / Copy / Paste / Delete / Scale / Snap Keys on them (``*_selected``, ``paste_editor``), Add / Remove Inbetween
(``inbetween``), Mute / Unmute Key (``mute_selected``), Remove Key by time (``remove_keys``) and Clamp / Offset
Curves (``clamp_keys``, ``offset_keys``). The operators that run them are in graph_key_menu, which re-exports them.
"""

import itertools
from contextlib import contextmanager

import bpy

from .. import i18n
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


NO_KEYS = "No keys selected"


def nothing_picked(context):
    """True in a key editor with no key and no tangent handle selected, on a locked curve or in a folded row neither: a
    command on the selected keys does nothing there. False where Blender's own command can have something to do that
    the kit does not look at: Grease Pencil and mask frames, the Graph Editor's Drivers mode."""
    space = _space(context)
    if space is None or frames_only(context) or getattr(space, "mode", "") == 'DRIVERS':
        return False
    graph = space.type == 'GRAPH_EDITOR'
    if has_selected_keys(context) or not graph and _frames_picked():
        return False
    return not any(key_scope._flags(fc).any() for fc in _all_shown(context, space, graph))


def _all_shown(context, space, graph):
    """Every F-curve the key editor stands for, locked ones too. A Dope Sheet's folded rows are not among the visible
    curves, but Blender's commands reach them: the curves of the picked nodes, or of the scene."""
    from ..ui import graph_driven
    yield from editor_curves(context)
    yield from getattr(context, "visible_fcurves", None) or ()
    if graph:
        try:
            yield from [fc for fc, _chan in graph_driven.driven_curves(context, space)]
        except (AttributeError, ReferenceError, TypeError):     # as ``graph_driven.editable``
            pass
        return
    owners = None
    if getattr(getattr(space, "dopesheet", None), "show_only_selected", False):
        owners = {node.id_data for node in key_nodes.nodes(context)} | {context.scene, context.scene.world} - {None}
    for name, fc in key_scope._scene_curves(context, owners):
        if name[1] != key_scope.DRIVEN:
            yield fc


def say_nothing_picked(op, context):
    """The one place that says ``NO_KEYS``: True when nothing is picked. The operator then returns CANCELLED, for the
    Help Line shows no report of one that passes the event on, and Blender's own command would find nothing either."""
    if not nothing_picked(context):
        return False
    op.report({'WARNING'}, NO_KEYS)
    return True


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
# outside the editor), "kit" (the Time Slider, the Key menu: the kit's clipboard) or None (Blender's buffer alone, e.g.
# Grease Pencil frames). Every paste gives the last copy. "frames": Grease Pencil frames were copied along
_clip = {"from": None, "frames": False}


def _picked_curves(context):
    """[(F-curve, selected keys)] of the editor's animation curves. A Dope Sheet's own copy takes the selected keys of
    folded rows too, so there the selected nodes' curves are looked through as well."""
    curves = {fc.as_pointer(): fc for fc in editor_curves(context)}
    if _space(context).type == 'DOPESHEET_EDITOR':
        for ref in key_scope.scope_curves(context, key_scope.KeyScope()):
            curves.setdefault(ref.fc.as_pointer(), ref.fc)
    picked = [(fc, [kp for kp in fc.keyframe_points if kp.select_control_point]) for fc in curves.values()]
    return [(fc, pts) for fc, pts in picked if pts]


def frames_only(context):
    """True in a Dope Sheet's Grease Pencil and Mask modes: they show frames and no curves, and Copy, Cut and Paste
    are Blender's own there."""
    space = _space(context)
    return space is not None and space.type == 'DOPESHEET_EDITOR' and space.mode in {'GPENCIL', 'MASK'}


def _frames_picked():
    """True when Grease Pencil or annotation frames are selected."""
    return any(frame.select for name in ("grease_pencils", "annotations") for data in getattr(bpy.data, name, ())
               for layer in data.layers for frame in layer.frames)


def _own_command(name, **options):
    """Run the Dope Sheet's own Copy / Paste / Delete; 1 when it did something."""
    try:
        return int('FINISHED' in getattr(bpy.ops.action, name)(**options))
    except RuntimeError:
        return 0


def copy_selected(context):
    """Copy Keys from a key editor: the selected keys to the editor's own key buffer and to the kit's clipboard; in
    the Graph Editor the selected driven keys go to theirs (``graph_driven_keys``) along. Count of keys."""
    space = _space(context)
    if space is None:
        return 0
    from . import graph_driven_keys
    if frames_only(context):
        graph_driven_keys.clear_clip()
        note_own_copy()
        return _own_command("copy")
    graph = space.type == 'GRAPH_EDITOR'
    picked = _picked_curves(context)
    if not picked and not graph and _frames_picked():       # frames alone
        graph_driven_keys.clear_clip()
        _clip.update({"from": None, "frames": True})
        return _own_command("copy")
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
    _clip.update({"from": "editor", "frames": not graph and _frames_picked()})
    return n + sum(len(pts) for _fc, pts in picked)


def cut_selected(context):
    """Copy, then delete the selected keys. Grease Pencil and mask frames stay where they are: Blender pastes none into
    a layer that has no frame left, the drawings would be lost."""
    n = copy_selected(context)
    if n and editor_clipboard():
        delete_selected(context)
        key_scope.note_keys(context)
    return n


def note_own_copy():
    _clip.update({"from": None, "frames": False})


def note_kit_copy():
    _clip.update({"from": "kit", "frames": False})


def editor_clipboard():
    return _clip["from"] == "editor"


def any_copy():
    """True when the kit knows what was copied last."""
    return kit_clipboard() or editor_clipboard() or _clip["frames"]


def kit_clipboard():
    """The last copy was made outside the key editors (Time Slider, Key menu): a key editor pastes it too."""
    return _clip["from"] == "kit" and bool(key_scope._CLIPBOARD["nodes"])


def paste_plan(context):
    """([(node, index of the copied node it takes, the curves alone it may change or None)], [(F-curve, key records,
    turn of their values)], the curves on which the user selected keys) for the paste of a key editor
    (``key_scope.paste_scope``), like Maya. The nodes are ``key_scope.editor_targets``', which takes
    which copied node ``key_scope.node_pairs``'. The curves:

    A. A copied channel goes onto the same channel, which is made where it has no keys.
    B. The user selected keys since the copy (``key_scope.chosen_curves``): the keys go onto those curves alone,
       whichever nodes are picked, and each of them gets some (``_onto_chosen``)."""
    view = _view(context)
    targets, home = key_scope.editor_targets(context, view)
    if kit_clipboard():
        return [(node, k, None) for node, k in key_scope.node_pairs(context, targets)], [], set()
    if not targets and not home:
        return [], [], set()
    pairs, mine = _pairs(context, targets, view), _curves_of(targets)
    others = _other_keys([fc for fc in view.shown if home or fc.as_pointer() in mine], home)
    # a Dope Sheet's folded rows are not among the shown curves
    there = {fc.as_pointer(): fc for fc in view.shown}
    there.update((r.fc.as_pointer(), r.fc) for r in key_scope.scope_curves(context, key_scope.KeyScope(), targets))
    chosen, known = key_scope.chosen_curves(context, there.values())
    if not known:
        chosen &= _copied_channels(pairs) | {fc.as_pointer() for fc, _recs, _turn in others}
    if chosen:
        return (*_onto_chosen(context, view, targets, [fc for p, fc in there.items() if p in chosen]), chosen)
    return [(node, k, None) for node, k in pairs], others, chosen


def _onto_chosen(context, view, targets, curves):
    """(pairs, others) of ``paste_plan`` for the ``curves`` alone on which the user selected keys. Each takes, the
    first there is, like Maya:

    1. The copied curve of its own node and channel.
    2. The copied curve of the same channel of another node: the one its node takes (``key_scope.node_pairs``), else
       the first.
    3. The copied curves in the order of the editor's list, one after another over the curves that come to this rule
       and from the first again; the number the Channel Box shows stays."""
    from ..ui import cb_nodes
    nodes = [{(part, rel.lstrip("."), axis): recs for (part, rel, axis), recs in node.items()}
             for node in key_scope._CLIPBOARD["nodes"]]
    copied = [(rel, recs) for node in nodes for (_part, rel, _axis), recs in node.items()]
    copied += [(path, recs) for (_action, path, _i), recs in key_scope._CLIPBOARD["others"].items()]
    queue = itertools.cycle(copied)

    def next_copied(path, fc):
        rel, recs = next(queue)
        return key_scope.onto_another(recs, rel, path, fc)

    refs = key_scope.curve_refs(context, curves)
    on = {ref.node.as_pointer(): ref.node for ref in refs.values()}
    # among the targets each keeps the copied node it takes there
    on = targets if set(on) <= {node.as_pointer() for node in targets} else list(on.values())
    takes = {node.as_pointer(): k for node, k in _pairs(context, on, view)}
    named = {fc.as_pointer(): recs for fc, recs, _turn in _other_keys(curves)}
    groups, others = {}, []
    for fc in curves:
        ref = refs.get(fc.as_pointer())
        if ref is None:
            others.append((fc, named.get(fc.as_pointer()) or next_copied(fc.data_path, fc), cb_nodes.SAME))
            continue
        node, (group, part, rel, axes, turn) = ref.node, key_scope.curve_channels(ref)
        order = sorted(range(len(nodes)), key=lambda k: k != takes.get(node.as_pointer()))
        k = next((k for k in order if any((part, rel.lstrip("."), axis) in nodes[k] for axis in axes)), None)
        keys = {axis: (part, rel.lstrip("."), axis) for axis in axes}
        if group is None:
            if part != "node" or not key_scope._locked(node, rel, axes[0]):
                others.append((fc, next_copied(rel, fc) if k is None else nodes[k][keys[axes[0]]], turn))
            continue
        _node, items, came, only = groups.setdefault((node.as_pointer(), group.rel), (node, {}, set(), set()))
        only.add(fc.as_pointer())
        for axis, key in keys.items():
            if (part, rel, axis) not in items and (k is None or key in nodes[k]):
                items[(part, rel, axis)] = next_copied(rel, fc) if k is None else nodes[k][key]
                came.add(k)
    # all three channels from one copied node: its curves as they are (``key_scope.clip_onto``)
    return [(node, came.pop() if len(items) == 3 and len(came) == 1 and None not in came else items, only)
            for node, items, came, only in groups.values()], others


def _pairs(context, targets, view):
    return key_scope.node_pairs(context, targets, view) if key_scope._CLIPBOARD["nodes"] else []


def _copied_channels(pairs):
    """The pointers of the curves the copied channels of ``pairs`` have on their nodes."""
    return {fc.as_pointer() for node, k in pairs for fc in key_scope.copied_curves(node, k, 'CHANNEL')
            if fc is not None}


def _buffer_does(context, pairs, others):
    """True when Blender's own key buffer pastes the same as ``paste_plan``'s ``pairs`` and ``others``, only faster:
    all the keys go back onto the curves they came from and the editor shows no other node's. (It pastes a single
    copied curve into every one shown, and the first of several into a single one.)"""
    came, shown = key_scope._CLIPBOARD["from"], {fc.as_pointer() for fc in editor_curves(context)}
    if (not editor_clipboard() or len(pairs) != len(came) or len(others) != len(key_scope._CLIPBOARD["others"])
            or any(only is not None or tuple(came[k][:3]) != key_scope._name(node) for node, k, only in pairs)):
        return False
    curves = [fc for node, k, _only in pairs for fc in key_scope.copied_curves(node, k, 'CHANNEL')]
    if None in curves:
        return False
    back = {fc.as_pointer() for fc in curves} | {fc.as_pointer() for fc, _recs, _turn in others}
    return (back <= shown and shown <= back | _curves_of([node for node, _k, _only in pairs])
            and (len(shown) == 1) == (len(back) == 1))


def _view(context):
    """The ``key_scope.EditorView`` of the key editor."""
    space = _space(context)
    dopesheet = getattr(space, "dopesheet", None)
    return key_scope.EditorView(editor_curves(context), space.type == 'DOPESHEET_EDITOR',
                                not getattr(dopesheet, "show_only_selected", True))


def _curves_of(nodes):
    """The pointers of all the curves of ``nodes``: their own, their object data's, shape keys' and materials'."""
    from .. import compat
    out = {fc.as_pointer() for node in nodes for part in ("node", "data", "shape")
           for fc in key_scope.part_curves(node, part)}
    for node in nodes:
        for slot in getattr(node, "material_slots", ()):
            mat = slot.material
            for owner in (mat, getattr(mat, "node_tree", None)):
                if owner is not None:
                    out |= {fc.as_pointer() for fc in compat.id_fcurves(owner)}
    return out


def _other_keys(curves, own=False):
    """[(one of ``curves``, copied key records, turn of their values)] of the copied curves no node of the animation
    clipboard has (a material's): each goes onto its own curve, else, without ``own``, onto one of the same name."""
    others = key_scope._CLIPBOARD["others"]
    named = {} if own else {(path, i): recs for (_action, path, i), recs in reversed(list(others.items()))}
    out = []
    for fc in curves if others else ():
        path, index = fc.data_path, fc.array_index
        recs = others.get((fc.id_data.name, path, index), named.get((path, index)))
        if recs is not None:
            out.append((fc, recs, (1.0, 0.0)))
    return out


NOT_PICKED = i18n.mark("No objects selected to paste keys")
FRAMES_STAY = i18n.mark("Cut copied the frames and left them in place")


def nothing_pasted(context):
    """What a key editor says after a paste that pasted nothing."""
    if in_key_editor(context):
        view = _view(context)
        if (view.dope or not view.all_nodes) and not key_scope._really_picked(context, key_nodes.nodes(context)):
            return NOT_PICKED
    return "Nothing keyable selected"


def paste_editor(context, time_range="Current", time_offset=0.0, value_offset=0.0, copies=1, method="Merge"):
    """Paste Keys into a key editor from its buffer: Current = at the current time, Clipboard = at the copied
    times; Merge mixes, Replace replaces the pasted range, Insert pushes later keys right by the pasted length.
    Time / value offsets move the pasted keys; Copies repeats them end to end. A newer copy made outside the key
    editors is what gets pasted, onto the picked nodes. What goes where: ``paste_plan``."""
    space = _space(context)
    if space is None:
        return 0
    time_range = "Clipboard" if time_range == "Clipboard" else "Current"        # Start, Start/End: the current time too
    own = {"offset": 'NONE' if time_range == "Clipboard" else 'START',
           "merge": 'OVER_RANGE' if method == "Replace" else 'MIX'}
    if frames_only(context):
        return _own_command("paste", **own)
    plain = not time_offset and not value_offset and copies <= 1 and method != "Insert"    # Blender's paste has none

    def paste(own_keys=True, driven=False):
        # where they go is read from the selected keys, before the paste clears them
        pairs, others, chosen = paste_plan(context) if own_keys else ([], [], set())
        targets = graph_driven_keys.paste_targets(context) if driven else []
        n = 0
        with key_scope.new_keys_selected():
            if driven:
                n += graph_driven_keys.paste(context, time_range, time_offset, value_offset, copies, method, targets)
            if not own_keys:
                pass
            elif plain and _buffer_does(context, pairs, others):
                with _all_marked(context):
                    n += paste_editor_native(context, time_range, method)
            else:
                n += key_scope.paste_scope(context, time_range=time_range, time_offset=time_offset, pairs=pairs,
                                           others=others, value_offset=value_offset, copies=copies, method=method,
                                           edit='CHANNEL')
            if own_keys and _clip["frames"]:
                n += _paste_frames(context, own)
        if n and editor_clipboard():
            key_scope.note_keys(context, chosen)
        return n

    from . import graph_driven_keys
    if kit_clipboard():
        return paste()
    if _clip["from"] is None and space.type == 'DOPESHEET_EDITOR' and _clip["frames"]:
        return _paste_frames(context, own)
    if not editor_clipboard():
        return paste_editor_native(context, time_range, method)
    if space.type == 'GRAPH_EDITOR' and graph_driven_keys.has_clip():   # driven keys copied: the kit's clipboard
        return paste(graph_driven_keys.clip_native(), driven=True)      # (time keys along)
    return paste()


@contextmanager
def _all_marked(context):
    """Every curve of the editor selected in the channel list, for Blender's paste, which leaves out the others; after
    it the ones that were."""
    marks = {fc.as_pointer(): fc.select for fc in editor_curves(context)}
    for fc in editor_curves(context):
        fc.select = True
    try:
        yield
    finally:
        for fc in editor_curves(context):
            fc.select = marks.get(fc.as_pointer(), fc.select)


def _paste_frames(context, options):
    """The Grease Pencil frames copied along with the keys: Blender's own paste, with every curve locked (with keys
    to paste it can leave the frames out)."""
    open_curves = [fc for fc in editor_curves(context) if not fc.lock]
    for fc in open_curves:
        fc.lock = True
    try:
        return _own_command("paste", **options)
    finally:
        for fc in open_curves:
            fc.lock = False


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


def paste_editor_native(context, time_range="Current", method="Merge", flipped=False):
    """Paste Keys from the editor's own key buffer (Merge or Replace, one copy, no offsets: the other options are
    ``key_scope.paste_scope``'s); ``flipped`` = the mirrored pose (left and right swapped). The channels not pasted
    into keep their values (``time_hold.values_kept``). Returns the number of pasted keys."""
    paste = bpy.ops.graph.paste if _space(context).type == 'GRAPH_EDITOR' else bpy.ops.action.paste
    n = 0
    with time_hold.values_kept(context, time_hold.owners_of(editor_curves(context))) as touch:
        try:
            with key_nodes.locks_held('CHANNEL', context) as held:
                if held and not _own_target(context):
                    return 0
                paste(offset='NONE' if time_range == "Clipboard" else 'START',
                      merge='OVER_RANGE' if method == "Replace" else 'MIX', flipped=flipped)
        except RuntimeError:
            return 0
        for fc in editor_curves(context):
            pasted = 0 if fc in held else sum(kp.select_control_point for kp in fc.keyframe_points)
            if pasted:                                  # Blender selects the pasted keys
                touch(fc)
                fc.update()
                n += pasted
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
        kp = fc.keyframe_points.insert(t, fc.evaluate(t))
        kp.select_control_point = kp.select_left_handle = kp.select_right_handle = False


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
