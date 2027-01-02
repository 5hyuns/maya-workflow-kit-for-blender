"""One rule for where cluster1 Envelope puts the points, on a mesh, a curve, a NURBS surface and a lattice, whichever
way Envelope is given (Channel Box row, Attribute Editor field, setAttr long / short name, cluster -envelope, a key).

With f = Envelope x the point's weight a point takes f of the handle's move, f of the angle of its turn and
1 + (Scale - 1) x f of its scale, about the handle, like Maya. The points here are 1 from the handle on X and Y, so a
handle turned 40 degrees at Envelope 1.5 leaves the first one at 60 degrees: (0.5, 0.866025).

A cluster made by earlier versions keeps moving its points on straight lines (a mesh), and keeps 0..1 until Envelope
is given a value (a curve, surface or lattice)."""

import math
from importlib import import_module

import bpy
from mathutils import Matrix, Vector

import kit
import test_deformer_attrs_one_rule as da
import test_deformer_rows_more_one_rule as more

cb = import_module(kit.MODULE + ".ui.channel_box")
cb_inputs = import_module(kit.MODULE + ".ui.cb_inputs")
cb_keys = import_module(kit.MODULE + ".ui.cb_keys")
cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
compat = import_module(kit.MODULE + ".compat")
deformer_order = import_module(kit.MODULE + ".operators.deformer_order")
freeze = import_module(kit.MODULE + ".operators.freeze")
hook_envelope = import_module(kit.MODULE + ".operators.hook_envelope")
history = import_module(kit.MODULE + ".operators.history")

COS = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (-1.0, 0.0, 0.0), (0.0, -1.0, 0.0))
POINTS = ("curve", "surface", "lattice")
KINDS = ("mesh", "bezier", *POINTS)
VALUES = (1.5, -0.5, 2.0, 0.5, 0.0, 1.0)
# Envelope -> the first point (1, 0, 0) with the handle turned 40 degrees about Z
TURNED = {1.5: (0.5, 0.866025), -0.5: (0.939693, -0.342020), 2.0: (0.173648, 0.984808), 0.5: (0.939693, 0.342020),
          0.0: (1.0, 0.0), 1.0: (0.766044, 0.642788)}
# Envelope -> how far from the handle with the handle scaled 3
GROWN = {1.5: 4.0, -0.5: 0.0, 2.0: 5.0, 0.5: 2.0, 0.0: 1.0, 1.0: 3.0}


def _shape(kind, name="pCube1"):
    if kind == "mesh":
        me = bpy.data.meshes.new(name)
        me.from_pydata(COS, [], [(0, 1, 2, 3)])
        ob = bpy.data.objects.new(name, me)
    elif kind == "lattice":
        lat = bpy.data.lattices.new(name)
        lat.points_u, lat.points_v, lat.points_w = 2, 2, 1
        for p, co in zip(lat.points, COS, strict=True):
            p.co_deform = co
        ob = bpy.data.objects.new(name, lat)
    else:
        cu = bpy.data.curves.new(name, 'SURFACE' if kind == "surface" else 'CURVE')
        cu.dimensions = '3D'
        sp = cu.splines.new({"curve": 'NURBS', "bezier": 'BEZIER', "surface": 'NURBS'}[kind])
        if kind == "bezier":
            sp.bezier_points.add(3)
            for p, co in zip(sp.bezier_points, COS):
                p.handle_left_type = p.handle_right_type = 'FREE'
                p.co, p.handle_left, p.handle_right = co, Vector(co) * 0.5, Vector(co) * 2.0
        else:
            sp.points.add(3)
            for p, co in zip(sp.points, COS):
                p.co = (*co, 1.0)
            sp.order_u = 3
            sp.use_endpoint_u = True
        ob = bpy.data.objects.new(name, cu)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _cluster(kind, place=None):
    """(object, its cluster1, the handle) with the handle at the centre of the four points."""
    da._clean()
    ob = _shape(kind)
    if place is not None:
        ob.matrix_world = place
    da._pick(ob)
    assert bpy.ops.allset.cluster() == {'FINISHED'}
    da._pick(ob)
    return ob, ob.modifiers["cluster1"], bpy.data.objects["cluster1Handle"]


def _bake(ob):
    c = ob.copy()
    c.data = ob.data.copy()
    bpy.context.scene.collection.objects.link(c)
    with bpy.context.temp_override(object=c, active_object=c, selected_objects=[c]):
        for name in [m.name for m in c.modifiers]:
            assert bpy.ops.object.modifier_apply(modifier=name) == {'FINISHED'}, name
    return c


def _points(ob, handles=False):
    """World places of the deformed points (``handles``: the right handles of a Bezier curve)."""
    for _ in range(2):                                  # an update, and the one the kit's handler asks for
        bpy.context.view_layer.update()
    if ob.type == 'MESH':
        ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
        return [ob.matrix_world @ v.co for v in ev.data.vertices]
    c = _bake(ob)
    if ob.type == 'LATTICE':
        out = [c.matrix_world @ p.co_deform for p in c.data.points]
    else:
        sp = c.data.splines[0]
        cos = ([p.handle_right if handles else p.co for p in sp.bezier_points] if sp.type == 'BEZIER'
               else [Vector(p.co[:3]) for p in sp.points])
        out = [c.matrix_world @ co for co in cos]
    bpy.data.objects.remove(c)
    return out


def _is(got, want, what, tol=2e-5):
    for i, (g, w) in enumerate(zip(got, want, strict=True)):
        assert (g - Vector(w)).length < tol, (what, i, tuple(g), tuple(w))


def _turned(x, y):
    """The four points turned so that the first is at (x, y)."""
    return ((x, y, 0.0), (-y, x, 0.0), (-x, -y, 0.0), (y, -x, 0.0))


def test_a_moved_handle_from_every_entry():
    for kind in KINDS:
        for how in more._entries("cluster1", "envelope", "en"):
            ob, md, handle = _cluster(kind)
            handle.location += Vector((0.0, 2.0, 1.0))
            bpy.context.view_layer.update()
            for v in VALUES:
                more._entries("cluster1", "envelope", "en")[how](ob, md, v)
                assert abs(cmds.getAttr("cluster1.envelope") - v) < 1e-6, (kind, how, v)
                _is(_points(ob), [(x, y + 2.0 * v, z + v) for x, y, z in COS], (kind, how, v))
            more._raises(lambda: cmds.setAttr("cluster1.envelope", 2.5),
                         "setAttr: Cannot set the attribute 'cluster1.envelope' past its maximum value of 2.")
            assert abs(cmds.getAttr("cluster1.envelope") - 1.0) < 1e-6


def test_a_turned_handle_turns_by_envelope_times_the_angle():
    for kind in KINDS:
        for how in more._entries("cluster1", "envelope", "en"):
            ob, md, handle = _cluster(kind)
            handle.rotation_euler.z = math.radians(40.0)
            for v in VALUES:
                more._entries("cluster1", "envelope", "en")[how](ob, md, v)
                _is(_points(ob), _turned(*TURNED[v]), (kind, how, v))


def test_the_handle_turned_after_the_envelope():
    for kind in KINDS:
        ob, _md, handle = _cluster(kind)
        cmds.setAttr("cluster1.envelope", 1.5)
        handle.rotation_euler.z = math.radians(40.0)
        _is(_points(ob), _turned(*TURNED[1.5]), kind)
        handle.rotation_euler.z = 0.0
        _is(_points(ob), COS, (kind, "back"))
        cmds.setAttr("cluster1.envelope", 0.5)
        handle.rotation_euler.z = math.radians(40.0)
        _is(_points(ob), _turned(*TURNED[0.5]), (kind, 0.5))


def test_a_scaled_and_a_mirrored_handle():
    for kind in KINDS:
        ob, _md, handle = _cluster(kind)
        handle.scale = (3.0, 3.0, 3.0)
        for v in VALUES:
            cmds.setAttr("cluster1.envelope", v)
            _is(_points(ob), [Vector(c) * GROWN[v] for c in COS], (kind, v))
        # Scale X -1: 1 + (-1 - 1) x 0.25 = 0.5, not a half turn
        handle.scale = (-1.0, 1.0, 1.0)
        for v, x in ((0.25, 0.5), (0.5, 0.0), (1.0, -1.0), (1.5, -2.0)):
            cmds.setAttr("cluster1.envelope", v)
            _is(_points(ob), [(c[0] * x, c[1], 0.0) for c in COS], (kind, "Scale X -1", v))
        # Scale 0 at Envelope 0.5: half the size
        handle.scale = (0.0, 0.0, 0.0)
        cmds.setAttr("cluster1.envelope", 0.5)
        _is(_points(ob), [Vector(c) * 0.5 for c in COS], (kind, "Scale 0"))


def test_move_turn_and_scale_together_where_the_object_is():
    """Scale, then turn, then move, about the handle; the object is moved, turned and scaled itself, and the handle
    sits under a moved and turned group."""
    place = Matrix.LocRotScale(Vector((3.0, -2.0, 1.0)), Matrix.Rotation(math.radians(90.0), 3, 'X'),
                               Vector((2.0, 2.0, 2.0)))
    # the points in the world: 2 from (3, -2, 1) along X and Z
    for kind in KINDS:
        for group in (False, True):
            ob, _md, handle = _cluster(kind, place)
            _is(_points(ob), [(5.0, -2.0, 1.0), (3.0, -2.0, 3.0), (1.0, -2.0, 1.0), (3.0, -2.0, -1.0)], (kind, "rest"))
            if group:
                parent = bpy.data.objects.new("group1", None)
                bpy.context.scene.collection.objects.link(parent)
                bpy.context.view_layer.update()
                handle.parent = parent
                parent.location = (0.0, 4.0, 0.0)
            else:
                handle.location.y += 4.0
            handle.rotation_euler.y = math.radians(-60.0)
            handle.scale = (2.0, 1.0, 1.0)
            cmds.setAttr("cluster1.envelope", 1.5)
            # the move 6 along Y, the turn 90 degrees (X goes to Z, Z to -X), Scale X 2.5
            _is(_points(ob), [(3.0, 4.0, 6.0), (1.0, 4.0, 1.0), (3.0, 4.0, -4.0), (5.0, 4.0, 1.0)], (kind, group), 5e-5)


def test_the_weight_scales_the_angle_too():
    ob, _md, handle = _cluster("mesh")
    group = ob.vertex_groups["cluster1"]
    group.add([0, 1, 2, 3], 0.25, 'REPLACE')
    handle.rotation_euler.z = math.radians(40.0)
    for v, want in ((2.0, (0.939693, 0.342020)), (-2.0, (0.939693, -0.342020)), (1.0, (0.984808, 0.173648))):
        cmds.setAttr("cluster1.envelope", v)
        _is(_points(ob), _turned(*want), v)
    group.name = "weights"
    ob.modifiers["cluster1"].vertex_group = "weights"   # another name for the weights
    _is(_points(ob), _turned(0.984808, 0.173648), "renamed group")


def test_picked_cvs_and_bezier_handles():
    ob = _cluster("bezier")[0]
    bpy.data.objects["cluster1Handle"].rotation_euler.z = math.radians(40.0)
    cmds.setAttr("cluster1.envelope", 1.5)
    _is(_points(ob, True), [Vector(p) * 2.0 for p in _turned(*TURNED[1.5])], "Bezier handles")
    for kind in ("curve", "surface"):
        da._clean()
        ob = _shape(kind)
        da._pick(ob)
        for i, p in enumerate(ob.data.splines[0].points):
            p.select = i in (0, 2)
        bpy.ops.object.mode_set(mode='EDIT')
        assert bpy.ops.allset.cluster() == {'FINISHED'}
        bpy.data.objects["cluster1Handle"].location.z += 1.0
        cmds.setAttr("cluster1.envelope", 1.5)
        _is(_points(ob), [(1.0, 0.0, 1.5), (0.0, 1.0, 0.0), (-1.0, 0.0, 1.5), (0.0, -1.0, 0.0)], kind)


def test_one_handle_on_a_mesh_and_a_curve():
    da._clean()
    obs = [_shape("mesh", "pCube1"), _shape("curve", "curve1")]
    da._pick(*obs)
    made = cmds.cluster(envelope=1.5)
    assert made == ["cluster1", "cluster1Handle"], made
    bpy.data.objects["cluster1Handle"].rotation_euler.z = math.radians(40.0)
    assert abs(cmds.getAttr("cluster1.envelope") - 1.5) < 1e-6
    for ob in obs:
        _is(_points(ob), _turned(*TURNED[1.5]), ob.name)


def test_keys_move_the_points():
    for kind in KINDS:
        for how in ("Channel Box Key Selected", "setKeyframe"):
            for a in list(bpy.data.actions):
                bpy.data.actions.remove(a)
            ob, md, handle = _cluster(kind)
            handle.rotation_euler.z = math.radians(40.0)
            scene = bpy.context.scene
            for frame, v in ((1, 1.0), (10, 0.5), (20, 1.5)):
                scene.frame_set(frame)
                cmds.setAttr("cluster1.envelope", v)
                if how == "setKeyframe":
                    assert cmds.setKeyframe("cluster1.envelope") == 1
                else:
                    ch = cb_keys.input_key(md.type, cb_inputs._nth_of_type(ob, md), "maya:envelope")
                    cb.set_open(ob, cb.mod_node(md))
                    cb.set_selected_channels([ch])
                    assert bpy.ops.allset.cb_key_selected() & {'FINISHED'}
            fc = compat.id_fcurve_collection(handle).find('["allset_envelope"]')
            assert [(k.co.x, round(k.co.y, 5)) for k in fc.keyframe_points] == [(1, 1.0), (10, 0.5), (20, 1.5)]
            for frame, v in ((20, 1.5), (1, 1.0), (10, 0.5)):
                scene.frame_set(frame)
                _is(_points(ob), _turned(*TURNED[v]), (kind, how, frame))
            scene.frame_set(1)


def test_the_node_is_one_node():
    for kind in POINTS:
        ob, md, handle = _cluster(kind)
        cmds.setAttr("cluster1.envelope", 1.5)
        handle.rotation_euler.z = math.radians(40.0)
        want = _turned(*TURNED[1.5])
        _is(_points(ob), want, kind)
        assert [m.name for m in cb_inputs._inputs(ob)] == ["cluster1"], kind
        da._pick(ob)
        assert bpy.ops.allset.cluster() == {'FINISHED'}
        assert [m.name for m in ob.modifiers] == ["cluster1", "cluster1Envelope", "cluster2", "cluster2Envelope"], kind
        deformer_order.reorder_deformers(ob, "cluster1", "cluster2")
        assert [m.name for m in ob.modifiers] == ["cluster2", "cluster2Envelope", "cluster1", "cluster1Envelope"], kind
        _is(_points(ob), want, (kind, "reordered"))
        md = ob.modifiers["cluster1"]
        md.show_viewport = False                        # the node off
        bpy.context.view_layer.update()
        assert not ob.modifiers["cluster1Envelope"].show_viewport, kind
        md.show_viewport = True
        _is(_points(ob), want, (kind, "on again"))
        history.remove_nodes(bpy.context.scene, [(ob, md)])
        assert [m.name for m in ob.modifiers] == ["cluster2", "cluster2Envelope"], kind
        assert not [fc for fc in ob.animation_data.drivers if '"cluster1"' in fc.data_path], kind
        assert "cluster1Handle" not in bpy.data.objects, kind
        _is(_points(ob), COS, (kind, "deleted"))


def test_freeze_and_delete_history_keep_the_points():
    for kind in KINDS:
        place = Matrix.LocRotScale(Vector((1.0, 0.0, 0.0)), None, Vector((2.0, 2.0, 2.0)))
        ob, _md, handle = _cluster(kind, place)
        cmds.setAttr("cluster1.envelope", 1.5)
        handle.rotation_euler.z = math.radians(40.0)
        want = [(1.0 + 2.0 * x, 2.0 * y, 0.0) for x, y, _z in _turned(*TURNED[1.5])]
        _is(_points(ob), want, kind)
        da._pick(ob)
        assert bpy.ops.allset.freeze_transform() == {'FINISHED'}
        _is(_points(ob), want, (kind, "Freeze Transformations"), 5e-5)
        da._pick(ob)
        assert bpy.ops.allset.delete_history() == {'FINISHED'}
        assert len(ob.modifiers) == 0, (kind, ob.modifiers[:])
        _is(_points(ob), want, (kind, "Delete History"), 5e-5)


def test_a_curve_needs_no_kit_for_an_unturned_handle():
    """Envelope 0..1 with the handle moved or scaled, and Envelope 1 whatever the handle does, is the Hook's own work:
    nothing is written while the handle moves."""
    ob, _md, handle = _cluster("curve")
    post = ob.modifiers["cluster1Envelope"]
    cmds.setAttr("cluster1.envelope", 0.5)
    handle.location.z += 1.0
    handle.scale = (2.0, 1.0, 1.0)
    bpy.context.view_layer.update()
    assert post.strength == 0.0
    cmds.setAttr("cluster1.envelope", 1.0)
    handle.rotation_euler.z = 1.0
    bpy.context.view_layer.update()
    assert post.strength == 0.0 and abs(ob.modifiers["cluster1"].strength - 1.0) < 1e-6


def test_clusters_of_earlier_versions():
    # a mesh cluster with the straight-line group keeps it, also after Envelope is given a value
    ob, md, handle = _cluster("mesh")
    for m in hook_envelope.parts(md):
        ob.modifiers.remove(m)
    ob.animation_data_clear()
    rest = ob.modifiers.new("cluster1Rest", 'NODES')
    rest.node_group = hook_envelope.rest_group()
    post = ob.modifiers.new("cluster1Envelope", 'NODES')
    post.node_group = hook_envelope.group()
    hook_envelope._drive_input(post, "Envelope", -1, "", envelope=(handle, '["allset_envelope"]'))
    deformer_order.tidy(ob)
    handle.rotation_euler.z = math.radians(40.0)
    for v, want in ((0.5, (0.883022, 0.321394)), (1.0, TURNED[1.0]), (1.5, (0.649067, 0.964181))):
        cmds.setAttr("cluster1.envelope", v)
        _is(_points(ob), _turned(*want), ("straight lines", v))
    assert ob.modifiers["cluster1Envelope"].node_group.name == hook_envelope.GROUP
    # a curve cluster with only its Hook: as it was until Envelope is given a value
    for kind in POINTS:
        ob, md, handle = _cluster(kind)
        ob.modifiers.remove(ob.modifiers["cluster1Envelope"])
        ob.animation_data_clear()
        del handle[hook_envelope.PROP]
        md.strength = 0.5
        handle.rotation_euler.z = math.radians(40.0)
        assert abs(cmds.getAttr("cluster1.envelope") - 0.5) < 1e-6
        _is(_points(ob), _turned(0.883022, 0.321394), kind)
        assert [m.name for m in ob.modifiers] == ["cluster1"], kind
        cmds.setAttr("cluster1.envelope", 1.5)
        _is(_points(ob), _turned(*TURNED[1.5]), (kind, 1.5))


def test_maya_mode_switched_on_again():
    """What was turned while Maya mode was off is right as soon as the mode is on."""
    switch = import_module(kit.MODULE + ".switch")
    for kind in KINDS:
        ob, _md, handle = _cluster(kind)
        cmds.setAttr("cluster1.envelope", 0.5)
        handle.rotation_euler.z = math.radians(120.0)
        _is(_points(ob), _turned(0.5, 0.866025), kind)
        switch.unregister_mode()
        try:
            handle.rotation_euler.z = math.radians(60.0)
            bpy.context.view_layer.update()
        finally:
            switch.register_mode()
        _is(_points(ob), _turned(0.866025, 0.5), (kind, "on again"))


def test_a_cluster_renamed_in_the_modifier_panel():
    for kind in POINTS:
        ob, md, handle = _cluster(kind)
        cmds.setAttr("cluster1.envelope", 0.5)
        md.name = "bow"
        handle.rotation_euler.z = math.radians(120.0)
        _is(_points(ob), _turned(0.5, 0.866025), kind)
        assert [m.name for m in ob.modifiers] == ["bow", "bowEnvelope"], (kind, [m.name for m in ob.modifiers])
        md.name = "cluster7"
        handle.rotation_euler.z = math.radians(60.0)
        _is(_points(ob), _turned(0.866025, 0.5), kind)
        assert [m.name for m in ob.modifiers] == ["cluster7", "cluster7Envelope"], kind


def test_other_points_assigned_to_the_hook():
    for kind in POINTS:
        ob, md, handle = _cluster(kind)
        cmds.setAttr("cluster1.envelope", 0.5)
        for picked in ([0, 1], [1, 2]):
            md.vertex_indices_set(picked)
            ob.update_tag()
            handle.location.z += 2.0
            _points(ob)
            assert tuple(ob.modifiers["cluster1Envelope"].vertex_indices) == tuple(picked), (kind, picked)
