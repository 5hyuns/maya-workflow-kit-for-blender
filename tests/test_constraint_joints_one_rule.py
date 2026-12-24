"""Constrain > Parent / Point / Orient / Scale on a joint: the menu item and its option box follow the same rule as on
an object (operators/constraint_nodes.constrain), like Maya, which treats a joint like any other transform:
- a point or orient after a parent fails with "Object is already connected." and makes nothing;
- the same type again gives back the node that is there (no second node);
- a parent after a point or an orient keeps both nodes and the parent wins (the joint is posed as with the parent
  alone, also after the driver moves);
- channels that keys set are no reason to fail: the constraint wins and the keys stay.
For a control object and for another joint as the target alike. A joint following an object's rotation takes the
object's axes as its own (Maya's joint axes).

Scene: a skeleton joint1 - joint2 - joint3 (a chain) and a free joint4, a control pCube1 (moved and turned);
joint3 is the driven joint, pCube1 or joint4 the target, picked first.
"""

import math
from importlib import import_module

import bpy
from mathutils import Euler, Matrix, Vector

import kit

cn = import_module(kit.MODULE + ".operators.constraint_nodes")
multi = import_module(kit.MODULE + ".operators.constrain_multi")
joints = import_module(kit.MODULE + ".operators.joints")
cb = import_module(kit.MODULE + ".ui.channel_box")
ow = import_module(kit.MODULE + ".operators.option_windows")
maya_errors = import_module(kit.MODULE + ".operators.maya_errors")

TOL = 1e-4
TYPE = {"Parent": "parentConstraint", "Point": "pointConstraint", "Orient": "orientConstraint",
        "Scale": "scaleConstraint"}
TARGETS = ("object", "joint")
C3 = Matrix(((1, 0, 0), (0, 0, -1), (0, 1, 0)))      # Maya axes -> Blender axes


def _clean():
    if bpy.context.object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for a in list(bpy.data.armatures):
        bpy.data.armatures.remove(a)
    coll = bpy.data.collections.get(multi.HELPERS)
    if coll is not None:
        for ob in list(coll.objects):
            bpy.data.objects.remove(ob)


def _scene():
    _clean()
    arm = joints.new_skeleton(bpy.context)
    parent = None
    for p in ((0, 0, 1), (0, 0, 3), (0, 0, 5)):
        parent = joints.add_joint(arm, Vector(p), parent, up=Vector((0, 1, 0)), length=0.5)
    joints.add_joint(arm, Vector((3, -2, 2)), None, up=Vector((0, 0, 1)), length=0.5)
    names = ["joint1", "joint2", "joint3", "joint4"]
    joints.orient_new(arm, names)
    joints.finish(bpy.context, arm, names)
    bpy.ops.object.mode_set(mode='OBJECT')
    assert sorted(b.name for b in arm.data.bones) == ["joint1", "joint2", "joint3", "joint4"]
    pb4 = arm.pose.bones["joint4"]
    pb4.rotation_mode = 'XYZ'
    pb4.rotation_euler = (0.3, -0.5, 0.7)
    cube = bpy.data.objects.new("pCube1", None)
    bpy.context.scene.collection.objects.link(cube)
    cube.location = (2, 1, 3)
    cube.rotation_euler = (math.radians(10), math.radians(20), math.radians(30))
    bpy.context.view_layer.update()
    return arm, cube


def _pick(target):
    """pCube1 (``target`` "object") or joint4 ("joint") picked first, then joint3."""
    arm = bpy.data.objects["Skeleton"] if "Skeleton" in bpy.data.objects else next(
        o for o in bpy.data.objects if o.type == 'ARMATURE')
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    if target == "object":
        bpy.data.objects["pCube1"].select_set(True)
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='POSE')
    picked = {"joint3", "joint4"} if target == "joint" else {"joint3"}
    for pb in arm.pose.bones:
        cb.set_bone_selected(pb, pb.name in picked)
    arm.data.bones.active = arm.data.bones["joint3"]
    bpy.context.view_layer.update()
    return arm


# --- entries: (kind) -> run; returns None, or the Error text ---------------------------------------------------------

def _menu(kind):
    def run():
        try:
            res = bpy.ops.allset.menu_item(item="Constrain/" + kind)
        except RuntimeError as ex:          # the menu's Error report (a GUI click shows it, nothing raised)
            return str(ex)
        assert res == {'FINISHED'}, res
    return run


def _box(kind):
    def run():
        res = ow.run(ow.find_path("Constrain/" + kind), bpy.context, {})
        if isinstance(res, str):
            return res
        assert res == {'FINISHED'}, res
    return run


ENTRIES = {"menu": _menu, "option box": _box}


def _do(entry, kind, target):
    _pick(target)
    return ENTRIES[entry](kind)()


def _arm():
    return next(o for o in bpy.data.objects if o.type == 'ARMATURE')


def _joint3():
    return _arm().pose.bones["joint3"]          # fetched again: an edit-mode round trip renews the pose bones


def _pose():
    arm = _arm()
    return (arm.matrix_world @ arm.pose.bones["joint3"].matrix).copy()


def _names():
    return sorted(n.name for n in cn.nodes(_joint3()))


def _close(m1, m2, what):
    d = max(abs(m1[i][j] - m2[i][j]) for i in range(4) for j in range(4))
    assert d < TOL, f"{what}: matrices differ by {d:.6f}"


def _move_driver(target):
    if target == "object":
        cube = bpy.data.objects["pCube1"]
        cube.location = (-1, 4, 2)
        cube.rotation_euler = (math.radians(40), math.radians(-15), math.radians(70))
    else:
        pb = _arm().pose.bones["joint4"]
        pb.location = (0.5, -0.4, 0.3)
        pb.rotation_euler = (-0.6, 0.2, 1.1)
    bpy.context.view_layer.update()


def _target_world(target):
    if target == "object":
        return bpy.data.objects["pCube1"].matrix_world.copy()
    arm = _arm()
    return arm.matrix_world @ arm.pose.bones["joint4"].matrix


def test_point_or_orient_after_parent_fails():
    for target in TARGETS:
        for first in ENTRIES:
            for second in ENTRIES:
                for kind in ("Point", "Orient"):
                    _scene()
                    assert _do(first, "Parent", target) is None
                    before = _pose()
                    err = _do(second, kind, target)
                    what = (target, first, second, kind)
                    assert err is not None and maya_errors.ALREADY_CONNECTED in err, (what, err)
                    assert _names() == ["joint3_parentConstraint1"], (what, _names())
                    _close(_pose(), before, f"{what} pose")


def test_same_type_again_gives_back_the_node():
    for target in TARGETS:
        for first in ENTRIES:
            for second in ENTRIES:
                for kind in TYPE:
                    _scene()
                    assert _do(first, kind, target) is None
                    before = _pose()
                    assert _do(second, kind, target) is None, (target, first, second, kind)
                    assert _names() == [f"joint3_{TYPE[kind]}1"], (target, first, second, kind, _names())
                    _close(_pose(), before, f"{(target, first, second, kind)} pose")


def test_parent_after_point_or_orient_wins():
    """The Parent (Maintain offset on) keeps the joint where the point / orient node had it and from then on follows
    the target alone: after the target moves, the joint keeps its offset from it."""
    for target in TARGETS:
        for kind in ("Point", "Orient"):
            for first in ENTRIES:
                for second in ENTRIES:
                    _scene()
                    assert _do(first, kind, target) is None
                    w0 = _pose()                        # posed by the point / orient node
                    d0 = _target_world(target)
                    what = (target, kind, first, second)
                    assert _do(second, "Parent", target) is None, what
                    want = sorted(["joint3_parentConstraint1", f"joint3_{TYPE[kind]}1"])
                    assert _names() == want, (what, _names())
                    _close(_pose(), w0, f"{what} pose when made")
                    _move_driver(target)
                    _close(_pose(), _target_world(target) @ d0.inverted() @ w0, f"{what} after the target moves")


def test_parent_after_point_and_orient_fails():
    # translate and rotate both driven: the parent has nothing to blend with and fails like a point after a parent
    for target in TARGETS:
        for entry in ENTRIES:
            _scene()
            assert _do("menu", "Point", target) is None
            assert _do("menu", "Orient", target) is None
            err = _do(entry, "Parent", target)
            assert err is not None and maya_errors.ALREADY_CONNECTED in err, (target, entry, err)
            assert _names() == ["joint3_orientConstraint1", "joint3_pointConstraint1"], (target, entry, _names())


def test_entries_give_the_same_pose():
    """Menu and option box (start values) make the same node and pose; Point snaps the joint onto the target, Orient
    gives the joint the target's axes, Parent (Maintain offset on) keeps the joint where it was."""
    for target in TARGETS:
        for kind in TYPE:
            poses = {}
            for entry in ENTRIES:
                _scene()
                rest = _pose()
                assert _do(entry, kind, target) is None, (target, entry, kind)
                assert _names() == [f"joint3_{TYPE[kind]}1"], (target, entry, kind, _names())
                poses[entry] = _pose()
                tw = _target_world(target)
                if kind == "Point":
                    d = (poses[entry].to_translation() - tw.to_translation()).length
                    assert d < TOL, (target, entry, "point", d)
                elif kind == "Parent":
                    _close(poses[entry], rest, f"{(target, entry)} parent keeps the joint in place")
                elif kind == "Orient":
                    m = poses[entry].to_3x3().normalized() @ joints.JOINT_AXES
                    # a joint's axes: its bone matrix times JOINT_AXES; an object's: its Blender axes in Maya order
                    want = tw.to_3x3().normalized() @ (joints.JOINT_AXES if target == "joint" else C3)
                    deg = math.degrees((m.transposed() @ want).to_quaternion().angle)
                    print(f"orient {target} {entry}: joint axes off the target's {deg:.5f} deg")
                    assert deg < 1e-2, (target, entry, deg)
            _close(poses["menu"], poses["option box"], f"{(target, kind)} menu = option box")


def test_over_keys_never_fails():
    for target in TARGETS:
        for entry in ENTRIES:
            for kind in ("Point", "Parent"):
                # without keys, at frames 1 and 10
                _scene()
                bpy.context.scene.frame_set(1)
                assert _do(entry, kind, target) is None
                plain = _pose()
                # joint3's translate keyed: 0 at frame 1, (0.5, 0.2, 0) at frame 10
                _scene()
                pb = _joint3()
                for frame, v in ((1, (0.0, 0.0, 0.0)), (10, (0.5, 0.2, 0.0))):
                    pb.location = v
                    pb.keyframe_insert("location", frame=frame)
                bpy.context.scene.frame_set(1)
                err = _do(entry, kind, target)
                assert err is None, (target, entry, kind, err)
                assert _names() == [f"joint3_{TYPE[kind]}1"], (target, entry, kind, _names())
                assert multi._animated(_joint3(), "t") == {0, 1, 2}, "the keys stay"
                _close(_pose(), plain, f"{(target, entry, kind)} frame 1")
                bpy.context.scene.frame_set(10)
                _close(_pose(), plain, f"{(target, entry, kind)} frame 10: the constraint wins over the keys")
                bpy.context.scene.frame_set(1)


def test_scene_targets():
    """The scene: joint4 is turned, pCube1 moved and turned (the checks above are not trivial)."""
    _scene()
    assert _target_world("joint").to_euler().to_quaternion().angle > 0.1
    assert Euler(bpy.data.objects["pCube1"].rotation_euler).to_quaternion().angle > 0.1
    assert (_target_world("object").to_translation() - _pose().to_translation()).length > 1.0
