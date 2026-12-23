# SPDX-License-Identifier: GPL-3.0-or-later
"""Which points a new Maya deformer takes, for every Deform menu deformer (Lattice, Nonlinears, Cluster, Delta Mush,
Texture, Tension ...): like Maya, the picked components in Edit Mode (mesh vertices, lattice points, curve / surface
CVs), else every point of the selected deformable objects.

A curve / surface CV is named by its place in ``cluster_soft_mod.control_points`` (one per NURBS / poly point and per
Bezier point; the order of the object's shape key points). ``hook_indices`` turns those into the Hook modifier's
indices (a Bezier point = its two handles and the point).
"""

import bmesh
import bpy

DEFORMABLE = {'MESH', 'LATTICE', 'CURVE', 'SURFACE'}
_POINT_MODES = {'EDIT_CURVE', 'EDIT_SURFACE'}


def _leave_edit(context):
    if context.mode != 'OBJECT' and context.active_object is not None:
        bpy.ops.object.mode_set(mode='OBJECT')


def picked_cvs(ob):
    """Places (in ``control_points`` order) of the picked CVs of curve / surface ``ob``, or None when all or none are
    picked (all = the whole object, like Maya)."""
    from .cluster_soft_mod import control_points
    pts = control_points(ob)
    idx = [i for i, p in enumerate(pts) if p[2]]
    return idx if idx and len(idx) < len(pts) else (None if idx else [])


def points(context, exclude=None, objects=None):
    """[(object, point indices or None = every point)] a new deformer deforms: in Edit Mode the edited objects with
    picked points (mesh vertex indices, lattice point indices, curve / surface CV places), else the selected
    deformable objects (``objects``: these instead). Leaves Edit Mode."""
    out = []
    mode = context.mode
    if mode == 'EDIT_MESH':
        for ob in context.objects_in_mode:
            if ob.type != 'MESH' or ob == exclude:
                continue
            bm = bmesh.from_edit_mesh(ob.data)
            idx = [v.index for v in bm.verts if v.select]
            if idx:
                out.append((ob, idx))
        _leave_edit(context)
    elif mode == 'EDIT_LATTICE' or mode in _POINT_MODES:
        obs = [ob for ob in context.objects_in_mode_unique_data if ob != exclude and ob.type in DEFORMABLE]
        _leave_edit(context)                   # leaving Edit Mode writes the picked points to the data
        for ob in obs:
            if ob.type == 'LATTICE':
                idx = [i for i, p in enumerate(ob.data.points) if p.select]
            else:
                idx = picked_cvs(ob)
            if idx is None or idx:
                out.append((ob, idx))
    else:
        _leave_edit(context)
        obs = context.selected_objects if objects is None else objects
        out = [(ob, None) for ob in obs if ob.type in DEFORMABLE and ob != exclude]
    return out


def is_partial(ob, idx):
    """A curve / surface with only some CVs to deform."""
    return idx is not None and ob.type in ('CURVE', 'SURFACE')


def hook_indices(ob, idx):
    """The Hook modifier indices of curve / surface ``ob``'s CVs at places ``idx`` (None = every CV)."""
    from .cluster_soft_mod import control_points
    out = []
    for i, (k, _co, _sel) in enumerate(control_points(ob)):
        if idx is None or i in idx:
            out.extend(k if isinstance(k, tuple) else (k,))
    return out


def places(ob, idx):
    """Object-space positions of the points ``idx`` of ``ob`` (None = every point)."""
    if ob.type == 'MESH':
        vs = ob.data.vertices
        return [vs[i].co.copy() for i in (idx if idx is not None else range(len(vs)))]
    if ob.type == 'LATTICE':
        ps = ob.data.points
        return [ps[i].co_deform.copy() for i in (idx if idx is not None else range(len(ps)))]
    from .cluster_soft_mod import control_points
    pts = control_points(ob)
    return [pts[i][1] for i in (idx if idx is not None else range(len(pts)))]
