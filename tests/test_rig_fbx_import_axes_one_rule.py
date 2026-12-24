"""A rig FBX joint reads its file's numbers, like Maya: its axes as the file gives them are its Maya frame
(``joint_frames.MAYA_FRAME``, written by the rig FBX import), so the one owner of a joint's axes
(``cb_nodes.joint_axis_map``) gives the Channel Box, getAttr, the Rotate Order and its children's Translate the
file's Rotate, Translate, Scale and Rotate Order at every frame (the file: a kit rig written by the kit's FBX
export)."""

import math
import os
from importlib import import_module

import bpy
from mathutils import Vector

import kit

cb_nodes = import_module(kit.MODULE + ".ui.cb_nodes")
cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
fbx_rig = import_module(kit.MODULE + ".operators.fbx_rig")
fbx_rig_import = import_module(kit.MODULE + ".operators.fbx_rig_import")

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tmp", "test_rig_fbx_import_axes")
NAMES = ("root", "spine", "head")
ORDERS = {"root": 'XYZ', "spine": 'YZX', "head": 'ZXY'}
# Rotate keys (degrees); every joint at Rotate 0 on frame 1, the frame the file is written at (a rig bound at
# Rotate 0, so the file's Rotate keys turn about the joint's own axes and import as the same keys)
KEYS = {"root": ((1, (0.0, 0.0, 0.0)), (5, (0.0, 20.0, 0.0)), (10, (10.0, 90.0, -5.0))),
        "spine": ((1, (0.0, 0.0, 0.0)), (6, (30.0, 15.0, 50.0)), (10, (-20.0, 5.0, -30.0))),
        "head": ((1, (0.0, 0.0, 0.0)), (4, (5.0, 0.0, 0.0)), (10, (-40.0, 10.0, 20.0)))}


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


def _rig(scene):
    arm = bpy.data.armatures.new("skeleton1")
    rig = bpy.data.objects.new("skeleton1", arm)
    scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode='EDIT')
    pts = (Vector((0, 0, 0)), Vector((0, -0.02, 0.05)), Vector((0, 0, 0.1)))
    prev = None
    for i, name in enumerate(NAMES):
        eb = arm.edit_bones.new(name)
        eb.head = pts[i]
        eb.tail = pts[i + 1] if i + 1 < 3 else pts[i] + Vector((0, 0, 0.02))
        if prev is not None:
            eb.parent, eb.use_connect = prev, True
        prev = eb
    bpy.ops.object.mode_set(mode='POSE')
    for name in NAMES:
        pb = rig.pose.bones[name]
        cb_nodes.set_rotate_order(pb, ORDERS[name])
        for f, deg in KEYS[name]:
            pb.rotation_euler = cb_nodes.joint_rotation(pb, [math.radians(d) for d in deg])
            pb.keyframe_insert("rotation_euler", frame=f)
    bpy.ops.object.mode_set(mode='OBJECT')
    return rig


def _file_values(scene, path):
    """{(frame, joint): values} of the joints as the file holds them (Lcl Rotation / Translation / Scaling, the
    RotationOrder)."""
    tree, _version = fbx_rig.load(path)
    index = fbx_rig.Index(tree)
    joints = [fbx_rig_import.Joint(index, uid, fbx_rig_import.file_fps(tree, scene)) for uid in index.limbs()]
    scratch = fbx_rig_import.Scratch()
    out = {}
    try:
        for j in joints:
            for n, keys in j.keys.items():
                scratch.add(f"{j.uid}:{n}", keys, 1.0)
        for f in range(1, 11):
            for j in joints:
                v = fbx_rig_import.joint_values(j, scratch, f)
                vals = {"rotate": list(v["r"]), "getAttr rotate": list(v["r"]), "getAttr scale": list(v["s"]),
                        "rotate order": j.order}
                if j.name != "root":                  # a root joint's Translate is in the kit's world axes
                    vals["getAttr translate"] = list(v["t"])
                out[(f, j.name)] = vals
    finally:
        scratch.close()
    return out


def _read(scene, rig):
    out = {}
    for f in range(1, 11):
        scene.frame_set(f)
        for name in NAMES:
            pb = rig.pose.bones[name]
            out[(f, name)] = {
                "rotate": [math.degrees(x) for x in cb_nodes.joint_rotate(pb)],
                "getAttr rotate": list(cmds.getAttr(name + ".rotate")[0]),
                "getAttr translate": list(cmds.getAttr(name + ".translate")[0]),
                "getAttr scale": list(cmds.getAttr(name + ".scale")[0]),
                "rotate order": cb_nodes.rotate_order(pb),
            }
    return out


def exported_rig():
    """A keyed kit rig written by the kit's FBX export, the scene then emptied. Returns the file's path."""
    scene = _scene()
    _rig(scene)
    scene.frame_set(1)
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, "rig.fbx")
    for ob in scene.objects:
        ob.select_set(True)
    res = bpy.ops.allset.file_export_all('EXEC_DEFAULT', export_type='FBX', filepath=path, animation=True)
    assert res == {'FINISHED'}, res
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    return path


def test_imported_joint_reads_the_file_values():
    scene = bpy.context.scene
    path = exported_rig()
    assert bpy.ops.allset.file_import('EXEC_DEFAULT', filepath=path) == {'FINISHED'}
    arm = next(o for o in scene.objects if o.type == 'ARMATURE')
    want = _file_values(scene, path)
    got = _read(scene, arm)
    bad = []
    for key, w in want.items():
        g = got[key]
        for what, wv in w.items():
            gv = g[what]
            ok = gv == wv if isinstance(wv, str) else max(abs(a - b) for a, b in zip(gv, wv)) < 1e-3
            if not ok:
                bad.append((key, what, wv, gv))
    assert not bad, bad[:6]
    for name in NAMES:                    # the file's Rotate keys turn about bone axes: one bone channel each
        assert cb_nodes.joint_axis_map(arm.pose.bones[name])[1], name
