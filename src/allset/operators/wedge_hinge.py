# SPDX-License-Identifier: GPL-3.0-or-later
"""The edge Edit Mesh > Wedge turns the selected faces about (the hinge), drawn like Maya's edge selection.

Like Maya, Wedge needs faces and an edge picked together (an edge picked on a face picked as a face, or Multi-
Component mode): an edge picked first is dropped when face mode comes on (F11) and gives no hinge, and faces alone
make Wedge warn "No edges selected to wedge about".

In edge mode a selected face's edges all draw as selected, so the edge picked on it (the active edge) can't be told
apart; ``draw_hinge`` draws the hinge Wedge would use (the active edge on a selected face, or a kept edge on the
border of the selected faces) as a thick line in the theme's active colour.

The active edge counts as a hinge only on a face that was picked as a face. Like Maya, edges picked in edge mode all
look the same, with nothing marking the last one: four edges picked around a face (Blender then selects the face
too), or every edge selected and one clicked, draw no hinge. Blender forgets picked faces when edge mode comes on, so
``remember_faces`` (kit F10 / marking menu) and ``follow_faces`` (the first draw in edge mode, any other route) keep
the faces that were selected while faces were shown (kit F10 itself shows the edge mode's own picks, like Maya, so
faces stay selected only on routes such as Blender's header buttons; operators/mode_selection.py). In
Multi-Component mode a face counts when it was clicked, or when not every one of its edges was picked as an edge (box
selected, kept from face mode). Vertex mode draws none.
"""

import bmesh
import bpy
import gpu
from gpu_extras.batch import batch_for_shader

# object name -> [face count, set of face indices picked as faces before edge mode came on, selected face total]
_faces = {}
_modes = {}           # object name -> select mode seen on the last draw
EDGE_MODE = (False, True, False)
_handles = []
LINE_PX = 4.0
_EPS = 1e-5


def clear(ob=None):
    if ob is None:
        _faces.clear()
        _modes.clear()
    else:
        _faces.pop(ob.name, None)


def _keep_faces(ob, bm):
    total = ob.data.total_face_sel
    if not total:
        _faces.pop(ob.name, None)
        return
    bm.faces.index_update()
    _faces[ob.name] = [len(bm.faces), {f.index for f in bm.faces if f.select}, total]


def remember_faces(context):
    """Keep the selected faces of every mesh in Edit Mode as picked faces. Called just before the selection mode
    changes from one that shows faces to edges."""
    for ob in context.objects_in_mode_unique_data:
        if ob.type == 'MESH':
            _keep_faces(ob, bmesh.from_edit_mesh(ob.data))
            _modes[ob.name] = EDGE_MODE


def follow_faces(ob, bm, select_mode):
    """Track the picked faces while edge mode is drawn: on the first draw after a mode that showed faces, keep the
    faces still selected (any route to edge mode); drop the ones deselected since; drop all outside edge mode."""
    mode = tuple(bool(x) for x in select_mode)
    prev = _modes.get(ob.name)
    _modes[ob.name] = mode
    if mode != EDGE_MODE:
        _faces.pop(ob.name, None)
        return
    if prev is not None and prev != mode and prev[2]:
        _keep_faces(ob, bm)
        return
    kept = _faces.get(ob.name)
    if kept is None:
        return
    total = ob.data.total_face_sel
    if kept[0] != len(bm.faces) or not total:
        del _faces[ob.name]
    elif total != kept[2]:
        bm.faces.ensure_lookup_table()
        kept[1] = {i for i in kept[1] if bm.faces[i].select}
        kept[2] = total
        if not kept[1]:
            del _faces[ob.name]


def _picked_face(bm, face, select_mode, ob_name):
    """True when the selected ``face`` was picked as a face (not only made selected by its picked edges)."""
    mode = tuple(bool(x) for x in select_mode)
    if mode == EDGE_MODE:
        kept = _faces.get(ob_name)
        return kept is not None and kept[0] == len(bm.faces) and face.index in kept[1]
    if not mode[2]:
        return False
    history = list(bm.select_history)
    if face in history:
        return True
    picked = {e for e in history if isinstance(e, bmesh.types.BMEdge)}
    return not all(e in picked for e in face.edges)


def _border(edge, faces):
    return sum(f in faces for f in edge.link_faces) == 1


def _picked_edge(bm, faces):
    """The newest edge picked on its own and still selected on the border of ``faces`` (Multi-Component mode keeps
    the edge picked before a face in the pick list), or None."""
    for e in reversed(list(bm.select_history)):
        if isinstance(e, bmesh.types.BMEdge) and e.select and _border(e, faces):
            return e
    return None


def hinge_edge(ob, bm, faces):
    """The edge Wedge turns ``faces`` about: the active edge, else an edge picked before them still in the pick list
    (Multi-Component mode), else None (Maya: faces alone have no edge to wedge about)."""
    edge = bm.select_history.active
    if isinstance(edge, bmesh.types.BMEdge):
        return edge
    return _picked_edge(bm, set(faces))


def shown_hinge(ob, bm, select_mode=None):
    """The hinge drawn for ``ob`` (``bm`` = its edit BMesh, kept alive by the caller), or None."""
    if select_mode is None:
        select_mode = bpy.context.tool_settings.mesh_select_mode
    act = bm.select_history.active
    if isinstance(act, bmesh.types.BMEdge):
        # the active edge counts when it is one of the edges of a face picked as a face (else it already draws as
        # picked, like every other picked edge)
        if not act.select:
            return None
        return act if any(f.select and _picked_face(bm, f, select_mode, ob.name) for f in act.link_faces) else None
    picked = [e for e in bm.select_history if isinstance(e, bmesh.types.BMEdge) and e.select]
    faces = {f for e in picked for f in e.link_faces if f.select}
    return hinge_edge(ob, bm, list(faces)) if faces else None


def draw_hinge():
    context = bpy.context
    try:
        if context.mode != 'EDIT_MESH':
            return
        pts = []
        select_mode = context.tool_settings.mesh_select_mode
        for ob in context.objects_in_mode_unique_data:
            if ob.type != 'MESH':
                continue
            bm = bmesh.from_edit_mesh(ob.data)
            follow_faces(ob, bm, select_mode)
            e = shown_hinge(ob, bm, select_mode)
            if e is not None:
                mw = ob.matrix_world
                pts += [tuple(mw @ e.verts[0].co), tuple(mw @ e.verts[1].co)]
        if not pts:
            return
        region = context.region
        rgba = tuple(context.preferences.themes[0].view_3d.editmesh_active)
        px = LINE_PX * (context.preferences.system.ui_scale or 1.0)
        gpu.state.blend_set('ALPHA')
        gpu.state.depth_test_set('NONE')
        shader = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
        shader.uniform_float("viewportSize", (region.width, region.height))
        shader.uniform_float("lineWidth", px)
        shader.uniform_float("color", (*rgba[:3], 1.0))
        batch_for_shader(shader, 'LINES', {"pos": pts}).draw(shader)
        gpu.state.blend_set('NONE')
    except ReferenceError:
        return


def register_bindings():
    if not _handles:
        _handles.append(bpy.types.SpaceView3D.draw_handler_add(draw_hinge, (), 'WINDOW', 'POST_VIEW'))


def unregister_bindings():
    while _handles:
        bpy.types.SpaceView3D.draw_handler_remove(_handles.pop(), 'WINDOW')
    clear()
