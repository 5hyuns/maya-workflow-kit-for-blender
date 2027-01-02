# SPDX-License-Identifier: GPL-3.0-or-later
"""ffd Local Influence S / T / U: how many lattice points along each lattice direction move a point.

Maya makes a lattice in Local mode (Deform > Lattice, the script command ``lattice``) with Local Influence 2 2 2,
and each value takes 2..30 (below 2 or past 30 is refused; the script command setAttr gives Maya's error and the
value stays). In Local mode, along one direction with L lattice points and influence n (m = the smaller of n and L),
a point at lattice place u (0 .. L - 1) is moved by the m points of a window that starts at
a = floor(u) - floor((m - 1) / 2) (counted from the lattice cell the point is in), kept inside the lattice, each
weighted by its Bernstein polynomial of degree m - 1 at t = (u - a) / (m - 1); the three directions multiply. An
influence of L or more on a direction gives the same points as Local off there. With 2 that is the two lattice points around the point,
linearly: a point on a lattice point follows it all the way, one half way to the next point takes half.

The kit's lattice is Blender's Lattice modifier, and the direction's interpolation decides the weights: Linear is
exactly Maya's Local Influence 2 (and any value on a direction of 2 points). For 3 and up on a direction of 3 points
or more Blender has no Bernstein window; the kit takes its B-spline there (a wider, smoother reach, not Maya's
weights).

The values are kept on the lattice object (``allset_ffd_localInfluenceS`` ...), so a lattice driving one ffd on
several objects has one value, and a key on it is one animation curve. ``get`` / ``set_`` are the one way every
entry (Channel Box, Attribute Editor, the script commands setAttr / getAttr / setKeyframe) reads and writes them;
``apply`` makes the lattice's interpolation follow them (also after a key, a frame change or a change of the
lattice's divisions). A lattice the kit made before keeps working: on load it takes Local Influence 2 2 2 like a
new one.
"""

import math

import bpy

from . import frame_state

MARK = "allset_ffd_local"          # on the lattice data: the kit keeps its interpolation to these values
VERSION = 1
LIMITS = (2, 30)
DEFAULT = 2
AXES = ("S", "T", "U")
# Maya S / T / U = Blender lattice u / w / v (Maya Y = Blender Z; deformers._lattice)
_POINTS = {"S": "points_u", "T": "points_w", "U": "points_v"}
_INTERP = {"S": "interpolation_type_u", "T": "interpolation_type_w", "U": "interpolation_type_v"}


def prop(axis):
    return "allset_ffd_localInfluence" + axis


def path(axis):
    """The data path, on the kit ffd modifier, of Local Influence ``axis`` (what a key on it animates)."""
    return f'object["{prop(axis)}"]'


def _lattice(md):
    lob = getattr(md, "object", None)
    return lob if lob is not None and lob.type == 'LATTICE' else None


def clamp(value):
    """A whole number in 2..30; a half rounds up like Maya (2.5 -> 3)."""
    lo, hi = LIMITS
    return max(lo, min(hi, int(math.floor(float(value) + 0.5))))


def get(md, axis):
    """Local Influence ``axis`` (S / T / U) of the kit ffd modifier ``md``."""
    lob = _lattice(md)
    if lob is None:
        return DEFAULT
    try:
        return clamp(lob.get(prop(axis), DEFAULT))
    except (TypeError, ValueError):
        return DEFAULT


def set_(md, axis, value):
    """Set Local Influence ``axis`` of ``md`` (2..30, a whole number); the points follow right away."""
    lob = _lattice(md)
    if lob is None:
        return
    lob[prop(axis)] = clamp(value)
    apply(lob)


def set_lattice(lob, values):
    """Local Influence S / T / U of the lattice object ``lob`` at once (the script command ``lattice -ldv``)."""
    for axis, value in zip(AXES, values):
        lob[prop(axis)] = clamp(value)
    apply(lob)


def set_node(md, values):
    """Local Influence S / T / U of the kit ffd modifier ``md`` at once (``lattice -e -ldv s t u ffd1``). Maya's
    ``-ldv`` also turns Local mode on; the kit's ffd is always in Local mode."""
    lob = _lattice(md)
    if lob is not None:
        set_lattice(lob, values)


def interpolation(influence, points):
    """Blender's interpolation for one lattice direction of ``points`` points with Local Influence ``influence``."""
    return 'KEY_LINEAR' if influence <= 2 or points <= 2 else 'KEY_BSPLINE'


def apply(lob):
    """Lattice ``lob``'s interpolation per direction from its Local Influence values (writes only what changed)."""
    from .. import update_summary
    lat = lob.data
    if lat.get(MARK) != VERSION:
        update_summary.wrote()
        lat[MARK] = VERSION
    for axis in AXES:
        try:
            n = clamp(frame_state.now(lob).get(prop(axis), DEFAULT))
        except (TypeError, ValueError):
            n = DEFAULT
        want = interpolation(n, getattr(lat, _POINTS[axis]))
        if getattr(lat, _INTERP[axis]) != want:
            update_summary.wrote()
            setattr(lat, _INTERP[axis], want)
            frame_state.tag(lob)


def adopt(lob):
    """A lattice the kit makes (or made before): Maya's Local Influence 2 2 2 where it has no value yet."""
    for axis in AXES:
        if prop(axis) not in lob:
            lob[prop(axis)] = DEFAULT
    apply(lob)


def rows():
    """The Channel Box rows Local Influence S / T / U (after Envelope, Maya's order)."""
    from .deformers import Attr
    return [Attr("localInfluence" + a, "Local Influence " + a, "INT",
                 (lambda md, a=a: get(md, a)), (lambda md, v, a=a: set_(md, a, v)), ((path(a), -1),))
            for a in AXES]


_busy = [False]


def sync_all():
    """Every kit lattice's interpolation follows its values (a key on a value, a frame change, new divisions). With
    no lattice marked by the kit it reads nothing more."""
    if _busy[0]:
        return
    marked = {lat for lat in bpy.data.lattices if MARK in lat}
    if not marked:
        return
    _busy[0] = True
    try:
        for ob in [o for o in bpy.data.objects if o.type == 'LATTICE' and o.data in marked]:
            apply(ob)
        from . import ffd_inside
        ffd_inside.sync_all()          # the points outside the lattice: its base's rest matrix
    except ReferenceError:
        pass
    finally:
        _busy[0] = False


def upgrade():
    """Lattices of kit ffd nodes made before (no values yet) take Maya's Local Influence 2 2 2; their meshes leave
    the points outside the lattice alone (``ffd_inside``)."""
    from . import deformers, ffd_inside
    ffd_inside.upgrade()
    if not any(MARK not in lat for lat in bpy.data.lattices):
        return
    for ob in bpy.data.objects:
        for md in getattr(ob, "modifiers", ()):
            if md.type == 'LATTICE' and deformers.base_of(md) == "ffd":
                lob = _lattice(md)
                if lob is not None and MARK not in lob.data:
                    adopt(lob)


@bpy.app.handlers.persistent
def _on_update(_scene=None, depsgraph=None):
    if not frame_state.waits(depsgraph):
        with frame_state.reading(depsgraph):
            sync_all()


@bpy.app.handlers.persistent
def _on_load(*_args):
    upgrade()


_HANDLERS = (("depsgraph_update_post", _on_update), ("frame_change_post", _on_update), ("load_post", _on_load))


def register_handlers():
    for attr, fn in _HANDLERS:
        lst = getattr(bpy.app.handlers, attr)
        if fn not in lst:
            lst.append(fn)
    frame_state.follow(sync_all)


def unregister_handlers():
    for attr, fn in _HANDLERS:
        lst = getattr(bpy.app.handlers, attr)
        if fn in lst:
            lst.remove(fn)
    frame_state.leave(sync_all)
