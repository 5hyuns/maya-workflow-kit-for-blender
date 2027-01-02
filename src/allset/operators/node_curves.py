# SPDX-License-Identifier: GPL-3.0-or-later
"""One animation curve per attribute of a deformer node on several objects.

Maya: Deform > Lattice on pCube1 and pCube2 makes one ffd1, and a key on ffd1 Envelope makes one animation curve that
drives the node on both cubes. The Graph Editor shows that curve whether pCube1 or pCube2 is picked, and editing a key
on it (value, time, tangents, a deleted key, a muted curve) changes both cubes; Copy Selected copies that one curve.

The kit's node is one modifier of that name on each object (``deformers.node_modifiers``), and a Blender F-curve lives
on one object, so the node attribute's curve is a copy on each of them, all kept the same here: the keying entries
make every copy at once (``cb_values.input_curve_sets``), and after any edit of one copy (the Graph Editor, the Dope
Sheet, the Channel Box, a script command) ``sync`` gives the others that copy's keys and curve settings, or removes
them when it was removed. Deleting one of the objects leaves the copies on the others: the node keeps its animation
on the objects it still deforms. ``one_per_node`` makes a list of curves name each node attribute once (Copy Selected).
"""

import re

import bpy

from .. import compat, update_summary

_PATH = re.compile(r'^modifiers\["((?:[^"\\]|\\.)*)"\]')
_state = {}            # (handle pointer, modifier name, data path, index) -> {object pointer: signature or None}
_seeded = [False]
_busy = [False]


def _modifier_name(path):
    m = _PATH.match(path)
    return m.group(1).replace('\\"', '"').replace("\\\\", "\\") if m else None


def _node_of(ob, name):
    """(handle, [modifiers of the node]) when modifier ``name`` of ``ob`` is a kit deformer node on several
    objects, else (None, [])."""
    from . import deformers
    md = ob.modifiers.get(name) if hasattr(ob, "modifiers") else None
    if md is None or deformers.base_of(md) is None:
        return None, []
    handle = deformers.handle_of(md)
    if handle is None:
        return None, []
    mods = deformers.node_modifiers(md)
    return (handle, mods) if len(mods) > 1 else (None, [])


def _find(ob, path, index):
    fcs = compat.id_fcurve_collection(ob)
    return fcs.find(path, index=index) if fcs is not None else None


def _signature(fc):
    if fc is None:
        return None
    keys = tuple((tuple(kp.co), tuple(kp.handle_left), tuple(kp.handle_right), kp.interpolation, kp.easing, kp.type,
                  kp.handle_left_type, kp.handle_right_type, kp.back, kp.amplitude, kp.period)
                 for kp in fc.keyframe_points)
    cycles = tuple((m.mode_before, m.mode_after, m.cycles_before, m.cycles_after, m.mute)
                   for m in fc.modifiers if m.type == 'CYCLES')
    return keys, fc.mute, fc.extrapolation, cycles


def _copy(src, dst):
    """``dst`` gets ``src``'s keys and curve settings (its own key selection stays)."""
    from . import key_scope
    update_summary.wrote()
    own = key_scope.key_picks(dst)
    pts, out = src.keyframe_points, dst.keyframe_points
    if len(out) != len(pts):
        out.clear()
        out.add(len(pts))
    for a, b in zip(pts, out):
        b.handle_left_type, b.handle_right_type = a.handle_left_type, a.handle_right_type
        b.co, b.handle_left, b.handle_right = a.co, a.handle_left, a.handle_right
        b.interpolation, b.easing, b.type = a.interpolation, a.easing, a.type
        b.back, b.amplitude, b.period = a.back, a.amplitude, a.period
    key_scope.select_picks(dst, own)
    dst.mute, dst.extrapolation = src.mute, src.extrapolation       # no update(): the handles stay ``src``'s
    want = [m for m in src.modifiers if m.type == 'CYCLES']
    have = [m for m in dst.modifiers if m.type == 'CYCLES']
    for m in have[len(want):]:
        dst.modifiers.remove(m)
    for _i in range(len(have), len(want)):
        have.append(dst.modifiers.new('CYCLES'))
    for a, b in zip(want, have):
        b.mode_before, b.mode_after, b.cycles_before, b.cycles_after, b.mute = \
            a.mode_before, a.mode_after, a.cycles_before, a.cycles_after, a.mute


def _make(ob, path, index, src):
    """A copy of ``src`` on ``ob`` (made with Blender's keyframe insert, so the object gets an action and slot)."""
    if not len(src.keyframe_points):
        return None
    frame = src.keyframe_points[0].co.x
    from . import key_scope
    update_summary.wrote()
    try:
        try:
            made = ob.keyframe_insert(path, index=index, frame=frame)
        except TypeError:                          # not an array property: no index
            made = ob.keyframe_insert(path, frame=frame)
    except (TypeError, RuntimeError):
        return None
    if not made:
        return None
    fc = _find(ob, path, index)
    if fc is not None:
        _copy(src, fc)
        key_scope.select_picks(fc, None)
    return fc


def _remove(ob, fc):
    fcs = compat.id_fcurve_collection(ob)
    if fcs is not None and fc is not None:
        update_summary.wrote()
        fcs.remove(fc)


def _groups(objects):
    """{group key: [objects of the node]} of the node attribute curves on ``objects`` (and those already known for
    the nodes they hold, so a removed copy is seen)."""
    out = {}
    known = {}
    for gk in _state:
        known.setdefault(gk[:2], set()).add(gk[2:])
    for ob in objects:
        names = {_modifier_name(fc.data_path) for fc in compat.id_fcurves(ob)}
        names.update(name for _h, name in known if name in getattr(ob, "modifiers", {}))
        for name in names:
            if name is None:
                continue
            handle, mods = _node_of(ob, name)
            if handle is None:
                continue
            members = [m.id_data for m in mods]
            node = (handle.as_pointer(), name)
            paths = set(known.get(node, ()))
            for o in members:
                paths.update((fc.data_path, fc.array_index) for fc in compat.id_fcurves(o)
                             if _modifier_name(fc.data_path) == name)
            for path, index in paths:
                out.setdefault(node + (path, index), members)      # the first object looked at first
    return out


def _reconcile(gk, members):
    path, index = gk[2], gk[3]
    curves = [(ob, _find(ob, path, index)) for ob in members]
    now = {ob.as_pointer(): _signature(fc) for ob, fc in curves}
    old = _state.get(gk)
    if old is None:              # a curve the node did not have: made on one object (or more), every object gets it
        changed = [(ob, fc) for ob, fc in curves if fc is not None]
    else:
        changed = [(ob, fc) for ob, fc in curves if ob.as_pointer() in old and now[ob.as_pointer()] !=
                   old[ob.as_pointer()]]
    source = next((fc for _ob, fc in changed if fc is not None), None)
    if source is None and changed:                 # removed on an object: removed on every object
        for ob, fc in curves:
            _remove(ob, fc)
        _state.pop(gk, None)
        return
    if source is None:                             # unchanged: an object new to the node gets the curve
        source = next((fc for ob, fc in curves if fc is not None and (old is None or ob.as_pointer() in old)), None)
        if source is None:
            _state.pop(gk, None)
            return
    sig = _signature(source)
    for ob, fc in curves:
        if fc is source:
            continue
        if fc is None:
            _make(ob, path, index, source)
        elif now[ob.as_pointer()] != sig:
            _copy(source, fc)
    _state[gk] = {ob.as_pointer(): _signature(_find(ob, path, index)) for ob in members}


def _seed():
    """Remember every node attribute's copies as they are (a file just opened, an undo): nothing is changed until
    one of them is edited."""
    _state.clear()
    for gk, members in _groups(list(bpy.data.objects)).items():
        _state[gk] = {ob.as_pointer(): _signature(_find(ob, gk[2], gk[3])) for ob in members}
    _seeded[0] = True


def sync(objects=None):
    """The one rule of a node attribute's curve: the copies on the objects of ``objects``' deformer nodes (None: every
    object) follow the one that changed since the last call. Count of node attributes looked at."""
    if _busy[0]:
        return 0
    _busy[0] = True
    try:
        if not _seeded[0]:
            _seed()
            if objects is None:
                return 0
        groups = _groups(list(bpy.data.objects) if objects is None else objects)
        for gk, members in groups.items():
            _reconcile(gk, members)
        return len(groups)
    except ReferenceError:              # an object removed in the middle: look again on the next update
        _seeded[0] = False
        return 0
    finally:
        _busy[0] = False


def copies(fc):
    """Every copy of a node attribute's curve ``fc`` (``fc`` first); [fc] for any other curve."""
    ob = fc.id_data
    if isinstance(ob, bpy.types.Action):
        ob = next((o for o in bpy.data.objects
                   if o.animation_data is not None and o.animation_data.action == fc.id_data
                   and any(c == fc for c in compat.id_fcurves(o))), None)
    name = _modifier_name(fc.data_path) if ob is not None else None
    handle, mods = _node_of(ob, name) if name is not None else (None, [])
    if handle is None:
        return [fc]
    out = [fc]
    for md in mods:
        c = _find(md.id_data, fc.data_path, fc.array_index)
        if c is not None and c != fc:
            out.append(c)
    return out


def one_per_node(curves):
    """``curves`` with each node attribute's curve once (its first copy): Maya has one curve for it."""
    out, seen = [], set()
    for fc in curves:
        if fc.as_pointer() in seen:
            continue
        seen.update(c.as_pointer() for c in copies(fc))
        out.append(fc)
    return out


@bpy.app.handlers.persistent
def _on_update(_scene, depsgraph=None):
    if depsgraph is None or _busy[0]:
        return
    obs = []
    for u in update_summary.updates(depsgraph, _on_update):
        ob = u.id
        if isinstance(ob, bpy.types.Object):
            ob = ob.original
            if getattr(ob, "modifiers", None) and (ob.animation_data is not None or _state):
                obs.append(ob)
        elif isinstance(ob, bpy.types.Action):
            obs += [o for o in bpy.data.objects if o.animation_data is not None
                    and o.animation_data.action == ob.original and o.modifiers]
    if obs:
        sync(list(dict.fromkeys(obs)))


@bpy.app.handlers.persistent
def _on_load(*_args):
    _state.clear()
    _seeded[0] = False


_HANDLERS = (("depsgraph_update_post", _on_update), ("load_post", _on_load), ("undo_post", _on_load),
             ("redo_post", _on_load))


def register_handlers():
    for attr, fn in _HANDLERS:
        lst = getattr(bpy.app.handlers, attr)
        if fn not in lst:
            lst.append(fn)


def unregister_handlers():
    for attr, fn in _HANDLERS:
        lst = getattr(bpy.app.handlers, attr)
        if fn in lst:
            lst.remove(fn)
    _on_load()
