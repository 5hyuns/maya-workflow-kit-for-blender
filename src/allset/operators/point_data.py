# SPDX-License-Identifier: GPL-3.0-or-later
"""Skin weights and shape key positions of the points a mesh tool makes or moves: a point placed as a mix of others gets
the same mix of their weights and shape key positions, so a skinned or shaped mesh keeps deforming as one surface.
``Row`` = the data of one point, with the arithmetic of a Vector (``read`` / ``write``); ``mix`` = a new point from
weighted points; ``follow`` = a new point that was moved away from the one it comes from; ``scratch_mesh`` = a mesh to
put a BMesh in and take it out again with its shape keys; ``Painted`` ... = weights and shape keys made on the result
of a polygon node, kept when its values change (``extrude_rebuild``, ``model_history``).
"""

from contextlib import contextmanager

import bpy
from mathutils import Vector
from mathutils.kdtree import KDTree

TINY = 1e-6         # a smaller weight is left out


class Row:
    """Weights ({group: weight}) and shape key positions ([Vector]) of a point."""
    __slots__ = ("weights", "shapes")

    def __init__(self, weights, shapes):
        self.weights, self.shapes = weights, shapes

    def copy(self):
        return Row(dict(self.weights), [s.copy() for s in self.shapes])

    def __add__(self, other):
        weights = dict(self.weights)
        for g, w in other.weights.items():
            weights[g] = weights.get(g, 0.0) + w
        return Row(weights, [a + b for a, b in zip(self.shapes, other.shapes)])

    def __mul__(self, f):
        return Row({g: w * f for g, w in self.weights.items()}, [s * f for s in self.shapes])

    __rmul__ = __mul__

    def __truediv__(self, f):
        return self * (1.0 / f)

    def lerp(self, other, t):
        return self * (1.0 - t) + other * t


def layers(bm):
    """(deform layer or None, [shape key layers]) of ``bm``, or None when its points carry neither."""
    deform, shapes = bm.verts.layers.deform.active, list(bm.verts.layers.shape.values())
    return (deform, shapes) if deform is not None or shapes else None


def read(v, ls):
    deform, shapes = ls
    return Row(dict(v[deform].items()) if deform is not None else {}, [v[s].copy() for s in shapes])


def write(v, ls, row):
    deform, shapes = ls
    if deform is not None:
        dv = v[deform]
        dv.clear()
        for g, w in row.weights.items():
            if w > TINY:
                dv[g] = w
    for layer, co in zip(shapes, row.shapes):
        v[layer] = co


def total(rows):
    """The sum of Rows or Vectors."""
    rows = iter(rows)
    acc = next(rows).copy()
    for r in rows:
        acc = acc + r
    return acc


def mix(bm, v, parts):
    """``v`` gets the weights and shape key positions of ``parts`` ([(vertex, share)])."""
    ls = layers(bm)
    if ls is not None:
        write(v, ls, total(read(p, ls) * share for p, share in parts))


def follow(v, ls, row, offset):
    """``v``, ``offset`` away from the point ``row`` was read from: its weights, and in every shape key the same
    offset."""
    if ls is not None:
        offset = Vector(offset)
        write(v, ls, Row(row.weights, [s + offset for s in row.shapes]))


def new_scratch(name, like=None):
    """A mesh to put a BMesh in. With ``like`` (a mesh with shape keys) it has the same shape keys, so that a BMesh of
    that mesh written to it and read back still belongs to them. ``free_scratch`` removes it."""
    me = like.copy() if like is not None and like.shape_keys is not None else bpy.data.meshes.new(name)
    me.name = name
    return me


def free_scratch(me):
    key = me.shape_keys
    bpy.data.batch_remove([me] if key is None else [me, key])


@contextmanager
def scratch_mesh(name, like=None):
    """``new_scratch`` for a ``with`` block."""
    me = new_scratch(name, like)
    try:
        yield me
    finally:
        free_scratch(me)


# --- data painted on a polygon node's result -----------------------------------------------------------------------

class Painted:
    """The weights and shape key offsets of every point of a mesh, by vertex number, and where the points were."""

    def __init__(self, bm, active=0):
        ls = layers(bm)
        self.active = active
        self.rows = [_offsets(read(v, ls), active) for v in bm.verts] if ls is not None else []
        self.places = [v.co.copy() for v in bm.verts] if ls is not None else []

    def seen_from(self, active):
        """The same with the offsets counted from shape key number ``active``."""
        if active != self.active:
            self.active = active
            for row in self.rows:
                _offsets(row, active)
        return self

    def token(self):
        """Equal for two meshes whose points carry the same data."""
        return hash(tuple((tuple(sorted((g, round(w, 5)) for g, w in r.weights.items() if w > TINY)),
                           tuple(round(x, 5) for s in r.shapes for x in s - r.shapes[0])) for r in self.rows))

    def nearest(self, points):
        """The row of the point nearest to each of ``points``; of points in one place the first (an extrusion that
        wasn't moved yet: the old point, not the new one)."""
        tree = KDTree(len(self.places))
        for i, co in enumerate(self.places):
            tree.insert(co, i)
        tree.balance()
        out = []
        for p in points:
            _co, i, distance = tree.find(p)
            out.append(self.rows[min([i, *(j for _c, j, _d in tree.find_range(p, distance + 1e-6))])])
        return out


def _offsets(row, active):
    """``row`` with its shape key positions as offsets from the shape key the mesh shows (number ``active``)."""
    if row.shapes:
        shown = row.shapes[active if active < len(row.shapes) else 0].copy()
        row.shapes = [s - shown for s in row.shapes]
    return row


def shown_key(ob):
    """The number of the shape key the BMesh of ``ob`` has its positions from."""
    return ob.active_shape_key_index if ob.mode == 'EDIT' and ob.data.shape_keys is not None else 0


def put(bm, rows):
    """``bm``'s points get ``rows`` (offsets like ``Painted.rows``), one per vertex."""
    if any(r.weights for r in rows):
        bm.verts.layers.deform.verify()
    ls = layers(bm)
    if ls is None:
        return
    for v, r in zip(bm.verts, rows):
        write(v, ls, Row(r.weights, [v.co + s for s in r.shapes]))


def base_key(source, active):
    """The number of the shape key the positions of BMesh ``source`` (a node's input) belong to: ``active``, or the
    first when ``source`` is from before the mesh had shape keys."""
    return active if source.verts.layers.shape else 0


def show(bm, active):
    """``bm``'s points go to their place in shape key number ``active``."""
    keys = bm.verts.layers.shape.values()
    if active < len(keys):
        for v in bm.verts:
            v.co = v[keys[active]]


def settle_shapes(bm, active):
    """After a node moved new points: every shape key has them at the same offset from the one the mesh shows."""
    ls = layers(bm)
    if ls is not None and ls[1]:
        for v in bm.verts:
            row = _offsets(read(v, ls), active)
            for layer, s in zip(ls[1], row.shapes):
                v[layer] = v.co + s


def painted_since(rec, bm, active):
    """What was painted (weights) or sculpted (shape keys) on ``rec``'s result after the kit made it: a ``Painted``, or
    None when the points still carry what the node gave them."""
    if layers(bm) is None:
        return None
    now = Painted(bm, active)
    if now.token() != rec.data_token:
        rec.painted = now
    return rec.painted.seen_from(active) if rec.painted is not None else None


def note(rec, bm):
    """Remember what the points of ``rec``'s new result carry."""
    rec.data_token = Painted(bm).token() if layers(bm) is not None else None
