# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya Deform > Cluster and Soft Modification as a Hook modifier (``clusterN`` / ``softModN``) driven by a handle empty
(``clusterNHandle`` / ``softModNHandle``) at the selection's centre: Cluster acts on the selected vertices / CVs (on a
mesh through a vertex group that Paint Weights paints), Soft Mod on every vertex with a smooth falloff (radius in Maya
units). Entry points ``allset.cluster``, ``allset.soft_mod``, ``control_points``; rig_maya re-exports them.
"""

import math

import bmesh
import bpy
from mathutils import Vector

from . import units

SOFT_MOD_RADIUS = 5.0          # Maya softMod falloffRadius default (Maya units)
CLUSTER_TYPES = {'MESH', 'LATTICE', 'CURVE', 'SURFACE'}


# --- Cluster / Soft Mod (Hook modifiers + handle empties) ------------------------------------------

def _handle(context, base, centre_world):
    """(node name ``<base>N``, its handle ``<base>NHandle``, an empty at ``centre_world``)."""
    from . import deformers
    name = deformers.new_name(base)
    handle = bpy.data.objects.new(f"{name}Handle", None)
    context.view_layer.active_layer_collection.collection.objects.link(handle)
    handle.empty_display_type = 'PLAIN_AXES'
    handle.empty_display_size = 0.5 * units.maya_unit(context.scene)
    handle.location = centre_world
    context.view_layer.update()
    return name, handle


def _hook(ob, name, handle, vertex_indices=None):
    """Hook modifier ``name`` on ``ob`` driven by ``handle`` where that is now (rest = no change); one node on several
    objects = one Hook of this name on each, driven by the same handle.

    #34: a mesh's points are the vertex group ``name`` (weight 1, the default deformer weight),
    which Deform > Paint Weights paints; ``vertex_indices`` None = every point (a Hook with neither a group nor
    indices moves nothing)."""
    centre_world = handle.matrix_world.translation
    md = ob.modifiers.new(name, 'HOOK')
    md.object = handle
    # inverted_safe: an object scaled to 0 on an axis still gets its cluster1 in Maya
    md.center = ob.matrix_world.inverted_safe() @ centre_world
    md.matrix_inverse = handle.matrix_world.inverted() @ ob.matrix_world
    if ob.type == 'MESH':
        vg = ob.vertex_groups.new(name=name)
        vg.add(list(vertex_indices) if vertex_indices is not None else list(range(len(ob.data.vertices))), 1.0,
               'REPLACE')
        md.vertex_group = vg.name
    elif vertex_indices is not None:
        md.vertex_indices_set(vertex_indices)
    return md


def _centre(cos, box):
    """The mean of the points ``cos``, or with ``box`` the centre of the box around them."""
    if box:
        cos = [Vector([f(v[a] for v in cos) for a in range(3)]) for f in (min, max)]
    return sum(cos, Vector()) / len(cos)


def _picked(ob):
    """(places, indices) a cluster takes from ``ob``: in Edit Mode the selected points in the object's space and their
    Hook indices, else all its undeformed points and None for a mesh / every index."""
    edit = ob.mode == 'EDIT'
    if ob.type == 'MESH':
        if edit:
            bm = bmesh.from_edit_mesh(ob.data)
            picked = [v for v in bm.verts if v.select]
            return [v.co.copy() for v in picked], [v.index for v in picked]
        return [v.co.copy() for v in ob.data.vertices], None
    if edit:
        ob.update_from_editmode()              # writes the CV selection to the data
    return _control_places(ob, edit)


def _members(context):
    """[(object, places in its own space, Hook indices or None = every vertex)] one Cluster takes: the points every
    deformer takes (``deform_points.points``: the picked components in Edit Mode, else the selected objects), with no
    selected object the active one."""
    from . import deform_points
    objects = None
    if context.mode == 'OBJECT':
        objects = [o for o in context.selected_objects if o.type in CLUSTER_TYPES] or [context.active_object]
        objects = [o for o in objects if o is not None]
    out = []
    for ob, idx in deform_points.points(context, objects=objects):
        if ob.type not in CLUSTER_TYPES:
            continue
        cos = deform_points.places(ob, idx)
        if ob.type == 'MESH':
            hook = idx
        elif ob.type == 'LATTICE':
            hook = list(idx) if idx is not None else list(range(len(ob.data.points)))
        else:
            hook = deform_points.hook_indices(ob, idx)
        if cos:
            out.append((ob, cos, hook))
    return out


def control_points(ob):
    """``(hook index, local co, selected)`` of a curve / surface / lattice in the Hook modifier's point order: NURBS
    and poly points one each, a Bezier point three (left handle, point, right handle; the point carries the
    selection and the position)."""
    out = []
    if ob.type == 'LATTICE':
        for i, p in enumerate(ob.data.points):
            out.append((i, Vector(p.co_deform), p.select))
        return out
    i = 0
    for sp in ob.data.splines:
        if sp.type == 'BEZIER':
            for bp in sp.bezier_points:
                out.append(((i, i + 1, i + 2), bp.co.copy(), bp.select_control_point))
                i += 3
        else:
            for p in sp.points:
                out.append((i, Vector(p.co[:3]), p.select))
                i += 1
    return out


def _control_places(ob, selected_only):
    """(places, Hook indices) of the control points of ``ob`` (``selected_only``: the selected ones)."""
    pts = [p for p in control_points(ob) if p[2] or not selected_only]
    idx = []
    for k, _co, _sel in pts:
        idx.extend(k if isinstance(k, tuple) else (k,))
    return [co for _k, co, _sel in pts], idx


def _point_selection(ob, selected_only):
    """(world centre, Hook indices) of a cluster on ``ob``'s selected CVs, or on every CV (then the centre of the box
    around them, like a mesh); (None, None) without a point."""
    cos, idx = _control_places(ob, selected_only)
    return (ob.matrix_world @ _centre(cos, not selected_only), idx) if cos else (None, None)


def _select_handle(context, handle):
    if context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for o in context.selected_objects:
        o.select_set(False)
    handle.select_set(True)
    context.view_layer.objects.active = handle


class ALLSET_OT_cluster(bpy.types.Operator):
    """Make one cluster of the selected components, or of the whole selected objects: a Hook modifier ``clusterN`` on
    each object, driven by the one handle ``clusterNHandle`` at their centre (Maya Deform > Cluster)"""
    bl_idname = "allset.cluster"
    bl_label = "Cluster"
    bl_options = {'REGISTER', 'UNDO'}

    envelope: bpy.props.FloatProperty(name="Envelope", default=1.0, min=-2.0, max=2.0, soft_min=0.0, soft_max=1.0,
                                      description="Maya cluster envelope (-2 to 2)")

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return ob is not None and ob.type in CLUSTER_TYPES

    def execute(self, context):
        if make_cluster(context, self.envelope) is None:
            self.report({'WARNING'}, "Select components or an object")
            return {'CANCELLED'}
        return {'FINISHED'}


def make_cluster(context, envelope=1.0):
    """One cluster of the points every deformer takes (``_members``), Maya Deform > Cluster and the script command
    cluster: (node name, handle), None without a point."""
    from . import deform_points
    named = deform_points.given_items()
    # the handle: at the centre of the box around whole objects, at the mean of picked / named points
    whole = context.mode == 'OBJECT' if named is None else all(idx is None for _ob, idx in named)
    members = _members(context)
    if not members:
        return None
    if len(members) == 1:
        ob, cos, _idx = members[0]
        centre = ob.matrix_world @ _centre(cos, whole)
    else:
        centre = _centre([ob.matrix_world @ c for ob, cos, _idx in members for c in cos], whole)
    name, handle = _handle(context, "cluster", centre)
    from . import deformer_order, hook_envelope
    for ob, _cos, idx in members:
        md = _hook(ob, name, handle, idx)
        if not hook_envelope.add_parts(md, envelope):
            md.strength = max(0.0, min(1.0, envelope))     # a lattice / curve / surface: the Hook's strength
        deformer_order.place_new(ob, name)               # Maya: after the deformers made before it
    handle.empty_display_type = 'SPHERE'
    _select_handle(context, handle)       # Maya: the new handle is selected
    for ob, _cos, _idx in members:
        hook_envelope.refresh(ob.modifiers[name])
    return name, handle


def cosine_falloff(curve_mapping, steps=10):
    """Hook falloff curve = Maya softMod's smooth curve: weight = (1 + cos(pi d / r)) / 2, input x = 1 - d / r."""
    curve = curve_mapping.curves[0]
    while len(curve.points) > 2:
        curve.points.remove(curve.points[1])
    curve.points[0].location = (0.0, 0.0)
    curve.points[-1].location = (1.0, 1.0)
    for k in range(1, steps):
        x = k / steps
        curve.points.new(x, (1 - math.cos(math.pi * x)) / 2)
    curve_mapping.update()


class ALLSET_OT_soft_mod(bpy.types.Operator):
    """Soft modification at the selection: a Hook modifier ``softModN`` on the whole mesh with Maya's falloff
    (radius 5, smooth) driven by ``softModNHandle`` (Maya Deform > Soft Modification)"""
    bl_idname = "allset.soft_mod"
    bl_label = "Soft Modification"
    bl_options = {'REGISTER', 'UNDO'}

    radius: bpy.props.FloatProperty(name="Falloff Radius", default=SOFT_MOD_RADIUS, min=0.0,
                                    description="Maya units (softMod falloffRadius)")

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return ob is not None and ob.type == 'MESH'

    def execute(self, context):
        ob = context.active_object
        if ob.mode == 'EDIT':
            cos, _idx = _picked(ob)
            centre = ob.matrix_world @ _centre(cos, False) if cos else None
            bpy.ops.object.mode_set(mode='OBJECT')
        else:
            centre = ob.matrix_world.translation.copy()
        if centre is None:
            self.report({'WARNING'}, "Select components or an object")
            return {'CANCELLED'}
        # a Hook with neither a vertex group nor indices moves nothing: every vertex, weighted by falloff
        name, handle = _handle(context, "softMod", centre)
        md = _hook(ob, name, handle)
        md.falloff_type = 'CURVE'
        md.use_falloff_uniform = True          # the radius is a distance in the world, whatever the object's scale
        md.falloff_radius = self.radius * units.maya_unit(context.scene)
        cosine_falloff(md.falloff_curve)
        from . import deformer_order, hook_envelope
        hook_envelope.add_parts(md, 1.0)
        deformer_order.place_new(ob, name)
        handle.empty_display_type = 'CUBE'
        _select_handle(context, handle)
        hook_envelope.refresh(md)
        return {'FINISHED'}
