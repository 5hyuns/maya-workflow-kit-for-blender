"""Rigging menu commands with Maya's results: Set / Assume Preferred Angle (the picked joint and its children, not
its parent), Remove Influence (the removed joint's share goes to the influences left), Remove Unused Influences,
Reset Default Weights (with vertices picked: only those vertices), Blend Shape > Add (the target named after its
object, weight 0, the next index), Shape Editor Flip / Mirror Target across X."""

import math
from importlib import import_module

import bpy
from mathutils import Vector

import kit

rig = import_module(kit.MODULE + ".operators.rig_maya")
cb = import_module(kit.MODULE + ".ui.channel_box")
shape_editor = import_module(kit.MODULE + ".ui.shape_editor")


def _fresh():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for coll in (bpy.data.meshes, bpy.data.armatures):
        for d in list(coll):
            coll.remove(d)


def _chain():
    """joint1 (0,0,0) -> joint2 (0,0,4) -> joint3 (0,0,8) -> end, in Pose Mode."""
    _fresh()
    data = bpy.data.armatures.new("skeleton")
    arm = bpy.data.objects.new("skeleton1", data)
    bpy.context.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    prev = None
    for k in range(3):
        eb = data.edit_bones.new(f"joint{k + 1}")
        eb.head, eb.tail = (0, 0, 4 * k), (0, 0, 4 * k + 4)
        if prev is not None:
            eb.parent, eb.use_connect = prev, True
        prev = eb
    bpy.ops.object.mode_set(mode='POSE')
    for pb in arm.pose.bones:
        pb.rotation_mode = 'XYZ'
    return arm


def _rz(arm, name):
    return round(math.degrees(arm.pose.bones[name].rotation_euler.z), 4)


def test_preferred_angle_menu_takes_the_joint_and_its_children():
    arm = _chain()
    for name, deg in (("joint1", 30), ("joint2", 20), ("joint3", 10)):
        arm.pose.bones[name].rotation_euler.z = math.radians(deg)
    for pb in arm.pose.bones:
        cb.set_bone_selected(pb, pb.name == "joint2")
    assert bpy.ops.allset.set_preferred_angle() == {'FINISHED'}
    got = {pb.name: pb.get(rig.PREFERRED_PROP) for pb in arm.pose.bones}
    assert got["joint1"] is None, f"the parent keeps no preferred angle ({got})"
    assert [round(a, 4) for a in got["joint2"]] == [0.0, 0.0, 20.0]
    assert [round(a, 4) for a in got["joint3"]] == [0.0, 0.0, 10.0]
    for pb in arm.pose.bones:
        pb.rotation_euler.z = 0.0
    assert bpy.ops.allset.assume_preferred_angle() == {'FINISHED'}
    assert (_rz(arm, "joint1"), _rz(arm, "joint2"), _rz(arm, "joint3")) == (0.0, 20.0, 10.0)


def test_marking_menu_preferred_angle_follows_the_shared_option():
    """Joint marking menu Set / Assume Preferred Angle use the option window's Options, one value for both."""
    ow = import_module(kit.MODULE + ".operators.option_windows")
    arm = _chain()
    try:
        for pb in arm.pose.bones:
            pb.rotation_euler.z = math.radians(20)
            cb.set_bone_selected(pb, pb.name == "joint2")
        bpy.context.window_manager.allset_mm_joint = ""
        assert ow.run(ow._BY_KEY["set_preferred_angle"], bpy.context, {"options": "Selected joint"}) == {'FINISHED'}
        assert ow.current("assume_preferred_angle")["options"] == "Selected joint", "Assume shares the Options value"
        for pb in arm.pose.bones:
            pb.pop(rig.PREFERRED_PROP, None)
        assert bpy.ops.allset.mm_joint(action='SET_PREFERRED') == {'FINISHED'}
        assert [pb.name for pb in arm.pose.bones if rig.PREFERRED_PROP in pb] == ["joint2"], "Selected joint only"
        for pb in arm.pose.bones:
            pb.rotation_euler.z = 0.0
        assert bpy.ops.allset.mm_joint(action='ASSUME_PREFERRED') == {'FINISHED'}
        assert (_rz(arm, "joint2"), _rz(arm, "joint3")) == (20.0, 0.0)
        ow.run(ow._BY_KEY["assume_preferred_angle"], bpy.context, {"options": "Hierarchy"})
        assert ow.current("set_preferred_angle")["options"] == "Hierarchy"
        assert bpy.ops.allset.mm_joint(action='SET_PREFERRED') == {'FINISHED'}
        assert sorted(pb.name for pb in arm.pose.bones if rig.PREFERRED_PROP in pb) == ["joint2", "joint3"]
    finally:
        for key in ("set_preferred_angle", "assume_preferred_angle"):
            ow.store(key, None)


def _skinned(groups):
    """A 5-vertex strip skinned to joint1..3 with ``groups`` = {name: [weights per vertex]}."""
    arm = _chain()
    bpy.ops.object.mode_set(mode='OBJECT')
    me = bpy.data.meshes.new("mesh")
    me.from_pydata([(1, 0, z) for z in (0, 2, 4, 6, 8)], [], [])
    ob = bpy.data.objects.new("mesh", me)
    bpy.context.collection.objects.link(ob)
    md = ob.modifiers.new("skinCluster1", 'ARMATURE')
    md.object = arm
    for name, ws in groups.items():
        vg = ob.vertex_groups.new(name=name)
        for i, w in enumerate(ws):
            if w > 0:
                vg.add([i], w, 'REPLACE')
    return ob, arm


def _w(ob, i):
    out = {}
    for g in ob.data.vertices[i].groups:
        out[ob.vertex_groups[g.group].name] = round(g.weight, 4)
    return out


def test_remove_influence_gives_its_share_to_the_rest():
    ob, _arm = _skinned({"joint1": [0.9966, 0, 0, 0, 0], "joint2": [0.0034, 0.9901, 0.8, 0.5, 0],
                         "joint3": [0, 0.0099, 0.2, 0.5, 1.0]})
    assert rig.remove_influence(ob, ["joint3"]) == ["joint3"]
    assert "joint3" not in ob.vertex_groups
    assert _w(ob, 0) == {"joint1": 0.9966, "joint2": 0.0034}
    for i in (1, 2, 3):
        assert _w(ob, i) == {"joint2": 1.0}, (i, _w(ob, i))


def test_remove_unused_takes_only_zero_influences():
    ob, _arm = _skinned({"joint1": [1, 0.5, 0, 0, 0], "joint2": [0, 0.5, 1, 1, 1], "joint3": [0, 0, 0, 0, 0]})
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    assert bpy.ops.allset.remove_unused_influences() == {'FINISHED'}
    assert [g.name for g in ob.vertex_groups] == ["joint1", "joint2"]
    assert _w(ob, 1) == {"joint1": 0.5, "joint2": 0.5}


def test_reset_default_weights_with_vertices_picked():
    ob, _arm = _skinned({"joint1": [1, 0, 0, 0, 0], "joint2": [0, 1, 1, 1, 1]})
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    assert bpy.ops.allset.reset_skin_weights() == {'FINISHED'}
    bind = {i: _w(ob, i) for i in range(5)}
    for g in ob.vertex_groups:
        g.remove(list(range(5)))
    ob.vertex_groups["joint1"].add([0, 1, 2, 3, 4], 1.0, 'REPLACE')
    edited = {i: _w(ob, i) for i in range(5)}
    assert edited != bind
    for v in ob.data.vertices:
        v.select = v.index == 4
    bpy.ops.object.mode_set(mode='EDIT')
    assert bpy.ops.allset.reset_skin_weights() == {'FINISHED'}
    bpy.ops.object.mode_set(mode='OBJECT')
    assert _w(ob, 4) == bind[4], f"the picked vertex gets its bind weights ({_w(ob, 4)} vs {bind[4]})"
    for i in range(4):
        assert _w(ob, i) == edited[i], f"vertex {i} not picked keeps its weights ({_w(ob, i)} vs {edited[i]})"
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    assert bpy.ops.allset.reset_skin_weights() == {'FINISHED'}
    assert {i: _w(ob, i) for i in range(5)} == bind, "the object picked: every vertex"


CUBE = [(x, y, z) for z in (-0.5, 0.5) for y in (-0.5, 0.5) for x in (-0.5, 0.0, 0.5)]


def _mesh(name):
    me = bpy.data.meshes.new(name)
    me.from_pydata(CUBE, [], [])
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    return ob


def test_blend_shape_add_names_the_target_after_its_object():
    _fresh()
    base, a, b = _mesh("base"), _mesh("tgtA"), _mesh("tgtB")
    a.data.vertices[2].co.z += 1.0
    b.data.vertices[3].co.x += 1.0
    for targets in ((a,), (b,)):
        for ob in bpy.data.objects:
            ob.select_set(ob in targets or ob == base)
        bpy.context.view_layer.objects.active = base
        assert bpy.ops.allset.blend_shape() == {'FINISHED'}
    key = base.data.shape_keys
    assert [kb.name for kb in key.key_blocks] == ["Basis", "tgtA", "tgtB"]
    assert key.key_blocks["tgtB"].value == 0.0
    assert (key.key_blocks["tgtB"].data[3].co - b.data.vertices[3].co).length < 1e-6


def test_flip_and_mirror_target_across_x():
    _fresh()
    base = _mesh("base")
    base.shape_key_add(name="Basis")
    kb = base.shape_key_add(name="tgt")
    i = CUBE.index((-0.5, -0.5, -0.5))
    j = CUBE.index((0.5, -0.5, -0.5))
    kb.data[i].co = Vector(CUBE[i]) + Vector((0.5, 0.0, 0.3))
    key = base.data.shape_keys
    index = list(key.key_blocks).index(kb)
    shape_editor.flip(key, index, 0)
    assert (kb.data[i].co - Vector(CUBE[i])).length < 1e-6, "the moved point goes back"
    assert (kb.data[j].co - (Vector(CUBE[j]) + Vector((-0.5, 0.0, 0.3)))).length < 1e-6, "its partner moves mirrored"
    shape_editor.flip(key, index, 0)
    shape_editor.mirror(key, index, 0, 'POSITIVE')
    assert all((p.co - Vector(c)).length < 1e-6 for p, c in zip(kb.data, CUBE)), \
        "+X to -X with nothing moved on +X: the -X move is gone"
