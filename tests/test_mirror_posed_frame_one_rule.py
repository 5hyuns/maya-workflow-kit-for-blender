"""Mirror Joints at a posed frame, like Maya. The keyed chain of test_joint_keyed_edits_maya_one_rule (joint2's Rotate
keyed at frames 1 (10, 20, 30) and 10 (-5, 15, 40), joint3's Translate at 1 (0,2,0) and 10 (0.5,2.5,0.5), joint4's Scale
at 1 (1,1,1) and 10 (1.5,0.8,1.2)), mirrored across YZ at frame 10 or 5. Maya numbers are Y up; the kit's world is Z
up, so a Maya world point (x, y, z) is the kit point (x, -z, y).

The copies joint5 .. joint8 take the pose of the frame Mirror Joints ran at (not the frame-1 or rest values) as fixed
values: no keys, and the same values and world places at every frame; the source keeps its keys.
- Rotate is copied unchanged with either function, Scale too; every copy's jointOrient is 0 except Behavior's joint5
  (180, 0, 0).
- Translate: Orientation mirrors it across the plane (joint7 at frame 10: (-0.5, 2.5, 0.5)), Behavior negates it
  (joint7 at frame 10: (-0.5, -2.5, -0.5)); joint6 and joint8 read (-2, 0, 0).
- World places: Behavior's copies sit at the exact mirror of the posed chain; Orientation's don't (the Rotate is not
  mirrored), joint7 at frame 10 sits at (-3.943, 1.677, 0.400).

Entries: Mirror Joints Options > Mirror and a run from Edit mode (the copies get their pose when the session ends)
against the numbers above; with Skeleton > Mirror Joints at its start options too (across XZ, Behavior: a headless run
has no event to read saved options with), Behavior's copies of a keyed Joint Tool chain at a posed frame sit at the
exact mirror of the posed chain."""
from importlib import import_module

import bpy

import kit
import test_joint_keyed_edits_maya_one_rule as ke
import test_joint_rest_edit_order_one_rule as rest

cmds = ke.cmds
joint_edit = import_module(kit.MODULE + ".operators.joint_edit")

COPIES = ("joint5", "joint6", "joint7", "joint8")
POSE = {   # frame -> joint2 Rotate, joint4 Scale
    10: ((-5, 15, 40), (1.5, 0.8, 1.2)),
    5: ((3.745, 17.915, 34.170), (1.2085, 0.9166, 1.0834)),
}
TRANSLATE = {   # (frame, function) -> joint7 Translate
    (10, "ORIENTATION"): (-0.5, 2.5, 0.5), (10, "BEHAVIOR"): (-0.5, -2.5, -0.5),
    (5, "ORIENTATION"): (-0.2085, 2.2085, 0.2085), (5, "BEHAVIOR"): (-0.2085, -2.2085, -0.2085),
}
WORLD = {   # (frame, function) -> {copy: Maya world place}
    (10, "BEHAVIOR"): {"joint7": (-0.797, 2.298, 0.141), "joint8": (-2.277, 3.540, -0.376)},
    (5, "BEHAVIOR"): {"joint7": (-1.024, 1.984, 0.271), "joint8": (-2.598, 3.053, -0.344)},
    (10, "ORIENTATION"): {"joint7": (-3.943, 1.677, 0.400), "joint8": (-5.423, 0.436, 0.918)},
    (5, "ORIENTATION"): {"joint7": (-3.305, 1.762, 0.399), "joint8": (-4.879, 0.693, 1.015)},
}
WORLD_TOL = 2e-3     # the world places are given to 3 places


def _want(frame, function):
    """{copy: {reading index: value}} (1 Translate, 2 Rotate, 3 jointOrient, 4 Scale)."""
    rotate, scale = POSE[frame]
    zero = (0, 0, 0)
    return {
        "joint5": {1: zero, 2: zero, 3: (180, 0, 0) if function == "BEHAVIOR" else zero, 4: (1, 1, 1)},
        "joint6": {1: (-2, 0, 0), 2: rotate, 3: zero, 4: (1, 1, 1)},
        "joint7": {1: TRANSLATE[frame, function], 2: zero, 3: zero, 4: (1, 1, 1)},
        "joint8": {1: (-2, 0, 0), 2: zero, 3: zero, 4: scale},
    }


def _menu(arm):
    ke.jor._pose_mode(arm, "joint1")
    return bpy.ops.allset.menu_item(item="Skeleton/Mirror Joints")


def _edit_mode(function):
    def run(arm):
        ke.jor._pose_mode(arm, "joint1")
        bpy.ops.object.mode_set(mode='EDIT')
        joint_edit.process(bpy.context)                 # the Edit-mode watch sees the session start
        for eb in arm.data.edit_bones:
            eb.select = eb.select_head = eb.select_tail = eb.name == "joint1"
        arm.data.edit_bones.active = arm.data.edit_bones["joint1"]
        res = bpy.ops.allset.mirror_joints('EXEC_DEFAULT', plane='YZ', function=function)
        bpy.ops.object.mode_set(mode='POSE')
        joint_edit._tick()                              # the watch's tick after Edit mode ends
        return res
    return run


ENTRIES = {"Mirror Joints Options > Mirror": ke._mirror_op, "Mirror Joints from Edit mode": _edit_mode}


def _check(frame, function, entry, run, bad):
    arm = ke._scene()
    curves = ke._curves()
    ke._frame(frame)
    if run(arm) != {'FINISHED'}:
        bad.append((frame, function, entry, "not finished"))
        return
    copies = tuple(b.name for b in arm.data.bones if b.name not in ke.NAMES)
    if sorted(copies) != list(COPIES):
        bad.append((frame, function, entry, "copies", copies))
        return
    if ke._curves() != curves:
        bad.append((frame, function, entry, "source keys changed"))
    for n in copies:
        if cmds.keyframe(n, q=True, kc=True):
            bad.append((frame, function, entry, n, "has keys"))
    got = ke._readings(arm, copies + ke.NAMES)
    for n, checks in _want(frame, function).items():
        for i, v in checks.items():
            ok = ke._angles_close(got[n, frame][i], v) if i == 3 else ke._close(got[n, frame][i], v)
            if not ok:
                bad.append((frame, function, entry, n, i, v, got[n, frame][i]))
    for n, p in WORLD[frame, function].items():
        if not ke._close(got[n, frame][0], ke._kit(p), WORLD_TOL):
            bad.append((frame, function, entry, n, "world", ke._kit(p), got[n, frame][0]))
    for n in copies:
        for f in ke.FRAMES:
            if not ke._close(got[n, f][:5], got[n, frame][:5]):
                bad.append((frame, function, entry, n, "frame", f, got[n, frame][:5], got[n, f][:5]))


def test_mirror_joints_at_a_posed_frame_copies_that_pose():
    bad = []
    with ke._window():
        for frame in (10, 5):
            for function in ("ORIENTATION", "BEHAVIOR"):
                for entry, make in ENTRIES.items():
                    _check(frame, function, entry, make(function), bad)
    for b in bad:
        print("BAD", b)
    assert not bad, bad[:8]


def _joint_tool_chain():
    """A Joint Tool chain (rotate orders and Rotate of test_joint_rest_edit_order_one_rule), joint3's Translate and
    joint4's Scale keyed at frames 1 (rest) and 10 (posed), at frame 10."""
    arm = rest._chain(True)
    t = cmds.getAttr("joint3.translate")[0]
    for a, v1, v10 in zip("XYZ", t, (t[0] + 0.3, t[1] + 0.4, t[2] - 0.2)):
        cmds.setKeyframe("joint3", at="translate" + a, t=1, v=v1)
        cmds.setKeyframe("joint3", at="translate" + a, t=10, v=v10)
    for a, v10 in zip("XYZ", (1.5, 0.8, 1.2)):
        cmds.setKeyframe("joint4", at="scale" + a, t=1, v=1.0)
        cmds.setKeyframe("joint4", at="scale" + a, t=10, v=v10)
    ke._frame(10)
    return arm


MIRROR_ENTRIES = {   # entry -> (run, the world reflection)
    "Skeleton > Mirror Joints": (_menu, (1, -1, 1)),
    "Mirror Joints Options > Mirror": (ke._mirror_op("BEHAVIOR"), (-1, 1, 1)),
    "Mirror Joints from Edit mode": (_edit_mode("BEHAVIOR"), (-1, 1, 1)),
}


def test_mirror_joints_behavior_at_a_posed_frame_mirrors_the_pose():
    bad = []
    with ke._window():
        for entry, (run, flip) in MIRROR_ENTRIES.items():
            arm = _joint_tool_chain()
            if run(arm) != {'FINISHED'}:
                bad.append((entry, "not finished"))
                continue
            copies = tuple(b.name for b in arm.data.bones if b.name not in ke.NAMES)
            if sorted(copies) != list(COPIES):
                bad.append((entry, "copies", copies))
                continue
            got = ke._readings(arm, copies + ke.NAMES)
            for src, dst in zip(ke.NAMES, COPIES):
                want = tuple(a * b for a, b in zip(got[src, 10][0], flip))
                if not ke._close(got[dst, 10][0], want):
                    bad.append((entry, dst, "not the mirror of", src, want, got[dst, 10][0]))
                for i in (2, 4):                    # Rotate, Scale
                    if not ke._close(got[dst, 10][i], got[src, 10][i]):
                        bad.append((entry, dst, i, got[src, 10][i], got[dst, 10][i]))
                if cmds.keyframe(dst, q=True, kc=True):
                    bad.append((entry, dst, "has keys"))
                for f in ke.FRAMES:
                    if not ke._close(got[dst, f][:5], got[dst, 10][:5]):
                        bad.append((entry, dst, "frame", f, got[dst, 10][:5], got[dst, f][:5]))
    for b in bad:
        print("BAD", b)
    assert not bad, bad[:8]
