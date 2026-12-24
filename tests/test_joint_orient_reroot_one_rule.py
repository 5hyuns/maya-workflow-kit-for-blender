"""Joint axes on a bent chain and Reroot Skeleton, like Maya (Maya numbers are Y up; the kit's world is Z up, so a
Maya point (x, y, z) is the kit point (x, -z, y) and the kit reads a joint's axes back in Maya's world axes).

Orient with primary X, secondary Y toward world +Y, children, scale orient zeroed (Joint Tool and Orient Joint with
Auto orient secondary axis off, the script command ``joint -e -oj xyz -sao yup -ch -zso``): every joint's X runs down
its bone to its child, Z is the normal of the bend plane, every child's Translate is (length, 0, 0) and the end joint
is lined up with the world again. Chain A (0,0,0) (2,0,0) (2,2,0): jointOrient (0,0,0), (0,0,90), (0,0,-90); chain B
(0,0,0) (0,2,0) (2,2,0): (0,0,90), (0,0,-90), (0,0,0). The Joint Tool and Orient Joint share one rule
(``joint_frames.orient_bones``), so they give the same joints with any options. A plain script ``joint -p`` chain
sets no orientation: jointOrient 0, world axes, each Translate = the offset from its parent.

At their factory options (Auto orient secondary axis on) the Joint Tool and Orient Joint turn Y to the bend normal
instead: chain A reads jointOrient (90,0,0), (0,90,0) and (0,0,0) (the end joint keeps its parent's orientation),
Rotate 0, Rotate Order xyz, each child Translate (2,0,0), in getAttr and the Channel Box alike.

Reroot Skeleton (``rig_maya.reroot``, Skeleton > Reroot Skeleton) turns only the hierarchy over: on the chain
(0,0,0) (2,0,0) (4,0,0) (6,0,0) with Rotate Order yzx and Rotate (5, -12, 20) on every joint, rerooting at joint3
makes joint3 the root (children joint4 and joint2), joint2 its child and joint1 joint2's. Every joint keeps its world
position and pose, its Rotate and Rotate Order; jointOrient and Translate take the difference: joint3 Translate =
its old world position, jointOrient (4.88948, -28.1485, 38.4108); joint2 and joint1 Translate (-1.83832, 0.68404,
0.390746), jointOrient (-22.2171, 18.3824, -43.2767); joint4 keeps (2,0,0) and 0 0 0. With Rotate 0 the reversed
joints read Translate (-2,0,0), joint3 (4,0,0), every jointOrient 0, axes not re-aimed."""
import json
import math
from importlib import import_module

import bpy
from mathutils import Quaternion

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
jf = import_module(kit.MODULE + ".operators.joint_frames")
units = import_module(kit.MODULE + ".operators.units")
ae_rows = import_module(kit.MODULE + ".ui.ae_rows")
cb = import_module(kit.MODULE + ".ui.channel_box")

TOL = 1e-3
CHAINS = {"A": ((0, 0, 0), (2, 0, 0), (2, 2, 0)), "B": ((0, 0, 0), (0, 2, 0), (2, 2, 0))}
# the joints' jointOrient after the orient (degrees), and each joint's world X / Y / Z in Maya's world axes
ORIENTED = {
    "A": {"joint1": ((0, 0, 0), ((1, 0, 0), (0, 1, 0), (0, 0, 1))),
          "joint2": ((0, 0, 90), ((0, 1, 0), (-1, 0, 0), (0, 0, 1))),
          "joint3": ((0, 0, -90), ((1, 0, 0), (0, 1, 0), (0, 0, 1)))},
    "B": {"joint1": ((0, 0, 90), ((0, 1, 0), (-1, 0, 0), (0, 0, 1))),
          "joint2": ((0, 0, -90), ((1, 0, 0), (0, 1, 0), (0, 0, 1))),
          "joint3": ((0, 0, 0), ((1, 0, 0), (0, 1, 0), (0, 0, 1)))},
}
LINE = ((0, 0, 0), (2, 0, 0), (4, 0, 0), (6, 0, 0))
POSE = (5.0, -12.0, 20.0)
YZX = 1
# after Reroot at joint3 on the posed chain: joint -> (parent, Translate (Maya axes; a root: its world position),
# jointOrient)
REROOTED = {
    "joint3": (None, (3.22012, 1.72593, 1.41607), (4.88948, -28.1485, 38.4108)),
    "joint2": ("joint3", (-1.83832, 0.68404, 0.390746), (-22.2171, 18.3824, -43.2767)),
    "joint1": ("joint2", (-1.83832, 0.68404, 0.390746), (-22.2171, 18.3824, -43.2767)),
    "joint4": ("joint3", (2, 0, 0), (0, 0, 0)),
}
REROOTED_REST = {
    "joint3": (None, (4, 0, 0)), "joint2": ("joint3", (-2, 0, 0)), "joint1": ("joint2", (-2, 0, 0)),
    "joint4": ("joint3", (2, 0, 0)),
}
# the posed chain's world axes in Maya's world (before and after Reroot)
WORLD_AXES = {"joint1": ((0.919158, 0.315152, 0.236278), (-0.34202, 0.936117, 0.0819)),
              "joint3": ((0.355515, 0.656919, 0.664881), (-0.871113, 0.490712, -0.019049)),
              "joint4": ((-0.027805, 0.623213, 0.781558), None)}


def _kit(p):
    """A Maya Y-up point or vector in the kit's Z-up world."""
    return (p[0], -p[2], p[1])


def _clean():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for coll in (bpy.data.objects, bpy.data.armatures, bpy.data.actions):
        for idb in list(coll):
            coll.remove(idb)
    cmds.select(clear=True)


def _arm():
    return next(o for o in bpy.data.objects if o.type == 'ARMATURE')


def _tool(points, **options):
    _clean()
    k = units.maya_unit(bpy.context.scene)
    pts = [[c * k for c in _kit(p)] for p in points]
    assert bpy.ops.allset.joint_tool(points=json.dumps(pts), **options) == {'FINISHED'}
    return _arm()


def _script(points):
    _clean()
    for p in points:
        cmds.joint(p=_kit(p))
    return _arm()


def _pose_mode(arm, picked):
    for o in bpy.context.scene.objects:
        o.select_set(o == arm)
    bpy.context.view_layer.objects.active = arm
    if bpy.context.mode != 'POSE':
        bpy.ops.object.mode_set(mode='POSE')
    for pb in arm.pose.bones:
        cb.set_bone_selected(pb, pb.name == picked)
    arm.data.bones.active = arm.data.bones[picked]


def _orient_joint(points, **options):
    arm = _script(points)
    _pose_mode(arm, "joint1")
    assert bpy.ops.allset.orient_joint(**options) == {'FINISHED'}
    return arm


def _world_axes(arm, name):
    """Joint ``name``'s world X, Y, Z (posed) in Maya's world axes."""
    pb = arm.pose.bones[name]
    q = pb.bone.get(jf.MAYA_FRAME)
    turn = Quaternion(q).to_matrix() if q is not None and len(q) == 4 else Quaternion().to_matrix()
    f = jf.MAYA_WORLD.transposed() @ arm.matrix_world.to_3x3().normalized() @ pb.matrix.to_3x3().normalized() \
        @ jf.JOINT_AXES @ turn
    return [tuple(f.col[i]) for i in range(3)]


def _reading(arm, name):
    """(parent, Translate, jointOrient, Rotate, rotateOrder, world position) through getAttr; the Attribute Editor's
    jointOrient must agree."""
    if bpy.context.mode != 'POSE':
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode='POSE')
    pb = arm.pose.bones[name]
    jo = cmds.getAttr(name + ".jointOrient")[0]
    ae = [math.degrees(v) for v in ae_rows.joint_orient(pb)]
    assert _close(jo, ae), (name, jo, ae)
    return (pb.parent.name if pb.parent else None, cmds.getAttr(name + ".translate")[0], jo,
            cmds.getAttr(name + ".rotate")[0], cmds.getAttr(name + ".rotateOrder"),
            tuple(cmds.xform(name, q=True, ws=True, t=True)))


def _close(a, b, tol=TOL):
    return all(abs(float(x) - float(y)) < tol for x, y in zip(a, b))


def _check_oriented(arm, chain, entry, bad):
    for name, (jo, axes) in ORIENTED[chain].items():
        got = _reading(arm, name)
        if not _close(got[2], jo):
            bad.append((entry, chain, name, "jointOrient", jo, got[2]))
        for i, (want, have) in enumerate(zip(axes, _world_axes(arm, name))):
            if not _close(have, want):
                bad.append((entry, chain, name, "axis " + "XYZ"[i], want, have))
        if name != "joint1":
            length = 2.0
            if not _close(got[1], (length, 0, 0)):
                bad.append((entry, chain, name, "translate", (length, 0, 0), got[1]))


def test_orient_xyz_yup_on_a_bent_chain():
    """Joint Tool and Orient Joint (Auto orient secondary axis off): X down the bone, Z the bend normal."""
    bad = []
    for chain, points in CHAINS.items():
        _check_oriented(_tool(points, auto_secondary=False), chain, "Joint Tool", bad)
        _check_oriented(_orient_joint(points, auto_secondary=False), chain, "Orient Joint", bad)
    assert not bad, bad


def test_joint_tool_and_orient_joint_agree():
    """One orient rule: the Joint Tool's finish and Orient Joint give the same joints, with either secondary-axis
    choice."""
    bad = []
    for chain, points in CHAINS.items():
        for aos in (True, False):
            tool = _tool(points, auto_secondary=aos)
            a = {n: (_reading(tool, n)[1:3], _world_axes(tool, n)) for n in ORIENTED[chain]}
            oj = _orient_joint(points, auto_secondary=aos)
            b = {n: (_reading(oj, n)[1:3], _world_axes(oj, n)) for n in ORIENTED[chain]}
            for n in a:
                flat = lambda r: [x for part in (r[0][0], r[0][1], *r[1]) for x in part]
                if not _close(flat(a[n]), flat(b[n])):
                    bad.append((chain, aos, n, a[n], b[n]))
    assert not bad, bad


# Joint Tool and Orient Joint at their factory options (primary X, secondary Y toward world +Y, Auto orient secondary
# axis on, Orient Joint to World off) on chain A: X down the bone, Y the bend normal, the end joint keeps its
# parent's orientation (jointOrient 0, not lined up with the world)
FACTORY_A = {"joint1": ((90, 0, 0), ((1, 0, 0), (0, 0, 1), (0, -1, 0))),
             "joint2": ((0, 90, 0), ((0, 1, 0), (0, 0, 1), (1, 0, 0))),
             "joint3": ((0, 0, 0), ((0, 1, 0), (0, 0, 1), (1, 0, 0)))}


def _check_factory(arm, entry, bad):
    for name, (jo, axes) in FACTORY_A.items():
        got = _reading(arm, name)
        if not _close(got[2], jo):
            bad.append((entry, name, "jointOrient", jo, got[2]))
        for i, (want, have) in enumerate(zip(axes, _world_axes(arm, name))):
            if not _close(have, want):
                bad.append((entry, name, "axis " + "XYZ"[i], want, have))
        want_t = (0, 0, 0) if name == "joint1" else (2, 0, 0)
        for what, want, have in (("translate", want_t, got[1]), ("rotate", (0, 0, 0), got[3])):
            if not _close(have, want):
                bad.append((entry, name, what, want, have))
        if got[4] != 0:
            bad.append((entry, name, "rotateOrder", 0, got[4]))
        pb = arm.pose.bones[name]                       # the Channel Box rows read the same
        for key, want in zip(("tx", "ty", "tz", "rx", "ry", "rz"), (*want_t, 0, 0, 0)):
            if name != "joint1" or key[0] == "r":
                shown, internal = cb.get_value(pb, key), cmds.to_internal(key, want)
                if abs(shown - internal) > TOL:
                    bad.append((entry, name, "Channel Box " + key, internal, shown))


def test_factory_options_on_chain_a():
    """The Joint Tool and Orient Joint with no options given (their factory options)."""
    bad = []
    _check_factory(_tool(CHAINS["A"]), "Joint Tool", bad)
    _check_factory(_orient_joint(CHAINS["A"]), "Orient Joint", bad)
    assert not bad, bad


def test_plain_script_joints_set_no_orientation():
    bad = []
    for chain, points in CHAINS.items():
        arm = _script(points)
        for i, name in enumerate(("joint1", "joint2", "joint3")):
            got = _reading(arm, name)
            offset = _kit([b - a for a, b in zip(points[i - 1], points[i])]) if i else (0, 0, 0)
            if not _close(got[2], (0, 0, 0)) or not _close(got[1], offset):
                bad.append((chain, name, got[1:3], offset))
            for want, have in zip(((1, 0, 0), (0, 1, 0), (0, 0, 1)), _world_axes(arm, name)):
                if not _close(have, want):
                    bad.append((chain, name, "axes", want, have))
    assert not bad, bad


def _line(posed):
    arm = _tool(LINE, auto_secondary=False)
    for i in range(1, 5):
        cmds.setAttr(f"joint{i}.rotateOrder", YZX)
        if posed:
            for a, v in zip("XYZ", POSE):
                cmds.setAttr(f"joint{i}.rotate{a}", v)
    return arm


def _reroot(arm, name):
    _pose_mode(arm, name)
    assert bpy.ops.allset.menu_item(item="Skeleton/Reroot Skeleton") == {'FINISHED'}


def test_reroot_keeps_the_pose_rotate_and_order():
    arm = _line(True)
    before = {n: (_reading(arm, n), _world_axes(arm, n)) for n in REROOTED}
    for name, (x, y) in WORLD_AXES.items():
        have = before[name][1]
        assert _close(have[0], x) and (y is None or _close(have[1], y)), (name, have)
    _reroot(arm, "joint3")
    bad = []
    for name, (parent, t, jo) in REROOTED.items():
        got = _reading(arm, name)
        want_t = _kit(t) if parent is None else t        # a root's Translate is a world position (kit numbers)
        checks = (("parent", parent, got[0]), ("translate", want_t, got[1]), ("jointOrient", jo, got[2]),
                  ("rotate", POSE, got[3]), ("rotateOrder", YZX, got[4]), ("world position", before[name][0][5],
                                                                             got[5]))
        for what, want, have in checks:
            same = want == have if what in ("parent", "rotateOrder") else _close(have, want)
            if not same:
                bad.append((name, what, want, have))
        for i, (want, have) in enumerate(zip(before[name][1], _world_axes(arm, name))):
            if not _close(have, want, 1e-4):
                bad.append((name, "world axis " + "XYZ"[i], want, have))
    kids = sorted(b.name for b in arm.data.bones["joint3"].children)
    assert kids == ["joint2", "joint4"], kids
    assert arm.data.bones.active.name == "joint3"
    assert not bad, bad


def test_reroot_unposed_moves_nothing():
    arm = _line(False)
    before = {n: (_reading(arm, n)[5], _world_axes(arm, n)) for n in REROOTED_REST}
    _reroot(arm, "joint3")
    bad = []
    for name, (parent, t) in REROOTED_REST.items():
        got = _reading(arm, name)
        if got[0] != parent or not _close(got[1], t) or not _close(got[2], (0, 0, 0)) or got[4] != YZX:
            bad.append((name, got))
        if not _close(got[5], before[name][0]):
            bad.append((name, "moved", before[name][0], got[5]))
        for want, have in zip(before[name][1], _world_axes(arm, name)):
            if not _close(have, want, 1e-4):
                bad.append((name, "axes re-aimed", want, have))
    assert not bad, bad
    _pose_mode(arm, "joint3")
    assert bpy.ops.allset.reroot_skeleton() == {'FINISHED'}       # already the root: nothing changes
    assert arm.data.bones["joint3"].parent is None
