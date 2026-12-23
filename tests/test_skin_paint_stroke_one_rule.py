"""A Paint Skin Weights brush stroke gives a vertex the painted weight the way the Component Editor, Flood and the
script command skinPercent -tv do (skin_set_weight.set_weights): at the end of the stroke the vertices it painted are
normalized Interactive, so when the other influences all weigh 0 the rest goes to them by bone distance (not back to
the painted influence), Hold keeps a weight, and the vertices the stroke did not touch stay.

The stroke itself is Blender's brush (a GUI test paints one); here the stroke's raw result is written by hand and the
stroke end (skin_paint_stroke.finish_stroke) is called on it. Scene: test_skin_weight_one_rule."""

from importlib import import_module

import bpy

import kit
import test_skin_weight_one_rule as sk

stroke = import_module(kit.MODULE + ".operators.skin_paint_stroke")
skin_cluster = import_module(kit.MODULE + ".operators.skin_cluster")


def brush_stroke(ob, vi, name, value):
    """Paint Skin Weights, a brush stroke over vertex ``vi`` that leaves ``name`` at ``value``."""
    assert bpy.ops.allset.paint_skin_weights() == {'FINISHED'}
    assert stroke.stroke_mesh(bpy.context) == ob, "a stroke here is normalized Maya's way"
    before = stroke.snapshot(ob)
    ob.vertex_groups[name].add([vi], value, 'REPLACE')         # the brush, Auto Normalize off for the stroke
    stroke.finish_stroke(ob, before)
    bpy.ops.object.mode_set(mode='OBJECT')


ENTRIES = {**sk.ENTRIES, "Paint Skin Weights brush stroke": brush_stroke}


def test_rest_goes_by_distance_when_the_others_weigh_nothing():
    sk._each([0.7, 0.1902, 0.1098], entries=ENTRIES)
    sk._each([0.7, 0.15, 0.15], vi=8, entries=ENTRIES)
    sk._each([0.1902, 0.1098, 0.7], name="joint3", start=(0.0, 0.0, 1.0), entries=ENTRIES)


def test_others_with_weight_share_in_proportion():
    entries = {k: v for k, v in ENTRIES.items() if "Scale" not in k}
    sk._each([0.2, 0.6, 0.2], value=0.2, start=(0.6, 0.3, 0.1), entries=entries)
    sk._each([0.2, 0.8, 0.0], value=0.2, start=(0.5, 0.5, 0.0), entries=entries)


def test_hold_and_max_influences():
    def hold_joint2(ob):
        ob.vertex_groups["joint2"].lock_weight = True

    def max2(ob):
        ob[sk.skin_basics.MAINTAIN_MAX] = True
        ob[sk.skin_influences.MAX_INFLUENCES_PROP] = 2
    sk._each([0.7, 0.0, 0.3], setup=hold_joint2, entries=ENTRIES)
    sk._each([0.7, 0.3, 0.0], setup=max2, entries=ENTRIES)


def test_untouched_vertices_stay():
    ob = sk._scene()
    brush_stroke(ob, 0, "joint1", 0.7)
    for vi in range(1, len(ob.data.vertices)):
        sk._close(sk._weights(ob, vi), [1.0, 0.0, 0.0], vi)


def test_only_interactive_skins():
    ob = sk._scene()
    assert bpy.ops.allset.paint_skin_weights() == {'FINISHED'}
    ts = bpy.context.scene.tool_settings
    assert stroke.stroke_mesh(bpy.context) == ob
    ts.use_auto_normalize = False                               # Post / None: Blender's stroke changes one influence
    assert stroke.stroke_mesh(bpy.context) is None
    ts.use_auto_normalize = True
    ob[skin_cluster.NORMALIZE_PROP] = "POST"
    assert stroke.stroke_mesh(bpy.context) is None
    bpy.ops.object.mode_set(mode='OBJECT')
