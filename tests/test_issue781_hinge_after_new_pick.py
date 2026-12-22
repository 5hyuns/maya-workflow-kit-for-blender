"""#781: no Wedge hinge mark (a thick line in the active colour) is left from an edge pick in face mode: like Maya, an
edge picked in edge mode is dropped when face mode comes on, so neither a new face pick, Shift adding faces nor a
deselect and new pick shows one."""

import bmesh
import bpy

import kit

EDGE, FACE = (False, True, False), (False, False, True)


def _hinge():
    return __import__(kit.MODULE + ".operators.wedge_hinge", fromlist=["x"])


def _grid():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    kit.enable()
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=6, y_subdivisions=6, size=6)
    ob = bpy.context.object
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.context.tool_settings.mesh_select_mode = EDGE
    bm = bmesh.from_edit_mesh(ob.data)
    for el in (*bm.verts, *bm.edges, *bm.faces):
        el.select = False
    bm.select_history.clear()
    bmesh.update_edit_mesh(ob.data)
    _hinge().clear()
    return ob


def _draw(ob):
    """One viewport draw: the tracking draw_hinge runs, then the hinge drawn (or None)."""
    h = _hinge()
    mode = tuple(bpy.context.tool_settings.mesh_select_mode)
    bm = bmesh.from_edit_mesh(ob.data)
    h.follow_faces(ob, bm, mode)
    e = h.shown_hinge(ob, bm, mode)
    return None if e is None else tuple(sorted(v.index for v in e.verts))


def _faces_at(bm, xs, ys):
    return [f for f in bm.faces if any(abs(f.calc_center_median().x - x) < 0.1 for x in xs)
            and any(abs(f.calc_center_median().y - y) < 0.1 for y in ys)]


def _select_faces(ob, faces, add=False):
    bm = bmesh.from_edit_mesh(ob.data)
    if not add:
        for el in (*bm.verts, *bm.edges, *bm.faces):
            el.select = False
        bm.select_history.clear()
    for f in faces:
        f.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data)


def _edge_pick_then_face_mode(ob):
    """An edge picked on its own in edge mode, F11 (kit face mode), and a face beside it added: no hinge shows."""
    bm = bmesh.from_edit_mesh(ob.data)
    face = _faces_at(bm, [0.5], [0.5])[0]
    edge = next(e for e in face.edges if abs(e.calc_length() - 1) < 1e-4 and abs(e.verts[0].co.x - e.verts[1].co.x) < 1e-6
                and min(v.co.x for v in e.verts) < 0.1)
    edge.select_set(True)
    bm.select_history.add(edge)
    bmesh.update_edit_mesh(ob.data)
    _draw(ob)
    assert bpy.ops.allset.component_mode(type='FACE') == {'FINISHED'}
    _select_faces(ob, [face], add=True)
    assert _draw(ob) is None, "the edge picked before face mode shows no hinge beside the face"


def test_new_face_pick_shows_no_hinge():
    ob = _grid()
    _edge_pick_then_face_mode(ob)
    bm = bmesh.from_edit_mesh(ob.data)
    _select_faces(ob, _faces_at(bm, [-0.5], [0.5, -0.5]))
    assert _draw(ob) is None
    bm = bmesh.from_edit_mesh(ob.data)
    _select_faces(ob, _faces_at(bm, [-0.5, 0.5], [0.5]))
    assert _draw(ob) is None


def test_shift_adding_faces_shows_no_hinge():
    ob = _grid()
    _edge_pick_then_face_mode(ob)
    bm = bmesh.from_edit_mesh(ob.data)
    _select_faces(ob, _faces_at(bm, [1.5], [0.5]), add=True)
    assert _draw(ob) is None


def test_deselect_and_new_pick_shows_no_hinge():
    ob = _grid()
    _edge_pick_then_face_mode(ob)
    _select_faces(ob, [])
    _draw(ob)
    bm = bmesh.from_edit_mesh(ob.data)
    _select_faces(ob, _faces_at(bm, [0.5], [0.5]))
    assert _draw(ob) is None
