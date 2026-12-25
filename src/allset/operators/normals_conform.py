# SPDX-License-Identifier: GPL-3.0-or-later
"""Mesh Display > Conform and Reverse (Maya polyNormal), the one place every entry (menu, marking menu, the Toon
menu's Reverse Surfaces) runs.

- On an object: every face of the selected meshes; in face mode: the selected faces.
- Conform: in each connected piece of those faces, the faces whose winding disagrees with the rest turn round so the
  piece agrees, toward the winding most of its faces already have (a tie keeps the lowest-numbered face's). A closed
  shell with most faces pointing in therefore ends up pointing in. Afterwards the faces that turned are the selected
  ones (in object mode too, where the object stays selected).
- Reverse: the faces turn round; each face keeps its first vertex (``[a, b, c, d]`` becomes ``[a, d, c, b]``) and the
  edges keep their direction. An edge between a turned face and one that didn't turn becomes hard. The selection
  stays (in object mode every face ends up selected).
"""

import bmesh
import bpy
from bpy.props import EnumProperty

from .. import results


def _pieces(faces):
    """``faces`` split into pieces joined by manifold edges inside ``faces``, each in ascending face index."""
    pool = set(faces)
    out = []
    for start in sorted(pool, key=lambda f: f.index):
        if start not in pool:
            continue
        pool.discard(start)
        piece, stack = [start], [start]
        while stack:
            f = stack.pop()
            for e in f.edges:
                if len(e.link_faces) != 2:
                    continue
                for g in e.link_faces:
                    if g in pool:
                        pool.discard(g)
                        piece.append(g)
                        stack.append(g)
        out.append(sorted(piece, key=lambda f: f.index))
    return out


def _agree(f, g, e):
    """True when faces ``f`` and ``g`` sharing edge ``e`` are wound the same way (they run along it oppositely)."""
    lf = next(lp for lp in f.loops if lp.edge is e)
    lg = next(lp for lp in g.loops if lp.edge is e)
    return lf.vert is not lg.vert


def conform_faces(bm, faces):
    """Maya Conform on ``faces`` (BMFaces). Returns the faces it turned round."""
    turned = []
    for piece in _pieces(faces):
        inside = set(piece)
        flip = {piece[0]: False}           # relative to the lowest-numbered face
        stack = [piece[0]]
        while stack:
            f = stack.pop()
            for e in f.edges:
                if len(e.link_faces) != 2:
                    continue
                g = e.link_faces[0] if e.link_faces[1] is f else e.link_faces[1]
                if g not in inside or g in flip:
                    continue
                flip[g] = flip[f] != (not _agree(f, g, e))
                stack.append(g)
        odd = [f for f in piece if flip.get(f)]
        even = [f for f in piece if not flip.get(f)]
        turn = even if len(odd) > len(even) else odd
        for f in turn:
            f.normal_flip()
        turned += turn
    bm.normal_update()
    return turned


def reverse_faces(bm, faces):
    """Maya Reverse on ``faces``: each turns round keeping its first vertex; edges between a turned face and one
    that didn't turn become hard. Returns the faces."""
    picked = set(faces)
    for f in faces:
        f.normal_flip()
    for e in {e for f in faces for e in f.edges}:
        if len(e.link_faces) == 2 and sum(1 for g in e.link_faces if g in picked) == 1:
            e.smooth = False
    bm.normal_update()
    return list(faces)


def _apply(context, how):
    """Run ``how`` ('CONFORM' / 'REVERSE') like the menu item. Returns the number of faces turned."""
    count = 0
    if context.mode == 'EDIT_MESH':
        for ob in {o for o in context.objects_in_mode_unique_data if o.type == 'MESH'}:
            bm = bmesh.from_edit_mesh(ob.data)
            bm.faces.index_update()
            faces = [f for f in bm.faces if f.select]
            if how == 'CONFORM':
                turned = set(conform_faces(bm, faces))
                for f in bm.faces:
                    f.select_set(False)
                for f in turned:
                    f.select_set(True)
                bm.select_flush_mode()
                count += len(turned)
            else:
                count += len(reverse_faces(bm, faces))
            bmesh.update_edit_mesh(ob.data)
        return count
    for ob in [o for o in context.selected_objects if o.type == 'MESH']:
        if ob.data.users > 1:
            continue
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bm.faces.index_update()
        faces = list(bm.faces)
        turned = set(conform_faces(bm, faces) if how == 'CONFORM' else reverse_faces(bm, faces))
        for f in bm.faces:
            f.select_set(f in turned)
        count += len(turned)
        bm.to_mesh(ob.data)
        bm.free()
        ob.data.update()
    return count


class ALLSET_OT_mesh_normals(bpy.types.Operator):
    """Conform or reverse the face normals of the selected meshes or faces (Maya Mesh Display > Conform / Reverse)"""
    bl_idname = "allset.mesh_normals"
    bl_label = "Conform / Reverse"
    bl_options = {'REGISTER', 'UNDO'}

    how: EnumProperty(name="Normals", items=(('CONFORM', "Conform", ""), ('REVERSE', "Reverse", "")))

    @classmethod
    def poll(cls, context):
        if context.mode == 'EDIT_MESH':
            return True
        return context.mode == 'OBJECT' and any(o.type == 'MESH' for o in context.selected_objects)

    def execute(self, context):
        n = _apply(context, self.how)
        results.result(self, f"{'Conform' if self.how == 'CONFORM' else 'Reverse'}: {n} face(s)")
        return {'FINISHED'}


classes = (ALLSET_OT_mesh_normals,)
