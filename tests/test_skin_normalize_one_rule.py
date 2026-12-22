"""Skin > Normalize Weights normalizes the skin's joint weights only, like Maya (whose skinCluster holds only its
influences): another vertex group on the mesh is left out of the sum and keeps its weights; with vertices picked in
component mode only those change. The same rule the kit's other skin steps normalize by."""
from importlib import import_module

import bpy
from mathutils import Vector

import kit

joints = import_module(kit.MODULE + ".operators.joints")
skin = import_module(kit.MODULE + ".operators.skin")
influences = import_module(kit.MODULE + ".operators.skin_influences")


def _skinned():
    """joint1 > joint2 > joint3 up Z, a subdivided box bound to it, a mask group at 0.5 on every vertex and every
    joint weight halved (joint sums 0.5); the box selected and active in Object Mode."""
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    arm = joints.new_skeleton(bpy.context)
    parent, names = None, []
    for z in (0.0, 1.0, 2.0):
        parent = joints.add_joint(arm, Vector((0, 0, z)), parent, length=0.5)
        names.append(parent)
    joints.finish(bpy.context, arm, names)
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 1.0), scale=(0.3, 0.3, 1.2))
    box = bpy.context.active_object
    skin.bind_skin(bpy.context, arm, [box])
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    mask = box.vertex_groups.new(name="mask")
    mask.add(range(len(box.data.vertices)), 0.5, 'REPLACE')
    joint_idx = {box.vertex_groups[n].index for n in names if n in box.vertex_groups}
    for v in box.data.vertices:
        for g in v.groups:
            if g.group in joint_idx:
                g.weight *= 0.5
    for ob in bpy.context.view_layer.objects:
        ob.select_set(ob == box)
    bpy.context.view_layer.objects.active = box
    return box, joint_idx, mask.index


def _sums(box, joint_idx, mask):
    return [(round(sum(g.weight for g in v.groups if g.group in joint_idx), 4),
             round(next(g.weight for g in v.groups if g.group == mask), 4)) for v in box.data.vertices]


def test_menu_normalizes_joint_weights_only():
    box, joint_idx, mask = _skinned()
    assert bpy.ops.allset.menu_item(item="Skin/Normalize Weights/Normalize Weights") == {'FINISHED'}
    menu = _sums(box, joint_idx, mask)
    assert all(s == (1.0, 0.5) for s in menu), menu
    box, joint_idx, mask = _skinned()
    influences.normalize(box)                           # the kit's own normalize step
    assert _sums(box, joint_idx, mask) == menu


def test_picked_vertices_only():
    box, joint_idx, mask = _skinned()
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='DESELECT')
    bpy.ops.object.mode_set(mode='OBJECT')
    box.data.vertices[0].select = True
    bpy.ops.object.mode_set(mode='EDIT')
    assert bpy.ops.allset.menu_item(item="Skin/Normalize Weights/Normalize Weights") == {'FINISHED'}
    bpy.ops.object.mode_set(mode='OBJECT')
    got = _sums(box, joint_idx, mask)
    assert got[0] == (1.0, 0.5) and all(s == (0.5, 0.5) for s in got[1:]), got
