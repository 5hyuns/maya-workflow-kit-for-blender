"""One vertex's skin weight set to a value when other influences are held, on a skin with one influence, and on a skin
bound with Heat Map: one owner (skin_set_weight.set_weights / share) for the Component Editor's Smooth Skins cell and
the script command skinPercent -transformValue.

Scene (test_skin_weight_one_rule): joint1 > joint2 > joint3 at height -1 / 0 / 1 and a box around them, vertex 0.
- Every other influence held: the weight does not change (lowered or raised) and both entries warn "Specified weights
  required modification for normalization."; one unheld other takes the whole rest (0.5 / 0.5 / 0 with joint2 held,
  joint1 0.3 -> 0.3 / 0.5 / 0.2).
- One influence: Interactive keeps 1 with the same warning; None and Post take the value.
- Bound with Heat Map: when the other influences weigh 0 the rest goes to the end joint of the chain (joint3); setting
  the end joint itself shares the rest equally."""

from importlib import import_module

import bpy

import kit
import test_skin_weight_one_rule as base

sw = import_module(kit.MODULE + ".operators.skin_set_weight")
skin_cluster = import_module(kit.MODULE + ".operators.skin_cluster")
help_line = import_module(kit.MODULE + ".ui.help_line")

ENTRIES = {"Component Editor": base.component_editor, "script skinPercent -tv": base.script}


def _hold(*names):
    def setup(ob):
        for n in names:
            ob.vertex_groups[n].lock_weight = True
    return setup


def _each(want, warned, *, setup=None, vi=0, name="joint1", value=0.3, make=base._scene, **scene):
    for label, entry in ENTRIES.items():
        ob = make(**scene)
        if setup is not None:
            setup(ob)
        help_line._current["text"] = ""
        entry(ob, vi, name, value)
        what = (label, scene, name, value)
        base._close(base._weights(ob, vi), want, what)
        assert (help_line._current["text"] == sw.MODIFIED) == warned, (what, help_line._current["text"])


def test_every_other_influence_held_keeps_the_weight():
    hold = _hold("joint2", "joint3")
    for value in (0.3, 0.7):
        _each([0.5, 0.5, 0.0], True, setup=hold, value=value, start=(0.5, 0.5, 0.0))
    _each([1.0, 0.0, 0.0], True, setup=hold, start=(1.0, 0.0, 0.0))
    _each([0.6, 0.3, 0.1], True, setup=hold, start=(0.6, 0.3, 0.1))


def test_one_unheld_other_takes_the_rest():
    _each([0.3, 0.7, 0.0], False, setup=_hold("joint3"), start=(0.5, 0.5, 0.0))
    _each([0.3, 0.5, 0.2], False, setup=_hold("joint2"), start=(0.5, 0.5, 0.0))
    _each([0.3, 0.0, 0.7], False, setup=_hold("joint2"), start=(1.0, 0.0, 0.0))


def test_one_influence():
    _each([1.0], True, use=("joint1",))
    for mode in ("NONE", "POST"):
        def normalize(ob, mode=mode):
            ob[skin_cluster.NORMALIZE_PROP] = mode
        _each([0.3], False, setup=normalize, use=("joint1",))


def _heat_map(start=(1.0, 0.0, 0.0), **scene):
    """The scene bound again with Bind Skin, Bind method Heat Map; every vertex then at ``start``."""
    ob = base._scene(**scene)
    ob.modifiers.remove(ob.modifiers[0])
    for vg in list(ob.vertex_groups):
        ob.vertex_groups.remove(vg)
    arm = bpy.data.objects["skeleton1"]
    arm.select_set(True)
    assert bpy.ops.allset.bind_skin(bind_method='HEAT_MAP', remove_unused=False) == {'FINISHED'}
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    assert ob.get(skin_cluster.BIND_METHOD_PROP) == "HEAT_MAP"
    for vg in ob.vertex_groups:
        vg.remove(list(range(len(ob.data.vertices))))
    for n, w in zip(base.NAMES, start):
        if w > 0.0:
            ob.vertex_groups[n].add(list(range(len(ob.data.vertices))), w, 'REPLACE')
    for o in bpy.context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    return ob


def test_heat_map_rest_goes_to_the_end_joint():
    for vi in (0, 8):
        _each([0.7, 0.0, 0.3], False, make=_heat_map, vi=vi, value=0.7)
        _each([0.0, 0.7, 0.3], False, make=_heat_map, vi=vi, name="joint2", value=0.7, start=(0.0, 1.0, 0.0))
        _each([0.15, 0.15, 0.7], False, make=_heat_map, vi=vi, name="joint3", value=0.7, start=(0.0, 0.0, 1.0))


def test_closest_distance_bind_keeps_the_distance_rule():
    ob = base._scene()
    ob.modifiers.remove(ob.modifiers[0])
    for vg in list(ob.vertex_groups):
        ob.vertex_groups.remove(vg)
    bpy.data.objects["skeleton1"].select_set(True)
    assert bpy.ops.allset.bind_skin(remove_unused=False) == {'FINISHED'}
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    assert ob.get(skin_cluster.BIND_METHOD_PROP) == "CLOSEST_DISTANCE"
    for vg in ob.vertex_groups:
        vg.remove(list(range(len(ob.data.vertices))))
    ob.vertex_groups["joint1"].add(list(range(len(ob.data.vertices))), 1.0, 'REPLACE')
    base.script(ob, 0, "joint1", 0.7)
    base._close(base._weights(ob, 0), [0.7, 0.1902, 0.1098], "closest distance bind")


def test_pure_rule():
    row = sw.share({0: 0.5, 1: 0.5, 2: 0.0}, 0, 0.3, held={1, 2})
    base._close([row[0], row[1], row[2]], [0.5, 0.5, 0.0], "all others held")
    row = sw.share({0: 1.0, 1: 0.0, 2: 0.0}, 0, 0.7, inv_dist={1: 0.0, 2: 1.0})
    base._close([row[0], row[1], row[2]], [0.7, 0.0, 0.3], "end joint takes the rest")
