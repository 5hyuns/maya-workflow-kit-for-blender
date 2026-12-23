# SPDX-License-Identifier: GPL-3.0-or-later
"""Which points a new Maya deformer takes, for every Deform menu deformer (Lattice, Nonlinears, Cluster, Delta Mush,
Texture, Tension ...): like Maya, the picked components in Edit Mode (mesh vertices, lattice points, curve / surface
CVs), else every point of the selected deformable objects.

A curve / surface CV is named by its place in ``cluster_soft_mod.control_points`` (one per NURBS / poly point and per
Bezier point; the order of the object's shape key points). ``hook_indices`` turns those into the Hook modifier's
indices (a Bezier point = its two handles and the point).

A script command names its points (``lattice pCube1.vtx[0:3]``): ``given`` holds them while the command runs the same
deformer maker the menu runs, so both take their points here.
"""

import contextlib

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


_GIVEN = []


@contextlib.contextmanager
def given(items):
    """While the block runs, ``points`` returns ``items`` ([(object, point indices or None)], a script command's
    objects and components) instead of reading the selection."""
    _GIVEN.append(list(items))
    try:
        yield
    finally:
        _GIVEN.pop()


def given_items():
    """The points ``given`` holds now, or None outside it."""
    return _GIVEN[-1] if _GIVEN else None


def whole(ob, idx):
    """``idx`` as ``points`` gives it: None for a curve / surface with every CV named (the whole object)."""
    if idx is None or ob.type not in ('CURVE', 'SURFACE'):
        return idx
    from .cluster_soft_mod import control_points
    return None if set(idx) >= set(range(len(control_points(ob)))) else sorted(set(idx))


def points(context, exclude=None, objects=None):
    """[(object, point indices or None = every point)] a new deformer deforms: in Edit Mode the edited objects with
    picked points (mesh vertex indices, lattice point indices, curve / surface CV places), else the selected
    deformable objects (``objects``: these instead); inside ``given`` the points given. Leaves Edit Mode."""
    out = []
    mode = context.mode
    if _GIVEN:
        _leave_edit(context)
        return [(ob, idx) for ob, idx in _GIVEN[-1] if ob.type in DEFORMABLE and ob != exclude]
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
        # another object picked (Outliner Ctrl+click) while a mesh stays in Edit Mode with picked vertices: like
        # Maya's selection [pCube1.vtx[...], pSphere1], that mesh gives only those vertices
        picked = _picked_left_in_edit(context, exclude)
        _leave_edit(context)
        obs = context.selected_objects if objects is None else objects
        out = [(ob, picked.get(ob)) for ob in obs if ob.type in DEFORMABLE and ob != exclude
               and (ob in picked or ob.mode != 'EDIT' or ob.type != 'MESH')]
        out += [(ob, idx) for ob, idx in picked.items() if ob not in obs]
        _leave_edit_of(context, [ob for ob in context.view_layer.objects if ob.mode == 'EDIT'])
    return out


def _picked_left_in_edit(context, exclude):
    """{mesh: picked vertex indices} of meshes in Edit Mode that aren't the active object (whose mode is Object)."""
    out = {}
    for ob in context.view_layer.objects:
        if ob.type != 'MESH' or ob.mode != 'EDIT' or ob == exclude or ob == context.active_object:
            continue
        idx = [v.index for v in bmesh.from_edit_mesh(ob.data).verts if v.select]
        if idx:
            out[ob] = idx
    return out


def _leave_edit_of(context, obs):
    """Object Mode for ``obs`` (not the active object's mode): each becomes active for the switch, then the active
    object is the same again."""
    if not obs:
        return
    vl = context.view_layer
    active = vl.objects.active
    vl.objects.active = obs[0]
    bpy.ops.object.mode_set(mode='OBJECT')
    for ob in obs[1:]:
        if ob.mode == 'EDIT':
            vl.objects.active = ob
            bpy.ops.object.mode_set(mode='OBJECT')
    vl.objects.active = active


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
