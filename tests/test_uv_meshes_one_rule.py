"""UV commands on several meshes: Stack and Distribute lay all shells out as one set, Normalize fills the tile with
each mesh; an edge gives Pin the UVs of its ends on both faces, Copy takes faces only; To Shell takes the whole mesh shell over
UV borders and seams."""

import bmesh
import bpy

import kit  # noqa: F401


def _clear():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)


def _planes(*boxes):
    """A one-face mesh per UV box (u0, v0, u1, v1), all in Edit Mode with everything selected."""
    _clear()
    obs = []
    for i, (u0, v0, u1, v1) in enumerate(boxes):
        me = bpy.data.meshes.new(f"plane{i}")
        me.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [], [(0, 1, 2, 3)])
        layer = me.uv_layers.new(name="map1")
        for loop, co in zip(layer.data, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
            loop.uv = co
        ob = bpy.data.objects.new(f"plane{i}", me)
        bpy.context.collection.objects.link(ob)
        obs.append(ob)
    _edit(obs, (False, False, True))
    bpy.ops.mesh.select_all(action='SELECT')
    return obs


def _edit(obs, select_mode):
    bpy.context.view_layer.update()
    for ob in bpy.context.view_layer.objects:
        ob.select_set(ob in obs)
    bpy.context.view_layer.objects.active = obs[0]
    bpy.context.scene.tool_settings.use_uv_select_sync = True
    bpy.context.scene.tool_settings.mesh_select_mode = select_mode
    bpy.ops.object.mode_set(mode='EDIT')


def _box(ob):
    bm = bmesh.from_edit_mesh(ob.data)
    uv = bm.loops.layers.uv.active
    us = [l[uv].uv for f in bm.faces for l in f.loops]
    return (min(u.x for u in us), min(u.y for u in us), max(u.x for u in us), max(u.y for u in us))


def _near(a, b):
    return all(abs(x - y) < 1e-5 for x, y in zip(a, b))


BOXES = ((0.0, 0.0, 1.0, 1.0), (2.0, 0.0, 2.5, 0.5))           # around both: centre (1.25, 0.5)


def test_stack_uses_one_centre():
    a, b = _planes(*BOXES)
    assert bpy.ops.allset.uv_stack() == {'FINISHED'}
    assert _near(_box(a), (0.75, 0.0, 1.75, 1.0)), _box(a)
    assert _near(_box(b), (1.0, 0.25, 1.5, 0.75)), _box(b)


def test_distribute_makes_one_row():
    a, b = _planes(*BOXES)
    assert bpy.ops.allset.uv_distribute() == {'FINISHED'}
    assert _near(_box(a), (0.75, 0.0, 1.75, 1.0)), _box(a)
    assert _near(_box(b), (1.75, 0.25, 2.25, 0.75)), _box(b)


def test_normalize_fills_the_tile_per_mesh():
    a, b = _planes((0.2, 0.2, 0.4, 0.4), (0.5, 0.1, 0.9, 0.2))
    assert bpy.ops.allset.uv_normalize() == {'FINISHED'}
    assert _near(_box(a), (0, 0, 1, 1)) and _near(_box(b), (0, 0, 1, 1)), (_box(a), _box(b))


def _cut_cube(select_mode):
    """A cube with every face its own UV shell and every edge a seam; Edit Mode, nothing selected."""
    _clear()
    bpy.ops.mesh.primitive_cube_add(size=2)
    ob = bpy.context.object
    layer = ob.data.uv_layers.active or ob.data.uv_layers.new(name="map1")
    for poly in ob.data.polygons:
        for li, (u, v) in zip(poly.loop_indices, ((0, 0), (1, 0), (1, 1), (0, 1))):
            layer.data[li].uv = (u + 2 * poly.index, v)
    for e in ob.data.edges:
        e.use_seam = True
    _edit([ob], select_mode)
    bpy.ops.mesh.select_all(action='DESELECT')
    return ob, bmesh.from_edit_mesh(ob.data)


def _pinned(bm):
    uv = bm.loops.layers.uv.active
    return {(l.vert.index, round(l[uv].uv.x, 4), round(l[uv].uv.y, 4)) for f in bm.faces for l in f.loops
            if l[uv].pin_uv}


def test_an_edge_pins_the_uvs_beside_it():
    ob, bm = _cut_cube((False, True, False))
    bm.edges.ensure_lookup_table()
    edge = bm.edges[0]
    edge.select_set(True)
    ends = {v.index for v in edge.verts}
    bmesh.update_edit_mesh(ob.data)
    assert bpy.ops.allset.uv_pin_selection() == {'FINISHED'}
    got = _pinned(bmesh.from_edit_mesh(ob.data))
    assert len(got) == 4 and {k[0] for k in got} == ends, got
    assert bpy.ops.allset.uv_pin_selection(mode='INVERT') == {'FINISHED'}    # like Maya: every UV of the mesh
    after = _pinned(bmesh.from_edit_mesh(ob.data))
    assert after and not after & got, after
    bpy.ops.allset.uv_pin_selection()
    assert bpy.ops.allset.uv_pin_selection(mode='UNPIN') == {'FINISHED'}
    assert not _pinned(bmesh.from_edit_mesh(ob.data)) & got


def test_copy_takes_faces_only():
    ob, bm = _cut_cube((False, True, False))
    bm.edges.ensure_lookup_table()
    bm.edges[0].select_set(True)
    bmesh.update_edit_mesh(ob.data)
    assert bpy.ops.allset.uv_copy_faces() == {'CANCELLED'}
    ob, bm = _cut_cube((False, False, True))
    bm.faces.ensure_lookup_table()
    bm.faces[0].select_set(True)
    bmesh.update_edit_mesh(ob.data)
    assert bpy.ops.allset.uv_copy_faces() == {'FINISHED'}


def test_to_shell_crosses_uv_borders():
    for mode, name, count in (((True, False, False), "verts", 8), ((False, True, False), "edges", 12),
                              ((False, False, True), "faces", 6)):
        ob, bm = _cut_cube(mode)
        seq = getattr(bm, name)
        seq.ensure_lookup_table()
        seq[0].select_set(True)
        bmesh.update_edit_mesh(ob.data)
        assert bpy.ops.allset.select_convert(kind='SHELL') == {'FINISHED'}
        bm = bmesh.from_edit_mesh(ob.data)
        assert sum(x.select for x in getattr(bm, name)) == count, name
