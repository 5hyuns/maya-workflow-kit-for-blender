"""UV Shell, Selection Constraint > Angle and Symmetry change what a component pick takes, the same way whichever route
the pick came by: a click in a solid view, a click in wireframe, a marquee or lasso, an edge marquee. With all three
off no route does extra work. Soft Select starts with the same radius whichever switch turns it on."""

import math
from contextlib import contextmanager
from importlib import import_module
from types import SimpleNamespace

import bmesh
import bpy
import numpy as np

import kit


def _mod(name):
    return import_module(f"{kit.MODULE}.{name}")


pf = _mod("operators.pick_finish")
ss = _mod("operators.symmetry_select")
sp = _mod("operators.select_priority")
em = _mod("operators.edge_marquee")
fm = _mod("operators.face_marquee")
marquee = _mod("operators.marquee")
preselect = _mod("operators.preselect")
uss = _mod("operators.uv_shell_select")
uv_tools = _mod("operators.uv_tools")
symmetry = _mod("operators.symmetry")
soft = _mod("operators.soft_select")
units = _mod("operators.units")

MODS = {'SET': (False, False), 'XOR': (True, False), 'SUB': (False, True), 'ADD': (True, True)}


class _View:
    """bpy.context as a 3D View has it, in wireframe (X-ray) or solid."""

    def __init__(self, wire=False):
        shading = SimpleNamespace(type='WIREFRAME' if wire else 'SOLID', show_xray_wireframe=True, show_xray=False,
                                  show_backface_culling=False)
        self.space_data = SimpleNamespace(type='VIEW_3D', shading=shading)
        self.region = SimpleNamespace(type='WINDOW', width=400, height=300, x=0, y=0)
        self.region_data = SimpleNamespace(perspective_matrix=[[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]])

    def __getattr__(self, name):
        return getattr(bpy.context, name)


@contextmanager
def _patched(*changes):
    old = [(owner, name, getattr(owner, name)) for owner, name, _new in changes]
    for owner, name, new in changes:
        setattr(owner, name, new)
    try:
        yield
    finally:
        for owner, name, value in old:
            setattr(owner, name, value)


def _clear():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    wm = bpy.context.window_manager
    wm.allset_sel_constraint = 'OFF'
    wm.allset_uv_shell_mask = False
    symmetry.set_mode(bpy.context.scene.allset_symmetry, "OFF")


def _mesh(verts, faces):
    _clear()
    me = bpy.data.meshes.new("strip")
    me.from_pydata(verts, [], faces)
    ob = bpy.data.objects.new("strip", me)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    return ob


def _strip():
    """Eight faces mirrored about X = 0: faces 2-5 are flat, 0-1 and 6-7 slope down by 45 degrees."""
    s = math.sqrt(0.5)
    line = [(-2 - 2 * s, -2 * s), (-2 - s, -s), (-2, 0), (-1, 0), (0, 0), (1, 0), (2, 0), (2 + s, -s),
            (2 + 2 * s, -2 * s)]
    verts = [(x, y, z) for x, z in line for y in (0.0, 1.0)]
    return _mesh(verts, [(2 * c, 2 * c + 2, 2 * c + 3, 2 * c + 1) for c in range(8)])


def _write(ob, kind, chosen):
    bm = bmesh.from_edit_mesh(ob.data)
    ss._write_set(bm, ss._seq(bm, kind), set(chosen))
    bmesh.update_edit_mesh(ob.data)


def _selected(ob, kind='FACE'):
    return ss.selected(bpy.context, kind)[ob.name]


def _angle(degrees):
    wm = bpy.context.window_manager
    wm.allset_sel_constraint = 'ANGLE'
    wm.allset_sel_constraint_angle = degrees


# --- the routes a pick of one face takes ---------------------------------------------------------------------------

def _solid_click(ob, face, mode):
    """Blender's click finds the face; ``pick_finish.click`` does the rest."""
    shift, ctrl = MODS[mode]
    event = SimpleNamespace(mouse_region_x=1, mouse_region_y=1, shift=shift, ctrl=ctrl, alt=False, value='CLICK')
    fake = SimpleNamespace(ops=SimpleNamespace(view3d=SimpleNamespace(select=lambda **_k: _write(ob, 'FACE', {face}))))
    with _patched((pf, "bpy", fake)):
        pf.click(_View(), event)


def _wire_click(ob, face, mode, value='CLICK'):
    shift, ctrl = MODS[mode]
    event = SimpleNamespace(mouse_region_x=1, mouse_region_y=1, shift=shift, ctrl=ctrl, alt=False, value=value)
    context = _View(wire=True)
    with _patched((preselect, "pick", lambda *_a, **_k: (ob.as_pointer(), 'FACE', face)),
                  (preselect, "tool_id", lambda _c: "builtin.select_box")):
        assert sp.xray_face_pick(context, context.region, event)


def _region(ob, face, mode, **shape):
    """A marquee or lasso that holds ``face`` alone (the face marquee's own result has the mirror partners in it)."""
    context = _View()
    hits = {face}
    if ss.applies(context):
        hits |= ss.partners(context, 'FACE', {ob.name: {face}})[ob.name]
    with _patched((fm, "lasso_takes", lambda _c: True),
                  (fm, "apply_rect", lambda _c, _r, _m: _write(ob, 'FACE', hits))):
        ss.region_pick(context, mode, **shape)


ROUTES = {"solid click": _solid_click, "wireframe click": _wire_click,
          "marquee": lambda ob, f, m: _region(ob, f, m, rect=(0, 0, 5, 5)),
          "lasso": lambda ob, f, m: _region(ob, f, m, path=[(0, 0), (5, 0), (5, 5)])}


def _every_route(ob, before, face, want):
    for mode in MODS:
        for name, route in ROUTES.items():
            _write(ob, 'FACE', before)
            route(ob, face, mode)
            assert _selected(ob) == want[mode], (name, mode, sorted(_selected(ob)), sorted(want[mode]))


def test_angle_constraint_by_every_route():
    ob = _strip()
    bpy.context.scene.tool_settings.mesh_select_mode = (False, False, True)
    _angle(10.0)
    _every_route(ob, {0, 1}, 3, {'SET': {2, 3, 4, 5}, 'XOR': set(range(6)), 'ADD': set(range(6)), 'SUB': {0, 1}})
    _every_route(ob, set(range(6)), 3, {'SET': {2, 3, 4, 5}, 'XOR': {0, 1}, 'ADD': set(range(6)), 'SUB': {0, 1}})
    _clear()


def test_symmetry_by_every_route():
    ob = _strip()
    bpy.context.scene.tool_settings.mesh_select_mode = (False, False, True)
    symmetry.set_mode(bpy.context.scene.allset_symmetry, "OBJECT_X")
    _every_route(ob, {0}, 3, {'SET': {3, 4}, 'XOR': {0, 3, 4}, 'ADD': {0, 3, 4}, 'SUB': {0}})
    _every_route(ob, {0, 3, 4}, 3, {'SET': {3, 4}, 'XOR': {0}, 'ADD': {0, 3, 4}, 'SUB': {0}})
    _clear()


def test_symmetry_and_angle_together():
    ob = _strip()
    bpy.context.scene.tool_settings.mesh_select_mode = (False, False, True)
    symmetry.set_mode(bpy.context.scene.allset_symmetry, "OBJECT_X")
    _angle(10.0)
    _every_route(ob, {3}, 0, {'SET': {0, 1, 6, 7}, 'XOR': {0, 1, 3, 6, 7}, 'ADD': {0, 1, 3, 6, 7}, 'SUB': {3}})
    _clear()


def test_uv_shell_by_every_route():
    _clear()
    bpy.ops.allset.create(kind='CUBE')
    ob = bpy.context.view_layer.objects.active
    bpy.ops.object.mode_set(mode='EDIT')
    bm = bmesh.from_edit_mesh(ob.data)
    bm.faces.ensure_lookup_table()
    uv_tools.cut(bm, bm.loops.layers.uv.active, list(bm.faces[1].edges))
    bmesh.update_edit_mesh(ob.data)
    uv_tools.set_component(bpy.context, 'SHELL')
    a, b = {0, 4, 5}, {1}
    want = {'SET': a, 'XOR': a | b, 'ADD': a | b, 'SUB': b}
    routes = {"shell click": lambda o, f, m: uss.pick(bpy.context, o, f, *MODS[m]), "wireframe click": _wire_click,
              "marquee": ROUTES["marquee"]}
    for mode, faces in want.items():
        for name, route in routes.items():
            _write(ob, 'FACE', b)
            route(ob, 4, mode)
            assert _selected(ob) == faces, (name, mode, sorted(_selected(ob)))
    _clear()


def test_edge_marquee_grows_and_mirrors():
    ob = _strip()
    bpy.context.scene.tool_settings.mesh_select_mode = (False, True, False)
    bm = bmesh.from_edit_mesh(ob.data)
    bm.edges.ensure_lookup_table()

    def across(col):
        return next(e.index for e in bm.edges if {v.index for v in e.verts} == {2 * col, 2 * col + 1})
    picked = across(3)
    n = len(bm.edges)
    cache = SimpleNamespace(edges=np.zeros((n, 2), np.int64), bm=bm, co=np.zeros((1, 3)), eok=np.arange(n) == picked)

    def marquee_over(mode):
        with _patched((em, "caches", lambda _c: [(ob, cache)]),
                      (em, "project", lambda *_a: (np.zeros((1, 2)), np.ones(1, bool))),
                      (em, "_through", lambda _c: True)):
            em.apply_rect(_View(), (-1.0, -1.0, 1.0, 1.0), mode)
        return _selected(ob, 'EDGE')
    assert marquee_over('SET') == {picked}
    symmetry.set_mode(bpy.context.scene.allset_symmetry, "OBJECT_X")
    assert marquee_over('SET') == {picked, across(5)}
    symmetry.set_mode(bpy.context.scene.allset_symmetry, "OFF")
    _angle(10.0)
    got = marquee_over('SET')
    assert {across(3), across(4), across(5)} <= got and across(1) not in got and across(7) not in got, sorted(got)
    _clear()


def test_tweak_press_is_not_constrained():
    ob = _strip()
    bpy.context.scene.tool_settings.mesh_select_mode = (False, False, True)
    _angle(10.0)
    assert pf.needed(_View()) and not pf.needed(_View(), constrain=False)
    _write(ob, 'FACE', set())
    _wire_click(ob, 3, 'SET', value='PRESS')
    assert _selected(ob) == {3}
    _clear()


def test_all_off_leaves_the_pick_alone():
    _strip()
    bpy.context.scene.tool_settings.mesh_select_mode = (False, False, True)
    context = _View()
    assert not pf.needed(context) and not ss.drag_takes(context)
    _angle(0.0)
    assert not pf.needed(context)
    _clear()


def test_a_lasso_keymap_draws_a_lasso():
    """Whatever the active tool is: a Move tool whose drag is the lasso draws a lasso too."""
    _strip()
    bpy.context.scene.tool_settings.mesh_select_mode = (True, False, False)
    symmetry.set_mode(bpy.context.scene.allset_symmetry, "OBJECT_X")
    event = SimpleNamespace(mouse_x=5, mouse_y=5, mouse_prev_press_x=1, mouse_prev_press_y=1, shift=False, ctrl=False)
    shapes = []
    fake = SimpleNamespace(ops=SimpleNamespace(allset=SimpleNamespace(
        symmetry_drag=lambda *_a, **kw: shapes.append(kw["shape"]))))
    with _patched((ss, "bpy", fake)):
        for lasso in (True, False):
            res = marquee.ALLSET_OT_select_through.invoke(SimpleNamespace(lasso=lasso), _View(), event)
            assert res == {'FINISHED'}
    assert shapes == ['LASSO', 'BOX'], shapes
    _clear()


def test_soft_select_start_radius_by_every_switch():
    scene = bpy.context.scene
    ts = scene.tool_settings

    def flag():                     # Blender's header button, the UV Toolkit, the Modify menu
        ts.use_proportional_edit = True
        soft.pull(scene)
    routes = {"b": lambda: soft.toggle(bpy.context), "checkbox": lambda: setattr(scene, "allset_soft_select", True),
              "Blender's flag": flag}
    want = 5.0 * units.maya_unit(scene)
    for name, turn_on in routes.items():
        soft.set_on(False)
        ts.proportional_size = 1.0
        turn_on()
        assert soft.is_on() and abs(ts.proportional_size - want) < 1e-6, (name, ts.proportional_size)
        soft.set_on(False)
        ts.proportional_size = 2.0
        turn_on()
        assert abs(ts.proportional_size - 2.0) < 1e-6, (name, "a radius the user set is kept")
    soft.set_on(False)
