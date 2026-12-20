"""The weight-sum modifier of an unnormalised skin goes with the skin, and no data-block is freed while Blender tells
the handlers about the update: the handlers after that read the update's data-blocks."""

import bpy


def _skin():
    """A triangle skinned to one bone, with weight normalization off (so it has the weight-sum modifier)."""
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.ops.object.armature_add()
    arm = bpy.context.active_object
    me = bpy.data.meshes.new("sumMesh")
    me.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    ob = bpy.data.objects.new("sumMesh", me)
    bpy.context.scene.collection.objects.link(ob)
    ob.vertex_groups.new(name=arm.data.bones[0].name).add([0, 1, 2], 0.5, 'REPLACE')
    md = ob.modifiers.new("skinCluster1", 'ARMATURE')
    md.object = arm
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    assert bpy.ops.allset.skin_normalize_mode(mode="NONE") == {'FINISHED'}
    assert [m.type for m in ob.modifiers] == ['ARMATURE', 'NODES']
    bpy.context.view_layer.update()
    return ob, md


def test_no_node_group_is_freed_while_the_handlers_run():
    counts, names = [], []

    def first(_scene, _depsgraph):
        counts.append(len(bpy.data.node_groups))

    def last(_scene, depsgraph):
        counts.append(len(bpy.data.node_groups))
        names.extend(u.id.original.name for u in depsgraph.updates)

    ob, md = _skin()
    handlers = bpy.app.handlers.depsgraph_update_post
    handlers.insert(0, first)
    handlers.append(last)
    try:
        ob.modifiers.remove(md)
        bpy.context.view_layer.update()
    finally:
        handlers.remove(first)
        handlers.remove(last)
    assert not list(ob.modifiers), [m.name for m in ob.modifiers]
    assert names and min(counts) == counts[0], f"node groups during the update: {counts}"


def test_the_left_node_group_is_not_saved():
    ob, md = _skin()
    tree = ob.modifiers[1].node_group
    ob.modifiers.remove(md)
    bpy.context.view_layer.update()
    assert tree.users == 0 and not tree.use_fake_user


def test_post_normalization_removes_the_node_group_at_once():
    ob, _md = _skin()
    before = len(bpy.data.node_groups)
    assert bpy.ops.allset.skin_normalize_mode(mode="POST") == {'FINISHED'}
    assert [m.type for m in ob.modifiers] == ['ARMATURE'] and len(bpy.data.node_groups) == before - 1
