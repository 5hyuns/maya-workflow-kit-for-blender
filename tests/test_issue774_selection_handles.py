"""#774: Display > Transform Display > Selection Handles: the switch per selected joint / object, where the handle is
(the node's own axes, rotation and scale), undo, duplicates, saving, and that nothing is left when the kit is off."""

import math
import os
from importlib import import_module

import bpy
from mathutils import Vector

import kit

sh = import_module(kit.MODULE + ".ui.selection_handles")


def _joints():
    """A chain of three joints along X, in Pose Mode."""
    bpy.ops.wm.read_homefile(use_empty=True)
    data = bpy.data.armatures.new("skel")
    ob = bpy.data.objects.new("skel", data)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    parent = None
    for i in range(3):
        eb = data.edit_bones.new(f"joint{i + 1}")
        eb.head, eb.tail, eb.parent = (i, 0, 0), (i + 1, 0, 0), parent
        parent = eb
    bpy.ops.object.mode_set(mode='POSE')
    return ob


def _pick(ob, *names):
    cb = import_module(kit.MODULE + ".ui.channel_box")
    for pb in ob.pose.bones:
        cb.set_bone_selected(pb, pb.name in names)


def _rows():
    bpy.context.view_layer.update()
    return sh._nodes(bpy.context.view_layer)


def test_each_selected_joint_switches_by_itself():
    ob = _joints()
    ob.pose.bones["joint1"].allset_display_handle = True
    _pick(ob, "joint1", "joint2")
    assert bpy.ops.allset.selection_handles() == {'FINISHED'}
    assert [pb.allset_display_handle for pb in ob.pose.bones] == [False, True, False]
    assert _rows() == [(ob, ["joint2"])]


def test_objects_and_nothing_selected():
    bpy.ops.object.mode_set(mode='OBJECT') if bpy.context.mode != 'OBJECT' else None
    bpy.ops.mesh.primitive_cube_add()
    cube = bpy.context.object
    assert bpy.ops.allset.selection_handles() == {'FINISHED'}
    assert cube.allset_display_handle and (cube, None) in _rows()
    bpy.ops.object.select_all(action='DESELECT')
    assert bpy.ops.allset.selection_handles() == {'CANCELLED'}


def test_the_place_follows_the_joints_own_axes_and_scale():
    ob = _joints()
    pb = ob.pose.bones["joint2"]
    pb.allset_select_handle = (0, 2, 0)
    bpy.context.view_layer.update()
    axes = import_module(kit.MODULE + ".operators.joints").JOINT_AXES
    frame = pb.matrix.to_3x3() @ axes
    (_n, p, _s), = sh._joint_points(ob, ["joint2"])
    assert (p - (pb.head + frame @ Vector((0, 2, 0)))).length < 1e-5 and (p - pb.head).length > 1.99
    still = p.copy()
    pb.scale = (2, 2, 2)
    bpy.context.view_layer.update()
    (_n, p, _s), = sh._joint_points(ob, ["joint2"])
    assert abs((p - pb.head).length - 4) < 1e-4, "its own scale moves it out"
    pb.scale = (1, 1, 1)
    pb.rotation_mode = 'XYZ'
    pb.rotation_euler = (math.radians(90), 0, 0)
    bpy.context.view_layer.update()
    (_n, p, _s), = sh._joint_points(ob, ["joint2"])
    frame = pb.matrix.to_3x3() @ axes
    assert (p - (pb.head + frame @ Vector((0, 2, 0)))).length < 1e-5
    pb.rotation_euler = (0, 0, 0)
    ob.location = (0, 0, 5)
    bpy.context.view_layer.update()
    (_n, p, _s), = sh._joint_points(ob, ["joint2"])
    assert (p - still - Vector((0, 0, 5))).length < 1e-5, "with the skeleton"


def test_the_same_place_in_edit_mode():
    ob = _joints()
    ob.pose.bones["joint2"].allset_select_handle = (0.5, 2, 1)
    bpy.context.view_layer.update()
    (_n, p, _s), = sh._joint_points(ob, ["joint2"])
    p = p.copy()
    bpy.ops.object.mode_set(mode='EDIT')
    (_n, q, _s), = sh._joint_points(ob, ["joint2"])
    assert (p - q).length < 1e-5


def test_a_renamed_deleted_or_duplicated_joint():
    ob = _joints()
    ob.pose.bones["joint2"].allset_display_handle = True
    assert _rows() == [(ob, ["joint2"])]
    ob.data.bones["joint2"].name = "elbow"
    assert sh._joint_points(ob, ["joint2"]) is None, "its old name is gone: looked up again"
    sh._FOUND.clear()
    assert _rows() == [(ob, ["elbow"])]
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.ops.object.duplicate()
    assert sorted(len(n) for _o, n in _rows()) == [1, 1], "the copy has its handle too"
    bpy.ops.object.mode_set(mode='EDIT')
    ebs = bpy.context.object.data.edit_bones
    ebs.remove(ebs["elbow"])
    bpy.ops.object.mode_set(mode='OBJECT')
    assert [o.name for o, _n in _rows()] == [ob.name]


def test_the_kits_joint_duplicate_keeps_the_handle():
    ob = _joints()
    pb = ob.pose.bones["joint2"]
    pb.allset_display_handle, pb.allset_select_handle = True, (0, 2, 0)
    _pick(ob, "joint2")
    before = set(ob.pose.bones.keys())
    assert bpy.ops.allset.duplicate() == {'FINISHED'}
    copies = [p for p in ob.pose.bones if p.name not in before]
    assert len(copies) == 2, "joint2 and the joint below it"
    assert sorted((p.allset_display_handle, tuple(p.allset_select_handle)) for p in copies) == [
        (False, (0, 0, 0)), (True, (0, 2, 0))]


def test_saved_with_the_file():
    ob = _joints()
    pb = ob.pose.bones["joint3"]
    pb.allset_display_handle, pb.allset_select_handle = True, (0, 1, 2)
    bpy.ops.object.mode_set(mode='OBJECT')
    path = os.path.join(bpy.app.tempdir, "handles774.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    (ob, names), = _rows()
    assert names == ["joint3"] and tuple(ob.pose.bones["joint3"].allset_select_handle) == (0, 1, 2)


def test_the_status_line_button_is_a_switch():
    buttons = import_module(kit.MODULE + ".ui.status_line_buttons")
    assert buttons.mask_on(None, "HANDLES")
    buttons.set_mask("HANDLES", False)
    assert not sh.pickable() and not buttons.mask_on(None, "HANDLES")
    buttons.set_mask("HANDLES", True)
    assert sh.pickable()


def test_attribute_editor_rows():
    ae = import_module(kit.MODULE + ".ui.ae_layout")
    for tab in (ae.JOINT, ae.TRANSFORM):
        rows = next(s.rows for s in tab if s.name == "Display")
        labels = {r[2]: r[3] for r in rows if r[0] == "prop"}
        assert labels["allset_display_handle"] == "Display Handle"
        assert labels["allset_select_handle"] == "Selection Handle"
