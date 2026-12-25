"""UV Editor commands give Maya's result by every entry: Select > All / Clear / Inverse (components and objects), Grow /
Shrink on UVs (a UV does not reach across a cut), Convert Selection (to what the selection touches), Copy / Paste
(corner by corner), the 3D Cut and Sew tool's sew (half-way, the shells stay) and Unfold (each shell keeps its own
UV area)."""

import math
from importlib import import_module

import bmesh
import bpy

import kit

compat = import_module(kit.MODULE + ".compat")
cut_sew = import_module(kit.MODULE + ".operators.cut_sew")
uvt = import_module(kit.MODULE + ".operators.uv_tools")

UV = "UV Editor/Select/"
SHIFT = 0.2         # the right shell (x > 0) sits this far right of the left one


# --- scene: a 4 x 4 grid from -2 to 2, cut down x = 0 ------------------------------------------------------------

def _clear():
    if bpy.context.active_object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)


def _grid(name="pA", loc=(0.0, 0.0)):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    vs = {(i, j): bm.verts.new((i + loc[0], j + loc[1], 0.0)) for i in range(-2, 3) for j in range(-2, 3)}
    for i in range(-2, 2):
        for j in range(-2, 2):
            bm.faces.new((vs[i, j], vs[i + 1, j], vs[i + 1, j + 1], vs[i, j + 1]))
    uv = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        right = f.calc_center_median().x - loc[0] > 0
        for lp in f.loops:
            x, y = lp.vert.co.x - loc[0], lp.vert.co.y - loc[1]
            lp[uv].uv = ((x + 2) / 4 + (SHIFT if right else 0.0), (y + 2) / 4)
    for e in bm.edges:
        if all(abs(v.co.x - loc[0]) < 1e-6 for v in e.verts):
            e.seam = True
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    return ob


def _uv_area():
    win = bpy.context.window_manager.windows[0]
    area = next(a for a in win.screen.areas if a.type in ('VIEW_3D', 'IMAGE_EDITOR'))
    area.ui_type = 'UV'
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return bpy.context.temp_override(window=win, area=area, region=region, space_data=area.spaces.active)


def _edit(ob, mode):
    """``ob`` in component mode with nothing selected; mode UV / VERT / EDGE / FACE (UVs = UV Sync off)."""
    for o in bpy.data.objects:
        o.select_set(o is ob)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='EDIT')
    ts = bpy.context.scene.tool_settings
    ts.use_uv_select_sync = mode != 'UV'
    if mode == 'UV':
        ts.mesh_select_mode = (True, False, False)
        ts.uv_select_mode = 'VERTEX'
    else:
        ts.mesh_select_mode = (mode == 'VERT', mode == 'EDGE', mode == 'FACE')
    bm = _bm(ob)
    for f in bm.faces:
        for lp in f.loops:
            compat.set_uv_vert_selected(lp, None, False)
            compat.set_uv_edge_selected(lp, None, False)
    for el in (*bm.verts, *bm.edges, *bm.faces):
        el.select = mode == 'UV'        # sync off: the UV Editor shows the faces selected in the mesh
    bmesh.update_edit_mesh(ob.data)
    return bm


def _bm(ob):
    bm = bmesh.from_edit_mesh(ob.data)
    for seq in (bm.verts, bm.edges, bm.faces):
        seq.ensure_lookup_table()
    return bm


def _r(v):
    return round(v + 0.0, 2)


def _uv_key(lp, uv):
    return _r(lp[uv].uv.x), _r(lp[uv].uv.y)


def _pick_uvs(ob, points):
    bm = _bm(ob)
    uv = bm.loops.layers.uv.active
    for f in bm.faces:
        for lp in f.loops:
            compat.set_uv_vert_selected(lp, uv, _uv_key(lp, uv) in points)
    for f in bm.faces:
        for lp in f.loops:
            compat.set_uv_edge_selected(lp, uv, _uv_key(lp, uv) in points and _uv_key(lp.link_loop_next, uv) in points)
    bmesh.update_edit_mesh(ob.data)


def _face_uvs(ob, centres):
    bm = _bm(ob)
    uv = bm.loops.layers.uv.active
    return {_uv_key(lp, uv) for f in bm.faces if _fc(f) in centres for lp in f.loops}


def _fc(f):
    c = f.calc_center_median()
    return _r(c.x), _r(c.y)


def _picked_uvs(ob):
    bm = _bm(ob)
    uv = bm.loops.layers.uv.active
    return {_uv_key(lp, uv) for f in bm.faces if f.select and not f.hide for lp in f.loops
            if compat.uv_vert_selected(lp, uv)}


def _pick_mesh(ob, kind, items):
    bm = _bm(ob)
    for el in (*bm.verts, *bm.edges, *bm.faces):
        el.select = False
    for el in _mesh(bm, kind):
        if _id(kind, el) in items:
            el.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data)


def _mesh(bm, kind):
    return {'VERT': bm.verts, 'EDGE': bm.edges, 'FACE': bm.faces}[kind]


def _id(kind, el):
    if kind == 'VERT':
        return _r(el.co.x), _r(el.co.y)
    if kind == 'EDGE':
        return tuple(sorted((_r(v.co.x), _r(v.co.y)) for v in el.verts))
    return _fc(el)


def _picked_mesh(ob, kind):
    return {_id(kind, el) for el in _mesh(_bm(ob), kind) if el.select}


def _block(xs, ys):
    return {(x, y) for x in xs for y in ys}


def _edges_of(faces):
    out = set()
    for x, y in faces:
        a, b, c, d = (x - .5, y - .5), (x + .5, y - .5), (x + .5, y + .5), (x - .5, y + .5)
        out |= {tuple(sorted(((_r(p[0]), _r(p[1])), (_r(q[0]), _r(q[1]))))) for p, q in ((a, b), (b, c), (c, d), (d, a))}
    return out


# --- entries ------------------------------------------------------------------------------------------------------

def _menu(name):
    def run():
        with _uv_area():
            return bpy.ops.allset.menu_item(item=UV + name)
    return run


def _key(key):
    """The UV Editor's > / < key (Shift+. / Shift+,): its add-on key item's operator."""
    def run():
        km = kit.maya_kc().keymaps["UV Editor"]
        k = next(k for k in km.keymap_items if k.active and k.type == key and k.shift and not k.ctrl and not k.alt)
        group, name = k.idname.split(".")
        with _uv_area():
            return getattr(getattr(bpy.ops, group), name)('EXEC_DEFAULT')
    return run


def _main_menu(name):
    def run():
        with _uv_area():
            return bpy.ops.allset.menu_item(item="Select/" + name)
    return run


GROW = {"UV Editor menu": _menu("Grow"), "> key": _key('PERIOD'), "Select menu": _main_menu("Grow")}
SHRINK = {"UV Editor menu": _menu("Shrink"), "< key": _key('COMMA'),
          "Select menu": _main_menu("Shrink")}

L = (0.0, 0.25, 0.5)            # the left shell's UV columns
R = (0.7, 0.95, 1.2)            # the right shell's
ROWS = (0.0, 0.25, 0.5, 0.75, 1.0)
UV_CASES = (
    # (what, picked UVs, after Grow, after Shrink)
    ("an inner UV", {(0.25, 0.5)}, _block(L, (0.25, 0.5, 0.75)), set()),
    ("a UV on the cut", {(0.5, 0.5)}, _block((0.25, 0.5), (0.25, 0.5, 0.75)), set()),
    ("the UVs of 2 x 2 faces", _block(L, (0.25, 0.5, 0.75)), _block(L, ROWS), {(0.25, 0.5)}),
    ("the whole left shell", _block(L, ROWS), _block(L, ROWS), _block((0.25,), (0.25, 0.5, 0.75))),
    ("the UVs of 3 x 3 faces across the cut", _block(L + R[:2], (0.0, 0.25, 0.5, 0.75)),
     _block(L + R, ROWS), {(0.25, 0.25), (0.25, 0.5)}),
)


def test_grow_and_shrink_on_uvs_stay_on_their_side_of_a_cut():
    bad = []
    for step, entries, col in (("Grow", GROW, 2), ("Shrink", SHRINK, 3)):
        for name, run in entries.items():
            for case in UV_CASES:
                _clear()
                ob = _grid()
                _edit(ob, 'UV')
                _pick_uvs(ob, case[1])
                assert _picked_uvs(ob) == case[1], (case[0], _picked_uvs(ob))
                res = run()
                got = _picked_uvs(ob)
                if res != {'FINISHED'} or got != case[col]:
                    bad.append((step, name, case[0], res, sorted(got - case[col]), sorted(case[col] - got)))
    assert not bad, bad


MESH_CASES = (
    # (mode, what, picked, after Grow, after Shrink)
    ('FACE', "one face", {(-0.5, -0.5)}, _block((-1.5, -0.5, 0.5), (-1.5, -0.5, 0.5)), set()),
    ('FACE', "3 x 3 faces across the cut", _block((-1.5, -0.5, 0.5), (-0.5, 0.5, 1.5)),
     _block((-1.5, -0.5, 0.5, 1.5), (-1.5, -0.5, 0.5, 1.5)), {(-0.5, 0.5)}),
    ('VERT', "a vertex on the cut", {(0.0, 0.0)}, _block((-1.0, 0.0, 1.0), (-1.0, 0.0, 1.0)), set()),
    ('VERT', "3 x 3 vertices", _block((-2.0, -1.0, 0.0), (-1.0, 0.0, 1.0)),
     _block((-2.0, -1.0, 0.0, 1.0), (-2.0, -1.0, 0.0, 1.0, 2.0)), {(-1.0, 0.0)}),
    ('EDGE', "one edge", {((-1.0, -1.0), (-1.0, 0.0))},
     {((-2.0, -1.0), (-1.0, -1.0)), ((-2.0, 0.0), (-1.0, 0.0)), ((-1.0, -2.0), (-1.0, -1.0)),
      ((-1.0, -1.0), (-1.0, 0.0)), ((-1.0, -1.0), (0.0, -1.0)), ((-1.0, 0.0), (-1.0, 1.0)),
      ((-1.0, 0.0), (0.0, 0.0))}, set()),
)


def test_grow_and_shrink_on_mesh_components_in_the_uv_editor():
    """Faces, vertices and edges grow the way the main Select menu grows them, also across a cut."""
    bad = []
    for step, entries, col in (("Grow", GROW, 3), ("Shrink", SHRINK, 4)):
        for name, run in entries.items():
            for case in MESH_CASES:
                _clear()
                ob = _grid()
                _edit(ob, case[0])
                _pick_mesh(ob, case[0], case[2])
                res = run()
                got = _picked_mesh(ob, case[0])
                want = case[col]
                if res != {'FINISHED'} or got != want:
                    bad.append((step, name, case[1], res, sorted(got - want), sorted(want - got)))
    assert not bad, bad


def _strip():
    """Four faces in a row, cut between the second and the third (the UV on the cut: (0.5, 0) of the second face)."""
    _clear()
    me = bpy.data.meshes.new("pA")
    bm = bmesh.new()
    vs = [[bm.verts.new((-2 + i, j - 0.5, 0)) for j in range(2)] for i in range(5)]
    for i in range(4):
        bm.faces.new((vs[i][0], vs[i + 1][0], vs[i + 1][1], vs[i][1]))
    uv = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        right = f.calc_center_median().x > 0
        for lp in f.loops:
            lp[uv].uv = ((lp.vert.co.x + 2) / 4 + (0.25 if right else 0.0), lp.vert.co.y + 0.5)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("pA", me)
    bpy.context.collection.objects.link(ob)
    return ob


CONVERT = (
    # (mode, picked (UV positions or mesh ids), To ..., what it gives)
    ('UV', {(0.5, 0.0)}, "To Faces", ('FACE', {(-0.5, 0.0)})),
    ('UV', {(0.5, 0.0)}, "To Edges", ('EDGE', {((-1.0, -0.5), (0.0, -0.5)), ((0.0, -0.5), (0.0, 0.5))})),
    ('UV', {(0.5, 0.0)}, "To Vertices", ('VERT', {(0.0, -0.5)})),
    ('EDGE', {((0.0, -0.5), (0.0, 0.5))}, "To Faces", ('FACE', {(-0.5, 0.0), (0.5, 0.0)})),
    ('VERT', {(0.0, -0.5)}, "To Faces", ('FACE', {(-0.5, 0.0), (0.5, 0.0)})),
    ('VERT', {(0.0, -0.5)}, "To UVs", ('UV', {(0.5, 0.0), (0.75, 0.0)})),
)


def test_convert_selection_gives_what_the_selection_touches():
    bad = []
    for mode, picked, to, (kind, want) in CONVERT:
        ob = _strip()
        _edit(ob, mode)
        if mode == 'UV':
            bm = _bm(ob)
            uv = bm.loops.layers.uv.active
            for f in bm.faces:
                for lp in f.loops:
                    compat.set_uv_vert_selected(lp, uv, _uv_key(lp, uv) in picked)
            bmesh.update_edit_mesh(ob.data)
        else:
            _pick_mesh(ob, mode, picked)
        res = _menu("Convert Selection/" + to)()
        got = _picked_uvs(ob) if kind == 'UV' else _picked_mesh(ob, kind)
        if res != {'FINISHED'} or got != want:
            bad.append((mode, sorted(picked), to, res, sorted(got)))
    assert not bad, bad


def test_select_all_clear_inverse_on_objects():
    """In Object Mode the UV Editor's All / Inverse select and invert the objects like the main Select menu; Clear
    leaves them alone."""
    want = {"All": {"pA", "pB"}, "Inverse": {"pB"}, "Clear": {"pA"}}
    bad = []
    for name, objects in want.items():
        _clear()
        a, b = _grid("pA"), _grid("pB", loc=(6.0, 0.0))
        for o in (a, b):
            o.select_set(o is a)
        bpy.context.view_layer.objects.active = a
        _menu(name)()
        got = {o.name for o in bpy.context.selected_objects}
        if got != objects or bpy.context.mode != 'OBJECT':
            bad.append((name, sorted(got), bpy.context.mode))
    assert not bad, bad


def test_select_all_clear_inverse_on_uvs_and_faces():
    _clear()
    ob = _grid()
    _edit(ob, 'UV')
    _pick_uvs(ob, {(0.25, 0.5)})
    every = _face_uvs(ob, {_fc(f) for f in _bm(ob).faces})
    assert _menu("All")() == {'FINISHED'} and _picked_uvs(ob) == every
    _pick_uvs(ob, {(0.25, 0.5)})
    assert _menu("Inverse")() == {'FINISHED'} and _picked_uvs(ob) == every - {(0.25, 0.5)}
    assert _menu("Clear")() == {'FINISHED'} and not _picked_uvs(ob)
    _edit(ob, 'FACE')
    _pick_mesh(ob, 'FACE', {(-0.5, -0.5)})
    assert _menu("Inverse")() == {'FINISHED'}
    assert _picked_mesh(ob, 'FACE') == {_fc(f) for f in _bm(ob).faces} - {(-0.5, -0.5)}
    assert _menu("All")() == {'FINISHED'} and len(_picked_mesh(ob, 'FACE')) == 16
    assert bpy.context.mode == 'EDIT_MESH'


def _two_faces(turn):
    """Two faces side by side, cut apart; the right face's UVs are turned by ``turn`` degrees and moved."""
    _clear()
    me = bpy.data.meshes.new("pA")
    bm = bmesh.new()
    vs = [[bm.verts.new((-1 + i, j - 0.5, 0)) for j in range(2)] for i in range(3)]
    for i in range(2):
        bm.faces.new((vs[i][0], vs[i + 1][0], vs[i + 1][1], vs[i][1]))
    uv = bm.loops.layers.uv.new("UVMap")
    a = math.radians(turn)
    for f in bm.faces:
        right = f.calc_center_median().x > 0
        for lp in f.loops:
            u, v = (lp.vert.co.x + 1) / 2, lp.vert.co.y + 0.5
            if right:
                du, dv = u - 0.75, v - 0.5
                u, v = 0.85 + du * math.cos(a) - dv * math.sin(a), 0.8 + du * math.sin(a) + dv * math.cos(a)
            lp[uv].uv = (u, v)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("pA", me)
    bpy.context.collection.objects.link(ob)
    return ob


def _corners(ob, right):
    bm = _bm(ob)
    uv = bm.loops.layers.uv.active
    f = next(f for f in bm.faces if (f.calc_center_median().x > 0) == right)
    return [(round(lp[uv].uv.x, 4), round(lp[uv].uv.y, 4)) for lp in f.loops]


def _pick_face(ob, right, mode):
    bm = _bm(ob)
    uv = bm.loops.layers.uv.active
    for f in bm.faces:
        on = (f.calc_center_median().x > 0) == right
        if mode == 'FACE':
            f.select_set(on)
        for lp in f.loops:
            compat.set_uv_vert_selected(lp, uv, on)
            compat.set_uv_edge_selected(lp, uv, on)
    bmesh.update_edit_mesh(ob.data)


def test_copy_paste_puts_each_corner_on_the_copied_corner():
    """Paste gives every corner of the face the UV of the copied face's corner in the same place in the face, at the
    copied position: from a face or from its UVs, also when the pasted face's UVs were turned."""
    bad = []
    for turn in (0, 90):
        for mode in ('FACE', 'UV'):
            ob = _two_faces(turn)
            _edit(ob, mode)
            source = _corners(ob, False)
            _pick_face(ob, False, mode)
            copy = bpy.ops.allset.menu_item
            with _uv_area():
                r1 = copy(item="UV Editor/Edit/Copy")
            _pick_face(ob, True, mode)
            with _uv_area():
                r2 = copy(item="UV Editor/Edit/Paste")
            if r1 != {'FINISHED'} or r2 != {'FINISHED'} or _corners(ob, True) != source:
                bad.append((turn, mode, r1, r2, _corners(ob, True), source))
    assert not bad, bad


def test_the_3d_cut_and_sew_tool_sews_half_way_and_leaves_the_shells():
    """A sew by the 3D tool's Ctrl+click is Sew UV Edges: the UVs of each edge meet half-way and the rest of both
    shells stays where it was."""
    ob = _two_faces(90)
    _edit(ob, 'EDGE')
    bm = _bm(ob)
    uv = bm.loops.layers.uv.active
    edge = next(e for e in bm.edges if all(abs(v.co.x) < 1e-6 for v in e.verts))
    on_edge = {v.index for v in edge.verts}
    before = {(lp.vert.index, f.calc_center_median().x > 0): lp[uv].uv.copy() for f in bm.faces for lp in f.loops}
    cut_sew.apply(bm, uv, [edge], "SEW")
    bmesh.update_edit_mesh(ob.data)
    bm = _bm(ob)
    uv = bm.loops.layers.uv.active
    bad = []
    for f in bm.faces:
        right = f.calc_center_median().x > 0
        for lp in f.loops:
            vi = lp.vert.index
            if vi in on_edge:
                want = (before[vi, False] + before[vi, True]) / 2
            else:
                want = before[vi, right]
            if (lp[uv].uv - want).length > 1e-5:
                bad.append((vi, right, tuple(lp[uv].uv), tuple(want)))
    assert not bad, bad


def _shell_area(bm, uv, right):
    total = 0.0
    for f in bm.faces:
        if (f.calc_center_median().x > 0) != right:
            continue
        pts = [lp[uv].uv for lp in f.loops]
        total += abs(sum(p.x * q.y - q.x * p.y for p, q in zip(pts, pts[1:] + pts[:1]))) / 2
    return total


def test_unfold_keeps_the_uv_area_of_each_shell():
    """Unfold flattens each shell and keeps the shell as large as it was: a shell squashed to half its width and one
    left alone come out with their own areas (Layout evens them out afterwards)."""
    ob = _two_faces(0)
    me = ob.data
    for poly in me.polygons:
        if poly.center.x > 0:
            for li in poly.loop_indices:
                u, v = me.uv_layers.active.data[li].uv
                me.uv_layers.active.data[li].uv = (0.85 + (u - 0.85) * 0.5, v)
    _edit(ob, 'FACE')
    bm = _bm(ob)
    uv = bm.loops.layers.uv.active
    areas = (_shell_area(bm, uv, False), _shell_area(bm, uv, True))
    for f in bm.faces:
        f.select_set(True)
    bmesh.update_edit_mesh(ob.data)
    with _uv_area():
        assert bpy.ops.allset.menu_item(item="UV Editor/Modify/Unfold") == {'FINISHED'}
    bm = _bm(ob)
    uv = bm.loops.layers.uv.active
    after = (_shell_area(bm, uv, False), _shell_area(bm, uv, True))
    assert all(abs(a - b) < 1e-3 * max(a, 1e-6) + 1e-6 for a, b in zip(areas, after)), (areas, after)
