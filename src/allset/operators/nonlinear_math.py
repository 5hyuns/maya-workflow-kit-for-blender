# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya's Twist, Squash, Flare, Sine and Wave shapes on a lattice or a NURBS surface (#493), and every deformer that
takes only some CVs of a curve / surface (Lattice, Bend and the other nonlinears: Blender keeps no weights on CVs).

The same shapes as the Geometry Nodes groups in operators/nonlinear_nodes.py (see its docstring for each one), worked
out here in Python for the objects that can't take Geometry Nodes (bend: bend_deformer.bent; a lattice: Blender's
lattice deform worked out the same way, after its ``<name>Base`` hook). The CVs such a node takes are listed on the
object (``MASK_PROP``: node name -> CV places, operators/deform_points.py); the others keep their place. Such a node keeps its modifier (no effect of its own:
Simple Deform angle / factor 0, Wave height 0) for the node's name, rows and history, and its Maya values on the handle
(``allset_nl_<attribute>``, keyable like the node's attributes). A wire or sculpt on a curve (some CVs or all) works
the same way: its Geometry Nodes modifier keeps its inputs with Weight 0, and the shape is worked out from them
(wire_deformer.moved_points, tension_solidify_sculpt_nodes.sculpt_points). The shape itself is a shape key of the node's name
on the object, relative to its Basis: the handler below works it out again whenever the handle, the object, the
points or a value changes. Several such nodes on one object deform one after the other, in their keys' order.
"""

import math

import bpy

from . import nonlinear_nodes as nl
from .frame_state import modifier, now, tag

KIND_PROP = "allset_nl_kind"      # on the handle: the node type its Maya values are for
MASK_PROP = "allset_cv_points"    # on a curve / surface: {node name: places of the CVs it takes}
PREFIX = "allset_nl_"
KEY_PROP = "allset_nl_keys"       # on a Key datablock: the names of its kit nonlinear shape keys
BASIS_PROP = "allset_nl_basis"    # on a Key datablock: the kit made its Basis
_MODIFIER = {"twist": ('SIMPLE_DEFORM', 'TWIST'), "squash": ('SIMPLE_DEFORM', 'STRETCH'),
             "flare": ('SIMPLE_DEFORM', 'TAPER'), "sine": ('WAVE', None), "wave": ('WAVE', None),
             "bend": ('SIMPLE_DEFORM', 'BEND')}
# Maya bend: Curvature (radians), Low / High Bound (handle units)
BEND_INPUTS = (("Curvature", 0.0, 'ANGLE'), ("Low Bound", -1.0, None), ("High Bound", 1.0, None))


def inputs(kind):
    """((Maya attribute, default, subtype), ...) of node type ``kind`` after its Envelope."""
    if kind == "bend":
        return BEND_INPUTS
    if kind == "ffd":
        return ()
    return nl.KINDS[kind][1]


def prop(name):
    """The handle property that holds Maya attribute ``name`` (``Start Angle`` -> ``allset_nl_startAngle``)."""
    words = name.split()
    return PREFIX + words[0].lower() + "".join(words[1:])


def names(kind):
    return ("Envelope",) + tuple(n for n, _d, _s in inputs(kind))


def defaults(kind):
    return {"Envelope": 1.0, **{n: d for n, d, _s in inputs(kind)}}


# --- the shapes (Maya handle space: y along the handle) ------------------------------------------------------

def _clamp(v, lo, hi):
    return min(max(v, lo), hi)


def _along(v, y):
    lo, hi = v["Low Bound"], v["High Bound"]
    t = _clamp(y, lo, hi)
    return t, ((t - lo) / (hi - lo) if hi - lo != 0.0 else 0.0)


def _twist(v, x, y, z):
    _t, u = _along(v, y)
    a = v["Start Angle"] + (v["End Angle"] - v["Start Angle"]) * u
    s, c = math.sin(a), math.cos(a)
    return x * c - z * s, y, x * s + z * c


def _flare(v, x, y, z):
    _t, u = _along(v, y)
    curve = 1.0 + v["Curve"] * math.sin(math.pi * u)
    sx = (v["Start Flare X"] + (v["End Flare X"] - v["Start Flare X"]) * u) * curve
    sz = (v["Start Flare Z"] + (v["End Flare Z"] - v["Start Flare Z"]) * u) * curve
    return x * sx, y, z * sz


def squash_profile(v, up):
    """The bulge over ``up``: 1 at 0.5, 0 at 0 and 1, rounded off towards each end by its smoothness."""
    m = _clamp(v["End Smoothness"] if up > 0.5 else v["Start Smoothness"], 0.0, 1.0)
    w = abs(up - 0.5) * 2.0
    r = m + 1.0
    e = math.sqrt(m * (m + 2.0))
    ellipse = (math.sqrt(max(r * r - w * w, 0.0)) - e) / (r - e)
    ease = (math.cos(w * math.pi) + 1.0) * 0.5
    return ellipse + (ease - ellipse) * m


def _squash(v, x, y, z):
    t, u = _along(v, y)
    f = v["Factor"]
    s = (1.0 + max(f, 0.0)) / (1.0 - min(f, 0.0))
    y2 = y + t * (s - 1.0)
    m = _clamp(v["Max Expand Pos"], 0.01, 0.99)
    up = u ** math.log(0.5, m) if u > 0.0 else 0.0
    k = v["Expand"] * 2.0 * (math.sqrt(s) - 1.0) * squash_profile(v, up)
    side = 1.0 / (1.0 + k) if 1.0 + k != 0.0 else 0.0
    return x * side, y2, z * side


def _sine(v, x, y, z):
    t, _u = _along(v, y)
    d = v["Dropoff"]
    reach = max(v["High Bound"], -v["Low Bound"])
    n = abs(t) / reach if reach != 0.0 else 0.0
    k = 1.0 - d * n + min(d, 0.0)
    wl = max(v["Wavelength"], nl.WAVELENGTH_MIN["sine"])
    return x + v["Amplitude"] * k * math.sin(2.0 * math.pi * (t + v["Offset"]) / wl), y, z


def _wave(v, x, y, z):
    lo, hi = v["Min Radius"], v["Max Radius"]
    rc = _clamp(math.hypot(x, z), lo, hi)
    n = (rc - lo) / (hi - lo) if hi - lo != 0.0 else 0.0
    pos = _clamp(v["Dropoff Position"], 0.0, 1.0)
    above = max(n - pos, 0.0) / (1.0 - pos) if pos != 1.0 else 0.0
    below = max(pos - n, 0.0) / pos if pos != 0.0 else 0.0
    d = v["Dropoff"]
    k = (1.0 if d > -1e-12 else 0.0) - d * (above + below)
    wl = max(v["Wavelength"], nl.WAVELENGTH_MIN["wave"])
    return x, y + v["Amplitude"] * k * math.cos(2.0 * math.pi * (rc - lo + v["Offset"]) / wl), z


def _bend(v, x, y, z):
    from .bend_deformer import bent
    return (*bent(x, y, v["Curvature"], v["Low Bound"], v["High Bound"]), z)


SHAPES = {"twist": _twist, "flare": _flare, "squash": _squash, "sine": _sine, "wave": _wave, "bend": _bend}


def deform(kind, values, x, y, z):
    """Point (x, y, z) in Maya handle space moved by ``kind`` with Maya ``values`` (Envelope not applied)."""
    return SHAPES[kind](values, x, y, z)


# --- the node on a lattice / surface ----------------------------------------------------------------------------

def handle(md):
    if md.type == 'LATTICE':
        return md.object
    return getattr(md, "origin", None) or getattr(md, "start_position_object", None)


def mask(ob, name):
    """The CV places node ``name`` takes on curve / surface ``ob``, or None (every point)."""
    got = ob.get(MASK_PROP) if ob is not None and ob.type in ('CURVE', 'SURFACE') else None
    if got is None or name not in got:
        return None
    try:
        return set(int(i) for i in got[name])
    except (TypeError, ValueError):
        return None


def set_mask(ob, name, idx):
    """Node ``name`` takes only the CVs at places ``idx`` of ``ob``."""
    from .. import update_summary
    update_summary.wrote()
    got = ob.get(MASK_PROP)
    if got is None:
        ob[MASK_PROP] = {}
        got = ob[MASK_PROP]
    got[name] = list(idx)


def kind_of(md):
    """The node type of a kit node made this way (a nonlinear on a lattice / surface or on some CVs, a lattice on
    some CVs), else None."""
    if md.type == 'LATTICE':
        from . import deformers
        return "ffd" if deformers.base_of(md) == "ffd" and mask(md.id_data, md.name) is not None else None
    if md.type == 'NODES':
        return _node_kind(md)
    if md.type not in ('SIMPLE_DEFORM', 'WAVE'):
        return None
    from . import deformers
    base = deformers.base_of(md)
    h = handle(md)
    if base not in _MODIFIER or h is None:
        return None
    return base if h.get(KIND_PROP) == base else None


def _node_kind(md):
    """"wire" / "sculpt" for a kit wire / sculpt node on some CVs of a curve (its shape a shape key), else None."""
    if md.id_data.type != 'CURVE' or mask(md.id_data, md.name) is None:
        return None
    from . import tension_solidify_sculpt_nodes, wire_deformer
    if wire_deformer.is_wire(md):
        return "wire"
    return "sculpt" if tension_solidify_sculpt_nodes.kind_of(md) == "sculpt" else None


def values(md):
    """{Maya attribute: value} of such a node, read from its handle (angles in radians)."""
    kind = kind_of(md)
    h = now(handle(md))
    out = defaults(kind)
    for n in out:
        try:
            out[n] = float(h.get(prop(n), out[n]))
        except (TypeError, ValueError):
            pass
    return out


def set_value(md, name, value):
    kind = kind_of(md)
    v = nl.limited(kind, name, value)
    if name in ("Low Bound", "High Bound"):
        v = min(v, 0.0) if name == "Low Bound" else max(v, 0.0)
    h = handle(md)
    h[prop(name)] = v
    h.update_tag()
    sync(md.id_data)


def add(ob, name, kind, h, group_name, vals, points=None):
    """The node on lattice / surface ``ob`` (or on the CVs at places ``points`` of a curve / surface): its no-effect
    modifier, its Maya values on handle ``h``, its shape key."""
    mtype, method = _MODIFIER[kind]
    md = ob.modifiers.new(name, mtype)
    if mtype == 'SIMPLE_DEFORM':
        md.deform_method = method
        md.deform_axis = 'Z'
        md.origin = h
        md.angle = 0.0
        md.factor = 0.0
    else:
        md.start_position_object = h
        md.use_normal = False
        md.speed = 0.0
        md.height = 0.0
    if group_name:
        md.vertex_group = group_name
    h[KIND_PROP] = kind
    for n, d in defaults(kind).items():
        h[prop(n)] = nl.limited(kind, n, vals[n]) if n in vals else d
    if points is not None:
        set_mask(ob, name, points)
    sync(ob)
    return md


def add_node(ob, md, points=None):
    """Kit wire / sculpt node ``md`` (Geometry Nodes) on curve ``ob`` takes the CVs at places ``points`` (None: every
    CV): the modifier keeps its inputs (the Channel Box rows) but has no effect of its own (its Weight 0), the shape is
    a shape key worked out from the same inputs."""
    from . import wire_deformer
    from .cluster_soft_mod import control_points
    wire_deformer.set_(md, "Weight", 0.0)
    set_mask(ob, md.name, range(len(control_points(ob))) if points is None else points)
    sync(ob)
    return md


def add_lattice(ob, md, points, envelope=1.0):
    """Lattice node ``md`` on curve / surface ``ob`` takes only the CVs at places ``points``: the modifier keeps the
    lattice but has no effect of its own (its strength 0), the Envelope is held on the lattice, the shape is a shape
    key (the ``<name>Base`` hook takes the same CVs)."""
    md.strength = 0.0
    md.object[prop("Envelope")] = float(envelope)
    set_mask(ob, md.name, points)
    sync(ob)
    return md


# --- the shape keys ---------------------------------------------------------------------------------------------

def _handles(block):
    """([left handles], [right handles]) of a curve's key block (a point without handles: its own place), or None
    when it has no Bezier point."""
    if not any(hasattr(d, "handle_left") for d in block.data):
        return None
    return ([tuple(d.handle_left) if hasattr(d, "handle_left") else tuple(d.co) for d in block.data],
            [tuple(d.handle_right) if hasattr(d, "handle_right") else tuple(d.co) for d in block.data])


def _moved_handles(ob, md, kind, hs, pts, moved):
    """Bezier handles ``hs`` (left, right) moved by node ``md``: a lattice moves each handle as a CV of its own (like
    Blender's Lattice modifier on a whole curve), the other nodes carry them with their point."""
    if kind == "ffd":
        return tuple([tuple(p) for p in _shape(ob, md, kind, h)] for h in hs)
    return tuple([tuple(c + m - p for c, m, p in zip(hc, mp, pp)) for hc, mp, pp in zip(h, moved, pts)] for h in hs)


def _carry_handles(basis, kb, hs, new):
    """The handles of key ``kb``: Basis + what node moved them by (``hs`` -> ``new``); True when one changed."""
    from mathutils import Vector
    done = False
    for i, (b, k) in enumerate(zip(basis.data, kb.data)):
        if hasattr(k, "handle_left"):
            for side, h, n in (("handle_left", hs[0][i], new[0][i]), ("handle_right", hs[1][i], new[1][i])):
                want = Vector(getattr(b, side)) + Vector(n) - Vector(h)
                if (Vector(getattr(k, side)) - want).length > 1e-7:
                    setattr(k, side, want)
                    done = True
    return done


def _co_list(block):
    n = len(block.data)
    flat = [0.0] * (3 * n)
    block.data.foreach_get("co", flat)
    return [(flat[3 * i], flat[3 * i + 1], flat[3 * i + 2]) for i in range(n)]


def _weights(ob, md, n):
    picked = mask(ob, md.name)
    if picked is not None:
        return [1.0 if i in picked else 0.0 for i in range(n)]
    group_name = getattr(md, "vertex_group", "")
    if ob.type != 'LATTICE' or not group_name:
        return [1.0] * n
    vg = ob.vertex_groups.get(group_name)
    if vg is None:
        return [1.0] * n
    out = [0.0] * n
    for i, pt in enumerate(ob.data.points[:n]):
        for g in pt.groups:
            if g.group == vg.index:
                out[i] = g.weight
    return out


def _nodes(ob):
    """[(modifier, kind)] of the kit nonlinear nodes made this way on ``ob``."""
    return [(md, k) for md in ob.modifiers for k in [kind_of(md)] if k is not None]


def _lattice_weights(t, kind):
    """Blender's weights of the four lattice points around ``t`` (0..1) along one axis."""
    if kind == 'KEY_LINEAR':
        return 0.0, 1.0 - t, t, 0.0
    t2, t3 = t * t, t * t * t
    if kind in ('KEY_CARDINAL', 'KEY_CATMULL_ROM'):
        fc = 0.71 if kind == 'KEY_CARDINAL' else 0.5
        return (-fc * t3 + 2.0 * fc * t2 - fc * t, (2.0 - fc) * t3 + (fc - 3.0) * t2 + 1.0,
                (fc - 2.0) * t3 + (3.0 - 2.0 * fc) * t2 + fc * t, fc * t3 - fc * t2)
    return (-t3 / 6.0 + 0.5 * t2 - 0.5 * t + 1.0 / 6.0, 0.5 * t3 - t2 + 2.0 / 3.0,
            -0.5 * t3 + 0.5 * t2 + 0.5 * t + 1.0 / 6.0, t3 / 6.0)


def _hook_matrix(ob, md):
    """The affine move of lattice node ``md``'s ``<name>Base`` hook on ``ob`` (object space), or the identity."""
    from mathutils import Matrix
    hk = ob.modifiers.get(md.name + "Base")
    if hk is None or hk.type != 'HOOK' or hk.object is None or not hk.show_viewport:
        return Matrix.Identity(4)
    m = now(ob).matrix_world.inverted_safe() @ now(hk.object).matrix_world @ hk.matrix_inverse
    s = modifier(hk).strength
    eye = Matrix.Identity(4)
    return Matrix([[eye[r][c] + (m[r][c] - eye[r][c]) * s for c in range(4)] for r in range(4)])


def _lattice_shape(ob, md, pts, w, env):
    """``pts`` (object space, before the hook) moved by lattice node ``md`` like Blender's Lattice modifier after the
    ``<name>Base`` hook, given back before the hook (the hook moves the same CVs afterwards). A point outside the box
    of the lattice's base stays where it is (``ffd_inside``)."""
    from mathutils import Vector
    lat = md.object
    if lat is None or lat.type != 'LATTICE':
        return pts
    ld = lat.data                               # its size and interpolation; the points as the frame has them
    nu, nv, nw = ld.points_u, ld.points_v, ld.points_w
    lp = now(ld).points
    if len(lp) != nu * nv * nw:
        return pts
    hook = _hook_matrix(ob, md)
    unhook = hook.inverted_safe()
    latmat = now(lat).matrix_world.inverted_safe() @ now(ob).matrix_world
    rot = latmat.inverted_safe().to_3x3()
    off = [rot @ (Vector(p.co_deform) - Vector(p.co)) for p in lp]
    f0 = Vector(lp[0].co)
    du = lp[1].co[0] - f0.x if nu > 1 else 1.0
    dv = lp[nu].co[1] - f0.y if nv > 1 else 1.0
    dw = lp[nu * nv].co[2] - f0.z if nw > 1 else 1.0

    def axis(c, f, d, n, kind):
        if n > 1 and d != 0.0:
            u = (c - f) / d
            i = math.floor(u)
            return i, _lattice_weights(u - i, kind)
        return 0, (0.0, 1.0, 0.0, 0.0)

    from . import ffd_inside
    rest = ffd_inside.base_rest(ob, md.name)
    rest = latmat if rest is None else rest
    out = []
    for p, wt in zip(pts, w):
        a = env * wt
        if a == 0.0:
            out.append(p)
            continue
        if not ffd_inside.inside(rest, p):      # Maya: a point outside the lattice's box stays
            out.append(tuple(unhook @ Vector(p)))
            continue
        q = hook @ Vector(p)
        v = latmat @ q
        ui, tu = axis(v.x, f0.x, du, nu, ld.interpolation_type_u)
        vi, tv = axis(v.y, f0.y, dv, nv, ld.interpolation_type_v)
        wi, tw = axis(v.z, f0.z, dw, nw, ld.interpolation_type_w)
        acc = Vector()
        for k in range(4):
            if tw[k] == 0.0:
                continue
            iw = min(max(wi - 1 + k, 0), nw - 1) * nu * nv
            for j in range(4):
                b = tw[k] * tv[j]
                if b == 0.0:
                    continue
                iv = min(max(vi - 1 + j, 0), nv - 1) * nu
                for i in range(4):
                    c = b * tu[i]
                    if c != 0.0:
                        acc += off[iw + iv + min(max(ui - 1 + i, 0), nu - 1)] * c
        out.append(tuple(unhook @ (q + acc * a)))
    return out


def _shape(ob, md, kind, pts):
    """``pts`` (object space) moved by node ``md``, Envelope and weights applied."""
    if kind in ("wire", "sculpt"):
        if not md.show_viewport:
            return pts
        from . import tension_solidify_sculpt_nodes, wire_deformer
        move = wire_deformer.moved_points if kind == "wire" else tension_solidify_sculpt_nodes.sculpt_points
        return [tuple(p) for p in move(ob, md, pts, _weights(ob, md, len(pts)))]
    h = handle(md)
    v = values(md)
    env = _clamp(v["Envelope"], -1.0, 1.0) if kind == "squash" else v["Envelope"]
    if not md.show_viewport or env == 0.0 or h is None:
        return pts
    w = _weights(ob, md, len(pts))
    if kind == "ffd":
        return _lattice_shape(ob, md, pts, w, env)
    to_h = now(h).matrix_world.inverted_safe() @ now(ob).matrix_world
    back = to_h.inverted_safe()
    out = []
    from mathutils import Vector
    for p, wt in zip(pts, w):
        a = env * wt
        if a == 0.0:
            out.append(p)
            continue
        q = to_h @ Vector(p)
        x, y, z = deform(kind, v, q.x, q.z, -q.y)        # the kit handle's +X / +Z / -Y are Maya's X / Y / Z
        r = back @ Vector((x, -z, y))
        out.append(tuple(c + (d - c) * a for c, d in zip(p, r)))
    return out


def moved_by_nodes(ob, md, pts):
    """``pts`` (object space) of curve ``ob`` moved like its kit bend / nonlinear Geometry Nodes modifier ``md`` moves
    the control points."""
    from mathutils import Vector
    from . import bend_deformer
    if bend_deformer.is_bend(md):
        c, low, high = (float(bend_deformer.get(md, n)) for n in ("Curvature", "Low Bound", "High Bound"))

        def shape(x, y, z):
            return (*bend_deformer.bent(x, y, c, low, high), z)
    else:
        kind = nl.kind_of(md)
        v = {n: float(bend_deformer.get(md, n)) for n in names(kind)}

        def shape(x, y, z):
            return deform(kind, v, x, y, z)
    h = bend_deformer.get(md, "Handle")
    if h is None:
        return list(pts)
    env = float(bend_deformer.get(md, "Envelope"))
    if nl.kind_of(md) == "squash":
        env = _clamp(env, -1.0, 1.0)
    to_h = h.matrix_world.inverted_safe() @ ob.matrix_world
    back = to_h.inverted_safe()
    out = []
    for p in pts:
        q = to_h @ Vector(p)
        x, y, z = shape(q.x, q.z, -q.y)
        out.append(Vector(p) + (back @ Vector((x, -z, y)) - Vector(p)) * env)
    return out


def _ours(key):
    """Names of the kit nonlinear keys on Key datablock ``key`` (a key block can't hold properties of its own)."""
    try:
        return list(key.get(KEY_PROP, ())) if key is not None else []
    except TypeError:
        return []


def sync(ob):
    """Work the kit nonlinear shape keys of ``ob`` out again: each node's key = Basis + what it moves the points by
    after the nodes before it. Keys of nodes that are gone are removed (and the Basis with the last one, when the kit
    made it). Writes only what changed; True when something was written."""
    nodes = _nodes(ob)
    key = getattr(ob.data, "shape_keys", None)
    ours = _ours(key)
    if not nodes and key is None:
        return False
    from .. import update_summary
    done = False
    if key is None:
        update_summary.wrote()
        ob.shape_key_add(name="Basis", from_mix=False)
        key = ob.data.shape_keys
        key[BASIS_PROP] = True
        done = True
    blocks = key.key_blocks
    names_ = [md.name for md, _k in nodes]
    for kb in [kb for kb in list(blocks)[1:] if kb.name in ours and kb.name not in names_]:
        update_summary.wrote()
        ob.shape_key_remove(kb)
        done = True
    if not nodes:
        if len(blocks) == 1 and key.get(BASIS_PROP):        # only the kit's Basis left: remove it too
            update_summary.wrote()
            ob.shape_key_clear()
            return True
        if KEY_PROP in key:                                  # the user's own keys stay; the kit stops looking
            update_summary.wrote()
            del key[KEY_PROP]
        return done
    if ours != names_:
        update_summary.wrote()
        key[KEY_PROP] = names_
    basis = blocks[0]
    basis_now = now(key).key_blocks[0]                       # the points can have keys of their own
    rest = _co_list(basis_now)
    pts = rest
    hs = _handles(basis_now) if ob.type == 'CURVE' else None
    order = []
    for md, kind in nodes:
        kb = blocks.get(md.name)
        if kb is None:
            update_summary.wrote()
            kb = ob.shape_key_add(name=md.name, from_mix=False)
            ob.active_shape_key_index = 0                  # point edits go to the Basis, under the shapes
            done = True
        order.append((list(blocks).index(kb), kb, md, kind))
    for _i, kb, md, kind in sorted(order, key=lambda o: o[0]):
        moved = _shape(ob, md, kind, pts)
        want = [b + (m - p) for bp, mp, pp in zip(rest, moved, pts) for b, m, p in zip(bp, mp, pp)]
        have = [c for co in _co_list(kb) for c in co]
        if kb.relative_key != basis:
            update_summary.wrote()
            kb.relative_key = basis
        if kb.value != 1.0 or kb.slider_max < 1.0:
            update_summary.wrote()
            kb.slider_max = max(kb.slider_max, 1.0)
            kb.value = 1.0
        if any(abs(a - b) > 1e-7 for a, b in zip(want, have)):
            update_summary.wrote()
            kb.data.foreach_set("co", want)
            tag(ob.data)
            done = True
        if hs is not None:
            new = _moved_handles(ob, md, kind, hs, pts, moved)
            if _carry_handles(basis, kb, hs, new):
                update_summary.wrote()
                tag(ob.data)
                done = True
            hs = new
        pts = moved
    return done


_busy = [False]


def sync_all():
    """Every object's kit nonlinear shape keys (a handler calls this on each update; with no Key datablock marked
    by the kit it reads nothing more)."""
    if _busy[0]:
        return
    users = {k.user for k in bpy.data.shape_keys if KEY_PROP in k}          # the node makes its key at once
    if not users:
        return
    _busy[0] = True
    try:
        for ob in [o for o in bpy.data.objects if o.type in ('LATTICE', 'SURFACE', 'CURVE') and o.data in users]:
            sync(ob)
    except ReferenceError:
        pass
    finally:
        _busy[0] = False


def rows(md):
    """The Channel Box rows of such a node (Envelope first like Maya), held on its handle."""
    from .deformers import Attr
    kind = kind_of(md)
    field = {'SIMPLE_DEFORM': "origin", 'LATTICE': "object"}.get(md.type, "start_position_object")
    out = []
    for name, subtype in (("Envelope", None),) + tuple((n, s) for n, _d, s in inputs(kind)):
        p = prop(name)
        out.append(Attr(p[len(PREFIX):], name, "ROTATION" if subtype == 'ANGLE' else "NONE",
                        lambda m, n=name: values(m)[n], lambda m, v, n=name: set_value(m, n, v),
                        ((f'{field}["{p}"]', -1),)))
    if kind == "ffd":                       # Local Influence S / T / U, held on the lattice like a whole-object ffd
        from . import ffd_local
        out.extend(ffd_local.rows())
    return out
