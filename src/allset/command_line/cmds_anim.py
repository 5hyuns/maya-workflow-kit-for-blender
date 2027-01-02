# SPDX-License-Identifier: GPL-3.0-or-later
"""``maya.cmds`` time and key commands of the kit's look-alike (Issue #115): currentTime, setKeyframe,
cutKey, keyframe, playbackOptions.

Maya's behaviour: return values (setKeyframe = keys set, cutKey /
keyframe -e = curves changed, cutKey -clear = 0), values in Maya units / degrees, a keyed attribute takes its curve's
value at the current time. Keys go on the Channel Box channels' F-curves (``ui/cb_keys.py``) with the kit's
default tangents (``graph_key_menu.after_insert``). Maya's animation range = the scene frame range,
its playback range = the preview range.
"""

import math

import bpy

from .cmds_shim import (_Flags, _cb, _flatten, _selection, _split_attr, channel_keys, channel_node, from_internal,
                        to_internal)

EPS = 1e-4


def currentTime(*args, **kwargs):
    f = _Flags("currentTime", kwargs)
    query = f.get("query", "q", False)
    f.get("edit", "e", False)
    f.get("update", "u", True)
    f.done()
    scene = bpy.context.scene
    if query or not args:
        return float(scene.frame_current) + scene.frame_subframe
    t = float(args[0])
    start = scene.frame_float
    scene.frame_set(int(math.floor(t)), subframe=t - math.floor(t))
    from ..operators import time_undo
    time_undo.script_moved(scene, start)      # an undo entry that joins a run of time moves, like Maya
    return t


# --- targets ---------------------------------------------------------------------------------------------------------

def _all_keys(ob):
    cb = _cb()
    return [c[0] for c in cb.MAIN if cb.has_channel(ob, c[0])] + [cb.CUSTOM_PREFIX + k for k in cb.custom_keys(ob)]


def _attr_keys(ob, attrs):
    out = []
    for a in attrs:
        keys = channel_keys(ob, str(a))
        if keys is None:
            raise ValueError(f"No attribute '{a}' on {ob.name}")
        out += [k for k in keys if k not in out]
    return out


def _targets(args, at, mode, shape=True):
    """[(object, [channel keys])]: ``node.attr`` names that attribute, else ``at`` or (``mode``) every keyable
    attribute ("keyable": with ``shape`` the shape's too, ``time_keys.keyable_attributes``; a shape named: its own
    only) / every animated keyable channel ("animated keyable": cutKey and keyframe on a node leave the keys of a
    nonkeyable or hidden channel alone, like Maya; naming the attribute takes them)."""
    names = list(_flatten(args))
    attrs = list(_flatten([at])) if at is not None else None
    out = []
    from . import cmds_node_attrs
    from ..operators import creation_keys
    if not names:
        from ..operators import key_nodes
        from .cmds_nodes import extra_selection
        # the S key's nodes: picked joints are the joints (setKeyframe: a joint just placed gets its channels)
        nodes = key_nodes.nodes(bpy.context, make=mode == "keyable")
        # a deformer node selected by name (select ffd1): its attributes, like Maya; the object left active is not
        # selected then
        names = [n for n in extra_selection() if cmds_node_attrs.node(n) is not None]
        # a creation node picked beside its object (polyCube1 clicked open in the Channel Box INPUTS) or alone
        # (select polyCube1): its keyable attributes too, like the S key
        names += [n for n in extra_selection() if n not in names and creation_keys.node_object(n) is not None]
        if names:
            nodes = [n for n in nodes if not hasattr(n, "select_get") or n.select_get()]
        from ..ui import cb_nodes
        alone = cb_nodes.shape_only()
        if alone:
            # a shape picked by name (select cameraShape1): the shape's keyable attributes, not the transform's
            names += [cb_nodes.shape_of(bpy.data.objects[n]) for n in alone if n in bpy.data.objects]
            nodes = [n for n in nodes if getattr(n, "name", None) not in alone or not isinstance(n, bpy.types.Object)]
        if not nodes and not names:
            raise RuntimeError("Nothing selected")
        for node in nodes:
            keys = _node_keys(node, attrs, mode, shape)
            if not attrs and mode == "keyable":
                # the weights of a blendShape node open in the Channel Box (opening it picks it, like Maya); a picked
                # deformer or creation node comes by its name above
                from ..operators import time_keys
                keys = time_keys.selection_keys(node, bpy.context, shape=shape, picked=False, deformers=False)
            out.append((node, keys))
    for n in names:
        found = cmds_node_attrs.plug(n)
        if found is not None:                 # ffd1.envelope: the Channel Box INPUTS row of the deformer node
            out.append((found[0], [found[1]]))
            continue
        found = creation_keys.plug(n)
        if found is not None:                 # polyCube1.width: the creation node's attribute
            out.append((found[0], [found[1]]))
            continue
        cob = creation_keys.node_object(n) if isinstance(n, str) and "." not in n else None
        if cob is not None and bpy.data.objects.get(n) is None:     # -at width polyCube1, or the whole node
            if attrs:
                keys = creation_keys.attr_keys(cob, attrs)
            elif mode == "keyable":
                keys = creation_keys.channel_keys(cob)
            else:
                keys = [k for k in creation_keys.channel_keys(cob) if creation_keys.fcurve(cob, k) is not None]
            out.append((cob, keys))
            continue
        node = cmds_node_attrs.node(n)
        if node is not None:                  # -at envelope ffd1, or every attribute of ffd1
            if attrs:
                keys = [cmds_node_attrs.channel(node, a, n) for a in attrs]
            elif mode == "keyable":             # Maya's keyable attributes of the node the kit has rows for
                keys = [k for _a, k in cmds_node_attrs.keyable(node)]
            else:
                keys = [k for k in cmds_node_attrs.channels(node) if _cb().has_curve(node[0], k)]
            out.append((node[0], keys))
            continue
        if isinstance(n, str) and "." in n.rsplit("|", 1)[-1]:
            ob, attr = _split_attr(n)             # pCube1.tx, joint2.tx (cmds_shim.channel_node)
            out.append((ob, _attr_keys(ob, [attr])))
            continue
        ob = channel_node(n)
        if _cb().is_bone(ob):                     # a joint: its Channel Box channels
            out.append((ob, _node_keys(ob, attrs, mode, shape)))
            continue
        if attrs:
            keys = _attr_keys(ob, attrs)
        elif mode == "keyable":
            from ..operators import time_keys
            from .cmds_shim import _is_shape_name
            # a shape named (cameraShape1): its keyable attributes only, like Maya; none with -shape 0 (what the S key
            # runs on a selected shape)
            if _is_shape_name(n):
                keys = time_keys.keyable_shape_channels(ob) if shape else []
            else:
                keys = time_keys.keyable_attributes(ob, shape)
        else:
            keys = _node_keys(ob, None, mode)
        out.append((ob, keys))
    return out


def _node_keys(node, attrs, mode, shape=True):
    """The channel keys of ``node`` a key command acts on: ``attrs``, else every keyable (with ``shape``: the
    shape's keyable attributes too) / ("animated keyable") animated one that is keyable
    (``key_scope.keyable_channels``)."""
    if attrs:
        return _attr_keys(node, attrs)
    if mode == "keyable":
        from ..operators import time_keys
        return time_keys.keyable_attributes(node, shape)
    cb = _cb()
    from ..operators import key_scope
    return key_scope.keyable_channels(node, [k for k in _all_keys(node) if cb.has_curve(node, k)])


def _times(t):
    """Maya -time: a frame, a list of frames, a (start, end) range or "start:end"."""
    if t is None:
        return None
    if isinstance(t, str):
        a, _, b = t.partition(":")
        return [float(a), float(b or a)]
    return [float(x) for x in _flatten([t])]


def _range(t):
    v = _times(t)
    if v is None:
        return -math.inf, math.inf
    return (v[0], v[0]) if len(v) == 1 else (min(v), max(v))


def _internal_value(ob, key):
    path, idx, kind = _cb().channel_path(key)
    if kind == "VIS":       # an object's hide_viewport, a joint's pose bone hide (cb_nodes.channel_prop)
        return 0.0 if _cb().get_value(ob, key) else 1.0
    if kind == "CUSTOM":
        return float(ob[key[len(_cb().CUSTOM_PREFIX):]])
    return getattr(ob, path)[idx]


def refresh(touched):
    """Each keyed channel takes its curve's value at the current time (Maya evaluates the animCurve)."""
    scene = bpy.context.scene
    frame = scene.frame_current + scene.frame_subframe
    cb = _cb()
    from ..operators import anim_layers
    for ob, key in touched:
        if anim_layers.has_layers(ob.id_data):
            # the key went onto the selected animation layer, solved so that the attribute keeps the value it has
            # (``cb_values.keyframe_index``); that layer's curve alone is not the attribute's value
            continue
        if cb.joint_curve_indices(ob, key) is not None:     # a joint's Translate / Rotate / Scale: its bone curves
            vals = getattr(ob, cb.joint_curve_path(key))
            for c in cb.channel_fcurves(ob, key):
                if len(c.keyframe_points):
                    vals[c.array_index] = c.evaluate(frame)
            continue
        fc = cb.fcurve(ob, key)
        if fc is None or not len(fc.keyframe_points):
            continue
        path, idx, kind = cb.channel_path(key)
        if kind in ("SHAPE", "INPUT"):  # a shape's or a deformer node's attribute: the row's own curves
            _refresh_node_row(ob, key, frame)
            continue
        if kind == "HISTORY":           # a creation node's attribute: the shape is rebuilt from the curves
            from ..operators import creation_keys, prim_history
            owner = prim_history.owner_of(ob)
            if owner is not None:
                creation_keys.sync_owner(owner, frame)
            continue
        if cb._non_euler_rot(ob, kind):   # a quaternion / axis-angle node: all its rotation components
            from .. import rotation_display
            rpath = rotation_display.curve_path(ob)
            fcs = cb._fcurves(ob)
            comps = [fcs.find(rpath, index=i) if fcs is not None else None for i in range(4)]
            setattr(ob, rpath, [c.evaluate(frame) if c is not None else v for c, v in zip(comps, getattr(ob, rpath))])
            continue
        value = fc.evaluate(frame)
        if kind == "BLEND":             # a blendShape target weight: the shape key's value
            kb = cb.blend_target(ob, key)
            if kb is not None:
                kb.value = value
        elif kind == "VIS":
            setattr(ob, cb.channel_prop(ob, path), value >= 0.5)       # hide_viewport / a joint's pose bone hide
        elif kind == "CUSTOM":
            name = key[len(cb.CUSTOM_PREFIX):]
            ob[name] = type(ob[name])(value) if not isinstance(ob[name], bool) else value >= 0.5
        else:
            getattr(ob, path)[idx] = value


def _refresh_node_row(ob, key, frame):
    """A SHAPES row's attribute (on the object data) or a deformer node's attribute (on every object of the node)
    takes its curve's value at ``frame``."""
    from .. import compat
    from ..ui import cb_values
    if cb_values.is_shape_key(key):
        owner = cb_values.shape_owner(ob, key)
        sets = [] if owner is None else [(owner, cb_values.shape_paths(owner, key))]
    else:
        sets = cb_values.input_curve_sets(ob, key)
    for owner, paths in sets:
        fcs = compat.id_fcurve_collection(owner)
        for path, index in paths if fcs is not None else ():
            fc = fcs.find(path, index=max(index, 0))
            if fc is not None and len(fc.keyframe_points):
                _write_path(owner, path, index, fc.evaluate(frame))


def _write_path(owner, path, index, value):
    """Write ``value`` into ``path`` of ID ``owner`` (a modifier property, a Geometry Nodes input)."""
    if path.endswith('"]'):
        cut = path.rfind('["')
        head, name = path[:cut], bpy.utils.unescape_identifier(path[cut + 2:-2])
        struct = owner.path_resolve(head) if head else owner
        cur = struct[name]
        if hasattr(cur, "__len__"):
            cur[max(index, 0)] = value
        else:
            struct[name] = (value >= 0.5) if isinstance(cur, bool) else type(cur)(value)
        return
    head, _dot, name = path.rpartition(".")
    struct = owner.path_resolve(head) if head else owner
    cur = getattr(struct, name)
    if hasattr(cur, "__len__") and not isinstance(cur, str):
        cur[max(index, 0)] = value
    else:
        setattr(struct, name, (value >= 0.5) if isinstance(cur, bool) else type(cur)(value))


def _point_at(fc, frame):
    return next((kp for kp in fc.keyframe_points if abs(kp.co.x - frame) < EPS), None)


def _move_value(kp, y):
    dy = y - kp.co.y
    kp.co.y = y
    kp.handle_left.y += dy
    kp.handle_right.y += dy


def insert_key(ob, key, frame, value=None, breakdown=False):
    """One Maya key on channel ``key`` at ``frame`` (``value`` in Maya units, None = the current value)."""
    from ..operators import anim_layers, graph_key_menu
    cb = _cb()
    path, idx, kind = cb.channel_path(key)
    if kind == "CUSTOM" and isinstance(ob.get(key[len(cb.CUSTOM_PREFIX):]), str):
        return False
    keytype = 'BREAKDOWN' if breakdown else 'KEYFRAME'
    scene = bpy.context.scene
    if value is None and abs(frame - scene.frame_current - scene.frame_subframe) <= EPS:
        return bool(cb.keyframe(ob, key, keytype))     # the S key's owner (bones, rotation modes, layers, characters)
    if kind == "HISTORY":
        # a creation node's attribute: its own keying, at ``frame`` with the value now or ``value``
        from ..operators import creation_keys
        now = abs(frame - scene.frame_current - scene.frame_subframe) <= EPS
        return creation_keys.key(ob, key, keytype, frame=None if now else frame, value=value)
    if anim_layers.has_layers(ob.id_data):
        if value is not None or abs(frame - scene.frame_current) > EPS:
            raise RuntimeError(f"{ob.name} is in an animation layer: key it at the current time without -value")
        return bool(cb.keyframe(ob, key, keytype))
    if kind in ("SHAPE", "INPUT"):
        return _insert_row_key(ob, key, frame, value, keytype)
    if cb.joint_curve_indices(ob, key) is not None:
        return _insert_joint_key(ob, key, frame, value, keytype)
    path = cb.channel_prop(ob, path)        # a joint's Visibility: its pose bone's hide
    from ..operators import references
    if cb._non_euler_rot(ob, kind):
        return _insert_rotation_key(ob, key, idx, frame, value, keytype)
    internal = _internal_value(ob, key) if value is None else to_internal(key, value)
    references.editable_action(ob.id_data)     # a referenced node animated in its file (#745)
    if not ob.keyframe_insert(path, index=idx, frame=frame, keytype=keytype):
        return False
    fc = cb.fcurve(ob, key)
    kp = _point_at(fc, frame) if fc is not None else None
    if kp is not None and abs(kp.co.y - internal) > 1e-9:
        _move_value(kp, internal)
    if fc is not None:
        fc.update()
    # the default tangents last, like the S key's key (``cb_values.keyframe_index``): the key and the keys next to it
    # get the same tangents whether the key came with -time / -value or not
    graph_key_menu.after_insert(ob, path, idx, frame)
    return True


def _insert_joint_key(ob, key, frame, value, keytype):
    """A key on joint ``ob``'s Translate / Rotate / Scale channel ``key`` at ``frame`` with ``value`` (Maya units,
    None = the value now): on the bone curves the channel reads (``cb_values.joint_curve_indices``), with the bone
    values that give that number (``cb_values.joint_location_at``), like the Channel Box's keys."""
    from ..operators import graph_key_menu, references
    cb = _cb()
    want = cb.get_value(ob, key) if value is None else to_internal(key, value)
    loc = cb.joint_location_at(ob, key, frame, want)
    references.editable_action(ob.id_data)
    done = False
    path = cb.joint_curve_path(key)
    for i in sorted(cb.joint_curve_indices(ob, key)):
        if not ob.keyframe_insert(path, index=i, frame=frame, keytype=keytype):
            continue
        fc = next((c for c in cb.channel_fcurves(ob, key) if c.array_index == i), None)
        kp = _point_at(fc, frame) if fc is not None else None
        if kp is not None:
            _move_value(kp, loc[i])
        if fc is not None:
            fc.update()
        graph_key_menu.after_insert(ob, path, i, frame)       # last, like the S key's key
        done = True
    if done and path == "location":
        from ..operators import joint_free
        joint_free.request(ob)      # a keyed child joint's Translate moves it, like Maya
    return done


def _insert_row_key(ob, key, frame, value, keytype):
    """A key on a SHAPES row (on the object data) or an INPUTS row (a deformer node's attribute) at ``frame``: the
    row's own keying (``cb_values.keyframe``: an INPUTS row on every object of the node), with ``value`` (Maya units) or the value now. At another
    time the attribute keeps its value now."""
    from . import cmds_node_attrs
    cb = _cb()
    scene = bpy.context.scene
    now = abs(frame - scene.frame_current - scene.frame_subframe) <= EPS
    old = cb.get_value(ob, key)
    if value is not None:
        cb.set_value(ob, key, cmds_node_attrs.to_blender(ob, key, value))
    try:
        return bool(cb.keyframe(ob, key, keytype, frame=None if now else frame))
    finally:
        if not now:
            cb.set_value(ob, key, old)


def _rotation_at(ob, path, frame):
    """The rotation components (``path``) the node's curves give at ``frame``, a component without a curve as it is
    now; None when the rotation has no curve."""
    cb = _cb()
    fcs = cb._fcurves(ob)
    full = cb.full_path(ob, path)
    if fcs is None or full is None:
        return None
    now = tuple(getattr(ob, path))
    found = [fcs.find(full, index=i) for i in range(len(now))]
    if not any(fc is not None for fc in found):
        return None
    return tuple(v if fc is None else fc.evaluate(frame) for fc, v in zip(found, now))


def _insert_rotation_key(ob, key, idx, frame, value, keytype):
    """Rotate X / Y / Z key on a quaternion / axis-angle node: like the S key, all the rotation's components
    (``value`` in degrees replaces that axis of the shown Rotate X / Y / Z for this key only). At another time the
    other two axes keep what the rotation's curves give there, like Maya, where a key on one Rotate attribute leaves
    the other two curves alone; the keyed axis takes ``value``, or its value now."""
    from .. import rotation_display
    from ..operators import graph_key_menu, references
    path = rotation_display.curve_path(ob)
    saved = tuple(getattr(ob, path))
    shown = rotation_display.remembered(ob)
    scene = bpy.context.scene
    there = None
    if abs(frame - scene.frame_current - scene.frame_subframe) > EPS:
        there = _rotation_at(ob, path, frame)
    want = None
    if value is not None:
        want = to_internal(key, value)
    elif there is not None:
        want = rotation_display.shown_euler(ob)[idx]
    if there is not None:
        setattr(ob, path, there)
    if want is not None:
        rotation_display.set_component(ob, idx, want)
    references.editable_action(ob.id_data)     # a referenced node animated in its file (#745)
    try:
        ok = ob.keyframe_insert(path, index=-1, frame=frame, keytype=keytype)
    finally:
        if want is not None or there is not None:
            setattr(ob, path, saved)
            rotation_display.remember(ob, shown)
    if ok:
        graph_key_menu.after_insert(ob, path, -1, frame)
    return ok


# --- setKeyframe / cutKey / keyframe -------------------------------------------------------------------------------

def setKeyframe(*args, **kwargs):
    """Returns the number of keys set (Maya: a new cube = 10, two attributes at one time = 2)."""
    f = _Flags("setKeyframe", kwargs)
    at = f.get("attribute", "at")
    t = f.get("time", "t")
    v = f.get("value", "v")
    bd = f.get("breakdown", "bd", False)
    animated = f.get("animated", "an", False)       # only channels that already have animation (Set Key on Animated)
    f.get("inTangentType", "itt")
    f.get("outTangentType", "ott")
    shape = f.get("shape", "s", True)       # Maya: on, the shape's keyable attributes too (the S key keys with 0)
    f.get("hierarchy", "hi", "none")
    f.get("controlPoints", "cp", False)
    f.done()
    scene = bpy.context.scene
    times = _times(t) or [scene.frame_current + scene.frame_subframe]
    cb = _cb()
    from ..operators import key_scope, time_keys
    count, touched = 0, []
    targets = _targets(args, at, "keyable", bool(shape))
    with key_scope.selection_kept([ob for ob, _keys in targets]):
        for ob, keys in targets:
            for key in keys:
                if cb.is_locked(ob, key):
                    continue                 # Maya skips locked attributes
                if animated and not time_keys.animated(ob, key):
                    continue
                for frame in times:
                    count += bool(insert_key(ob, key, frame, None if v is None else float(v), bd))
                # Maya leaves the attribute alone when a key at another time goes onto an existing curve (until the
                # time changes); Blender's next depsgraph update writes every animated
                # property from its curve anyway, so the script sees that value right away (a kit difference)
                touched.append((ob, key))
    refresh(touched)
    return count


def _one_copy(curves):
    """``curves`` with a deformer node attribute's curve once (its copy on the node's first object): the node's one
    curve, like the Channel Box's Cut / Delete Selected; ``node_curves.sync`` gives the other copies the result."""
    from ..operators import node_curves
    out, seen = [], set()
    for fc in curves:
        if fc.as_pointer() in seen:
            continue
        seen.update(c.as_pointer() for c in node_curves.copies(fc))
        out.append(fc)
    return out


def cutKey(*args, **kwargs):
    """Remove keys (all, or in -time); returns the number of curves cut, 0 with -clear. Without -clear the removed
    keys go onto the animation clipboard (like Maya; pasteKey and every Paste Keys entry read it). A channel locked
    in the Channel Box keeps its keys (``key_scope.cut_channels``, the Channel Box Delete / Cut Selected owner too).
    With only a node named (or the selection) the keyable channels' keys go and a nonkeyable or hidden channel keeps
    its keys; -attribute or ``node.attr`` cuts that channel whatever its flags, like Maya."""
    f = _Flags("cutKey", kwargs)
    at = f.get("attribute", "at")
    t = f.get("time", "t")
    clear = f.get("clear", "cl", False)
    f.get("option", "o", "keys")
    f.get("index", None)
    f.get("hierarchy", "hi", "none")
    f.get("shape", "s", True)
    f.done()
    a, b = _range(t)
    cb = _cb()
    from ..operators import key_scope, node_curves
    channels = [(ob, key, _one_copy(cb.channel_fcurves(ob, key))) for ob, keys in _targets(args, at, "animated keyable")
                for key in keys]
    per_node, named = {}, {}
    for ob, key, curves in channels:
        per_node.setdefault(ob.as_pointer(), (ob, []))[1].extend(curves)
        named.setdefault(ob.as_pointer(), []).append(key)
    ptrs = [[fc.as_pointer() for fc in curves] for _ob, _key, curves in channels]     # read before the cut
    cut = key_scope.cut_channels(bpy.context, list(per_node.values()), a, b, clipboard=not clear,
                                 channels=named)
    node_curves.sync([ob for ob, _c in per_node.values()])       # a deformer node's curve: its other copies follow
    curves = sum(1 for p in ptrs if cut.intersection(p))
    # like Maya, an attribute whose curve still has keys reads the curve's value at once (``time_hold.values_kept``);
    # one whose curve went keeps the value it had
    return 0 if clear else curves


def _maya_value(ob, key, y, frame=None):
    """A key value on channel ``key`` (at ``frame``) -> Maya's value (a deformer node's attribute: the number its
    INPUTS row shows, Curvature in degrees; a joint's Translate / Rotate / Scale: the Channel Box's number at the
    key's time)."""
    if frame is not None and _cb().joint_curve_indices(ob, key) is not None:
        return from_internal(key, _cb().joint_value_at(ob, key, frame))
    if _cb().channel_path(key)[2] == "INPUT":
        from . import cmds_node_attrs
        return cmds_node_attrs.to_maya(ob, key, y)
    return from_internal(key, y)


def _blender_value(ob, key, v):
    if _cb().channel_path(key)[2] == "INPUT":
        from . import cmds_node_attrs
        return float(cmds_node_attrs.to_blender(ob, key, v))
    return to_internal(key, v)


def _key_times(pts):
    """The times of the keys in lists ``pts`` (one per curve), each once, in order."""
    times = {}
    for p in pts:
        for kp in p:
            times.setdefault(round(kp.co.x, 4), kp.co.x)
    return [times[t] for t in sorted(times)]


def _set_joint_keys(ob, key, curves, times, vc, relative):
    """Joint ``ob``'s Translate / Rotate / Scale channel ``key`` reads ``vc`` (Maya units; ``relative``: added to
    its value) at each of its key ``times`` (``keyframe -e -vc``), like the Channel Box's typed value
    (``cb_values.joint_location_at``): every bone curve the channel reads (``curves``) takes its component of the bone
    values that give it, and a curve without a key at such a time gets one (the type of the channel's key there), so
    the channel holds the value like Maya's one curve. Every time's values are found before any key changes."""
    from ..operators import key_scope
    cb = _cb()
    plan = []
    for x in times:
        want = to_internal(key, float(vc)) + (cb.joint_value_at(ob, key, x) if relative else 0.0)
        plan.append((x, cb.joint_location_at(ob, key, x, want)))
    picked = [key_scope.key_picks(c) for c in curves]
    for x, loc in plan:
        keytype = next((kp.type for c in curves for kp in [_point_at(c, x)] if kp is not None), 'KEYFRAME')
        for c in curves:
            kp = _point_at(c, x)
            if kp is None:
                c.keyframe_points.insert(x, loc[c.array_index], options={'FAST'}, keyframe_type=keytype)
            else:
                _move_value(kp, loc[c.array_index])
    for c, own in zip(curves, picked):
        c.update()
        key_scope.select_picks(c, own)


def _one_turn(ob, key):
    """True for Rotate X / Y / Z of a Quaternion / Axis Angle node: three channels of one rotation on four curves."""
    cb = _cb()
    return cb._non_euler_rot(ob, cb.channel_path(key)[2])


def _turn_curves(ob, key):
    """The curves of the whole rotation behind Rotate channel ``key`` of a Quaternion / Axis Angle node, each as a
    script command edits it (``key_nodes.plug_curves``: a locked selected layer gives BaseAnimation's)."""
    from ..operators import key_nodes
    return [c for fc in _cb().channel_fcurves(ob, key) for c in [key_nodes._plug_layer_curve(ob, fc)] if c is not None]


def keyframe(*args, **kwargs):
    """Query (-q -tc / -vc / -kc, optional -time range) or change (-e: -tc / -vc, -r relative or absolute) keys.
    With only a node named (or the selection) the keys of the keyable channels are read or changed and those of a
    nonkeyable or hidden channel are left out; -attribute or ``node.attr`` takes that channel whatever its flags,
    like Maya. A locked channel's keys are neither read nor changed, also with the channel named.
    The rotation of a Quaternion / Axis Angle node is one turn on four curves: a time change of any of its Rotate
    channels moves the keys of all four, once a command however many of them it takes."""
    f = _Flags("keyframe", kwargs)
    query = f.get("query", "q", False)
    edit = f.get("edit", "e", False)
    at = f.get("attribute", "at")
    t = f.get("time", "t")
    tc = f.get("timeChange", "tc")
    vc = f.get("valueChange", "vc")
    kc = f.get("keyframeCount", "kc", False)
    relative = f.get("relative", "r", False)
    f.get("absolute", "a", False)
    f.get("index", None)
    option = f.get("option", "o", "move")
    f.done()
    a, b = _range(t)
    cb = _cb()
    from ..operators import key_nodes
    groups = []
    for ob, keys in _targets(args, at, "animated keyable"):
        for key in keys:
            if query and cb.is_locked(ob, key):
                continue                 # Maya leaves a locked channel's keys out, named or not
            # an edit takes the curve Maya's plug edit takes (a locked selected layer: BaseAnimation)
            if query and cb.joint_curve_indices(ob, key) is not None:
                # a joint's Translate / Rotate / Scale: one key per time on any bone curve it reads, like the
                # Channel Box's key colour (cb_values.channel_state)
                curves = cb.channel_fcurves(ob, key)
                if not curves:
                    continue
                at_time = {}
                for c in curves:
                    for kp in c.keyframe_points:
                        if a - EPS <= kp.co.x <= b + EPS:
                            at_time.setdefault(round(kp.co.x, 4), kp)
                groups.append((ob, key, curves[0], list(at_time.values())))
                continue
            if query:
                fc = cb.fcurve(ob, key)
                if fc is not None:
                    groups.append((ob, key, fc, [kp for kp in fc.keyframe_points if a - EPS <= kp.co.x <= b + EPS]))
                continue
            # a joint's Translate / Rotate / Scale: every bone curve it reads, as Maya's one curve of the plug
            curves = _turn_curves(ob, key) if _one_turn(ob, key) else key_nodes.plug_curves(ob, key)
            if curves:
                groups.append((ob, key, curves, [[kp for kp in fc.keyframe_points if a - EPS <= kp.co.x <= b + EPS]
                                                 for fc in curves]))
    if query:
        if kc:
            return sum(len(p) for *_x, p in groups)
        out = []
        for _ob, key, _fc, pts in groups:
            for kp in sorted(pts, key=lambda p: p.co.x):
                row = []
                if tc:
                    row.append(float(kp.co.x))
                if vc or not tc:
                    v = _maya_value(_ob, key, kp.co.y, kp.co.x)
                    row.append(float(v) if not isinstance(v, bool) else float(v))
                out += row
        return out or None
    if not (edit or tc is not None or vc is not None):
        raise TypeError("keyframe: use -query or -edit with -timeChange / -valueChange")
    from ..operators import key_insert

    def editable(ob, key, curves):
        # a joint channel on bone curves another channel reads too, a Rotate channel of a Quaternion node: its own
        # lock (cb_values.is_locked) keeps it
        held = key_nodes.channel_box_locked(ob)
        shared = cb.joint_curve_indices(ob, key) is not None or _one_turn(ob, key)
        return not (shared and cb.is_locked(ob, key)) and all(key_nodes.may_edit(fc, 'PLUG', held) for fc in curves)
    groups = [g for g in groups if any(g[3]) and editable(*g[:3])]      # locked: kept, like Maya
    changed, touched = len(groups), [(ob, key) for ob, key, _curves, _pts in groups]
    edits, turns, moves = [], set(), []
    for group in groups:
        if _one_turn(*group[:2]):
            node = group[0].as_pointer()
            if node in turns:
                continue                    # the same four curves as the Rotate channel before it: changed once
            turns.add(node)
        edits.append(group)
    if tc is not None:
        # every curve is checked before any key moves: a refused move changes nothing, like Maya
        for _ob, _key, curves, pts in edits:
            xs = _key_times(pts)       # the channel's key times (a joint's: on every bone curve it reads)
            if not relative and len(xs) > 1:
                raise RuntimeError("Cannot move keys")      # several keys to one time
            dx = float(tc) if relative else float(tc) - xs[0]
            if option != "over" and key_insert.passes_keys(curves, xs, dx):
                raise RuntimeError("Cannot move keys")      # option move: keys keep their order
            moves += [(fc, xs, dx) for fc in curves]     # read after a -vc edit: a key it adds moves too
    for ob, key, curves, pts in edits:
        if vc is not None and cb.joint_curve_indices(ob, key) is not None:
            _set_joint_keys(ob, key, curves, _key_times(pts), vc, relative)
        elif vc is not None:
            # (a Quaternion / Axis Angle rotation: on its first curve alone)
            for p in pts[:1]:
                for kp in p:
                    if relative:
                        y = kp.co.y + _blender_value(ob, key, float(vc)) - _blender_value(ob, key, 0.0)
                    else:
                        y = _blender_value(ob, key, float(vc))
                    _move_value(kp, y)
        for fc in curves:
            fc.update()
    for fc, xs, dx in moves:
        if dx:
            # the owner Nudge Keys uses: a key landing on another key's time stays beside it, both kept (Maya)
            key_insert.move_keys(fc, xs, dx, land='BESIDE')
    from ..operators import node_curves
    node_curves.sync([ob for ob, _key in touched])       # a deformer node's curve: its other copies follow
    refresh(touched)
    return changed


# --- playbackOptions ------------------------------------------------------------------------------------------------

def _playback(scene):
    if scene.use_preview_range:
        return scene.frame_preview_start, scene.frame_preview_end
    return scene.frame_start, scene.frame_end


def playbackOptions(*args, **kwargs):
    """Maya's playback range (-min / -max = the Time Slider's) is the preview range, the animation range (-ast /
    -aet = the Range Slider's ends) the scene frame range. A min past the max pushes the max to min + 1
    (Maya: min 90 with max 60 -> 90 / 91)."""
    f = _Flags("playbackOptions", kwargs)
    query = f.get("query", "q", False)
    f.get("edit", "e", False)
    lo = f.get("minTime", "min")
    hi = f.get("maxTime", "max")
    ast = f.get("animationStartTime", "ast")
    aet = f.get("animationEndTime", "aet")
    by = f.get("by", "by")
    f.done()
    if args:
        raise TypeError("playbackOptions takes no objects")
    scene = bpy.context.scene
    if query:
        start, end = _playback(scene)
        if lo:
            return float(start)
        if hi:
            return float(end)
        if ast:
            return float(scene.frame_start)
        if aet:
            return float(scene.frame_end)
        if by:
            return float(scene.frame_step)
        raise TypeError("playbackOptions -query needs -min, -max, -ast, -aet or -by")
    if ast is not None or aet is not None:
        s = int(round(ast)) if ast is not None else scene.frame_start
        e = int(round(aet)) if aet is not None else scene.frame_end
        scene.frame_end = max(e, s)            # set the end first: Blender pushes start <= end
        scene.frame_start = s
        scene.frame_end = max(e, s)
    if lo is not None or hi is not None:
        from ..ui import range_bar
        range_bar.set_playback(scene, lo, hi)
    if by is not None:
        scene.frame_step = max(1, int(round(by)))
    return None


__all__ = ["currentTime", "setKeyframe", "cutKey", "keyframe", "playbackOptions", "insert_key", "refresh"]
