"""Edit Mesh > Duplicate and Edit Mesh > Extract with their Separate option on a mesh of several shells, from every
entry (menu item, option window, marking menu, shelf button, the operator), like Maya: Separate takes out only the
shells of the new faces; the rest of the mesh stays one object with all its other shells (a shell a Mask modifier
hides, faces hidden in edit mode), its modifiers and vertex groups, unless at most one shell without a new face is
left: then that shell is a piece too. The pieces become ``polySurfaceN`` under a group with the mesh's name: with at
most one such shell every piece is numbered by its lowest face number (Duplicate numbers its copies after every other
face, Extract keeps the face numbers), with two or more the new faces' shells come first and the rest last. The
pieces are selected in that order and nothing else, the last one the lead (active). Separate off: one mesh, the new
faces selected. One undo brings back the start: the one mesh in face mode with its faces picked."""

from importlib import import_module

import bmesh
import bpy
from mathutils import Matrix

import kit

menus = import_module(kit.MODULE + ".marking.menus")
modal = import_module(kit.MODULE + ".marking.modal")
option_windows = import_module(kit.MODULE + ".operators.option_windows")
in_view_target = import_module(kit.MODULE + ".ui.in_view_target")

NAME = "Human"
SHELLS = {"A": (0.0, 1.0), "B": (3.0, 1.0), "C": (-3.0, 0.2), "D": (6.0, 1.0)}   # x, size
# C: faces hidden in edit mode; D: hidden by a Mask modifier (not in the "keep" vertex group)


def _clean():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for me in list(bpy.data.meshes):
        bpy.data.meshes.remove(me)


def _shell_of(x):
    return min(SHELLS, key=lambda k: abs(SHELLS[k][0] - x))


def _scene():
    """One mesh ``Human`` of four cube shells; two neighbouring faces of A (its +X and +Z sides) picked in face mode."""
    _clean()
    me = bpy.data.meshes.new(NAME + "Shape")
    bm = bmesh.new()
    for x, size in SHELLS.values():
        bmesh.ops.create_cube(bm, size=size, matrix=Matrix.Translation((x, 0.0, 0.0)))
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(NAME, me)
    bpy.context.scene.collection.objects.link(ob)
    keep = ob.vertex_groups.new(name="keep")
    keep.add([v.index for v in me.vertices if _shell_of(v.co.x) != "D"], 1.0, 'REPLACE')
    mask = ob.modifiers.new("Mask", 'MASK')
    mask.vertex_group = "keep"
    bpy.context.view_layer.update()
    for o in bpy.context.scene.objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.context.tool_settings.mesh_select_mode = (False, False, True)
    bm = bmesh.from_edit_mesh(me)
    for el in (*bm.verts, *bm.edges, *bm.faces):
        el.select = False
    for f in bm.faces:
        c = f.calc_center_median()
        if _shell_of(c.x) == "C":
            f.hide_set(True)
        elif _shell_of(c.x) == "A" and (c.x > 0.4 or c.z > 0.4):
            f.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(me)
    assert sum(f.select for f in bm.faces) == 2
    return ob


def _shells(me):
    """The shells of ``me``, sorted: (the cube spot the shell lies on, its face count). Chipped faces stay in place."""
    parent = list(range(len(me.vertices)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for e in me.edges:
        a, b = find(e.vertices[0]), find(e.vertices[1])
        parent[a] = b
    groups = {}
    for p in me.polygons:
        groups.setdefault(find(p.vertices[0]), []).append(p)
    return sorted((_shell_of(ps[0].center.x), len(ps)) for ps in groups.values())


def _start(ob=None):
    """The start state: one mesh in edit mode, two faces of A picked, C hidden, the Mask modifier and the group."""
    ob = ob or bpy.data.objects.get(NAME)
    assert ob is not None and ob.type == 'MESH', ob
    assert len([o for o in bpy.data.objects if o.users_scene]) == 1, [o.name for o in bpy.data.objects]
    assert bpy.context.mode == 'EDIT_MESH', bpy.context.mode
    ob.update_from_editmode()
    me = ob.data
    assert len(me.polygons) == 24, len(me.polygons)
    picked = [p for p in me.polygons if p.select]
    assert len(picked) == 2 and all(_shell_of(p.center.x) == "A" for p in picked), len(picked)
    assert sum(p.hide for p in me.polygons) == 6
    assert ob.modifiers.get("Mask") is not None and ob.vertex_groups.get("keep") is not None


def _check_separated(new_faces, rest_faces):
    """Separate on: ``Human`` is a group of polySurface1 (the two new faces, one shell) and polySurface2 (the rest:
    shells A (with ``rest_faces[0]`` faces), B, C, D; hidden faces, Mask modifier and vertex group kept); both
    selected, polySurface2 (the last piece) active."""
    assert bpy.context.mode == 'OBJECT', bpy.context.mode
    grp = bpy.data.objects.get(NAME)
    assert grp is not None and grp.type == 'EMPTY', grp
    kids = {o.name: o for o in grp.children}
    assert sorted(kids) == ["polySurface1", "polySurface2"], sorted(kids)
    piece, rest = kids["polySurface1"], kids["polySurface2"]
    assert _shells(piece.data) == [("A", new_faces)], _shells(piece.data)
    assert len(piece.data.vertices) == 6, len(piece.data.vertices)
    assert _shells(rest.data) == sorted([("A", rest_faces), ("B", 6), ("C", 6), ("D", 6)]), _shells(rest.data)
    assert sum(p.hide for p in rest.data.polygons) == 6, "the faces hidden in edit mode stay hidden in the rest"
    assert rest.modifiers.get("Mask") is not None and rest.vertex_groups.get("keep") is not None
    sel = sorted(o.name for o in bpy.context.selected_objects)
    assert sel == ["polySurface1", "polySurface2"], sel
    assert bpy.context.view_layer.objects.active is rest
    for o in (piece, rest):
        assert "allset_duplicate_copy" not in o.data.attributes, o.name
    # the polyChipOff node leads the selection the command made: its manipulator and In-View Editor show on the
    # piece that holds it although the rest is active; picking only the rest ends that
    shown, node = in_view_target.object_shown(bpy.context)
    assert shown is piece and node is not None, (shown, node)
    piece.select_set(False)
    assert in_view_target.object_shown(bpy.context) == (None, None)
    piece.select_set(True)


def _check_kept(faces, picked_new):
    """Separate off: one mesh ``Human`` with ``faces`` faces in five shells, the two new faces selected."""
    assert bpy.context.mode == 'EDIT_MESH', bpy.context.mode
    ob = bpy.data.objects[NAME]
    assert len([o for o in bpy.data.objects if o.users_scene]) == 1
    ob.update_from_editmode()
    me = ob.data
    assert len(me.polygons) == faces, len(me.polygons)
    shells = _shells(me)
    assert sorted(shells) == sorted([("A", 2), ("A", 4 if not picked_new else 6), ("B", 6), ("C", 6), ("D", 6)]), \
        shells
    sel = [p for p in me.polygons if p.select]
    assert len(sel) == 2, len(sel)
    if picked_new:
        assert all(p.index >= 24 for p in sel), [p.index for p in sel]


# --- entries -------------------------------------------------------------------------------------------------------

def _ok(res, what):
    assert res == {'FINISHED'}, (what, res)


def _view3d():
    win = bpy.context.window_manager.windows[0]
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return bpy.context.temp_override(window=win, area=area, region=region)


def _menu(path):
    def run():
        with _view3d():
            _ok(bpy.ops.allset.menu_item(item=path), path)
    return run


def _marking(label):
    def run():
        action = next(i[1] for i in menus.SHIFT_FACE.items if isinstance(i, tuple) and i[0] == label)
        with _view3d():
            res = modal.run_action(bpy.context, action)
        assert res & {'FINISHED'}, (label, res)
    return run


def _shelf(command):
    def run():
        store = import_module(kit.MODULE + ".ui.shelf_store")
        shelf_data = import_module(kit.MODULE + ".ui.shelf_data")
        tab, label = next((t[0], lab) for t in shelf_data.SHELVES for lab, cmd in t[2] if cmd == command)
        index = next(i for i, lab, _a, _icon in store.all_buttons(tab) if lab == label)
        with _view3d():
            _ok(bpy.ops.allset.shelf_button(shelf=tab, index=index), command)
    return run


def _op(name, **props):
    def run():
        with _view3d():
            _ok(getattr(bpy.ops.allset, name)('EXEC_DEFAULT', **props), name)
    return run


def _window(**values):
    def run():
        with _view3d():
            _ok(bpy.ops.allset.opt_duplicate_face('EXEC_DEFAULT', **values), "Duplicate Face Options")
    return run


DUPLICATE_ON = {
    "Edit Mesh > Duplicate": _menu("Edit Mesh/Duplicate"),
    "Duplicate Face Options > Duplicate": _window(separate=True),
    "Shift+RMB marking menu Duplicate Face": _marking("Duplicate Face"),
    "shelf Duplicate": _shelf("DuplicateFace"),
    "operator": _op("duplicate_face"),
}
EXTRACT_ON = {
    "Edit Mesh > Extract": _menu("Edit Mesh/Extract"),
    "Shift+RMB marking menu Extract Faces": _marking("Extract Faces"),
    "shelf Extract": _shelf("ExtractFace"),
    "operator": _op("extract"),
}


def _each(entries, check):
    old = option_windows.saved("duplicate_face")
    try:
        option_windows.store("duplicate_face", {"separate": True, "offset": 0.0})
        for what, entry in entries.items():
            _start(_scene())
            entry()
            try:
                check()
            except AssertionError as e:
                raise AssertionError(what, *e.args) from None
            print("OK", what)
    finally:
        option_windows.store("duplicate_face", old)
        _clean()


def test_duplicate_separate_takes_out_only_the_copy():
    _each(DUPLICATE_ON, lambda: _check_separated(2, 6))


def test_extract_separate_takes_out_only_the_faces():
    _each(EXTRACT_ON, lambda: _check_separated(2, 4))


def test_separate_off_keeps_one_mesh():
    _start(_scene())
    _op("duplicate_face", separate=False)()
    _check_kept(26, True)
    _start(_scene())
    _window(separate=False)()
    _check_kept(26, True)
    _start(_scene())
    _op("extract", separate=False)()
    _check_kept(24, False)
    _clean()


def test_one_undo_brings_back_the_start():
    old = option_windows.saved("duplicate_face")
    try:
        option_windows.store("duplicate_face", {"separate": True, "offset": 0.0})
        for what, entry in (("Edit Mesh > Duplicate", _menu("Edit Mesh/Duplicate")),
                            ("Edit Mesh > Extract", _menu("Edit Mesh/Extract")),
                            ("shelf Duplicate", _shelf("DuplicateFace"))):
            _start(_scene())
            bpy.ops.ed.undo_push(message="before")
            entry()
            assert bpy.context.mode == 'OBJECT', what
            bpy.ops.ed.undo()
            try:
                _start()
            except AssertionError as e:
                raise AssertionError(what, "after one undo", *e.args) from None
            print("OK undo", what)
    finally:
        option_windows.store("duplicate_face", old)
        _clean()


# --- which piece is polySurface1 -----------------------------------------------------------------------------------

# a cube's faces in Maya's polyCube order (front, top, back, bottom, right, left), as (axis, side)
CUBE_FACES = ((1, -1), (2, 1), (1, 1), (2, -1), (0, 1), (0, -1))


def _cube_quads(x, size):
    """The six faces of a cube at ``x`` in Maya's polyCube face order, as corner lists."""
    h = size / 2.0
    quads = []
    for axis, side in CUBE_FACES:
        a, b = [i for i in range(3) if i != axis]
        quad = []
        for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            p = [0.0, 0.0, 0.0]
            p[axis], p[a], p[b] = side * h, u * h, v * h
            p[0] += x
            quad.append(tuple(p))
        quads.append(quad)
    return quads


def _row(count):
    """A plane of ``count`` faces in a row along X, face 0 at -X."""
    x0 = -count / 2.0
    return [[(x0 + i, -0.5, 0.0), (x0 + i + 1, -0.5, 0.0), (x0 + i + 1, 0.5, 0.0), (x0 + i, 0.5, 0.0)]
            for i in range(count)]


def _mesh(quads, picked):
    """One mesh ``M`` with ``quads`` as its faces in that order (shared corners welded), faces ``picked`` picked in
    face mode."""
    _clean()
    verts, faces, index = [], [], {}
    for quad in quads:
        face = []
        for co in quad:
            key = tuple(round(c, 5) for c in co)
            if key not in index:
                index[key] = len(verts)
                verts.append(co)
            face.append(index[key])
        faces.append(face)
    me = bpy.data.meshes.new("MShape")
    me.from_pydata(verts, [], faces)
    ob = bpy.data.objects.new("M", me)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.context.tool_settings.mesh_select_mode = (False, False, True)
    bm = bmesh.from_edit_mesh(me)
    bm.faces.ensure_lookup_table()
    for el in (*bm.verts, *bm.edges, *bm.faces):
        el.select = False
    for i in picked:
        bm.faces[i].select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(me)


def _centre(points):
    points = list(points)
    return tuple(round(sum(p[k] for p in points) / len(points), 3) for k in range(3))


def _centres(quads, faces):
    return sorted(_centre(quads[i]) for i in faces)


HUMAN = _cube_quads(0.0, 1.0) + _cube_quads(3.0, 1.0) + _cube_quads(-3.0, 0.2)
TWO = _cube_quads(0.0, 1.0) + _cube_quads(3.0, 1.0)
# (mesh, picked faces, operator, the pieces polySurface1.. as the start faces each holds: a copy or an extracted
# face holds the face it came from)
ORDER_CASES = {
    "cube f1 Duplicate": (_cube_quads(0.0, 1.0), [1], "duplicate_face", [range(6), [1]]),
    "cube f1 Extract": (_cube_quads(0.0, 1.0), [1], "extract", [[0, 2, 3, 4, 5], [1]]),
    "cube f1+f3 Extract": (_cube_quads(0.0, 1.0), [1, 3], "extract", [[0, 2, 4, 5], [1], [3]]),
    "two cubes f1 Duplicate": (TWO, [1], "duplicate_face", [[1], range(12)]),
    "two cubes f1 Extract": (TWO, [1], "extract", [[1], [0, *range(2, 12)]]),
    "two cubes f7 Extract": (TWO, [7], "extract", [[7], [*range(7), *range(8, 12)]]),
    "plane 3x1 f1 Duplicate": (_row(3), [1], "duplicate_face", [[0, 1, 2], [1]]),
    "plane 3x1 f0 Extract": (_row(3), [0], "extract", [[0], [1, 2]]),
    "plane 3x1 f1 Extract": (_row(3), [1], "extract", [[1], [0, 2]]),
    "plane 3x1 f0+f2 Extract": (_row(3), [0, 2], "extract", [[0], [1], [2]]),
    "Human f12 Duplicate": (HUMAN, [12], "duplicate_face", [[12], range(18)]),
    "Human f12 Extract": (HUMAN, [12], "extract", [[12], [*range(12), *range(13, 18)]]),
    "Human f0+f12 Duplicate": (HUMAN, [0, 12], "duplicate_face", [[0], [12], range(18)]),
    "Human f0+f12 Extract": (HUMAN, [0, 12], "extract", [[0], [12], [*range(1, 12), *range(13, 18)]]),
}


def test_piece_numbering_and_lead():
    """polySurface1.. in Maya's order: with at most one shell left without a new face, by lowest face number
    (copies after every other face); with two or more, the new faces' shells first, the rest last. All the pieces
    selected, the last one active."""
    old = option_windows.saved("duplicate_face")
    bad = []
    try:
        option_windows.store("duplicate_face", {"separate": True, "offset": 0.0})
        for what, (quads, picked, op, want) in ORDER_CASES.items():
            _mesh(quads, picked)
            _op(op)()
            grp = bpy.data.objects.get("M")
            kids = sorted((o for o in grp.children), key=lambda o: int(o.name[len("polySurface"):]))
            got = [sorted(_centre([o.matrix_world @ p.center]) for p in o.data.polygons) for o in kids]
            expect = [_centres(quads, faces) for faces in want]
            names = [o.name for o in kids]
            sel = sorted(o.name for o in bpy.context.selected_objects)
            act = bpy.context.view_layer.objects.active
            if (got != expect or names != ["polySurface%d" % (i + 1) for i in range(len(want))]
                    or sel != sorted(names) or act is not kids[-1]):
                bad.append((what, names, got, expect, sel, act.name if act else None))
            else:
                print("OK", what)
    finally:
        option_windows.store("duplicate_face", old)
        _clean()
    assert not bad, bad
