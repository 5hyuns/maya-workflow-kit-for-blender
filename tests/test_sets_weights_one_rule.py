"""A set's members and a constraint's weight act the same whichever way they are reached, like Maya: selecting a set
(Quick Select Sets, the Outliner) picks every member, hidden and unselectable ones too, like the Display Layer
Editor's Select Objects; the Attribute Editor's Weight of a one-target constraint is the Channel Box's weight (any
weight above 0 = fully on the target)."""

from importlib import import_module

import bpy

import kit


def mod(name):
    return import_module(kit.MODULE + "." + name)


sets = mod("operators.sets")
pick = mod("ui.outliner_tree_select")
multi = mod("operators.constrain_multi")
ow = mod("operators.option_windows")
ae_rows = mod("ui.ae_rows")


def clear():
    if bpy.context.active_object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)


def cubes():
    obs = []
    for i in range(3):
        bpy.ops.mesh.primitive_cube_add(size=1, location=(i * 2, 0, 0))
        bpy.context.object.name = f"pCube{i + 1}"
        obs.append(bpy.context.object)
    obs[1].hide_set(True)            # hidden
    obs[2].hide_select = True        # unselectable (a Template layer's look)
    return obs


def picked(context):
    return {ob.name for ob in context.selected_objects} | {ob.name for ob in pick.picked_unselectable(context)}


def test_selecting_a_set_picks_hidden_and_unselectable_members():
    for text in ("", sets.QUICK):
        clear()
        obs = cubes()
        coll = sets.create("set1", obs, text=text)
        for ob in bpy.context.view_layer.objects:
            ob.select_set(False)
        assert bpy.ops.allset.select_set_members(name=coll.name) == {'FINISHED'}
        got = picked(bpy.context)
        assert got == {"pCube1", "pCube2", "pCube3"}, (text, got)


def test_set_and_layer_members_go_through_one_pick():
    clear()
    obs = cubes()
    coll = sets.create("set1", obs)
    sets.select_members(bpy.context, coll)
    from_set = picked(bpy.context)
    for ob in bpy.context.view_layer.objects:
        ob.select_set(False)
    pick.pick(bpy.context, obs)
    assert picked(bpy.context) == from_set == {"pCube1", "pCube2", "pCube3"}, from_set


def test_ae_weight_is_the_channel_box_weight():
    clear()
    tgt = bpy.data.objects.new("locator1", None)
    drv = bpy.data.objects.new("pCube1", None)
    for o in (tgt, drv):
        bpy.context.scene.collection.objects.link(o)
    for o in bpy.context.scene.objects:
        o.select_set(False)
    tgt.select_set(True)
    drv.select_set(True)
    bpy.context.view_layer.objects.active = drv
    res = ow.run(ow._BY_KEY["point_constraint"], bpy.context, {"maintain_offset": False})
    assert not isinstance(res, str), res
    con = drv.constraints[-1]
    if multi.single_weight(con) is not None:
        raise kit.Skip("the constraint has its own weight from the start: nothing for the Attribute Editor to make")
    assert multi.single_applies(con), "a one-target Maya constraint"
    ae_rows._own_weight_later(con)          # what drawing the Attribute Editor's constraint tab asks for
    for key in list(ae_rows._weights_due):
        ae_rows._weights_due.discard(key)
        multi.ensure_single_weight(bpy.data.objects[key[0]].path_resolve(key[1]))
    prop = multi.single_weight(con)
    assert prop is not None, "the Attribute Editor's Weight is the Channel Box's weight"
    drv[prop] = 0.5
    drv.id_data.update_tag()
    tgt.location.x = 4
    bpy.context.view_layer.update()
    assert abs(drv.matrix_world.translation.x - 4) < 1e-4, drv.matrix_world.translation   # fully on, like Maya


def test_object_template_and_layer_template_are_separate():
    dl = mod("ui.display_layers")
    clear()
    bpy.ops.mesh.primitive_cube_add(size=1)
    ob = bpy.context.object
    layer = dl.new_layer(bpy.context.scene, [ob])
    layer.allset_layer.display_type = "TEMPLATE"
    dl.apply_layer(layer)
    assert ob.hide_select, "a Template layer makes its members unselectable"
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    with bpy.context.temp_override(selected_objects=[ob]):
        assert bpy.ops.allset.object_display(kind='TEMPLATE') == {'FINISHED'}
    assert bpy.ops.allset.object_display(kind='UNTEMPLATE') == {'FINISHED'}
    assert ob.hide_select, "taking the object's Template off leaves its layer's Template on (Maya)"
    with bpy.context.temp_override(selected_objects=[ob]):      # picked by name, like Maya's select
        assert bpy.ops.allset.object_display(kind='TEMPLATE') == {'FINISHED'}
    layer.allset_layer.display_type = "NORMAL"
    dl.apply_layer(layer)
    assert ob.hide_select and ob.display_type == 'WIRE', "a Normal layer gives back the object's own Template"
    bpy.ops.allset.object_display(kind='UNTEMPLATE')
    assert not ob.hide_select and ob.display_type != 'WIRE', "and then Untemplate makes it selectable"


def _skeleton():
    arm = bpy.data.armatures.new("skel")
    ob = bpy.data.objects.new("joint1", arm)
    bpy.context.scene.collection.objects.link(ob)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='EDIT')
    prev = None
    for i in range(3):
        eb = arm.edit_bones.new(f"joint{i + 1}")
        eb.head, eb.tail = (0, 0, i), (0, 0, i + 1)
        if prev is not None:
            eb.parent, eb.use_connect = prev, True
        prev = eb
    bpy.ops.object.mode_set(mode='POSE')
    return ob


def test_a_set_of_picked_joints_holds_those_joints():
    cb = mod("ui.channel_box")
    clear()
    ob = _skeleton()
    for pb in ob.pose.bones:
        cb.set_bone_selected(pb, pb.name in ("joint2", "joint3"))
    assert bpy.ops.allset.create_set(name="jset") == {'FINISHED'}
    coll = sets.get("jset")
    assert sets.joint_members(coll, bpy.context.scene) == {ob: ["joint2", "joint3"]}, \
        sets.joint_members(coll, bpy.context.scene)
    cmds = mod("command_line.cmds_shim")
    assert cmds.sets("jset", q=True) == ["joint2", "joint3"], cmds.sets("jset", q=True)
    for pb in ob.pose.bones:
        cb.set_bone_selected(pb, False)
    assert bpy.ops.allset.select_set_members(name="jset") == {'FINISHED'}
    picked = sorted(pb.name for pb in ob.pose.bones if cb.bone_selected(pb))
    assert picked == ["joint2", "joint3"], picked


def test_dropping_joints_on_a_set_in_the_outliner_adds_them():
    from types import SimpleNamespace
    edit = mod("ui.outliner_tree_edit")
    clear()
    ob = _skeleton()
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.mesh.primitive_cube_add()
    cube = bpy.context.object
    coll = sets.create("dset")
    target = SimpleNamespace(kind='SET', ob="dset", sub="")
    changed, _msg = edit._drop(bpy.context, [('JOINT', ob.name, "joint1"), ('JOINT', ob.name, "joint3"),
                                             ('OBJECT', cube.name, "")], target, 'INTO')
    assert sets.joint_members(coll, bpy.context.scene) == {ob: ["joint1", "joint3"]}, sets.joint_members(coll)
    assert list(coll.objects) == [cube] and changed == 3, (list(coll.objects), changed)
