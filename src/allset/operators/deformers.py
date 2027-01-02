# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya Deform menu deformers (issue #34).

Like Maya: the Deform option windows (fields / defaults), the deformers made with default options
(nodes, names, selection afterwards, Channel Box rows, Paint Weights targets) and the handle position / size.
Each Maya deformer becomes the Blender
modifier that does the same job, named like the Maya node (``ffd1``, ``deltaMush1``, ``bend1``), plus the Maya
transform it is driven by (``ffd1Lattice``, ``bend1Handle``). Its weights are the vertex group of the node's name
(weight 1 on the deformed points), which Deform > Paint Weights paints.

``ATTRS`` are the Maya attributes the Channel Box INPUTS show for a node (ui/cb_inputs.py reads them as virtual
rows ``maya:<key>``): each converts between the Maya value and the modifier's own settings.
"""

import math
import re

import bmesh
import bpy
from mathutils import Vector

from . import units
from .frame_state import now, tag
from .. import i18n

# --- names / node types --------------------------------------------------------------------------------

# Maya node base name -> (Blender modifier type, Maya node type)
BASES = {
    "ffd": ('LATTICE', "ffd"), "deltaMush": ('CORRECTIVE_SMOOTH', "deltaMush"), "wrap": ('SURFACE_DEFORM', "wrap"),
    "proximityWrap": ('SURFACE_DEFORM', "proximityWrap"),
    "shrinkWrap": ('NODES', "shrinkWrap"),  # Geometry Nodes, operators/shrink_wrap_nodes.py
    "cluster": ('HOOK', "cluster"), "softMod": ('HOOK', "softMod"),
    "bend": ('NODES', "nonLinear"),       # on a mesh: Geometry Nodes, operators/bend_deformer.py
    # on a mesh / curve: Geometry Nodes, operators/nonlinear_nodes.py
    "twist": ('NODES', "nonLinear"), "squash": ('NODES', "nonLinear"), "flare": ('NODES', "nonLinear"),
    "sine": ('NODES', "nonLinear"), "wave": ('NODES', "nonLinear"),
    "textureDeformer": ('DISPLACE', "textureDeformer"), "curveWarp": ('CURVE', "curveWarp"),
    "wire": ('NODES', "wire"),            # Geometry Nodes, operators/wire_deformer.py
}
# a node that can also be another modifier type: a nonlinear on a lattice / surface (no Geometry Nodes there: a
# Simple Deform / Wave modifier with no effect of its own + a shape key, operators/nonlinear_math.py), and every one
# made by earlier versions, is a Simple Deform (Sine / Wave: a Wave modifier); a shrinkWrap made by earlier versions
# is a Shrinkwrap modifier
OTHER_TYPES = {"bend": 'SIMPLE_DEFORM', "twist": 'SIMPLE_DEFORM', "squash": 'SIMPLE_DEFORM',
               "flare": 'SIMPLE_DEFORM', "sine": 'WAVE', "wave": 'WAVE', "shrinkWrap": 'SHRINKWRAP'}
_NAME = re.compile(r"^([A-Za-z]+?)(\d+)$")


def base_of(md):
    """The Maya node base of a kit deformer modifier (``bend`` for ``bend1``), or None."""
    m = _NAME.match(md.name)
    if m is None or m.group(1) not in BASES:
        return None
    base = m.group(1)
    return base if md.type in (BASES[base][0], OTHER_TYPES.get(base)) else None


def node_type(md):
    """Maya node type of a kit deformer modifier (``ffd``, ``nonLinear``, ...), or None."""
    base = base_of(md)
    return BASES[base][1] if base else None


def is_base(md):
    """The Hook that carries a kit lattice's / wrap influence's transform (``ffd1Base``, ``wrap1Base``, see
    ``_base_hook``), or a wrap's extra influence ``wrap1Influence2`` + its Hook ``wrap1Influence2Base`` (
    operators/wrap_influence.py), or a cluster's / softMod's Envelope modifiers ``cluster1Rest`` / ``cluster1Envelope``
    (operators/hook_envelope.py), or a lattice's ``ffd1Inside`` (operators/ffd_inside.py): part of that node, not an
    INPUTS node of its own."""
    if md.type == 'NODES':
        from . import ffd_inside, hook_envelope
        return hook_envelope.is_part(md) or ffd_inside.is_part(md)
    if md.type == 'HOOK':
        from . import hook_envelope
        if hook_envelope.is_part(md):
            return True
    if md.type == 'SURFACE_DEFORM':
        return re.match(r"^wrap\d+Influence\d+$", md.name) is not None
    return md.type == 'HOOK' and re.match(r"^((ffd|wrap|proximityWrap)\d+|wrap\d+Influence\d+)Base$",
                                          md.name) is not None


def _taken():
    names = {o.name for o in bpy.data.objects}
    names |= {m.name for o in bpy.data.objects for m in o.modifiers}
    names |= {g.name for o in bpy.data.objects for g in getattr(o, "vertex_groups", ())}
    return names


def new_name(base):
    """``<base>N`` with N the lowest free number for the node, its handle and its lattice (Maya numbering)."""
    taken = _taken()
    n = 1
    while any(f"{base}{n}{s}" in taken for s in ("", "Handle", "Lattice", "Base")):
        n += 1
    return f"{base}{n}"


# --- the Maya attributes on Channel Box INPUTS ---------------------------------------------------------

class Attr:
    """One Maya attribute of a deformer node: ``kind`` = Channel Box entry kind (NONE / INT / BOOL / LENGTH /
    ROTATION; LENGTH values are Blender metres, shown in display units). ``paths`` = [(modifier property, index)]
    that hold the value: a key on the attribute keys them (Maya's deformer attributes are keyable), none = the
    attribute can't be keyed."""

    def __init__(self, key, label, kind, get, set_, paths=()):
        self.key, self.label, self.kind, self.get, self.set = key, label, kind, get, set_
        self.paths = tuple(paths)


def _prop(key, label, kind, prop, scale=1.0, offset=0.0):
    def get(md):
        return getattr(md, prop) / scale - offset

    def set_(md, v):
        setattr(md, prop, type(getattr(md, prop))((v + offset) * scale))
    return Attr(key, label, kind, get, set_, ((prop, -1),))


def _limit(i):
    def get(md):
        return md.limits[i] * 2.0 - 1.0

    def set_(md, v):
        lim = list(md.limits)
        lim[i] = min(1.0, max(0.0, (v + 1.0) / 2.0))
        md.limits = lim
    return get, set_, (("limits", i),)


def _handle_scale(md):
    h = getattr(md, "start_position_object", None) or getattr(md, "origin", None)
    # the handle's size in Blender units: its Scale is in scene units, the unit factor sits in delta_scale
    s = max(abs(x * d) for x, d in zip(h.scale, h.delta_scale)) if h is not None else 1.0
    return s if s > 1e-9 else 1.0


def _handle_len(key, label, prop):
    """A nonlinear length in handle units (Maya values are in the handle's space)."""
    def get(md):
        return getattr(md, prop) / _handle_scale(md)

    def set_(md, v):
        setattr(md, prop, v * _handle_scale(md))
    return Attr(key, label, "NONE", get, set_, ((prop, -1),))


_SW_DIRECTIONS = (("use_positive_direction", -1), ("use_negative_direction", -1))


def _sw_bidir_get(md):
    return md.use_positive_direction and md.use_negative_direction


def _sw_bidir_set(md, v):
    md.use_positive_direction, md.use_negative_direction = (True, True) if v else (False, True)


def _sw_reverse_get(md):
    return md.use_positive_direction and not md.use_negative_direction


def _sw_reverse_set(md, v):
    md.use_positive_direction, md.use_negative_direction = (True, False) if v else (False, True)


def _tex_offset_get(md):
    return -md.mid_level * md.strength


def _tex_offset_set(md, v):
    md.mid_level = -v / md.strength if abs(md.strength) > 1e-12 else 0.0


def _falloff_center(i):
    """softMod Falloff Center X / Y / Z: the world place the falloff starts from (the Hook's centre is held in the
    deformed object's space)."""
    def get(md):
        return (md.id_data.matrix_world @ md.center)[i]

    def set_(md, v):
        mw = md.id_data.matrix_world
        world = mw @ md.center
        world[i] = float(v)
        md.center = mw.inverted_safe() @ world
    return get, set_, (("center", i),)


def _soft_mod_radius():
    """softMod Falloff Radius: any value, a negative one acts as its size, 0 moves no point (hook_envelope)."""
    from . import hook_envelope
    return (lambda md: hook_envelope.radius_get(md)), (lambda md, v: hook_envelope.radius_set(md, v)), \
        (("falloff_radius", -1),)


def _hook_rows(md, base):
    """cluster / softMod rows of Hook ``md``: Envelope -2..2 (hook_envelope), held where ``md`` keeps it."""
    from . import hook_envelope
    env = Attr("envelope", "Envelope", "NONE", hook_envelope.get, hook_envelope.set_,
               ((hook_envelope.path(md), -1),))
    return [env] + ATTRS[base][1:]


def _wire_input(name):
    def get(md):
        from . import wire_deformer
        v = wire_deformer.get(md, name)
        return float(v) if v is not None else 0.0

    def set_(md, v):
        from . import wire_deformer
        wire_deformer.set_(md, name, float(v))
    return get, set_


class _BendInput(Attr):
    """A Maya attribute of the kit bend, held by an input of its node group (operators/bend_deformer.py); ``lo`` /
    ``hi``: the attribute's limits in Maya."""

    def __init__(self, key, label, kind, socket, lo=None, hi=None, group=None):
        self.key, self.label, self.kind = key, label, kind
        self.socket, self.lo, self.hi, self.group = socket, lo, hi, group

    def get(self, md):
        from . import bend_deformer
        v = bend_deformer.get(md, self.socket)
        return float(v) if v is not None else 0.0

    def set(self, md, v):
        from . import bend_deformer
        v = float(v)
        if self.lo is not None:
            v = max(self.lo, v)
        if self.hi is not None:
            v = min(self.hi, v)
        bend_deformer.set_(md, self.socket, v)

    @property
    def paths(self):
        """Every kit bend (twist, ...) shares one node group: the data path of this input on any of them."""
        from . import bend_deformer
        from .. import compat
        ng = bpy.data.node_groups.get(self.group or bend_deformer.GROUP)
        item = ng.interface.items_tree.get(self.socket) if ng is not None else None
        return ((compat.gn_input_path(item.identifier), -1),) if item is not None else ()


# A Simple Deform bend made like Maya (deform axis Y: it bends along the handle's Z, Maya's Y, towards its X) on a
# lattice / surface (no Geometry Nodes there). Blender spreads its angle over the part of the object between its limits,
# and the limits are fractions of the object's own extent along the bend. So the Maya values (Curvature in radians,
# Low / High Bound in handle units) are kept on the handle (``SD_PROPS``, keyable like the node's attributes) and the
# angle / limits are worked out from them and the points' extent in the handle's space whenever the handle, the object
# or a value changes (operators/bend_deformer.py handlers): angle = Curvature x the limited length, limits = the bounds
# held to the object's ends (points beyond the object don't exist, so that is the same bend).
SD_PROPS = ("allset_bend_curvature", "allset_bend_low_bound", "allset_bend_high_bound")
SD_WRITTEN = {}     # (object pointer, modifier name) -> (angle, limits) as last worked out (an edit elsewhere differs)

def _sd_points(ob):
    """The local points a Simple Deform reads on ``ob``."""
    data = now(ob.data)
    if ob.type == 'MESH':
        return [v.co for v in data.vertices]
    if ob.type == 'LATTICE':
        return [p.co_deform for p in data.points]
    pts = []
    for sp in getattr(data, "splines", ()):
        pts += [p.co for p in sp.bezier_points] if sp.type == 'BEZIER' else [p.co.xyz for p in sp.points]
    return pts or [Vector(c) for c in ob.bound_box]


def _sd_extent(md):
    """(lowest, highest) handle-space Maya Y (the handle's local Z) of the points the bend reads, or None."""
    h = md.origin
    if h is None:
        return None
    m = now(h).matrix_world.inverted_safe() @ now(md.id_data).matrix_world
    zs = [(m @ p).z for p in _sd_points(md.id_data)]
    return (min(zs), max(zs)) if zs else None


def _sd_range(md):
    """(extent low, extent span, limited low, limited high) in handle units, or None."""
    ext = _sd_extent(md)
    if ext is None:
        return None
    span = ext[1] - ext[0]
    return ext[0], span, ext[0] + span * md.limits[0], ext[0] + span * md.limits[1]


def _held(md):
    """The Maya values kept on the bend's handle, or None (no handle, or a bend made without them)."""
    h = now(md.origin)
    if h is None or any(k not in h for k in SD_PROPS):
        return None
    try:
        return tuple(float(h[k]) for k in SD_PROPS)
    except (TypeError, ValueError):
        return None


def sd_bend_values(md):
    """(Curvature in radians, Low Bound, High Bound) of a Simple Deform bend made like Maya."""
    held = _held(md)
    return held if held is not None else sd_bend_from_fields(md)


def sd_bend_adopt(md):
    """Keep the Maya values that the modifier's own angle / limits give now (an edit made in Blender's modifier
    panel), so the handle doesn't put the old ones back. Returns them."""
    h, vals = md.origin, sd_bend_from_fields(md)
    if h is not None:
        for k, v in zip(SD_PROPS, vals):
            h[k] = v
    return vals


def sd_bend_from_fields(md):
    """(Curvature, Low Bound, High Bound) read from the Simple Deform's angle and limits on the points' extent."""
    r = _sd_range(md)
    if r is None:
        return 0.0, -1.0, 1.0
    _e, _s, a, b = r
    return (md.angle / (b - a) if b - a > 1e-9 else 0.0), min(a, 0.0), max(b, 0.0)


def sd_bend_apply(md, values=None):
    """Work out the Simple Deform's angle and limits from the Maya values (``values``: just set) and where the points are in the handle's
    space now. Writes only what changed (a depsgraph handler calls this, and says so to the update round before it
    writes); True when something was written."""
    from .. import update_summary
    c, lo, hi = values or sd_bend_values(md)
    r = _sd_range(md)
    if r is None or r[1] <= 1e-9:
        want_limits, want_angle = tuple(md.limits), 0.0
    else:
        e, span = r[0], r[1]
        a, b = max(lo, e), min(hi, e + span)
        if b < a:
            a = b = min(max(0.0, e), e + span)
        want_limits, want_angle = ((a - e) / span, (b - e) / span), c * (b - a)
    done = False
    if any(abs(x - y) > 1e-7 for x, y in zip(md.limits, want_limits)):
        update_summary.wrote()
        md.limits = want_limits
        done = True
    if abs(md.angle - want_angle) > 1e-7:
        update_summary.wrote()
        md.angle = want_angle
        done = True
    if done:
        tag(md.id_data)
    SD_WRITTEN[(md.id_data.as_pointer(), md.name)] = (md.angle, tuple(md.limits))
    return done


def sd_bend_set(md, curvature=None, low=None, high=None):
    """Set a Simple Deform bend made like Maya to these Maya values (None: keep): kept on its handle, then applied."""
    c0, lo0, hi0 = sd_bend_values(md)
    vals = (c0 if curvature is None else float(curvature), lo0 if low is None else min(0.0, float(low)),
            hi0 if high is None else max(0.0, float(high)))
    h = md.origin
    if h is not None:
        if SD_PROPS[0] not in h:
            from . import bend_deformer
            bend_deformer.forget_bends()           # a bend just made: it follows its handle from now on
        for k, v in zip(SD_PROPS, vals):
            h[k] = v
        h.update_tag()
    sd_bend_apply(md)


_SD_BEND = [Attr("curvature", "Curvature", "ROTATION", lambda md: sd_bend_values(md)[0],
                 lambda md, v: sd_bend_set(md, curvature=v), ((f'origin["{SD_PROPS[0]}"]', -1),)),
            Attr("lowBound", "Low Bound", "NONE", lambda md: sd_bend_values(md)[1],
                 lambda md, v: sd_bend_set(md, low=v), ((f'origin["{SD_PROPS[1]}"]', -1),)),
            Attr("highBound", "High Bound", "NONE", lambda md: sd_bend_values(md)[2],
                 lambda md, v: sd_bend_set(md, high=v), ((f'origin["{SD_PROPS[2]}"]', -1),))]

_ENVELOPE = _prop("envelope", "Envelope", "NONE", "strength")
_BOUNDS = [Attr("lowBound", "Low Bound", "NONE", *_limit(0)), Attr("highBound", "High Bound", "NONE", *_limit(1))]
# a bend made by earlier versions (Simple Deform, deform axis Z): its own angle and limits
_OLD_BEND = [_prop("curvature", "Curvature", "NONE", "angle")] + _BOUNDS

# Twist / Squash / Flare / Sine / Wave made by earlier versions as a Simple Deform / Wave: that modifier's rows
_OLD_NONLINEAR = {
    "twist": [_prop("endAngle", "End Angle", "ROTATION", "angle")] + _BOUNDS,
    "squash": [_prop("factor", "Factor", "NONE", "factor")] + _BOUNDS,
    "flare": [_prop("endFlareX", "End Flare X", "NONE", "factor", offset=-1.0),
              _prop("endFlareZ", "End Flare Z", "NONE", "factor", offset=-1.0)] + _BOUNDS,
    "sine": [_handle_len("amplitude", "Amplitude", "height"), _handle_len("wavelength", "Wavelength", "width")],
    "wave": [_handle_len("amplitude", "Amplitude", "height"), _handle_len("wavelength", "Wavelength", "width"),
             _handle_len("maxRadius", "Max Radius", "falloff_radius")],
}


def _nl_rows(kind):
    """The Channel Box rows of a kit nonlinear node (operators/nonlinear_nodes.py), Envelope first like Maya."""
    from . import nonlinear_nodes as nl
    group, inputs = nl.KINDS[kind]
    rows = []
    for name, _default, subtype in (("Envelope", 1.0, None),) + inputs:
        words = name.split()
        key = words[0].lower() + "".join(words[1:])
        lo, hi = nl.LIMITS.get(name, (None, None))
        if name == "Wavelength":
            lo = nl.WAVELENGTH_MIN[kind]
        rows.append(_BendInput(key, name, "ROTATION" if subtype == 'ANGLE' else "NONE", name, lo, hi, group))
    return rows


class _SwNodeInput(Attr):
    """A Maya shrinkWrap attribute on the kit's node: the input ``socket`` of its node group
    (operators/shrink_wrap_nodes.py); ``choices``: an enum attribute (Projection, Axis Reference: the names by
    value)."""

    def __init__(self, key, label, kind, socket, choices=()):
        self.key, self.label, self.kind, self.socket = key, label, kind, socket
        self.choices = tuple(choices)

    def get(self, md):
        from . import shrink_wrap_nodes
        v = shrink_wrap_nodes.get(md, self.socket)
        if self.kind == "BOOL":
            return bool(v)
        return int(v or 0) if self.kind in ("ENUM", "INT") else float(v or 0.0)

    def set(self, md, v):
        from . import shrink_wrap_nodes
        shrink_wrap_nodes.set_(md, self.socket, v)

    @property
    def paths(self):
        from . import shrink_wrap_nodes
        p = shrink_wrap_nodes.path(self.socket)
        return ((p, -1),) if p is not None else ()


def _sw_node_rows():
    from .shrink_wrap_nodes import AXIS_REFERENCES, PROJECTIONS
    return [_SwNodeInput("envelope", "Envelope", "NONE", "Envelope"),
            _SwNodeInput("targetSmoothLevel", "Target Smooth Level", "INT", "Target Smooth Level"),
            _SwNodeInput("projection", "Projection", "ENUM", "Projection", PROJECTIONS),
            _SwNodeInput("closestIfNoIntersection", "Closest If No Intersection", "BOOL", "Closest If No Intersection"),
            _SwNodeInput("reverse", "Reverse", "BOOL", "Reverse"),
            _SwNodeInput("bidirectional", "Bidirectional", "BOOL", "Bidirectional"),
            _SwNodeInput("boundingBoxCenter", "Bounding Box Center", "BOOL", "Bounding Box Center"),
            _SwNodeInput("axisReference", "Axis Reference", "ENUM", "Axis Reference", AXIS_REFERENCES),
            _SwNodeInput("alongX", "Along X", "BOOL", "Along X"),
            _SwNodeInput("alongY", "Along Y", "BOOL", "Along Y"),
            _SwNodeInput("alongZ", "Along Z", "BOOL", "Along Z"),
            _SwNodeInput("offset", "Offset", "LENGTH", "Offset"),
            _SwNodeInput("targetInflation", "Target Inflation", "LENGTH", "Target Inflation")]


# the kit shrinkWrap node's rows, in Maya's order
_SW_NODE = _sw_node_rows()


# Maya deformers made with default options: their Channel Box rows (only those Blender can hold)
def _ffd_rows():
    from . import ffd_local
    return ffd_local.rows()


ATTRS = {
    # Maya: Envelope, Local Influence S / T / U (operators/ffd_local.py)
    "ffd": [_ENVELOPE, *_ffd_rows()],
    "deltaMush": [_prop("smoothingIterations", "Smoothing Iterations", "INT", "iterations"),
                  _prop("smoothingStep", "Smoothing Step", "NONE", "factor"),
                  _prop("pinBorderVertices", "Pin Border Vertices", "BOOL", "use_pin_boundary")],
    "wrap": [_ENVELOPE],
    "proximityWrap": [_ENVELOPE],
    "shrinkWrap": [_prop("offset", "Offset", "LENGTH", "offset"),
                   Attr("bidirectional", "Bidirectional", "BOOL", _sw_bidir_get, _sw_bidir_set, _SW_DIRECTIONS),
                   Attr("reverse", "Reverse", "BOOL", _sw_reverse_get, _sw_reverse_set, _SW_DIRECTIONS),
                   _prop("alongX", "Along X", "BOOL", "use_project_x"),
                   _prop("alongY", "Along Y", "BOOL", "use_project_y"),
                   _prop("alongZ", "Along Z", "BOOL", "use_project_z")],
    "cluster": [_ENVELOPE],
    "softMod": [_ENVELOPE, Attr("falloffRadius", "Falloff Radius", "LENGTH", *_soft_mod_radius()),
                Attr("falloffCenterX", "Falloff Center X", "LENGTH", *_falloff_center(0)),
                Attr("falloffCenterY", "Falloff Center Y", "LENGTH", *_falloff_center(1)),
                Attr("falloffCenterZ", "Falloff Center Z", "LENGTH", *_falloff_center(2))],
    # Maya: Envelope -2..2, Low Bound <= 0, High Bound >= 0; Curvature in degrees (held in radians)
    "bend": [_BendInput("envelope", "Envelope", "NONE", "Envelope", -2.0, 2.0),
             _BendInput("curvature", "Curvature", "ROTATION", "Curvature"),
             _BendInput("lowBound", "Low Bound", "NONE", "Low Bound", hi=0.0),
             _BendInput("highBound", "High Bound", "NONE", "High Bound", lo=0.0)],
    "twist": _nl_rows("twist"), "squash": _nl_rows("squash"), "flare": _nl_rows("flare"),
    "sine": _nl_rows("sine"), "wave": _nl_rows("wave"),
    "textureDeformer": [_prop("strength", "Strength", "NONE", "strength"),
                        Attr("offset", "Offset", "NONE", _tex_offset_get, _tex_offset_set, (("mid_level", -1),))],
    "curveWarp": [],
    # the wire modifier's inputs; Crossing Effect / Tension / Local Influence /
    # Scale[0] have no form in the kit wire (defaults 0 / 1 / 0 / 1 = no effect)
    "wire": [Attr("envelope", "Envelope", "NONE", *_wire_input("Envelope")),
             Attr("rotation", "Rotation", "NONE", *_wire_input("Rotation")),
             Attr("dropoffDistance[0]", "Dropoff Distance[0]", "LENGTH", *_wire_input("Dropoff Distance"))],
}
PREFIX = "maya:"

# The Maya definitions of the rows above that the script commands need, per node: (long name, short name, hard
# minimum, hard maximum), in the order Maya's listAttr -k gives the node's keyable attributes. setAttr past a hard
# limit is an error and keeps the value; a soft limit (Envelope 0..1, Curvature +-180) doesn't stop it. None = no
# hard limit on that side. A bool is 0..1 and an enum 0..(last value as Maya numbers it). A node missing here takes
# the short name "en" for Envelope and lists its rows in Channel Box order.
_EN = ("envelope", "en", -2.0, 2.0)
_BOOL = (0, 1)

# the Maya short names of the nonlinear attributes (operators/nonlinear_nodes.KINDS), per kind where they differ
_NL_SHORT = {"Start Angle": "sa", "End Angle": "ea", "Low Bound": "lb", "High Bound": "hb", "Factor": "fac",
             "Expand": "exp", "Max Expand Pos": "mp", "Start Smoothness": "ss", "End Smoothness": "es",
             "Start Flare X": "sfx", "Start Flare Z": "sfz", "End Flare X": "efx", "End Flare Z": "efz",
             "Curve": "crv", "Amplitude": "amp", "Wavelength": "wav", "Offset": "off", "Dropoff": "dr",
             "Dropoff Position": "dp", "Min Radius": "mnr", "Max Radius": "mxr"}


def _nl_maya(kind):
    """The MAYA_ATTRS rows of nonlinear node ``kind``: Envelope, then its inputs in their (Maya's) order, with the
    hard limits the kit node keeps (nonlinear_nodes.LIMITS / WAVELENGTH_MIN)."""
    from . import nonlinear_nodes as nl
    out = [_EN]
    for name, _default, _subtype in nl.KINDS[kind][1]:
        words = name.split()
        lo, hi = nl.LIMITS.get(name, (None, None))
        if name == "Wavelength":
            lo = nl.WAVELENGTH_MIN[kind]
        out.append((words[0].lower() + "".join(words[1:]), _NL_SHORT[name], lo, hi))
    return tuple(out)


MAYA_ATTRS = {
    "ffd": (_EN, ("localInfluenceS", "lis", 2, 30), ("localInfluenceT", "lit", 2, 30),
            ("localInfluenceU", "liu", 2, 30)),
    "cluster": (_EN,),
    "softMod": (_EN, ("falloffRadius", "fr", None, None), ("falloffCenterX", "fcx", None, None),
                ("falloffCenterY", "fcy", None, None), ("falloffCenterZ", "fcz", None, None)),
    "bend": (_EN, ("curvature", "cur", None, None), ("lowBound", "lb", None, 0.0), ("highBound", "hb", 0.0, None)),
    "deltaMush": (("smoothingIterations", "si", 0, None), ("smoothingStep", "ss", 0.0, 1.0)),
    # Projection: Toward Inner Object 0, Toward Center 1, Parallel To Axes 2, Vertex Normals 3, Closest 4;
    # Axis Reference: Target Local 0, Deformed Local 1, Global 3 (2 is taken and works like 0)
    "shrinkWrap": (_EN, ("targetSmoothLevel", "tsl", 0, 7), ("projection", "prj", 0, 4),
                   ("closestIfNoIntersection", "cni", *_BOOL),
                   ("reverse", "rev", *_BOOL), ("bidirectional", "bi", *_BOOL),
                   ("boundingBoxCenter", "bbc", *_BOOL), ("axisReference", "ar", 0, 3), ("alongX", "ax", *_BOOL),
                   ("alongY", "ay", *_BOOL), ("alongZ", "az", *_BOOL), ("offset", "o", None, None),
                   ("targetInflation", "ti", None, None)),
    "wire": (_EN, ("rotation", "ro", 0.0, 1.0), ("dropoffDistance", "dds", 0.0, None)),
    "twist": _nl_maya("twist"), "squash": _nl_maya("squash"), "flare": _nl_maya("flare"),
    "sine": _nl_maya("sine"), "wave": _nl_maya("wave"),
    "wrap": (_EN,),
    "proximityWrap": (_EN,),
    "textureDeformer": (("strength", "s", None, None), ("offset", "o", None, None)),
}


def _maya_attrs(md):
    return MAYA_ATTRS.get(base_of(md) or "", (_EN,))


def _split_index(name):
    head, br, tail = name.partition("[")
    return head, br + tail


def long_name(md, name):
    """The row name of attribute ``name`` (long or short: ``en`` / ``envelope``, ``dds[0]`` / ``dropoffDistance[0]``)
    on deformer modifier ``md``."""
    head, index = _split_index(name)
    for long, short, _lo, _hi in _maya_attrs(md):
        if head == short:
            return long + index
    return name


def short_name(md, name):
    """The short name of attribute ``name`` on ``md`` (``envelope`` -> ``en``); ``name`` when it has none here."""
    head, index = _split_index(long_name(md, name))
    return next((short + index for long, short, _lo, _hi in _maya_attrs(md) if long == head), name)


def hard_limits(md, name):
    """(hard minimum, hard maximum) of row ``name`` on ``md`` in Maya's units (None: no limit on that side)."""
    head = _split_index(long_name(md, name))[0]
    return next(((lo, hi) for long, _s, lo, hi in _maya_attrs(md) if long == head), (None, None))


def keyable_order(md, names):
    """[(name as listAttr -k writes it, row name)] of the row names ``names`` of ``md`` that are Maya keyable
    attributes, in Maya's listAttr -k order (a multi attribute without its index: ``dropoffDistance`` for the row
    ``dropoffDistance[0]``). A node with no Maya order: every row, in ``names`` order."""
    order = MAYA_ATTRS.get(base_of(md) or "")
    if order is None:
        return [(n, n) for n in names]
    heads = {_split_index(n)[0]: n for n in names}
    return [(long, heads[long]) for long, *_r in order if long in heads]


def attrs(md):
    """The Maya attributes of a kit deformer modifier, or None (not a kit deformer)."""
    base = base_of(md)
    if md.type in ('SIMPLE_DEFORM', 'WAVE', 'LATTICE'):
        from . import nonlinear_math
        if nonlinear_math.kind_of(md):
            return nonlinear_math.rows(md)
    if base == "bend" and md.type == 'SIMPLE_DEFORM':
        return _SD_BEND if md.deform_axis == 'Y' else _OLD_BEND
    if base in _OLD_NONLINEAR and md.type != 'NODES':
        from . import nonlinear_math
        return nonlinear_math.rows(md) if nonlinear_math.kind_of(md) else _OLD_NONLINEAR[base]
    if base == "shrinkWrap" and md.type == 'NODES':
        from . import shrink_wrap_nodes
        # a node made before its group had an input (Envelope) shows the rows it has
        return [a for a in _SW_NODE if shrink_wrap_nodes.ident(md, a.socket) is not None]
    if base in ("cluster", "softMod") and md.type == 'HOOK':
        return _hook_rows(md, base)
    return ATTRS.get(base) if base else None


def attr(md, name):
    """The Attr behind a virtual row name ``maya:<key>`` on modifier ``md``, or None."""
    if not name.startswith(PREFIX):
        return None
    for a in attrs(md) or ():
        if a.key == name[len(PREFIX):]:
            return a
    return None


HANDLE_TYPES = {'EMPTY', 'LATTICE'}
_HANDLE_FIELDS = ("object", "origin", "start_position_object")


def handle_of(md):
    """The lattice / handle object kit deformer modifier ``md`` takes, or None."""
    if md.type == 'NODES':
        from . import bend_deformer, nonlinear_nodes
        return bend_deformer.handle_of(md) or nonlinear_nodes.handle_of(md)
    return next((h for p in _HANDLE_FIELDS for h in [getattr(md, p, None)] if h is not None), None)


def drives(md, ob):
    """Kit deformer modifier ``md`` takes ``ob`` as its lattice / handle."""
    if base_of(md) is None:
        return False
    if md.type == 'NODES':
        return handle_of(md) == ob
    return any(getattr(md, p, None) == ob for p in _HANDLE_FIELDS)


def driven_modifiers(ob):
    """Kit deformer modifiers that ``ob`` drives (a lattice / handle object): Maya shows the deformer node in
    the handle's INPUTS (ffd1Lattice, bend1Handle)."""
    if ob is None or getattr(ob, "type", None) not in HANDLE_TYPES:
        return []
    return [md for o in bpy.data.objects for md in getattr(o, "modifiers", ()) if drives(md, ob)]


def node_modifiers(md):
    """Every modifier that is the same Maya deformer node as ``md``: one deformer made on several objects (Deform >
    Lattice on pCube1 and pCube2 = one ffd1) is a modifier of that name on each object, all driven by the same lattice /
    handle. ``md`` first; a modifier with no lattice / handle is a node of its own."""
    handle = handle_of(md) if base_of(md) is not None else None
    if handle is None:
        return [md]
    return [md] + [m for m in driven_modifiers(handle) if m.name == md.name and m != md]


def one_per_node(mods):
    """``mods`` with each Maya deformer node once (its first modifier): a lattice driving ffd1 on two objects lists
    ffd1 once, like Maya."""
    out, seen = [], set()
    for md in mods:
        handle = handle_of(md) if base_of(md) is not None else None
        key = (md.name, handle.as_pointer()) if handle is not None else None
        if key is not None and key in seen:
            continue
        if key is not None:
            seen.add(key)
        out.append(md)
    return out


# --- selection -------------------------------------------------------------------------------------------

_DEFORMABLE = {'MESH', 'LATTICE', 'CURVE', 'SURFACE'}


def _object_mode(context):
    if context.mode != 'OBJECT' and context.active_object is not None:
        bpy.ops.object.mode_set(mode='OBJECT')


def _deformed(context, exclude=None):
    """[(object, point indices or None = every point)] a new deformer deforms: ``deform_points.points`` (the picked
    components in Edit Mode, mesh vertices, lattice points or curve / surface CVs, else the selected deformable
    objects). Leaves object mode."""
    from . import deform_points
    return deform_points.points(context, exclude)


def _points(items, cvs=False):
    """World positions of the deformed points (undeformed: the bounding box follows the modifiers). ``cvs``: a whole
    curve / surface gives its CVs (Bezier: points and handles), not its finished shape."""
    pts = []
    for ob, idx in items:
        mw = ob.matrix_world
        if ob.type == 'MESH':
            vs = ob.data.vertices
            pts.extend(mw @ vs[i].co for i in (idx if idx is not None else range(len(vs))))
        elif ob.type == 'LATTICE':
            ps = ob.data.points
            pts.extend(mw @ ps[i].co for i in (idx if idx is not None else range(len(ps))))
        elif idx is not None:                              # picked CVs
            from . import deform_points
            pts.extend(mw @ co for co in deform_points.places(ob, idx))
        elif cvs and ob.type in ('CURVE', 'SURFACE'):
            from . import ffd_inside
            pts.extend(mw @ Vector(co) for co in ffd_inside.curve_places(ob))
        else:
            pts.extend(mw @ Vector(c) for c in ob.bound_box)
    return pts


def _bounds(items, cvs=False):
    pts = _points(items, cvs)
    if not pts:
        raise RuntimeError("Select objects or components to deform.")
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def _weights(ob, name, idx):
    """The deformer's weights = vertex group ``name``, weight 1 on its points (default weights)."""
    if not hasattr(ob, "vertex_groups") or ob.type not in {'MESH', 'LATTICE'}:
        return ""
    count = len(ob.data.vertices) if ob.type == 'MESH' else len(ob.data.points)
    vg = ob.vertex_groups.new(name=name)
    vg.add(list(idx) if idx is not None else list(range(count)), 1.0, 'REPLACE')
    return vg.name


def _add(ob, name, mtype, idx):
    md = ob.modifiers.new(name, mtype)
    group = _weights(ob, name, idx)
    if group and hasattr(md, "vertex_group"):
        md.vertex_group = group
    return md


def _base_hook(ob, name, driver, group, idx=None):
    """Hook ``<name>Base``: moves ``ob``'s points of ``group`` (or its CVs at places ``idx``, None = every one) by
    ``driver``'s transform since now (rest = none)."""
    hk = ob.modifiers.new(f"{name}Base", 'HOOK')
    hk.object = driver
    if group:
        hk.vertex_group = group
    else:
        from . import deform_points
        hk.vertex_indices_set(list(range(len(ob.data.vertices))) if ob.type == 'MESH'
                              else deform_points.hook_indices(ob, idx))
    hk.center = ob.matrix_world.inverted_safe() @ driver.matrix_world.translation     # scale 0
    hk.matrix_inverse = driver.matrix_world.inverted() @ ob.matrix_world
    return hk


def _link(context, ob):
    context.view_layer.active_layer_collection.collection.objects.link(ob)
    return ob


def _select_only(context, obs, active):
    for o in context.selected_objects:
        o.select_set(False)
    for o in obs:
        o.select_set(True)
    context.view_layer.objects.active = active


def _driver(context, components=False):
    """(deformed objects, driver) for deformers that read a second object: the driver is selected last
    (Blender's active object) — Maya: select the deformed objects, then the influence / target / curve.
    ``components``: in Edit Mode the picked points of the other edited objects (``deform_points.points``)."""
    from . import deform_points
    if not components:
        _object_mode(context)
    driver = context.active_object
    if driver is None or not driver.select_get():
        _object_mode(context)
        return [], None
    return deform_points.points(context, driver, context.selected_objects), driver


# --- creators -----------------------------------------------------------------------------------------------

def _lattice(context, v):
    items = _deformed(context)
    lo, hi = _bounds(items, cvs=True)          # Maya: the box of a curve's CVs
    name = new_name("ffd")
    lat = bpy.data.lattices.new(f"{name}LatticeShape")
    s, t, u = (max(2, int(x)) for x in v["divisions"])
    # the object first: a lattice used by an object keeps its -0.5..0.5 box when its points change, a bare one grows
    # to (points - 1) units
    lob = _link(context, bpy.data.objects.new(f"{name}Lattice", lat))
    lat.points_u, lat.points_v, lat.points_w = s, u, t           # Maya S T U along X Y Z; Maya Y = Blender Z
    from . import ffd_local
    ffd_local.adopt(lob)                                         # Maya: Local mode, Local Influence 2 2 2
    size = hi - lo
    big = max(size.x, size.y, size.z, 1e-6)
    # Maya's ffd1Lattice Scale = the box size in Maya units (#95): the cm factor goes in
    # delta_scale, so the Channel Box / AE Scale reads Maya's number and the world size stays the box
    u = units.maya_unit(context.scene)
    lob.delta_scale = (u, u, u)
    if v["center"]:
        lob.scale = tuple(max(c, big * 1e-3) / u for c in size)
        lob.location = (lo + hi) / 2
    # Maya: not centred = a box of one unit around the origin (-0.5..0.5), whatever the selection's size
    else:
        lob.location = Vector()
    context.view_layer.update()
    from . import deform_points, deformer_order, ffd_inside
    for ob, idx in items:
        group = _weights(ob, name, idx)
        if group or ob.type in ('CURVE', 'SURFACE'):
            # Maya deforms by the lattice relative to ffd1Base: moving / scaling ffd1Lattice carries the points.
            # Blender's lattice space moves with the lattice object (moving it changes nothing), so a Hook to the
            # lattice in front of the Lattice modifier is that base: it applies the lattice's transform since
            # creation, then the lattice deforms the points in its own (rest) space. Like Maya the base stays in
            # world space when the object moves (ffd_inside.follow).
            _base_hook(ob, name, lob, group, idx)
        md = ob.modifiers.new(name, 'LATTICE')
        md.object = lob
        if ob.type in ('CURVE', 'SURFACE'):
            md.use_apply_on_spline = True          # Maya deforms the CVs, not the finished curve
        if group:
            md.vertex_group = group
        if deform_points.is_partial(ob, idx):
            # Maya: only the picked CVs; Blender's Lattice modifier takes a curve whole (no weights on CVs)
            from . import nonlinear_math
            nonlinear_math.add_lattice(ob, md, idx)
        ffd_inside.add(md)                      # Maya: the points outside the lattice stay
        deformer_order.place_new(ob, name)      # after the deformers made before it, ffd1Base / Inside with it
    if v["auto_parent"]:
        from .parenting import set_parent_maya
        set_parent_maya(lob, items[0][0])
    ffd_inside.set_base(lob)                    # Maya ffd1Base: where the lattice is now, in world space
    _select_only(context, [lob], lob)                     # Maya: ffd1Lattice selected
    return lob


def _delta_mush(context, v):
    items = [(ob, idx) for ob, idx in _deformed(context) if ob.type == 'MESH']
    if not items:
        raise RuntimeError("Select a mesh to deform.")
    name = new_name("deltaMush")
    for ob, idx in items:
        md = _add(ob, name, 'CORRECTIVE_SMOOTH', idx)
        md.smooth_type = 'SIMPLE'
        md.rest_source = 'ORCO'
        md.iterations = int(v["iterations"])
        md.factor = float(v["step"])
        md.use_pin_boundary = bool(v["pin_border"])
    return items[0][0]


def _bind(ob, md):
    with bpy.context.temp_override(object=ob, active_object=ob):
        bpy.ops.object.surfacedeform_bind(modifier=md.name)
    bpy.context.view_layer.update()
    if not md.is_bound:
        raise RuntimeError(f"{md.name}: Blender couldn't bind {ob.name} to {md.target.name}.")


def _surface(context, base, render_influence=True, select_driver=True, components=False):
    """Wrap / Proximity Wrap: Surface Deform to the influence / driver (selected last). ``components``: in Edit Mode
    only the picked points follow it (their vertex group; the other points keep their place, like Maya's Wrap, and
    like Maya's Proximity Wrap made on the picked points and then given the driver). A Proximity Wrap on one object
    (no driver picked after it) has no driver yet, like Maya's: the Attribute Editor's Manage Drivers adds one."""
    items, drv = _driver(context, components=components)
    items = [(ob, idx) for ob, idx in items if ob.type == 'MESH']
    if base == "proximityWrap" and not items and drv is not None and drv.type == 'MESH':
        items, drv = [(ob, idx) for ob, idx in _deformed(context) if ob.type == 'MESH'], None
        if items:
            name = new_name(base)
            for ob, idx in items:
                _add(ob, name, 'SURFACE_DEFORM', idx)
            deformed = [ob for ob, _i in items]
            _select_only(context, deformed, deformed[0])
            return deformed[0]
    if drv is None or drv.type != 'MESH' or not items:
        raise RuntimeError("Select the object(s) to deform, then the influence object (a mesh).")
    name = new_name(base)
    for ob, idx in items:
        md = _add(ob, name, 'SURFACE_DEFORM', idx)
        if base == "proximityWrap":
            proximity_add_driver(md, drv)
            continue
        md.target = drv
        _bind(ob, md)
        # Surface Deform follows the influence's shape but not its transform; Maya's wrap follows both.
        # A Hook to the influence after it carries the points by the influence's transform since creation.
        _base_hook(ob, md.name, drv, md.vertex_group)
        from . import deformer_order
        deformer_order.place_new(ob, md.name)   # Blender puts the Hook early: wrap1Base goes right after wrap1
    if not render_influence:
        drv.hide_render = True
    deformed = [ob for ob, _i in items]
    _select_only(context, deformed + ([drv] if select_driver else []), deformed[0])
    return deformed[0]


def proximity_add_driver(md, drv):
    """Give the kit proximityWrap ``md`` the driver ``drv`` (Deform > Proximity Wrap with the driver picked last, the
    Attribute Editor's Manage Drivers > Add Selected as Driver). Like Maya, the points are bound to the driver's own
    shape without its transform, so they move by the driver's transform right away and follow it from then on.
    Blender's Surface Deform holds one driver: a new one replaces the old."""
    ob = md.id_data
    proximity_remove_driver(md)
    md.target = drv
    _bind(ob, md)
    # Surface Deform follows the driver's shape; a Hook to it after the node carries the points by its whole
    # transform (rest = no transform)
    hk = _base_hook(ob, md.name, drv, md.vertex_group)
    hk.center = ob.matrix_world.inverted_safe() @ Vector()
    hk.matrix_inverse = ob.matrix_world.copy()
    from . import deformer_order
    deformer_order.tidy(ob)                     # proximityWrap1Base right after its node
    ob.update_tag()


def proximity_remove_driver(md):
    """Take the driver off the kit proximityWrap ``md`` (Manage Drivers > Remove Selected as Driver): its points go
    back to their own place."""
    ob = md.id_data
    if md.is_bound:
        with bpy.context.temp_override(object=ob, active_object=ob):
            bpy.ops.object.surfacedeform_bind(modifier=md.name)       # bound: the same operator unbinds
    md.target = None
    hk = ob.modifiers.get(f"{md.name}Base")
    if hk is not None and hk.type == 'HOOK':
        ob.modifiers.remove(hk)
    ob.update_tag()


def _shrink_wrap(context, v):
    """Deform > ShrinkWrap: the kit's shrinkWrap node (operators/shrink_wrap_nodes.py) with the option values, every
    Projection."""
    from . import shrink_wrap_nodes
    # like Maya: in Edit Mode only the picked points (their vertex group) are wrapped
    items, drv = _driver(context, components=True)
    if drv is None or drv.type != 'MESH' or not items:
        raise RuntimeError("Select the object(s) to deform, then the target object (a mesh).")
    u = units.maya_unit(context.scene)
    values = {"Projection": shrink_wrap_nodes.PROJECTIONS.index(v["projection"]),
              "Closest If No Intersection": v.get("closest_if_no_intersection", False),
              "Reverse": v["reverse"], "Bidirectional": v["bidirectional"],
              "Bounding Box Center": v.get("bounding_box_center", False),
              "Along X": v["along_x"], "Along Y": v["along_y"], "Along Z": v["along_z"],
              "Offset": float(v["offset"]) * u, "Target Inflation": float(v.get("target_inflation", 0.0)) * u}
    name = new_name("shrinkWrap")
    for ob, idx in items:
        shrink_wrap_nodes.add(ob, name, _weights(ob, name, idx), drv, values)
    _select_only(context, [ob for ob, _i in items] + [drv], items[0][0])   # Maya: pCube1, pCube2
    return items[0][0]


def _curve_warp(context, v):
    # Maya's Curve Warp deforms whole objects: picked components (then the curve) make no node
    items, drv = _driver(context, components=True)
    if any(idx is not None for _ob, idx in items):
        raise RuntimeError("No deformable objects selected.")
    if drv is None or drv.type != 'CURVE' or not items:
        raise RuntimeError("Select the object(s) to deform, then the curve.")
    name = new_name("curveWarp")
    for ob, idx in items:
        md = _add(ob, name, 'CURVE', idx)
        md.object = drv
    _select_only(context, [ob for ob, _i in items], items[0][0])           # Maya: pCubeShape1
    return items[0][0]


def _wire(context, v):
    """Maya Wire: the deformed objects (or their picked points in Edit Mode), then the wire curve (Maya's Wire Tool
    picks them in that order); a kit wire per object named like the node, weights = vertex group of that name, base
    wire = a hidden copy of the curve. On a curve the wire takes its CVs (all or the picked ones) through a shape key
    (operators/nonlinear_math.py). Maya selects the curve afterwards."""
    from . import nonlinear_math, wire_deformer
    items, drv = _driver(context, components=True)
    items = [(ob, idx) for ob, idx in items if ob.type in ('MESH', 'CURVE') and ob != drv]
    if drv is None or drv.type != 'CURVE' or not items:
        raise RuntimeError("Select the object(s) to deform, then the wire curve.")
    name = new_name("wire")
    dropoff = float(v["dropoff"]) * units.maya_unit(context.scene)
    for ob, idx in items:
        group = _weights(ob, name, idx)
        md = wire_deformer.add_wire(context, ob, drv, name, group, dropoff, envelope=float(v["envelope"]))
        if ob.type == 'CURVE':
            nonlinear_math.add_node(ob, md, idx)
    _select_only(context, [drv], drv)                                      # Maya: curve1
    return drv


NONLINEAR = {'BEND': ("bend", 'BEND'), 'TWIST': ("twist", 'TWIST'), 'SQUASH': ("squash", 'STRETCH'),
             'FLARE': ("flare", 'TAPER'), 'SINE': ("sine", None), 'WAVE': ("wave", None)}


def _nl_values(kind, v):
    """The option window's values as the inputs of a kit nonlinear node (operators/nonlinear_nodes.py)."""
    out = {}
    if kind in ('TWIST', 'SQUASH', 'FLARE', 'SINE'):
        out.update({"Low Bound": float(v.get("low", -1.0)), "High Bound": float(v.get("high", 1.0))})
    if kind == 'TWIST':
        out["End Angle"] = math.radians(float(v.get("end_angle", 0.0)))         # the option window's degrees
    elif kind == 'SQUASH':
        out["Factor"] = float(v.get("factor", 0.0))
    elif kind == 'FLARE':
        out["End Flare X"] = float(v.get("end_flare", 1.0))
    else:
        out["Amplitude"] = float(v.get("amplitude", 0.0))
        out["Wavelength"] = float(v.get("wavelength", 2.0 if kind == 'SINE' else 1.0))
        if kind == 'WAVE':
            out["Max Radius"] = float(v.get("max_radius", 1.0))
    return out


def nonlinear_handle(context, name, items):
    """The handle ``name`` of a new nonlinear deformer on ``items`` (object, picked points or None), like Maya: at the
    centre of their CV box (a curve's or surface's control points, a Bezier point's handles too, not the drawn
    shape), not rotated, pointing up (Maya +Y = Blender +Z), one scale on all three axes = the box's largest
    half-width (0.5 on the unit cube; a flat circle's radius on its flat axis too). Its Scale reads that half-width
    in scene units (0.5 for a cube of 1 unit in a centimetre scene too): the unit factor goes in delta_scale, like
    the lattice's."""
    lo, hi = _bounds(items, cvs=True)
    handle = _link(context, bpy.data.objects.new(name, None))
    handle.empty_display_type = 'SINGLE_ARROW'
    handle.empty_display_size = 1.0
    handle.location = (lo + hi) / 2
    u = units.maya_unit(context.scene)
    s = max(max(hi - lo) / 2, 1e-6) / u
    handle.delta_scale = (u, u, u)
    handle.scale = (s, s, s)
    context.view_layer.update()
    return handle


def _nonlinear(context, kind, v):
    base, _method = NONLINEAR[kind]
    items = _deformed(context)
    name = new_name(base)
    handle = nonlinear_handle(context, f"{name}Handle", items)
    from . import deform_points
    for ob, idx in items:
        if deform_points.is_partial(ob, idx):
            # Maya: only the picked CVs; Blender keeps no weights on CVs, so the shape is a shape key on them
            from . import nonlinear_math
            vals = _nl_values(kind, v) if kind != 'BEND' else {
                "Curvature": math.radians(float(v.get("curvature", 0.0))), "Low Bound": float(v.get("low", -1.0)),
                "High Bound": float(v.get("high", 1.0))}
            nonlinear_math.add(ob, name, base, handle, "", vals, points=idx)
            continue
        if kind == 'BEND':
            c = math.radians(float(v.get("curvature", 0.0)))           # the option window's degrees
            low, high = float(v.get("low", -1.0)), float(v.get("high", 1.0))
            if ob.type in ('MESH', 'CURVE'):                 # a curve's control points bend the same way
                from . import bend_deformer
                bend_deformer.add(ob, name, handle, _weights(ob, name, idx), c, low, high)
                continue
            md = _add(ob, name, 'SIMPLE_DEFORM', idx)       # a lattice / surface: no Geometry Nodes there
            md.deform_method = 'BEND'
            md.deform_axis = 'Y'
            md.origin = handle
            sd_bend_set(md, c, low, high)
            continue
        if ob.type in ('MESH', 'CURVE'):                     # Maya's shape in the handle's space: Geometry Nodes
            from . import nonlinear_nodes
            nonlinear_nodes.add(ob, name, base, handle, _weights(ob, name, idx), _nl_values(kind, v))
            continue
        # a lattice / surface: no Geometry Nodes there; the same shape as a shape key (operators/nonlinear_math.py)
        from . import nonlinear_math
        nonlinear_math.add(ob, name, base, handle, _weights(ob, name, idx), _nl_values(kind, v))
    _select_only(context, [handle], handle)          # Maya: bend1Handle, bend1
    return handle


TEX_COORDS = {"World": 'GLOBAL', "Local": 'LOCAL', "UV": 'UV'}
TEX_DIRECTION = {"Normal": 'NORMAL', "Handle": 'Z', "Vector": 'RGB_TO_XYZ'}
TEX_SPACE = {"Object": 'LOCAL', "World": 'GLOBAL'}


def _texture(context, v):
    items = [(ob, idx) for ob, idx in _deformed(context) if ob.type == 'MESH']
    if not items:
        raise RuntimeError("Select a mesh to deform.")
    if v["direction"] == "Vector" and v["vector_space"] not in TEX_SPACE:
        raise RuntimeError("Blender displaces along object or world axes: Vector Space Tangent isn't available.")
    name = new_name("textureDeformer")
    # no texture yet: Maya's deformer moves nothing; Blender's Displace without a texture pushes by 1, an empty
    # ('NONE') texture by 0
    tex = bpy.data.textures.new(f"{name}Texture", 'NONE')
    strength = float(v["strength"])
    for ob, idx in items:
        md = _add(ob, name, 'DISPLACE', idx)
        md.texture = tex
        md.texture_coords = TEX_COORDS[v["point_space"]]
        md.direction = TEX_DIRECTION[v["direction"]]
        md.space = TEX_SPACE.get(v["vector_space"], 'LOCAL')
        md.strength = strength
        md.mid_level = -float(v["offset"]) / strength if abs(strength) > 1e-12 else 0.0
    return items[0][0]


# option window field defaults
DEFAULTS = {
    'LATTICE': {"divisions": (2, 5, 2), "center": True, "auto_parent": False},
    'DELTA_MUSH': {"iterations": 10, "step": 0.5, "pin_border": True},
    'WRAP': {"render_influence": False},
    'PROXIMITY_WRAP': {},
    'SHRINK_WRAP': {"projection": "Toward Inner Object", "closest_if_no_intersection": False, "bidirectional": False,
                    "reverse": False, "offset": 0.0,
                    "target_inflation": 0.0, "bounding_box_center": False,
                    "along_x": False, "along_y": False, "along_z": False},
    'BEND': {"low": -1.0, "high": 1.0, "curvature": 0.0},
    'TWIST': {"low": -1.0, "high": 1.0, "end_angle": 0.0},
    'SQUASH': {"low": -1.0, "high": 1.0, "factor": 0.0},
    'FLARE': {"low": -1.0, "high": 1.0, "end_flare": 1.0},
    'SINE': {"amplitude": 0.0, "wavelength": 2.0},
    'WAVE': {"max_radius": 1.0, "amplitude": 0.0, "wavelength": 1.0},
    'TEXTURE': {"point_space": "UV", "direction": "Handle", "vector_space": "Object", "strength": 1.0,
                "offset": 0.0},
    'CURVE_WARP': {},
    'WIRE': {"envelope": 1.0, "dropoff": 1.0},             # Wire Tool settings
}


def create(context, kind, values=None):
    """Make the Maya deformer ``kind`` on the selection with ``values`` (Maya option window values; missing =
    default). Raises RuntimeError with a Maya-style message when the selection doesn't fit."""
    v = {**DEFAULTS[kind], **(values or {})}
    if kind == 'LATTICE':
        return _lattice(context, v)
    if kind == 'DELTA_MUSH':
        return _delta_mush(context, v)
    if kind == 'WRAP':
        return _surface(context, "wrap", render_influence=v["render_influence"], select_driver=False,
                        components=True)
    if kind == 'PROXIMITY_WRAP':
        return _surface(context, "proximityWrap", components=True)
    if kind == 'SHRINK_WRAP':
        return _shrink_wrap(context, v)
    if kind == 'TEXTURE':
        return _texture(context, v)
    if kind == 'CURVE_WARP':
        return _curve_warp(context, v)
    if kind == 'WIRE':
        return _wire(context, v)
    return _nonlinear(context, kind, v)


KINDS = tuple((k, k.replace("_", " ").title(), "") for k in DEFAULTS)


class ALLSET_OT_deformer(bpy.types.Operator):
    """Make a Maya deformer on the selection with the default options (Maya Deform menu)"""
    bl_idname = "allset.deformer"
    bl_label = "Create Deformer"
    bl_options = {'REGISTER', 'UNDO'}

    kind: bpy.props.EnumProperty(items=KINDS, name="Deformer", options={'HIDDEN'})

    @classmethod
    @i18n.translated
    def description(cls, context, properties):
        return f"Maya Deform > {properties.kind.replace('_', ' ').title()}: the Blender modifier that does the same"

    def execute(self, context):
        from . import option_windows
        window = next((w for w in option_windows.WINDOWS if w.match == (self.bl_idname, {"kind": self.kind})), None)
        values = option_windows.saved(window.key) if window is not None else None
        try:
            create(context, self.kind, values)
        except RuntimeError as ex:
            self.report({'WARNING'}, str(ex))
            return {'CANCELLED'}
        return {'FINISHED'}


# --- Paint Weights -------------------------------------------------------------------------------------------

def _paint_candidates(context):
    """[(mesh, modifiers to prefer)]: the selected meshes, and the meshes a selected handle / lattice deforms
    (that handle's own deformer first)."""
    obs = [context.active_object] if context.active_object is not None else []
    obs += [o for o in context.selected_objects if o not in obs]
    out = []
    for ob in obs:
        if ob.type == 'MESH':
            out.append((ob, []))
        for md in driven_modifiers(ob):
            out.append((md.id_data, [md]))
        if ob.type == 'CURVE':                     # a wire curve: the meshes its kit wires deform
            from . import wire_deformer
            out.extend((o, [md]) for o, md in wire_deformer.wires_of_curve(ob))
    return out


def weight_group(md):
    """The vertex group name that holds kit deformer ``md``'s weights ('' = none): its own, or for a Geometry Nodes
    deformer (a mesh's bend, a wire) the group of its name."""
    return getattr(md, "vertex_group", "") or (md.name if md.type == 'NODES' else "")


def paint_group(ob, kind, prefer=()):
    """The vertex group that holds ``ob``'s weights of its newest deformer of Maya type ``kind`` (``prefer``:
    these modifiers first; None: no such deformer)."""
    if ob.type != 'MESH':
        return None
    if kind == "blendShape":
        key = ob.data.shape_keys
        if key is None or len(key.key_blocks) < 2:
            return None
        vg = ob.vertex_groups.get(key.name) or ob.vertex_groups.new(name=key.name)
        if not any(vg.index == g.group for v in ob.data.vertices for g in v.groups):
            vg.add(list(range(len(ob.data.vertices))), 1.0, 'REPLACE')     # Maya base weights 1
        for kb in key.key_blocks[1:]:
            if not kb.vertex_group:
                kb.vertex_group = vg.name
        return vg.name
    for md in list(prefer) + list(reversed(ob.modifiers)):
        group = weight_group(md)
        if node_type(md) == kind and group in ob.vertex_groups:
            return group
    return None


class ALLSET_OT_paint_deformer_weights(bpy.types.Operator):
    """Paint the weights of the selected object's deformer of this kind: Weight Paint on the deformer's vertex
    group (Maya Deform > Paint Weights)"""
    bl_idname = "allset.paint_deformer_weights"
    bl_label = "Paint Deformer Weights"
    bl_options = {'REGISTER', 'UNDO'}

    kind: bpy.props.StringProperty(name="Deformer", options={'HIDDEN'})

    def execute(self, context):
        if context.mode not in {'OBJECT', 'PAINT_WEIGHT'}:
            bpy.ops.object.mode_set(mode='OBJECT')
        for ob, prefer in _paint_candidates(context):
            group = paint_group(ob, self.kind, prefer)
            if group is None:
                continue
            if context.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            _select_only(context, [ob], ob)
            ob.vertex_groups.active_index = ob.vertex_groups[group].index
            bpy.ops.object.mode_set(mode='WEIGHT_PAINT')
            return {'FINISHED'}
        self.report({'WARNING'}, f"No {self.kind} deformer on the selected objects.")
        return {'CANCELLED'}


classes = (ALLSET_OT_deformer, ALLSET_OT_paint_deformer_weights)
