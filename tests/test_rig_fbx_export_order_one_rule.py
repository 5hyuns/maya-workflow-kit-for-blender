"""A kit rig's FBX export writes each joint like Maya: its Rotate Order as the joint's RotationOrder, its Rotate
values and keys as Lcl Rotation in that order, about the joint's own axes; the file read back by the kit's rig FBX
import gives the same pose, Channel Box Rotate and Rotate Order at every frame."""

import math
import os
from importlib import import_module

import bpy
from mathutils import Vector

import kit

cb_nodes = import_module(kit.MODULE + ".ui.cb_nodes")
fbx_rig = import_module(kit.MODULE + ".operators.fbx_rig")
fbx_rig_import = import_module(kit.MODULE + ".operators.fbx_rig_import")

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tmp", "test_rig_fbx_export_order")
NAMES = ("root", "spine", "head")
ORDERS = {"root": 'ZXY', "spine": 'YZX', "head": 'XZY'}
FRAMES = (1, 4, 7, 10)
# Rotate keys (degrees). The file is written at frame 1; the round trip has every joint at Rotate 0 there (the rig
# FBX import takes the joints' rest from the file's values at that frame)
KEYS = {"root": ((1, (0.0, 0.0, 0.0)), (4, (10.0, 20.0, 30.0)), (10, (-15.0, 60.0, 25.0))),
        "spine": ((1, (0.0, 0.0, 0.0)), (4, (10.0, 20.0, 30.0)), (7, (35.0, -10.0, 50.0)), (10, (-20.0, 5.0, -30.0))),
        "head": ((1, (0.0, 0.0, 0.0)), (4, (10.0, 20.0, 30.0)), (10, (-40.0, 10.0, 20.0)))}
POSED = {name: ((1, (10.0, 20.0, 30.0)),) + keys[1:] for name, keys in KEYS.items()}   # Rotate 10 20 30 at frame 1


def _scene():
    if bpy.context.active_object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    scene = bpy.context.scene
    scene.unit_settings.system, scene.unit_settings.length_unit = 'METRIC', 'CENTIMETERS'
    scene.frame_start, scene.frame_end = 1, 10
    return scene


def _rig(scene, keys=KEYS):
    arm = bpy.data.armatures.new("skeleton1")
    rig = bpy.data.objects.new("skeleton1", arm)
    scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode='EDIT')
    pts = (Vector((0, 0, 0)), Vector((0.03, -0.02, 0.05)), Vector((0, 0, 0.1)))
    prev = None
    for i, name in enumerate(NAMES):
        eb = arm.edit_bones.new(name)
        eb.head = pts[i]
        eb.tail = pts[i + 1] if i + 1 < 3 else pts[i] + Vector((0, 0.01, 0.02))
        if prev is not None:
            eb.parent, eb.use_connect = prev, True
        prev = eb
    bpy.ops.object.mode_set(mode='POSE')
    for name in NAMES:
        pb = rig.pose.bones[name]
        cb_nodes.set_rotate_order(pb, ORDERS[name])
        for f, deg in keys[name]:
            pb.rotation_euler = cb_nodes.joint_rotation(pb, [math.radians(d) for d in deg])
            pb.keyframe_insert("rotation_euler", frame=f)
    bpy.ops.object.mode_set(mode='OBJECT')
    return rig


def _read(scene, rig):
    out = {}
    for f in FRAMES:
        scene.frame_set(f)
        for name in NAMES:
            pb = rig.pose.bones[name]
            out[(f, name)] = {"rotate": [math.degrees(x) for x in cb_nodes.joint_rotate(pb)],
                              "rotate order": cb_nodes.rotate_order(pb),
                              # the joint's place and Maya axes in the world
                              "world": rig.matrix_world @ pb.matrix @ cb_nodes.joint_axes(pb).to_4x4()}
    return out


def _file(scene, path):
    """{(frame, joint): {"rotate": Lcl Rotation, "rotate order": RotationOrder}} as the file holds them."""
    tree, _version = fbx_rig.load(path)
    index = fbx_rig.Index(tree)
    joints = [fbx_rig_import.Joint(index, uid, fbx_rig_import.file_fps(tree, scene)) for uid in index.limbs()]
    scratch = fbx_rig_import.Scratch()
    out = {}
    try:
        for j in joints:
            for n, keys in j.keys.items():
                scratch.add(f"{j.uid}:{n}", keys, 1.0)
        for f in FRAMES:
            for j in joints:
                out[(f, j.name)] = {"rotate": list(fbx_rig_import.joint_values(j, scratch, f)["r"]),
                                    "rotate order": j.order}
    finally:
        scratch.close()
    return out


def _export(scene):
    scene.frame_set(1)
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, "rig.fbx")
    for ob in scene.objects:
        ob.select_set(True)
    res = bpy.ops.allset.file_export_all('EXEC_DEFAULT', export_type='FBX', filepath=path, animation=True)
    assert res == {'FINISHED'}, res
    return path


def _close(a, b, tol=1e-3):
    return max(abs(x - y) for x, y in zip(a, b)) < tol


def _diff(want, got, what):
    bad = []
    for key, w in want.items():
        g = got.get(key)
        for k in what:
            wv, gv = w[k], g[k] if g is not None else None
            if gv is None:
                ok = False
            elif isinstance(wv, str):
                ok = wv == gv
            elif k == "world":
                ok = all(_close(wv.col[i], gv.col[i], 1e-4) for i in range(4))
            else:
                ok = _close(wv, gv)
            if not ok:
                bad.append((key, k, wv, gv))
    return bad


def test_export_writes_the_joints_rotate_order_and_values():
    scene = _scene()
    rig = _rig(scene, POSED)
    before = _read(scene, rig)
    path = _export(scene)
    bad = _diff(before, _file(scene, path), ("rotate", "rotate order"))
    assert not bad, bad[:6]


def test_round_trip_keeps_pose_rotate_and_order():
    scene = _scene()
    rig = _rig(scene)
    before = _read(scene, rig)
    path = _export(scene)
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    assert bpy.ops.allset.file_import('EXEC_DEFAULT', filepath=path) == {'FINISHED'}
    arm = next(o for o in scene.objects if o.type == 'ARMATURE')
    bad = _diff(before, _read(scene, arm), ("rotate", "rotate order", "world"))
    assert not bad, bad[:6]
