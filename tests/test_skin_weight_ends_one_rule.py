"""One vertex's skin weight, one owner (skin_set_weight.set_weights / share) for the Component Editor's Smooth Skins
cell, the script command skinPercent -tv, Paint Skin Weights Flood and a brush stroke's end:

- Bound with Heat Map, the other influences all weighing 0: the rest goes to the end joints of the skeleton (joints
  with no child joint, bound or not) among them, in proportion to 1 / distance from the vertex to each end joint's
  position; setting an end joint gives the whole rest to the other end joints; when no other influence is an end
  joint, they share it equally.
- Every other influence held, or a raise the unheld ones can't give room for (0.5 / 0.5 / 0, joint2 held, joint1 ->
  0.7): the weight does not change; skinPercent and the Component Editor warn "Specified weights required
  modification for normalization.", Flood and the brush say nothing.

Skeletons are given as Maya positions (x, y up, z); Blender's z is the height."""

from importlib import import_module

import bpy
from mathutils import Vector

import kit
import test_skin_paint_stroke_one_rule as ps
import test_skin_weight_one_rule as base

sw = import_module(kit.MODULE + ".operators.skin_set_weight")
skin_cluster = import_module(kit.MODULE + ".operators.skin_cluster")
compat = import_module(kit.MODULE + ".compat")
help_line = import_module(kit.MODULE + ".ui.help_line")

ENTRIES = {"Component Editor": base.component_editor, "script skinPercent -tv": base.script,
           "Paint Skin Weights Flood Replace": base.flood_replace, "Paint Skin Weights brush stroke": ps.brush_stroke}
LOUD = ("Component Editor", "script skinPercent -tv")


def _v(p):
    return Vector((p[0], -p[2], p[1]))


BRANCH = [("root", None, (0, -1, 0)), ("spine", "root", (0, 0, 0)), ("armL", "spine", (-1, 0.5, 0)),
          ("handL", "armL", (-1.8, 0.8, 0)), ("armR", "spine", (1, 0.5, 0)), ("handR", "armR", (1.8, 0.8, 0))]
CHAIN = [(f"joint{i + 1}", f"joint{i}" if i else None, (0, y, 0)) for i, y in enumerate((-1, 0, 1, 2))]
POINTS = [(-2, -1, 0.5), (0, 0, 0.5), (0, 1, 0.5)]


def _rig(joints, bound, start, points=POINTS):
    """A Heat Map skin: the skeleton ``joints`` (name, parent, Maya position), a small triangle at each of ``points``
    (vertex 3 i at point i), ``bound`` its influences; every vertex all ``start``."""
    base._clear()
    data = bpy.data.armatures.new("skeleton1")
    arm = bpy.data.objects.new("skeleton1", data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='EDIT')
    for name, parent, p in joints:
        eb = data.edit_bones.new(name)
        eb.head, eb.tail = _v(p), _v(p) + Vector((0, 0.3, 0))
        eb.parent = data.edit_bones[parent] if parent else None
    bpy.ops.object.mode_set(mode='OBJECT')
    me = bpy.data.meshes.new("pCubeShape1")
    verts, faces = [], []
    for p in points:
        c = _v(p)
        faces.append((len(verts), len(verts) + 1, len(verts) + 2))
        verts += [c, c + Vector((0.01, 0, 0)), c + Vector((0, 0.01, 0))]
    compat.mesh_from_pydata(me, verts, [], faces)
    ob = bpy.data.objects.new("pCube1", me)
    bpy.context.scene.collection.objects.link(ob)
    for n in bound:
        ob.vertex_groups.new(name=n)
    ob.vertex_groups[start].add(list(range(len(verts))), 1.0, 'REPLACE')
    ob.modifiers.new("skinCluster1", 'ARMATURE').object = arm
    ob[skin_cluster.BIND_METHOD_PROP] = "HEAT_MAP"
    for o in bpy.context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    return ob


def _row(ob, vi, names):
    w = {ob.vertex_groups[g.group].name: g.weight for g in ob.data.vertices[vi].groups}
    return [w.get(n, 0.0) for n in names]


def _heat(want, joints, bound, name, value=0.4, start=None, point=0, entries=ENTRIES):
    for label, entry in entries.items():
        ob = _rig(joints, bound, start or name)
        entry(ob, 3 * point, name, value)
        base._close(_row(ob, 3 * point, bound), want, (label, bound, name, point))


def test_heat_map_rest_goes_to_the_end_joints_by_distance():
    names = [j[0] for j in BRANCH]
    order = ["root", "spine", "armL", "handL", "armR", "handR"]
    assert names == order

    def want(set_name, hand_l, hand_r):
        return [0.4 if n == set_name else hand_l if n == "handL" else hand_r if n == "handR" else 0.0 for n in names]
    for joint in ("root", "spine", "armL", "armR"):
        _heat(want(joint, 0.4156, 0.1844), BRANCH, names, joint)
    for point in (1, 2):                                    # as far from both hands
        _heat(want("root", 0.3, 0.3), BRANCH, names, "root", point=point)
    _heat(want("handL", 0.4, 0.6), BRANCH, names, "handL")                    # the other end joint takes it all
    _heat(want("handR", 0.6, 0.4), BRANCH, names, "handR")


def test_heat_map_end_joint_not_an_influence():
    _heat([0.7, 0.3], CHAIN[:3], ["joint1", "joint2"], "joint1", 0.7)
    _heat([0.3, 0.7], CHAIN[:3], ["joint1", "joint2"], "joint2", 0.7)
    three = ["joint1", "joint2", "joint3"]                  # joint3 has a child (joint4): not an end joint
    _heat([0.7, 0.15, 0.15], CHAIN, three, "joint1", 0.7)
    _heat([0.15, 0.7, 0.15], CHAIN, three, "joint2", 0.7)
    _heat([0.15, 0.15, 0.7], CHAIN, three, "joint3", 0.7)
    skip = ["joint1", "joint2", "joint4"]
    _heat([0.7, 0.0, 0.3], CHAIN, skip, "joint1", 0.7)
    _heat([0.15, 0.15, 0.7], CHAIN, skip, "joint4", 0.7)


def _hold(*names):
    def setup(ob):
        for n in names:
            ob.vertex_groups[n].lock_weight = True
    return setup


def _each(want, warned, *, setup, start, value, name="joint1"):
    """Every entry on vertex 0; ``warned``: skinPercent and the Component Editor warn (Flood and the brush never)."""
    for label, entry in ENTRIES.items():
        ob = base._scene(start=start)
        setup(ob)
        help_line._current["text"] = ""
        entry(ob, 0, name, value)
        what = (label, start, value)
        base._close(base._weights(ob, 0), want, what)
        base._close(base._weights(ob, 1), list(start), (what, "vertex 1"))
        said = help_line._current["text"] == sw.MODIFIED
        assert said == (warned and label in LOUD), (what, help_line._current["text"])


def test_every_other_influence_held_flood_says_nothing():
    hold = _hold("joint2", "joint3")
    for start in ((0.5, 0.5, 0.0), (1.0, 0.0, 0.0), (0.6, 0.3, 0.1)):
        _each(list(start), True, setup=hold, start=start, value=0.3)
    _each([0.3, 0.7, 0.0], False, setup=_hold("joint3"), start=(0.5, 0.5, 0.0), value=0.3)


def test_blocked_raise():
    _each([0.5, 0.5, 0.0], True, setup=_hold("joint2"), start=(0.5, 0.5, 0.0), value=0.7)
    _each([0.3, 0.5, 0.2], False, setup=_hold("joint2"), start=(0.5, 0.5, 0.0), value=0.3)
    _each([0.7, 0.3, 0.0], False, setup=_hold("joint3"), start=(0.5, 0.5, 0.0), value=0.7)


def test_flood_whole_mesh_all_others_held():
    ob = base._scene(start=(0.5, 0.5, 0.0))
    _hold("joint2", "joint3")(ob)
    for v in ob.data.vertices:
        v.select = False
    assert bpy.ops.allset.paint_skin_weights() == {'FINISHED'}
    ob.vertex_groups.active_index = ob.vertex_groups["joint1"].index
    ts = bpy.context.scene.tool_settings
    ups = compat.unified_paint_settings(ts)
    brush = ts.weight_paint.brush
    compat.unified_value_owner(ups, brush, 'weight').weight = 0.3
    compat.unified_value_owner(ups, brush, 'strength').strength = 1.0
    brush.blend = 'MIX'
    help_line._current["text"] = ""
    assert bpy.ops.allset.flood_weights() == {'FINISHED'}
    bpy.ops.object.mode_set(mode='OBJECT')
    for vi in range(len(ob.data.vertices)):
        base._close(base._weights(ob, vi), [0.5, 0.5, 0.0], vi)
    assert help_line._current["text"] == "", help_line._current["text"]


def test_pure_rule_end_joints():
    mesh = _rig(BRANCH, [j[0] for j in BRANCH], "root")
    groups = skin_cluster.influences(mesh)
    shares = sw._end_shares(mesh, groups)
    idx = {g.name: g.index for g in groups}
    others = [idx[n] for n in ("spine", "armL", "handL", "armR", "handR")]
    got = shares(others, _v(POINTS[0]))
    assert got[idx["armL"]] == 0.0 and got[idx["spine"]] == 0.0, got
    assert abs(got[idx["handL"]] / got[idx["handR"]] - 4.234 / 1.879) < 1e-2, got
