# SPDX-License-Identifier: GPL-3.0-or-later
"""Point keys and blend shapes of an object that isn't at the origin: Freeze Transformations, Center Pivot, Separate and
Combine keep what it looks like on every frame, and Combine keeps the vertex keys of every mesh."""

from importlib import import_module

import bmesh
import bpy
from mathutils import Matrix, Vector

import kit

guard = import_module(kit.MODULE + ".operators.point_key_guard")
tangents = import_module(kit.MODULE + ".operators.maya_tangents")

FRAMES = (1, 4, 7, 10)


def _fresh():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.data.orphans_purge(do_recursive=True)
    bpy.context.scene.frame_set(1)


def _place(ob, at=(5, 2, 1), turn=(0.3, 0.2, 0.5), scale=(2, 1, 1)):
    ob.location, ob.rotation_euler, ob.scale = at, turn, scale


def _key(data, path, value, frames=(1, 10)):
    for k, frame in enumerate(frames):
        point = data.path_resolve(path)
        for axis in range(3):
            point[axis] += k * value[axis]
        data.keyframe_insert(path, frame=frame)


def _grid(name="cloth", n=3, offset=(0.4, 0, 0), key=True):
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=n, y_subdivisions=n, size=2)
    ob = bpy.context.active_object
    ob.name = ob.data.name = name
    ob.data.transform(Matrix.Translation(offset))      # off centre, so Center Pivot moves it
    if key:
        for i, v in enumerate(ob.data.vertices):
            _key(ob.data, f"vertices[{i}].co", (0.1 * i, -0.2, 1 + v.co.x))
        ob.data.update_tag()
    bpy.context.view_layer.update()
    return ob


def _points(ob):
    data = ob.data
    if ob.type == 'MESH':
        local = [v.co for v in data.vertices]
    elif ob.type == 'LATTICE':
        local = [p.co_deform for p in data.points]
    else:
        local = [Vector(q[:3]) for s in data.splines for p in s.bezier_points
                 for q in (p.co, p.handle_left, p.handle_right)]
        local += [Vector(p.co[:3]) for s in data.splines for p in s.points]
    return [ob.matrix_world @ Vector(co) for co in local]


def _film(*obs):
    out = []
    for frame in FRAMES:
        bpy.context.scene.frame_set(frame)
        out.append([p.copy() for ob in obs for p in _points(ob)])
    bpy.context.scene.frame_set(1)
    return out


def _same(before, after, what):
    for frame, a, b in zip(FRAMES, before, after):
        assert len(a) == len(b), (what, len(a), len(b))
        rest = list(b)
        for p in a:             # by place: a command may reorder the points
            q = min(rest, key=lambda r: (r - p).length)
            assert (q - p).length < 2e-3, f"{what}, frame {frame}: a point is {(q - p).length:.3f} away"
            rest.remove(q)


def _select(*obs):
    for ob in bpy.data.objects:
        ob.select_set(ob in obs)
    bpy.context.view_layer.objects.active = obs[-1]
    bpy.context.view_layer.update()


def test_freeze_and_center_pivot():
    for turn in ((0, 0, 0), (0.3, 0.2, 0.5)):
        for command in (bpy.ops.allset.freeze_transform, bpy.ops.allset.center_pivot):
            _fresh()
            ob = _grid()
            _place(ob, turn=turn)
            _select(ob)
            before = _film(ob)
            place = ob.data.vertices[0].co.copy()
            assert command() == {'FINISHED'}
            assert (ob.data.vertices[0].co - place).length > 0.1, "the command moved no points"
            _same(before, _film(ob), (command.idname(), turn))


def test_a_vertex_keyed_on_one_axis():
    _fresh()
    ob = _grid(key=False)
    ob.data.keyframe_insert("vertices[2].co", index=2, frame=1)
    ob.data.vertices[2].co.z = 2
    ob.data.keyframe_insert("vertices[2].co", index=2, frame=10)
    _place(ob)
    _select(ob)
    before = _film(ob)
    assert bpy.ops.allset.freeze_transform() == {'FINISHED'}
    _same(before, _film(ob), "one axis")


def test_curves_and_lattices():
    for add in (bpy.ops.curve.primitive_bezier_curve_add, bpy.ops.curve.primitive_nurbs_path_add,
                lambda: bpy.ops.object.add(type='LATTICE')):
        _fresh()
        add()
        ob = bpy.context.active_object
        data = ob.data
        if ob.type == 'LATTICE':
            paths = ["points[1].co_deform"]
        elif data.splines[0].bezier_points:
            paths = [f"splines[0].bezier_points[1].{n}" for n in ("co", "handle_left", "handle_right")]
        else:
            paths = ["splines[0].points[2].co"]
        for path in paths:
            _key(data, path, (0.2, 0.5, 1))
        _place(ob)
        _select(ob)
        before = _film(ob)
        assert bpy.ops.allset.freeze_transform() == {'FINISHED'}
        _same(before, _film(ob), ob.type)


def test_a_shared_action_stays_with_the_other_mesh():
    _fresh()
    ob = _grid()
    twin = bpy.data.objects.new("twin", ob.data.copy())
    bpy.context.scene.collection.objects.link(twin)
    twin.data.animation_data.action = ob.data.animation_data.action
    twin.data.animation_data.action_slot = ob.data.animation_data.action_slot
    _place(ob)
    _select(ob)
    before = _film(ob, twin)
    assert bpy.ops.allset.freeze_transform() == {'FINISHED'}
    _same(before, _film(ob, twin), "shared action")


def test_combine_keeps_the_vertex_keys_of_every_mesh():
    for keyed in ((True, True), (True, False), (False, True)):
        for copy in (False, True):
            _fresh()
            a = _grid("a", key=keyed[0])
            if copy:            # a duplicate carries the same own numbers
                guard.number_vertices(a.data)
                b = a.copy()
                b.data = a.data.copy()
                bpy.context.scene.collection.objects.link(b)
            else:
                b = _grid("b", 4, key=keyed[1])
            _place(a)
            _place(b, (-4, 1, 0), (0, 0.7, 0), (1, 1, 1.5))
            _select(a, b)
            before = _film(a, b)
            assert bpy.ops.allset.combine() == {'FINISHED'}
            ob = bpy.context.view_layer.objects.active
            assert len([o for o in bpy.data.objects if o.type == 'MESH']) == 1
            _same(before, _film(ob), ("combine", keyed, copy))
            assert not guard.stale(ob.data) and not any(fc.mute for fc in guard.vertex_curves(ob.data))


def test_combine_leaves_a_shared_mesh_alone():
    _fresh()
    a, b = _grid("a"), _grid("b", 4)
    other = bpy.data.objects.new("other", a.data)
    bpy.context.scene.collection.objects.link(other)
    _place(a)
    _select(a, b)
    before = _film(other)
    assert bpy.ops.allset.combine() == {'FINISHED'}
    _same(before, _film(other), "the other object of the mesh")


def test_separate():
    _fresh()
    a, b = _grid("a"), _grid("b", 4)
    _place(a)
    _place(b, (-4, 1, 0))
    _select(a, b)
    assert bpy.ops.allset.combine() == {'FINISHED'}
    ob = bpy.context.view_layer.objects.active
    _place(ob, (1, 2, 3))
    _select(ob)
    before = _film(ob)
    assert bpy.ops.allset.separate() == {'FINISHED'}
    pieces = [o for o in bpy.data.objects if o.type == 'MESH']
    assert len(pieces) == 2
    _same(before, _film(*pieces), "separate")


def test_tangents_go_with_the_curves():
    """What the kit notes about a curve's tangents is found again after the vertices got other numbers."""
    _fresh()
    ob = _grid()
    guard.number_vertices(ob.data)
    ob.data[guard.COUNT] = len(ob.data.vertices)
    act = ob.data.animation_data.action
    act[tangents.PROP] = {"vertices[5].co|2": {"f": [1.0, 10.0], "t": "FFLL"}, "vertices[0].co|2":
                          {"f": [1.0, 10.0], "t": "LLLL"}}
    _select(ob)
    bpy.ops.object.mode_set(mode='EDIT')
    bm = bmesh.from_edit_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=bm.verts[:2], context='VERTS')
    bmesh.update_edit_mesh(ob.data)
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.view_layer.update()
    stored = ob.data.animation_data.action[tangents.PROP].to_dict()
    assert stored["vertices[3].co|2"]["t"] == "FFLL", stored
    assert "vertices[5].co|2" not in stored and "vertices[0].co|2" not in stored, stored


def test_blend_shapes_through_combine():
    _fresh()
    obs = []
    for name, at in (("a", (5, 2, 1)), ("b", (-3, 0, 2))):
        ob = _grid(name, key=False)
        ob.shape_key_add(name="Basis")
        for p in ob.shape_key_add(name="up").data:
            p.co.z += 1 + p.co.x
        _place(ob, at)
        obs.append(ob)
    _select(*obs)

    def shapes(*objects):
        return [[ob.matrix_world @ p.co for ob in objects for p in ob.data.shape_keys.key_blocks[k].data]
                for k in ("Basis", "up")]
    before = shapes(*obs)
    assert bpy.ops.allset.combine() == {'FINISHED'}
    bpy.context.view_layer.update()
    _same(before, shapes(bpy.context.view_layer.objects.active), "blend shapes")
