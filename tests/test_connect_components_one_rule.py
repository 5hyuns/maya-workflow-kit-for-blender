"""Edit Mesh > Connect and Mesh Tools > Connect on a preselection give Maya's results on a cube with 2 x 2 x 2
subdivisions (26 vertices, 48 edges, 24 faces), whichever entry runs them (menu, marking menu):
- one edge: Edit Mesh > Connect changes nothing and warns "Can't perform polyConnectComponents1 on selection";
  Mesh Tools > Connect cuts the whole edge ring (8 vertices, 16 edges, 8 faces more);
- two neighbouring faces: Edit Mesh > Connect cuts their shared edge in the middle (1 vertex, 1 edge more);
  Mesh Tools > Connect draws one line across both faces through the shared edge (3 vertices, 5 edges, 2 faces more).
"""
from importlib import import_module

import bmesh
import bpy

import kit

menus = import_module(kit.MODULE + ".marking.menus")
modal = import_module(kit.MODULE + ".marking.modal")
connect_tool = import_module(kit.MODULE + ".operators.connect_tool")


def _cube(what):
    """The subdivided cube in Edit Mode with ``what`` picked: 'EDGE' = the front face's lower middle vertical edge,
    'FACE' = the two lower front faces on each side of it."""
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
    edge = next(e for e in bm.edges
                if all(abs(v.co.x) < 1e-6 and abs(v.co.y + 1) < 1e-6 for v in e.verts)
                and min(v.co.z for v in e.verts) < -0.5)
    bpy.context.tool_settings.mesh_select_mode = (False, what == 'EDGE', what == 'FACE')
    bm.select_mode = {what}
    if what == 'EDGE':
        edge.select = True
    else:
        for f in edge.link_faces:
            f.select = True
    bm.select_flush(True)
    bmesh.update_edit_mesh(ob.data)
    assert _counts(ob) == (26, 48, 24), _counts(ob)
    return ob


def _counts(ob):
    bm = bmesh.from_edit_mesh(ob.data)
    return len(bm.verts), len(bm.edges), len(bm.faces)


def _menu(path):
    def run():
        return bpy.ops.allset.menu_item(item=path)
    return run


def _marking(menu_name, label):
    """A Shift+right-click marking menu list item, run the way the marking menu runs it."""
    def run():
        menu = getattr(menus, menu_name)
        action = next(i[1] for i in menu.items if isinstance(i, tuple) and i[0] == label)
        return modal.run_action(bpy.context, action)
    return run


def _entries(what):
    mm = "SHIFT_EDGE" if what == 'EDGE' else "SHIFT_FACE"
    return ({"Edit Mesh > Connect": _menu("Edit Mesh/Connect"),
             "marking menu Connect Components": _marking(mm, "Connect Components")},
            {"Mesh Tools > Connect": _menu("Mesh Tools/Connect"),
             "marking menu Connect Tool": _marking(mm, "Connect Tool")})


WANT = {("EDGE", "edit"): (26, 48, 24), ("EDGE", "tool"): (34, 64, 32),
        ("FACE", "edit"): (27, 49, 24), ("FACE", "tool"): (29, 53, 26)}


def _run_all(what, which):
    got = {}
    for name, run in _entries(what)[which == "tool"].items():
        ob = _cube(what)
        run()
        got[name] = _counts(ob)
    want = WANT[(what, which)]
    assert all(c == want for c in got.values()), (what, which, want, got)


def test_one_edge_edit_mesh_connect_changes_nothing():
    _run_all("EDGE", "edit")
    _cube("EDGE")
    assert bpy.ops.allset.connect() == {'CANCELLED'}       # the warning: Can't perform ... on selection


def test_one_edge_connect_tool_cuts_the_ring():
    _run_all("EDGE", "tool")


def test_two_faces_edit_mesh_connect_cuts_the_shared_edge():
    _run_all("FACE", "edit")


def test_two_faces_connect_tool_one_line_across():
    _run_all("FACE", "tool")
