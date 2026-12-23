# SPDX-License-Identifier: GPL-3.0-or-later
"""maya.cmds look-alike: parentConstraint, pointConstraint, orientConstraint, scaleConstraint and aimConstraint.

The nodes are the ones Constrain > Parent / Point / Orient / Scale / Aim make (operators/constraint_nodes.py, one
model for every entry): the same node name ``<object>_<type>N``, weight attributes ``<target>W<i>`` and weighted
average, whichever entry made them. ``-q`` / ``-e`` / ``-rm`` / ``-w`` / ``-mo`` / ``-n``, target lists and weight
aliases read and write those nodes; ``delete_node`` removes a node and keeps the channels at their last value.
Re-exported by cmds_rig.py."""

import bpy
from mathutils import Vector

from .cmds_shim import _Flags, _flatten, _object, _selection, _view_layer
from .cmds_rig_common import CHANNELS


def _nodes():
    from ..operators import constraint_nodes
    return constraint_nodes


def _requested_keys(mtype, skip=(), skip_t=(), skip_r=()):
    out = set()
    for c in CHANNELS[mtype]:
        sk = set(skip) | set(skip_t if c == "t" else skip_r if c == "r" else ())
        out |= {c + a for a in "xyz" if a not in sk}
    return out


def _axes(value):
    if value in (None, False):
        return ()
    vals = value if isinstance(value, (list, tuple)) else [value]
    out = set()
    for v in vals:
        v = str(v).lower()
        if v == "none":
            continue
        out.add(v)
    return tuple(out)


def _up_helper(node, world_up, wut):
    """A hidden empty (no scene, fake user) whose Z axis is ``world_up``: the space an aim node's Track To runs in."""
    cn = _nodes()
    h = bpy.data.objects.get(cn.UP_PREFIX + node) or bpy.data.objects.new(cn.UP_PREFIX + node, None)
    h.use_fake_user = True
    h.rotation_mode = 'QUATERNION'
    w = Vector(world_up)
    h.rotation_quaternion = Vector((0.0, 0.0, 1.0)).rotation_difference(w.normalized() if w.length else w)
    h.matrix_world = h.matrix_basis.copy()
    h[cn.WUT] = wut
    return h


def _axis(v, what):
    from ..operators import rig_tools
    a = rig_tools.axis_of(v)
    if a is None:
        raise RuntimeError(f"aimConstraint: Blender aims along an axis: the {what} vector must be +-X, +-Y or +-Z")
    return a


def _make_aim(owner, node, target, aim, up, wu, wut):
    """The Blender constraint of a one-target aim node; returns it."""
    cons = owner.constraints
    _view_layer()
    a = _axis(aim, "aim")
    track = ("TRACK_" if a[1] > 0 else "TRACK_NEGATIVE_") + a[0]
    if wut == "none":
        con = cons.new('DAMPED_TRACK')
        con.track_axis = track
    else:
        u = _axis(up, "up")
        if u[1] < 0 or u[0] == a[0]:
            raise RuntimeError("aimConstraint: Blender's Track To needs an up vector along a positive axis other "
                               "than the aim vector's")
        con = cons.new('TRACK_TO')
        con.track_axis, con.up_axis, con.use_target_z = track, "UP_" + u[0], False
        con.owner_space = con.target_space = 'CUSTOM'
        con.space_object = _up_helper(node, wu, wut)
    con.target = target
    return con


def delete_node(name):
    """Delete a Maya constraint node (Maya: the channels keep their last value). True if it was one."""
    cn = _nodes()
    node = cn.find(name)
    if node is None:
        return False
    cn.delete(bpy.context, node)
    return True


def _resolve(mtype, names):
    """(constrained object, its ``mtype`` node or None, target objects) of a constraint command's objects."""
    cn = _nodes()
    if len(names) == 1:
        node = cn.find(names[0])
        if node is not None:
            return node.owner, node, []
        ob = _object(names[0])
        return ob, cn.node_of(ob, mtype), []
    obs = [_object(n) for n in names]
    return obs[-1], cn.node_of(obs[-1], mtype), obs[:-1]


def _vec(v, default):
    return [float(x) for x in (v if v is not None else default)]


def _query(cn, node, targets, f):
    tl, wal, weight, offset, aim, up, wu, wut, mo = f
    if tl:
        return cn.target_names(node)
    if wal:
        return cn.aliases(node)
    if weight:
        ws = cn.weights(node)
        if targets:
            picked = [ws[i] for i in (cn.index_of(node, t, "") for t in targets) if i is not None]
            return float(picked[0]) if len(picked) == 1 else [float(w) for w in picked]
        return [float(w) for w in ws]
    if offset:
        return [float(x) for x in cn.offset(node)]
    if node.type == "aimConstraint" and (aim or up or wu or wut):
        vals = cn.aim_values(node)
        return vals["aim"] if aim else vals["up"] if up else vals["wu"] if wu else vals["wut"]
    if mo:
        return bool(cn.keeps_offset(node))
    return node.name


def _constrain(mtype, args, kwargs):
    f = _Flags(mtype, kwargs)
    query = f.get("query", "q", False)
    edit = f.get("edit", "e", False)
    remove = f.get("remove", "rm", False)
    mo = f.get("maintainOffset", "mo", False)
    weight = f.get("weight", "w")
    name = f.get("name", "n")
    tl = f.get("targetList", "tl", False)
    wal = f.get("weightAliasList", "wal", False)
    offset = f.get("offset", "o")
    skip = _axes(f.get("skip", "sk"))
    skip_t = _axes(f.get("skipTranslate", "st")) if mtype == "parentConstraint" else ()
    skip_r = _axes(f.get("skipRotate", "sr")) if mtype == "parentConstraint" else ()
    aim = f.get("aimVector", "aim") if mtype == "aimConstraint" else None
    up = f.get("upVector", "u") if mtype == "aimConstraint" else None
    wu = f.get("worldUpVector", "wu") if mtype == "aimConstraint" else None
    wut = f.get("worldUpType", "wut") if mtype == "aimConstraint" else None
    f.get("layer", "l")
    f.done()
    names = [str(n) for n in _flatten(args)] or [o.name for o in _selection()]
    if not names:
        raise RuntimeError(f"{mtype}: Nothing selected")
    cn = _nodes()
    context = bpy.context
    owner, node, targets = _resolve(mtype, names)

    if query:
        if node is None:
            return None
        _view_layer()
        return _query(cn, node, targets, (tl, wal, weight, offset, aim, up, wu, wut, mo))

    if remove:
        if node is None:
            raise RuntimeError(f"{mtype}: {owner.name} has no {mtype}")
        name_ = node.name
        left = cn.remove_targets(context, node, [(t, "") for t in targets])
        _view_layer()
        return None if left is None else [name_]

    if edit:
        if node is None:
            raise RuntimeError(f"{mtype}: {owner.name} has no {mtype}")
        if weight is not None:
            picked = [cn.index_of(node, t, "") for t in targets] if targets else range(len(cn.targets(node)))
            for i in picked:
                if i is not None:
                    cn.set_weight(node, i, weight)
        _view_layer()
        return [node.name]

    if not targets:
        raise RuntimeError(f"{mtype}: Select the target(s) and then the object to constrain")
    if mo and mtype == "aimConstraint":
        raise RuntimeError("aimConstraint -maintainOffset is not supported in Maya Workflow Kit")
    for t in targets:
        if t is owner:
            raise RuntimeError(f"{mtype}: an object can't constrain itself")
    skip_by = {"t": tuple(set(skip) | set(skip_t)), "r": tuple(set(skip) | set(skip_r)), "s": tuple(skip)}
    # a channel a driver sets: the command refuses it (the Constrain menu doesn't check drivers)
    driven = cn.requested_keys(mtype, skip_by) & cn.driven_keys(owner)
    if driven:
        raise cn.AlreadyConnected(owner, mtype, sorted(driven)[0])
    # Maya's rule of every entry (operators/constraint_nodes.may_add): channels another constraint drives raise
    # "Object is already connected.", the same type again adds to the node
    node = cn.may_add(owner, mtype, skip_by)
    w = 1.0 if weight is None else float(weight)
    _view_layer()
    if mtype == "aimConstraint":
        if len(targets) > 1 or node is not None:
            if node is not None and all(cn.index_of(node, t, "") is not None for t in targets):
                return [node.name]
            raise RuntimeError("aimConstraint with more than one target is not supported in Maya Workflow Kit")
        wut_ = str(wut or "vector").lower()
        if wut_ not in ("vector", "none", "scene"):
            raise RuntimeError(f"aimConstraint: world up type '{wut}' is not supported in Maya Workflow Kit")
        wu_ = [0.0, 1.0, 0.0] if wut_ == "scene" else _vec(wu, (0, 1, 0))
        node_name = cn.new_name(owner, mtype, name)
        con = _make_aim(owner, node_name, targets[0], _vec(aim, (1, 0, 0)), _vec(up, (0, 1, 0)), wu_, wut_)
        con.name = node_name
        cn.remember(owner, con, node_name)
        if w != 1.0:
            from ..operators import constrain_multi
            constrain_multi.set_weight(con, w, owner)
        _view_layer()
        return [node_name]
    node = cn.constrain(context, owner, [(t, "") for t in targets], mtype, bool(mo), w, name=name, skip=skip_by)
    _view_layer()
    return [node.name]


def parentConstraint(*args, **kwargs):
    """``parentConstraint target... object``: the object follows the targets' translate / rotate.
    Returns ['<object>_parentConstraintN']; ``-q`` / ``-e`` / ``-rm`` / ``-w`` / ``-mo`` / ``-n`` like Maya."""
    return _constrain("parentConstraint", args, kwargs)


def pointConstraint(*args, **kwargs):
    """``pointConstraint``: the object's pivot on the targets' weighted pivot."""
    return _constrain("pointConstraint", args, kwargs)


def orientConstraint(*args, **kwargs):
    """``orientConstraint``: the targets' world rotation (with ``-mo`` the offset as a rotation)."""
    return _constrain("orientConstraint", args, kwargs)


def scaleConstraint(*args, **kwargs):
    """``scaleConstraint``: the targets' scale."""
    return _constrain("scaleConstraint", args, kwargs)


def aimConstraint(*args, **kwargs):
    """``aimConstraint``: the aim vector at the target, the up vector towards the world up vector (defaults
    like Maya: aim 1 0 0, up 0 1 0, world up type vector 0 1 0)."""
    return _constrain("aimConstraint", args, kwargs)
