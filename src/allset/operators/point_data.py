# SPDX-License-Identifier: GPL-3.0-or-later
"""Skin weights and shape key positions of the points a mesh tool makes or moves: a point placed as a mix of others gets
the same mix of their weights and shape key positions, so a skinned or shaped mesh keeps deforming as one surface.
``Row`` = the data of one point, with the arithmetic of a Vector (``read`` / ``write``); ``mix`` = a new point from
weighted points; ``follow`` = a new point that was moved away from the one it comes from; ``scratch_mesh`` = a mesh to
put a BMesh in and take it out again with its shape keys.
"""

from contextlib import contextmanager

import bpy
from mathutils import Vector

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


@contextmanager
def scratch_mesh(name, like=None):
    """A temporary mesh. With ``like`` (a mesh with shape keys) it has the same shape keys, so that a BMesh of that
    mesh written to it and read back still belongs to them."""
    me = like.copy() if like is not None and like.shape_keys is not None else bpy.data.meshes.new(name)
    key = me.shape_keys
    me.name = name
    try:
        yield me
    finally:
        bpy.data.batch_remove([me] if key is None else [me, key])
