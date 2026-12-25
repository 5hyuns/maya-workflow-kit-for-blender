# SPDX-License-Identifier: GPL-3.0-or-later
"""Mesh > Triangulate like Maya (#778).

In component mode only the selected faces become triangles (none selected: every face of the mesh, like the object
selection); a quad is split on its corner 2 - corner 4 diagonal, a larger face by cutting the ear at the smallest
corner angle first (the same triangles as Remesh and Smooth use). In object mode the command stays a live Triangulate
modifier, the kit's polyTriangulate node.
"""

import bmesh
import bpy

from .poly_smooth_linear import ear_triangles


def triangulate_faces(bm, faces):
    """Split ``faces`` of ``bm`` into triangles in place; UVs and other corner values, material and smoothing carry
    over. Like Maya, a face's triangles take its place in the face order (the later faces move up). Returns the new
    triangles."""
    made = []
    gone = []
    bm.faces.index_update()
    place = {f: (f.index, 0) for f in bm.faces}
    for f in list(faces):
        loops = list(f.loops)
        n = len(loops)
        if n < 4:
            continue
        corners = [(0, 1, 3), (3, 1, 2)] if n == 4 else ear_triangles([lp.vert.co.copy() for lp in loops])
        for c in corners:
            tri = bm.faces.new([loops[k].vert for k in c], f)
            for k, lp in zip(c, tri.loops):
                lp.copy_from(loops[k])
            tri.select = f.select
            tri.hide = f.hide
            place[tri] = (f.index, len(made) + 1)
            made.append(tri)
        gone.append(f)
    if gone:
        bmesh.ops.delete(bm, geom=gone, context='FACES_ONLY')
        step = len(made) + 1
        bm.faces.sort(key=lambda f: place[f][0] * step + place[f][1])
        bm.faces.index_update()
    for tri in made:
        if tri.select:
            for e in tri.edges:
                e.select = True
    return made


class ALLSET_OT_triangulate(bpy.types.Operator):
    """Split the selected faces into triangles (none selected: every face); on an object, a live Triangulate node"""
    bl_idname = "allset.triangulate"
    bl_label = "Triangulate"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return ob is not None and (context.mode == 'EDIT_MESH' or context.mode == 'OBJECT')

    def execute(self, context):
        if context.mode != 'EDIT_MESH':
            from . import maya_errors
            try:
                maya_errors.check_modifier(context, 'TRIANGULATE')
                return bpy.ops.object.modifier_add(type='TRIANGULATE')
            except maya_errors.MayaError as ex:
                self.report({'ERROR'}, ex.text)
            except TypeError:
                # Blender has no Triangulate modifier for this object type (a joint, a curve ...)
                self.report({'WARNING'}, maya_errors.wrong_type_warning('TRIANGULATE'))
            return {'CANCELLED'}
        meshes = [(ob, bmesh.from_edit_mesh(ob.data)) for ob in context.objects_in_mode]
        picked = {ob: [f for f in bm.faces if f.select] for ob, bm in meshes}
        every = not any(picked.values())
        total = 0
        for ob, bm in meshes:
            made = triangulate_faces(bm, [f for f in bm.faces if not f.hide] if every else picked[ob])
            if made:
                bm.select_flush_mode()
                bmesh.update_edit_mesh(ob.data)
                total += len(made)
        return {'FINISHED'} if total else {'CANCELLED'}


classes = (ALLSET_OT_triangulate,)
