"""One rule for a joint's visibility in Pose / Object Mode: a joint is hidden there by its pose bone's hide flag
(``compat.bone_hidden``) or by a hidden bone collection; the data bone's own hide flag (``Bone.hide``) hides only the
Edit Mode bone. The manipulator (the points it sits on), the joint pick, the Joint Tool's branch pick, the joint labels
and the root joints of a skeleton all give the same answer: a selected joint whose data bone alone is hidden still
gets the manipulator and can be picked; a joint whose pose bone is hidden, or whose only bone collection is hidden,
gets neither. A source check keeps every other Pose / Object Mode reader off ``Bone.hide``."""

import os
import re
from importlib import import_module
from types import SimpleNamespace

import bpy
from mathutils import Matrix, Vector

import kit

compat = import_module(kit.MODULE + ".compat")
joints = import_module(kit.MODULE + ".operators.joints")
js = import_module(kit.MODULE + ".operators.joint_selection")
jl = import_module(kit.MODULE + ".operators.joint_labels")
mf = import_module(kit.MODULE + ".ui.manipulator_frame")
cb = import_module(kit.MODULE + ".ui.channel_box")

CASES = ("nothing hidden", "Bone.hide only", "pose bone hidden", "bone collection hidden")
SHOWN = {"nothing hidden": True, "Bone.hide only": True, "pose bone hidden": False, "bone collection hidden": False}


def _object_mode():
    if bpy.context.active_object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')


def _clear():
    _object_mode()
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for arm in list(bpy.data.armatures):
        bpy.data.armatures.remove(arm)
    jl._labelled.clear()


def _scene(case="nothing hidden"):
    """A kit skeleton: joint1 at the origin (selected, the lead, Draw Label on) > joint2 at (0, 0, 4); ``case`` hides
    joint1 one way. Pose Mode."""
    _clear()
    arm = joints.new_skeleton(bpy.context)
    j1 = joints.add_joint(arm, Vector((0.0, 0.0, 0.0)), None, length=0.5)
    j2 = joints.add_joint(arm, Vector((0.0, 0.0, 4.0)), j1, length=0.5)
    joints.finish(bpy.context, arm, [j1, j2])
    if bpy.context.mode != 'POSE':
        bpy.ops.object.mode_set(mode='POSE')
    for pb in arm.pose.bones:
        cb.set_bone_selected(pb, pb.name == j1)
    arm.data.bones.active = arm.data.bones[j1]
    arm.data.bones[j1][jl.DRAW] = True
    if case == "Bone.hide only":
        arm.data.bones[j1].hide = True
    elif case == "pose bone hidden":
        compat.set_bone_hidden(arm.pose.bones[j1], True)
    elif case == "bone collection hidden":
        bone = arm.data.bones[j1]
        for coll in list(bone.collections):
            coll.unassign(bone)
        coll = arm.data.collections.new("hidden_joints")
        coll.assign(bone)
        coll.is_visible = False
    bpy.context.view_layer.update()
    return SimpleNamespace(arm=arm, j1=j1, j2=j2)


def _front_view():
    """Front orthographic region 200 x 100: world (x, z) -> (100 + 20 x, 50 + 20 z) px."""
    view = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, -10), (0, 0, 0, 1)))
    proj = Matrix(((0.2, 0, 0, 0), (0, 0.4, 0, 0), (0, 0, -0.01, 0), (0, 0, 0, 1)))
    rv3d = SimpleNamespace(perspective_matrix=proj @ view, is_perspective=False, view_perspective='ORTHO',
                           view_rotation=Matrix.Identity(3).to_quaternion())
    region = SimpleNamespace(width=200, height=100, as_pointer=lambda: 1)
    return SimpleNamespace(region_data=rv3d, region=region, space_data=None, window=None, scene=bpy.context.scene,
                           evaluated_depsgraph_get=bpy.context.evaluated_depsgraph_get)


# --- entries: each says whether joint1 is shown to it ----------------------------------------------------------------

def _manipulator(s):
    ctx = SimpleNamespace(mode='POSE', objects_in_mode_unique_data=[s.arm], active_object=s.arm)
    pts, active = mf._armature_points(ctx)
    assert bool(pts) == mf._has_selection(ctx)
    assert (active is not None) == bool(pts), (pts, active)
    return bool(pts)


def _pick(s):
    return js.pick(_front_view(), s.arm, (100, 50), 6) == s.j1


def _branch_pick(s):
    v = _front_view()
    found = joints.pick_branch_joint(v.region, v.region_data, [s.arm], (100, 50), 10)
    return found is not None and found[1] == s.j1


def _labels(s):
    texts = {t for _p, t, _s in jl.label_points(SimpleNamespace(view_layer=bpy.context.view_layer, screen=None))}
    return jl.label_text(s.arm.data.bones[s.j1]) in texts


def _labels_object_mode(s):
    _object_mode()
    return _labels(s)


def _root(s):
    return s.j1 in [pb.name for pb in js.root_joints(s.arm)]


ENTRIES = {
    "manipulator points (Pose Mode)": _manipulator,
    "joint pick": _pick,
    "Joint Tool branch pick": _branch_pick,
    "joint labels (Pose Mode)": _labels,
    "joint labels (Object Mode)": _labels_object_mode,
    "root joints": _root,
}


def test_every_entry_gives_the_same_answer():
    bad = []
    for case in CASES:
        for name, entry in ENTRIES.items():
            got = entry(_scene(case))
            if got != SHOWN[case]:
                bad.append((case, name, got))
    _clear()
    for b in bad:
        print("DIFF", b)
    assert not bad, bad


def test_the_data_bone_flag_still_hides_the_edit_bone():
    s = _scene("Bone.hide only")
    bpy.ops.object.mode_set(mode='EDIT')
    try:
        assert s.arm.data.edit_bones[s.j1].hide, "Bone.hide is the Edit Mode bone's hide"
    finally:
        _clear()


# --- source check ---------------------------------------------------------------------------------------------------

SRC = os.path.join(kit.ROOT, "src", "allset")
# a data bone (Bone) read for its hide flag: bone.hide, b.hide, up.hide, parent.hide, pb.bone.hide, data.bones[..].hide
BONE_HIDE = re.compile(r"(?:\bbone|\bb|\bup|\bparent|\.bone|(?<!edit_)\bbones\[[^\]]*\]|\.bones\.get\([^)]*\))"
                       r"\.hide\b(?!_)")
DATA_BONES_HIDE = re.compile(r"data\.bones\.foreach_get\(\s*[\"']hide[\"']")
# (file, text in the line) -> why that line may read Bone.hide
ALLOW = {
    ("operators/joint_selection.py", "bone.hide if editing"): "Edit Mode: the edit bone's hide",
    ("operators/joint_visibility.py", "return b.hide"): "Edit Mode: the edit bone's hide",
    ("operators/joint_visibility.py", "else b.hide"): "a bone with no pose bone (both flags are written together)",
    ("operators/joint_visibility.py", "if b.hide != hidden"): "writes both flags",
    ("operators/joint_visibility.py", "b.hide = hidden"): "writes both flags",
    ("ui/armature_modes.py", "obj.data.edit_bones if not b.hide"): "Edit Mode: edit bones",
    ("ui/manipulator_frame.py", "return not bone.hide and _collection_shown(bone)"): "Edit Mode: edit bones",
}


def test_no_other_pose_reader_uses_the_data_bone_flag():
    bad, used = [], set()
    for folder, _dirs, files in os.walk(SRC):
        for fn in files:
            if not fn.endswith(".py"):
                continue
            path = os.path.join(folder, fn)
            rel = os.path.relpath(path, SRC).replace(os.sep, "/")
            with open(path, encoding="utf-8") as f:
                for n, line in enumerate(f, 1):
                    code = line.split("#", 1)[0]
                    if not (BONE_HIDE.search(code) or DATA_BONES_HIDE.search(code)):
                        continue
                    allowed = [k for k in ALLOW if k[0] == rel and k[1] in code]
                    if allowed:
                        used.update(allowed)
                        continue
                    bad.append(f"{rel}:{n}: {line.strip()}")
    for b in bad:
        print("BONE.HIDE", b)
    assert not bad, "Pose / Object Mode visibility goes through compat.bone_hidden"
    assert used == set(ALLOW), ("allow entries no longer used", set(ALLOW) - used)
