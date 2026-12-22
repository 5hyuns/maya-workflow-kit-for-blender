"""A component mode does the same whichever way it is entered (the keys in the 3D View and the UV Editor, the marking
menu, F8, the Status Line's buttons), and each component type keeps its own selection, like Maya."""

import bmesh
import bpy

import kit

UV_NAME = {"VERT": 'VERTEX', "EDGE": 'EDGE', "FACE": 'FACE'}
ROUTES = {"key": lambda k: bpy.ops.allset.component_mode(type=k),
          "marking menu": lambda k: bpy.ops.allset.mm_component(type=k),
          "UV Editor": lambda k: bpy.ops.allset.uv_component(mode=UV_NAME[k])}


def f8():
    return bpy.ops.allset.toggle_sel_mode()


def button(mode):
    return bpy.ops.allset.select_mode(mode=mode)


def uv_mode(mode='UV'):
    assert bpy.ops.allset.uv_component(mode=mode) == {'FINISHED'}


def cubes(n=1):
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    ts = bpy.context.scene.tool_settings
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for me in list(bpy.data.meshes):
        bpy.data.meshes.remove(me)
    bpy.context.window_manager.allset_mm_target = ""
    bpy.context.window_manager.allset_uv_shell_mask = False
    ts.use_uv_select_sync = True
    ts.mesh_select_mode = (True, False, False)
    out = []
    for i in range(n):
        bpy.ops.mesh.primitive_cube_add(location=(i * 5, 0, 0))
        out.append(bpy.context.object)
    return out


def mode(kind, route="key"):
    assert ROUTES[route](kind) == {'FINISHED'}, (kind, route)


def seq(bm, kind):
    s = {"VERT": bm.verts, "EDGE": bm.edges, "FACE": bm.faces}[kind]
    s.ensure_lookup_table()
    return s


def pick(ob, kind, indices):
    bm = bmesh.from_edit_mesh(ob.data)
    for s in (bm.verts, bm.edges, bm.faces):
        for el in s:
            el.select = False
    for i in indices:
        seq(bm, kind)[i].select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data)


def picked(ob, kind):
    return {el.index for el in seq(bmesh.from_edit_mesh(ob.data), kind) if el.select}


def pick_uv(ob, corners):
    for f in bmesh.from_edit_mesh(ob.data).faces:
        for i, lp in enumerate(f.loops):
            lp.uv_select_vert = (f.index, i) in corners
    bmesh.update_edit_mesh(ob.data)


def picked_uv(ob):
    return {(f.index, i) for f in bmesh.from_edit_mesh(ob.data).faces for i, lp in enumerate(f.loops)
            if lp.uv_select_vert}


def test_every_route_shows_each_types_own_selection():
    for route in ROUTES:
        for start in ("edit", "object", "uv", "shell"):
            ob, = cubes()
            mode("FACE")
            pick(ob, "FACE", [1])
            mode("VERT")
            pick(ob, "VERT", [2])
            mode("EDGE")
            pick(ob, "EDGE", [3])
            {"edit": lambda: None, "object": f8, "uv": uv_mode, "shell": lambda: uv_mode('SHELL')}[start]()
            for kind, want in (("VERT", {2}), ("FACE", {1}), ("EDGE", {3}), ("VERT", {2})):
                mode(kind, route)
                assert picked(ob, kind) == want, (route, start, kind, picked(ob, kind))
                assert bpy.context.scene.tool_settings.use_uv_select_sync


def test_a_type_entered_the_first_time_is_empty():
    for route in ROUTES:
        for kind in ("VERT", "EDGE", "FACE"):
            ob, = cubes()
            mode(kind, route)
            assert not picked(ob, "VERT"), (route, kind)
    for enter in (f8, lambda: button("COMPONENT")):
        ob, = cubes()
        enter()
        assert bpy.context.mode == 'EDIT_MESH' and not picked(ob, "VERT")


def test_f8_and_the_buttons_do_the_same():
    for out, back in ((f8, f8), (lambda: button("OBJECT"), lambda: button("COMPONENT"))):
        a, b = cubes(2)
        a.select_set(True)
        mode("FACE")
        pick(b, "FACE", [4])
        out()
        assert a.mode == b.mode == 'OBJECT'
        back()
        assert a.mode == b.mode == 'EDIT' and picked(b, "FACE") == {4}
        c = bpy.data.objects.new("C", bpy.data.meshes.new("C"))      # the active object is outside Edit Mode (#782)
        bpy.context.collection.objects.link(c)
        bpy.context.view_layer.objects.active = c
        out()
        assert a.mode == b.mode == 'OBJECT' and bpy.context.view_layer.objects.active == c


def test_each_object_keeps_its_own():
    a, b = cubes(2)
    mode("VERT")
    pick(b, "VERT", [6])
    mode("FACE")
    pick(b, "FACE", [4])
    f8()
    b.select_set(False)
    a.select_set(True)
    bpy.context.view_layer.objects.active = a
    mode("VERT")
    assert not picked(a, "VERT")
    f8()
    a.select_set(False)
    b.select_set(True)
    bpy.context.view_layer.objects.active = b
    f8()                    # Vertex mode now: b shows its vertex, not its face's corners
    assert picked(b, "VERT") == {6}, picked(b, "VERT")
    mode("FACE")
    assert picked(b, "FACE") == {4}


def test_a_new_object_with_an_old_name_starts_empty():
    ob, = cubes()
    name = ob.data.name
    mode("FACE")
    pick(ob, "FACE", [1])
    mode("VERT")
    f8()
    ob, = cubes()
    assert ob.data.name == name
    mode("FACE")
    assert not picked(ob, "FACE")


def test_uv_mode_keeps_its_uvs():
    ob, = cubes()
    mode("FACE")
    pick(ob, "FACE", [1])
    uv_mode()
    assert picked_uv(ob) == set()
    pick_uv(ob, {(2, 0), (3, 1)})
    mode("FACE")
    assert picked(ob, "FACE") == {1}
    uv_mode()
    assert picked_uv(ob) == {(2, 0), (3, 1)}
    f8()
    uv_mode()
    assert picked_uv(ob) == {(2, 0), (3, 1)}
    mode("VERT", "UV Editor")
    assert not picked(ob, "VERT"), "nothing was picked in Vertex mode"


def test_another_object_entered_in_uv_mode_shows_all_its_uvs():
    a, b = cubes(2)
    a.select_set(False)
    uv_mode()
    f8()
    b.select_set(False)
    a.select_set(True)
    bpy.context.view_layer.objects.active = a
    f8()
    assert all(f.select for f in bmesh.from_edit_mesh(a.data).faces) and picked_uv(a) == set()
    mode("FACE")
    assert not picked(a, "FACE")


def test_uv_shell_adds_to_the_faces():
    ob, = cubes()
    mode("FACE")
    pick(ob, "FACE", [1])
    uv_mode('SHELL')
    assert not picked(ob, "FACE")
    pick(ob, "FACE", [3, 4])
    f8()
    f8()
    assert not picked(ob, "FACE") and bpy.context.window_manager.allset_uv_shell_mask
    mode("FACE")
    assert picked(ob, "FACE") == {1, 3, 4}


def test_multi_component_adds_to_each_type():
    ob, = cubes()
    mode("FACE")
    pick(ob, "FACE", [1])
    mode("VERT")
    pick(ob, "VERT", [2])
    mode("MULTI")
    assert picked(ob, "VERT") == {2}, "the selection shown stays"
    pick(ob, "FACE", [3])
    mode("VERT")
    assert not picked(ob, "VERT"), "the picked face isn't converted"
    mode("FACE")
    assert picked(ob, "FACE") == {1, 3}


def test_multi_component_through_object_mode_sorts_only_the_last_picks():
    ob, = cubes()
    mode("MULTI")
    pick(ob, "FACE", [3])
    f8()
    f8()
    pick(ob, "FACE", [5])
    mode("FACE")
    assert picked(ob, "FACE") == {5}


def test_pick_mask_check_boxes_follow_the_same_rule():
    ob, = cubes()
    mode("FACE")
    pick(ob, "FACE", [1])
    mode("VERT")
    pick(ob, "VERT", [2])
    assert bpy.ops.allset.component_mask(kind='FACE') == {'FINISHED'}
    assert tuple(bpy.context.scene.tool_settings.mesh_select_mode) == (True, False, True)
    assert picked(ob, "VERT") == {2}
    assert bpy.ops.allset.component_mask(kind='VERT') == {'FINISHED'}
    assert picked(ob, "FACE") == {1}


def test_conversions_keep_the_type_they_came_from():
    for convert in (lambda: bpy.ops.allset.convert_selection(type='EDGE'),
                    lambda: bpy.ops.allset.uv_convert(to='EDGE')):
        ob, = cubes()
        mode("FACE")
        pick(ob, "FACE", [1])
        assert convert() == {'FINISHED'}
        assert len(picked(ob, "EDGE")) == 4
        mode("FACE")
        assert picked(ob, "FACE") == {1}
        mode("EDGE")
        assert len(picked(ob, "EDGE")) == 4


def test_every_route_refuses_live_and_hidden_objects():
    enters = [lambda r=r, k=k: ROUTES[r](k) for r in ROUTES for k in UV_NAME] + [f8, lambda: button("COMPONENT")]
    for hide in (True, False):
        ob, = cubes()
        if hide:
            ob.hide_set(True)
        else:
            assert bpy.ops.allset.make_live() == {'FINISHED'}
        bpy.context.view_layer.objects.active = ob
        for i, enter in enumerate(enters):
            assert enter() == {'CANCELLED'}, (hide, i)
            assert bpy.context.mode == 'OBJECT'
            assert tuple(bpy.context.scene.tool_settings.mesh_select_mode) == (True, False, False)
        if not hide:
            bpy.ops.allset.make_live()


def test_object_button_takes_a_skeleton_to_object_mode():
    cubes()
    bpy.ops.object.armature_add()
    ob = bpy.context.object
    assert button("COMPONENT") == {'FINISHED'} and ob.mode == 'EDIT'
    assert button("OBJECT") == {'FINISHED'} and ob.mode == 'OBJECT'
    bpy.ops.object.mode_set(mode='POSE')
    assert button("COMPONENT") == {'FINISHED'} and ob.mode == 'EDIT'
    bpy.ops.object.mode_set(mode='POSE')
    assert button("OBJECT") == {'FINISHED'} and ob.mode == 'OBJECT'
