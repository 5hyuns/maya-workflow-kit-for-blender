# SPDX-License-Identifier: GPL-3.0-or-later
"""Envelope of a cluster / softMod, and softMod Falloff Radius.

Envelope: like every Maya deformer it takes -2..2.
- cluster: with f = Envelope x the point's weight, the point takes f of the handle's move, f of its turn (the angle
  about the one axis of the turn: a handle turned 40 degrees turns the point 20 at 0.5 and 60 at 1.5) and
  1 + (Scale - 1) x f of its scale, about the handle (``cluster_matrix``).
- softMod: each point moves by Envelope x its weight x its full offset, on a straight line.

The node stays a Hook modifier (its handle, weights, centre, radius and falloff curve are the Hook's own). What goes
with it:
- on a mesh, two small Geometry Nodes modifiers: ``<node>Rest`` right before the Hook (strength 1) keeps where the
  points were, ``<node>Envelope`` right after it puts each point where Envelope takes it. A cluster made by earlier
  versions keeps its own ``<node>Envelope`` group, which moves the points on straight lines.
- on a curve, surface or lattice (no weights there), a second Hook ``<node>Envelope`` right after the first. The
  first one's strength is driven by Envelope and gives the points as long as it can: Envelope 0..1 and a handle that
  is not turned, or Envelope 1. Otherwise the second gives them, with the matrix the handler ``sync_all`` works out.

The value is held on the handle (``allset_envelope``), so a key on Envelope is one animation curve for the node; a
driver gives it to the modifiers on each deformed object. A node made by earlier versions with animated strength has
no such modifiers: its Envelope is the Hook's strength (0..1).

Falloff Radius: any value; a negative radius acts as its size, 0 moves no point.

``get`` / ``set_`` / ``radius_get`` / ``radius_set`` are the one way every entry (Channel Box, Attribute Editor,
script commands) reads and writes them.
"""

import re

import bpy
from mathutils import Matrix, Quaternion, Vector

from .. import compat
from .frame_state import now, tag
from .wire_deformer import _B

REST_GROUP = ".Allset Envelope Rest"   # leading dot: hidden in node menus
GROUP = ".Allset Envelope"             # softMod (and clusters made by earlier versions)
CLUSTER_GROUP = ".Allset Cluster Envelope"
VERSION_PROP = "allset_envelope_version"
VERSION = 1
PROP = "allset_envelope"               # on the handle: the node's Envelope
NEGATIVE = "allset_falloff_negative"   # on the handle: softMod Falloff Radius was given below 0
REST_ATTR = "allset_envelope_rest"     # the points before the Hook, between the two modifiers
REST, POST = "Rest", "Envelope"        # name suffixes of the two modifiers
LIMITS = (-2.0, 2.0)
POINT_TYPES = ('CURVE', 'SURFACE', 'LATTICE')     # deformed by a second Hook
_ROWS = ("Bind X", "Bind Y", "Bind Z", "Bind Offset")      # inputs: the Hook's matrix_inverse
_HANDLE, _MIRROR, _WEIGHTS = "Handle", "Mirror", "Weights"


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


def _affine(b, x, y, z, offset=None):
    """The matrix with rows ``x`` / ``y`` / ``z`` (vector sockets) and translation ``offset`` (a vector socket)."""
    m = b.node("FunctionNodeCombineMatrix")
    for row, v in enumerate((x, y, z), 1):
        sep = b.node("ShaderNodeSeparateXYZ")
        b.link(v, sep.inputs[0])
        for col in range(3):
            b.link(sep.outputs[col], m.inputs[f"Column {col + 1} Row {row}"])
    if offset is not None:
        sep = b.node("ShaderNodeSeparateXYZ")
        b.link(offset, sep.inputs[0])
        for row in range(3):
            b.link(sep.outputs[row], m.inputs[f"Column 4 Row {row + 1}"])
    return m.outputs[0]


def _by(b, kind, a, second, first="Vector", other="Transform"):
    n = b.node(kind)
    b.link(a, n.inputs[first])
    b.link(second, n.inputs[other])
    return n.outputs[0]


def _product(b, m, n):
    k = b.node("FunctionNodeMatrixMultiply")
    b.link(m, k.inputs[0])
    b.link(n, k.inputs[1])
    return k.outputs[0]


def cluster_group():
    """``cluster_matrix`` for every point of a mesh, f = Envelope x the point's weight."""
    ng, new = _new_group(CLUSTER_GROUP)
    if not new:
        return ng
    s = ng.interface.new_socket("Envelope", in_out='INPUT', socket_type='NodeSocketFloat')
    s.default_value = 1.0
    s.min_value, s.max_value = LIMITS
    ng.interface.new_socket(_HANDLE, in_out='INPUT', socket_type='NodeSocketObject')
    ng.interface.new_socket(_WEIGHTS, in_out='INPUT', socket_type='NodeSocketString')
    for name in _ROWS:
        ng.interface.new_socket(name, in_out='INPUT', socket_type='NodeSocketVector')
    ng.interface.new_socket(_MIRROR, in_out='INPUT', socket_type='NodeSocketVector').default_value = (1.0, 1.0, 1.0)
    ng.interface.new_socket("Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
    b = _B(ng)
    gin, gout = b.node("NodeGroupInput"), b.node("NodeGroupOutput")
    rest = b.node("GeometryNodeInputNamedAttribute", data_type='FLOAT_VECTOR')
    rest.inputs["Name"].default_value = REST_ATTR
    at = rest.outputs["Attribute"]
    moved = b.vmath('SUBTRACT', b.node("GeometryNodeInputPosition").outputs[0], at)      # by the Hook
    bind = _affine(b, *(gin.outputs[n] for n in _ROWS))
    unbind = b.node("FunctionNodeInvertMatrix")
    b.link(bind, unbind.inputs[0])
    info = b.node("GeometryNodeObjectInfo", transform_space='RELATIVE')
    b.link(gin.outputs[_HANDLE], info.inputs["Object"])
    # the handle's own move / turn / scale since the bind
    own = _product(b, bind, info.outputs["Transform"])
    parts_ = b.node("FunctionNodeSeparateTransform")
    flip = b.node("FunctionNodeCombineTransform")       # a mirrored axis: taken as scale, not as a turn
    b.link(gin.outputs[_MIRROR], flip.inputs["Scale"])
    b.link(_product(b, own, flip.outputs[0]), parts_.inputs[0])
    scale = b.vmath('MULTIPLY', parts_.outputs["Scale"], gin.outputs[_MIRROR])
    turn = parts_.outputs["Rotation"]
    q = _by(b, "FunctionNodeTransformPoint", at, bind)
    full = _by(b, "FunctionNodeTransformPoint", q, own)
    # the weight: the vertex group; without it (renamed) how far of the full way the Hook took the point
    way = b.vmath('SUBTRACT', _by(b, "FunctionNodeTransformPoint", full, unbind.outputs[0]), at)
    seen = b.math('DIVIDE', b.vmath('DOT_PRODUCT', moved, way, out="Value"),
                  b.vmath('DOT_PRODUCT', way, way, out="Value"), clamp=True)
    group_ = b.node("GeometryNodeInputNamedAttribute", data_type='FLOAT')
    b.link(gin.outputs[_WEIGHTS], group_.inputs["Name"])
    weight = b.node("GeometryNodeSwitch", input_type='FLOAT')
    b.link(group_.outputs["Exists"], weight.inputs["Switch"])
    b.link(seen, weight.inputs["False"])
    b.link(group_.outputs["Attribute"], weight.inputs["True"])
    f = b.math('MULTIPLY', gin.outputs["Envelope"], weight.outputs[0])
    # f of the turn and of the scale
    aa = b.node("FunctionNodeRotationToAxisAngle")
    b.link(turn, aa.inputs[0])
    some = b.node("FunctionNodeAxisAngleToRotation")
    b.link(aa.outputs["Axis"], some.inputs["Axis"])
    b.link(b.math('MULTIPLY', aa.outputs["Angle"], f), some.inputs["Angle"])
    grown = b.vmath('ADD', q, b.vmath('SCALE', b.vmath('SUBTRACT', b.vmath('MULTIPLY', q, scale), q), scale=f))
    new_q = _by(b, "FunctionNodeRotateVector", grown, some.outputs[0], other="Rotation")
    # f of the move, and of what a move, a turn and a scale can't give (the shear of a scaled parent)
    plain = _by(b, "FunctionNodeRotateVector", b.vmath('MULTIPLY', q, scale), turn, other="Rotation")
    new_q = b.vmath('ADD', new_q, b.vmath('SCALE', b.vmath('SUBTRACT', full, plain), scale=f))
    end = _by(b, "FunctionNodeTransformPoint", new_q, unbind.outputs[0])
    # a Hook that moved no point (switched off, or its handle at rest): the points stay
    sp = b.node("GeometryNodeSetPosition")
    stat = b.node("GeometryNodeAttributeStatistic", data_type='FLOAT', domain='POINT')
    b.link(gin.outputs["Geometry"], stat.inputs["Geometry"])
    b.link(b.vmath('LENGTH', moved, out="Value"), stat.inputs["Attribute"])
    on = b.node("GeometryNodeSwitch", input_type='VECTOR')
    b.link(b.math('GREATER_THAN', stat.outputs["Max"], 0.0), on.inputs["Switch"])
    b.link(at, on.inputs["False"])
    b.link(end, on.inputs["True"])
    b.link(gin.outputs["Geometry"], sp.inputs["Geometry"])
    b.link(rest.outputs["Exists"], sp.inputs["Selection"])
    b.link(on.outputs[0], sp.inputs["Position"])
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
    if md.type == 'HOOK':
        if md.id_data.type not in POINT_TYPES or not md.name.endswith(POST):
            return False
        first = md.id_data.modifiers.get(md.name[:-len(POST)])
        return first is not None and (re.match(r"^cluster\d+$", first.name) is not None or _pair_of(md) == first)
    if md.type != 'NODES':
        return False
    return (md.name.endswith(REST) and _group_is(md, REST_GROUP)) or (
        md.name.endswith(POST) and (_group_is(md, GROUP) or _group_is(md, CLUSTER_GROUP)))


def _pair_of(post):
    """The Hook whose strength reads the second Hook ``post``: this holds when either gets another name."""
    ob = post.id_data
    ad = ob.animation_data
    if ad is None:
        return None
    at = post.path_from_id("strength")
    for md in ob.modifiers:
        if md.type == 'HOOK' and md != post:
            fc = ad.drivers.find(md.path_from_id("strength"))
            if fc is not None and any(v.targets[0].id == ob and v.targets[0].data_path == at
                                      for v in fc.driver.variables):
                return md
    return None


def _follow_names(ob):
    """A cluster renamed in Blender's modifier panel: its second Hook takes the new name."""
    for post in [m for m in ob.modifiers if m.type == 'HOOK' and m.name.endswith(POST) and not is_part(m)]:
        md = _pair_of(post)
        if md is not None:
            from .. import update_summary
            update_summary.wrote()
            post.name = md.name + POST


def parts(md):
    """(``<node>Rest``, ``<node>Envelope``) of Hook ``md`` on its object (None where missing)."""
    mods = md.id_data.modifiers
    rest, post = mods.get(md.name + REST), mods.get(md.name + POST)
    return (rest if rest is not None and is_part(rest) else None,
            post if post is not None and is_part(post) else None)


def has_parts(md):
    if md.type != 'HOOK' or md.object is None:
        return False
    rest, post = parts(md)
    return post is not None and (rest is not None or post.type == 'HOOK')


def _input_key(post, name="Envelope"):
    item = post.node_group.interface.items_tree.get(name)
    return item.identifier if item is not None else None


def _hold(handle, value):
    """The node's Envelope on its handle (kept when the handle has one: one node on several objects)."""
    if PROP not in handle:
        handle[PROP] = float(value)
        handle.id_properties_ui(PROP).update(min=LIMITS[0], max=LIMITS[1], soft_min=0.0, soft_max=1.0)


def _drive(owner, prop, index, expression, **variables):
    """Drive ``owner``'s ``prop`` by ``variables`` ({name: (ID, data path)}); no expression = the one variable."""
    fc = owner.driver_add(prop, index) if index >= 0 else owner.driver_add(prop)
    d = fc.driver
    while d.variables:
        d.variables.remove(d.variables[0])
    for name, (id_, path_) in variables.items():
        v = d.variables.new()
        v.name = name
        v.type = 'SINGLE_PROP'
        v.targets[0].id = id_
        v.targets[0].data_path = path_
    d.type = 'SCRIPTED' if expression else 'AVERAGE'
    if expression:
        d.expression = expression
    for m in list(fc.modifiers):
        fc.modifiers.remove(m)
    d.is_valid = True


def _drive_input(post, name, index, expression, **variables):
    head, _dot, prop = compat.gn_input_path(_input_key(post, name)).rpartition(".")
    _drive(post.path_resolve(head) if head else post, prop, index, expression, **variables)


def add_parts(md, value=1.0):
    """Give Hook ``md`` (a cluster / softMod on a mesh, a cluster on a curve / surface / lattice) its Envelope
    modifiers, Envelope ``value`` (the handle's value when it has one already: one node on several objects). False
    when it can't have them (no handle)."""
    ob, handle = md.id_data, md.object
    if ob.type not in ('MESH', *POINT_TYPES) or handle is None:
        return False
    if has_parts(md):
        return True
    if ob.type in POINT_TYPES:
        return _add_hook(md, value)
    cluster = not md.name.startswith("softMod")
    rest = ob.modifiers.new(md.name + REST, 'NODES')
    rest.node_group = rest_group()
    post = ob.modifiers.new(md.name + POST, 'NODES')
    post.node_group = cluster_group() if cluster else group()
    for m in (rest, post):
        m.show_in_editmode = md.show_in_editmode
        m.show_expanded = False
    from . import deformer_order
    deformer_order.tidy(ob)            # <node>Rest right before the Hook, <node>Envelope right after it
    md.strength = 0.0 if _radius_zero(md) else 1.0
    _hold(handle, value)               # before the driver reads it
    _drive_input(post, "Envelope", -1, "", envelope=(handle, f'["{PROP}"]'))
    if cluster:
        compat.gn_input_set(post, _input_key(post, _HANDLE), handle)
        for i in range(3):
            _drive_input(post, _MIRROR, i, "-1 if s < 0 else 1", s=(handle, f"scale[{i}]"))
        _bind(md, post)
    _write(md, handle[PROP])
    return True


def _bind(md, post):
    """The inputs of a cluster's ``<node>Envelope`` on a mesh that repeat what its Hook has."""
    m = md.matrix_inverse
    plain = not md.invert_vertex_group and (md.falloff_type == 'NONE' or md.falloff_radius == 0.0)
    want = {_WEIGHTS: md.vertex_group if plain else "", _ROWS[3]: (m[0][3], m[1][3], m[2][3])}
    for i in range(3):
        want[_ROWS[i]] = (m[i][0], m[i][1], m[i][2])
    for name, value in want.items():
        compat.gn_input_set(post, _input_key(post, name), value)
    md.id_data.update_tag()


def rest_changed(md):
    """The rest matrix of Hook ``md`` changed: on a mesh its Envelope modifier takes it again (on a curve, surface
    or lattice the second Hook has a rest matrix of its own, changed the same way)."""
    if has_parts(md):
        _rest, post = parts(md)
        if post.type == 'NODES' and _group_is(post, CLUSTER_GROUP):
            _bind(md, post)


# --- a cluster on a curve / surface / lattice -----------------------------------------------------------------------

def cluster_matrix(own, f, mirror=(1.0, 1.0, 1.0)):
    """``f`` of the handle's own move ``own`` (the matrix from where it was bound to where it is, in its own space):
    f of the move, f of the turn's angle, 1 + (scale - 1) x f; what none of them gives (the shear of a scaled parent)
    x f. ``mirror``: -1 for an axis the handle scales below 0."""
    flip = Matrix.Diagonal((*mirror, 1.0))
    move, turn, scale = (own @ flip).decompose()
    scale = Vector([s * m for s, m in zip(scale, mirror)])
    axis, angle = turn.to_axis_angle()

    def linear(k):
        return Quaternion(axis, angle * k).to_matrix() @ Matrix.Diagonal([1.0 + (s - 1.0) * k for s in scale])

    left = own.to_3x3() - linear(1.0)
    out = (linear(f) + left * f).to_4x4()
    out.translation = move * f
    return out


def _mirror(handle):
    return tuple(-1.0 if s < 0.0 else 1.0 for s in handle.scale)


def _add_hook(md, value):
    ob, handle = md.id_data, md.object
    post = ob.modifiers.new(md.name + POST, 'HOOK')
    post.object = handle
    post.center = md.center
    post.matrix_inverse = md.matrix_inverse
    post.vertex_indices_set(list(md.vertex_indices))
    post.falloff_type = 'NONE'
    post.strength = 0.0
    post.show_expanded = False
    from . import deformer_order
    deformer_order.tidy(ob)
    _hold(handle, value)
    # the first Hook gives the points while the second one doesn't
    _drive(md, "strength", -1, "e * (1 - s)", e=(handle, f'["{PROP}"]'), s=(ob, post.path_from_id("strength")))
    _ITEMS["version"] = None           # an object already looked at has such a node now
    _sync(md)
    return True


def _close(a, b):
    """Matrices ``a`` and ``b`` agree to the precision a modifier keeps (single floats)."""
    return all(abs(a[r][c] - b[r][c]) <= 1e-6 * max(1.0, abs(b[r][c])) for r in range(4) for c in range(4))


def _sync(md):
    """Work out the second Hook of cluster ``md`` on a curve / surface / lattice; writes only what changed."""
    ob, handle = md.id_data, md.object
    _rest, post = parts(md)
    ob_now, handle_now = now(ob), now(handle)
    value = float(handle_now.get(PROP, 1.0))
    bind = md.matrix_inverse
    at = ob_now.matrix_world.inverted_safe() @ handle_now.matrix_world
    own = bind @ at
    mirror = _mirror(handle_now)
    want = {"strength": 0.0}
    if value != 1.0:
        turn = (own @ Matrix.Diagonal((*mirror, 1.0))).to_quaternion()
        if not 0.0 <= value <= 1.0 or turn.angle > 1e-5:
            want["strength"] = 1.0
            part = cluster_matrix(own, value, mirror)
            want["matrix_inverse"] = at.inverted_safe() @ bind.inverted_safe() @ part @ bind
    for name in ("show_viewport", "show_render", "show_in_editmode", "show_on_cage", "vertex_group",
                 "invert_vertex_group"):
        want[name] = getattr(md, name)
    if tuple(post.vertex_indices) != tuple(md.vertex_indices):
        want["points"] = list(md.vertex_indices)
    if post.object is not handle:
        want = {"object": handle, "center": md.center.copy(), "matrix_inverse": bind.copy(), **want}
    elif "matrix_inverse" in want and _close(post.matrix_inverse, want["matrix_inverse"]):
        del want["matrix_inverse"]
    todo = [(k, v) for k, v in want.items() if k in ("center", "matrix_inverse", "points") or getattr(post, k) != v]
    if not todo:
        return
    from .. import update_summary
    update_summary.wrote()
    for name, v in todo:
        if name == "points":
            post.vertex_indices_set(v)
        else:
            setattr(post, name, v)
    tag(ob)


_ITEMS = {"version": None, "objects": ()}      # the objects with such a node, at this objects_version
_busy = [False]


def _objects():
    from ..ui import outliner
    key = outliner.objects_version()
    if _ITEMS["version"] != key:
        _ITEMS["objects"] = tuple(ob for ob in bpy.data.objects if ob.type in POINT_TYPES
                                  and any(m.type == 'HOOK' and m.name.endswith(POST) for m in ob.modifiers))
        _ITEMS["version"] = key
    return _ITEMS["objects"]


def sync_all():
    """Every cluster on a curve / surface / lattice follows its handle and its Envelope (a handler calls this on each
    update; looked up again only when objects came or went)."""
    if _busy[0]:
        return
    _busy[0] = True
    try:
        for ob in _objects():
            _follow_names(ob)
            for md in ob.modifiers:
                if md.type == 'HOOK' and not is_part(md) and has_parts(md):
                    _sync(md)
    except ReferenceError:             # an object removed before the next update: look again then
        _ITEMS["version"] = None
    finally:
        _busy[0] = False


def forget():
    """The clusters are looked up again at the next ``sync_all``."""
    _ITEMS["version"] = None


def refresh(md):
    """Mark the Envelope driver of Hook ``md`` valid again (one checked while the object was in Edit Mode can be left
    marked invalid) and give the Envelope modifier the value."""
    _rest, post = parts(md)
    ad = md.id_data.animation_data
    if post is None or ad is None:
        return
    own = (post.path_from_id(), md.path_from_id("strength")) if post.type == 'HOOK' else (post.path_from_id(),)
    for fc in ad.drivers:
        if fc.data_path.startswith(own):
            fc.driver.is_valid = True
    if md.object is not None and PROP in md.object:
        _write(md, md.object[PROP])


def _write(md, value):
    _rest, post = parts(md)
    if post is not None and post.type == 'HOOK':
        _sync(md)
    elif post is not None:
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
    its strength). A node made by earlier versions gets its modifiers here, unless its strength is animated."""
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
