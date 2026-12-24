"""Joint Tool > Symmetry (#792): each joint also gets one on the other side of the plane across the chosen scene axis,
oriented like Mirror Joints with Behavior; undo and redo inside the tool take the pair; the first joint ends selected."""

import json
from importlib import import_module

import bpy
from mathutils import Vector

import kit

joints = import_module(kit.MODULE + ".operators.joints")
joint_tool = import_module(kit.MODULE + ".operators.joint_tool")
rig_windows = import_module(kit.MODULE + ".operators.option_windows_rig")

POINTS = [(2.0, 0.3, 4.0), (4.0, 0.0, 2.0), (5.0, 0.5, 0.0)]
UP = Vector((0.0, 0.0, 1.0))


def _clean():
    if bpy.context.object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)


def _close(a, b, tol=1e-5):
    return (Vector(a) - Vector(b)).length < tol


def _heads(ob):
    return {b.name: ob.matrix_world @ b.head_local for b in ob.data.bones}


def _parents(ob):
    return {b.name: b.parent.name if b.parent else None for b in ob.data.bones}


def _selected(ob):
    return joints.selected_joint_names(ob)


def _create(**props):
    assert bpy.ops.allset.joint_tool(points=json.dumps(POINTS), **props) == {'FINISHED'}
    return bpy.context.object


class _Tool:
    """The operator's placing methods without its modal loop."""

    def __init__(self, symmetry):
        self.symmetry = symmetry
        self._reset()

    def click(self, point, up=UP):
        created = self._ob is None
        if created:
            self._ob = joint_tool.new_skeleton(bpy.context)
        return self._add_pair(bpy.context, point, up, created)


for _name in ("_reset", "_opposite", "_add_pair", "_undo_joint"):
    setattr(_Tool, _name, getattr(joint_tool.ALLSET_OT_joint_tool, _name))
_Tool._any_view = staticmethod(lambda context: None)


def test_off_places_one_side():
    _clean()
    ob = _create()
    assert sorted(_heads(ob)) == ["joint1", "joint2", "joint3"], list(_heads(ob))


def test_each_axis_places_a_second_chain():
    for axis, sign in (("X", (-1, 1, 1)), ("Y", (1, -1, 1)), ("Z", (1, 1, -1))):
        _clean()
        ob = _create(symmetry=axis)
        heads, parents = _heads(ob), _parents(ob)
        assert parents == {"joint1": None, "joint2": None, "joint3": "joint1", "joint4": "joint2",
                           "joint5": "joint3", "joint6": "joint4"}, (axis, parents)
        for i, p in enumerate(POINTS):
            assert _close(heads[f"joint{2 * i + 1}"], p), (axis, i, heads)
            assert _close(heads[f"joint{2 * i + 2}"], [a * s for a, s in zip(p, sign)]), (axis, i, heads)
        assert _selected(ob) == ["joint1"], _selected(ob)
        assert all(import_module(kit.MODULE + ".ui.cb_nodes").rotate_order(pb) == 'XYZ' for pb in ob.pose.bones)     # rotate order xyz in the joint's axes


def test_other_side_is_oriented_like_mirror_joints():
    for props in ({}, {"secondary_axis": "Z"}, {"orient_world": True}):
        _clean()
        ob = _create(symmetry="X", **props)
        twins = {n: (joints.maya_bone_frame(ob.data.bones[n]), ob.data.bones[n].matrix_local.copy(),
                     ob.data.bones[n].get(joints.RADIUS)) for n in ("joint2", "joint4", "joint6")}
        _clean()
        ob = _create(**props)
        bpy.ops.object.mode_set(mode='EDIT')
        new = joints.mirror(ob, ["joint1"], plane="YZ", behavior=True)
        bpy.ops.object.mode_set(mode='POSE')
        for (name, (frame, bone, radius)), other in zip(twins.items(), new):
            b = ob.data.bones[other]
            f = joints.maya_bone_frame(b)
            assert all(_close(frame.col[i], f.col[i], 1e-4) for i in range(3)), (props, name, frame, f)
            assert all(_close(bone.to_3x3().col[i], b.matrix_local.to_3x3().col[i], 1e-4) for i in range(3)), (props, name)
            assert radius is not None and abs(radius - ob.data.bones[f"joint{new.index(other) + 1}"][joints.RADIUS]) < 1e-5


def test_branch_mirrors_about_the_joint():
    _clean()
    tool = _Tool("X")
    ob = joint_tool.new_skeleton(bpy.context)
    root = joint_tool.add_joint(ob, (1.0, 0.0, 5.0))
    tool._ob, tool._parent, tool._top, tool._center = ob, root, root, Vector((1.0, 0.0, 5.0))
    a = tool.click((3.0, 0.0, 4.0))
    b = tool.click((4.0, 0.0, 1.0))
    ebs, mw = ob.data.edit_bones, ob.matrix_world
    ta, tb = tool._twins[a], tool._twins[b]
    assert (ebs[a].parent.name, ebs[ta].parent.name, ebs[b].parent.name, ebs[tb].parent.name) == (root, root, a, ta)
    assert _close(mw @ ebs[ta].head, (-1.0, 0.0, 4.0)) and _close(mw @ ebs[tb].head, (-2.0, 0.0, 1.0))
    # both gone, the branch joint's own tail back
    tool._undo_joint(bpy.context)
    tool._undo_joint(bpy.context)
    assert [e.name for e in ebs] == [root] and not tool._twins and _close(ebs[root].tail - ebs[root].head, UP)


def test_first_pair_on_the_plane_can_be_dragged_apart():
    """Placed on the plane through the branch joint, the two start at one point; each then follows its own side."""
    _clean()
    tool = _Tool("X")
    ob = joint_tool.new_skeleton(bpy.context)
    root = joint_tool.add_joint(ob, (0.0, 0.0, 5.0))
    tool._ob, tool._parent, tool._top = ob, root, root
    a = tool.click((0.0, 0.0, 3.0))
    twin = tool._twins[a]
    assert joint_tool.move_joint(ob, a, (2.0, 0.0, 3.0))
    assert joint_tool.move_joint(ob, twin, tool._opposite((2.0, 0.0, 3.0)))
    ebs, mw = ob.data.edit_bones, ob.matrix_world
    assert _close(mw @ ebs[a].head, (2.0, 0.0, 3.0)), mw @ ebs[a].head
    assert _close(mw @ ebs[twin].head, (-2.0, 0.0, 3.0)), mw @ ebs[twin].head


def test_undo_takes_back_a_pair():
    _clean()
    tool = _Tool("X")
    first = tool.click(POINTS[0])
    ob = tool._ob
    ebs = ob.data.edit_bones
    tails = {e.name: e.tail.copy() for e in ebs}
    tool.click(POINTS[1])
    assert len(ebs) == 4
    tool._undo_joint(bpy.context)
    assert {e.name for e in ebs} == {first, tool._twins[first]}
    assert all(_close(e.tail, tails[e.name]) for e in ebs), "the end joints get their tails back"
    tool._undo_joint(bpy.context)
    assert tool._ob is None and not tool._twins and not [o for o in bpy.data.objects if o.type == 'ARMATURE']


def test_ik_handle_on_the_placed_side_only():
    _clean()
    _create(symmetry="X", create_ik=True)
    ob = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    with_ik = [pb.name for pb in ob.pose.bones if any(c.type == 'IK' for c in pb.constraints)]
    assert len(with_ik) == 1 and int(with_ik[0][5:]) % 2 == 1, with_ik


def test_window_value_reaches_the_tool():
    w = import_module(kit.MODULE + ".operators.option_windows")._BY_KEY["joint_tool"]
    values = {f.name: f.default for f in w.fields}
    assert rig_windows.joint_tool_props(values)["symmetry"] == "OFF"
    for label, key in (("X-Axis", "X"), ("Y-Axis", "Y"), ("Z-Axis", "Z")):
        assert rig_windows.joint_tool_props(dict(values, symmetry=label))["symmetry"] == key
    del values["symmetry"]                       # options saved by an older version
    assert rig_windows.joint_tool_props(values)["symmetry"] == "OFF"
