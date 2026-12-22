"""Every reader of the UV selection means the same UVs, like Maya: the commands, the manipulator, the read-outs, the
framing and a move in the UV Editor (a picked edge takes the UVs at its ends on the faces beside it, not those of other
shells at the same vertices)."""

from importlib import import_module

import bmesh
import bpy

import kit
from test_uv_selection_scope import _scene, _select_mesh, _select_uv, _uvs

shells = import_module(kit.MODULE + ".operators.uv_shells")
modify = import_module(kit.MODULE + ".operators.uv_modify")
arrays = import_module(kit.MODULE + ".operators.uv_arrays")
rule = import_module(kit.MODULE + ".operators.uv_selection")
manipulator = import_module(kit.MODULE + ".ui.uv_manipulator")
hud = import_module(kit.MODULE + ".ui.uv_hud")
display = import_module(kit.MODULE + ".ui.uv_display")

CASES = {
    "vertex": (lambda ob: _select_mesh(ob, 'VERT', verts=(5,)), {(0, 5), (1, 5), (4, 5)}),
    "edge": (lambda ob: _select_mesh(ob, 'EDGE', edges=((1, 5),)), {(0, 1), (0, 5), (1, 1), (1, 5)}),
    "face": (lambda ob: _select_mesh(ob, 'FACE', faces=(0,)), {(0, 0), (0, 1), (0, 4), (0, 5)}),
    "UV face": (lambda ob: _select_uv(ob, faces=(0,)), {(0, 0), (0, 1), (0, 4), (0, 5)}),
    "UV edge": (lambda ob: _select_uv(ob, face_edges=((0, 1, 5),)), {(0, 1), (0, 5)}),
}


def _names(loops):
    return {(l.face.index, l.vert.index) for l in loops}


def _box(points):
    us, vs = zip(*points)
    return tuple(round(c, 5) for c in (min(us), min(vs), max(us), max(vs)))


def test_every_reader_means_the_same_uvs():
    for name, (select, want) in CASES.items():
        ob, = _scene()
        select(ob)
        synced = bpy.context.scene.tool_settings.use_uv_select_sync
        bm = bmesh.from_edit_mesh(ob.data)
        uv = bm.loops.layers.uv.active
        shells._index_loops(bm)
        assert _names(shells.selected_loops(bm, uv, synced)) == want, name
        points, _of = modify.all_points(bm, uv)
        assert _names(l for i in modify.selected_ids(bm, uv, synced, points) for l in points[i]) == want, name
        a = arrays.read(ob, bm, uv, bpy.context.view_layer.depsgraph)
        flat = [l for f in bm.faces for l in f.loops]
        mask = rule.loop_mask(a, bm, uv, arrays.shown_faces(a, synced), synced)
        assert _names(flat[i] for i in mask.nonzero()[0]) == want, name
        box = _box([l[uv].uv for l in flat if (l.face.index, l.vert.index) in want])
        assert _box([manipulator.selected_uv_bounds(bpy.context)[i:i + 2] for i in (0, 2)]) == box, name
        assert _box(hud.mesh_statistics(bm, uv, synced)[6]) == box, name
        assert _box(arrays.statistics(a, bm, uv, synced, hud.STACK_EPS)[6]) == box, name


def _moved(ob, move):
    area = next(a for a in bpy.context.screen.areas if a.type in ('VIEW_3D', 'IMAGE_EDITOR'))
    area.ui_type = 'UV'
    region = next(r for r in area.regions if r.type == 'WINDOW')
    before = _uvs([ob])
    with bpy.context.temp_override(area=area, region=region, space_data=area.spaces.active):
        move()
    after = _uvs([ob])
    bm = bmesh.from_edit_mesh(ob.data)
    bm.faces.ensure_lookup_table()
    return {(f, bm.faces[f].loops[i].vert.index) for (_n, f), uvs in before.items() for i in range(len(uvs))
            if uvs[i] != after[(_n, f)][i]}


def _translate():
    with rule.ForTransform(bpy.context):
        bpy.ops.transform.translate('EXEC_DEFAULT', value=(0.3, 0.0, 0.0), snap=False)


def test_a_move_takes_the_same_uvs():
    ts = bpy.context.scene.tool_settings
    for name, (select, want) in CASES.items():
        ob, = _scene()
        select(ob)
        import_module(kit.MODULE + ".operators.uv_components").match_sticky(ts)
        sticky = ts.uv_sticky_select_mode
        assert _moved(ob, _translate) == want, name
        assert ts.uv_sticky_select_mode == sticky, "the setting is back"


def test_rotate_takes_the_same_uvs():
    ob, = _scene()
    select, want = CASES["edge"]
    select(ob)
    assert _moved(ob, bpy.ops.allset.uv_rotate) == want


def test_uvs_shared_inside_a_shell_move_together():
    ob, = _scene()
    bm = bmesh.from_edit_mesh(ob.data)
    uv = bm.loops.layers.uv.active
    bm.faces.ensure_lookup_table()
    at = {(l.face.index, l.vert.index): l for f in bm.faces for l in f.loops}
    at[(4, 5)][uv].uv = at[(1, 5)][uv].uv          # face 4 joins face 1 at this UV
    bmesh.update_edit_mesh(ob.data)
    select, want = CASES["edge"]
    select(ob)
    assert _moved(ob, _translate) == want | {(4, 5)}


def test_a_pick_of_another_edge_is_seen_at_once():
    ob, = _scene()
    _select_mesh(ob, 'EDGE', edges=((1, 5),))
    bm = bmesh.from_edit_mesh(ob.data)
    a = arrays.read(ob, bm, bm.loops.layers.uv.active, bpy.context.view_layer.depsgraph)
    first = a.mesh_sel(bm, 'EDGE', 1).copy()
    _select_mesh(ob, 'EDGE', edges=((2, 6),))
    assert (a.mesh_sel(bm, 'EDGE', 1) == first).all(), "the same redraw: kept"
    assert (a.mesh_sel(bm, 'EDGE', 2) != first).any(), "the selection changed: read again"
