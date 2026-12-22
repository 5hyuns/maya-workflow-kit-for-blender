"""Parent follows one rule from P / Edit > Parent and maya.cmds parent, like Maya: the children end up under the
last picked node, keep their place, and become the selection; a joint can be the parent from either entry."""
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
dag = import_module(kit.MODULE + ".operators.dag")


def _scene():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    col = bpy.context.scene.collection
    out = []
    for name, loc in (("pCube1", (2, 0, 0)), ("pSphere1", (0, 0, 3))):
        ob = bpy.data.objects.new(name, None)
        ob.location = loc
        col.objects.link(ob)
        out.append(ob)
    bpy.context.view_layer.update()
    return out


def _picked():
    return [o.name for o in dag.picked(bpy.context)]


def test_every_parent_entry_leaves_the_children_selected():
    for entry in ("key", "cmds"):
        cube, sphere = _scene()
        dag.set_picked(bpy.context, [cube, sphere])
        if entry == "key":
            assert bpy.ops.allset.parent() == {'FINISHED'}
        else:
            assert cmds.parent("pCube1", "pSphere1") == ["pCube1"]
        assert cube.parent == sphere, entry
        assert _picked() == ["pCube1"], (entry, _picked())
        bpy.context.view_layer.update()
        assert tuple(round(v, 4) for v in cube.matrix_world.translation) == (2, 0, 0), entry


def test_cmds_parent_under_a_joint():
    cube, _sphere = _scene()
    cmds.select(clear=True)
    cmds.joint(p=(0, 0, 0))
    arm = bpy.context.object
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    joint = arm.data.bones[0].name
    assert cmds.parent("pCube1", joint) == ["pCube1"]
    bpy.context.view_layer.update()
    assert cube.parent == arm and cube.parent_bone == joint, (cube.parent, cube.parent_bone)
    assert tuple(round(v, 4) for v in cube.matrix_world.translation) == (2, 0, 0)
    assert _picked() == ["pCube1"], _picked()
