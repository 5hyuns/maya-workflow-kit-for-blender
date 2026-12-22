"""Edit Mesh > Connect and Mesh Tools > Connect on other face picks and on an edge picked with a face, on a cube with
2 x 2 x 2 subdivisions (26 vertices, 48 edges, 24 faces), from the menus and the Shift+right-click marking menu. One
owner: poly_connect.pick_kind decides what is picked, poly_connect.connect / tool_face_edges what is made.
- two faces apart: Mesh Tools > Connect changes nothing; Edit Mesh > Connect warns and changes nothing;
- three faces in a row around a corner: both make one open line through their middles (4 vertices, 7 edges, 3 faces
  more);
- two faces touching in a column: Mesh Tools > Connect makes one line across both (3 vertices, 5 edges, 2 faces more),
  Edit Mesh > Connect only cuts the shared edge (1 vertex, 1 edge more);
- an edge (front, bottom row, middle vertical) picked with a face (Edge and Face select on): Mesh Tools > Connect
  changes nothing; Edit Mesh > Connect joins the edge to the edge the face shares with the edge's face (2 vertices,
  3 edges, 1 face more) when the face touches that face, else warns and changes nothing."""

import bmesh
import bpy

import test_connect_faces_one_rule as cf

START = (26, 48, 24)


def _counts(ob):
    bm = bmesh.from_edit_mesh(ob.data)
    return len(bm.verts), len(bm.edges), len(bm.faces)


def _face(bm, x=None, y=None, z=None):
    """The face whose middle is at the given coordinates (side faces at +-1, inner ones at +-0.5)."""
    def ok(c):
        return all(w is None or abs(c[i] - w) < 1e-4 for i, w in enumerate((x, y, z)))
    found = [f for f in bm.faces if ok(f.calc_center_median())]
    assert len(found) == 1, (x, y, z, len(found))
    return found[0]


def _front_middle_edge(bm):
    """The front side's middle vertical edge of the bottom row."""
    found = [e for e in bm.edges if all(abs(v.co.y + 1) < 1e-4 and abs(v.co.x) < 1e-4 and v.co.z < 1e-4
                                        for v in e.verts)]
    assert len(found) == 1, len(found)
    return found[0]


def _scene(faces, edge=False):
    """The cube with ``faces`` (keyword dicts for ``_face``) picked in face mode, or with Edge and Face select on and
    the front middle edge picked too."""
    ob = cf._cube(False)
    bm = bmesh.from_edit_mesh(ob.data)
    for el in (*bm.verts, *bm.edges, *bm.faces):
        el.select = False
    if edge:
        bpy.context.tool_settings.mesh_select_mode = (False, True, True)
        bm.select_mode = {'EDGE', 'FACE'}
    for where in faces:
        f = _face(bm, **where)
        f.select = True
        for el in (*f.verts, *f.edges):
            el.select = True
    if edge:
        e = _front_middle_edge(bm)
        e.select = True
        for v in e.verts:
            v.select = True
    bmesh.update_edit_mesh(ob.data)
    assert _counts(ob) == START
    return ob


FRONT_BL = dict(x=-0.5, y=-1.0, z=-0.5)
FRONT_BR = dict(x=0.5, y=-1.0, z=-0.5)
FRONT_TL = dict(x=-0.5, y=-1.0, z=0.5)
FRONT_TR = dict(x=0.5, y=-1.0, z=0.5)
RIGHT_BF = dict(x=1.0, y=-0.5, z=-0.5)
BACK = dict(x=-0.5, y=1.0, z=-0.5)

CASES = {          # name: (faces, edge picked too, Mesh Tools result, Edit Mesh result)
    "two faces apart": ([FRONT_BL, BACK], False, START, START),
    "three faces around a corner": ([FRONT_BL, FRONT_BR, RIGHT_BF], False, (30, 55, 27), (30, 55, 27)),
    "two faces in a column": ([FRONT_BL, FRONT_TL], False, (29, 53, 26), (27, 49, 24)),
    "an edge and a face next to its face": ([FRONT_TR], True, START, (28, 51, 25)),
    "an edge and a face apart": ([BACK], True, START, START),
}


def _check(entries, column):
    bad = []
    for case, (faces, edge, *want) in CASES.items():
        for name, run in entries.items():
            ob = _scene(faces, edge)
            try:
                run()
            except RuntimeError:
                pass                    # the menu item reports the warning as an error
            got = _counts(ob)
            if got != want[column]:
                bad.append((case, name, got, want[column]))
    assert not bad, bad


def test_mesh_tools_connect():
    _check(cf.TOOL, 0)


def test_edit_mesh_connect():
    _check(cf.EDIT, 1)


def test_edit_mesh_connect_warns_when_nothing_is_made():
    for faces, edge in (([FRONT_BL, BACK], False), ([BACK], True)):
        _scene(faces, edge)
        assert bpy.ops.allset.connect() == {'CANCELLED'}        # Can't perform polyConnectComponents1 on selection
    _scene([FRONT_TR], True)
    assert bpy.ops.allset.connect() == {'FINISHED'}
