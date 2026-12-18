"""Discussion #790: Display > Polygons > Standard / Soft/Hard / Hard Edges (color) / Hard Edges keep the edge display on
each mesh (every mesh, or the selected ones with Limit to Selected); the marking menus' Toggle Soft Edge Display acts on
the selected meshes. Kit: ui/edge_display.py."""

from importlib import import_module

import bmesh
import bpy
import numpy as np

import kit

edge_display = import_module(kit.MODULE + ".ui.edge_display")
menu_map = import_module(kit.MODULE + ".ui.menu_map")
menus = import_module(kit.MODULE + ".marking.menus")
object_normals = import_module(kit.MODULE + ".ui.object_normals")
preferences = import_module(kit.MODULE + ".preferences")

POLYGONS = "Display/Polygons"


def _meshes(n=3):
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    obs = []
    for i in range(n):
        bpy.ops.mesh.primitive_cube_add(location=(3 * i, 0, 0))
        obs.append(bpy.context.object)
    return obs


def _limit(on):
    setattr(preferences.get(bpy.context), object_normals.LIMIT_PREF, on)


def _select(*obs):
    bpy.ops.object.select_all(action='DESELECT')
    for ob in obs:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = obs[0] if obs else None


def _item(name):
    return bpy.ops.allset.menu_item(item=f"{POLYGONS}/{name}")


def _modes(obs):
    return [ob.allset_edge_display for ob in obs]


def test_items_set_the_display_on_every_mesh():
    _limit(False)
    obs = _meshes()
    _select(obs[0])
    for name, mode in (("Soft/Hard Edges", 'SOFT_HARD'), ("Hard Edges (color)", 'HARD_COLOR'), ("Hard Edges", 'HARD'),
                       ("Hard Edges", 'HARD'), ("Standard Edges", 'STANDARD')):
        assert _item(name) == {'FINISHED'}
        assert _modes(obs) == [mode] * 3, (name, _modes(obs))


def test_limit_to_selected():
    obs = _meshes()
    _limit(True)
    try:
        _select(obs[1])
        _item("Hard Edges (color)")
        assert _modes(obs) == ['STANDARD', 'HARD_COLOR', 'STANDARD']
    finally:
        _limit(False)


def test_toggle_acts_on_the_selected_meshes():
    _limit(False)
    a, b, c = _meshes()
    op, props = menus.SOFT_EDGE_DISPLAY
    assert op == "allset.poly_edge_display"
    _select(a)
    bpy.ops.allset.poly_edge_display(**props)
    assert _modes((a, b, c)) == ['SOFT_HARD', 'STANDARD', 'STANDARD']
    _select(a, b)                                   # mixed: the active mesh decides for all
    bpy.ops.allset.poly_edge_display(**props)
    assert _modes((a, b, c)) == ['STANDARD'] * 3
    a.allset_edge_display = 'HARD_COLOR'
    bpy.ops.allset.poly_edge_display(**props)       # any display turns back to Standard
    assert _modes((a, b)) == ['STANDARD'] * 2
    _select(b, a)
    a.allset_edge_display = 'SOFT_HARD'
    bpy.ops.allset.poly_edge_display(**props)
    assert _modes((a, b)) == ['SOFT_HARD'] * 2
    _select()
    assert bpy.ops.allset.poly_edge_display(**props) == {'CANCELLED'}
    assert _modes((a, b, c)) == ['SOFT_HARD', 'SOFT_HARD', 'STANDARD']


def test_toggle_in_component_mode():
    a, b = _meshes(2)
    _select(a)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.allset.poly_edge_display(mode='TOGGLE_SOFT')
    assert _modes((a, b)) == ['SOFT_HARD', 'STANDARD']
    bpy.ops.object.mode_set(mode='OBJECT')


def test_reset_display():
    _limit(False)
    obs = _meshes()
    _item("Soft/Hard Edges")
    _item("Reset Display")
    assert _modes(obs) == ['STANDARD'] * 3


def _grid():
    _meshes(0)
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=2, y_subdivisions=2)
    return bpy.context.object


def _both(me):
    """hard_edges of the mesh, checked against the edit-mesh rule."""
    hard = edge_display.hard_edges(me)
    bm = bmesh.new()
    bm.from_mesh(me)
    other = edge_display.hard_edges_bmesh(bm)
    bm.free()
    assert np.array_equal(hard, other)
    return hard


def test_hard_edges():
    me = _grid().data
    assert _both(me).all(), "flat faces: every edge is hard"
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.update()
    faces = np.zeros(len(me.edges), int)
    for lp in me.loops:
        faces[lp.edge_index] += 1
    assert np.array_equal(_both(me), faces == 1), "smooth: only the open border"
    inner = int(np.flatnonzero(faces == 2)[0])
    me.edges[inner].use_edge_sharp = True
    assert _both(me)[inner] and _both(me).sum() == (faces == 1).sum() + 1
    me.edges[inner].use_edge_sharp = False
    me.polygons[0].use_smooth = False
    flat = set(me.polygons[0].edge_keys)
    want = [tuple(sorted(e.vertices)) in flat or n == 1 for e, n in zip(me.edges, faces)]
    assert _both(me).tolist() == want, "the edges of a flat face"


def test_hard_edges_of_no_faces():
    me = bpy.data.meshes.new("wire")
    me.from_pydata([(0, 0, 0), (1, 0, 0)], [(0, 1)], [])
    assert _both(me).tolist() == [True]
    assert edge_display.hard_edges(bpy.data.meshes.new("empty")).tolist() == []


def test_steps():
    wire, hard = (1, 1, 1, 1), (0, 0, 1, 1)
    steps = edge_display.steps
    assert steps('SOFT_HARD', wire, hard, None) == [('SOFT', wire, 1.0, True), ('HARD', wire, 1.0, False)]
    assert steps('SOFT_HARD', wire, hard, edge_display.CLEAR)[0][:2] == ('SOFT', edge_display.CLEAR), "Blender's wire wiped first"
    assert steps('HARD', wire, hard, None) == [('HARD', hard, edge_display.HARD_PX, False)]
    assert [s[:2] for s in steps('HARD_COLOR', wire, hard, edge_display.CLEAR)] == [
        ('SOFT', edge_display.CLEAR), ('SOFT', wire), ('HARD', hard)], "Blender's wire wiped first"


def test_saved_with_the_file_and_copied():
    a = _meshes(1)[0]
    a.allset_edge_display = 'HARD'
    assert a.copy().allset_edge_display == 'HARD'
    assert menu_map.spec(f"{POLYGONS}/Hard Edges") == ("op", "allset.poly_edge_display", {"mode": 'HARD'})
