"""One rule per deformer node: it goes with its handle or lattice whichever command deletes that, one Cluster
takes every picked object, Delete History keeps a curve's deformed shape, Blend Shape > Remove takes the picked targets off the
base, a soft modification's radius is a distance in the world."""

from importlib import import_module

import bpy
from mathutils import Vector

import kit

history = import_module(kit.MODULE + ".operators.history")
compat = import_module(kit.MODULE + ".compat")


def _clear():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.context.view_layer.update()


def _select(*obs):
    for ob in bpy.context.view_layer.objects:
        ob.select_set(ob in obs)
    bpy.context.view_layer.objects.active = obs[-1]
    bpy.context.view_layer.update()


def _world(ob):
    """World positions of the shown shape's vertices (a curve: along it)."""
    bpy.context.view_layer.update()
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    try:
        return [ev.matrix_world @ v.co for v in me.vertices]
    finally:
        ev.to_mesh_clear()


def _far(a, b):
    assert len(a) == len(b), (len(a), len(b))
    return max((p - q).length for p, q in zip(a, b))


def _cube(x=0.0):
    bpy.ops.mesh.primitive_cube_add(size=2, location=(x, 0, 0))
    return bpy.context.object


MAKE = {"cluster": lambda: bpy.ops.allset.cluster(), "softMod": lambda: bpy.ops.allset.soft_mod(),
        "lattice": lambda: bpy.ops.allset.deformer(kind='LATTICE'),
        "bend": lambda: bpy.ops.allset.deformer(kind='BEND'),
        "twist": lambda: bpy.ops.allset.deformer(kind='TWIST')}


def _made(kind, ob):
    """The handle / lattice of a new ``kind`` on ``ob``."""
    _select(ob)
    assert MAKE[kind]() == {'FINISHED'}, kind
    return bpy.context.view_layer.objects.active


def _bent(ob, handle, kind):
    """Pose ``handle`` so that ``ob`` changes."""
    if kind == "lattice":
        for p in handle.data.points[-2:]:
            p.co_deform += Vector((0.5, 0.3, 0.4))
    if kind in ("bend", "twist"):
        md = next(m for m in ob.modifiers if m.type == 'NODES')
        wire = import_module(kit.MODULE + ".operators.wire_deformer")
        wire.set_(md, "Curvature" if kind == "bend" else "End Angle", 1.0)
    handle.location += Vector((0.3, 0.2, 0.5))
    bpy.context.view_layer.update()


# --- the handle deleted -----------------------------------------------------------------------------------------------

def test_a_deleted_handle_takes_its_node():
    for kind in MAKE:
        _clear()
        ob = _cube()
        rest = _world(ob)
        handle = _made(kind, ob)
        _bent(ob, handle, kind)
        assert _far(_world(ob), rest) > 1e-3, kind
        md = next(m for m in ob.modifiers)
        ob.keyframe_insert(f'modifiers["{md.name}"].show_viewport', frame=1)
        assert history.release_handles(bpy.context.scene, [handle]) == 1, kind
        assert handle.name in bpy.data.objects, "the caller deletes the handle"
        bpy.data.objects.remove(handle)
        assert not ob.modifiers and not ob.vertex_groups, kind
        assert ob.animation_data is None or not list(compat.id_fcurves(ob)), kind
        assert _far(_world(ob), rest) < 1e-5, kind


def test_delete_all_lattices_takes_the_ffd():
    _clear()
    ob = _cube()
    rest = _world(ob)
    lattice = _made("lattice", ob)
    _bent(ob, lattice, "lattice")
    assert bpy.ops.allset.delete_by_type(type='LATTICES', all=True) == {'FINISHED'}
    assert not ob.modifiers and not [o for o in bpy.data.objects if o.type == 'LATTICE']
    assert _far(_world(ob), rest) < 1e-5


def test_an_object_of_its_own_keeps_the_others_nodes():
    _clear()
    a, b = _cube(), _cube(5.0)
    keep, gone = _made("cluster", a), _made("cluster", b)
    assert history.release_handles(bpy.context.scene, [gone]) == 1
    hooks = [m for m in a.modifiers if m.type == 'HOOK']         # a cluster on a mesh: its Envelope modifiers too
    assert len(hooks) == 1 and hooks[0].object == keep and not b.modifiers, [m.name for m in b.modifiers]


# --- one cluster ------------------------------------------------------------------------------------------------------

def test_one_cluster_for_every_object():
    _clear()
    a, b = _cube(), _cube(3.0)
    _select(a, b)
    before = len(bpy.data.objects)
    assert bpy.ops.allset.cluster() == {'FINISHED'}
    handle = bpy.context.view_layer.objects.active
    assert len(bpy.data.objects) == before + 1
    assert [m.name for m in a.modifiers] == [m.name for m in b.modifiers]
    assert a.modifiers["cluster1"].object == handle
    assert b.modifiers["cluster1"].object == handle and (handle.location - Vector((1.5, 0, 0))).length < 1e-5
    was = _world(a) + _world(b)
    handle.location.z += 1.0
    assert all(((q - p) - Vector((0, 0, 1))).length < 1e-5 for p, q in zip(was, _world(a) + _world(b)))


def test_a_cluster_on_picked_points_of_two_meshes():
    _clear()
    a, b = _cube(), _cube(3.0)
    for ob in (a, b):
        for seq in (ob.data.polygons, ob.data.edges):
            for x in seq:
                x.select = False
        for v in ob.data.vertices:
            v.select = v.index == 0
    _select(a, b)
    bpy.context.scene.tool_settings.mesh_select_mode = (True, False, False)
    bpy.ops.object.mode_set(mode='EDIT')
    assert bpy.ops.allset.cluster() == {'FINISHED'}
    handle = bpy.context.view_layer.objects.active
    was = [_world(a), _world(b)]
    handle.location.z += 1.0
    for ob, old in zip((a, b), was):
        assert [i for i, (p, q) in enumerate(zip(old, _world(ob))) if (p - q).length > 1e-5] == [0], ob.name


# --- Delete History on a curve ----------------------------------------------------------------------------------------

def _curve(kind):
    data = bpy.data.curves.new("curve1", 'CURVE')
    data.dimensions = '3D'
    sp = data.splines.new(kind)
    cos = [(0, 0, 0), (0.4, 0, 1), (0, 0, 2), (0.4, 0, 3)]
    if kind == 'BEZIER':
        sp.bezier_points.add(3)
        for p, co in zip(sp.bezier_points, cos):
            p.handle_left_type = p.handle_right_type = 'FREE'
            p.co, p.handle_left, p.handle_right = co, Vector(co) - Vector((0, 0, 0.2)), Vector(co) + Vector((0, 0, 0.3))
    else:
        sp.points.add(3)
        for p, co in zip(sp.points, cos):
            p.co = (*co, 1.0)
        sp.order_u, sp.use_endpoint_u = 4, True
    ob = bpy.data.objects.new("curve1", data)
    bpy.context.collection.objects.link(ob)
    return ob


def test_delete_history_keeps_a_curve_s_shape():
    for spline in ('NURBS', 'BEZIER'):
        for kind in ("cluster", "bend", "twist", "lattice"):
            _clear()
            ob = _curve(spline)
            rest = _world(ob)
            handle = _made(kind, ob)
            name = handle.name
            _bent(ob, handle, kind)
            shape = _world(ob)
            assert _far(shape, rest) > 1e-3, (spline, kind)
            _select(ob)
            assert bpy.ops.allset.delete_history() == {'FINISHED'}
            assert not ob.modifiers and name not in bpy.data.objects, (spline, kind)
            assert _far(_world(ob), shape) < 1e-4, (spline, kind)


# --- Blend Shape > Remove ---------------------------------------------------------------------------------------------

def test_blend_shape_remove_needs_target_and_base():
    def scene():
        _clear()
        t1, t2, base = _cube(3.0), _cube(6.0), _cube()
        t1.name, t2.name, base.name = "t1", "t2", "base"
        _select(t1, t2, base)
        assert bpy.ops.allset.blend_shape() == {'FINISHED'}
        return t1, t2, base

    def left(base):
        return [kb.name for kb in base.data.shape_keys.key_blocks][1:]
    for pick, want in (((2,), ["t1", "t2"]), ((0,), ["t1", "t2"]), ((0, 2), ["t2"]), ((1, 2), ["t1"])):
        obs = scene()
        obs[2].data.shape_keys.key_blocks["t1"].keyframe_insert("value", frame=1)
        _select(*[obs[i] for i in pick])
        res = bpy.ops.allset.blend_shape_remove()
        assert res == ({'FINISHED'} if len(pick) == 2 else {'CANCELLED'}), pick
        assert left(obs[2]) == want, pick
        curves = compat.id_fcurve_collection(obs[2].data.shape_keys)
        assert len(curves or ()) == ("t1" in want), pick


# --- Soft Modification ------------------------------------------------------------------------------------------------

def test_soft_mod_radius_is_a_world_distance():
    _clear()
    scale = Vector((2.0, 0.5, 1.0))
    places = [Vector(p) for p in ((0, 0, 0), (3, 0, 0), (0, 3, 0), (6, 0, 0), (0, 6, 0))]
    me = bpy.data.meshes.new("points")
    me.from_pydata([tuple(c / s for c, s in zip(p, scale)) for p in places], [], [(0, 1, 2), (0, 3, 4)])
    ob = bpy.data.objects.new("points", me)
    bpy.context.collection.objects.link(ob)
    ob.scale = scale
    handle = _made("softMod", ob)
    handle.location.z += 1.0
    up = [p.z for p in _world(ob)]
    assert abs(up[0] - 1.0) < 1e-4 and up[1] > 0.05 and abs(up[1] - up[2]) < 1e-4, up
    assert abs(up[3]) < 1e-5 and abs(up[4]) < 1e-5, up
