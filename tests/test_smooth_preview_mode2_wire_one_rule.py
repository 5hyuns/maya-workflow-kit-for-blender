"""Smooth Mesh Preview 2 draws, like Maya, the cage (the base mesh's edges as straight lines around the smooth surface)
and the same edges as curves on the smooth surface, never the edges the smoothing adds: a cube 12 + 12, a 10 x 6
sphere 110 + 110. Selected: both in the selection wire; unselected: the cage alone (``selection_wire.cage_objects``);
the object's own Wireframe display stays off. Every way into 2 (the 2 key, numpad 2, 2 in component mode, the
Attribute Editor's 2 button) gives the same modifier settings (``display.set_smooth_preview``), the same curves
(``display.cage_edge_count``) and the same cage (``display.preview_cage``), all read through
``selection_wire_edges.wire_of``."""

import json
from importlib import import_module

import bpy
import numpy as np

import kit

display = import_module(kit.MODULE + ".operators.display")
wire_edges = import_module(kit.MODULE + ".ui.selection_wire_edges")
selection_wire = import_module(kit.MODULE + ".ui.selection_wire")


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


ENTRIES_2 = {
    "2 key": _key("Object Mode", 'TWO'),
    "numpad 2": _key("Object Mode", 'NUMPAD_2'),
    "2 key in component mode": _key("Mesh", 'TWO', edit=True),
    "Attribute Editor 2": _ae(2),
}


def _settings(ob):
    sub = display.preview_modifier(ob, create=False)
    return (sub.show_viewport, sub.show_on_cage, sub.show_render, ob.show_wire) if sub else None


def _wire(ob):
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    return wire_edges.wire_of(ob, dg) + (ob.evaluated_get(dg).data,)


def _chains(ed, base_verts, base_edges, level):
    """Each base edge is 2^level curve edges in a row, from one base corner to another."""
    n = 2 ** level
    assert len(ed) == base_edges * n, (len(ed), base_edges, n)
    for group in np.asarray(ed).reshape(base_edges, n, 2):
        verts, counts = np.unique(group, return_counts=True)
        ends = verts[counts == 1]
        assert len(ends) == 2 and (ends < base_verts).all(), group.tolist()


def _check_wire(ob, base_verts, base_edges):
    """The curves on the smooth surface, then the straight cage = the base mesh's own points and edges."""
    co, ed, n_cage, me = _wire(ob)
    level = display.preview_modifier(ob, create=False).levels
    assert n_cage == base_edges, (n_cage, base_edges)
    curves, cage = ed[:len(ed) - n_cage], ed[len(ed) - n_cage:]
    assert len(me.edges) > len(curves), "the smoothed mesh has more edges than its curves"
    _chains(curves, base_verts, base_edges, level)
    n_surface = len(me.vertices)
    assert (cage >= n_surface).all(), "the cage has points of its own"
    base = np.array([v.co[:] for v in ob.data.vertices], np.float32)
    assert np.allclose(co[n_surface:], base), "the cage points are the base mesh's points"
    want = {tuple(sorted(e.vertices)) for e in ob.data.edges}
    assert {tuple(sorted(e)) for e in (cage - n_surface).tolist()} == want, "the cage edges are the base edges"
    return len(ed)


def test_every_entry_to_2_draws_the_cage_and_the_base_curves():
    for make, base_edges in ((_cube, 12), (_sphere, 110)):
        seen, counts = {}, {}
        for name, entry in ENTRIES_2.items():
            ob = make()
            base_verts = len(ob.data.vertices)
            assert len(ob.data.edges) == base_edges
            entry(ob)
            seen[name] = _settings(ob)
            counts[name] = _check_wire(ob, base_verts, base_edges)
            assert display.preview_mode(ob) == 2 and display.preview_cage(ob)
        assert set(seen.values()) == {(True, False, False, False)}, seen
        assert set(counts.values()) == {base_edges * 4 + base_edges}, counts


def test_unselected_keeps_the_cage_only():
    ob = _cube()

    def press(key):
        _pick(ob)
        _key("Object Mode", key)(ob)
        ob.select_set(False)
        bpy.context.view_layer.update()
        return selection_wire.cage_objects(bpy.context)
    assert press('TWO') == [ob]
    assert selection_wire.cage_objects(bpy.context, {ob.session_uid}) == [], "already drawn whole: no second cage"
    assert press('THREE') == [], "3 has no cage"
    assert press('TWO') == [ob]
    ob.hide_set(True)
    assert selection_wire.cage_objects(bpy.context) == [], "hidden"
    ob.hide_set(False)
    assert press('ONE') == []
    co, ed, n_cage, me = _wire(ob)
    assert n_cage == 0 and len(ed) == len(me.edges) == 12


def test_two_after_three_and_back():
    ob = _sphere()
    _key("Object Mode", 'THREE')(ob)
    _key("Object Mode", 'TWO')(ob)
    _check_wire(ob, 60, 110)
    _key("Object Mode", 'THREE')(ob)
    co, ed, n_cage, me = _wire(ob)
    assert n_cage == 0
    _chains(ed, 60, 110, 2)


def test_division_level_follows():
    ob = _sphere()
    _key("Object Mode", 'TWO')(ob)
    for lvl in (1, 3):
        display.set_smoothing_level(ob, lvl)
        _check_wire(ob, 60, 110)


def test_no_cage_where_the_base_is_not_the_mesh():
    """A modifier before the preview that is shown, or shape keys, make a base the object's own mesh isn't: no cage
    then (the curves stay)."""
    ob = _cube()
    ob.modifiers.new("bend1", 'SIMPLE_DEFORM')
    _key("Object Mode", 'TWO')(ob)
    assert not display.preview_cage(ob)
    co, ed, n_cage, me = _wire(ob)
    assert n_cage == 0
    _chains(ed, 8, 12, 2)
    ob.modifiers["bend1"].show_viewport = False
    assert display.preview_cage(ob)
    ob.shape_key_add(name="Basis")
    ob.shape_key_add(name="Key 1")
    assert not display.preview_cage(ob)
    _clean()


def test_an_old_wireframe_flag_goes():
    """An older version turned the object's Wireframe display on for 2: pressing 2 again turns it off."""
    ob = _cube()
    ob.show_wire = True
    ob[display._WIRE_FLAG] = True
    _key("Object Mode", 'TWO')(ob)
    assert not ob.show_wire and display._WIRE_FLAG not in ob
    ob.show_wire = True                         # the user's own Wireframe display stays
    _key("Object Mode", 'TWO')(ob)
    assert ob.show_wire
    _clean()
