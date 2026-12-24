# SPDX-License-Identifier: GPL-3.0-or-later
"""maya.cmds look-alike: lattice, cluster, nonLinear, wire and sculpt, through the makers the Deform menus run
(``operators/deformers.create``, ``operators/cluster_soft_mod.make_cluster``, ``operators/deformers_205a.create``).

The points are the objects and components named (``pCube1``, ``pCube1.vtx[0:3]``, ``nurbsCircle1.cv[0:2]``), else
the selection like the menus (the picked components in Edit Mode, else the selected objects); the named ones reach
the makers through ``operators/deform_points.given``, so a command deforms the points the menu deforms with those
points picked.

- ``lattice [-divisions s t u] [-objectCentered b] [-ldivisions s t u]`` -> [ffd1, ffd1Lattice, ffd1Base]; not
  centred = a one-unit box around the origin, like Maya. ``lattice -e -ldv s t u ffd1`` sets Local Influence S / T / U
  of ffd1, ``lattice -q -ldv ffd1`` reads them; below 2 is Maya's error and nothing changes.
- ``cluster [-envelope e] [-relative false]`` -> [cluster1, cluster1Handle].
- ``nonLinear -type bend|twist|squash|flare|sine|wave`` with the node's attributes (``-curvature``, ``-lowBound``,
  ``-highBound``, ``-endAngle``, ``-factor``, ``-endFlareX``, ``-amplitude``, ``-wavelength``, ``-maxRadius``)
  -> [bend1, bend1Handle].
- ``wire -w curve2 [-envelope e] [-dropoffDistance 0 d]`` -> [wire1, curve2].
- ``sculpt [-mode] [-insideMode] [-maxDisplacement] [-dropoffType] [-dropoffDistance] [-objectCentered]``
  -> [sculpt1, sculptor1, sculpt1StretchOrigin]; like Maya's command, Maximum Displacement 1 and the sculptor at the
  origin unless given (the menu's options: 0.1, centred on the selection).
"""

import math
import re

import bpy

from .cmds_shim import _Flags, _flatten, _object, _to_rad, _view_layer

_COMPONENT = re.compile(r"^(.+)\.(vtx|cv)\[(\d+)(?::(\d+))?\]$")


def _items(cmd, args):
    """[(object, point indices or None = every point)] of the names in ``args`` (None: no names, the selection)."""
    from ..operators import deform_points
    names = [n for n in _flatten(args) if n is not None]
    if not names:
        return None
    out = {}
    for n in names:
        m = _COMPONENT.match(str(n)) if isinstance(n, str) else None
        if m is None:
            out[_object(n)] = None
            continue
        ob = _object(m.group(1))
        a = int(m.group(3))
        b = int(m.group(4)) if m.group(4) is not None else a
        kind = m.group(2)
        if kind == "vtx" and ob.type == 'MESH':
            count = len(ob.data.vertices)
        elif kind == "cv" and ob.type == 'CURVE':
            from ..operators.cluster_soft_mod import control_points
            count = len(control_points(ob))
        else:
            raise RuntimeError(f"{cmd}: {n} is not a mesh vertex or a curve CV")
        if b >= count or a > b:
            raise RuntimeError(f"{cmd}: {n} is out of range")
        if ob in out and out[ob] is None:
            continue
        out.setdefault(ob, []).extend(range(a, b + 1))
    return [(ob, deform_points.whole(ob, idx) if idx is not None else None) for ob, idx in out.items()]


def _make(cmd, items, make):
    """``make()`` on the named points (``items``) or on the selection; a maker's RuntimeError is the command's."""
    from ..operators import deform_points
    _view_layer()
    if items is None:
        return make()
    with deform_points.given(items):
        return make()


def _name(ob):
    return ob.name if ob is not None else None


# --- lattice ---------------------------------------------------------------------------------------------------

def _local_divisions(local):
    """``-ldivisions s t u`` as three numbers; below 2 is Maya's error (nothing changes)."""
    local = tuple(float(x) for x in _flatten([local]))
    if len(local) != 3:
        raise RuntimeError("lattice: -ldivisions needs three numbers")
    if min(local) < 2:
        raise RuntimeError("Number of divisions cannot be less than 2.")
    return local


def _ffd_node(args):
    """(object, kit ffd modifier) of the ffd node named in ``args`` (``lattice -e`` / ``-q``)."""
    from ..operators import deformers
    from .cmds_node_attrs import node
    names = [str(n) for n in _flatten(args) if n is not None]
    if len(names) != 1:
        raise RuntimeError("lattice: -edit and -query take one ffd node")
    hit = node(names[0])
    if hit is None or deformers.base_of(hit[1]) != "ffd":
        raise RuntimeError(f"No object matches name: {names[0]}")
    return hit


def lattice(*args, **kwargs):
    """``lattice -divisions 2 5 2 -objectCentered true -ldivisions 2 2 2 pCube1``; ``lattice -e -ldv 3 3 3 ffd1``;
    ``lattice -q -ldv ffd1`` -> [s, t, u]."""
    from ..operators import deformers, ffd_local
    f = _Flags("lattice", kwargs)
    edit = bool(f.get("edit", "e", False))
    query = bool(f.get("query", "q", False))
    if edit or query:
        local = f.get("ldivisions", "ldv", None)
        f.done()
        _ob, md = _ffd_node(args)
        if query:
            if not local:
                raise RuntimeError("lattice: -query reads -ldivisions")
            return [ffd_local.get(md, a) for a in ffd_local.AXES]
        if local is None:
            raise RuntimeError("lattice: -edit sets -ldivisions")
        ffd_local.set_node(md, _local_divisions(local))
        return None
    divisions = f.get("divisions", "dv", deformers.DEFAULTS['LATTICE']["divisions"])
    centred = bool(f.get("objectCentered", "oc", False))
    local = f.get("ldivisions", "ldv", None)  # = Local Influence S / T / U
    f.done()
    divisions = tuple(int(x) for x in _flatten([divisions]))
    if len(divisions) != 3:
        raise RuntimeError("lattice: -divisions needs three numbers")
    if local is not None:
        local = _local_divisions(local)
    items = _items("lattice", args)
    name = deformers.new_name("ffd")
    lob = _make("lattice", items, lambda: deformers.create(
        bpy.context, 'LATTICE', {"divisions": divisions, "center": centred}))
    if local is not None and lob is not None:
        ffd_local.set_lattice(lob, local)
    return [name, _name(lob), f"{name}Base"]


# --- cluster ---------------------------------------------------------------------------------------------------

def cluster(*args, **kwargs):
    """``cluster -envelope 1 pCube1.vtx[0:3]``; ``-relative`` only off (the cluster follows its handle's world
    position)."""
    from ..operators import cluster_soft_mod
    f = _Flags("cluster", kwargs)
    envelope = float(f.get("envelope", "en", 1.0))
    relative = bool(f.get("relative", "rel", False))
    f.done()
    if relative:
        raise RuntimeError("cluster: -relative is not available (the cluster follows its handle's world position)")
    items = _items("cluster", args)
    made = _make("cluster", items, lambda: cluster_soft_mod.make_cluster(bpy.context, envelope))
    if made is None:
        raise RuntimeError("Select components or an object")
    name, handle = made
    return [name, handle.name]


# --- nonLinear -------------------------------------------------------------------------------------------------

def _degrees(v):
    """An angle in the scene's rotation unit as the option window's degrees."""
    return math.degrees(_to_rad(float(v)))


# Maya type -> (kit kind, {flag: (option window value, converter)})
_BOUNDS = {"lowBound": ("low", float), "highBound": ("high", float)}
_NONLINEAR = {
    "bend": ('BEND', {"curvature": ("curvature", _degrees), **_BOUNDS}),
    "twist": ('TWIST', {"endAngle": ("end_angle", _degrees), **_BOUNDS}),
    "squash": ('SQUASH', {"factor": ("factor", float), **_BOUNDS}),
    "flare": ('FLARE', {"endFlareX": ("end_flare", float), **_BOUNDS}),
    "sine": ('SINE', {"amplitude": ("amplitude", float), "wavelength": ("wavelength", float)}),
    "wave": ('WAVE', {"amplitude": ("amplitude", float), "wavelength": ("wavelength", float),
                      "maxRadius": ("max_radius", float)}),
}


def nonLinear(*args, **kwargs):
    """``nonLinear -type bend -lowBound -1 -highBound 1 -curvature 0 pCube1``."""
    from ..operators import deformers
    f = _Flags("nonLinear", kwargs)
    kind = f.get("type", "typ")
    if kind not in _NONLINEAR:
        raise RuntimeError(f"nonLinear: -type must be one of {', '.join(_NONLINEAR)}")
    key, fields = _NONLINEAR[kind]
    values = {}
    for flag, (field, conv) in fields.items():
        v = f.get(flag)
        if v is not None:
            values[field] = conv(v)
    f.done()
    items = _items("nonLinear", args)
    name = deformers.new_name(kind)
    handle = _make("nonLinear", items, lambda: deformers.create(bpy.context, key, values))
    return [name, _name(handle)]


# --- wire ------------------------------------------------------------------------------------------------------

def _dropoff(v):
    """``-dropoffDistance 0 d`` (index, distance; the kit wire has one wire) or a distance."""
    v = list(_flatten([v]))
    if len(v) == 1:
        return float(v[0])
    if len(v) == 2 and int(v[0]) == 0:
        return float(v[1])
    raise RuntimeError("wire: -dropoffDistance takes the wire index 0 and a distance")


def wire(*args, **kwargs):
    """``wire -w curve1 -envelope 1 -dropoffDistance 0 1 pPlane1`` -> [wire1, curve1]: the deformed objects (or the
    selection), then the wire curve, like the Wire Tool."""
    from ..operators import dag, deformers
    from .cmds_shim import _selection
    f = _Flags("wire", kwargs)
    curve = f.get("wire", "w")
    values = {}
    envelope = f.get("envelope", "en")
    if envelope is not None:
        values["envelope"] = float(envelope)
    dropoff = f.get("dropoffDistance", "dds")
    if dropoff is not None:
        values["dropoff"] = _dropoff(dropoff)
    f.done()
    curves = [n for n in _flatten([curve]) if n is not None] if curve is not None else []
    if len(curves) != 1:
        raise RuntimeError("wire: -wire needs one wire curve")
    curve = _object(curves[0])
    items = _items("wire", args)
    deformed = [ob for ob, _idx in items] if items is not None else [o for o in _selection() if o != curve]
    # the Wire Tool's order: the deformed objects, then the wire curve
    dag.set_picked(bpy.context, [o for o in deformed if o != curve] + [curve])
    name = deformers.new_name("wire")
    _make("wire", items, lambda: deformers.create(bpy.context, 'WIRE', values))
    return [name, curve.name]


# --- sculpt ----------------------------------------------------------------------------------------------------

def _choice(cmd, flag, v, names):
    if isinstance(v, int) and not isinstance(v, bool) and 0 <= v < len(names):
        return names[v]
    found = next((n for n in names if n.lower() == str(v).lower()), None)
    if found is None:
        raise RuntimeError(f"{cmd}: -{flag} must be one of {', '.join(n.lower() for n in names)}")
    return found


def sculpt(*args, **kwargs):
    """``sculpt -mode stretch -insideMode even -maxDisplacement 0.1 -dropoffType linear -dropoffDistance 1
    -groupWithLocator 0 -objectCentered 1 pCube1``."""
    from ..operators import deformers, deformers_205a as tss
    f = _Flags("sculpt", kwargs)
    values = {"centered": bool(f.get("objectCentered", "oc", False)), "max_displacement": 1.0}
    for flag, short, field, names in (("mode", "m", "mode", tss.SCULPT_MODES),
                                      ("insideMode", "im", "inside_mode", tss.INSIDE_MODES),
                                      ("dropoffType", "dt", "dropoff_type", tss.DROPOFF_TYPES)):
        v = f.get(flag, short)
        if v is not None:
            values[field] = _choice("sculpt", flag, v, names)
    for flag, short, field in (("maxDisplacement", "mxd", "max_displacement"),
                               ("dropoffDistance", "dds", "dropoff_distance")):
        v = f.get(flag, short)
        if v is not None:
            values[field] = float(v)
    if f.get("groupWithLocator", "gwl", False):
        raise RuntimeError("sculpt: -groupWithLocator is not available (the sculptor and its origin stay separate)")
    f.done()
    items = _items("sculpt", args)
    name = deformers.new_name("sculpt")
    sculptor = _make("sculpt", items, lambda: tss.create(bpy.context, 'SCULPT', values))
    origin = bpy.data.objects.get(f"{name}StretchOrigin")
    return [name, _name(sculptor), _name(origin)]

