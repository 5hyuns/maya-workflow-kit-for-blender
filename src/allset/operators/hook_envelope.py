# SPDX-License-Identifier: GPL-3.0-or-later
"""Envelope of a cluster / softMod on a mesh, and softMod Falloff Radius.

Envelope: like every Maya deformer it takes -2..2, and each point moves by Envelope x its weight x the full offset
of the handle (1.5 goes half as far again, -0.5 the other way). The node stays a Hook modifier (its handle, weights,
centre, radius and falloff curve are the Hook's own, with strength 1). Two small Geometry Nodes modifiers go with
it: ``<node>Rest`` right before it keeps where the points were, ``<node>Envelope`` right after it moves each point
from there by Envelope x what the Hook moved it. The value is held on the handle (``allset_envelope``), so a key on
Envelope is one animation curve for the node; a driver gives it to the Envelope modifier on each deformed object.
A node made by earlier versions with animated strength, or on a lattice / curve / surface, has no such modifiers:
its Envelope is the Hook's strength (0..1).

Falloff Radius: any value; a negative radius acts as its size, 0 moves no point.

``get`` / ``set_`` / ``radius_get`` / ``radius_set`` are the one way every entry (Channel Box, Attribute Editor,
script commands) reads and writes them.
"""

import bpy

from .. import compat
from .wire_deformer import _B

REST_GROUP = ".Allset Envelope Rest"   # leading dot: hidden in node menus
GROUP = ".Allset Envelope"
VERSION_PROP = "allset_envelope_version"
VERSION = 1
PROP = "allset_envelope"               # on the handle: the node's Envelope
NEGATIVE = "allset_falloff_negative"   # on the handle: softMod Falloff Radius was given below 0
REST_ATTR = "allset_envelope_rest"     # the points before the Hook, between the two modifiers
REST, POST = "Rest", "Envelope"        # name suffixes of the two modifiers
LIMITS = (-2.0, 2.0)


def _new_group(name):
    ng = bpy.data.node_groups.get(name)
    if ng is not None and ng.bl_idname == 'GeometryNodeTree' and ng.get(VERSION_PROP) == VERSION:
        return ng, False
    if ng is not None:
        ng.name = name + ".old"
    ng = bpy.data.node_groups.new(name, 'GeometryNodeTree')
    ng[VERSION_PROP] = VERSION
    ng.interface.new_socket("Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
    return ng, True


def rest_group():
    ng, new = _new_group(REST_GROUP)
    if not new:
        return ng
    ng.interface.new_socket("Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
    b = _B(ng)
    gin, gout = b.node("NodeGroupInput"), b.node("NodeGroupOutput")
    store = b.node("GeometryNodeStoreNamedAttribute", data_type='FLOAT_VECTOR', domain='POINT')
    store.inputs["Name"].default_value = REST_ATTR
    b.link(gin.outputs[0], store.inputs["Geometry"])
    b.link(b.node("GeometryNodeInputPosition").outputs[0], store.inputs["Value"])
    b.link(store.outputs[0], gout.inputs[0])
    return ng


def group():
    ng, new = _new_group(GROUP)
    if not new:
        return ng
    s = ng.interface.new_socket("Envelope", in_out='INPUT', socket_type='NodeSocketFloat')
    s.default_value = 1.0
    s.min_value, s.max_value = LIMITS
    ng.interface.new_socket("Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
    b = _B(ng)
    gin, gout = b.node("NodeGroupInput"), b.node("NodeGroupOutput")
    rest = b.node("GeometryNodeInputNamedAttribute", data_type='FLOAT_VECTOR')
    rest.inputs["Name"].default_value = REST_ATTR
    at = rest.outputs["Attribute"]
    p = b.node("GeometryNodeInputPosition").outputs[0]
    # where the point was + Envelope x what the Hook moved it
    end = b.vmath('ADD', at, b.vmath('SCALE', b.vmath('SUBTRACT', p, at), scale=gin.outputs["Envelope"]))
    sp = b.node("GeometryNodeSetPosition")
    b.link(gin.outputs["Geometry"], sp.inputs["Geometry"])
    b.link(rest.outputs["Exists"], sp.inputs["Selection"])
    b.link(end, sp.inputs["Position"])
    rm = b.node("GeometryNodeRemoveAttribute")
    rm.inputs["Name"].default_value = REST_ATTR
    b.link(sp.outputs["Geometry"], rm.inputs["Geometry"])
    b.link(rm.outputs[0], gout.inputs[0])
    return ng


def _group_is(md, name):
    ng = md.node_group
    return ng is not None and (ng.name == name or ng.name.startswith(name + "."))


def is_part(md):
    """``md`` is the ``<node>Rest`` or ``<node>Envelope`` modifier of a cluster / softMod (part of that node)."""
    if md.type != 'NODES':
        return False
    return (md.name.endswith(REST) and _group_is(md, REST_GROUP)) or (md.name.endswith(POST) and _group_is(md, GROUP))


def parts(md):
    """(``<node>Rest``, ``<node>Envelope``) of Hook ``md`` on its object (None where missing)."""
    mods = md.id_data.modifiers
    rest, post = mods.get(md.name + REST), mods.get(md.name + POST)
    return (rest if rest is not None and is_part(rest) else None,
            post if post is not None and is_part(post) else None)


def has_parts(md):
    return md.type == 'HOOK' and md.object is not None and all(m is not None for m in parts(md))


def _input_key(post):
    item = post.node_group.interface.items_tree.get("Envelope")
    return item.identifier if item is not None else None


def _move(ob, name, index):
    with bpy.context.temp_override(object=ob, active_object=ob):
        bpy.ops.object.modifier_move_to_index(modifier=name, index=index)


def place_parts(md):
    """Put ``<node>Rest`` right before Hook ``md`` and ``<node>Envelope`` right after it (after a reorder)."""
    ob, mods = md.id_data, md.id_data.modifiers
    rest, post = parts(md)
    if rest is not None:
        r, m = mods.find(rest.name), mods.find(md.name)
        want = m - 1 if r < m else m
        if r != want:
            _move(ob, rest.name, want)
    if post is not None:
        p, m = mods.find(post.name), mods.find(md.name)
        want = m + 1 if p > m else m
        if p != want:
            _move(ob, post.name, want)


def _after_parts(md):
    """Blender puts a new Hook before the first modifier that doesn't need the original points, which the Envelope
    modifiers of a cluster made earlier are: move ``md`` past those nodes, so it acts after them as before."""
    ob, mods = md.id_data, md.id_data.modifiers
    i = mods.find(md.name)
    j = i + 1
    while j < len(mods) and is_part(mods[j]) and mods[j].name.endswith(REST):
        node = mods.get(mods[j].name[:-len(REST)])
        post = mods.get(node.name + POST) if node is not None else None
        if post is None:
            break
        j = mods.find(post.name) + 1
    if j - 1 > i:
        _move(ob, md.name, j - 1)


def add_parts(md, value=1.0):
    """Give Hook ``md`` (a cluster / softMod on a mesh) its Envelope modifiers, Envelope ``value`` (the handle's
    value when it has one already: one node on several objects); the Hook's strength becomes 1. False when it can't
    have them (not a mesh, no handle)."""
    ob, handle = md.id_data, md.object
    if ob.type != 'MESH' or handle is None:
        return False
    if has_parts(md):
        return True
    _after_parts(md)
    rest = ob.modifiers.new(md.name + REST, 'NODES')
    rest.node_group = rest_group()
    post = ob.modifiers.new(md.name + POST, 'NODES')
    post.node_group = group()
    for m in (rest, post):
        m.show_in_editmode = md.show_in_editmode
        m.show_expanded = False
    place_parts(md)
    md.strength = 0.0 if _radius_zero(md) else 1.0
    if PROP not in handle:             # before the driver reads it
        handle[PROP] = float(value)
        handle.id_properties_ui(PROP).update(min=LIMITS[0], max=LIMITS[1], soft_min=0.0, soft_max=1.0)
    head, _dot, prop = compat.gn_input_path(_input_key(post)).rpartition(".")
    fc = (post.path_resolve(head) if head else post).driver_add(prop)
    d = fc.driver
    d.type = 'AVERAGE'
    while d.variables:
        d.variables.remove(d.variables[0])
    v = d.variables.new()
    v.name = "envelope"
    v.type = 'SINGLE_PROP'
    v.targets[0].id = handle
    v.targets[0].data_path = f'["{PROP}"]'
    for m in list(fc.modifiers):
        fc.modifiers.remove(m)
    d.is_valid = True
    _write(md, handle[PROP])
    return True


def refresh(md):
    """Mark the Envelope driver of Hook ``md`` valid again (one checked while the object was in Edit Mode can be left
    marked invalid) and give the Envelope modifier the value."""
    _rest, post = parts(md)
    ad = md.id_data.animation_data
    if post is None or ad is None:
        return
    for fc in ad.drivers:
        if fc.data_path.startswith(post.path_from_id()):
            fc.driver.is_valid = True
    if md.object is not None and PROP in md.object:
        _write(md, md.object[PROP])


def _write(md, value):
    _rest, post = parts(md)
    if post is not None:
        compat.gn_input_set(post, _input_key(post), float(value))
    md.id_data.update_tag()


def _strength_animated(md):
    ad = md.id_data.animation_data
    if ad is None:
        return False
    p = md.path_from_id("strength")
    if ad.drivers.find(p) is not None:
        return True
    return any(fc.data_path == p for fc in compat.id_fcurves(md.id_data))


def get(md):
    """The Envelope of cluster / softMod ``md``."""
    if has_parts(md):
        return float(md.object.get(PROP, 1.0))
    return md.strength


def set_(md, value):
    """Write the Envelope of cluster / softMod ``md`` (held to -2..2; a node with no Envelope modifiers holds 0..1 in
    its strength). A node made by earlier versions on a mesh gets its modifiers here, unless its strength is
    animated."""
    value = max(LIMITS[0], min(LIMITS[1], float(value)))
    if not has_parts(md) and not _strength_animated(md):
        add_parts(md, md.strength)
    if not has_parts(md):
        md.strength = max(0.0, min(1.0, value))
        return
    handle = md.object
    handle[PROP] = value
    handle.update_tag()
    refresh(md)


def path(md):
    """The data path, on Hook ``md``, of what a key on Envelope animates."""
    return f'object["{PROP}"]' if has_parts(md) else "strength"


# --- softMod Falloff Radius ---------------------------------------------------------------------------------------

def _radius_zero(md):
    return md.falloff_type != 'NONE' and md.falloff_radius <= 0.0 and md.name.startswith("softMod")


def radius_get(md):
    """softMod Falloff Radius of ``md`` in Blender units (negative when it was given so)."""
    h = md.object
    neg = h is not None and bool(h.get(NEGATIVE, False))
    return -md.falloff_radius if neg else md.falloff_radius


def radius_set(md, value):
    """Write softMod Falloff Radius: the falloff takes its size; 0 moves no point (the Hook's strength 0, a node
    whose Envelope is its strength keeps it)."""
    value = float(value)
    h = md.object
    if h is not None:
        if value < 0.0:
            h[NEGATIVE] = True
        elif NEGATIVE in h:
            del h[NEGATIVE]
    md.falloff_radius = abs(value)
    if not has_parts(md) and not _strength_animated(md):
        add_parts(md, md.strength)
    if has_parts(md):
        md.strength = 0.0 if abs(value) <= 0.0 else 1.0
    md.id_data.update_tag()
