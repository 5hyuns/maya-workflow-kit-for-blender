# SPDX-License-Identifier: GPL-3.0-or-later
"""A joint's keys and driven keys across an edit of its rest axes (``keep_curves``, run by
joint_common.end_rest_edit for every joint there before). Like Maya, where each of a joint's Translate / Rotate /
Scale channels keeps its own curve through Orient Joint, Insert / Remove / Connect Joint, Reroot, the script joint
command, the Joint Tool and a move in Edit mode: the keys of Rotate X stay the keys of Rotate X, with their values.

The kit keys a joint channel on the bone component it lies on, in the direction it runs (``channel_maps``:
cb_nodes.joint_axis_map for Rotate and Scale, the Translate axes for Translate). When an edit puts a channel on another
bone component, turns its direction or moves its Translate origin, its curves move to that component with their
values turned back into the same Maya numbers: in the skeleton's action and every animation layer strip (a layer adds
its Rotate and Translate to the ones under it, so it gets no origin shift), its driven key (the curve keeps its Maya
numbers, the driver's value map follows the component) and every Set Driven Key curve the channel drives. A joint
whose Maya axes do not lie on bone axes (not a quarter turn) keys each channel on the nearest bone axis, the one its
Rotate Order uses; its Rotate keys, and the Translate keys of a joint whose Translate axes are or were off the bone's
(a joint parented or unparented under a posed parent), are keyed again at each key time on all three components."""

from mathutils import Vector

from .. import compat
from . import key_scope

PATHS = {"LOC": "location", "ROT": "rotation_euler", "SCALE": "scale"}
TOL = 1e-6


def channel_maps(pb):
    """{kind: ((bone component, factor, offset) for Maya X, Y, Z)} of joint ``pb``: the Maya channel reads factor x
    that bone component + offset. Rotate only for an Euler joint (a Quaternion joint keys one rotation)."""
    from ..ui import cb_nodes
    pairs, aligned = cb_nodes.joint_axis_map(pb)
    out = {"SCALE": tuple((j, 1.0, 0.0) for j, _s in pairs)}
    if pb.rotation_mode in cb_nodes.MAYA_ROTATE_ORDERS:
        out["ROT"] = tuple((j, s, 0.0) for j, s in pairs)
        out["_ROT"] = (aligned, cb_nodes.joint_axes(pb).copy(), pb.rotation_mode, cb_nodes.joint_rotate_order(pb))
    a = cb_nodes.joint_translate_axes(pb)
    c = cb_nodes.joint_translate(pb, Vector((0.0, 0.0, 0.0)))
    loc = []
    for i in range(3):
        j = cb_nodes.joint_lock_index(pb, i)
        loc.append((j, a[i][j], c[i]))
    out["LOC"] = tuple(loc)
    out["_LOC"] = (all(len(cb_nodes.joint_location_indices(pb, i)) == 1 for i in range(3)), a.copy(), c.copy())
    return out


def _changes(before, after):
    """{kind: ((old component, new component, scale, shift) for Maya X, Y, Z)}: new bone value = scale x old + shift
    keeps the Maya value; only the kinds whose map changed."""
    out = {}
    for kind, old in before.items():
        if kind.startswith("_"):
            continue
        new = after.get(kind)
        if new is None or all(o[0] == n[0] and abs(o[1] - n[1]) < TOL and abs(o[2] - n[2]) < TOL
                              for o, n in zip(old, new)):
            continue
        out[kind] = tuple((o[0], n[0], o[1] / n[1], (o[2] - n[2]) / n[1]) for o, n in zip(old, new))
    return out


def _keyed_collections(ob):
    """[(F-curve collection, adds onto the layers under it)] of the skeleton's keys: every NLA strip action's slot
    (animation layers), then the active action (once)."""
    ad = ob.animation_data
    if ad is None:
        return []
    out, seen = [], set()

    def add(action, slot, blend):
        bag = compat.channelbag(action, slot) if action is not None and slot is not None else None
        if bag is not None and bag.as_pointer() not in seen:
            seen.add(bag.as_pointer())
            out.append((bag.fcurves, blend not in (None, 'REPLACE')))

    for tr in ad.nla_tracks:
        for st in tr.strips:
            add(st.action, getattr(st, "action_slot", None), st.blend_type)
    add(ad.action, getattr(ad, "action_slot", None), getattr(ad, "action_blend_type", 'REPLACE'))
    return out


def _turn_keys(fc, scale, shift):
    if scale == 1.0 and shift == 0.0:
        return
    for k in fc.keyframe_points:
        for attr in ("co", "handle_left", "handle_right"):
            v = getattr(k, attr)
            setattr(k, attr, (v[0], scale * v[1] + shift))
    fc.update()


def _move(curves, path, change, values):
    """Move the curves of ``path`` in ``curves`` from each old component to its new one; ``values(fc, scale, shift)``
    turns each curve's values. Found first, then moved, so two curves can swap components."""
    found = [(fc, m) for m in change for fc in [curves.find(path, index=m[0])] if fc is not None]
    for fc, m in found:
        fc.array_index = m[1]
    for fc, m in found:
        values(fc, m[2], m[3])
    return bool(found)


def _value_map(fc, factor, offset):
    """Give a driven key curve (Maya numbers) the value map onto its bone component: stored = (value - offset) /
    factor (driven_key_channels.add_value_map)."""
    from .driven_key_channels import Chan, _value_map as current, add_value_map
    old = current(fc)
    if old is not None:
        fc.modifiers.remove(old)
    add_value_map(fc, Chan(None, "", -1, None, "", None, factor, offset))


def _driver_reads(ob, paths, after):
    """Point every Set Driven Key curve that reads one of the joint's moved channels at its new bone component, with
    the channel's new factor and offset (driven_key_channels.driver_expression)."""
    import bpy
    from .driven_key_channels import VAR, Chan, driver_expression, fcurve_map
    for coll in (bpy.data.objects, bpy.data.shape_keys, bpy.data.textures, bpy.data.materials, bpy.data.meshes,
                 bpy.data.armatures):
        for id_ in coll:
            ad = getattr(id_, "animation_data", None)
            for fc in (ad.drivers if ad is not None else ()):
                for var in fc.driver.variables:
                    if var.type != 'SINGLE_PROP':
                        continue
                    t = var.targets[0]
                    if t.id != ob:
                        continue
                    hit = paths.get(t.data_path)
                    if hit is None:
                        continue
                    kind, i, new_index = hit
                    path = t.data_path.rsplit("[", 1)[0]
                    t.data_path = f"{path}[{new_index}]"
                    if var.name != VAR or len(fc.driver.variables) != 1:
                        continue
                    _j, factor, offset = after[kind][i]
                    scale = fcurve_map(fc)[2]
                    expression = driver_expression(Chan(None, "", -1, None, "", None, factor, offset), scale)
                    fc.driver.type = 'AVERAGE' if expression is None else 'SCRIPTED'
                    if expression is not None:
                        fc.driver.expression = expression


def _old_rotate(before, e):
    """Maya Rotate (radians) a joint read from bone Euler values ``e`` before the edit (``channel_maps``, the reading
    of cb_nodes.joint_rotate: one component per axis when its axes lay on the bone's, else the turn about them)."""
    from mathutils import Euler, Vector
    aligned, a, mode, order = before["_ROT"]
    if aligned:
        return Vector([s * e[j] for j, s, _o in before["ROT"]])
    m = a.transposed() @ Euler(e, mode).to_matrix() @ a
    return Vector(m.to_euler(order))


def _mixed(before, after):
    """True when the joint's Rotate keys must be read again key by key: its Maya axes were or are off the bone's
    (cb_nodes.joint_rotate mixes the components there) and they changed."""
    old, new = before.get("_ROT"), after.get("_ROT")
    if old is None or new is None or (old[0] and new[0]):
        return False
    return old[2] != new[2] or any(abs(old[1][i][j] - new[1][i][j]) > TOL for i in range(3) for j in range(3))


def _rekey_rotate(pb, curves, path, before):
    """Rotate keys of a joint whose Maya axes are off its bone's: at every key time of its three bone curves the
    bone values that read the Maya Rotate it read before (cb_nodes.joint_rotation, nearest the previous key's), on
    all three curves. Between keys the turn blends the bone values, as for every such joint."""
    from ..ui import cb_nodes
    fcs = [curves.find(path, index=i) for i in range(3)]
    if not any(fcs):
        return False
    rest = pb.rotation_euler.copy()
    times = sorted({round(k.co.x, 4) for fc in fcs if fc is not None for k in fc.keyframe_points})
    values = []
    for t in times:
        e = [fc.evaluate(t) if fc is not None and len(fc.keyframe_points) else rest[i] for i, fc in enumerate(fcs)]
        values.append(_old_rotate(before, e))
    group = next((fc.group.name for fc in fcs if fc is not None and fc.group is not None), pb.name)
    picked = [None if fc is None else key_scope.key_picks(fc) for fc in fcs]
    for i in range(3):
        if fcs[i] is None:
            ensure = getattr(curves, "ensure", None)
            fcs[i] = ensure(path, index=i, group_name=group) if ensure is not None else curves.new(path, index=i)
    current = None
    for t, r in zip(times, values):
        current = cb_nodes.joint_rotation(pb, r, current)
        for i, fc in enumerate(fcs):
            fc.keyframe_points.insert(t, current[i], options={'FAST'})
    for fc, own in zip(fcs, picked):
        fc.update()
        key_scope.select_picks(fc, own)
    return True


def _mixed_translate(before, after):
    """True when the joint's Translate keys must be read again key by key: its Translate axes were or are off the
    bone's (cb_nodes.joint_translate mixes the location components there) and they or their origin changed."""
    old, new = before.get("_LOC"), after.get("_LOC")
    if old is None or new is None or (old[0] and new[0]):
        return False
    return (any(abs(old[1][i][j] - new[1][i][j]) > TOL for i in range(3) for j in range(3))
            or (old[2] - new[2]).length > TOL)


def _rekey_translate(pb, curves, path, before, after, adds):
    """Translate keys of a joint whose Translate axes are or were off its bone's: at every key time of its three
    location curves the bone location that reads the Maya Translate it read before, on all three curves (a layer
    that adds onto the ones under it: without the origin)."""
    fcs = [curves.find(path, index=i) for i in range(3)]
    if not any(fcs):
        return False
    _a0, a_old, c_old = before["_LOC"]
    _a1, a_new, c_new = after["_LOC"]
    if adds:
        c_old = c_new = Vector((0.0, 0.0, 0.0))
    back = a_new.inverted_safe()
    rest = pb.location.copy()
    times = sorted({round(k.co.x, 4) for fc in fcs if fc is not None for k in fc.keyframe_points})
    values = []
    for t in times:
        loc = Vector([fc.evaluate(t) if fc is not None and len(fc.keyframe_points) else rest[i]
                      for i, fc in enumerate(fcs)])
        values.append(back @ (a_old @ loc + c_old - c_new))
    group = next((fc.group.name for fc in fcs if fc is not None and fc.group is not None), pb.name)
    picked = [None if fc is None else key_scope.key_picks(fc) for fc in fcs]
    for i in range(3):
        if fcs[i] is None:
            ensure = getattr(curves, "ensure", None)
            fcs[i] = ensure(path, index=i, group_name=group) if ensure is not None else curves.new(path, index=i)
    for t, v in zip(times, values):
        for i, fc in enumerate(fcs):
            fc.keyframe_points.insert(t, v[i], options={'FAST'})
    for fc, own in zip(fcs, picked):
        fc.update()
        key_scope.select_picks(fc, own)
    return True


def keep_curves(pb, before):
    """Joint ``pb``'s keys, driven keys and the driven keys it drives after an edit of its rest: each Maya channel
    keeps its curves and their Maya values (``before`` = ``channel_maps`` before the edit; run with the joint's bone
    Euler mode already set for its Maya order). True when any moved."""
    after = channel_maps(pb)
    change = _changes(before, after)
    mixed = _mixed(before, after)
    mixed_loc = _mixed_translate(before, after)
    if not change and not mixed and not mixed_loc:
        return False
    ob = pb.id_data
    moved = False
    for curves, adds in _keyed_collections(ob):
        if mixed:
            moved |= _rekey_rotate(pb, curves, pb.path_from_id(PATHS["ROT"]), before)
        if mixed_loc:
            moved |= _rekey_translate(pb, curves, pb.path_from_id(PATHS["LOC"]), before, after, adds)
        for kind, m in change.items():
            if (mixed and kind == "ROT") or (mixed_loc and kind == "LOC"):
                continue
            values = (lambda fc, s, _b: _turn_keys(fc, s, 0.0)) if adds else _turn_keys
            moved |= _move(curves, pb.path_from_id(PATHS[kind]), m, values)
    ad = ob.animation_data
    if ad is not None:
        from .driven_key_channels import is_sdk
        for kind, m in change.items():
            def mapped(fc, _s, _b, kind=kind, m=m):
                if is_sdk(fc):
                    i = next(i for i, x in enumerate(m) if x[1] == fc.array_index)
                    _value_map(fc, after[kind][i][1], after[kind][i][2])
            moved |= _move(ad.drivers, pb.path_from_id(PATHS[kind]), m, mapped)
    reads = {}
    for kind, m in change.items():
        base = pb.path_from_id(PATHS[kind])
        for i, (old, new, _s, _b) in enumerate(m):
            reads[f"{base}[{old}]"] = (kind, i, new)
    _driver_reads(ob, reads, after)
    return moved
