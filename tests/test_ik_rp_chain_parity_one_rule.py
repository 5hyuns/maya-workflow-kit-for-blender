"""A Rotate-Plane IK handle on four joints or more poses the chain one way, like Maya (owner: ik_rp.solve_chain, the
solve itself ik_rp_chain.Chain): moving the handle by its Translate in the Channel Box, the Attribute Editor, the
script commands setAttr / move / xform, or by keys on playback gives the same joints. The pose depends only on where
the handle is (not on the way it got there, not on the joints' Rotate before), the end joint reaches a goal within
reach, a goal beyond reach straightens the chain toward it, Twist turns the whole chain about the start -> handle line,
a planar chain stays in the plane of the handle line and the Pole Vector, Ik Blend 0 / Solver Enable off leave the
joints to their own Rotate, and Delete of the handle takes its pieces along. A three-joint chain keeps Blender's IK."""
import json
import math
from importlib import import_module

import bpy
from mathutils import Matrix, Vector

import kit
import test_transform_values_one_rule as tv

ik_rp = import_module(kit.MODULE + ".operators.ik_rp")
ik_fk = import_module(kit.MODULE + ".operators.ik_fk")
ik_fk_control = import_module(kit.MODULE + ".operators.ik_fk_control")
skin = import_module(kit.MODULE + ".operators.skin")
dag = import_module(kit.MODULE + ".operators.dag")
units = import_module(kit.MODULE + ".operators.units")
cb_nodes = import_module(kit.MODULE + ".ui.cb_nodes")

TOL = 1e-4
ZIG = ((0, 0, 0), (2, 1, 1), (4, 1.5, -0.5), (6, -0.5, 0.5), (8, 0, 0))       # five joints, not in one plane
FLAT = ((0, 0, 0), (2, 0, 1), (4, 0, -0.5), (6, 0, 0.8), (8, 0, 0))           # five joints in the XZ plane
NEAR = Vector((5.0, 1.0, 1.5))


def _clean():
    tv._clean()
    for coll in (bpy.data.armatures, bpy.data.actions):
        for idb in list(coll):
            coll.remove(idb)
    bpy.context.scene.frame_set(1)


def _chain(points=ZIG):
    """A Joint Tool skeleton through ``points`` and an RP handle from its first to its last joint."""
    _clean()
    k = units.maya_unit(bpy.context.scene)
    pts = [[c * k for c in p] for p in points]
    assert bpy.ops.allset.joint_tool(points=json.dumps(pts)) == {'FINISHED'}
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    bpy.context.view_layer.objects.active = arm
    if bpy.context.mode != 'POSE':
        bpy.ops.object.mode_set(mode='POSE')
    names = [b.name for b in arm.data.bones]
    handle = skin.create_ik(bpy.context, arm, (names[0], 'HEAD'), (names[-1], 'HEAD'), "RP")
    bpy.ops.object.mode_set(mode='OBJECT')
    _settle()
    return arm, handle


def _settle():
    for _ in range(4):
        bpy.context.view_layer.update()
        if ik_fk_control._pending[0]:
            ik_fk_control._rerun()          # what the kit's one-shot timer does after the update


def _joints(arm):
    """World positions of the chain's joints (heads, then the last bone's tail)."""
    bones = [arm.pose.bones[b.name] for b in arm.data.bones]
    pts = [arm.matrix_world @ pb.head for pb in bones[:-1]]
    return pts + [arm.matrix_world @ bones[-2].tail]


def _rotates(arm):
    return [tuple(cb_nodes.joint_rotate(arm.pose.bones[b.name])) for b in arm.data.bones]


def _same(a, b, what):
    worst = max((p - q).length for p, q in zip(a, b))
    assert worst < TOL, (what, worst, [tuple(round(c, 4) for c in p) for p in a],
                         [tuple(round(c, 4) for c in p) for p in b])


def _goal(handle, where):
    handle.location = where
    _settle()


def _by_entry(name):
    entry = tv.ENTRIES[name]

    def run(handle, where):
        k = units.maya_unit(bpy.context.scene)
        for i, key in enumerate(("tx", "ty", "tz")):
            entry(handle, key, round(where[i] / k, 6))
        _settle()
    return run


def _by_keys(handle, where):
    sc = bpy.context.scene
    sc.frame_set(1)
    handle.keyframe_insert("location", frame=1)
    handle.location = where
    handle.keyframe_insert("location", frame=10)
    handle.location = (0.0, 0.0, 0.0)
    sc.frame_set(1)
    sc.frame_set(10)
    _settle()


ENTRIES = {"Translate": _goal, **{n: _by_entry(n) for n in ("Channel Box", "Attribute Editor", "setAttr",
                                                             "move / rotate / scale", "xform")},
           "keys on playback": _by_keys}


def test_kit_solves_four_joints_or_more():
    arm, handle = _chain()
    found = skin.ik_constraints_on(handle)
    assert found and not found[0][2].use_location, "the IK constraint keeps no position goal"
    bones = ik_fk.chain(found[0][1], found[0][2])
    assert len(bones) == 4 and all(pb.constraints.get(ik_rp.SOLVE_CON) for pb in bones), bones
    # three joints: Blender's IK, no kit pieces
    arm3, handle3 = _chain(ZIG[:3])
    con = skin.ik_constraints_on(handle3)[0][2]
    assert con.use_location and ik_rp.SOLVE not in handle3.keys()
    assert not [pb for pb in arm3.pose.bones if pb.constraints.get(ik_rp.SOLVE_CON)]


def test_every_entry_poses_the_chain_the_same():
    got = {}
    for name, entry in ENTRIES.items():
        arm, handle = _chain()
        entry(handle, NEAR)
        assert (handle.matrix_world.translation - NEAR).length < TOL, (name, handle.matrix_world.translation)
        got[name] = (_joints(arm), _rotates(arm))
    first = got["Translate"]
    assert (first[0][-1] - NEAR).length < TOL, ("the end joint reaches the handle", first[0][-1])
    for name, (pts, rots) in got.items():
        _same(pts, first[0], name)
        _same([Vector(r) for r in rots], [Vector(r) for r in first[1]], name + " Rotate")


def test_the_pose_depends_only_on_the_handle():
    arm, handle = _chain()
    _goal(handle, NEAR)
    want = _joints(arm)
    _goal(handle, Vector((3.0, -2.0, 2.0)))
    _goal(handle, Vector((9.5, 0.5, 0.0)))
    _goal(handle, NEAR)
    _same(_joints(arm), want, "after other goals")
    # the joints' Rotate before the move does not change the result (with the Pole Vector and Twist the handle has
    # then: IK Handle Snap may carry them along with the turned joints)
    arm, handle = _chain()
    for pb in arm.pose.bones:
        pb.rotation_euler = (0.3, -0.2, 0.4)
    _settle()
    _goal(handle, NEAR)
    turned = _joints(arm)
    plane = [float(handle[n]) for n in (*ik_rp.PV, ik_rp.TWIST)]
    arm, handle = _chain()
    for n, v in zip((*ik_rp.PV, ik_rp.TWIST), plane):
        handle[n] = v
    _goal(handle, NEAR)
    _same(turned, _joints(arm), "joints turned first")


def test_goal_beyond_reach_straightens_toward_it():
    arm, handle = _chain()
    pts0 = _joints(arm)
    full = sum((b - a).length for a, b in zip(pts0, pts0[1:]))
    start = pts0[0]
    far = start + Vector((1.0, 0.3, 0.2)).normalized() * full * 1.4
    _goal(handle, far)
    pts = _joints(arm)
    u = (far - start).normalized()
    for i, p in enumerate(pts):
        assert ((p - start) - u * (p - start).dot(u)).length < TOL, ("on the handle line", i, p)
    assert abs((pts[-1] - start).length - full) < TOL
    # a little past the rest reach: the end joint still reaches the handle, the chain not yet straight
    reach = (pts0[-1] - start).length
    mid = start + (pts0[-1] - start).normalized() * (reach + 0.5 * (full - reach))
    _goal(handle, mid)
    pts = _joints(arm)
    assert (pts[-1] - mid).length < TOL, pts[-1]
    off = max(((p - start) - (mid - start).normalized() * (p - start).dot((mid - start).normalized())).length
              for p in pts)
    assert off > 1e-3, off


def test_twist_turns_the_chain_about_the_handle_line():
    arm, handle = _chain()
    _goal(handle, NEAR)
    base = _joints(arm)
    handle[ik_rp.TWIST] = 30.0
    handle.update_tag()
    _settle()
    start = base[0]
    turn = Matrix.Rotation(math.radians(30.0), 3, (NEAR - start).normalized())
    _same(_joints(arm), [start + turn @ (p - start) for p in base], "Twist 30")


def test_planar_chain_stays_in_the_pole_vector_plane():
    arm, handle = _chain(FLAT)
    pv = Vector((0.0, 1.0, 1.0)).normalized()
    k = units.maya_unit(bpy.context.scene)
    for name, v in zip(ik_rp.PV, ik_rp.to_maya(pv) / k):
        handle[name] = float(v)
    goal = Vector((5.0, 0.0, 0.0))
    _goal(handle, goal)
    pts = _joints(arm)
    n = (goal - pts[0]).cross(pv).normalized()
    for i, p in enumerate(pts):
        assert abs((p - pts[0]).dot(n)) < TOL, ("in the plane", i, p)


def test_ik_blend_and_solver_enable_leave_the_joints_free():
    arm, handle = _chain()
    fk = _joints(arm)
    _goal(handle, NEAR)
    solved = _joints(arm)
    assert max((a - b).length for a, b in zip(fk, solved)) > 0.1
    for pb in arm.pose.bones:
        pb.rotation_euler = (0.0, 0.0, 0.0)
    handle[ik_fk.IK_BLEND] = 0.0
    handle.update_tag()
    _settle()
    _same(_joints(arm), fk, "Ik Blend 0")
    handle[ik_fk.IK_BLEND] = 1.0
    con = skin.ik_constraints_on(handle)[0][2]
    con.mute = True
    handle.update_tag()
    _settle()
    _same(_joints(arm), fk, "Solver Enable off")
    con.mute = False
    handle.update_tag()
    _settle()
    _goal(handle, Vector((4.0, 0.0, 0.0)))     # IK Handle Snap left the handle on the end joint: put it back
    _goal(handle, NEAR)
    _same(_joints(arm), solved, "Solver Enable on")


def test_older_scene_gets_the_pieces_on_its_next_update():
    arm, handle = _chain()
    _goal(handle, NEAR)
    want = _joints(arm)
    ik_rp.release_solve(handle)           # an IK handle as older builds saved it
    _settle()
    _goal(handle, Vector((4.0, 0.0, 0.0)))
    _goal(handle, NEAR)
    _same(_joints(arm), want, "after the upgrade")
    assert ik_rp.SOLVE in handle.keys()


def test_delete_of_the_handle_takes_its_pieces():
    arm, handle = _chain()
    _goal(handle, NEAR)
    dag.delete_hierarchy(bpy.context, [handle])
    _settle()
    assert not [pb for pb in arm.pose.bones if pb.constraints.get(ik_rp.SOLVE_CON)]
    assert not [o for o in bpy.data.objects if ik_rp.SOLVE_OF in o.keys()]
