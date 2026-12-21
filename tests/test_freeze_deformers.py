"""Freeze Transformations and Center Pivot on a deformed mesh keep its points where they are in the world, with the
deformer's handle at rest or moved, and a handle moved afterwards still moves them by the same amount."""

import bpy
from mathutils import Vector

import kit  # noqa: F401

DEFORMERS = ("cluster", "softMod", "lattice", "wrap")
COMMANDS = ("freeze", "center pivot")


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


def _world_points(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        return [ev.matrix_world @ v.co for v in me.vertices]
    finally:
        ev.to_mesh_clear()


def _deformed(kind, posed):
    """A transformed mesh whose points are off its pivot, with deformer ``kind``; ``posed``: its handle is moved."""
    _clear()
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=6, y_subdivisions=6, size=2.0)
    ob = bpy.context.active_object
    ob.name = "pPlane1"
    for v in ob.data.vertices:
        v.co += Vector((0.5, 0.25, 0.1))
    ob.location, ob.rotation_euler = (2.0, 1.0, 0.5), (0.2, 0.3, 0.6)
    ob.scale = (1.5, 0.8, 1.2)
    bpy.context.view_layer.update()
    if kind == "wrap":
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, radius=3.0, location=(2.0, 1.0, 0.5))
        driver = bpy.context.active_object
        _select(ob, driver)
        assert bpy.ops.allset.deformer(kind='WRAP') == {'FINISHED'}
    else:
        _select(ob)
        run = {"cluster": bpy.ops.allset.cluster, "softMod": bpy.ops.allset.soft_mod,
               "lattice": lambda: bpy.ops.allset.deformer(kind='LATTICE')}[kind]
        assert run() == {'FINISHED'}
        driver = bpy.context.active_object
    assert driver != ob and ob.modifiers, kind
    if posed:
        driver.location += Vector((0.3, -0.2, 0.7))
        bpy.context.view_layer.update()
    return ob


def _run(ob, command):
    _select(ob)
    run = bpy.ops.allset.freeze_transform if command == "freeze" else bpy.ops.allset.center_pivot
    assert run() == {'FINISHED'}
    bpy.context.view_layer.update()


def _far(a, b):
    assert len(a) == len(b)
    return max((p - q).length for p, q in zip(a, b))


def test_points_stay_in_the_world():
    for kind in DEFORMERS:
        for posed in (False, True):
            for command in COMMANDS:
                ob = _deformed(kind, posed)
                before = _world_points(ob)
                _run(ob, command)
                far = _far(_world_points(ob), before)
                assert far < 1e-4, (kind, posed, command, far)


def test_a_soft_mod_with_its_radius_in_the_mesh_s_space():
    """Files from earlier versions: the radius follows the object's scale."""
    for command in COMMANDS:
        ob = _deformed("softMod", True)
        md = next(md for md in ob.modifiers if md.type == 'HOOK')
        md.use_falloff_uniform = False
        md.falloff_radius = 1.0
        ob.scale = (1.5, 1.5, 1.5)
        bpy.context.view_layer.update()
        before = _world_points(ob)
        _run(ob, command)
        assert not md.use_falloff_uniform
        far = _far(_world_points(ob), before)
        assert far < 1e-4, (command, far)


def test_the_handle_still_moves_the_same_points():
    for kind in DEFORMERS:
        for command in COMMANDS:
            want = _world_points(_deformed(kind, True))
            ob = _deformed(kind, False)
            driver = next(md for md in ob.modifiers if md.type == 'HOOK').object
            _run(ob, command)
            driver.location += Vector((0.3, -0.2, 0.7))
            bpy.context.view_layer.update()
            far = _far(_world_points(ob), want)
            assert far < 1e-4, (kind, command, far)
