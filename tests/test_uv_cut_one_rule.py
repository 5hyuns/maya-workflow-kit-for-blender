"""One cut and one join for every UV command that cuts or joins: a cut splits the UVs at the cut, also inside a shell and
also in two goes, and every join closes the cut and takes its seam away. The other UV commands with several entries do
the same by each of them: Unfold + Layout, Snap Together, Flip and Normalize."""

from importlib import import_module

import bmesh
import bpy

import kit

brush = import_module(kit.MODULE + ".operators.uv_brush")
cut_sew = import_module(kit.MODULE + ".operators.cut_sew")
flip = import_module(kit.MODULE + ".operators.uv_flip")
hotkey_kit = import_module(kit.MODULE + ".keymap.hotkey_kit")
ow = import_module(kit.MODULE + ".operators.option_windows")
shells = import_module(kit.MODULE + ".operators.uv_shells")
uvt = import_module(kit.MODULE + ".operators.uv_tools")

N = 10      # quads a side: the grid's UVs run from 0 to 1, (N + 1) ** 2 of them


def _grids(count=1, mode='EDGE', synced=True):
    if bpy.context.active_object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    obs = []
    for i in range(count):
        bpy.ops.mesh.primitive_grid_add(x_subdivisions=N, y_subdivisions=N, size=2, location=(3 * i, 0, 0))
        obs.append(bpy.context.active_object)
    for ob in obs:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]
    ts = bpy.context.scene.tool_settings
    ts.use_uv_select_sync = synced
    ts.mesh_select_mode = (mode == 'VERT', mode == 'EDGE', mode == 'FACE')
    bpy.ops.object.mode_set(mode='EDIT')
    for ob in obs:
        _pick(ob, ())
    return obs


def _bm(ob):
    bm = bmesh.from_edit_mesh(ob.data)
    for seq in (bm.verts, bm.edges, bm.faces):
        seq.ensure_lookup_table()
    return bm, bm.loops.layers.uv.active


def _pick(ob, elements):
    bm, _uv = _bm(ob)
    for el in (*bm.verts, *bm.edges, *bm.faces):
        el.select = False
    for el in elements:
        el.select_set(True)
    bmesh.update_edit_mesh(ob.data)


def _line(ob, y0=-1.0, y1=1.0, x=0.0):
    """The edges on the mesh line ``x`` from ``y0`` to ``y1``."""
    return [e for e in _bm(ob)[0].edges
            if all(abs(v.co.x - x) < 1e-5 and y0 - 1e-5 <= v.co.y <= y1 + 1e-5 for v in e.verts)]


def _state(ob):
    """(UVs, shells, seams)"""
    bm, uv = _bm(ob)
    shells._index_loops(bm)
    points = shells.uv_points(bm, uv, [l for f in bm.faces for l in f.loops])
    return len(points), len(uvt.islands(bm, uv)), sum(e.seam for e in bm.edges)


def _uvs(ob):
    bm, uv = _bm(ob)
    return [tuple(l[uv].uv) for f in bm.faces for l in f.loops]


def _far(a, b):
    return max(max(abs(p[0] - q[0]), abs(p[1] - q[1])) for p, q in zip(a, b))


def _with_pick(op, **props):
    def go(ob, edges):
        _pick(ob, edges)
        assert op(**props) == {'FINISHED'}
    return go


def _tool(action):
    def go(ob, edges):
        bm, uv = _bm(ob)
        cut_sew.apply(bm, uv, edges, action)
        bmesh.update_edit_mesh(ob.data)
    return go


def _cut_brush(ratio):
    def go(ob, edges):
        bm, uv = _bm(ob)
        brush.open_cut(bm, uv, edges, ratio)
        bmesh.update_edit_mesh(ob.data)
    return go


def _sew_brush(ob, edges):
    mesh = brush.MeshUVs(ob, True)
    bm, uv = _bm(ob)
    picked = set()
    for e in edges:
        l = e.link_loops[0]
        brush.collect_sew_edges(mesh, tuple((l[uv].uv + l.link_loop_next[uv].uv) / 2), 0.02, picked)
    brush.finish_edges("SEW", mesh, picked)
    bmesh.update_edit_mesh(ob.data)


CUTS = {"Cut": _with_pick(bpy.ops.allset.uv_cut), "x": _with_pick(bpy.ops.allset.uv_cut, mesh_select=True),
        "Split": _with_pick(bpy.ops.allset.uv_split), "3D tool": _tool("CUT"), "Cut brush": _cut_brush(0.1),
        "Cut brush, closed": _cut_brush(0.0)}
JOINS = {"Sew": _with_pick(bpy.ops.allset.uv_sew), "s": _with_pick(bpy.ops.allset.uv_sew, mesh_select=True),
         "Move and Sew": _with_pick(bpy.ops.allset.uv_move_sew),
         "Stitch Together": _with_pick(bpy.ops.allset.uv_stitch_together), "3D tool": _tool("SEW"),
         "Sew brush": _sew_brush, "Merge": _with_pick(bpy.ops.allset.uv_merge)}
WHOLE = (N + 1) ** 2


def test_every_cut_splits_the_uvs_inside_a_shell():
    for name, cut in CUTS.items():
        ob, = _grids()
        edges = _line(ob, -0.4, 0.4)
        assert len(edges) == 4
        cut(ob, edges)
        # its three inner vertices have two UVs now, its ends one
        assert _state(ob) == (WHOLE + 3, 1, 4), (name, _state(ob))


def test_a_cut_in_two_goes_is_the_same_cut():
    for name, cut in CUTS.items():
        for first, second in (((-1.0, 0.0), (0.0, 1.0)), ((-0.4, 0.4), (-1.0, 1.0))):
            ob, = _grids()
            cut(ob, _line(ob, *first))
            assert _state(ob)[1] == 1, name
            cut(ob, _line(ob, *second))
            assert _state(ob) == (WHOLE + N + 1, 2, N), (name, first, _state(ob))


def test_a_cut_completes_a_seam_whose_uvs_were_never_split():
    ob, = _grids()
    for e in _line(ob, -1.0, 0.0):
        e.seam = True
    CUTS["Cut"](ob, _line(ob, 0.0, 1.0))
    assert _state(ob) == (WHOLE + N + 1, 2, N), _state(ob)


def test_the_smaller_side_moves():
    ob, = _grids()
    before = _uvs(ob)
    CUTS["Cut"](ob, _line(ob, x=-0.6))
    bm, _uv = _bm(ob)
    corners = [f for f in bm.faces for _l in f.loops]
    moved = {round(f.calc_center_median().x, 1) for f, p, q in zip(corners, before, _uvs(ob))
             if max(abs(p[0] - q[0]), abs(p[1] - q[1])) > 1e-6}
    assert moved == {-0.7}, moved
    assert _far(before, _uvs(ob)) < 3e-4, "in place"


def test_every_join_closes_a_cut_and_clears_its_seam():
    for name, join in JOINS.items():
        for ends in ((-0.4, 0.4), (-1.0, 1.0)):
            ob, = _grids()
            CUTS["Cut"](ob, _line(ob, *ends))
            assert _state(ob)[0] > WHOLE
            join(ob, _line(ob, *ends))
            assert _state(ob) == (WHOLE, 1, 0), (name, ends, _state(ob))


def test_sews_clear_a_seam_whose_uvs_were_never_split():
    for name, join in JOINS.items():
        if name == "Merge":
            continue            # nothing to merge there: the seam stays
        ob, = _grids()
        for e in _line(ob, -0.4, 0.4):
            e.seam = True
        bmesh.update_edit_mesh(ob.data)
        join(ob, _line(ob, -0.4, 0.4))
        assert _state(ob) == (WHOLE, 1, 0), (name, _state(ob))


def test_sewing_one_edge_leaves_the_others_cut():
    for name, join in JOINS.items():
        ob, = _grids()
        CUTS["Cut"](ob, _line(ob))
        join(ob, _line(ob, 0.0, 0.2))
        assert _state(ob) == (WHOLE + N + 1 - 2, 1, N - 1), (name, _state(ob))


def test_unfold_keeps_a_cut_inside_a_shell():
    """On a flat shell the two sides of the cut unfold onto each other: it stays a cut, and the shell stays put."""
    ob, = _grids()
    before = _uvs(ob)
    CUTS["Cut"](ob, _line(ob, -0.4, 0.4, x=0.6))
    cut = _state(ob)
    _pick(ob, ())
    assert bpy.ops.allset.uv_unfold() == {'FINISHED'}
    assert _state(ob) == cut, (_state(ob), cut)
    assert _far(before, _uvs(ob)) < 1e-3, _far(before, _uvs(ob))
    CUTS["Cut"](ob, _line(ob, x=0.6))
    assert _state(ob)[1:] == (2, N), "the rest of the cut still parts the shell"


def test_flip_on_the_mirror_line_keeps_its_cut():
    ob, = _grids(mode='FACE')
    bm, uv = _bm(ob)
    left = [f for f in bm.faces if f.calc_center_median().x < 0]
    for f in bm.faces:              # the mirror line of Global is U 0: put the border there
        for l in f.loops:
            l[uv].uv = (l[uv].uv.x - 0.5, l[uv].uv.y)
    _pick(ob, left)
    assert bpy.ops.allset.uv_flip(coordinate='GLOBAL') == {'FINISHED'}
    assert _state(ob)[1:] == (2, N), _state(ob)


# --- Unfold + Layout, Snap Together, saved options ------------------------------------------------------

def _squashed(count, synced):
    obs = _grids(count, 'FACE', synced)
    for ob in obs:
        bm, uv = _bm(ob)
        for f in bm.faces:
            for l in f.loops:
                p = l[uv].uv
                l[uv].uv = (0.2 + 0.3 * p.x * p.x, 0.1 + 0.5 * p.y)
        bmesh.update_edit_mesh(ob.data)
    return obs


def test_unfold_layout_is_unfold_then_layout():
    def parts(ob):
        return [f for f in _bm(ob)[0].faces if f.calc_center_median().x < -0.3]

    for picks in ((parts, None), (parts, parts), (lambda ob: _bm(ob)[0].faces, None), (None, None)):
        got = []
        for synced, run in ((True, lambda: (bpy.ops.allset.uv_unfold(), bpy.ops.allset.uv_layout())),
                            (True, lambda: (bpy.ops.allset.uv_unfold_layout(),)),
                            (False, lambda: (bpy.ops.allset.uv_unfold_layout(),))):
            obs = _squashed(2, synced)
            before = [_uvs(ob) for ob in obs]
            for ob, pick in zip(obs, picks):
                if pick is not None:
                    _pick(ob, pick(ob))
            assert all(r == {'FINISHED'} for r in run())
            assert bpy.context.scene.tool_settings.use_uv_select_sync == synced
            got.append([_uvs(ob) for ob in obs])
            if picks[0] is not None and picks[1] is None:
                assert _far(before[1], got[-1][1]) < 1e-6, "the mesh with nothing selected stays"
        for other in got[1:]:
            assert max(_far(a, b) for a, b in zip(got[0], other)) < 1e-5, picks


def test_snap_together_with_one_uv_on_each_of_two_meshes():
    for method, moves in (('0', 0), ('1', 1)):
        obs = _grids(2, 'VERT')
        for ob, at in zip(obs, ((0.0, 0.0), (0.6, -0.2))):
            _pick(ob, [v for v in _bm(ob)[0].verts if abs(v.co.x - at[0]) + abs(v.co.y - at[1]) < 1e-5])
        before = [_uvs(ob) for ob in obs]
        assert bpy.ops.allset.uv_snap_together(method=method) == {'FINISHED'}
        after = [_uvs(ob) for ob in obs]
        assert _far(before[1 - moves], after[1 - moves]) < 1e-9, "the other shell stays"
        ends = []
        for ob in obs:
            bm, uv = _bm(ob)
            shells._index_loops(bm)
            (point,) = shells.selected_points(bm, uv, True)
            ends.append(point[0][uv].uv.copy())
        assert (ends[0] - ends[1]).length < 1e-6, ends
        d = [(q[0] - p[0], q[1] - p[1]) for p, q in zip(before[moves], after[moves])]
        assert _far(d, [d[0]] * len(d)) < 1e-6 and abs(d[0][0]) > 0.1, "the whole shell moves"


def test_flip_and_normalize_use_the_saved_options_by_every_entry():
    def block():
        ob, = _grids(mode='FACE')
        bm, uv = _bm(ob)
        for f in bm.faces:
            for l in f.loops:
                l[uv].uv = (1.2 + 0.5 * l[uv].uv.x, 0.1 + 0.25 * l[uv].uv.y)
        _pick(ob, [f for f in bm.faces if f.calc_center_median().x < 0])
        return ob

    cases = (
        ("uv_normalize", {"along": "U", "each": "Collectively", "keep_aspect": True, "closest_tile": False},
         "UV Editor/Modify/Normalize", "UVToolkitNormalizeU",
         lambda: bpy.ops.allset.uv_normalize(along='U', use_options=True)),
        ("uv_flip", {"direction": "Horizontal", "coordinate": "Global", "cut": False},
         "UV Editor/Modify/Flip", "UVToolkitFlipU",
         lambda: bpy.ops.allset.uv_flip(direction='HORIZONTAL', use_options=True)))
    for key, values, item, command, button in cases:
        ow.store(key, values)
        try:
            got = []
            for run in (lambda: bpy.ops.allset.menu_item(item=item), button,
                        lambda: bpy.ops.allset.hotkey_command(item=command)):
                ob = block()
                before = _uvs(ob)
                assert run() == {'FINISHED'}, key
                got.append(_uvs(ob))
                assert _far(before, got[-1]) > 0.1, key
            assert _far(got[0], got[1]) < 1e-6 and _far(got[0], got[2]) < 1e-6, key
        finally:
            ow.store(key, None)


def test_the_toolkit_keys_and_buttons_ask_for_the_saved_options():
    for command in ("UVToolkitFlipU", "UVToolkitFlipV", "UVToolkitNormalizeU", "UVToolkitNormalizeV"):
        assert hotkey_kit.BY_COMMAND[command][4]["use_options"] is True, command
