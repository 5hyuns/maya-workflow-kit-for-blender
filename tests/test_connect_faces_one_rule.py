"""Edit Mesh > Connect and Mesh Tools > Connect on picked faces of a cube with 2 x 2 x 2 subdivisions (26 vertices,
48 edges, 24 faces) give Maya's results from every entry (menu, Shift+right-click marking menu):
- one face: nothing changes from either; Edit Mesh > Connect warns "Can't perform polyConnectComponents1 on
  selection", Mesh Tools > Connect says nothing and the face stays picked;
- the 2 x 2 faces of one side: both make one closed loop through the middles of the four inner edges (4 vertices,
  8 edges, 4 faces more); Mesh Tools > Connect leaves the new edges picked, Edit Mesh > Connect leaves nothing picked.
"""
from importlib import import_module

import bmesh
import bpy

import kit

menus = import_module(kit.MODULE + ".marking.menus")
modal = import_module(kit.MODULE + ".marking.modal")
connect_tool = import_module(kit.MODULE + ".operators.connect_tool")


def _cube(block):
    """The subdivided cube in Edit Mode, face mode; ``block`` = the four faces of the +Z side picked, else one."""
    if bpy.context.active_object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    connect_tool.forget()
    bpy.ops.mesh.primitive_cube_add(size=2.0)
    ob = bpy.context.active_object
    bpy.ops.object.mode_set(mode='EDIT')
    bm = bmesh.from_edit_mesh(ob.data)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=1, use_grid_fill=True)
    for el in (*bm.verts, *bm.edges, *bm.faces):
        el.select = False
    bm.select_flush(False)
    top = sorted((f for f in bm.faces if f.calc_center_median().z > 0.99), key=lambda f: tuple(f.calc_center_median()))
    assert len(top) == 4, len(top)
    bpy.context.tool_settings.mesh_select_mode = (False, False, True)
    bm.select_mode = {'FACE'}
    for f in top if block else top[:1]:
        f.select = True
    bm.select_flush(True)
    bmesh.update_edit_mesh(ob.data)
    assert _state(ob)[0] == (26, 48, 24), _state(ob)
    return ob


def _state(ob):
    """((vertices, edges, faces), picked faces, picked edges)."""
    bm = bmesh.from_edit_mesh(ob.data)
    return ((len(bm.verts), len(bm.edges), len(bm.faces)), sum(f.select for f in bm.faces),
            sum(e.select for e in bm.edges))


def _menu(path):
    return lambda: bpy.ops.allset.menu_item(item=path)


def _marking(label):
    def run():
        action = next(i[1] for i in menus.SHIFT_FACE.items if isinstance(i, tuple) and i[0] == label)
        return modal.run_action(bpy.context, action)
    return run


EDIT = {"Edit Mesh > Connect": _menu("Edit Mesh/Connect"),
        "marking menu Connect Components": _marking("Connect Components")}
TOOL = {"Mesh Tools > Connect": _menu("Mesh Tools/Connect"),
        "marking menu Connect Tool": _marking("Connect Tool")}


def _run(entries, block):
    got = {}
    for name, run in entries.items():
        ob = _cube(block)
        run()
        got[name] = _state(ob)
    return got


def test_one_face_changes_nothing():
    for entries in (EDIT, TOOL):
        got = _run(entries, False)
        assert all(g == ((26, 48, 24), 1, 4) for g in got.values()), got
    _cube(False)
    assert bpy.ops.allset.connect() == {'CANCELLED'}       # the warning: Can't perform ... on selection


def test_two_by_two_faces_one_closed_loop():
    edit = _run(EDIT, True)
    assert all(g == ((30, 56, 28), 0, 0) for g in edit.values()), edit       # nothing left picked
    tool = _run(TOOL, True)
    assert all(g[0] == (30, 56, 28) and g[2] == 4 for g in tool.values()), tool   # the four new edges picked
