"""One rule per curve / surface / deformer command whichever entry runs it: Delete History and a plain copy end a
surface's construction history, order follows the picks, Reverse Direction and Open/Close work on whole curves in Object
Mode, every command that deletes a deformer node leaves the same behind, every way into CVs and lattice points refuses a
hidden object, blend shape weight keys take the default tangents."""

from importlib import import_module

import bpy

import kit

compat = import_module(kit.MODULE + ".compat")
curve_tools = import_module(kit.MODULE + ".operators.curve_tools")
deformer_order = import_module(kit.MODULE + ".operators.deformer_order")
deformers = import_module(kit.MODULE + ".operators.deformers")
history = import_module(kit.MODULE + ".operators.history")
duplicate = import_module(kit.MODULE + ".operators.duplicate")
modify = import_module(kit.MODULE + ".operators.modify_maya")
ow = import_module(kit.MODULE + ".operators.option_windows")
preferences = import_module(kit.MODULE + ".preferences")
smaya = import_module(kit.MODULE + ".operators.surfaces_maya")
wire = import_module(kit.MODULE + ".operators.wire_deformer")
cb_values = import_module(kit.MODULE + ".ui.cb_values")
channel_box = import_module(kit.MODULE + ".ui.channel_box")


def _clear():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for data in (bpy.data.curves, bpy.data.meshes, bpy.data.lattices):
        for d in list(data):
            data.remove(d)
    bpy.context.window_manager.allset_mm_target = ""
    bpy.context.view_layer.update()


def _curve(name="curve1", kind='NURBS', closed=False, y=0.0):
    data = bpy.data.curves.new(name, 'CURVE')
    data.dimensions = '3D'
    sp = data.splines.new(kind)
    cos = [(0.0, y, 0.0), (1.0, y, 1.0), (2.0, y, 0.0), (3.0, y, 1.0)]
    if kind == 'BEZIER':
        sp.bezier_points.add(3)
        for p, co in zip(sp.bezier_points, cos):
            p.co = co
            p.handle_left_type = p.handle_right_type = 'FREE'
            p.handle_left, p.handle_right = (co[0] - 0.2, y, co[2]), (co[0] + 0.4, y, co[2])
    else:
        sp.points.add(3)
        for p, co in zip(sp.points, cos):
            p.co = (*co, 1.0)
        if kind == 'NURBS':
            sp.order_u = 4
            sp.use_endpoint_u = True
    sp.use_cyclic_u = closed
    ob = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _cube(name="pCube1", x=0.0):
    bpy.ops.mesh.primitive_cube_add(size=2.0, location=(x, 0.0, 0.0))
    ob = bpy.context.active_object
    ob.name = name
    return ob


def _pick(*obs):
    """Pick ``obs`` one after the other, like Shift+clicks."""
    vl = bpy.context.view_layer
    for ob in vl.objects:
        ob.select_set(False)
    vl.objects.active = None
    modify.selection_order(bpy.context)
    for ob in obs:
        ob.select_set(True)
        vl.objects.active = ob
        modify.selection_order(bpy.context)


def _near(a, b, eps=1e-5):
    return len(a) == len(b) and all(abs(x - y) < eps for x, y in zip(a, b))


# --- construction history ---------------------------------------------------------------------------------------------

def _shape(ob):
    if ob.type == 'MESH':
        return [c for v in ob.data.vertices for c in v.co]
    out = []
    for sp in ob.data.splines:
        for p in (sp.bezier_points if sp.type == 'BEZIER' else sp.points):
            out += list(p.co)[:3]
    return out


def _made(run, *curves):
    _pick(*curves)
    before = set(bpy.data.objects)
    assert run() == {'FINISHED'}
    new = [o for o in bpy.data.objects if o not in before]
    assert len(new) == 1, new
    return new[0]


SURFACES = {
    "Loft": lambda: _made(bpy.ops.allset.loft, _curve("a"), _curve("b", y=2.0)),
    "Loft polygons": lambda: _made(lambda: bpy.ops.allset.loft(output='POLYGONS'), _curve("a"), _curve("b", y=2.0)),
    "Revolve": lambda: _made(bpy.ops.allset.revolve, _curve("a", y=1.0)),
    "Planar": lambda: _made(bpy.ops.allset.surface_planar, _curve("a", closed=True)),
}


def _move_curve_point():
    curve = bpy.data.objects["a"]
    curve.data.splines[0].points[1].co.z += 1.5
    curve.data.update_tag()
    bpy.context.view_layer.update()
    smaya.refresh_lofts(bpy.context.scene, {"a"})
    smaya.refresh_surfaces(bpy.context.scene, {"a"})


def _plain_copy(ob):
    copy = ob.copy()
    copy.data = ob.data.copy()
    bpy.context.scene.collection.objects.link(copy)
    duplicate._history_records(copy)
    return copy


def test_every_way_to_end_a_surface_s_history_keeps_its_shape():
    ends = {"Delete History": lambda ob: (bpy.ops.allset.delete_history(), ob)[1],
            "Non-Deformer History": lambda ob: (bpy.ops.allset.delete_history(non_deformer=True), ob)[1],
            "before deformers": lambda ob: (bpy.ops.allset.delete_history(non_deformer=True, before_only=True), ob)[1],
            "Delete by Type": lambda ob: (bpy.ops.allset.delete_by_type(type='HISTORY'), ob)[1],
            "plain copy": _plain_copy}
    for label, make in SURFACES.items():
        _clear()
        ob = make()
        before = _shape(ob)
        _move_curve_point()
        assert not _near(before, _shape(ob)), (label, "a new surface follows its curves")
        for route, end in ends.items():
            _clear()
            ob = make()
            _pick(ob)
            ob = end(ob)
            before = _shape(ob)
            assert before and smaya.LOFT_KEY not in ob and smaya.SURF_KEY not in ob, (label, route)
            _move_curve_point()
            assert _near(before, _shape(ob)), (label, route)


def test_delete_history_ends_the_shared_shape_s_history():
    _clear()
    ob = SURFACES["Revolve"]()
    other = bpy.data.objects.new("instance", ob.data)
    bpy.context.scene.collection.objects.link(other)
    _pick(other)
    prefs = preferences.get(bpy.context)
    old, prefs.unshare_instances = prefs.unshare_instances, False
    try:
        assert bpy.ops.allset.delete_history() == {'FINISHED'}
    finally:
        prefs.unshare_instances = old
    assert smaya.SURF_KEY not in ob


# --- pick order -------------------------------------------------------------------------------------------------------

def test_order_is_the_pick_order_not_the_names():
    _clear()
    c, a, b = _curve("c", y=0.0), _curve("a", y=1.0), _curve("b", y=2.0)
    _pick(c, a, b)
    for got in (modify.selection_order(bpy.context), curve_tools._curves(bpy.context), smaya._curves(bpy.context)):
        assert [o.name for o in got] == ["c", "a", "b"], got
    assert bpy.ops.allset.loft() == {'FINISHED'}
    assert smaya.surface_history(bpy.context.active_object)["curves"] == ["c", "a", "b"]
    _pick(b, c, a)
    assert [o.name for o in curve_tools._curves(bpy.context)] == ["b", "c", "a"]


def test_align_goes_to_the_last_pick():
    _clear()
    a, b = _cube("a"), _cube("b", 5.0)
    _pick(b, a)
    assert bpy.ops.allset.align_to_lead(axis=0, mode='MID') == {'FINISHED'}
    bpy.context.view_layer.update()
    assert abs(b.matrix_world.translation.x) < 1e-5 and abs(a.matrix_world.translation.x) < 1e-5


# --- Reverse Direction, Open/Close ------------------------------------------------------------------------------------

def _spline(ob):
    sp = ob.data.splines[0]
    if sp.type == 'BEZIER':
        pts = [c for p in sp.bezier_points for c in (*p.handle_left, *p.co, *p.handle_right)]
    else:
        pts = [c for p in sp.points for c in p.co]
    return sp.type, sp.use_cyclic_u, pts


def _in_edit_mode(command):
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.curve.select_all(action='SELECT')
    command()
    bpy.ops.object.mode_set(mode='OBJECT')


def test_reverse_direction_is_the_same_from_menu_option_window_and_edit_mode():
    def window():
        res = ow.run(ow._BY_KEY["reverse_curve"], bpy.context, {})
        assert not isinstance(res, str), res

    routes = {"menu": lambda: bpy.ops.allset.menu_item(item="Curves/Reverse Direction"), "option window": window,
              "edit mode": lambda: _in_edit_mode(bpy.ops.allset.curve_reverse)}
    for kind in ('NURBS', 'POLY', 'BEZIER'):
        for closed in (False, True):
            got = {}
            for route, run in routes.items():
                _clear()
                ob = _curve(kind=kind, closed=closed)
                rest = _spline(ob)
                _pick(ob)
                run()
                assert bpy.context.mode == 'OBJECT' and ob.select_get(), route
                got[route] = _spline(ob)
            for route, (typ, cyclic, pts) in got.items():
                assert (typ, cyclic) == rest[:2], (kind, closed, route)
                assert not _near(pts, rest[2]), (kind, closed, route, "reversed")
                assert _near(pts, got["edit mode"][2]), (kind, closed, route)
            if kind == 'BEZIER':
                assert _near(got["menu"][2][3:6], rest[2][-6:-3]), "starts at the old end"


def test_reverse_keeps_the_original_when_asked():
    _clear()
    ob = _curve("curveA")
    rest = _spline(ob)
    _pick(ob)
    ow.run(ow._BY_KEY["reverse_curve"], bpy.context, {"keep_original": True})
    assert _near(_spline(ob)[2], rest[2])
    assert not _near(_spline(bpy.context.active_object)[2], rest[2])


def test_open_close_in_object_mode():
    for kind in ('NURBS', 'POLY', 'BEZIER'):
        _clear()
        cube, one, two = _cube(), _curve("one", kind), _curve("two", kind, closed=True, y=3.0)
        _pick(one, two, cube)
        assert bpy.ops.allset.menu_item(item="Curves/Open/Close") == {'FINISHED'}
        assert (_spline(one)[1], _spline(two)[1]) == (True, False), kind
        assert set(bpy.context.selected_objects) == {cube, one, two} and bpy.context.active_object == cube
        _pick(one)
        assert bpy.ops.allset.menu_item(item="Curves/Open/Close") == {'FINISHED'}
        assert (_spline(one)[1], _spline(two)[1]) == (False, False), (kind, "only the selected curve")


# --- deleting a deformer node -----------------------------------------------------------------------------------------

def _deformed(kind):
    """A cube with one keyed deformer node; (cube, node name)."""
    _clear()
    cube = _cube()
    if kind == 'WIRE':
        curve = _curve()
        _pick(cube, curve)
    if kind == 'CLUSTER':
        assert bpy.ops.allset.cluster() == {'FINISHED'}
    else:
        assert bpy.ops.allset.deformer(kind=kind) == {'FINISHED'}
    node = next(m for m in cube.modifiers if deformers.base_of(m) is not None)
    assert cube.keyframe_insert(f'modifiers["{node.name}"].show_viewport', frame=1)
    _pick(cube)
    return cube, node.name


def _left(cube):
    """What the scene holds once the node is deleted."""
    return {"modifiers": [m.name for m in cube.modifiers], "weights": [g.name for g in cube.vertex_groups],
            "keys": [fc.data_path for fc in compat.id_fcurves(cube)],
            "objects": sorted(o.name for o in bpy.data.objects)}


def _ae_delete(cube, name):
    assert bpy.ops.allset.ae_modifier(modifier=name, action='REMOVE') == {'FINISHED'}


def _ae_apply(cube, name):           # the Attribute Editor's Delete History of the node
    assert bpy.ops.allset.ae_modifier(modifier=name, action='APPLY') == {'FINISHED'}


def _by_type(kind):
    def run(_cube_, _name):
        assert bpy.ops.allset.delete_by_type(type=kind, all=True) == {'FINISHED'}
    return run


def _history(_cube_, _name):
    assert bpy.ops.allset.delete_history() == {'FINISHED'}


def test_every_way_to_delete_a_deformer_node_leaves_the_same():
    for kind, routes in {'CLUSTER': (_ae_delete, _ae_apply, _by_type('CLUSTERS'), _history),
                         'SQUASH': (_ae_delete, _ae_apply, _by_type('NONLINEARS'), _history),
                         'BEND': (_ae_delete, _ae_apply, _by_type('NONLINEARS'), _history),
                         'LATTICE': (_ae_delete, _ae_apply, _history),
                         'DELTA_MUSH': (_ae_delete, _ae_apply, _history)}.items():
        for i, route in enumerate(routes):
            cube, name = _deformed(kind)
            _plain = _shape(cube)
            helper = history._helper(cube.modifiers[name])
            if helper is not None:              # something to keep: the node deforms the cube
                helper.location.z += 0.3
                bpy.context.view_layer.update()
            dg = bpy.context.evaluated_depsgraph_get()
            shape = [c for v in cube.evaluated_get(dg).data.vertices for c in v.co]
            route(cube, name)
            assert _left(cube) == {"modifiers": [], "weights": [], "keys": [], "objects": ["pCube1"]}, \
                (kind, i, _left(cube))
            if route in (_ae_apply, _history):  # Delete History keeps the deformed shape
                assert _near(_shape(cube), shape, 1e-4), (kind, i)
                assert kind not in ("CLUSTER", "LATTICE") or _shape(cube) != _plain, (kind, i, "the node deformed")


def test_a_deleted_wire_leaves_only_its_curve():
    for i, route in enumerate((_ae_delete, _by_type('WIRES'))):
        cube, name = _deformed('WIRE')
        route(cube, name)
        assert _left(cube) == {"modifiers": [], "weights": [], "keys": [], "objects": ["curve1", "pCube1"]}, \
            (i, _left(cube))
        assert wire.WIRE_PROP not in bpy.data.objects["curve1"]


def test_a_handle_another_object_uses_stays():
    _clear()
    a, b = _cube("a"), _cube("b", 4.0)
    _pick(a, b)
    assert bpy.ops.allset.deformer(kind='SQUASH') == {'FINISHED'}
    handle = deformers.handle_of(b.modifiers[0])
    name = handle.name
    _pick(a)
    _ae_delete(a, a.modifiers[0].name)
    assert not a.modifiers and len(b.modifiers) == 1 and name in bpy.data.objects
    _pick(b)
    _ae_delete(b, b.modifiers[0].name)
    assert name not in bpy.data.objects


# --- into CVs and lattice points --------------------------------------------------------------------------------------

def _lattice():
    ob = bpy.data.objects.new("ffd1Lattice", bpy.data.lattices.new("ffd1LatticeShape"))
    bpy.context.scene.collection.objects.link(ob)
    return ob


def test_every_way_into_points_asks_the_same_rule():
    cases = {'EDIT_CURVE': (_curve, (lambda: bpy.ops.allset.nurbs_component(),
                                     lambda: bpy.ops.allset.mm_component(type='CV'),
                                     lambda: bpy.ops.allset.toggle_sel_mode())),
             'EDIT_LATTICE': (_lattice, (lambda: bpy.ops.allset.mm_component(type='LATTICE'),
                                         lambda: bpy.ops.allset.toggle_sel_mode()))}
    for mode, (make, routes) in cases.items():
        for i, route in enumerate(routes):
            _clear()
            ob = make()
            _pick(ob)
            assert route() == {'FINISHED'} and bpy.context.mode == mode, (mode, i)
            bpy.ops.object.mode_set(mode='OBJECT')
            ob.hide_viewport = True
            bpy.context.view_layer.update()
            bpy.context.view_layer.objects.active = ob
            assert route() == {'CANCELLED'} and bpy.context.mode == 'OBJECT', (mode, i, "hidden")


# --- blend shape weight keys ------------------------------------------------------------------------------------------

def _keyed(run):
    _clear()
    cube = _cube()
    cube.shape_key_add(name="Basis")
    kb = cube.data.shape_keys.key_blocks[cube.shape_key_add(name="smile").name]
    _pick(cube)
    for frame, value in ((1, 0.0), (10, 1.0), (20, 0.3)):
        bpy.context.scene.frame_set(frame)
        kb.value = value
        run(cube, kb)
    fc, = compat.id_fcurves(cube.data.shape_keys)
    return [(round(k.co.x, 4), round(k.co.y, 4), k.interpolation, k.handle_left_type, k.handle_right_type)
            for k in fc.keyframe_points]


def test_blend_shape_weight_keys_take_the_default_tangents():
    prefs = preferences.get(bpy.context)
    old = prefs.default_in_tangent, prefs.default_out_tangent
    try:
        for tangents in (('AUTO', 'AUTO'), ('LINEAR', 'LINEAR'), ('FLAT', 'STEPPED')):
            prefs.default_in_tangent, prefs.default_out_tangent = tangents
            menu = _keyed(lambda _ob, _kb: (channel_box.set_selected_channels(["bw:smile"]),
                                            bpy.ops.allset.cb_key_selected()))
            assert len(menu) == 3, menu
            assert menu == _keyed(lambda _ob, kb: cb_values.insert_key(kb, "value", -1)), tangents
            if tangents[1] == 'STEPPED':
                assert {k[2] for k in menu} == {'CONSTANT'}, menu
    finally:
        prefs.default_in_tangent, prefs.default_out_tangent = old
        bpy.context.scene.frame_set(1)
