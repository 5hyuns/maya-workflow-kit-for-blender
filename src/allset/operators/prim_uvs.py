# SPDX-License-Identifier: GPL-3.0-or-later
"""Create UVs choices of the polygon primitives, like Maya's.

The shape builders lay out the UVs of the Create menu's choice (``MENU``: Normalize and Preserve Aspect Ratio, the
cube's Normalize Collectively and Preserve Aspect Ratio). Every other choice is that layout moved part by part:

- Cylinder / Prism / Helix: the bottom cap, the side strip and the top cap each get their own scale and offset.
  Normalization Off: the side strip fills u 0..1, v 0..1, the caps sit below (v -1..0) and above (v 1..2) it, each
  1 unit across. Normalize: the side strip fills u 0..1, v 0.25..0.75, the caps fill v 0..0.25 and 0.75..1 squashed
  to a quarter of their height, both moved 0.00188 to the right.
- Pyramid: Normalization Off doubles the layout (sides v 0..1, base below them, v -1..0); Normalize keeps v and
  doubles u (the base's points moved 0.00188 to the right, all but its centre).
- Cube: Normalization Off = the cross 4 units tall, u -1..2; Normalize Each Face Separately = every side of the cube
  fills 0..1 on its own; Normalize Collectively = the cross stretched to u 0..1 (its three columns 0.33, 0.33333 and
  0.33667 wide).

Pure Python: ``apply`` returns the shape with its UVs for the chosen value.
"""

from .prim_nodes import Mesh

# node type -> the createUVs value the shape builder lays out
MENU = {"polyCylinder": 3, "polyPrism": 3, "polyHelix": 3, "polyPyramid": 3, "polyCube": 4}

# part -> (u scale, u offset, v scale, v offset)
_TUBE = {1: {"low": (3.2, -1.1, 3.2, -1.0), "side": (4.0, -1.5, 8.0 / 3.0, -5.0 / 6.0),
             "high": (3.2, -1.1, 3.2, -1.2)},
         2: {"low": (3.2, -1.09812, 0.8, 0.0), "side": (4.0, -1.5, 4.0 / 3.0, -1.0 / 6.0),
             "high": (3.2, -1.09812, 0.8, 0.2)}}
_PYRAMID = {1: {"cap": (2.0, -0.5, 2.0, -1.0), "side": (2.0, -0.5, 2.0, -1.0)},
            2: {"cap": (2.0, -0.49812, 1.0, 0.0), "side": (2.0, -0.5, 1.0, 0.0)}}
_CUBE_OFF = (4.0, -1.5, 4.0, 0.0)
# Normalize Collectively: the cross's column edges u 0.125 / 0.375 / 0.625 / 0.875 go to these
_CUBE_COLUMNS = ((0.125, 0.0), (0.375, 0.33), (0.625, 0.66333), (0.875, 1.0))
_CELL = 0.25          # one side of the cube in the menu layout


def _tube_part(face):
    v = sum(c[1] for c in face) / len(face)
    return "low" if v < 0.3125 else ("high" if v > 0.6875 else "side")


def _pyramid_part(face):
    return "cap" if sum(c[1] for c in face) / len(face) < 0.5 else "side"


def _is_centre(c):
    return abs(c[0] - 0.5) < 1e-9 and abs(c[1] - 0.25) < 1e-9


def _affine(face, m):
    su, ou, sv, ov = m
    return [(su * u + ou, sv * v + ov) for u, v in face]


def _columns(u):
    for (a0, b0), (a1, b1) in zip(_CUBE_COLUMNS, _CUBE_COLUMNS[1:]):
        if u <= a1 + 1e-9:
            return b0 + (b1 - b0) * (u - a0) / (a1 - a0)
    return 1.0


def _each_face(face):
    """The face's cube side (its cell of the cross) stretched to 0..1."""
    cu = sum(c[0] for c in face) / len(face)
    cv = sum(c[1] for c in face) / len(face)
    u0 = 0.125 + _CELL * int((cu - 0.125) // _CELL)
    v0 = _CELL * int(cv // _CELL)
    return [((u - u0) / _CELL, (v - v0) / _CELL) for u, v in face]


def _remap(node_type, value, face):
    if node_type == "polyCube":
        if value == 1:
            return _affine(face, _CUBE_OFF)
        if value == 2:
            return _each_face(face)
        return [(_columns(u), v) for u, v in face]
    if node_type == "polyPyramid":
        part = _pyramid_part(face)
        out = _affine(face, _PYRAMID[value][part])
        if part == "cap" and value == 2:      # the base's centre point stays where the sides' rule puts it
            side = _PYRAMID[2]["side"]
            out = [_affine([c], side)[0] if _is_centre(c) else o for c, o in zip(face, out)]
        return out
    return _affine(face, _TUBE[value][_tube_part(face)])


def apply(node_type, value, mesh):
    """``mesh`` (built with the ``MENU`` layout) with the UVs of Create UVs = ``value``; 0 (no UVs) and the menu's
    own value leave it as it is."""
    menu = MENU.get(node_type)
    if menu is None or not mesh.uvs or value in (0, menu) or value is None:
        return mesh
    value = int(value)
    return Mesh(mesh.verts, mesh.faces, [_remap(node_type, value, f) for f in mesh.uvs], mesh.hard, mesh.edges)
