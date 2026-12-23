"""Smooth Mesh Preview 3 draws only the base mesh's edges, laid on the smooth surface (Maya: a smoothed cube shows its
12 edges as curves, a 10 x 6 sphere its 110; never the edges the smoothing adds), on a selected object, in wireframe
shading and with Wireframe on Shaded alike. Every way into 3 (the 3 key, numpad 3, 3 in component mode, the Attribute
Editor's 3 Smooth button) gives the same modifier settings (``display.set_smooth_preview``) and the same wire
(``display.cage_edge_count`` through ``selection_wire_edges.edges_of``); 1 and 2 keep the whole wire."""

import json
from importlib import import_module

import bpy

import kit

display = import_module(kit.MODULE + ".operators.display")
wire_edges = import_module(kit.MODULE + ".ui.selection_wire_edges")


def _clean():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.context.scene.render.use_simplify = False


def _pick(ob):
    for o in bpy.context.view_layer.objects:
        o.select_set(o is ob)
    bpy.context.view_layer.objects.active = ob
    bpy.context.view_layer.update()


def _cube():
    _clean()
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.active_object
    _pick(ob)
    return ob


def _sphere():
    _clean()
    bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=6)
    ob = bpy.context.active_object
    _pick(ob)
    return ob


def _kmi(km_name, key):
    km = kit.maya_kc().keymaps[km_name]
    for k in km.keymap_items:
        if k.active and k.type == key and k.value == 'PRESS' and not (k.shift or k.ctrl or k.alt or k.oskey):
            return k
    raise AssertionError(f"no {km_name} key {key}")


def _key(km_name, key, edit=False):
    def run(ob):
        if edit:
            bpy.ops.object.mode_set(mode='EDIT')
        k = _kmi(km_name, key)
        assert k.idname == "allset.smooth_preview", k.idname
        assert bpy.ops.allset.smooth_preview(level=k.properties.level) == {'FINISHED'}
        if edit:
            bpy.ops.object.mode_set(mode='OBJECT')
    return run


def _ae(level):
    def run(ob):
        wm = bpy.context.window_manager
        wm.allset_ae_auto_load = False
        wm.allset_ae_node = ob.name
        assert bpy.ops.allset.ae_on_node(op="allset.smooth_preview", args=json.dumps({"level": level})) == {'FINISHED'}
    return run


ENTRIES_3 = {
    "3 key": _key("Object Mode", 'THREE'),
    "numpad 3": _key("Object Mode", 'NUMPAD_3'),
    "3 key in component mode": _key("Mesh", 'THREE', edit=True),
    "Attribute Editor 3 Smooth": _ae(3),
}


def _settings(ob):
    sub = display.preview_modifier(ob, create=False)
    return (sub.show_viewport, sub.show_on_cage, sub.show_only_control_edges, sub.show_render) if sub else None


def _wire(ob):
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    co, ed = wire_edges.edges_of(ob, dg)
    return co, ed, ob.evaluated_get(dg).data


def _chains(ed, base_verts, base_edges, level):
    """Each base edge is 2^level wire edges in a row, from one base corner to another."""
    import numpy as np
    n = 2 ** level
    assert len(ed) == base_edges * n, (len(ed), base_edges, n)
    for group in np.asarray(ed).reshape(base_edges, n, 2):
        verts, counts = np.unique(group, return_counts=True)
        ends = verts[counts == 1]
        assert len(ends) == 2 and (ends < base_verts).all(), group.tolist()


def test_every_entry_to_3_draws_the_base_edges():
    for make, base_edges in ((_cube, 12), (_sphere, 110)):
        seen = {}
        for name, entry in ENTRIES_3.items():
            ob = make()
            base_verts = len(ob.data.vertices)
            assert len(ob.data.edges) == base_edges
            entry(ob)
            seen[name] = _settings(ob)
            co, ed, me = _wire(ob)
            assert len(me.edges) > len(ed), "the smoothed mesh has more edges than its wire"
            _chains(ed, base_verts, base_edges, display.preview_modifier(ob, create=False).levels)
        assert set(seen.values()) == {(True, True, True, False)}, seen


def test_one_and_two_keep_the_whole_wire():
    for level, key in ((2, 'TWO'), (1, 'ONE')):
        ob = _cube()
        _key("Object Mode", 'THREE')(ob)
        _key("Object Mode", key)(ob)
        co, ed, me = _wire(ob)
        assert len(ed) == len(me.edges), (level, len(ed), len(me.edges))
        assert display.cage_edge_count(ob, me) is None


def test_division_level_follows():
    ob = _sphere()
    _key("Object Mode", 'THREE')(ob)
    for lvl in (1, 3, 0):
        display.set_smoothing_level(ob, lvl)
        co, ed, me = _wire(ob)
        if lvl:
            _chains(ed, 60, 110, lvl)
        else:
            assert len(ed) == 110 == len(me.edges)


def test_simplify_caps_the_level():
    ob = _cube()
    _key("Object Mode", 'THREE')(ob)
    r = bpy.context.scene.render
    r.use_simplify, r.simplify_subdivision = True, 1
    try:
        co, ed, me = _wire(ob)
        _chains(ed, 8, 12, 1)
    finally:
        r.use_simplify = False


def test_topology_before_the_preview_and_a_modifier_after_it():
    ob = _cube()
    ob.modifiers.new("mirror1", 'MIRROR').use_axis = (True, False, False)
    for v in ob.data.vertices:
        v.co.x += 2.0
    _key("Object Mode", 'THREE')(ob)
    co, ed, me = _wire(ob)
    _chains(ed, 16, 24, 2)                     # the mirrored base: 16 points, 24 edges
    after = ob.modifiers.new("bevel1", 'BEVEL')
    co, ed, me = _wire(ob)
    assert len(ed) == len(me.edges), "a modifier after the preview: the whole wire"
    after.show_viewport = False
    co, ed, me = _wire(ob)
    _chains(ed, 16, 24, 2)
    _clean()
