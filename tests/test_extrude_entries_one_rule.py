"""Edit Mesh > Extrude on faces / edges from every entry gives one result, like Maya: the menu item / Ctrl+E
(``allset.extrude``), Shift+drag with the Move manipulator (``manip.start_extrude``) and the script command
polyExtrudeFacet make the same mesh with the same vertex / edge / face numbering and a polyExtrudeFace /
polyExtrudeEdge node the Channel Box INPUTS show. The drag itself: tests/gui/gui_step26_smart_extrude.py."""

from importlib import import_module

import bmesh
import bpy

import kit

ex = import_module(kit.MODULE + ".operators.extrude")
manip = import_module(kit.MODULE + ".operators.manip")
cmds = import_module(kit.MODULE + ".command_line.cmds_shim")

FACES = (1, 2)          # two neighbouring faces of the cube: a region with a shared edge
EDGES = (0, 4, 5)


def _cube(mode=None, ids=()):
    """A kit (Maya) cube; in edit mode with components ``ids`` of ``mode`` selected when ``mode`` is given."""
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    ex.clear()
    for k in [k for k in bpy.context.scene.keys() if k.startswith("allset_poly")]:
        del bpy.context.scene[k]
    assert bpy.ops.allset.create(kind='CUBE') == {'FINISHED'}
    ob = bpy.context.active_object
    if mode is None:
        return ob
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.context.tool_settings.mesh_select_mode = (mode == 'VERT', mode == 'EDGE', mode == 'FACE')
    bm = bmesh.from_edit_mesh(ob.data)
    for el in (*bm.verts, *bm.edges, *bm.faces):
        el.select = False
    seq = bm.faces if mode == 'FACE' else bm.edges
    seq.ensure_lookup_table()
    for i in ids:
        seq[i].select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data)
    return ob


def _result(ob):
    """(vertex positions in index order, edges (their two point ids), faces, node type, selected faces / edges) of
    ``ob``."""
    if ob.mode == 'EDIT':
        ob.update_from_editmode()
    me = ob.data
    rec = ex.RECORDS.get(ob.name)
    return ([tuple(round(c, 5) for c in v.co) for v in me.vertices],
            [tuple(sorted(e.vertices)) for e in me.edges],
            [tuple(p.vertices) for p in me.polygons],
            rec.spec.node if rec is not None else None,
            [p.index for p in me.polygons if p.select],
            [e.index for e in me.edges if e.select])


def _menu(mode, ids):
    ob = _cube(mode, ids)
    assert bpy.ops.allset.extrude() == {'FINISHED'}
    return ob, _result(ob)


def _shift_drag(mode, ids):
    ob = _cube(mode, ids)
    state = manip.start_extrude(bpy.context)
    out = _result(ob)
    manip.cleanup(state)
    return ob, out


def test_faces_menu_shift_drag_and_script_command_agree():
    _ob, menu = _menu('FACE', FACES)
    assert menu[3] == "polyExtrudeFace", menu[3]
    assert (len(menu[0]), len(menu[1]), len(menu[2])) == (14, 24, 12), [len(x) for x in menu[:3]]
    _ob, drag = _shift_drag('FACE', FACES)
    assert drag == menu, [(k, a, b) for k in range(6) for a, b in zip(drag[k], menu[k]) if a != b][:6]
    assert drag == menu, "Shift+drag on faces = Edit Mesh > Extrude (node, mesh, numbering)"
    # the script command, in edit mode and on an object-mode mesh
    ob = _cube('FACE', FACES)
    out = cmds.polyExtrudeFacet(*[f"{ob.name}.f[{i}]" for i in FACES])
    assert len(out) == 1 and out[0].startswith("polyExtrudeFace"), out
    assert _result(ob)[:4] == menu[:4], "polyExtrudeFacet in edit mode = Edit Mesh > Extrude"
    ob = _cube()
    cmds.polyExtrudeFacet(*[f"{ob.name}.f[{i}]" for i in FACES])
    assert _result(ob)[:4] == menu[:4], "polyExtrudeFacet on an object-mode mesh = Edit Mesh > Extrude"


def test_faces_with_values():
    """Values give one mesh too: the menu item with Local Translate Z = the script command's -ltz; the In-View
    Editor's edit of the node gives the same points."""
    ob = _cube('FACE', FACES)
    assert bpy.ops.allset.extrude(local_translate_z=0.5) == {'FINISHED'}
    menu = _result(ob)
    ob = _cube('FACE', FACES)
    cmds.polyExtrudeFacet(*[f"{ob.name}.f[{i}]" for i in FACES], localTranslateZ=0.5)
    out = _result(ob)
    assert out[:4] == menu[:4], [(k, a, b) for k in range(4) for a, b in zip(out[k], menu[k]) if a != b][:6]
    ob, _out = _menu('FACE', FACES)
    assert ex.set_params(bpy.context, local_translate_z=0.5) == {'FINISHED'}
    edited = _result(ob)
    assert edited[0] == menu[0] and edited[2] == menu[2]


def test_script_command_translate_is_the_node_translate():
    ob = _cube('FACE', FACES)
    top = {i: v.co.z for i, v in enumerate(ob.data.vertices)}
    cmds.polyExtrudeFacet(*[f"{ob.name}.f[{i}]" for i in FACES], translate=(0.0, 0.0, 1.0))
    rec = ex.RECORDS.get(ob.name)
    assert rec is not None and abs(rec.params["translate_z"] - 1.0) < 1e-9, rec and rec.params
    ob.update_from_editmode()
    moved = [v.co.z for v in ob.data.vertices if v.select]
    assert len(moved) == 6 and len(ob.data.vertices) == 14, moved
    assert all(abs(z - (top[0] + 1.0)) < 1e-4 or abs(z - (max(top.values()) + 1.0)) < 1e-4 for z in moved), moved


def test_edges_menu_and_shift_drag_agree():
    _ob, menu = _menu('EDGE', EDGES)
    assert menu[3] == "polyExtrudeEdge", menu[3]
    _ob, drag = _shift_drag('EDGE', EDGES)
    assert drag == menu, "Shift+drag on edges = Edit Mesh > Extrude (node, mesh, numbering)"


def test_shift_drag_moves_the_extruded_part():
    """The drag still moves what was extruded (the caps / new edges), not the faces they came from."""
    for mode, ids in (('FACE', FACES), ('EDGE', EDGES)):
        ob = _cube(mode, ids)
        state = manip.start_extrude(bpy.context)
        rec = ex.RECORDS.get(ob.name)
        assert rec is not None and rec.dismissed, "the extrude manipulator steps aside for the Move drag"
        ob.update_from_editmode()
        n = len(ob.data.vertices)
        sel = {v.index for v in ob.data.vertices if v.select}
        assert sel and all(i >= 8 for i in sel), (mode, sorted(sel))   # only new points move
        bpy.ops.transform.translate(value=(0.0, 0.0, 0.5))
        assert manip.moved(state)
        manip.cleanup(state)
        ob.update_from_editmode()
        assert len(ob.data.vertices) == n
        bpy.ops.object.mode_set(mode='OBJECT')


def test_cancelled_shift_drag_leaves_the_cube():
    for mode, ids in (('FACE', FACES), ('EDGE', EDGES)):
        ob = _cube(mode, ids)
        state = manip.start_extrude(bpy.context)
        manip.revert(state)
        manip.cleanup(state)
        ob.update_from_editmode()
        assert (len(ob.data.vertices), len(ob.data.edges), len(ob.data.polygons)) == (8, 12, 6)
        bpy.ops.object.mode_set(mode='OBJECT')


def _hard(ob):
    """Hard (sharp) edges of ``ob`` after the extrusion, by their two point ids."""
    if ob.mode == 'EDIT':
        ob.update_from_editmode()
    return sorted(tuple(sorted(e.vertices)) for e in ob.data.edges if e.use_edge_sharp)


def test_shift_drag_hardens_like_the_menu():
    """Shift+drag goes through the same extrude, so its new side edges get the same Smoothing Angle hardness."""
    for mode, ids in (('FACE', (1,)), ('FACE', FACES), ('EDGE', EDGES)):
        ob, _r = _menu(mode, ids)
        menu = _hard(ob)
        ob, _r = _shift_drag(mode, ids)
        drag = _hard(ob)
        assert menu == drag, (mode, ids, menu, drag)
        if mode == 'FACE':
            assert len(menu) >= 12, (ids, menu)     # a cube: its 12 edges plus the new hard sides
