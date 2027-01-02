# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya Auto Key without Blender's preferences.

Maya's Auto Key keys only attributes that already have keys. Blender's
own auto keying keys every changed channel unless the user preference "Only Insert Available" is on, and the kit
never writes preferences. So the kit has its own toggle,
``Scene.allset_auto_key`` (the Time Slider's key button), and keys by itself while it is on: a depsgraph handler
notes the objects that changed, and a short timer — once no transform is running, like Blender keys at the end of
a transform — keys each of their F-curves whose channel value differs from the curve at the current frame. Blender's
own Auto Keying (``tool_settings.use_keyframe_insert_auto``) turned on in Maya mode turns the kit's on instead
(``take_blender_switch``, #792): with both on, or Blender's alone, channels without keys were keyed too.

Like Maya, editing the curves themselves (dragging keys in the Graph Editor, tangent changes) is not a channel change:
an object updated together with one of its Actions is not noted, so no key appears at the current time.

Like Maya, only a value that changes while Auto Key is on is keyed: the kit remembers the keyed channels' values when
Auto Key is turned on and each time it looks at an object, and keys a channel only when its value moved since then. A
value changed while Auto Key was off is not keyed by a later update that changes nothing (a selection change). A frame
change of the view shows what the curves give at the new frame, so the values noted before it are dropped then (the
frames of a render or an export are none of the view's): at the new frame a channel is keyed once its value differs
from its curve there, also when it goes back to a value it had at another frame (a constraint weight switched 1 -> 0
-> 1). An entry that names the channels it wrote (``key_channels``) has only those looked at and noted: the others it
wrote, or the other joints of the same skeleton, are still seen as changed when their turn comes. A middle drag on the
Time Slider keeps the channels at the values they had (``time_hold``): like Maya, that keys nothing, and a channel
changed afterwards is keyed there.

Blender pushes a transform's undo step when the transform ends, before any Python code runs, so the keys go into a
step of their own ("Auto Key") right after it. Like Maya, one Undo takes back the change and its keys together and one
Redo brings both back: the Auto Key step is paired with the change's own step (``undo_pairs``).

In component mode (an object in edit mode) Auto Key works on points like Maya: moving points keys the X / Y / Z of
the points that already have keys, only on the axes that changed (``point_keys.key_changed_points``); points without
keys are left unkeyed.
"""

from contextlib import contextmanager

import bpy
from bpy.app.handlers import persistent

from .. import compat, live_refs
from .. import update_summary
from . import frame_state, playback_maya

EPS = 1e-5
_pending = {}       # node key (``_node_key``) -> frame the change was seen at
_seen = {}          # (object name, pointer) -> {(data path, index): value} when Auto Key last looked at it
_pending_points = {}    # edit-mode object name -> frame its points changed at
_seen_points = {}       # (object name, pointer) -> {(data path, index): point value} (component mode)


def _id(ob):
    return ob.name, ob.as_pointer()      # a new object under an old name is a new object


# Object data that is a Maya node with keyable attributes of its own: a light's Intensity, a camera's Focal Length
DATA_NODES = {"lights": bpy.types.Light, "cameras": bpy.types.Camera}


def _node_key(node):
    """What names ``node`` in ``_pending``: an object by its name, a light or camera node by (collection, name)."""
    kind = next((coll for coll, cls in DATA_NODES.items() if isinstance(node, cls)), None)
    return node.name if kind is None else (kind, node.name)


def _node_of(scene, key):
    return scene.objects.get(key) if isinstance(key, str) else getattr(bpy.data, key[0]).get(key[1])


def _animated_nodes(scene):
    """The scene's objects and their light / camera nodes that have animation."""
    out = {}
    for ob in scene.objects:
        for node in (ob, ob.data if isinstance(ob.data, tuple(DATA_NODES.values())) else None):
            if node is not None and node.animation_data is not None:
                out[node.as_pointer()] = node
    return list(out.values())


def enabled(scene=None):
    scene = scene if scene is not None else bpy.context.scene
    return bool(scene is not None and getattr(scene, "allset_auto_key", False))


def take_blender_switch(scene):
    """Blender's Auto Keying came on: the kit's Auto Key goes on in its place. True when it did."""
    if scene is None or not scene.tool_settings.use_keyframe_insert_auto:
        return False
    scene.tool_settings.use_keyframe_insert_auto = False
    if not enabled(scene):
        scene.allset_auto_key = True
    return True


def _playing():
    wm = bpy.context.window_manager
    return any(w.screen is not None and w.screen.is_animation_playing for w in (wm.windows if wm else ()))


# the kit's own drags that change channels or keys: Auto Key waits for them to end, like for Blender's transforms
WAIT_FOR = frozenset({"ALLSET_OT_cb_field_drag", "ALLSET_OT_cb_virtual_slider", "ALLSET_OT_graph_key_drag",
                      "ALLSET_OT_graph_axis_drag", "ALLSET_OT_graph_scale_box", "ALLSET_OT_dolly",
                      "ALLSET_OT_attribute_field_drag"})


def waits_for(bl_idname):
    return bl_idname.startswith("TRANSFORM_OT") or bl_idname.startswith("ALLSET_OT_manip") or bl_idname in WAIT_FOR


def _transforming():
    wm = bpy.context.window_manager
    for w in (wm.windows if wm else ()):
        for op in live_refs.running_modals(w):
            if waits_for(op.bl_idname):
                return True
    return False


def _actions(ad):
    """Pointers of the Actions that animate through ``ad`` (its action and its NLA strips' actions)."""
    out = set()
    if ad.action is not None:
        out.add(ad.action.as_pointer())
    for track in ad.nla_tracks:
        for strip in track.strips:
            if strip.action is not None:
                out.add(strip.action.as_pointer())
    return out


def _nla_mapped(ad):
    """NLA strips or tweak mode map scene time to action time: left to Blender's own keying."""
    if ad.use_tweak_mode:
        return True
    return any(not t.mute and len(t.strips) for t in ad.nla_tracks)


def changed_curves(ob, frame):
    """(F-curve, value) for every keyed channel of ``ob`` whose value differs from its curve at ``frame``."""
    ad = ob.animation_data
    if ad is None or ad.action is None or _nla_mapped(ad):
        return []
    out = []
    for fc in compat.id_fcurves(ob):
        if fc.mute or fc.lock or not fc.is_valid or len(fc.keyframe_points) == 0:
            continue
        try:
            value = ob.path_resolve(fc.data_path)
        except ValueError:
            continue
        if not isinstance(value, (int, float, bool)):
            try:
                value = value[fc.array_index]
            except (TypeError, IndexError, KeyError):
                continue
        if not isinstance(value, (int, float, bool)):
            continue
        value = float(value)
        if abs(value - playback_maya.curve_value(fc, frame)) > EPS * max(1.0, abs(value)):
            out.append((fc, value))
    return out


def _value(ob, path, index):
    try:
        v = ob.path_resolve(path)
    except ValueError:
        return None
    if not isinstance(v, (int, float, bool)):
        try:
            v = v[index]
        except (TypeError, IndexError, KeyError):
            return None
    return float(v) if isinstance(v, (int, float, bool)) else None


def changed_layer_channels(ob, frame, scene=None):
    """(path, index, value) of a layered object's channels that have keys on the layer a key would go to and whose
    value differs from the layers' result (Maya Auto Key keys the selected layer only where that attribute
    already has keys on it)."""
    from . import anim_layers
    scene = scene or bpy.context.scene
    seen, out = set(), []
    for layer in anim_layers.tracks(ob):
        for fc in anim_layers.layer_curves(ob, layer):
            ch = (fc.data_path, fc.array_index)
            if ch in seen or fc.mute or len(fc.keyframe_points) == 0:
                continue
            seen.add(ch)
            target = anim_layers.target_layer(scene, ob, *ch)
            if not any((c.data_path, c.array_index) == ch and len(c.keyframe_points)
                       for c in anim_layers.layer_curves(ob, target)):
                continue
            value = _value(ob, *ch)
            res = anim_layers.result(ob, ch[0], ch[1], frame, scene, playback_maya.evaluator(scene))
            if value is None or res is None:
                continue
            if abs(value - res) > EPS * max(1.0, abs(value)):
                out.append((ch[0], ch[1], value))
    return out


def _channels(ob):
    """{(data path, index): value} of the channels of ``ob`` that have curves."""
    from . import anim_layers
    ad = ob.animation_data
    if ad is None:
        return {}
    curves = list(compat.id_fcurves(ob))
    if anim_layers.has_layers(ob):
        for layer in anim_layers.tracks(ob):
            curves.extend(anim_layers.layer_curves(ob, layer))
    out = {}
    for fc in curves:
        ch = (fc.data_path, fc.array_index)
        if ch not in out:
            v = _value(ob, *ch)
            if v is not None:
                out[ch] = v
    return out


def remember(ob, only=None):
    """Note ``ob``'s channel values: Auto Key keys a channel only after its value moved from these. ``only``: a set of
    (data path, index), the channels Auto Key looked at; the others keep what was noted before, so a value written
    on one of them still counts as moved when Auto Key gets to it (several channels written by one entry)."""
    try:
        now = _channels(ob)
        if only is None:
            _seen[_id(ob)] = now
        else:
            _seen.setdefault(_id(ob), {}).update((ch, v) for ch, v in now.items() if ch in only)
    except (ReferenceError, AttributeError):
        pass


def remember_curves(ob, frame):
    """The curves of ``ob`` changed (keys set or edited): what they give at ``frame`` is what its channels are
    compared with from now on (a value changed in the same update still counts as moved). A channel whose value has not
    moved since it was noted keeps that note: a value changed with Auto Key off, or held by a middle drag on the Time
    Slider, is off its curve and stays without a key."""
    from . import anim_layers
    if anim_layers.has_layers(ob):
        _seen.pop(_id(ob), None)
        return
    seen = _seen.setdefault(_id(ob), {})
    for fc in compat.id_fcurves(ob):
        if len(fc.keyframe_points):
            ch = fc.data_path, fc.array_index
            if ch in seen:
                now = _value(ob, *ch)
                if now is not None and abs(seen[ch] - now) <= EPS * max(1.0, abs(now)):
                    continue
            seen[ch] = playback_maya.curve_value(fc, frame)


def remember_points(ob):
    """Note the shown values of ``ob``'s keyed points (component mode)."""
    from . import point_keys
    try:
        _seen_points[_id(ob)] = {ch: v for ch, (_fc, v) in point_keys.keyed_point_values(ob).items()}
    except (ReferenceError, AttributeError):
        pass


def _point_moved(ob):
    seen = _seen_points.get(_id(ob))

    def moved_(path, index, value):
        if seen is None:
            return True
        old = seen.get((path, index))
        return old is None or abs(old - value) > EPS * max(1.0, abs(value))
    return moved_


def _edit_points(ob):
    from . import point_keys
    return (ob is not None and ob.mode == 'EDIT' and ob.type in point_keys.TYPES
            and ob.data is not None and ob.data.animation_data is not None
            and ob.data.animation_data.action is not None)


def remember_all(scene=None):
    _seen.clear()
    _seen_points.clear()
    scene = scene if scene is not None else bpy.context.scene
    if scene is None:
        return
    for node in _animated_nodes(scene):
        remember(node)
    for ob in scene.objects:
        if _edit_points(ob):
            remember_points(ob)


def keep_held(scene):
    """The time moved with every channel kept at the value it had (``time_hold``): those values are what the next
    change is compared with, so the time change itself keys nothing (#801)."""
    if not enabled(scene):
        return
    for node in _animated_nodes(scene):
        remember(node)


@contextmanager
def held(rows, but=()):
    """Around a new reading of the curves that writes the values of the channels ``rows`` (``time_hold.curve_values``)
    back: they are no edits. What each channel is compared with stays what it was, so a held value gets no key, and one
    that waits for its key still gets it. ``but`` ((ID pointer, data path, index), looked at in the end): the channels
    whose keys changed, compared with their curves from now on."""
    notes = [(node.as_pointer(), _id(node), (path, index), _seen.get(_id(node), {}).get((path, index)))
             for node, path, index, _value_ in rows]
    try:
        yield
    finally:
        for ptr, key, channel, value in notes:
            if value is not None and (ptr, *channel) not in but:        # a node in animation layers lost its notes (``remember_curves``)
                _seen.setdefault(key, {})[channel] = value


def _driven(ob, path, index):
    """A driver gives the channel its value (a muted driver, or one that fails, gives none)."""
    drv = ob.animation_data.drivers.find(path, index=index)
    return drv is not None and not drv.mute and drv.driver.is_valid


def moved(ob, path, index, value, only=None):
    """The user moved the channel: its value is another one than when Auto Key last looked at ``ob`` (unknown objects /
    channels count as moved). ``only`` (a set of (data path, index)): the channels an entry wrote, no other one counts.
    Without it, a channel a driver gives its value to was not moved by the user."""
    if only is not None and (path, index) not in only:
        return False
    old = _seen.get(_id(ob), {}).get((path, index))
    if old is not None and abs(old - value) <= EPS * max(1.0, abs(value)):
        return False
    return only is not None or not _driven(ob, path, index)


def key_changed(ob, frame, keyed=None, only=None):
    """Maya Auto Key, the one rule of every entry: key the channels of ``ob`` that changed (their value moved and
    differs from their curve at ``frame``, the current frame) and already have keys; channels without keys are left
    unkeyed. Each channel is keyed like the S key keys it (``cb_values.keyframe``). ``only``: a set of (data path,
    index), the curves of the channels an entry wrote. Returns how many channels were keyed; ``keyed`` (a list) gets
    the (path, index, value) of each keyed curve."""
    from . import anim_layers
    if anim_layers.has_layers(ob):
        # Maya animation layers: solved onto the target layer like the kit's S key
        count = 0
        for path, index, value in changed_layer_channels(ob, frame):
            if not moved(ob, path, index, value, only):
                continue
            if anim_layers.key(ob, path, index, frame, value):
                count += 1
                if keyed is not None:
                    keyed.append((path, index, value))
        return count
    changed = [(fc, value) for fc, value in changed_curves(ob, frame)
               if moved(ob, fc.data_path, fc.array_index, value, only)]
    count = 0
    for curves, write in _channel_writes(ob, changed):
        try:
            done = write()
        except (RuntimeError, TypeError, ValueError, AttributeError):
            done = False
        if done:
            count += 1
            if keyed is not None:
                keyed.extend((fc.data_path, fc.array_index, value) for fc, value in curves)
    return count


def split_path(path):
    """(struct path, property) of an F-curve data path: ``pose.bones["a.b"].location`` -> (``pose.bones["a.b"]``,
    ``location``), ``pose.bones["a"]["speed"]`` -> (``pose.bones["a"]``, ``["speed"]``), ``location`` -> ("",
    ``location``)."""
    depth, quote, escaped, cut = 0, None, False, -1
    for i, ch in enumerate(path):
        if quote:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "[":
            if depth == 0:
                cut = i
            depth += 1
        elif ch == "]":
            depth -= 1
        elif ch == "." and depth == 0:
            cut = i
    if cut < 0:
        return "", path
    return path[:cut], path[cut + 1:] if path[cut] == "." else path[cut:]


def _channel_writes(node, changed):
    """[(curves, write)] for the changed curves of ``node``: one write per channel through the S key's owner
    (``cb_values.keyframe``: a quaternion is one rotation, a joint's Translate / Rotate / Scale keys the bone components
    that changed), any other animated property keyed by itself."""
    from ..ui import cb_values
    groups = {}     # channel -> [struct, channel key or property name, index set or index, curves, is a channel]
    from . import creation_keys
    for fc, value in changed:
        path, index = fc.data_path, fc.array_index
        if path.startswith(creation_keys.PATH_HEAD):
            # a creation node's attribute (polyCube1 Width): keyed by its owner like the S key keys it
            groups[(path, index)] = [node, path, -1, [(fc, value)], None]
            continue
        head, name = split_path(path)
        struct = node.path_resolve(head) if head else node
        key = cb_values.field_channel(struct, name, index)
        if key is None:
            single = isinstance(node.path_resolve(path), (int, float, bool))
            groups[(path, index)] = [struct, name, -1 if single else index, [(fc, value)], False]
            continue
        # a joint's Translate / Rotate / Scale: the bone components that changed (cb_values.joint_curve_indices)
        bone_loc = cb_values.is_bone(struct) and cb_values.joint_curve_indices(struct, key) is not None
        if bone_loc:
            key = key[0] + "x"
        group = groups.setdefault((struct.as_pointer(), key), [struct, key, set() if bone_loc else None, [], True])
        group[3].append((fc, value))
        if bone_loc:
            group[2].add(index)

    def write(struct, name, index, is_channel):
        if is_channel is None:
            return lambda: creation_keys.key_path(struct, name)
        if is_channel:
            return lambda: cb_values.keyframe(struct, name, indices=index)
        return lambda: cb_values.insert_key(struct, name, index)
    return [(g[3], write(g[0], g[1], g[2], g[4])) for g in groups.values()]


def key_now(nodes, scene=None, only=None):
    """Auto Key right after an entry changed channels of ``nodes`` (Channel Box, Attribute Editor, script commands):
    ``key_changed`` on each at the current frame. Viewport transforms reach the same rule when they end (``_flush``).
    ``only``: {node pointer: set of (data path, index)} limits a node to the curves of the channels written. Returns
    how many channels were keyed."""
    scene = scene if scene is not None else bpy.context.scene
    if not enabled(scene):
        return 0
    from . import key_scope
    animated, count = [], 0
    for node in dict.fromkeys(n for n in nodes if n is not None):
        try:
            if node.animation_data is not None:
                animated.append(node)
        except (ReferenceError, AttributeError):
            continue
    with key_scope.selection_kept(animated):
        for node in animated:
            looked_at = None if only is None else only.get(node.as_pointer(), set())
            count += key_changed(node, scene.frame_current, only=looked_at)
            remember(node, looked_at)
    return count


def key_channels(ob, keys, scene=None):
    """``key_now`` for Channel Box channels ``keys`` of ``ob`` (a node or a joint): only the curves behind them (the
    bone curves a joint's Translate / Rotate / Scale reads, ``cb_values.joint_curve_indices``; a deformer node's attribute
    on every object the node deforms, ``cb_values.input_curve_sets``)."""
    from ..ui import cb_values
    owners, only = [], {}
    for key in keys:
        try:
            if cb_values.is_input_key(key):
                for owner, paths in cb_values.input_curve_sets(ob, key):
                    only.setdefault(owner.as_pointer(), set()).update((p, max(i, 0)) for p, i in paths)
                    owners.append(owner)
                continue
            owner = cb_values.curve_owner(ob, key)
            if owner is None:
                continue
            paths = only.setdefault(owner.as_pointer(), set())
            paths.update((fc.data_path, fc.array_index) for fc in cb_values.channel_fcurves(ob, key))
            bone_loc = cb_values.joint_curve_indices(ob, key)
            if bone_loc is not None:
                loc = ob.path_from_id(cb_values.joint_curve_path(key))
                paths.update((loc, i) for i in bone_loc)
        except (ReferenceError, AttributeError, KeyError, TypeError, ValueError):
            continue
        owners.append(owner)
    return key_now(owners, scene, only)


def _flush():
    if not _pending and not _pending_points:
        return None
    if _transforming():
        return 0.02                      # keyed when the transform ends (Blender keys on confirm too)
    items = list(_pending.items())
    _pending.clear()
    point_items = list(_pending_points.items())
    _pending_points.clear()
    scene = bpy.context.scene
    if not enabled(scene) or _playing():
        return None
    keyed = {}
    points = {}
    from . import key_scope
    noted = [_node_of(scene, name) for name, _frame in items] + [scene.objects.get(name) for name, _f in point_items]
    with key_scope.selection_kept([node for node in noted if node is not None]):
        count = _key_pending(scene, items, point_items, keyed, points)
    if count:
        _push(scene, keyed, points)
    return None


def _key_pending(scene, items, point_items, keyed, points):
    """Key what changed on the noted nodes ``items`` and point objects ``point_items``; ``keyed`` / ``points`` get the
    values keyed. How many channels."""
    count = 0
    from . import point_keys
    for name, frame in point_items:
        ob = scene.objects.get(name)
        if not _edit_points(ob):
            continue
        if frame == scene.frame_current:
            done = point_keys.key_changed_points(ob, frame, _point_moved(ob), EPS)
            if done:
                count += len(done)
                points[name] = tuple(done)
        remember_points(ob)
    for name, frame in items:
        ob = _node_of(scene, name)
        if ob is not None and frame == scene.frame_current:
            values = []
            count += key_changed(ob, frame, values)
            if values:
                keyed[name] = tuple(values)
        if ob is not None:
            remember(ob)
    return count


def _push(scene, keyed, points=None):
    """Push the Auto Key step, paired with the step before it (``undo_pairs``). Undo / redo take the two together
    only while that step holds the keyed values, i.e. when the change pushed a step of its own (a transform, a
    button, Clear Transform...)."""
    from . import undo_pairs
    undo_pairs.push(scene, "Auto Key", lambda sc: _matches(sc, keyed, points))


def _matches(scene, keyed, points=None):
    """The scene's channels hold the values that were keyed (the change's own step, with or without its keys)."""
    from . import point_keys
    for name, values in (points or {}).items():
        ob = scene.objects.get(name)
        if ob is None:
            return False
        bm = point_keys._edit_bm(ob)
        for path, index, value in values:
            v = point_keys.point_value(ob, path, index, bm)
            if v is None or abs(v - value) > 1e-4 * max(1.0, abs(value)):
                return False
    for name, values in keyed.items():
        ob = _node_of(scene, name)
        if ob is None:
            return False
        for path, index, value in values:
            v = _value(ob, path, index)
            if v is None or abs(v - value) > 1e-4 * max(1.0, abs(value)):
                return False
    return True


_reloaded = [False]   # an undo / redo just loaded a state: its update is no channel change


def _reload_seen():
    _reloaded[0] = False
    if enabled():
        remember_all()
    return None


@persistent
def _on_undo_redo(*_args):
    """An undo / redo puts back a stored state (a moved pose without its key on the way to the Auto Key step, say):
    keying it would push a step and cut off the redo history. The update it causes runs before the next timer."""
    _pending.clear()
    _pending_points.clear()
    _reloaded[0] = True
    if not bpy.app.timers.is_registered(_reload_seen):
        bpy.app.timers.register(_reload_seen, first_interval=0.0)


@persistent
def _on_depsgraph(scene, depsgraph):
    if _reloaded[0]:
        return
    if not enabled(scene) or _playing():
        return
    found = False
    # an object whose animation curves changed in this update (keys dragged in the Graph Editor, a key set, a tangent
    # rule) only shows its new animated value: that is no channel change to key
    ups = update_summary.updates(depsgraph, _on_depsgraph)
    edited = {u.id.original.as_pointer() for u in ups if isinstance(u.id, bpy.types.Action)}
    for update in ups:
        ob = update.id.original if isinstance(update.id, bpy.types.Object) else None
        if _edit_points(ob):
            # component mode: the object's points changed (or only its selection: compared when keying)
            if edited and ob.data.animation_data.action.as_pointer() in edited:
                if _id(ob) in _seen_points:
                    remember_points(ob)
            else:
                _pending_points[ob.name] = scene.frame_current
                found = True
        if ob is None and isinstance(update.id, tuple(DATA_NODES.values())):
            ob = update.id.original
        if ob is None or ob.animation_data is None:
            continue
        if ob.animation_data.action is None and not ob.animation_data.nla_tracks:
            continue
        if edited and _actions(ob.animation_data) & edited:
            if _id(ob) in _seen:
                remember_curves(ob, scene.frame_current)
            continue
        _pending[_node_key(ob)] = scene.frame_current
        found = True
    if found and not bpy.app.timers.is_registered(_flush):
        bpy.app.timers.register(_flush, first_interval=0.05)


@persistent
def _on_frame(_scene=None, depsgraph=None):
    """The channels now show their curves at the new frame: that is what a change is compared with (``moved``: an
    object not looked at since counts as moved, and ``changed_curves`` keeps only values off their curve). A frame of a
    render or an export is not the view's: the channels keep their values, and what is noted of them stays."""
    if depsgraph is not None and not frame_state.is_view(depsgraph):
        return
    _seen.clear()


def _toggled(scene, _context):
    if enabled(scene):
        remember_all(scene)
    else:
        _seen.clear()
        _seen_points.clear()


def register_handlers():
    bpy.types.Scene.allset_auto_key = bpy.props.BoolProperty(
        name="Auto Key",
        description="Maya Auto Key: changing a channel that already has keys sets a key at the current frame "
                    "(channels without keys are not keyed)", update=_toggled)
    for name, fn in _HANDLERS:
        lst = getattr(bpy.app.handlers, name)
        if fn not in lst:
            lst.append(fn)


_HANDLERS = (("depsgraph_update_post", _on_depsgraph), ("undo_post", _on_undo_redo), ("redo_post", _on_undo_redo),
             ("frame_change_post", _on_frame))


def unregister_handlers():
    for name, fn in _HANDLERS:
        lst = getattr(bpy.app.handlers, name)
        while fn in lst:
            lst.remove(fn)
    for fn in (_flush, _reload_seen):
        if bpy.app.timers.is_registered(fn):
            bpy.app.timers.unregister(fn)
    _pending.clear()
    _seen.clear()
    _pending_points.clear()
    _seen_points.clear()
    _reloaded[0] = False
    del bpy.types.Scene.allset_auto_key
