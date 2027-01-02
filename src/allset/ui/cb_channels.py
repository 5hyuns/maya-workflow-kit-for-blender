# SPDX-License-Identifier: GPL-3.0-or-later
"""Channel Box Channels menu commands Maya has and the first set lacked.

Maya Channel Box Channels menu: Breakdown All / Mute All /
Unmute All act on every shown channel; Cut / Copy / Delete Selected take the whole curves of the selected channels
(``cmds.cutKey`` / ``cmds.copyKey`` over all time and every float range); Paste Selected = ``cmds.pasteKey(connect=True,
time=current)``; Freeze = ``cmds.makeIdentity(apply=True)``; Select Connection selects the node feeding
the channel. Paste, for example: a copied curve 1:0 10:5 20:2 pasted at 15 onto a curve
1:1 12:3 30:4 gives 15:3.2896 24:8.2896 34:5.2896 and moves the key at 30 to 49 — keys start at the paste time, values
are offset so the first one meets the target curve's value there (connect), later keys move right by the pasted length
(insert); a channel without a curve gets the copied values as they are.

Sync Selection in Graph Editor / Sync Timeline Display are Maya settings (off by default) = add-on prefs
``cb_sync_graph`` / ``cb_sync_timeline``: with Sync Graph Editor on, the selected channels' F-curves become the
selected curves and S keys only the selected channels (Channels menu);
with Sync Timeline Display on, the Time Slider shows only the selected channels' keys.
"""

import bpy
from bpy.props import BoolProperty, EnumProperty

from .. import results
from .. import compat
from .. import i18n


def _cb():
    from . import channel_box
    return channel_box


def _prefs():
    from .. import preferences
    try:
        return preferences.get()
    except (KeyError, AttributeError):
        return None


def sync_graph_on():
    p = _prefs()
    return bool(p is not None and getattr(p, "cb_sync_graph", False))


def sync_timeline_on():
    p = _prefs()
    return bool(p is not None and getattr(p, "cb_sync_timeline", False))


def after_selection(context):
    """Sync Selection in Graph Editor: the selected channels' curves are the selected F-curves."""
    if not sync_graph_on():
        return
    cb = _cb()
    keys = cb.selected_channels(context)
    for ob in cb.targets(context):
        wanted = {fc.as_pointer() for k in keys if cb.has_channel(ob, k) for fc in cb.channel_fcurves(ob, k)}
        owners = {ob.id_data.as_pointer(): ob.id_data}
        data = getattr(ob, "data", None)
        if data is not None and not cb.is_bone(ob):
            owners[data.as_pointer()] = data
            bs = cb.blend_shape_key(ob)
            if bs is not None:
                owners[bs.as_pointer()] = bs
        for owner in owners.values():
            for fc in compat.id_fcurves(owner):
                want = fc.as_pointer() in wanted
                if fc.select != want:       # each write notifies the editors: only the curves that change
                    fc.select = want


def synced_keys(context, node):
    """Channels S keys on ``node`` with Sync Graph Editor on (None: every keyable channel, the default like Maya)."""
    if not sync_graph_on():
        return None
    cb = _cb()
    keys = [k for k in cb.selected_channels(context) if cb.has_channel(node, k)]
    return keys or None


def timeline_curves(context, node):
    """F-curves the Time Slider shows for ``node`` with Sync Timeline Display on (None: all of them)."""
    if not sync_timeline_on():
        return None
    cb = _cb()
    keys = cb.selected_channels(context)
    if not keys:
        return None
    return [fc for k in keys if cb.has_channel(node, k) for fc in cb.channel_fcurves(node, k)]


# --- Cut / Copy / Paste Selected -----------------------------------------------------------------------------

# One animation clipboard (``key_scope._CLIPBOARD``, like Maya): Copy / Cut Selected fill it, Paste Selected reads
# it, and the Key menu, the Time Slider, the key editors and the script command cutKey use the same one.

def _channel_curves(context):
    """[(node, [F-curves of its selected channels])] of every node the Channel Box shows (one curve once; a deformer
    node's attribute on several objects is one curve, ``node_curves.one_per_node``)."""
    from ..operators import node_curves
    cb = _cb()
    sel = cb.selected_channels(context)
    out, seen = [], set()
    for ob in cb.key_targets(context) if cb.lead(context) is not None else ():
        curves = []
        for key in sel:
            if not cb.has_channel(ob, key):
                continue
            for fc in cb.channel_fcurves(ob, key):
                if fc.as_pointer() not in seen and len(fc.keyframe_points):
                    seen.update(c.as_pointer() for c in node_curves.copies(fc))
                    curves.append(fc)
        if curves:
            out.append((ob, curves))
    return out


def _picked_channels(context, per_node):
    """{node pointer: the selected channels} of ``_channel_curves``' nodes (``key_scope.copy_picked``)."""
    sel = _cb().selected_channels(context)
    return {ob.as_pointer(): sel for ob, _c in per_node}


def copy_selected(context):
    """The selected channels' whole curves onto the animation clipboard (Maya copyKey on them). Count of curves."""
    from ..operators import key_scope
    per_node = _channel_curves(context)
    picked = [(fc, list(fc.keyframe_points)) for _ob, curves in per_node for fc in curves]
    if picked:
        key_scope.copy_picked(context, picked, on=[ob for ob, _c in per_node],
                              channels=_picked_channels(context, per_node))
    return len(picked)


def cut_selected(context, clipboard=True):
    """Cut Selected (``clipboard``) / Delete Selected: the selected channels' keys go with the cutKey owner
    (``key_scope.cut_channels``: a locked channel keeps its keys, the other channels their values). Count of
    curves cut."""
    from ..operators import key_scope, node_curves
    per_node = _channel_curves(context)
    n = len(key_scope.cut_channels(context, per_node, clipboard=clipboard,
                                   channels=_picked_channels(context, per_node)))
    node_curves.sync([ob for ob, _c in per_node])       # the node attribute's other copies follow
    return n


def _ensure_curve(ob, key, frame):
    """The channel's F-curve, made (with one key) when missing; (curve, made)."""
    cb = _cb()
    fc = cb.fcurve(ob, key)
    if fc is not None:
        return fc, False
    if not cb.keyframe(ob, key):
        return None, False
    return cb.fcurve(ob, key), True


def paste_onto(target, records, frame):
    """Maya pasteKey -connect true -option insert at ``frame`` (see module doc) onto ``target``
    (``key_scope.PasteTarget``); ``records`` = the animation clipboard's keys of one curve. Returns the pasted count."""
    from ..operators import key_scope
    records = key_scope.turned_records(records, target.turn)
    if not records:
        return 0
    x0, y0 = records[0][0], records[0][1]
    span = records[-1][0] - x0
    dy = 0.0 if target.made else target.value(frame) - y0
    target.change(key_scope.KeyEdit(lambda x: target.made, lambda x: span if x >= frame - 1e-4 else 0.0,
                                    [(rec[0] - x0 + frame, rec[1] + dy, rec) for rec in records],
                                    together=True))
    return len(records)


def _clip_for_rows(ob, clip, rows):
    """{row: clipboard curve ``(part, relative path, axis)`` pasted onto it} for the picked Channel Box ``rows`` of
    ``ob``, like Maya: a row takes the copied channel of its name; the rows without one take the copied channels in
    Channel Box order, one after the other, and after the last the next such row is left out and they start again."""
    from .cb_nodes import VISIBILITY_PATH
    cb = _cb()
    main = [(c[2], max(c[3], 0)) for c in cb.MAIN]
    names = {(VISIBILITY_PATH if rel.lstrip(".") == compat.BONE_HIDE else rel.lstrip("."), axis): (part, rel, axis)
             for part, rel, axis in clip}
    queue = sorted(names, key=lambda n: main.index(n) if n in main else len(main))
    order = [c[0] for c in cb.MAIN]
    out, turn = {}, 0
    for row in sorted(rows, key=lambda k: order.index(k) if k in order else len(order)):
        path, index, _kind = cb.channel_path(row)
        name = (path, max(index, 0))
        if name in names:
            out[row] = names[name]
            continue
        if turn < len(queue):
            out[row] = names[queue[turn]]
        turn = (turn + 1) % (len(queue) + 1)
    return out


def paste_selected(context, frame=None):
    """Paste the animation clipboard at the current time onto the selected channels (none selected: nothing, like
    Maya): one copied node goes onto every selected node, several in order; within a node ``_clip_for_rows``. A locked
    channel takes none. The channels not pasted into keep their values."""
    from ..operators import key_nodes, key_scope, node_curves, time_hold
    from . import cb_channel_groups
    cb = _cb()
    copied = key_scope.clipboard_nodes()
    sel = cb.selected_channels(context)
    if not copied or not sel:
        return 0
    frame = context.scene.frame_current if frame is None else frame
    n = 0
    targets = list(cb.key_targets(context, make=True))
    with key_scope.selection_kept(targets), time_hold.values_kept(context, key_scope.ids_of(targets)) as touch:
        for ob, k in key_scope.node_pairs(context, targets):
            rows = [key for key in sel if cb.has_channel(ob, key)]
            pairs = _clip_for_rows(ob, copied[k], rows)
            with key_scope.paste_curves(ob, 'PICKED', touch) as curve:
                for key, name in pairs.items():
                    if not cb.is_keyable(ob, key) or cb.is_locked(ob, key):
                        continue
                    path, axis = cb.MAIN_BY_KEY[key][2:4] if key in key_scope.GROUP_KEYS else ("", 0)
                    adds = bool(path) and key_scope.target_adds(ob, path, 'PICKED')
                    if path and cb_channel_groups.of_channels(ob, path, adds) is not None:
                        target, fc = curve("node", ("." if cb.is_bone(ob) else "") + path, axis, frame), None
                    else:
                        fc, made = _ensure_curve(ob, key, frame)
                        target = None
                        if fc is not None and key_nodes.may_edit(fc, 'KEYS'):
                            touch(fc)
                            # the clipboard holds the channel's values, a joint's curve may hold them turned
                            target = key_scope.curve_target(
                                fc, key_scope.clip_curve(ob, "node", fc.data_path, axis, adds)[1], made)
                    if target is not None:
                        # onto a row of another kind the number shown stays
                        records = key_scope.onto_another(copied[k][name], name[1], path or cb.channel_path(key)[0], fc)
                        n += paste_onto(target, records, frame)
            node_curves.sync([ob])          # a deformer node's attribute: its copies on the node's other objects follow
    return n


# --- Select Connection ---------------------------------------------------------------------------------------

def connection(ob, key):
    """What feeds a channel: ("DRIVER", [objects]) / ("CONSTRAINT", [objects]) / ("CURVE", fcurve) / None."""
    cb = _cb()
    dr = cb.driver(ob, key)
    if dr is not None:
        obs = [t.id for v in dr.driver.variables for t in v.targets if isinstance(t.id, bpy.types.Object)]
        return ("DRIVER", obs)
    if key in cb.constrained_keys(ob):
        obs = [getattr(c, "target", None) for c in cb.constraints(ob)]
        return ("CONSTRAINT", [o for o in obs if o is not None])
    fc = cb.fcurve(ob, key)
    if fc is not None:
        return ("CURVE", fc)
    return None


# --- Add to / Remove From Selected Layers: real (operators/anim_layers.ALLSET_OT_anim_layer_attrs) ---
LAYER_PATH = "Channel Box/Channels/"
LAYER_ITEMS = ("Add to Selected Layers", "Remove From Selected Layers")
NOTICES = {}


# --- operators -----------------------------------------------------------------------------------------------

class _AllChannels:
    """Breakdown All / Mute All / Unmute All: every channel the Channel Box shows (Maya selectedOnly = false)."""
    bl_options = {'REGISTER', 'UNDO'}
    sets_keys = False

    @classmethod
    def poll(cls, context):
        return _cb().lead(context) is not None

    def execute(self, context):
        cb = _cb()
        n = 0
        from ..operators import key_scope
        targets = list(cb.key_targets(context, make=self.sets_keys))
        with key_scope.selection_kept(targets):
            for ob in targets:
                for key in cb.drawn_keys(ob):
                    n += bool(self.act(cb, ob, key))
        results.result(self, f"{self.bl_label}: {n} channel(s)")
        return {'FINISHED'}


class ALLSET_OT_cb_breakdown_all(_AllChannels, bpy.types.Operator):
    """Set a breakdown key on every channel shown (Maya Channels > Breakdown All)"""
    bl_idname = "allset.cb_breakdown_all"
    bl_label = "Breakdown All"
    sets_keys = True

    def act(self, cb, ob, key):
        # like Maya, every row shown: a nonkeyable one shown grey too (Key All Keyable takes the keyable ones only)
        return cb.takes_row_key(ob, key) and cb.keyframe(ob, key, 'BREAKDOWN')


class ALLSET_OT_cb_mute_all(_AllChannels, bpy.types.Operator):
    """Mute or unmute the animation of every channel shown (Maya Channels > Mute All / Unmute All)"""
    bl_idname = "allset.cb_mute_all"
    bl_label = "Mute All"

    mute: BoolProperty(name="Mute", default=True, options={'SKIP_SAVE'})

    def act(self, cb, ob, key):
        curves = cb.channel_fcurves(ob, key)
        for fc in curves:
            fc.mute = self.mute
        return bool(curves)


class ALLSET_OT_cb_clipboard(bpy.types.Operator):
    """Cut, copy or paste the animation curves of the selected channels (Maya Channels > Cut / Copy / Paste
    Selected; Paste puts the curve's first key at the current time and joins it to the curve there)"""
    bl_idname = "allset.cb_clipboard"
    bl_label = "Channel Clipboard"
    bl_options = {'REGISTER', 'UNDO'}

    action: EnumProperty(items=(("CUT", "Cut Selected", ""), ("COPY", "Copy Selected", ""),
                                ("PASTE", "Paste Selected", "")), name="Action", options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _cb().lead(context) is not None

    @classmethod
    @i18n.translated
    def description(cls, context, props):
        return {"CUT": "Copy the animation curves of the selected channels, then delete them",
                "COPY": "Copy the animation curves of the selected channels",
                "PASTE": "Paste the copied curves onto the selected channels at the current time"}[props.action]

    def execute(self, context):
        if self.action == "PASTE":
            if not _cb().selected_channels(context):
                return {'CANCELLED'}
            n = paste_selected(context)
            if not n:
                self.report({'WARNING'}, "Nothing to paste: copy the channels of a keyed object first")
                return {'CANCELLED'}
        else:
            n = cut_selected(context) if self.action == "CUT" else copy_selected(context)
            if not n:
                self.report({'WARNING'}, "No animated channel selected")
                return {'CANCELLED'}
        for area in context.screen.areas if context.screen else ():
            area.tag_redraw()
        return {'FINISHED'}


class ALLSET_OT_cb_select_connection(bpy.types.Operator):
    """Select what feeds the selected channel: the driver's or constraint's objects, else its animation curve in the
    Graph Editor (Maya Channels > Select Connection)"""
    bl_idname = "allset.cb_select_connection"
    bl_label = "Select Connection"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return _cb().lead(context) is not None

    def execute(self, context):
        cb = _cb()
        ob = cb.lead(context)
        key = next((k for k in cb.selected_channels(context) if cb.has_channel(ob, k)), None)
        found = connection(ob, key) if key is not None else None
        if found is None:
            self.report({'WARNING'}, "The selected channel has no input connection")
            return {'CANCELLED'}
        kind, what = found
        if kind == "CURVE":
            owner = cb.curve_owner(ob, key)
            for fc in compat.id_fcurves(owner):
                fc.select = fc == what
            if not any(a.type == 'GRAPH_EDITOR' for a in context.screen.areas):
                try:
                    bpy.ops.allset.open_editor(ui_type='FCURVES')
                except (RuntimeError, AttributeError):
                    pass
            return {'FINISHED'}
        if not what:
            self.report({'WARNING'}, "The connection has no object to select")
            return {'CANCELLED'}
        for o in context.selected_objects:
            o.select_set(False)
        for o in what:
            try:
                o.select_set(True)
            except RuntimeError:
                pass
        context.view_layer.objects.active = what[0]
        return {'FINISHED'}


classes = (ALLSET_OT_cb_breakdown_all, ALLSET_OT_cb_mute_all, ALLSET_OT_cb_clipboard, ALLSET_OT_cb_select_connection)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    from . import notices
    notices.PANEL_NOTICES.update(NOTICES)


def unregister():
    from . import notices
    for k in NOTICES:
        notices.PANEL_NOTICES.pop(k, None)
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
