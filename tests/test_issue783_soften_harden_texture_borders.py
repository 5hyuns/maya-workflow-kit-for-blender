"""#783: Soften/Harden Edges ❒ has Maya's Method: Angle / Texture Borders. Texture Borders on a whole mesh softens every
edge and hardens the UV border edges; on picked edges it hardens only the UV border edges among them."""

from importlib import import_module

import bmesh
import bpy

import kit

she = import_module(kit.MODULE + ".operators.soften_harden_edges")


def _strip(name="strip"):
    """Three quads in a row; the UVs are cut along the inner edge at x = 1 (face 0 and face 1 meet there apart)."""
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    me = bpy.data.meshes.new(name)
    verts = [(x, y, 0.0) for y in (0, 1) for x in range(4)]
    faces = [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6)]
    me.from_pydata(verts, [], faces)
    bm = bmesh.new()
    bm.from_mesh(me)
    uv = bm.loops.layers.uv.new("map1")
    for f in bm.faces:
        shift = 0.1 if f.index >= 1 else 0.0       # faces 1 and 2 moved: the x = 1 edge is a UV border
        for loop in f.loops:
            co = loop.vert.co
            loop[uv].uv = (co.x / 3 + shift, co.y)
    for e in bm.edges:
        e.smooth = False                              # start hard everywhere
    for f in bm.faces:
        f.smooth = False
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    return ob


def _edge(me, a, b):
    return next(e for e in me.edges if set(e.vertices) == {a, b})


def _hard(me, a, b):
    """Blender: an edge is hard when it is sharp (use_edge_sharp)."""
    return _edge(me, a, b).use_edge_sharp


def test_whole_mesh_softens_all_and_hardens_uv_borders():
    ob = _strip()
    res = bpy.ops.allset.soften_harden(method='TEXTURE_BORDERS')
    assert res == {'FINISHED'}, res
    me = ob.data
    assert _hard(me, 1, 5), "the cut inner edge is a UV border: hard"
    assert not _hard(me, 2, 6), "the uncut inner edge turns soft"
    assert _hard(me, 0, 1) and _hard(me, 3, 7), "open edges are UV borders: hard"
    assert all(p.use_smooth for p in me.polygons)


def test_picked_edges_harden_only_their_uv_borders():
    ob = _strip()
    me = ob.data
    for i in (_edge(me, 1, 5).index, _edge(me, 2, 6).index):
        me.edges[i].use_edge_sharp = False            # both inner edges soft
    bpy.ops.object.mode_set(mode='EDIT')
    bm = bmesh.from_edit_mesh(me)
    for e in bm.edges:
        e.select = {v.index for v in e.verts} in ({1, 5}, {2, 6})
    bmesh.update_edit_mesh(me)
    res = bpy.ops.allset.soften_harden(method='TEXTURE_BORDERS')
    assert res == {'FINISHED'}, res
    bpy.ops.object.mode_set(mode='OBJECT')
    assert _hard(me, 1, 5), "the picked UV border edge turns hard"
    assert not _hard(me, 2, 6), "a picked edge off the UV borders keeps its state"
    assert _hard(me, 0, 1), "edges that were not picked keep their state"


def test_harden_and_soften_edge_items_stay_angle():
    """Harden Edge / Soften Edge are angle 0 / 180 whatever Method the option box used last."""
    menu_map = import_module(kit.MODULE + ".ui.menu_map")
    table = menu_map.MENU_MAP if hasattr(menu_map, "MENU_MAP") else None
    if table is None:
        table = next(v for v in vars(menu_map).values()
                     if isinstance(v, dict) and "Mesh Display/Harden Edge" in v)
    for path, angle in (("Mesh Display/Harden Edge", 0.0), ("Mesh Display/Soften Edge", 180.0)):
        op, props = table[path]
        assert op == "allset.soften_harden" and props == {"angle": angle, "method": 'ANGLE'}, (path, op, props)
    ob = _strip()
    bpy.ops.allset.soften_harden(method='TEXTURE_BORDERS')
    bpy.ops.allset.soften_harden(angle=180.0, method='ANGLE')
    assert not any(e.use_edge_sharp for e in ob.data.edges if len(
        [p for p in ob.data.polygons if set(e.vertices) <= set(p.vertices)]) == 2)
