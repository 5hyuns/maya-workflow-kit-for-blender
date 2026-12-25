"""Modeling results that every entry shares, checked against the way Maya does them: Local Scale of an extrusion
about each face's centre and its side edges, Create > Polygon Primitives from another object's component mode, Delete
History and Smooth Mesh Preview, Create Polygon, Mesh Display > Conform / Reverse, Insert Edge Loop positions."""

from importlib import import_module

import bmesh
import bpy
from mathutils import Vector

import kit

xf = import_module(kit.MODULE + ".operators.extrude_face")
loops = import_module(kit.MODULE + ".operators.edge_loops")


def _weighted_centre(points):
    """Mean of the edge midpoints weighted by edge length."""
    total, acc = 0.0, Vector()
    for i, p in enumerate(points):
        q = points[(i + 1) % len(points)]
        length = (q - p).length
        total += length
        acc += (p + q) / 2 * length
    return acc / total


def _trapezoid_strip():
    bm = bmesh.new()
    co = [(-2, 0, 0), (2, 0, 0), (1, 2, 0), (-1, 2, 0), (3, 2, 0), (1.5, 3, 0)]
    vs = [bm.verts.new(c) for c in co]
    faces = [bm.faces.new([vs[i] for i in f]) for f in ((0, 1, 2, 3), (1, 4, 5, 2))]
    bm.normal_update()
    return bm, faces


def test_local_scale_about_the_weighted_face_centre():
    """Like Maya, Local Scale scales each extruded face about the mean of its edge midpoints weighted by edge length
    (a trapezoid's centre sits toward its longer side), not about the mean of its corners."""
    for together in (False, True):
        bm, faces = _trapezoid_strip()
        before = {f.index: [v.co.copy() for v in f.verts] for f in faces}
        centres = {i: _weighted_centre(p) for i, p in before.items()}
        caps = xf.extrude(bm, [faces[0]] if together else faces, keep_faces_together=together,
                          local_scale_x=0.5, local_scale_y=0.5, local_scale_z=1.0,
                          direction=Vector((1.0, 0.0, 0.0)), fallback=Vector((0.0, 0.0, 1.0)))[0]
        cap = caps[0]
        got = [v.co.copy() for v in cap.verts]
        c = centres[0]
        want = [c + (p - c) * 0.5 for p in before[0]]
        err = max(min((g - w).length for g in got) for w in want)
        print("together", together, "err", err)
        assert err < 1e-5, (together, got, want)
        bm.free()


def test_local_rotate_turns_about_the_same_centre():
    bm, faces = _trapezoid_strip()
    pts = [v.co.copy() for v in faces[0].verts]
    c = _weighted_centre(pts)
    caps = xf.extrude(bm, [faces[0]], local_rotate_z=180.0, direction=Vector((1.0, 0.0, 0.0)),
                      fallback=Vector((0.0, 0.0, 1.0)))[0]
    got = [v.co.copy() for v in caps[0].verts]
    want = [Vector((2 * c.x - p.x, 2 * c.y - p.y, p.z)) for p in pts]
    err = max(min((g - w).length for g in got) for w in want)
    assert err < 1e-5, (got, want)
    bm.free()


def _clear():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)


def test_create_cube_from_another_objects_vertex_mode():
    """Interactive Creation off, a sphere in vertex mode with vertices picked: Create > Polygon Primitives > Cube
    makes pCube1 and leaves it the only selected object, nothing in component mode (like Maya)."""
    _clear()
    assert bpy.ops.allset.menu_item(item="Create/Polygon Primitives/Sphere") == {'FINISHED'}
    sphere = bpy.context.view_layer.objects.active
    sphere.location.x = 6.0
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='VERT')
    bm = bmesh.from_edit_mesh(sphere.data)
    for v in bm.verts:
        v.select_set(v.index < 2)
    bmesh.update_edit_mesh(sphere.data)
    res = bpy.ops.allset.menu_item(item="Create/Polygon Primitives/Cube")
    cube = bpy.context.view_layer.objects.active
    print(res, bpy.context.mode, cube.name, [o.name for o in bpy.context.selected_objects])
    assert res == {'FINISHED'} and cube is not sphere and cube.name == "pCube1", (res, cube.name)
    assert bpy.context.mode == 'OBJECT' and sphere.mode == 'OBJECT', (bpy.context.mode, sphere.mode)
    assert list(bpy.context.selected_objects) == [cube], [o.name for o in bpy.context.selected_objects]


def _cube_faces_extruded(faces=(1, 2, 3)):
    _clear()
    assert bpy.ops.allset.menu_item(item="Create/Polygon Primitives/Cube") == {'FINISHED'}
    ob = bpy.context.view_layer.objects.active
    old = len(ob.data.vertices)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='FACE')
    bm = bmesh.from_edit_mesh(ob.data)
    for f in bm.faces:
        f.select_set(f.index in faces)
    bmesh.update_edit_mesh(ob.data)
    assert bpy.ops.allset.menu_item(item="Edit Mesh/Extrude") == {'FINISHED'}
    bpy.ops.object.mode_set(mode='OBJECT')
    me = ob.data
    return old, [tuple(e.vertices) for e in me.edges], [tuple(p.vertices) for p in me.polygons]


def test_extrude_side_edges_run_from_the_old_vertex_every_time():
    """Like Maya, each new side edge of an extrusion runs from the old vertex to the new one above it, and the same
    selection gives the same vertices, edges and faces (with their directions) every time."""
    results = [_cube_faces_extruded() for _ in range(6)]
    assert all(r == results[0] for r in results), "the result changes from run to run"
    old, edges, _faces = results[0]
    side = [e for e in edges if (e[0] < old) != (e[1] < old)]
    assert side and all(e[0] < old <= e[1] for e in side), side


def _smooth_cube():
    _clear()
    assert bpy.ops.allset.menu_item(item="Create/Polygon Primitives/Cube") == {'FINISHED'}
    ob = bpy.context.view_layer.objects.active
    assert bpy.ops.allset.smooth_preview(level=3) == {'FINISHED'}
    return ob


def test_smooth_preview_is_display_only():
    """Like Maya, the 3 key shows the smooth preview, 0 turns it off like 1, and Delete History with the preview on
    keeps both the preview and the mesh's own points (the preview is not history)."""
    display = import_module(kit.MODULE + ".operators.display")
    ob = _smooth_cube()
    assert display.preview_mode(ob) == 3, display.preview_mode(ob)
    assert bpy.ops.allset.menu_item(item="Edit/Delete by Type/History") == {'FINISHED'}
    assert display.preview_mode(ob) == 3 and len(ob.data.vertices) == 8, (
        display.preview_mode(ob), len(ob.data.vertices))
    kc = kit.maya_kc()
    zero = [kmi for km in kc.keymaps for kmi in km.keymap_items
            if kmi.idname == "allset.smooth_preview" and kmi.type == 'ZERO']
    assert zero and all(kmi.properties.level == 1 for kmi in zero), [(k.type, k.properties.level) for k in zero]


def _uv_rows(me):
    layer = me.uv_layers.active
    return [tuple(round(c, 5) for c in layer.data[li].uv) for p in me.polygons for li in p.loop_indices]


def test_delete_history_leaves_the_modelled_mesh_as_it_is():
    """Delete History on a mesh with extrude and bevel nodes, like Maya: in face mode (only faces picked) it does
    nothing and face mode stays; on the object it ends the history while the points, faces, UVs, hard edges and
    face selection stay as they were."""
    rec = import_module(kit.MODULE + ".operators.extrude_record")
    _clear()
    assert bpy.ops.allset.menu_item(item="Create/Polygon Primitives/Cube") == {'FINISHED'}
    ob = bpy.context.view_layer.objects.active
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='FACE')
    bm = bmesh.from_edit_mesh(ob.data)
    for f in bm.faces:
        f.select_set(f.index == 1)
    bmesh.update_edit_mesh(ob.data)
    assert bpy.ops.allset.menu_item(item="Edit Mesh/Extrude") == {'FINISHED'}
    bpy.ops.mesh.select_mode(type='EDGE')
    bm = bmesh.from_edit_mesh(ob.data)
    for e in bm.edges:
        e.select_set(e.index < 4)
    bmesh.update_edit_mesh(ob.data)
    assert bpy.ops.allset.menu_item(item="Edit Mesh/Bevel") == {'FINISHED'}
    bpy.ops.mesh.select_mode(type='FACE')
    bm = bmesh.from_edit_mesh(ob.data)
    for f in bm.faces:
        f.select_set(f.index in (0, 3))
    bmesh.update_edit_mesh(ob.data)

    def state():
        me = ob.data
        return ([tuple(round(c, 5) for c in v.co) for v in me.vertices], [tuple(p.vertices) for p in me.polygons],
                _uv_rows(me), [e.use_edge_sharp for e in me.edges], [p.select for p in me.polygons])
    bpy.ops.object.mode_set(mode='OBJECT')
    before = state()
    assert rec.object_record(ob) is not None
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.allset.menu_item(item="Edit/Delete by Type/History")
    assert bpy.context.mode == 'EDIT_MESH' and tuple(bpy.context.tool_settings.mesh_select_mode) == (False, False, True)
    bpy.ops.object.mode_set(mode='OBJECT')
    assert rec.object_record(ob) is not None, "face mode: the history stays"
    assert bpy.ops.allset.menu_item(item="Edit/Delete by Type/History") == {'FINISHED'}
    assert rec.object_record(ob) is None, "object mode: the history ends"
    after = state()
    for name, a, b in zip(("points", "faces", "uvs", "hard edges", "selection"), before, after):
        assert a == b, name


def test_create_polygon_points_normal_and_uvs():
    """Create Polygon: the points in click order, counter-clockwise seen from above gives a face facing up, UVs the
    polygon's own projection scaled (aspect kept) into 0-1 from its first point, like Maya."""
    pd = import_module(kit.MODULE + ".operators.poly_draw")
    _clear()
    s = pd.settings(bpy.context)
    pd.reset_settings(s, 'CREATE')
    pts = [(0.0, 0.0, 0.0), (2.0, 0.0, 0.0), (2.0, 2.0, 0.0), (0.0, 2.0, 0.0)]
    ob = pd.create_polygon_object(bpy.context, [Vector(p) for p in pts], s)
    me = ob.data
    got = [tuple(v.co) for v in me.vertices]
    assert ob.name == "polySurface1" and got == pts, (ob.name, got)
    assert [tuple(p.vertices) for p in me.polygons] == [(0, 1, 2, 3)]
    assert (me.polygons[0].normal - Vector((0.0, 0.0, 1.0))).length < 1e-6, tuple(me.polygons[0].normal)
    assert _uv_rows(me) == [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)], _uv_rows(me)
    assert list(bpy.context.selected_objects) == [ob]


def _plane(flipped=()):
    """A 2 x 2 grid of faces, all facing +Z, then the faces in ``flipped`` turned round."""
    _clear()
    co = [(i % 3, i // 3, 0.0) for i in range(9)]
    faces = [(0, 1, 4, 3), (1, 2, 5, 4), (3, 4, 7, 6), (4, 5, 8, 7)]
    me = bpy.data.meshes.new("pPlane1")
    me.from_pydata(co, [], faces)
    me.update()
    ob = bpy.data.objects.new("pPlane1", me)
    bpy.context.scene.collection.objects.link(ob)
    _flip(ob, flipped)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    return ob


def _flip(ob, flipped):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.faces.ensure_lookup_table()
    for i in flipped:
        bm.faces[i].normal_flip()
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()


def _ups(ob):
    return [round(p.normal.z) for p in ob.data.polygons]


def _picked(ob):
    return [p.index for p in ob.data.polygons if p.select]


def test_conform_turns_the_fewer_faces_like_maya():
    """Conform on an object: each piece turns toward the winding most of its faces have (a tie keeps the
    lowest-numbered face's), and the faces it turned end up selected."""
    for flipped, ups, turned in (((0,), [1, 1, 1, 1], [0]), ((3,), [1, 1, 1, 1], [3]),
                                 ((0, 1, 2), [-1, -1, -1, -1], [3]), ((1, 2), [1, 1, 1, 1], [1, 2]),
                                 ((0, 3), [-1, -1, -1, -1], [1, 2])):
        ob = _plane(flipped)
        assert bpy.ops.allset.menu_item(item="Mesh Display/Conform") == {'FINISHED'}
        assert bpy.context.mode == 'OBJECT'
        assert _ups(ob) == ups and _picked(ob) == turned, (flipped, _ups(ob), _picked(ob))


def test_conform_closed_shell_follows_most_faces():
    """A cube with four of its six faces turned in: Conform turns the other two in as well (most faces win)."""
    _clear()
    assert bpy.ops.allset.menu_item(item="Create/Polygon Primitives/Cube") == {'FINISHED'}
    ob = bpy.context.view_layer.objects.active
    centre = sum((v.co for v in ob.data.vertices), Vector()) / len(ob.data.vertices)

    def outward():
        return [p.normal.dot(p.center - centre) > 0 for p in ob.data.polygons]
    _flip(ob, (0, 1, 2, 3))
    assert bpy.ops.allset.menu_item(item="Mesh Display/Conform") == {'FINISHED'}
    assert not any(outward()) and _picked(ob) == [4, 5], (outward(), _picked(ob))
    _flip(ob, (0, 1, 2, 3, 4))
    assert bpy.ops.allset.menu_item(item="Mesh Display/Conform") == {'FINISHED'}
    assert all(outward()) and _picked(ob) == [5], (outward(), _picked(ob))


def test_conform_in_face_mode_uses_the_picked_faces():
    ob = _plane((3,))
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='FACE')
    bm = bmesh.from_edit_mesh(ob.data)
    for f in bm.faces:
        f.select_set(f.index in (2, 3))
    bmesh.update_edit_mesh(ob.data)
    assert bpy.ops.allset.menu_item(item="Mesh Display/Conform") == {'FINISHED'}
    assert bpy.context.mode == 'EDIT_MESH'
    bpy.ops.object.mode_set(mode='OBJECT')
    assert _ups(ob) == [1, 1, 1, 1] and _picked(ob) == [3], (_ups(ob), _picked(ob))


def test_reverse_keeps_the_first_vertex_and_the_edges():
    """Reverse on an object turns every face round from its first vertex ([a, b, c, d] -> [a, d, c, b]), the edges
    keep their direction and every face is selected; in face mode only the picked faces turn, the edges between them
    and the rest become hard and the selection stays."""
    ob = _plane()
    edges = [tuple(e.vertices) for e in ob.data.edges]
    assert bpy.ops.allset.menu_item(item="Mesh Display/Reverse") == {'FINISHED'}
    me = ob.data
    assert [tuple(p.vertices) for p in me.polygons] == [(0, 3, 4, 1), (1, 4, 5, 2), (3, 6, 7, 4), (4, 7, 8, 5)], (
        [tuple(p.vertices) for p in me.polygons])
    assert [tuple(e.vertices) for e in me.edges] == edges and _ups(ob) == [-1] * 4 and _picked(ob) == [0, 1, 2, 3]
    ob = _plane()
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='FACE')
    bm = bmesh.from_edit_mesh(ob.data)
    for f in bm.faces:
        f.select_set(f.index == 1)
    bmesh.update_edit_mesh(ob.data)
    assert bpy.ops.allset.menu_item(item="Mesh Display/Reverse") == {'FINISHED'}
    bpy.ops.object.mode_set(mode='OBJECT')
    me = ob.data
    assert [tuple(p.vertices) for p in me.polygons][1] == (1, 4, 5, 2)
    assert _ups(ob) == [1, -1, 1, 1] and _picked(ob) == [1], (_ups(ob), _picked(ob))
    hard = sorted(tuple(sorted(e.vertices)) for e in me.edges if e.use_edge_sharp)
    assert hard == [(1, 4), (4, 5)], hard


def _three_edge_ring():
    """Two quads stacked: ring edges (0, 1), (2, 3), (4, 5) of lengths about 4.05, 4 and 5."""
    bm = bmesh.new()
    co = [(-2, 1.6, 0), (2, 1.0, 0), (-2, 0, 0), (2, 0, 0), (-2, -1, 0), (3, -1, 0)]
    vs = [bm.verts.new(c) for c in co]
    for f in ((0, 1, 3, 2), (2, 3, 5, 4)):
        bm.faces.new([vs[i] for i in f])
    bm.verts.ensure_lookup_table()
    return bm, vs


def _new_points(bm, n_old):
    return sorted((round(v.co.x, 4), round(v.co.y, 4)) for v in bm.verts[n_old:])


def test_insert_edge_loop_positions():
    """Insert Edge Loop on the top edge at 0.3 from its first vertex: Relative cuts every ring edge at 0.3, Equal
    distance cuts each at the same distance from the same side, Multiple edge loops (2 / 3) cut at thirds / quarters."""
    def run(position, count=2):
        bm, vs = _three_edge_ring()
        loops.insert_loops(bm, bm.edges.get((vs[0], vs[1])), 0.3, position, count)
        bm.verts.ensure_lookup_table()
        return _new_points(bm, 6)
    d = 0.3 * (Vector((2, 1.0)) - Vector((-2, 1.6))).length
    top = (round(-2 + 0.3 * 4, 4), round(1.6 - 0.3 * 0.6, 4))
    assert run('RELATIVE') == sorted([top, (-0.8, 0.0), (-0.5, -1.0)]), run('RELATIVE')
    assert run('EQUAL') == sorted([top, (round(-2 + d, 4), 0.0), (round(-2 + d, 4), -1.0)]), run('EQUAL')
    for n in (2, 3):
        want = []
        for k in range(1, n + 1):
            f = k / (n + 1)
            want += [(round(-2 + 4 * f, 4), round(1.6 - 0.6 * f, 4)), (round(-2 + 4 * f, 4), 0.0),
                     (round(-2 + 5 * f, 4), -1.0)]
        assert run('MULTIPLE', n) == sorted(want), (n, run('MULTIPLE', n))
