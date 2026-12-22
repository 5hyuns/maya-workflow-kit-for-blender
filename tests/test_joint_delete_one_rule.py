"""Deleting joints, one rule for every entry, like Maya: Edit > Delete, the Delete key, the script command delete
with names and with the selection all delete the joints with the joints below them and the objects parented under
them (nothing is re-parented), every picked skeleton at once, and leave nothing selected."""
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
picked_nodes = import_module(kit.MODULE + ".operators.picked_nodes")


def _clean():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)


def _skeleton(first, x):
    """joint<first> > joint<first+1> > joint<first+2>, pCube<n> parented under the middle joint."""
    cmds.select(cl=True)
    names = [cmds.joint(p=(x, 0, z)) for z in (0, 2, 4)]
    assert names == [f"joint{first + i}" for i in range(3)], names
    cube = cmds.polyCube()[0]
    cmds.parent(cube, names[1])
    return names, cube


def _joints():
    return sorted(b.name for o in bpy.data.objects if o.type == 'ARMATURE' for b in o.data.bones)


def _pick_joints(names):
    """Pick joints the way the viewport does (Pose Mode, every skeleton they are in)."""
    arms = [o for o in bpy.data.objects if o.type == 'ARMATURE']
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    want = [o for o in arms if any(n in o.data.bones for n in names)]
    for o in bpy.context.view_layer.objects:
        o.select_set(o in want)
    bpy.context.view_layer.objects.active = want[-1]
    bpy.ops.object.mode_set(mode='POSE')
    for o in want:
        for pb in o.pose.bones:
            pb.select = pb.name in names
        o.data.bones.active = o.data.bones.get(names[-1]) or o.data.bones.active


def _run(entry, names):
    if entry == "menu":
        _pick_joints(names)
        assert bpy.ops.allset.menu_item(item="Edit/Delete") == {'FINISHED'}
    elif entry == "key":
        _pick_joints(names)
        assert bpy.ops.allset.delete_joints() == {'FINISHED'}       # Delete / Backspace in Pose Mode
    elif entry == "cmds names":
        cmds.select(cl=True)
        assert picked_nodes.nodes(bpy.context) == []
        cmds.delete(*names)
    elif entry == "cmds selection":
        _pick_joints(names)
        cmds.delete()


ENTRIES = ("menu", "key", "cmds names", "cmds selection")


def _check(entry, left, cubes_gone, cubes_left=()):
    assert _joints() == sorted(left), (entry, _joints())
    for c in cubes_gone:
        assert c not in bpy.data.objects, (entry, c, "an object under a deleted joint is deleted with it")
    for c in cubes_left:
        assert c in bpy.data.objects, (entry, c)
    assert picked_nodes.nodes(bpy.context) == [], (entry, picked_nodes.nodes(bpy.context))


def test_one_skeleton_every_entry():
    for entry in ENTRIES:
        _clean()
        (j1, j2, j3), cube = _skeleton(1, 0)
        _run(entry, [j2])
        _check(entry, [j1], [cube])


def test_two_skeletons_at_once_every_entry():
    for entry in ENTRIES:
        _clean()
        (a1, a2, _a3), cube_a = _skeleton(1, 0)
        (b1, b2, _b3), cube_b = _skeleton(4, 3)
        _run(entry, [a2, b2])
        _check(entry, [a1, b1], [cube_a, cube_b])


def test_object_under_a_kept_joint_stays():
    for entry in ENTRIES:
        _clean()
        (j1, j2, j3), cube = _skeleton(1, 0)
        keep = cmds.polyCube()[0]
        cmds.parent(keep, j1)
        _run(entry, [j3])
        _check(entry, [j1, j2], [], [cube, keep])
        ob = bpy.data.objects[keep]
        assert ob.parent_type == 'BONE' and ob.parent_bone == j1, (entry, ob.parent_type, ob.parent_bone)
