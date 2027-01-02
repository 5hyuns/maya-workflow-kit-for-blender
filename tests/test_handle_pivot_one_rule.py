"""One rule for the pivot of a deformer handle: moving the pivot of cluster1Handle / softMod1Handle, whichever way,
moves no point of the deformed object and no Translate value of the handle, like Maya; the handle then turns the
points about the new pivot.

The points are 1 from the handle on X and Y; the pivot goes from (0, 0, 0) to (2, 0, 0). A turn of 90 degrees about
Z then takes the first point from (1, 0, 0) to (2, -1, 0)."""

import math
from importlib import import_module

import bpy
from mathutils import Matrix, Quaternion, Vector

import kit
import test_cluster_envelope_points_one_rule as t
import test_deformer_attrs_one_rule as da
import test_deformer_rows_more_one_rule as more

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
freeze = import_module(kit.MODULE + ".operators.freeze")
pivot = import_module(kit.MODULE + ".operators.pivot")
units = import_module(kit.MODULE + ".operators.units")

KINDS = t.KINDS
NEW = Vector((2.0, 0.0, 0.0))

# Known limits
OPEN = {"Envelope not 1 (or a weight below 1) and the handle turned or scaled before its pivot moves":
        "the points move with the pivot, by another amount than in Maya",
        "Envelope not 1, the handle not turned, its group turned, and the handle's pivot moves":
        "the points move; they should stay when the pivot moves"}


def _shown(v):
    return [x / units.maya_unit() for x in v]


def _match_target(handle):
    target = bpy.data.objects.new("target", None)
    bpy.context.scene.collection.objects.link(target)
    target.location = NEW
    da._pick(handle, target)


def _match(handle):
    _match_target(handle)
    assert bpy.ops.allset.match_pivots() == {'FINISHED'}


def _match_menu(handle):
    _match_target(handle)
    assert bpy.ops.allset.menu_item(item="Modify/Match Transformations/Match Pivots") & {'FINISHED'}


def _center(run):
    def go(handle):
        """The handle's only child is centred on the new pivot: Center Pivot goes there."""
        me = bpy.data.meshes.new("child")
        me.from_pydata([(-1, -1, -1), (1, 1, 1)], [], [])
        child = bpy.data.objects.new("child", me)
        bpy.context.scene.collection.objects.link(child)
        child.matrix_world = Matrix.Translation(NEW)
        bpy.context.view_layer.update()
        world = child.matrix_world.copy()
        child.parent = handle
        child.matrix_parent_inverse = handle.matrix_world.inverted()
        child.matrix_world = world
        da._pick(handle)
        run(handle)
        bpy.data.objects.remove(child)
    return go


def _handle_drag(handle):
    """The D / Insert pivot handle's move."""
    da._pick(handle)
    ts = bpy.context.scene.tool_settings
    ts.use_transform_data_origin = ts.use_transform_skip_children = True
    try:
        delta = NEW - handle.matrix_world.translation
        assert bpy.ops.allset.pivot_translate(value=delta) == {'FINISHED'}
    finally:
        ts.use_transform_data_origin = ts.use_transform_skip_children = False


def _blender_drag(handle):
    """Blender's own move in pivot mode (a snap only it has): the object moves, then becomes a pivot edit."""
    snap = pivot.snapshot(handle)
    world = handle.matrix_world.copy()
    world.translation = NEW
    handle.matrix_world = world
    bpy.context.view_layer.update()
    pivot.rewrite(handle, snap)


ENTRIES = {
    "D / Insert handle": _handle_drag,
    "D / Insert, Blender's move": _blender_drag,
    "Match Pivots": _match,
    "Modify > Match Transformations > Match Pivots": _match_menu,
    "Center Pivot": _center(lambda _h: bpy.ops.allset.center_pivot()),
    "Modify > Center Pivot": _center(lambda _h: bpy.ops.allset.menu_item(item="Modify/Center Pivot")),
    "xform -cp": _center(lambda h: cmds.xform(h.name, cp=True)),
    "xform -ws -piv": lambda h: cmds.xform(h.name, ws=True, piv=_shown(NEW)),
}


def _numbers(got):
    return [tuple(round(c, 4) for c in p) for p in got]


def _check_moved(handle, before, ob, what, tol=2e-5):
    bpy.context.view_layer.update()
    assert (handle.matrix_world.translation - NEW).length < 1e-5, (what, tuple(handle.matrix_world.translation))
    t._is(t._points(ob), before, what, tol)


def test_the_points_stay_and_the_next_turn_goes_about_the_new_pivot():
    for kind in KINDS:
        for how, move in ENTRIES.items():
            ob, _md, handle = t._cluster(kind)
            location = tuple(handle.location)
            move(handle)
            _check_moved(handle, t.COS, ob, (kind, how))
            assert tuple(handle.location) == location, (kind, how, "Translate changed")
            handle.rotation_euler.z = math.radians(90.0)
            t._is(t._points(ob), [(2.0, -1.0, 0.0), (1.0, -2.0, 0.0), (2.0, -3.0, 0.0), (3.0, -2.0, 0.0)],
                  (kind, how, "turned"))


def test_a_posed_handle():
    """The handle moved 1 along Z, turned 90 degrees and scaled 2 before its pivot moves."""
    posed = [(0.0, 2.0, 1.0), (-2.0, 0.0, 1.0), (0.0, -2.0, 1.0), (2.0, 0.0, 1.0)]
    for kind in KINDS:
        for how, move in ENTRIES.items():
            ob, _md, handle = t._cluster(kind)
            handle.location.z += 1.0
            handle.rotation_euler.z = math.radians(90.0)
            handle.scale = (2.0, 2.0, 2.0)
            t._is(t._points(ob), posed, (kind, how, "posed"))
            move(handle)
            _check_moved(handle, posed, ob, (kind, how), 5e-5)
            # Scale back to 1: half the way to the new pivot (2, 0, 0)
            handle.scale = (1.0, 1.0, 1.0)
            t._is(t._points(ob), [(1.0, 1.0, 0.5), (0.0, 0.0, 0.5), (1.0, -1.0, 0.5), (2.0, 0.0, 0.5)],
                  (kind, how, "scaled"), 5e-5)


def test_envelope_after_the_pivot_moved():
    """The pivot moved with the handle at rest: Envelope 1.5 turns 60 degrees of 40 about the new pivot."""
    for kind in KINDS:
        ob, _md, handle = t._cluster(kind)
        cmds.setAttr("cluster1.envelope", 1.5)
        ENTRIES["xform -ws -piv"](handle)
        _check_moved(handle, t.COS, ob, kind)
        handle.rotation_euler.z = math.radians(40.0)
        got = t._points(ob)
        assert (got[0] - Vector((1.5, -0.866025, 0.0))).length < 2e-5, (kind, _numbers(got))
        assert (got[2] - Vector((0.5, -2.598076, 0.0))).length < 2e-5, (kind, _numbers(got))
    # a handle only moved: the points stay at every Envelope
    for kind in KINDS:
        for v in (0.5, 1.5, -0.5):
            ob, _md, handle = t._cluster(kind)
            cmds.setAttr("cluster1.envelope", v)
            handle.location.y += 2.0
            before = [(x, y + 2.0 * v, z) for x, y, z in t.COS]
            t._is(t._points(ob), before, (kind, v))
            ENTRIES["xform -ws -piv"](handle)
            _check_moved(handle, before, ob, (kind, v))


def test_reset_pivot_and_reset_transformations():
    for kind in KINDS:
        ob, _md, handle = t._cluster(kind)
        ENTRIES["Match Pivots"](handle)
        da._pick(handle)
        assert bpy.ops.allset.reset_pivot() == {'FINISHED'}
        bpy.context.view_layer.update()
        assert handle.matrix_world.translation.length < 1e-6, kind
        t._is(t._points(ob), t.COS, (kind, "Reset Pivot"))
        # Reset Transformations: the moved pivot goes back and the points are where the handle found them
        ENTRIES["Match Pivots"](handle)
        handle.rotation_euler.z = math.radians(90.0)
        da._pick(handle)
        assert bpy.ops.allset.reset_transform() == {'FINISHED'}
        t._is(t._points(ob), t.COS, (kind, "Reset Transformations"))


def test_a_turned_pivot_and_bake_pivot():
    """Modify > Bake Pivot puts the pivot's orientation into Rotate; the points stay."""
    for kind in KINDS:
        ob, _md, handle = t._cluster(kind)
        handle[pivot.PROP] = tuple(Quaternion((0.0, 0.0, 1.0), math.radians(90.0)))
        da._pick(handle)
        assert bpy.ops.allset.bake_pivot() == {'FINISHED'}
        assert abs(handle.rotation_euler.z - math.radians(90.0)) < 1e-5, kind
        t._is(t._points(ob), t.COS, kind)
        # Scale X now goes along the handle's own X, the world's Y
        handle.scale.x = 3.0
        t._is(t._points(ob), [(1.0, 0.0, 0.0), (0.0, 3.0, 0.0), (-1.0, 0.0, 0.0), (0.0, -3.0, 0.0)], (kind, "scaled"))


def test_the_object_and_the_handle_s_group():
    """The deformed object moved, turned and scaled; the handle under a moved and turned group; two objects."""
    place = Matrix.LocRotScale(Vector((3.0, -2.0, 1.0)), Matrix.Rotation(0.5, 3, 'X'), Vector((2.0, 1.0, 0.5)))
    for kind in KINDS:
        for how, move in ENTRIES.items():
            ob, _md, handle = t._cluster(kind, place)
            group = bpy.data.objects.new("group1", None)
            bpy.context.scene.collection.objects.link(group)
            group.location, group.rotation_euler = (0.0, 4.0, 0.0), (0.0, 0.0, 0.7)
            bpy.context.view_layer.update()
            handle.parent = group
            handle.rotation_euler = (0.2, 0.3, 0.4)
            before = t._points(ob)
            move(handle)
            _check_moved(handle, before, ob, (kind, how), 1e-4)
    da._clean()
    obs = [t._shape("mesh", "pCube1"), t._shape("curve", "curve1")]
    da._pick(*obs)
    cmds.cluster()
    handle = bpy.data.objects["cluster1Handle"]
    ENTRIES["Match Pivots"](handle)
    handle.rotation_euler.z = math.radians(90.0)
    for ob in obs:
        got = t._points(ob)
        assert (got[0] - Vector((2.0, -1.0, 0.0))).length < 2e-5, (ob.name, _numbers(got))


def test_soft_mod_and_a_cluster_of_an_earlier_version():
    ob, _md = da._scene("softMod")
    handle = bpy.data.objects["softMod1Handle"]
    handle.location.z += 1.0
    before = more._points(ob)
    for how in ("D / Insert handle", "xform -ws -piv"):
        ENTRIES[how](handle)
        bpy.context.view_layer.update()
        assert (handle.matrix_world.translation - NEW).length < 1e-5, how
        assert all((a - b).length < 1e-5 for a, b in zip(more._points(ob), before)), how
        da._pick(handle)
        bpy.ops.allset.reset_pivot()
    # a cluster with only its Hook, half its strength
    for kind in t.POINTS:
        ob, md, handle = t._cluster(kind)
        ob.modifiers.remove(ob.modifiers["cluster1Envelope"])
        ob.animation_data_clear()
        md.strength = 0.5
        handle.rotation_euler.z = math.radians(40.0)
        before = t._points(ob)
        ENTRIES["Match Pivots"](handle)
        _check_moved(handle, before, ob, kind)


def test_open_a_part_of_a_turn_goes_about_the_new_pivot_at_once():
    assert len(OPEN) == 2
    for kind in ("mesh", "curve"):
        ob, _md, handle = t._cluster(kind)
        cmds.setAttr("cluster1.envelope", 0.5)
        handle.rotation_euler.z = math.radians(120.0)
        t._is(t._points(ob), t._turned(0.5, 0.866025), kind)
        ENTRIES["xform -ws -piv"](handle)
        t._is(t._points(ob), [(0.0, 1.732051, 0.0), (-1.366025, 1.366025, 0.0), (-1.0, 0.0, 0.0),
                              (0.366025, 0.366025, 0.0)], kind)


def test_open_a_turned_group():
    for kind in ("mesh", "curve"):
        ob, _md, handle = t._cluster(kind)
        cmds.setAttr("cluster1.envelope", 0.5)
        group = bpy.data.objects.new("group1", None)
        bpy.context.scene.collection.objects.link(group)
        handle.parent = group
        group.rotation_euler.z = math.radians(90.0)
        half = math.sqrt(0.5)
        t._is(t._points(ob), t._turned(half, half), kind)
        ENTRIES["xform -ws -piv"](handle)
        t._is(t._points(ob), [(0.292893, 1.12132, 0.0), (-1.12132, 1.12132, 0.0), (-1.12132, -0.292893, 0.0),
                              (0.292893, -0.292893, 0.0)], kind)
