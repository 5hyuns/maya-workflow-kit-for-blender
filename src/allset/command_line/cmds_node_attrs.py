# SPDX-License-Identifier: GPL-3.0-or-later
"""maya.cmds look-alike: the attributes of the deformer nodes the Channel Box INPUTS shows (ffd1, bend1, cluster1,
deltaMush1, shrinkWrap1, wire1 ...; a skinCluster too), for getAttr, setAttr, setKeyframe, cutKey, keyframe, listAttr,
select, nodeType and objExists.

A node and its attributes are the Channel Box's: ``cb_inputs.input_node`` finds the node by the name listHistory and
the Attribute Editor give it, ``cb_inputs.input_channel`` gives the INPUTS row of an attribute (long or short name),
and every read, write and key goes through that row's owners (``cb_values``), so a node on two objects (one ffd1 on
pCube1 and pCube2) is one value with one curve on both, like Maya, and a key set by script is the key Channel Box Key
Selected sets on the row. Values are in the units the Channel Box shows (lengths in display units, angles in the
scene's rotation unit)."""

import math

import bpy

from .cmds_shim import _Flags, _flatten


def _inputs():
    from ..ui import cb_inputs
    return cb_inputs


def _values():
    from ..ui import cb_values
    return cb_values


def node(name):
    """(object, modifier) of the deformer node called ``name``, or None (an object of that name is the object)."""
    if not isinstance(name, str):
        return None
    short = name.rsplit("|", 1)[-1]
    if not short or "." in short or bpy.data.objects.get(short) is not None:
        return None
    return _inputs().input_node(short)


def channel(hit, attr, node_name):
    """The INPUTS channel key of ``attr`` on node ``hit``; an unknown attribute is an error like setAttr's."""
    ob, md = hit
    key = _inputs().input_channel(ob, md, str(attr))
    if key is None:
        raise ValueError(f"No attribute '{attr}' on {node_name}")
    return key


def plug(text):
    """(object, channel key, node name) of ``node.attr`` when the node is a deformer node, else None."""
    if not isinstance(text, str):
        return None
    node_name, dot, attr = text.rsplit("|", 1)[-1].partition(".")
    hit = node(node_name) if dot else None
    if hit is None:
        return None
    return hit[0], channel(hit, attr, node_name), node_name


def channels(hit):
    """Every attribute row of node ``hit`` as channel keys, in Channel Box order."""
    ob, md = hit
    return [_inputs().input_channel(ob, md, a) for a in _inputs().node_attrs(md)]


def keyable(hit):
    """[(name as listAttr -k writes it, channel key)] of node ``hit``'s keyable attributes, in Maya's listAttr -k order
    (``deformers.keyable_order``): what listAttr -k lists and what setKeyframe on the node, or with the node
    selected, keys. A row made not keyable (setAttr -k 0) is left out."""
    from ..operators import deformers
    from ..ui import cb_keys
    ob, md = hit
    out = []
    for text, a in deformers.keyable_order(md, _inputs().node_attrs(md)):
        key = _inputs().input_channel(ob, md, a)
        if cb_keys.is_keyable(ob, key):
            out.append((text, key))
    return out


def attr_names(hit, keys=None):
    out = []
    ob, md = hit
    for a in _inputs().node_attrs(md):
        if keys is None or _inputs().input_channel(ob, md, a) in keys:
            out.append(a)
    return out


# --- values ------------------------------------------------------------------------------------------------------

def _kind(ob, key):
    return _values().entry_kind(ob, key) or "NONE"


def to_maya(ob, key, value):
    """A Blender value of the row -> the number the Channel Box shows."""
    from ..ui import cb_entry
    kind = _kind(ob, key)
    if kind == "BOOL":
        return bool(value)
    if kind in ("INT", "ENUM"):
        return int(value)
    return float(cb_entry.to_display(value, kind, bpy.context.scene))


def to_blender(ob, key, value):
    """A Maya value (the Channel Box's units) -> the Blender value the row writes."""
    from ..ui import cb_entry
    kind = _kind(ob, key)
    if kind == "BOOL":
        return bool(value)
    if kind in ("INT", "ENUM"):
        return int(math.floor(float(value) + 0.5))
    return cb_entry.from_display(float(value), kind, bpy.context.scene)


def value(ob, key):
    return to_maya(ob, key, _values().get_value(ob, key))


def _value_at(ob, key, time):
    """The attribute's value at ``time`` (the scene evaluated there, then back at the current time)."""
    scene = bpy.context.scene
    now = scene.frame_current + scene.frame_subframe
    t = float(time)
    scene.frame_set(int(math.floor(t)), subframe=t - math.floor(t))
    try:
        return value(ob, key)
    finally:
        scene.frame_set(int(math.floor(now)), subframe=now - math.floor(now))


_TYPES = {"BOOL": "bool", "INT": "long", "ENUM": "enum", "LENGTH": "doubleLinear", "ROTATION": "doubleAngle"}


def get_attr(found, attr, kwargs):
    """getAttr on deformer node ``found`` (cmds_nodes.Node, kind 'DEFORMER')."""
    f = _Flags("getAttr", kwargs)
    lock = f.get("lock", "l", False)
    keyable = f.get("keyable", "k", False)
    in_cb = f.get("channelBox", "cb", False)
    typ = f.get("type", "typ", False)
    time = f.get("time", "t")
    f.get("asString", "asString", False)
    f.done()
    hit = (found.owner, found.data)
    key = channel(hit, attr, found.name)
    ob = found.owner
    if lock or keyable or in_cb:
        from ..ui import cb_keys
        locked, is_key, shown = cb_keys.channel_flags(ob, key)
        return locked if lock else is_key if keyable else shown
    if typ:
        return _TYPES.get(_kind(ob, key), "double")
    if time is not None:
        return _value_at(ob, key, time)
    return value(ob, key)


def set_attr(found, attr, values, kwargs):
    """setAttr on deformer node ``found``: the INPUTS row's value written like a value typed there (on every object
    of the node; Auto Key keys it when it has keys)."""
    f = _Flags("setAttr", kwargs)
    lock = f.get("lock", "l")
    keyable = f.get("keyable", "k")
    in_cb = f.get("channelBox", "cb")
    f.get("type", "typ")
    f.done()
    hit = (found.owner, found.data)
    key = channel(hit, attr, found.name)
    ob = found.owner
    if lock:
        raise RuntimeError(f"setAttr: '{found.name}.{attr}' of a deformer node can't be locked in Maya Workflow Kit")
    if keyable is not None or in_cb is not None:
        from ..ui import cb_keys
        cb_keys.set_channel_flags(ob, key, keyable=None if keyable is None else bool(keyable),
                                  channel_box=None if in_cb is None else bool(in_cb))
    values = list(_flatten(values))
    if not values:
        return None
    if len(values) != 1:
        raise ValueError(f"setAttr {found.name}.{attr}: expected 1 value(s), got {len(values)}")
    _check_limits(found, attr, values[0])
    if not _values().write_channel(ob, key, to_blender(ob, key, values[0])):
        raise RuntimeError(f"The attribute '{found.name}.{attr}' is locked or connected and cannot be modified.")
    from ..operators import auto_key
    auto_key.key_channels(ob, [key], bpy.context.scene)       # Auto Key: like a value typed in the Channel Box
    return None


def _check_limits(found, attr, v):
    """Maya: setAttr past a hard minimum / maximum is an error and the attribute keeps its value (a soft limit doesn't
    stop it)."""
    from ..operators import deformers
    lo, hi = deformers.hard_limits(found.data, str(attr))
    name = f"{found.name}.{deformers.long_name(found.data, str(attr))}"
    refuse_past_limits(name, v, lo, hi)


def refuse_past_limits(name, v, lo, hi):
    """The one setAttr limit check (deformer nodes and custom attributes): a number past the hard maximum / below the
    hard minimum raises Maya's error and the attribute keeps its value. ``name`` = ``node.attribute``."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return
    if hi is not None and v > hi:
        raise RuntimeError(f"setAttr: Cannot set the attribute '{name}' past its maximum value of {hi:g}.")
    if lo is not None and v < lo:
        raise RuntimeError(f"setAttr: Cannot set the attribute '{name}' below its minimum value of {lo:g}.")


def exists(found, attr):
    return _inputs().input_channel(found.owner, found.data, str(attr)) is not None


# --- listAttr --------------------------------------------------------------------------------------------------------

def listAttr(*args, **kwargs):
    """``listAttr ffd1`` / ``listAttr -k ffd1`` (-sn: short names): the deformer node's attributes the Channel Box
    INPUTS shows, in its order; with -k its keyable ones in Maya's order (``keyable``). ``listAttr -k polyCube1``: the
    polygon creation node's keyable attributes (``creation_keys.keyable_names``). Other nodes are not supported."""
    f = _Flags("listAttr", kwargs)
    keyable_only = f.get("keyable", "k", False)
    short = f.get("shortNames", "sn", False)
    f.get("scalar", "s", False)
    f.get("visible", "v", False)
    f.get("unlocked", "u", False)
    f.done()
    names = [str(n) for n in _flatten(args)]
    from ..operators import creation_keys, deformers, prim_history
    if not names:
        from .cmds_nodes import extra_selection
        names = [n for n in extra_selection() if node(n) is not None
                 or (keyable_only and creation_keys.node_object(n) is not None)]
        if not names:
            raise RuntimeError("listAttr: name a deformer node")
    out = []
    for n in names:
        hit = node(n)
        cob = creation_keys.node_object(n) if hit is None and keyable_only else None
        if cob is not None:
            ntype = prim_history.node_of(cob)[1]["type"]
            out += [a for a in creation_keys.keyable_names(ntype, short=short) if a not in out]
            continue
        if hit is None:
            raise RuntimeError(f"listAttr: '{n}' is not a deformer node; listAttr lists deformer node attributes in "
                               f"Maya Workflow Kit")
        got = [text for text, _key in keyable(hit)] if keyable_only else attr_names(hit)
        if short:
            got = [deformers.short_name(hit[1], a) for a in got]
        out += [a for a in got if a not in out]
    return out or None
