# SPDX-License-Identifier: GPL-3.0-or-later
"""Backface Culling and the marquee (#787): like Maya, a marquee or lasso with Backface Culling on leaves out the
components the culling hides, also while it selects through (hidden components that face the camera are still
picked). A face is hidden when it faces away from the camera; a vertex or an edge when every face it belongs to does
(a loose one stays pickable). Clicks need nothing: Blender's click pick already skips culled faces.
"""

import numpy as np


def on(context):
    """Backface Culling is on in this 3D View (the Solid / Material / Rendered shading flag; wireframe draws all)."""
    space = getattr(context, "space_data", None)
    if space is None or space.type != 'VIEW_3D':
        return False
    shading = space.shading
    return shading.type != 'WIREFRAME' and bool(shading.show_backface_culling)


def _eye(rv3d):
    """(perspective, eye point or the direction towards the viewer) of ``rv3d``, world space."""
    inv = rv3d.view_matrix.inverted()
    if rv3d.is_perspective:
        return True, np.array(inv.translation, np.float64)
    return False, np.array(inv.col[2].xyz, np.float64)


def back_faces(bm, co, matrix_world, rv3d):
    """Per face of ``bm``: it faces away from the view. ``co``: the vertices in world space (bm.verts order)."""
    n = len(bm.faces)
    if not n:
        return np.zeros(0, bool)
    cv, cn, cf = [], [], []
    for f in bm.faces:
        vs = [v.index for v in f.verts]
        cv += vs
        cn += vs[1:] + vs[:1]
        cf += [f.index] * len(vs)
    cv, cn, cf = np.array(cv, np.int64), np.array(cn, np.int64), np.array(cf, np.int64)
    co = np.asarray(co, np.float64)
    cross = np.cross(co[cv], co[cn])              # Newell: the area normal from the corners in world space
    normal = np.stack([np.bincount(cf, weights=cross[:, k], minlength=n) for k in range(3)], 1)
    if matrix_world.determinant() < 0.0:          # a mirrored object: its faces show their local front
        normal = -normal
    persp, eye = _eye(rv3d)
    if persp:
        count = np.maximum(np.bincount(cf, minlength=n), 1).astype(np.float64)
        centre = np.stack([np.bincount(cf, weights=co[cv][:, k], minlength=n) for k in range(3)], 1) / count[:, None]
        towards = eye[None, :] - centre
    else:
        towards = np.broadcast_to(eye, (n, 3))
    return np.einsum("ij,ij->i", normal, towards) <= 0.0


def hidden(bm, dom, back):
    """Per element of ``dom`` ('VERT', 'EDGE', 'FACE'): the culling hides it (``back``: per face)."""
    if dom == 'FACE':
        return np.asarray(back, bool)
    seq = bm.verts if dom == 'VERT' else bm.edges
    out = np.zeros(len(seq), bool)
    for i, el in enumerate(seq):
        faces = el.link_faces
        out[i] = len(faces) > 0 and all(back[f.index] for f in faces)
    return out


def hidden_for(context, ob, bm, dom):
    """``hidden`` for the edit mesh ``bm`` of ``ob`` in this view, or None when culling is off."""
    rv3d = context.region_data
    if rv3d is None or not on(context):
        return None
    m = np.array(ob.matrix_world, np.float64)
    local = np.array([v.co for v in bm.verts], np.float64).reshape(-1, 3)
    co = local @ m[:3, :3].T + m[:3, 3]
    bm.faces.index_update()
    return hidden(bm, dom, back_faces(bm, co, ob.matrix_world, rv3d))
