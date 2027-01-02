"""Soften / Harden Edge follow one rule (allset.soften_harden) from the Mesh Display menu, its hotkey, the marking menus,
the option box and the Attribute Editor buttons: the same edges, the same undo step, no Smooth by Angle modifier left on
an object. Harden Edge turns every edge it acts on hard, like Maya's polySoftEdge -a 0: also an edge whose faces are flat
to each other and an open edge (#1047)."""
import json
import math
from importlib import import_module

import bmesh
import bpy

import kit
from test_issue342_soften_edge import _undo_steps

menus = import_module(kit.MODULE + ".marking.menus")
modal = import_module(kit.MODULE + ".marking.modal")
oow = import_module(kit.MODULE + ".operators.op_option_windows")
option_windows = import_module(kit.MODULE + ".operators.option_windows")
dag = import_module(kit.MODULE + ".operators.dag")
she = import_module(kit.MODULE + ".operators.soften_harden_edges")


def _cube(name):
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.object
    ob.name = name
    return ob


def _state(ob):
    me = ob.data
    smooth = [e.use_edge_sharp for e in me.edges]
    faces = [p.use_smooth for p in me.polygons]
    return smooth, faces, [m.type for m in ob.modifiers]


def _only(ob):
    for o in bpy.context.view_layer.objects:
        o.select_set(o == ob)
    bpy.context.view_layer.objects.active = ob


def test_ae_buttons_give_the_menu_result():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for angle, item in ((180.0, "Mesh Display/Soften Edge"), (0.0, "Mesh Display/Harden Edge")):
        a, b = _cube("menu"), _cube("ae")
        for ob in (a, b):
            _only(ob)
            assert bpy.ops.object.shade_auto_smooth() == {'FINISHED'}    # an older Smooth by Angle
        _only(a)
        assert bpy.ops.allset.menu_item(item=item) == {'FINISHED'}
        _only(b)
        assert bpy.ops.allset.ae_on_node(op="allset.soften_harden",
                                         args=json.dumps({"angle": angle, "method": 'ANGLE'})) == {'FINISHED'}
        assert _state(a) == _state(b), (item, _state(a), _state(b))
        assert not _state(b)[2], _state(b)
        bpy.data.objects.remove(a)
        bpy.data.objects.remove(b)


# --- flat, bent and open edges, every entry (#1047) ---------------------------------------------------------------

def _clear():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)


def _link(bm, name):
    for f in bm.faces:
        f.smooth = True
    for e in bm.edges:
        e.smooth = True
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _cube3(name="pCube1"):
    """A cube of 3 x 3 squares a side (108 edges, 36 of them bent by 90 degrees), every edge soft, and the face in the
    middle of a side's top row: one bent edge, three flat ones."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=2, use_grid_fill=True)
    bm.normal_update()
    bm.faces.index_update()
    face = next(f.index for f in bm.faces if f.normal.y < -0.9 and abs(f.calc_center_median().x) < 0.1
                and f.calc_center_median().z > 0.5)
    return _link(bm, name), face


def _strip(name="pPlane1"):
    """Three squares in a row (10 edges: 8 open, 2 flat), every edge soft, and the middle face (two open, two flat)."""
    me = bpy.data.meshes.new(name)
    me.from_pydata([(x, y, 0.0) for y in (0, 1) for x in range(4)], [],
                   [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6)])
    bm = bmesh.new()
    bm.from_mesh(me)
    return _link(bm, name), 1


def _tube(name="pCylinder1"):
    """A tube of 12 squares without caps (12 edges bent by 30 degrees, 24 open), every edge soft, and one of its
    faces."""
    bm = bmesh.new()
    rings = [[bm.verts.new((math.cos(math.radians(30 * i)), math.sin(math.radians(30 * i)), z)) for i in range(12)]
             for z in (0.0, 1.0)]
    for i in range(12):
        j = (i + 1) % 12
        bm.faces.new((rings[0][i], rings[0][j], rings[1][j], rings[1][i]))
    return _link(bm, name), 0


def _pick(faces, how):
    """``faces`` = {object: face}. Object Mode: the objects; else component mode with the face, or its four edges."""
    obs = list(faces)
    bpy.context.view_layer.update()
    for o in bpy.context.view_layer.objects:
        o.select_set(o in obs)
    bpy.context.view_layer.objects.active = obs[-1]
    if how == 'OBJECT':
        return
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type=how)
    bpy.ops.mesh.select_all(action='DESELECT')
    for ob, i in faces.items():
        bm = bmesh.from_edit_mesh(ob.data)
        bm.faces.ensure_lookup_table()
        if how == 'FACE':
            bm.faces[i].select_set(True)
        else:
            for e in bm.faces[i].edges:
                e.select_set(True)
        bmesh.update_edit_mesh(ob.data)


def _look(ob, face):
    """(hard edges of the face, hard edges of the mesh, the angles between the face and its corner normals on the
    evaluated mesh, whole degrees)."""
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    me = ob.data
    loops = me.polygons[face].loop_indices
    own = sum(me.edges[me.loops[i].edge_index].use_edge_sharp for i in loops)
    eo = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    shown = eo.to_mesh()
    p = shown.polygons[face]
    off = [round(math.degrees(shown.corner_normals[i].vector.angle(p.normal, 0.0))) for i in p.loop_indices]
    eo.to_mesh_clear()
    return own, sum(e.use_edge_sharp for e in me.edges), off


HARDEN, SOFTEN, BY_ANGLE = 0.0, 180.0, 30.0
ITEMS = {HARDEN: ("Mesh Display/Harden Edge", "SE"), SOFTEN: ("Mesh Display/Soften Edge", "NE"),
         BY_ANGLE: ("Mesh Display/Soften/Harden Edges", "E")}


def _item(angle):
    """(menu item, its place in the marking menus) that runs ``angle``; an angle no item has of its own is the one the
    Soften/Harden Edges option box keeps."""
    return ITEMS.get(angle, ITEMS[BY_ANGLE])


def _keep_angle(angle):
    option_windows.store(oow.window_for("allset.soften_harden").key, {"angle": angle, "method": 'ANGLE'})


def _entries(angle):
    """{entry: run it} for the command of ``angle``."""
    item, key = _item(angle)

    def marking(sub):
        return lambda: modal.run_action(bpy.context, sub.radial[key][1])
    return {
        "menu": lambda: bpy.ops.allset.menu_item('EXEC_DEFAULT', True, item=item),
        "hotkey": lambda: bpy.ops.allset.menu_item('EXEC_DEFAULT', True, item=item, hotkey=True),
        "edge marking menu": marking(menus.SOFT_HARD),
        "object marking menu": marking(menus.SHIFT_OBJECT.radial["SE"][1]),
        "option box": lambda: oow.window_for("allset.soften_harden")._run(
            bpy.context, {"angle": angle, "method": 'ANGLE'}),
        "Attribute Editor": lambda: bpy.ops.allset.ae_on_node(
            'EXEC_DEFAULT', True, op="allset.soften_harden", args=json.dumps({"angle": angle, "method": 'ANGLE'})),
    }


# (mesh, picked, command) -> hard edges of the picked face, hard edges of the mesh, corner normals off the face
WANT = {
    (_cube3, 'FACE', HARDEN): (4, 4, [0, 0, 0, 0]),
    (_cube3, 'EDGE', HARDEN): (4, 4, [0, 0, 0, 0]),
    (_cube3, 'OBJECT', HARDEN): (4, 108, [0, 0, 0, 0]),
    (_strip, 'FACE', HARDEN): (4, 4, [0, 0, 0, 0]),
    (_strip, 'EDGE', HARDEN): (4, 4, [0, 0, 0, 0]),
    (_strip, 'OBJECT', HARDEN): (4, 10, [0, 0, 0, 0]),
    (_cube3, 'FACE', SOFTEN): (0, 0, [0, 0, 45, 45]),
    (_cube3, 'OBJECT', SOFTEN): (0, 0, [0, 0, 45, 45]),
    (_strip, 'OBJECT', SOFTEN): (2, 8, [0, 0, 0, 0]),              # the open edges
    (_cube3, 'FACE', BY_ANGLE): (1, 1, [0, 0, 45, 45]),
    (_cube3, 'OBJECT', BY_ANGLE): (1, 36, [0, 0, 0, 0]),
    (_strip, 'FACE', SOFTEN): (2, 2, [0, 0, 0, 0]),
    (_strip, 'OBJECT', BY_ANGLE): (2, 8, [0, 0, 0, 0]),
    # an edge bent by exactly the angle is hard
    (_tube, 'OBJECT', BY_ANGLE): (4, 36, [0, 0, 0, 0]),             # 12 bent by 30, 24 open
    (_cube3, 'FACE', 90.0): (1, 1, [0, 0, 45, 45]),
    (_cube3, 'OBJECT', 90.0): (1, 36, [0, 0, 0, 0]),
    (_strip, 'OBJECT', 90.0): (2, 8, [0, 0, 0, 0]),
    (_cube3, 'OBJECT', 89.99): (1, 36, [0, 0, 0, 0]),
    (_cube3, 'OBJECT', 90.01): (0, 0, [0, 0, 45, 45]),
    # flat edges are hard too at a very small angle
    (_cube3, 'FACE', 0.01): (4, 4, [0, 0, 0, 0]),
    (_cube3, 'OBJECT', 0.01): (4, 108, [0, 0, 0, 0]),
    (_strip, 'OBJECT', 0.01): (4, 10, [0, 0, 0, 0]),
    (_cube3, 'OBJECT', 0.25): (4, 108, [0, 0, 0, 0]),
    (_cube3, 'OBJECT', 0.3): (1, 36, [0, 0, 0, 0]),
}


def test_every_entry_gives_the_same_edges_and_undo_step():
    wrong = []
    for (make, how, angle), want in WANT.items():
        name = _item(angle)[0].split("/", 1)[1]
        for entry, run in _entries(angle).items():
            _clear()
            _keep_angle(angle)
            ob, face = make()
            _pick({ob: face}, how)
            bpy.ops.ed.undo_push(message="before")
            assert run() == {'FINISHED'}, (entry, make.__name__, how, name)
            steps = [s[0] for s in _undo_steps()]
            own, total, off = _look(ob, face)
            if (own, total, sorted(off)) != want or steps[-2:] != ["before", name]:
                wrong.append((make.__name__, how, angle, entry, own, total, sorted(off), steps[-2:]))
    import_module(kit.MODULE + ".preferences").get().option_settings = ""
    assert not wrong, "\n".join(map(str, wrong))


def test_a_hidden_object_in_the_selection():
    """Harden Edge acts on a hidden object that is picked too, like Maya, first or last in the selection. The Attribute
    Editor's button acts on its own node only, hidden or not."""
    wrong = []
    for entry, run in _entries(HARDEN).items():
        for hidden_leads in (False, True):
            _clear()
            (a, i), (b, j) = _cube3("pCube1"), _cube3("pCube2")
            bpy.context.view_layer.update()
            a.hide_viewport = True
            bpy.context.view_layer.update()
            dag.set_picked(bpy.context, [b, a] if hidden_leads else [a, b])
            assert run() == {'FINISHED'}, (entry, hidden_leads)
            got = tuple(sum(e.use_edge_sharp for e in ob.data.edges) for ob in (a, b))
            want = (108, 108)
            if entry == "Attribute Editor":
                want = (108, 0) if hidden_leads else (0, 108)
            if got != want or not a.hide_viewport or set(dag.picked(bpy.context)) != {a, b}:
                wrong.append((entry, hidden_leads, got, want))
    assert not wrong, "\n".join(map(str, wrong))


def test_several_objects_and_the_active_one_not_picked():
    """Harden Edge acts on every picked object (108 + 108) or on the picked face of each edited one (4 + 4); the Attribute
    Editor's button acts on its own node. An active object that is not picked keeps its soft edges."""
    entries = _entries(HARDEN)
    entries.pop("Attribute Editor")
    for entry, run in entries.items():
        for how, want in (('OBJECT', 108), ('FACE', 4)):
            _clear()
            (a, i), (b, j) = _cube3("pCube1"), _cube3("pCube2")
            _pick({a: i, b: j}, how)
            assert run() == {'FINISHED'}, entry
            assert (_look(a, i)[1], _look(b, j)[1]) == (want, want), (entry, how)
        _clear()
        (a, i), (b, j) = _cube3("pCube1"), _cube3("pCube2")
        _pick({b: j}, 'OBJECT')
        bpy.context.view_layer.objects.active = a
        assert run() == {'FINISHED'}, entry
        assert (_look(a, i)[1], _look(b, j)[1]) == (0, 108), entry


def test_harden_edge_with_a_smooth_by_angle_modifier():
    """The four edges of the face show hard. The modifier keeps hard edges hard, so it stays; with Ignore Sharpness on it
    would show the three flat ones soft again, so it gives way."""
    for ignore, left in ((False, 1), (True, 0)):
        for entry, run in _entries(HARDEN).items():
            _clear()
            ob, face = _cube3()
            _pick({ob: face}, 'OBJECT')
            assert bpy.ops.object.shade_auto_smooth() == {'FINISHED'}
            md = she.smooth_by_angle_mods(ob)[0]
            if ignore:
                compat = import_module(kit.MODULE + ".compat")
                item = next(i for i in md.node_group.interface.items_tree if i.name == "Ignore Sharpness")
                compat.gn_input_set(md, item.identifier, True)
                ob.update_tag()
            for e in ob.data.edges:
                e.use_edge_sharp = False
            _pick({ob: face}, 'FACE')
            assert run() == {'FINISHED'}, entry
            own, _total, off = _look(ob, face)
            assert (own, off, len(she.smooth_by_angle_mods(ob))) == (4, [0, 0, 0, 0], left), \
                (ignore, entry, own, off, she.smooth_by_angle_mods(ob))


def test_quad_draw_options_menu_keeps_flat_edges_soft():
    """Quad Draw's Soften/Harden Edges is the command at 30 degrees on the whole mesh: the 36 bent edges, the 12 edges
    of 30 degrees and the open ones."""
    for make, want in ((_cube3, (1, 36)), (_tube, (4, 36))):
        _clear()
        ob, face = make()
        _pick({ob: face}, 'FACE')
        entry = menus.MENUS["OPT_QUAD_DRAW"].radial["NE"][1]
        assert modal.run_action(bpy.context, entry) == {'FINISHED'}
        assert not any(e.select for e in bmesh.from_edit_mesh(ob.data).edges)
        assert _look(ob, face)[:2] == want, make.__name__


def _hard(bm, angle):
    she.soften_harden(bm, angle)
    return sum(not e.smooth for e in bm.edges if len(e.link_faces) == 2)


def _turned(bm):
    from mathutils import Euler
    turn = Euler((0.5759586531581288, 0.3665191429188092, 0.9948376736367679)).to_matrix()      # 33 21 57 degrees
    for v in bm.verts:
        v.co = turn @ (v.co * 2.3)
    bm.normal_update()
    return bm


def test_an_edge_bent_by_exactly_the_angle_is_hard():
    """Cylinder sides: hard at the angle of their bend and 0.01 below it, soft 0.01 above it, whatever the number of sides
    and however the points are turned."""
    for sides, bend in ((4, 90.0), (6, 60.0), (8, 45.0), (10, 36.0), (12, 30.0), (20, 18.0), (24, 15.0), (36, 10.0)):
        for turned in (False, True):
            bm = bmesh.new()
            bmesh.ops.create_cone(bm, cap_ends=False, segments=sides, radius1=1.0, radius2=1.0, depth=2.0)
            bm.normal_update()
            if turned:
                _turned(bm)
            got = [_hard(bm, bend - 0.01), _hard(bm, bend), _hard(bm, bend + 0.01)]
            bm.free()
            assert got == [sides, sides, 0], (sides, turned, got)


def test_flat_and_folded_edges():
    """A flat edge is hard at a very small angle and soft above it; at 180 only an edge folded all the way stays hard: the
    points as they are and turned."""
    for bend, angle, want in ((0.0, 0.0, 1), (0.0, 0.25, 1), (0.0, 0.3, 0), (0.0, 1.0, 0),
                              (179.5, 180.0, 0), (180.0, 180.0, 1),
                              (180.0, 30.0, 1), (90.0, 180.0, 0)):
        for turned in (False, True):
            bm = bmesh.new()
            a = math.radians(bend)
            v = [bm.verts.new(p) for p in ((0, 0, 0), (0, 1, 0), (-1, 1, 0), (-1, 0, 0),
                                           (math.cos(a), 0, math.sin(a)), (math.cos(a), 1, math.sin(a)))]
            bm.faces.new((v[0], v[1], v[2], v[3]))
            bm.faces.new((v[1], v[0], v[4], v[5]))
            bm.normal_update()
            if turned:
                _turned(bm)
            got = _hard(bm, angle)
            bm.free()
            assert got == want, (bend, angle, turned, got)


def test_a_modifier_stays_when_only_open_edges_differ():
    """Soften Edge on the open edges of a face: they stay hard, nothing looks different, so a Smooth by Angle modifier
    with Ignore Sharpness on keeps its place."""
    _clear()
    ob, face = _strip()
    _pick({ob: face}, 'OBJECT')
    assert bpy.ops.object.shade_auto_smooth() == {'FINISHED'}
    md = she.smooth_by_angle_mods(ob)[0]
    item = next(i for i in md.node_group.interface.items_tree if i.name == "Ignore Sharpness")
    import_module(kit.MODULE + ".compat").gn_input_set(md, item.identifier, True)
    _pick({ob: face}, 'FACE')
    assert bpy.ops.allset.menu_item('EXEC_DEFAULT', True, item="Mesh Display/Soften Edge") == {'FINISHED'}
    assert _look(ob, face)[:2] == (2, 2)
    assert len(she.smooth_by_angle_mods(ob)) == 1
