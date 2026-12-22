"""A new joint takes the lowest free jointN among every node name of the scene, whichever way it is made, like Maya:
the Joint Tool and the script command joint both skip a name an object already has."""
import json
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")


def _clean():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for arm in list(bpy.data.armatures):
        bpy.data.armatures.remove(arm)


def _scene():
    """An empty scene with a mesh object called joint1."""
    _clean()
    mesh = bpy.data.objects.new("joint1", bpy.data.meshes.new("joint1Shape"))
    bpy.context.scene.collection.objects.link(mesh)
    cmds.select(cl=True)


def _joint_tool():
    k = import_module(kit.MODULE + ".operators.units").maya_unit(bpy.context.scene)
    pts = [[c * k for c in p] for p in ((0.0, 0.0, 0.0), (0.0, 0.0, 2.0))]
    assert bpy.ops.allset.joint_tool(points=json.dumps(pts)) == {'FINISHED'}
    return [b.name for b in bpy.context.object.data.bones]


def _script():
    return [cmds.joint(p=(0, 0, 0)), cmds.joint(p=(0, 0, 2))]


ENTRIES = {"Skeleton > Create Joints (Joint Tool)": _joint_tool, "script joint": _script}


def test_new_joints_skip_an_object_name():
    got = {}
    for name, entry in ENTRIES.items():
        _scene()
        got[name] = entry()
    assert all(names == ["joint2", "joint3"] for names in got.values()), got
