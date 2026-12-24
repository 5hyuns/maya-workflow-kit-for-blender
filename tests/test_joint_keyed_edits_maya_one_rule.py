"""Rest edits on a keyed chain, like Maya. Maya numbers are Y up; the kit's world is Z up, so a Maya point (x, y, z)
is the kit point (x, -z, y). Chain: script ``joint -p`` (0,0,0) (2,0,0) (2,2,0) (4,2,0) = joint1 .. joint4, joint2's
Rotate keyed at frames 1 (10, 20, 30) and 10 (-5, 15, 40), joint3's Translate at 1 (0,2,0) and 10 (0.5,2.5,0.5),
joint4's Scale at 1 (1,1,1) and 10 (1.5,0.8,1.2). No edit changes or moves a key, and a keyed child reads its key
numbers again (its world place follows them) once the time changes.

- Orient Joint (primary X, secondary Y toward world up, Orient Children of Joint) on a chain where a joint to orient
  has a Rotate other than 0 at the current frame orients nothing at all, not even the joints above or below it, and
  warns "Skipping joint2: It has non-zero rotations." then "Cannot perform joint orientation. Transform joint2 has
  non-zero rotations." (``joints.orient``). With Rotate 0 it orients: jointOrient joint2 (0,0,90), joint3 (0,0,-90),
  joint4 0, and joint3 keeps its Translate keys, read in joint2's new axes: it sits where they put it at every
  frame.
- Mirror Joints (across YZ): the source and its keys stay; the copies joint5 .. joint8 get no keys and keep the
  values of the frame it ran at: Orientation joint6 Rotate (10,20,30), Translate (-2,0,0), joint7 Translate (0,2,0);
  Behavior joint5 jointOrient (180,0,0), joint6 Rotate (10,20,30), joint7 Translate (0,-2,0), joint8 Translate
  (-2,0,0). The rotate copy reads Rotate about the axes the Channel Box reads it about (a script-made joint's own).
- Insert Joint on joint2, the new joint moved up 1: it has no keys, joint3 is its child and reads its Translate keys
  under it (1 higher at every frame; checked with joint3 off the new joint's tip, see below).
- Unparent (Shift+P, Edit > Unparent) joint3 at frame 5: its keys stay on its Translate, so as a top joint it sits at
  its key numbers; it keeps its turn (jointOrient takes joint2's pose, Rotate unchanged). Parent (P, Edit > Parent)
  it back under joint2 at the same frame: every joint reads and sits as before at every frame.

The chain's joints are not connected to their parent's tip here: a joint connected to its parent's tip doesn't follow
its Translate keys in the kit yet (a known gap; Insert Joint connects joint3 to the new joint's tip)."""
from importlib import import_module

import bpy
from mathutils import Vector

import kit
import test_joint_orient_reroot_one_rule as jor

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
jf = import_module(kit.MODULE + ".operators.joint_frames")
joints = import_module(kit.MODULE + ".operators.joints")
skeleton_menu = import_module(kit.MODULE + ".operators.skeleton_menu")
units = import_module(kit.MODULE + ".operators.units")

CHAIN = ((0, 0, 0), (2, 0, 0), (2, 2, 0), (4, 2, 0))
NAMES = ("joint1", "joint2", "joint3", "joint4")
FRAMES = (1, 5, 10)
TOL = 1e-3
_kit = jor._kit
ORIENT = dict(primary='X', secondary='Y', world='Z+', auto_secondary=False, children=True)


def _window():
    win = bpy.context.window_manager.windows[0]
    return bpy.context.temp_override(window=win, screen=win.screen)


def _scene(rotated="joint2"):
    """The keyed chain at frame 1, joint1 picked in Pose Mode. ``rotated``: the joint whose Rotate is keyed (None:
    none)."""
    arm = jor._script(CHAIN)
    jor._pose_mode(arm, "joint1")
    bpy.ops.object.mode_set(mode='EDIT')
    for eb in arm.data.edit_bones:
        eb.use_connect = False
    bpy.ops.object.mode_set(mode='POSE')
    if rotated:
        for a, v1, v10 in zip("XYZ", (10, 20, 30), (-5, 15, 40)):
            cmds.setKeyframe(rotated, at="rotate" + a, t=1, v=v1)
            cmds.setKeyframe(rotated, at="rotate" + a, t=10, v=v10)
    for a, v1, v10 in zip("XYZ", _kit((0, 2, 0)), _kit((0.5, 2.5, 0.5))):
        cmds.setKeyframe("joint3", at="translate" + a, t=1, v=v1)
        cmds.setKeyframe("joint3", at="translate" + a, t=10, v=v10)
    for a, v10 in zip("XYZ", (1.5, 0.8, 1.2)):
        cmds.setKeyframe("joint4", at="scale" + a, t=1, v=1.0)
        cmds.setKeyframe("joint4", at="scale" + a, t=10, v=v10)
    jor._pose_mode(arm, "joint1")
    _frame(1)
    return arm


def _frame(f):
    bpy.context.scene.frame_set(f)
    bpy.context.view_layer.update()


def _curves(names=NAMES):
    """{joint.channel: (key times, key values)} of every keyed channel (keyframe -query)."""
    out = {}
    for n in names:
        for kind in ("rotate", "translate", "scale"):
            for a in "XYZ":
                vc = cmds.keyframe(n, q=True, at=kind + a, vc=True)
                if vc:
                    tc = cmds.keyframe(n, q=True, at=kind + a, tc=True)
                    out[f"{n}.{kind}{a}"] = ([round(float(x), 4) for x in tc], [round(float(x), 4) for x in vc])
    return out


def _readings(arm, names=NAMES, frames=FRAMES):
    """{(joint, frame): (world position, Translate, Rotate, jointOrient, Scale, posed turn)}."""
    out = {}
    for f in frames:
        _frame(f)
        for n in names:
            pb = arm.pose.bones[n]
            turn = (arm.matrix_world @ pb.matrix).to_3x3().normalized()
            out[n, f] = (tuple(cmds.xform(n, q=True, ws=True, t=True)), cmds.getAttr(n + ".translate")[0],
                         cmds.getAttr(n + ".rotate")[0], cmds.getAttr(n + ".jointOrient")[0],
                         cmds.getAttr(n + ".scale")[0], tuple(v for row in turn for v in row))
    _frame(1)
    return out


def _close(a, b, tol=TOL):
    if isinstance(a, (tuple, list)):
        return len(a) == len(b) and all(_close(x, y, tol) for x, y in zip(a, b))
    return abs(float(a) - float(b)) < tol


def _angles_close(a, b):
    """jointOrient numbers alike (180 and -180 are the same turn)."""
    return all(abs((float(x) - float(y) + 180.0) % 360.0 - 180.0) < TOL for x, y in zip(a, b))


def _orient_menu(arm):
    """Skeleton > Orient Joint at the options it has (any options refuse a rotated joint)."""
    jor._pose_mode(arm, "joint1")
    return bpy.ops.allset.menu_item(item="Skeleton/Orient Joint")


def _orient_op(arm):
    jor._pose_mode(arm, "joint1")
    return bpy.ops.allset.orient_joint('EXEC_DEFAULT', **ORIENT)


ORIENT_ENTRIES = {"Skeleton > Orient Joint": _orient_menu, "Orient Joint Options > Orient": _orient_op}


# --- Orient Joint ---------------------------------------------------------------------------------------------------

def test_orient_joint_with_a_rotated_joint_orients_nothing():
    """A joint with a Rotate other than 0 at the current frame (joint2 at frames 1 and 10; joint3 as well, the joint
    under the ones that could be oriented): no joint's jointOrient, Translate, Rotate or place changes, no key moves,
    and the owner names the rotated joint for the warnings."""
    bad = []
    with _window():
        for rotated in ("joint2", "joint3"):
            for f in (1, 10):
                for entry, run in ORIENT_ENTRIES.items():
                    arm = _scene(rotated)
                    curves = _curves()
                    before = _readings(arm)
                    _frame(f)
                    res = run(arm)
                    if res != {'FINISHED'}:
                        bad.append((rotated, f, entry, "result", res))
                    if _curves() != curves:
                        bad.append((rotated, f, entry, "keys changed"))
                    after = _readings(arm)
                    for key, v in before.items():
                        if not _close(v, after[key]):
                            bad.append((rotated, f, entry, key, v, after[key]))
                arm = _scene(rotated)
                _frame(f)
                skipped = []
                n = joints.orient(arm, ["joint1"], "Z+", True, "xyz", False, skipped)
                if n != 0 or skipped != [(rotated, "It has non-zero rotations.")]:
                    bad.append((rotated, f, "owner", n, skipped))
    for b in bad:
        print("BAD", b)
    assert not bad, bad[:8]


def test_orient_joint_on_an_unrotated_keyed_chain():
    """Rotate 0 (no Rotate keys): the chain is oriented, no key moves, joint3 reads its Translate keys in joint2's new
    axes and sits where they put it."""
    bad = []
    want_jo = {"joint1": (0, 0, 0), "joint2": (0, 0, 90), "joint3": (0, 0, -90), "joint4": (0, 0, 0)}
    k = units.maya_unit(bpy.context.scene)
    with _window():
        for entry, run in (("Orient Joint Options > Orient", _orient_op),):
            arm = _scene(None)
            curves = _curves()
            before_t = {f: r[1] for (n, f), r in _readings(arm, ("joint3",)).items()}
            if run(arm) != {'FINISHED'}:
                bad.append((entry, "not finished"))
            if _curves() != curves:
                bad.append((entry, "keys changed", curves, _curves()))
            got = _readings(arm)
            for n, jo in want_jo.items():
                if not _close(got[n, 1][3], jo):
                    bad.append((entry, n, "jointOrient", jo, got[n, 1][3]))
            b2 = arm.data.bones["joint2"]
            for f in FRAMES:
                if not _close(got["joint3", f][1], before_t[f]):
                    bad.append((entry, "joint3 Translate", f, before_t[f], got["joint3", f][1]))
                p = arm.matrix_world @ (b2.head_local + jf.translate_frame(b2, arm) @ (Vector(got["joint3", f][1]) * k))
                if not _close(got["joint3", f][0], tuple(p / k)):
                    bad.append((entry, "joint3 world", f, tuple(p / k), got["joint3", f][0]))
    for b in bad:
        print("BAD", b)
    assert not bad, bad[:8]


# --- Mirror Joints --------------------------------------------------------------------------------------------------

MIRRORED = {    # function -> {copy: {reading index: value}} (1 Translate, 2 Rotate, 3 jointOrient)
    "ORIENTATION": {"joint6": {2: (10, 20, 30), 1: (-2, 0, 0)}, "joint7": {1: (0, 2, 0)}},
    "BEHAVIOR": {"joint5": {3: (180, 0, 0)}, "joint6": {2: (10, 20, 30)}, "joint7": {1: (0, -2, 0)},
                 "joint8": {1: (-2, 0, 0)}},
}


def _mirror_op(function):
    def run(arm):
        jor._pose_mode(arm, "joint1")
        return bpy.ops.allset.mirror_joints('EXEC_DEFAULT', plane='YZ', function=function)
    return run


def test_mirror_joints_copies_have_no_keys_and_the_frames_values():
    """Mirror Joints at frame 1: the source keys stay, the copies have no keys, read the values above and keep them
    at every frame."""
    bad = []
    with _window():
        for function, want in MIRRORED.items():
            for entry, run in (("Mirror Joints Options > Mirror", _mirror_op(function)),):
                arm = _scene()
                curves = _curves()
                if run(arm) != {'FINISHED'}:
                    bad.append((function, entry, "not finished"))
                copies = tuple(b.name for b in arm.data.bones if b.name not in NAMES)
                if sorted(copies) != ["joint5", "joint6", "joint7", "joint8"]:
                    bad.append((function, entry, "copies", copies))
                    continue
                if _curves() != curves:
                    bad.append((function, entry, "source keys changed"))
                for n in copies:
                    if cmds.keyframe(n, q=True, kc=True):
                        bad.append((function, entry, n, "has keys"))
                got = _readings(arm, copies)
                for n, checks in want.items():
                    for i, v in checks.items():
                        ok = _angles_close(got[n, 1][i], v) if i == 3 else _close(got[n, 1][i], v)
                        if not ok:
                            bad.append((function, entry, n, i, v, got[n, 1][i]))
                for n in copies:
                    for f in FRAMES[1:]:
                        if not _close(got[n, f], got[n, 1]):
                            bad.append((function, entry, n, "frame", f, got[n, 1], got[n, f]))
    for b in bad:
        print("BAD", b)
    assert not bad, bad[:8]


# --- Insert Joint ---------------------------------------------------------------------------------------------------

def _insert(arm, up=1.0):
    """Skeleton > Insert Joint Tool on joint2, the new joint dragged ``up`` (the tool's own Edit-mode switch and
    finish); returns the new joint's name."""
    k = units.maya_unit(bpy.context.scene)
    arm.data.bones.active = arm.data.bones["joint2"]
    joints.begin_rest_edit(arm)
    bpy.ops.object.mode_set(mode='EDIT')
    new, frames = skeleton_menu.insert_joint(arm, "joint2")
    skeleton_menu.place_inserted(arm, new, arm.data.edit_bones["joint2"].head + Vector(_kit((0, up, 0))) * k, frames)
    bpy.ops.object.mode_set(mode='POSE')
    skeleton_menu._done(arm, frames)
    joints.end_rest_edit(arm)
    bpy.ops.object.mode_set(mode='EDIT')          # off the new joint's tip, so joint3 follows its Translate keys
    arm.data.edit_bones["joint3"].use_connect = False
    bpy.ops.object.mode_set(mode='POSE')
    return new


def test_insert_joint_keyed_child():
    """The new joint has no keys and no key moves; joint3 reads its keys under the new joint (with joint2 unrotated:
    1 higher at every frame)."""
    bad = []
    with _window():
        for rotated in (None, "joint2"):
            arm = _scene(rotated)
            curves = _curves()
            before = _readings(arm)
            new = _insert(arm)
            if arm.pose.bones["joint3"].parent.name != new:
                bad.append((rotated, "joint3 parent", arm.pose.bones["joint3"].parent.name))
            if cmds.keyframe(new, q=True, kc=True):
                bad.append((rotated, new, "has keys"))
            if _curves() != curves:
                bad.append((rotated, "keys changed"))
            after = _readings(arm)
            for f in FRAMES:
                if not _close(after["joint3", f][1], before["joint3", f][1]):
                    bad.append((rotated, "joint3 Translate", f, before["joint3", f][1], after["joint3", f][1]))
                if rotated is None:
                    for n in ("joint3", "joint4"):
                        want = Vector(before[n, f][0]) + Vector(_kit((0, 1, 0)))
                        if not _close(after[n, f][0], want):
                            bad.append((rotated, n, "world", f, tuple(want), after[n, f][0]))
    for b in bad:
        print("BAD", b)
    assert not bad, bad[:8]


# --- Unparent / Parent ----------------------------------------------------------------------------------------------

def _pick(arm, names):
    jor._pose_mode(arm, names[-1])
    for n in names:
        cb.set_bone_selected(arm.pose.bones[n], True)


def _run(how):
    def run(arm, names):
        _pick(arm, names)
        if how.startswith("item:"):
            return bpy.ops.allset.menu_item(item=how[5:])
        return getattr(bpy.ops.allset, how)()
    return run


UNPARENT = {"Shift+P": _run("unparent_joint"), "Edit > Unparent": _run("item:Edit/Unparent")}
PARENT = {"P": _run("parent_joint"), "Edit > Parent": _run("item:Edit/Parent")}


def test_unparent_and_parent_back_keyed_joint():
    """Unparent joint3 at frame 5: keys stay, it sits at its key numbers, keeps its turn and Rotate; parent it back at
    frame 5: every joint reads and sits as before at every frame."""
    bad = []
    with _window():
        for un_name, unparent in UNPARENT.items():
            for p_name, parent in PARENT.items():
                entry = (un_name, p_name)
                arm = _scene()
                curves = _curves()
                before = _readings(arm)
                _frame(5)
                if unparent(arm, ["joint3"]) != {'FINISHED'}:
                    bad.append((entry, "unparent not finished"))
                if arm.pose.bones["joint3"].parent is not None:
                    bad.append((entry, "joint3 still has a parent"))
                if _curves() != curves:
                    bad.append((entry, "unparent: keys changed"))
                loose = _readings(arm, ("joint3",))
                for f, p in ((1, _kit((0, 2, 0))), (10, _kit((0.5, 2.5, 0.5)))):
                    if not _close(loose["joint3", f][0], p):
                        bad.append((entry, "unparented world", f, p, loose["joint3", f][0]))
                for i, what in ((2, "Rotate"), (5, "turn")):
                    if not _close(loose["joint3", 5][i], before["joint3", 5][i]):
                        bad.append((entry, "unparented", what, before["joint3", 5][i], loose["joint3", 5][i]))
                _frame(5)
                if parent(arm, ["joint3", "joint2"]) != {'FINISHED'}:
                    bad.append((entry, "parent not finished"))
                if _curves() != curves:
                    bad.append((entry, "parent back: keys changed"))
                back = _readings(arm)
                for key, v in before.items():
                    if not _close(v, back[key]):
                        bad.append((entry, "back", key, v, back[key]))
    for b in bad:
        print("BAD", b)
    assert not bad, bad[:8]
