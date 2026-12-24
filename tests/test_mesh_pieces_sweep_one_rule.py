"""Mesh > Separate and Mesh > Combine from every entry (menu item, marking menu, shelf button, the operator), like
Maya:

- Separate (object mode): each shell a ``polySurfaceN`` under a group with the mesh's name, numbered by the shell's
  lowest face number (not its vertices), all selected in that order, the last one the lead. Several meshes: in the
  order they were picked, the numbers going on; the last mesh's pieces stay selected.
- Separate of picked faces (face mode): the shells holding a picked face each become a piece; the other shells stay
  one piece, numbered last (two or more) or a piece too, numbered by face (one). Every picked shell: one piece per
  shell. Vertices or edges only, faces of two meshes, or a mesh of one shell: nothing happens. Object mode after.
- Combine: one new mesh at the world root, its faces in the order the meshes were picked, pivot at the bounding-box
  centre, every material kept, only it selected. Its name is the first picked mesh's, with the next number when
  that mesh was at the world root (Maya leaves the picked transforms behind: pCube1 -> pCube2, box -> box1); under a
  group the name is free (pCube1 stays pCube1, pCube5 stays pCube5).
- One undo brings back the start."""

from importlib import import_module

import bmesh
import bpy
from mathutils import Matrix, Vector

import kit
import test_duplicate_extract_separate_one_rule as des

menus = import_module(kit.MODULE + ".marking.menus")
modal = import_module(kit.MODULE + ".marking.modal")
pick_order = import_module(kit.MODULE + ".operators.pick_order")

HUMAN, TWO = des.HUMAN, des.TWO


def _mesh_object(name, quads, x=0.0):
    """Mesh object ``name`` with ``quads`` as its faces in that order (shared corners welded)."""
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
    me = bpy.data.meshes.new(name + "Shape")
    me.from_pydata(verts, [], faces)
    ob = bpy.data.objects.new(name, me)
    ob.location.x = x
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    return ob


def _strip_object(name):
    """``_strip_cut`` as mesh ``name``: vertices in the order f0, f2, f1, faces in the order f0, f1, f2."""
    quads = des._row(3)
    verts = [co for i in (0, 2, 1) for co in quads[i]]
    faces = [[0, 1, 2, 3], [8, 9, 10, 11], [4, 5, 6, 7]]
    me = bpy.data.meshes.new(name + "Shape")
    me.from_pydata(verts, [], faces)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    return ob


def _pick(*obs):
    for o in bpy.context.scene.objects:
        o.select_set(False)
    for o in obs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = obs[-1]
    pick_order.set_order(bpy.context, list(obs))       # picked one after the other


def _face_mode(ob, faces=(), verts=()):
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.context.tool_settings.mesh_select_mode = (bool(verts), False, not verts)
    bm = bmesh.from_edit_mesh(ob.data)
    bm.faces.ensure_lookup_table()
    bm.verts.ensure_lookup_table()
    for el in (*bm.verts, *bm.edges, *bm.faces):
        el.select = False
    for i in faces:
        bm.faces[i].select_set(True)
    for i in verts:
        bm.verts[i].select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data)


def _centres_world(ob):
    return sorted(des._centre([ob.matrix_world @ p.center]) for p in ob.data.polygons)


def _pieces(grp_name):
    grp = bpy.data.objects.get(grp_name)
    assert grp is not None and grp.type == 'EMPTY', grp
    return sorted(grp.children, key=lambda o: int(o.name[len("polySurface"):]))


def _check_pieces(grp_name, quads, want, x=0.0, selected=True):
    """The group ``grp_name`` holds polySurfaceN.. (numbered from the lowest free number) holding the start faces
    ``want`` (lists of face indices into ``quads``); with ``selected`` they are the selection, the last active."""
    kids = _pieces(grp_name)
    got = [_centres_world(o) for o in kids]
    shift = Matrix.Translation((x, 0.0, 0.0))
    expect = [sorted(des._centre([shift @ Vector(c) for c in quads[i]]) for i in faces) for faces in want]
    assert got == expect, (grp_name, [o.name for o in kids], got, expect)
    if selected:
        sel = sorted(o.name for o in bpy.context.selected_objects)
        assert sel == sorted(o.name for o in kids), (sel, [o.name for o in kids])
        assert bpy.context.view_layer.objects.active is kids[-1], bpy.context.view_layer.objects.active
    return [o.name for o in kids]


# --- entries -------------------------------------------------------------------------------------------------------

def _menu(path):
    def run():
        with des._view3d():
            return bpy.ops.allset.menu_item(item=path)
    return run


def _marking(menu, label):
    def run():
        action = next(i[1] for i in menu.items if isinstance(i, tuple) and i[0] == label)
        with des._view3d():
            res = modal.run_action(bpy.context, action)
        return {'FINISHED'} if 'FINISHED' in res else res
    return run


def _shelf(command):
    def run():
        store = import_module(kit.MODULE + ".ui.shelf_store")
        shelf_data = import_module(kit.MODULE + ".ui.shelf_data")
        tab, label = next((t[0], lab) for t in shelf_data.SHELVES for lab, cmd in t[2] if cmd == command)
        index = next(i for i, lab, _a, _icon in store.all_buttons(tab) if lab == label)
        with des._view3d():
            return bpy.ops.allset.shelf_button(shelf=tab, index=index)
    return run


def _op(name):
    def run():
        with des._view3d():
            return getattr(bpy.ops.allset, name)('EXEC_DEFAULT')
    return run


SEPARATE = {
    "Mesh > Separate": _menu("Mesh/Separate"),
    "Shift+RMB marking menu Separate": _marking(menus.SHIFT_OBJECT, "Separate"),
    "operator": _op("separate"),
}
SEPARATE_FACES = {
    "Mesh > Separate": _menu("Mesh/Separate"),
    "operator": _op("separate"),
}
COMBINE = {
    "Mesh > Combine": _menu("Mesh/Combine"),
    "Shift+RMB marking menu Combine": _marking(menus.SHIFT_OBJECT, "Combine"),
    "shelf Combine": _shelf("CombinePolygons"),
    "operator": _op("combine"),
}


def _each(entries, cases, run_case):
    bad = []
    for what, entry in entries.items():
        for case, args in cases.items():
            des._clean()
            try:
                run_case(entry, *args)
                print("OK", what, "|", case)
            except AssertionError as e:
                bad.append((what, case, *e.args))
    des._clean()
    for b in bad:
        print("BAD", b)
    assert not bad, bad


# --- Separate ------------------------------------------------------------------------------------------------------

SEPARATE_CASES = {
    "Human (3 shells)": (lambda: _mesh_object("M", HUMAN), HUMAN, [range(6), range(6, 12), range(12, 18)]),
    "three faces, the middle one's vertices last": (lambda: _strip_object("M"), des._row(3), [[0], [1], [2]]),
}


def test_separate_numbers_shells_by_face():
    def run(entry, make, quads, want):
        ob = make()
        _pick(ob)
        res = entry()
        assert res == {'FINISHED'}, res
        names = _check_pieces("M", quads, want)
        assert names == ["polySurface%d" % (i + 1) for i in range(len(want))], names
        for o in _pieces("M"):
            assert "allset_separate_order" not in o.data.attributes, o.name
    _each(SEPARATE, SEPARATE_CASES, run)


def test_separate_meshes_in_pick_order():
    def run(entry):
        two = _mesh_object("Two", TWO)
        two.location.z = 5.0
        human = _mesh_object("Human", HUMAN)
        _pick(two, human)
        assert entry() == {'FINISHED'}
        bpy.context.view_layer.update()
        assert [o.name for o in _pieces("Two")] == ["polySurface1", "polySurface2"], [o.name for o in _pieces("Two")]
        names = [o.name for o in _pieces("Human")]
        assert names == ["polySurface3", "polySurface4", "polySurface5"], names
        sel = sorted(o.name for o in bpy.context.selected_objects)
        assert sel == names, sel
        assert bpy.context.view_layer.objects.active.name == "polySurface5"
    _each(SEPARATE, {"Two, then Human": ()}, run)


FACE_CASES = {
    "Human f0 f1 (shell A)": (HUMAN, [0, 1], [range(6), range(6, 18)]),
    "Human f12 (shell C)": (HUMAN, [12], [range(12, 18), range(12)]),
    "two cubes f7 (one other shell)": (TWO, [7], [range(6), range(6, 12)]),
    "Human every face": (HUMAN, range(18), [range(6), range(6, 12), range(12, 18)]),
}


def test_separate_picked_faces():
    def run(entry, quads, picked, want):
        ob = _mesh_object("M", quads)
        _pick(ob)
        _face_mode(ob, faces=picked)
        res = entry()
        assert res == {'FINISHED'}, res
        assert bpy.context.mode == 'OBJECT', bpy.context.mode
        names = _check_pieces("M", quads, want)
        assert names == ["polySurface%d" % (i + 1) for i in range(len(want))], names
        for o in _pieces("M"):
            assert "allset_separate_picked" not in o.data.attributes, o.name
    _each(SEPARATE_FACES, FACE_CASES, run)


def test_separate_without_faces_does_nothing():
    """Vertices only, nothing picked, faces of two meshes, or a mesh of one shell: no change, still in edit mode."""
    def one(quads, faces=(), verts=(), second=False):
        ob = _mesh_object("M", quads)
        obs = [ob]
        if second:
            other = _mesh_object("N", TWO, x=0.0)
            other.location.z = 5.0
            obs.append(other)
        _pick(*obs)
        bpy.ops.object.mode_set(mode='EDIT')
        _face_mode(ob, faces=faces, verts=verts)
        if second:
            bm = bmesh.from_edit_mesh(obs[1].data)
            bm.faces.ensure_lookup_table()
            bm.faces[7].select_set(True)
            bmesh.update_edit_mesh(obs[1].data)
        return obs

    def run(entry, quads, faces, verts, second):
        obs = one(quads, faces, verts, second)
        res = entry()
        assert res == {'CANCELLED'}, res
        assert bpy.context.mode == 'EDIT_MESH', bpy.context.mode
        for o in obs:
            o.update_from_editmode()
            assert len(o.data.polygons) == len(quads if o is obs[0] else TWO), o.name
            assert "allset_separate_picked" not in o.data.attributes
        assert sorted(o.name for o in bpy.data.objects) == sorted(o.name for o in obs)

    cases = {
        "Human vertex 0": (HUMAN, (), [0], False),
        "Human nothing picked": (HUMAN, (), (), False),
        "Human f0 + two cubes f7": (HUMAN, [0], (), True),
        "one cube f0": (des._cube_quads(0.0, 1.0), [0], (), False),
    }
    _each({"operator": _op("separate")}, cases, run)


def test_separate_one_undo():
    for what, picked in (("object mode", None), ("picked faces", [0, 1])):
        des._clean()
        ob = _mesh_object("M", HUMAN)
        _pick(ob)
        if picked:
            _face_mode(ob, faces=picked)
        bpy.ops.ed.undo_push(message="before")
        assert _menu("Mesh/Separate")() == {'FINISHED'}
        assert bpy.data.objects["M"].type == 'EMPTY'
        bpy.ops.ed.undo()
        ob = bpy.data.objects.get("M")
        assert ob is not None and ob.type == 'MESH', (what, ob)
        if picked:
            assert bpy.context.mode == 'EDIT_MESH', (what, bpy.context.mode)
            bpy.ops.object.mode_set(mode='OBJECT')
        assert len(ob.data.polygons) == 18, (what, len(ob.data.polygons))
        assert not [o for o in bpy.data.objects if o.name.startswith("polySurface") and o.users_scene], what
        print("OK undo", what)
    des._clean()


# --- Combine -------------------------------------------------------------------------------------------------------

def _sphere(name, x, y=0.0):
    me = bpy.data.meshes.new(name + "Shape")
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.location = (x, y, 0.0)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    return ob


def _red(ob):
    mat = bpy.data.materials.get("red") or bpy.data.materials.new("red")
    ob.data.materials.append(mat)


def _group(name, z, *obs):
    grp = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(grp)
    grp.location.z = z
    for o in obs:
        o.parent = grp
    bpy.context.view_layer.update()
    return grp


def _scene_cube_sphere(names=("pCube1", "pSphere1"), group=None):
    cube = _mesh_object(names[0], des._cube_quads(0.0, 1.0), x=-2.0)
    sphere = _sphere(names[1], 2.0, 1.0)
    _red(sphere)
    if group == "same":
        _group("grp", 3.0, cube, sphere)
    elif group == "cube":
        _group("grp", 3.0, cube)
    return {"cube": cube, "sphere": sphere}


COMBINE_CASES = {
    "pCube1 then pSphere1 at the world root": (lambda: _scene_cube_sphere(), ("cube", "sphere"), "pCube2"),
    "pSphere1 then pCube1": (lambda: _scene_cube_sphere(), ("sphere", "cube"), "pSphere2"),
    "both under a group": (lambda: _scene_cube_sphere(group="same"), ("cube", "sphere"), "pCube1"),
    "pCube5 under a group, then a sphere": (lambda: _scene_cube_sphere(("pCube5", "pSphere1"), "cube"),
                                            ("cube", "sphere"), "pCube5"),
    "box then a sphere": (lambda: _scene_cube_sphere(("box", "pSphere1")), ("cube", "sphere"), "box1"),
}


def test_combine_name_order_pivot():
    def run(entry, make, picked, name):
        obs = make()
        order = [obs[k] for k in picked]
        centres = [_centres_world(o) for o in order]
        counts = [len(o.data.polygons) for o in order]
        corners = [o.matrix_world @ Vector(c) for o in order for c in o.bound_box]
        mid = Vector([(min(c[i] for c in corners) + max(c[i] for c in corners)) / 2 for i in range(3)])
        _pick(*order)
        assert entry() == {'FINISHED'}
        ob = bpy.data.objects.get(name)
        assert ob is not None and ob.type == 'MESH', ([o.name for o in bpy.data.objects], name)
        assert ob.parent is None, ob.parent
        assert [o.name for o in bpy.context.selected_objects] == [name], [o.name for o in
                                                                          bpy.context.selected_objects]
        assert bpy.context.view_layer.objects.active is ob
        base = name.rstrip("0123456789")
        assert ob.data.name == f"{base}Shape{name[len(base):]}", ob.data.name
        assert (ob.matrix_world.translation - mid).length < 1e-4, (tuple(ob.matrix_world.translation), tuple(mid))
        polys = list(ob.data.polygons)
        start = 0
        for want, n in zip(centres, counts):
            got = sorted(des._centre([ob.matrix_world @ p.center]) for p in polys[start:start + n])
            assert got == want, ("faces in pick order", start, n)
            start += n
        assert start == len(polys)
        assert "red" in [m.name for m in ob.data.materials if m], [m and m.name for m in ob.data.materials]
        assert not [o for o in bpy.data.objects if o.type == 'MESH' and o is not ob and o.users_scene]
    _each(COMBINE, COMBINE_CASES, run)


def test_combine_three_in_pick_order():
    def run(entry):
        cone = _mesh_object("pCone1", des._row(2), x=0.0)
        cube = _mesh_object("pCube1", des._cube_quads(0.0, 1.0), x=4.0)
        sphere = _sphere("pSphere1", -4.0)
        order = [cone, cube, sphere]
        centres = [_centres_world(o) for o in order]
        counts = [len(o.data.polygons) for o in order]
        _pick(*order)
        assert entry() == {'FINISHED'}
        ob = bpy.data.objects["pCone2"]
        polys = list(ob.data.polygons)
        start = 0
        for want, n in zip(centres, counts):
            got = sorted(des._centre([ob.matrix_world @ p.center]) for p in polys[start:start + n])
            assert got == want, ("faces in pick order", start, n)
            start += n
    _each(COMBINE, {"pCone1, pCube1, pSphere1": ()}, run)


def test_combine_one_undo():
    des._clean()
    obs = _scene_cube_sphere()
    _pick(obs["cube"], obs["sphere"])
    bpy.ops.ed.undo_push(message="before")
    assert _menu("Mesh/Combine")() == {'FINISHED'}
    assert "pCube2" in bpy.data.objects
    bpy.ops.ed.undo()
    names = sorted(o.name for o in bpy.data.objects if o.users_scene)
    assert names == ["pCube1", "pSphere1"], names
    des._clean()
