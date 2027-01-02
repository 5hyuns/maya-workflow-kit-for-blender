"""Reset Transformations takes back what the pivot moves took out of the points, like Maya: the points (and a group's
child) are back where they were before the pivot moved and the object turned, whichever came first, from every entry of
the command. The pivot goes back to the parent's origin and Translate / Rotate / Scale read 0 / 0 / 1.

The pivot goes to (2, 0, 0) in the world; the turn is 80 degrees about Z, the scale (2, 1, 0.5)."""

import math
from importlib import import_module

import bpy
from mathutils import Matrix, Vector

import kit
import test_cluster_envelope_points_one_rule as t
import test_deformer_attrs_one_rule as da
import test_deformer_rows_more_one_rule as more
import test_handle_pivot_one_rule as h

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
freeze = import_module(kit.MODULE + ".operators.freeze")
pivot = import_module(kit.MODULE + ".operators.pivot")

CUBE = ((-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 2))


def _turn(ob):
    ob.rotation_euler.z += math.radians(80.0)
    bpy.context.view_layer.update()


def _all(ob):
    ob.location += Vector((0.5, -1.0, 0.25))
    ob.scale = (2.0, 1.0, 0.5)
    _turn(ob)


def _pivot(ob, at=h.NEW):
    pivot.match_pivot(ob, at)
    bpy.context.view_layer.update()


def _drag(ob):
    h._handle_drag(ob)
    bpy.context.view_layer.update()


def _blender_drag(ob):
    """(In pivot mode Blender keeps the points and the children where they are.)"""
    back = Matrix.Translation(-(ob.matrix_world.inverted() @ h.NEW))
    if ob.data is not None:
        ob.data.transform(back)
    for child in ob.children:
        child.matrix_parent_inverse = back @ child.matrix_parent_inverse
    h._blender_drag(ob)
    bpy.context.view_layer.update()


def _bake(ob):
    ob[pivot.PROP] = tuple(Matrix.Rotation(0.5, 3, 'X').to_quaternion())
    pivot.bake_pivot(ob)
    bpy.context.view_layer.update()


ORDERS = {
    "pivot, turn": (_pivot, _turn),
    "turn, pivot": (_turn, _pivot),
    "turn, pivot (D)": (_turn, _drag),
    "turn, pivot (Blender's move)": (_turn, _blender_drag),
    "move + turn + scale, pivot": (_all, _pivot),
    "turn, pivot, turn, pivot": (_turn, _pivot, _turn, lambda ob: _pivot(ob, (0.0, 3.0, 1.0))),
    "turn, pivot, scale, Reset Pivot": (_turn, _pivot, _all, lambda ob: pivot.reset_pivot(ob)),
}
ENTRIES = {
    "Reset Transformations": lambda ob: bpy.ops.allset.reset_transform(),
    "Modify > Reset Transformations": lambda ob: bpy.ops.allset.menu_item(item="Modify/Reset Transformations"),
    "makeIdentity": lambda ob: cmds.makeIdentity(ob.name),
}


def _cube():
    da._clean()
    me = bpy.data.meshes.new("pCube1")
    me.from_pydata(CUBE, [], [(0, 1, 2, 3)])
    ob = bpy.data.objects.new("pCube1", me)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    return ob, lambda: [ob.matrix_world @ v.co for v in ob.data.vertices]


def _group():
    child, points = _cube()
    group = bpy.data.objects.new("group1", None)
    bpy.context.scene.collection.objects.link(group)
    child.parent = group
    bpy.context.view_layer.update()
    return group, points


def _cluster(kind, env):
    def make():
        ob, _md, handle = t._cluster(kind)
        cmds.setAttr("cluster1.envelope", env)
        return handle, lambda: t._points(ob)
    return make


def _soft_mod():
    ob, _md = da._scene("softMod")
    handle = bpy.data.objects["softMod1Handle"]
    return handle, lambda: more._points(ob)


SHAPES = {
    "cube": _cube,
    "group with a child": _group,
    "cluster on a mesh": _cluster("mesh", 1.0),
    "cluster on a mesh, Envelope 0.5": _cluster("mesh", 0.5),
    "cluster on a curve": _cluster("curve", 1.0),
    "cluster on a curve, Envelope 0.5": _cluster("curve", 0.5),
    "cluster on a lattice, Envelope 1.5": _cluster("lattice", 1.5),
    "softMod": _soft_mod,
}


def _close(got, want, what):
    far = max((Vector(a) - Vector(b)).length for a, b in zip(got, want, strict=True))
    assert far < 3e-5, (what, round(far, 4), [tuple(round(c, 3) for c in p) for p in got])


def test_the_points_are_back_whatever_the_order():
    for shape, make in SHAPES.items():
        for order, steps in ORDERS.items():
            for how, reset in ENTRIES.items():
                node, points = make()
                at = node.location.copy()
                rest = [p.copy() for p in map(Vector, points())]
                for step in steps:
                    step(node)
                da._pick(node)
                reset(node)
                bpy.context.view_layer.update()
                what = (shape, order, how)
                if shape == "softMod":           # its handle was made away from the origin
                    node.location = at
                    bpy.context.view_layer.update()
                _close(points(), rest, what)
                if shape != "softMod":
                    assert (node.matrix_world.translation).length < 1e-6, (what, "the pivot")
                assert tuple(node.rotation_euler) == (0, 0, 0) and tuple(node.scale) == (1, 1, 1), what
                assert not any(node.delta_location), what


def test_the_released_order_and_a_child_parented_later():
    """A cube whose pivot moved while it was turned; a child put under it afterwards."""
    ob, points = _cube()
    _turn(ob)
    _pivot(ob)
    world = [p.copy() for p in points()]
    child = bpy.data.objects.new("child", None)
    bpy.context.scene.collection.objects.link(child)
    child.matrix_world = Matrix.Translation((0.0, 1.0, 0.0))
    child.parent = ob
    child.matrix_parent_inverse = ob.matrix_world.inverted()
    bpy.context.view_layer.update()
    _close(points(), world, "the pivot move")
    turn = Matrix.Rotation(math.radians(80.0), 4, 'Z')
    freeze.reset([ob])
    bpy.context.view_layer.update()
    _close(points(), [Vector(p) for p in CUBE], "the cube")
    _close([child.matrix_world.translation], [turn.inverted() @ Vector((0.0, 1.0, 0.0))], "its child")


def test_after_a_freeze_the_frozen_points_are_the_rest():
    ob, points = _cube()
    _turn(ob)
    _pivot(ob)
    da._pick(ob)
    bpy.ops.allset.freeze_transform()
    bpy.context.view_layer.update()
    frozen = [p.copy() for p in points()]
    for steps in ((_turn,), (_turn, lambda o: _pivot(o, (0.0, 3.0, 1.0))), (_all, _drag)):
        for step in steps:
            step(ob)
        da._pick(ob)
        bpy.ops.allset.reset_transform()
        bpy.context.view_layer.update()
        _close(points(), frozen, len(steps))


def test_translate_only_and_bake_pivot():
    """Reset with Translate alone keeps the turn: the points are turned about the parent's origin."""
    ob, points = _cube()
    _turn(ob)
    _pivot(ob)
    freeze.reset([ob], True, False, False)
    bpy.context.view_layer.update()
    turn = Matrix.Rotation(math.radians(80.0), 4, 'Z')
    _close(points(), [turn @ Vector(p) for p in CUBE], "Translate alone")
    for shape in ("cluster on a mesh", "cluster on a curve, Envelope 0.5"):
        handle, points = SHAPES[shape]()
        rest = [Vector(p) for p in points()]
        for step in (_turn, _pivot, _bake, _turn, _pivot):
            step(handle)
        freeze.reset([handle])
        bpy.context.view_layer.update()
        _close(points(), rest, (shape, "Bake Pivot"))
