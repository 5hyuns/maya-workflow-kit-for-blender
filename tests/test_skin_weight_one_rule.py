"""One vertex's skin weight set to a value, one owner (skin_set_weight.set_weights) for the Component Editor's Smooth
Skins cell, Paint Skin Weights Flood (Replace, Scale) and the script command skinPercent -transformValue.

Scene: joint1 > joint2 > joint3 at height -1 / 0 / 1, a box 1 x 2 x 1 with two rows of faces (vertex 0 at the bottom
corner), its skin skinCluster1, Normalize Weights Interactive. With Interactive the rest goes to the other unheld
influences in proportion to their weights; when they all weigh 0, in proportion to 1 / distance to their bones at bind
(vertex 0 at 1/0/0, joint1 0.7: joint2 0.1902, joint3 0.1098). Post: only the influence changes. Hold keeps a weight."""

from importlib import import_module

import bpy
from mathutils import Vector

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
ce = import_module(kit.MODULE + ".ui.component_editor")
sw = import_module(kit.MODULE + ".operators.skin_set_weight")
skin_basics = import_module(kit.MODULE + ".operators.skin_basics")
skin_influences = import_module(kit.MODULE + ".operators.skin_influences")
skin_cluster = import_module(kit.MODULE + ".operators.skin_cluster")
compat = import_module(kit.MODULE + ".compat")

NAMES = ["joint1", "joint2", "joint3"]
TOL = 1e-4
# a 1 x 2 x 1 box with two rows of faces, bottom row first; Blender z = height
_XZ = [(-0.5, 0.5), (0.5, 0.5), (-0.5, -0.5), (0.5, -0.5)]
POINTS = [Vector((x, -z, y)) for y in (-1.0, 0.0, 1.0) for x, z in _XZ]


def _clear():
    if bpy.context.active_object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for coll in (bpy.data.meshes, bpy.data.armatures):
        for d in list(coll):
            coll.remove(d)


def _scene(heights=(-1.0, 0.0, 1.0), use=NAMES, start=(1.0, 0.0, 0.0)):
    """The skeleton and box; every vertex starts at ``start`` (joint1 / joint2 / joint3)."""
    _clear()
    data = bpy.data.armatures.new("skeleton1")
    arm = bpy.data.objects.new("skeleton1", data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='EDIT')
    prev = None
    for name, z in zip(NAMES, heights):
        eb = data.edit_bones.new(name)
        eb.head, eb.tail = (0, 0, z), (0, 0.3, z)
        eb.parent = prev
        prev = eb
    bpy.ops.object.mode_set(mode='OBJECT')
    me = bpy.data.meshes.new("pCubeShape1")
    faces = [(r * 4 + a, r * 4 + b, r * 4 + 4 + b, r * 4 + 4 + a) for r in (0, 1)
             for a, b in ((0, 1), (1, 3), (3, 2), (2, 0))]
    compat.mesh_from_pydata(me, POINTS, [], faces)
    ob = bpy.data.objects.new("pCube1", me)
    bpy.context.scene.collection.objects.link(ob)
    for n in use:
        ob.vertex_groups.new(name=n)
    for n, w in zip(NAMES, start):
        if n in use and w > 0.0:
            ob.vertex_groups[n].add(list(range(len(POINTS))), w, 'REPLACE')
    md = ob.modifiers.new("skinCluster1", 'ARMATURE')
    md.object = arm
    for o in bpy.context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    return ob


def _weights(ob, vi):
    out = {}
    for g in ob.data.vertices[vi].groups:
        out[ob.vertex_groups[g.group].name] = g.weight
    return [out.get(n, 0.0) for n in NAMES if n in ob.vertex_groups]


def _close(got, want, what):
    assert len(got) == len(want) and all(abs(a - b) < TOL for a, b in zip(got, want)), (what, got, want)


def _pick_vertex(ob, vi):
    for v in ob.data.vertices:
        v.select = v.index == vi
    for e in (*ob.data.edges, *ob.data.polygons):
        e.select = False


# --- the entries ----------------------------------------------------------------------------------------------------

def component_editor(ob, vi, name, value):
    """The Component Editor's Smooth Skins cell typed in (its Scene proxy)."""
    _pick_vertex(ob, vi)
    ce.rebuild(bpy.context)
    ce.cell(bpy.context.scene, ob.name, vi, name).value = value


def _flood(ob, vi, name, value, blend):
    _pick_vertex(ob, vi)
    assert bpy.ops.allset.paint_skin_weights() == {'FINISHED'}
    ob.vertex_groups.active_index = ob.vertex_groups[name].index
    ts = bpy.context.scene.tool_settings
    ups = compat.unified_paint_settings(ts)
    brush = ts.weight_paint.brush
    compat.unified_value_owner(ups, brush, 'weight').weight = value
    compat.unified_value_owner(ups, brush, 'strength').strength = 1.0
    brush.blend = blend
    assert bpy.ops.allset.flood_weights() == {'FINISHED'}
    bpy.ops.object.mode_set(mode='OBJECT')


def flood_replace(ob, vi, name, value):
    """Paint Skin Weights, Replace at Opacity 1, Flood."""
    _flood(ob, vi, name, value, 'MIX')


def flood_scale(ob, vi, name, value):
    """Paint Skin Weights, Scale at Opacity 1, Flood (from a weight of 1: the same value)."""
    assert _weights(ob, vi)[NAMES.index(name)] == 1.0
    _flood(ob, vi, name, value, 'MUL')


def script(ob, vi, name, value):
    cmds.skinPercent("skinCluster1", f"{ob.name}.vtx[{vi}]", tv=[(name, value)])


ENTRIES = {"Component Editor": component_editor, "Paint Skin Weights Flood Replace": flood_replace,
           "Paint Skin Weights Flood Scale": flood_scale, "script skinPercent -tv": script}


def _each(want, *, setup=None, vi=0, name="joint1", value=0.7, entries=ENTRIES, **scene):
    for label, entry in entries.items():
        ob = _scene(**scene)
        if setup is not None:
            setup(ob)
        entry(ob, vi, name, value)
        _close(_weights(ob, vi), want, (label, scene, vi, name, value))


# --- results --------------------------------------------------------------------------------------------------------

def test_rest_goes_by_distance_when_the_others_weigh_nothing():
    _each([0.7, 0.1902, 0.1098])
    _each([0.7, 0.15, 0.15], vi=8)                                        # a top corner: both bones as far
    _each([0.1902, 0.1098, 0.7], name="joint3", start=(0.0, 0.0, 1.0))
    _each([0.225, 0.7, 0.075], name="joint2", start=(0.0, 1.0, 0.0))


def test_other_vertices_stay():
    for label, entry in ENTRIES.items():
        ob = _scene()
        entry(ob, 0, "joint1", 0.7)
        _close(_weights(ob, 1), [1.0, 0.0, 0.0], label)


def test_bones_are_read_where_they_were_at_bind():
    joint3_high = _scene(heights=(-1.0, 0.0, 3.0))
    script(joint3_high, 0, "joint1", 0.7)
    _close(_weights(joint3_high, 0), [0.7, 0.2305, 0.0695], "joint3 at 3 before bind")

    def posed(ob):          # moved after bind: the pose, not the rest
        arm = bpy.data.objects["skeleton1"]
        arm.pose.bones["joint3"].location = (0.0, 2.0, 0.0)
        bpy.context.view_layer.update()
    _each([0.7, 0.1902, 0.1098], setup=posed)


def test_others_with_weight_share_in_proportion():
    entries = {k: v for k, v in ENTRIES.items() if "Scale" not in k}
    _each([0.2, 0.6, 0.2], value=0.2, start=(0.6, 0.3, 0.1), entries=entries)
    _each([0.9, 0.075, 0.025], value=0.9, start=(0.6, 0.3, 0.1), entries=entries)
    _each([0.2, 0.8, 0.0], value=0.2, start=(0.5, 0.5, 0.0), entries=entries)
    _each([0.2, 0.0, 0.8], value=0.2, start=(0.5, 0.0, 0.5), entries=entries)


def test_twice():
    ob = _scene()
    script(ob, 0, "joint1", 0.7)
    script(ob, 0, "joint1", 0.4)
    _close(_weights(ob, 0), [0.4, 0.3804, 0.2196], "0.7 then 0.4")


def test_post_and_hold():
    def post(ob):
        ob[skin_cluster.NORMALIZE_PROP] = "POST"

    def hold_joint2(ob):
        ob.vertex_groups["joint2"].lock_weight = True
    entries = {k: v for k, v in ENTRIES.items() if "Flood" not in k}      # Flood follows the paint tool's setting
    _each([0.7, 0.0, 0.0], setup=post, entries=entries)
    _each([0.7, 0.0, 0.3], setup=hold_joint2)


def test_max_influences_and_two_joints():
    def max2(ob):
        ob[skin_basics.MAINTAIN_MAX] = True
        ob[skin_influences.MAX_INFLUENCES_PROP] = 2
    _each([0.7, 0.3, 0.0], setup=max2)
    _each([0.7, 0.3], use=("joint1", "joint2"))
    _each([0.7, 0.3], use=("joint1", "joint3"))


def test_script_pairs_and_errors():
    ob = _scene()
    cmds.skinPercent("skinCluster1", "pCube1.vtx[0:1]", tv=[("joint1", 0.5), ("joint2", 0.5), ("joint3", 0.0)])
    _close(_weights(ob, 0), [0.5, 0.5, 0.0], "pairs")
    _close(_weights(ob, 1), [0.5, 0.5, 0.0], "pairs vtx[1]")
    for bad in (lambda: cmds.skinPercent("skinCluster9", "pCube1.vtx[0]", tv=("joint1", 0.5)),
                lambda: cmds.skinPercent("skinCluster1", "pCube1.vtx[0]", tv=("nope", 0.5))):
        try:
            bad()
        except RuntimeError:
            continue
        raise AssertionError("no error")


def test_pure_rule():
    row = sw.share({0: 1.0, 1: 0.0, 2: 0.0}, 0, 0.7, inv_dist={1: 2.0, 2: 1.0}, max_influences=2)
    _close([row[0], row[1], row[2]], [0.7, 0.3, 0.0], "max 2: the nearest bone takes it all")
