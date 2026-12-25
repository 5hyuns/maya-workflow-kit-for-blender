# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya ikRPsolver on a kit IK handle (Issue #162).

Maya 2026:
- a new RP handle gets a **default pole vector**, worked out with every joint of the chain (the start joint too) at
  its preferred angle: d = start -> end joint, p = the in-between joint with the largest |p × d| (from the start
  joint), pv = d × (p × d) — that joint's offset across the chain — taken in the start joint's parent space and
  carried to world like a normal (the inverse transpose: the same as world unless that parent is scaled unevenly);
  length 2 × jointDisplayScale. A chain that is straight in that pose takes ``straight_fallback`` in the start
  joint's frame (also at its preferred angle), pv = d × n;
- on exactly 3 joints, when every component of the middle joint's jointOrient, rotate and preferredAngle is under
  1e-6 rad and the two bones bend by less than 1 − cos θ = 1e-5, ``ikHandle`` first writes preferredAngle (0, 90, 0)
  on the middle joint, so the pv comes from that bent pose; longer straight chains get the fallback and stay straight;
- the solve plane: v = pv perpendicular to u = start -> goal, turned about u by +twist (right-handed); the elbow is on
  the v side. Pole Vector constraint: pv = target − start joint.

Three joints (two bones), Blender: the IK constraint's pole target at root + R(u, twist)·pv. Blender's IK turns the
chain about root -> target so that the base bone's X axis points at the pole, then by pole_angle; ``pole_angle`` turns the rest bend there
instead, which puts a 2-bone elbow in Maya's plane (Blender's IK keeps a 2-bone chain in one plane: Maya's elbow
for a chain that bends about a joint axis, as Orient Joint leaves it; out of reach Blender's IK keeps a sliver of
bend). That pole direction lies across the base bone, so its side of the start -> end line changes when the angle
between the base bone and start -> end goes past 90°: when that angle is past 90° at rest or for the goal (not both),
the helper goes on the other side of the start -> goal line (``_across``), which keeps the elbow on Maya's side,
the pv side (Maya keeps the elbow's rest bend). A straight chain
needs a starting bend (Blender's IK starts from the pose): the in-between joints get their preferred angle, else 1°
toward the pole (0.01 rad is enough, less is not).

Four joints or more: the kit solves the chain with Maya's rule (``ik_rp_chain``) and turns each joint to the
result with a Copy Rotation from a hidden empty; the IK constraint stays as the handle's record (target, chain, Ik
Blend, Solver Enable) with its position goal off.

Kit pieces: the handle's custom properties ``poleVectorX/Y/Z`` (Maya units, Maya axes) and ``twist`` (degrees) are
its Channel Box channels; a hidden empty ``<handle>Pole`` (at the chain's start joint + the turned pv, world, like
the skeleton) is the IK pole target, parented to the start joint's parent so it moves with the skeleton; ``update``
(depsgraph / frame handlers) keeps it at start joint + R(u, twist)·pv and, after Constrain > Pole Vector, pv = target −
start joint.
"""

import math

import bpy
from bpy.app.handlers import persistent
from mathutils import Matrix, Quaternion, Vector

from . import units

from .. import update_summary

PV = ("poleVectorX", "poleVectorY", "poleVectorZ")
TWIST = "twist"
HELPER = "allset_pole_helper"          # handle -> its pole helper empty
OWNER = "allset_pole_of"               # helper -> its handle
POLE_OBJECT = "allset_pole_object"     # handle -> the Pole Vector constraint's target
PREBEND = math.radians(1.0)
# Maya world axes in Blender world (joint_frames.MAYA_WORLD): Maya X -> X, Y -> Z, Z -> -Y
_M2B = ((1.0, 0.0, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0))


def to_blender(m):
    return Vector((m[0], -m[2], m[1]))


def to_maya(b):
    return Vector((b[0], b[2], -b[1]))


def _signed(a, b, axis):
    ang = a.angle(b)
    return ang if axis.dot(a.cross(b)) >= 0.0 else -ang


def _preferred_rot(pb):
    """The joint's preferred angle as a rotation (pose Euler in bone axes, degrees, in the bone's Euler order as Set
    Preferred Angle stores it; none = no turn)."""
    from mathutils import Euler
    from .rig_maya import PREFERRED_PROP
    a = pb.get(PREFERRED_PROP)
    if a is None or len(a) != 3:
        return Matrix.Identity(4)
    order = pb.rotation_mode if pb.rotation_mode not in ('QUATERNION', 'AXIS_ANGLE') else 'XYZ'
    return Euler([math.radians(x) for x in a], order).to_matrix().to_4x4()


def parent_matrix(arm, root):
    """World matrix of the start joint's parent space (parent joint's pose, else the skeleton object)."""
    if root.parent is None:
        return arm.matrix_world.copy()
    return arm.matrix_world @ root.parent.matrix @ root.parent.bone.matrix_local.inverted()


def preferred_pose(arm, bones):
    """World matrices of the chain's bones with every joint, the start joint too, turned to its preferred angle
    (its location kept), and the end joint's world position."""
    m = parent_matrix(arm, bones[0])
    mats, prev = [], None
    for b in bones:
        rest = b.bone.matrix_local if prev is None else prev.bone.matrix_local.inverted() @ b.bone.matrix_local
        m = m @ rest @ Matrix.Translation(b.matrix_basis.translation) @ _preferred_rot(b)
        mats.append(m)
        prev = b
    return mats, m @ Vector((0.0, bones[-1].bone.length, 0.0))


def straight_fallback(d_local):
    """Maya's straight-chain normal in the start joint's frame: the axis e_k of the smallest |component| of d (the
    last one on a tie; a component under 1e-6 of the largest counts as 0), made perpendicular to d."""
    size = [abs(c) for c in d_local]
    size = [0.0 if c < 1e-6 * max(size) else c for c in size]
    k = max(i for i in range(3) if size[i] == min(size))
    e = Vector((0.0, 0.0, 0.0))
    e[k] = 1.0
    return e * d_local.length_squared - d_local * d_local[k]


# a chain counts as straight when every in-between joint is off the start -> end line by < 1e-6 |d| (relative:
# Blender keeps bone ends in float32)
STRAIGHT_REL = 1e-6


def default_pole_vector(points, length, start_frame=None, parent=None):
    """The pole vector a new RP handle gets (world, like Maya) for the chain ``points`` (start .. end, world,
    preferred pose): d × (p × d) for the in-between joint p farthest off the line (the first of equals), in the start
    joint's ``parent`` space (a 3x3, world when None) and carried to world as a normal; a straight chain:
    ``straight_fallback`` in ``start_frame`` (the start joint's Maya axes in world, a 3x3; world axes when None)."""
    p0 = points[0]
    m = parent.to_3x3() if parent is not None else Matrix.Identity(3)
    inv = m.inverted()
    d = inv @ (points[-1] - p0)
    best, best_n2 = None, 0.0
    for p in points[1:-1]:
        n = (inv @ (p - p0)).cross(d)
        if best is None or n.length_squared > best_n2 * (1.0 + 1e-9):
            best, best_n2 = n, n.length_squared
    if best is not None and best_n2 >= (STRAIGHT_REL * d.length_squared) ** 2:
        v = inv.transposed() @ d.cross(best)
    else:
        dw = points[-1] - p0
        frame = start_frame if start_frame is not None else Matrix(_M2B).transposed()
        v = dw.cross(frame @ straight_fallback(frame.inverted() @ dw))
    return v.normalized() * length


# ikHandle on 3 joints writes preferredAngle (0, 90, 0) on the middle joint: 90° about the joint's Maya Y (the bone's Z
# when the joint's Maya frame is the bone's, joint_frames.JOINT_AXES), stored like rig_maya.PREFERRED_PROP (pose
# Euler XYZ in bone axes)
AUTO_PREFERRED = (0.0, 0.0, 90.0)
AUTO_SMALL = 1e-6           # rad: each component of the middle joint's jointOrient, rotate, preferred angle
AUTO_BEND = 1e-5            # 1 − cos θ between the two bones


def maya_axes(arm, bone, world=None):
    """World rotation (3x3) of the joint's Maya axes (joint_frames.maya_frame for a Bone): at rest, or for the bone's
    world matrix ``world``."""
    from .joints import JOINT_AXES, MAYA_FRAME
    if world is None:
        world = arm.matrix_world @ bone.matrix_local
    f = world.to_3x3().normalized() @ JOINT_AXES
    q = bone.get(MAYA_FRAME)
    return f @ Quaternion(q).to_matrix() if q is not None and len(q) == 4 else f


def auto_preferred_angle(bone):
    """Maya's preferredAngle (0, 90, 0) for ``bone``'s joint as the kit stores it (degrees, pose Euler XYZ)."""
    from .joints import JOINT_AXES, MAYA_FRAME
    q = bone.get(MAYA_FRAME)
    if q is None or len(q) != 4:
        return list(AUTO_PREFERRED)
    axis = JOINT_AXES @ Quaternion(q).to_matrix() @ Vector((0.0, 1.0, 0.0))
    return [math.degrees(a) for a in Quaternion(axis, math.radians(90.0)).to_euler('XYZ')]


def _small(rot3):
    return all(abs(a) < AUTO_SMALL for a in rot3.to_euler('XYZ'))


def auto_preferred(arm, bones):
    """True when Maya's ikHandle would write preferredAngle (0, 90, 0) on the middle joint."""
    from .rig_maya import PREFERRED_PROP
    if len(bones) != 2:
        return False
    root, mid = bones
    pa = mid.get(PREFERRED_PROP)
    if pa is not None and any(abs(math.radians(a)) >= AUTO_SMALL for a in pa):
        return False
    if not _small(mid.matrix_basis.to_3x3().normalized()):
        return False
    if not _small(maya_axes(arm, root.bone).inverted() @ maya_axes(arm, mid.bone)):     # jointOrient
        return False
    a = mid.bone.head_local - root.bone.head_local
    b = mid.bone.tail_local - mid.bone.head_local
    if a.length < 1e-12 or b.length < 1e-12:
        return False
    return 1.0 - a.normalized().dot(b.normalized()) < AUTO_BEND


def pole_angle(arm, bones, bend):
    """Blender pole_angle reproducing Maya's plane: −signed angle (about the rest chain axis) from the base bone's X
    to ``bend`` (armature-space rest direction of the elbow side), both made perpendicular to the axis."""
    root, end = bones[0].bone, bones[-1].bone
    u = (end.tail_local - root.head_local).normalized()
    x = root.matrix_local.to_3x3().col[0]
    x = (x - u * x.dot(u)).normalized()
    e = (bend - u * bend.dot(u)).normalized()
    return -_signed(x, e, u)


def _rest_bend(bones, fallback):
    """The rest chain's bend direction (armature space): the farthest in-between joint's perpendicular offset, else
    ``fallback`` (a straight rest chain)."""
    root, end = bones[0].bone, bones[-1].bone
    p0 = root.head_local
    d = end.tail_local - p0
    best, best_n2 = None, 0.0
    for b in bones[1:]:
        n = (b.bone.head_local - p0).cross(d)
        if best is None or n.length_squared > best_n2 + 1e-10:
            best, best_n2 = n, n.length_squared
    if best is None or best_n2 < 1e-10 * max(d.length_squared, 1e-12) ** 2:
        return fallback, True
    return d.cross(best), False


def _prebend(arm, bones, bend):
    """Give a straight chain's in-between joints a starting bend toward ``bend`` (armature space): their preferred
    angle when they have one (Maya bends a straight chain that way), else 1°. Only joints at rest."""
    from .rig_maya import PREFERRED_PROP
    from mathutils import Euler
    u = (bones[-1].bone.tail_local - bones[0].bone.head_local).normalized()
    axis = u.cross(bend - u * bend.dot(u))
    for b in bones[1:]:
        if b.matrix_basis.to_quaternion().angle > 1e-9:
            continue
        if PREFERRED_PROP in b and any(abs(a) > 1e-9 for a in b[PREFERRED_PROP]):
            q = _preferred_rot(b).to_quaternion()
        else:
            local = b.bone.matrix_local.to_3x3().inverted() @ axis
            q = Quaternion(local.normalized(), -PREBEND)
        if b.rotation_mode == 'QUATERNION':
            b.rotation_quaternion = q
        elif b.rotation_mode == 'AXIS_ANGLE':
            ax, ang = q.to_axis_angle()
            b.rotation_axis_angle = (ang, *ax)
        else:
            b.rotation_euler = q.to_euler(b.rotation_mode)


def _maya_unit(context=None):
    scene = getattr(context or bpy.context, "scene", None)
    return units.maya_unit(scene) if scene is not None else 1.0


def initial_pole_vector(arm, bones, length):
    """What Maya's ikHandle does to the chain ``bones``: writes the automatic preferred angle when it applies, then
    returns the default pole vector (world, ``length`` long)."""
    if auto_preferred(arm, bones):
        from .rig_maya import PREFERRED_PROP
        bones[1][PREFERRED_PROP] = auto_preferred_angle(bones[1].bone)
    mats, end = preferred_pose(arm, bones)
    pts = [m.translation.copy() for m in mats] + [end]
    start = maya_axes(arm, bones[0].bone, mats[0])
    return default_pole_vector(pts, length, start, parent_matrix(arm, bones[0]))


def setup(context, arm, ik_bone, con, handle, display_scale=1.0):
    """Maya RP handle: default pole vector + Twist channels on ``handle``, the hidden pole helper, pole_angle, and a
    starting bend for a straight chain. Returns the helper."""
    from .ik_fk import chain
    bones = chain(ik_bone, con)
    k = _maya_unit(context)
    context.view_layer.update()
    pv = initial_pole_vector(arm, bones, 2.0 * display_scale * k)
    for i, name in enumerate(PV):
        handle[name] = float(to_maya(pv)[i] / k)
        handle.id_properties_ui(name).update(default=0.0)
    handle[TWIST] = 0.0
    handle.id_properties_ui(TWIST).update(default=0.0, subtype='NONE')
    helper = bpy.data.objects.new(f"{handle.name}Pole", None)
    for col in handle.users_collection or (context.scene.collection,):
        col.objects.link(helper)
        break
    helper.empty_display_type = 'SPHERE'
    helper.empty_display_size = 0.2 * k
    helper.hide_viewport = True
    helper.hide_select = True
    helper.hide_render = True
    helper[OWNER] = handle.name
    # parented to the start joint's parent (bone, or the skeleton object): the helper follows the skeleton without a
    # dependency on the IK chain itself (a Copy Location of the start joint made a cycle — the IK reads the helper —
    # and the GUI evaluated the pole stale)
    helper.parent = arm
    if bones[0].parent is not None:
        helper.parent_type = 'BONE'
        helper.parent_bone = bones[0].parent.name
    helper.matrix_world = Matrix.Translation(arm.matrix_world @ bones[0].head + pv)
    handle[HELPER] = helper
    # Blender's pole angle for Maya's plane (the rest bend; a straight rest chain: the pole direction)
    inv = (arm.matrix_world @ bones[0].matrix @ bones[0].bone.matrix_local.inverted()).to_3x3().inverted()
    bend, straight = _rest_bend(bones, inv @ pv)
    con.pole_target = helper
    con.pole_angle = pole_angle(arm, bones, bend)
    if straight and len(bones) == 2:
        _prebend(arm, bones, bend)
    update_handle(handle)
    return helper


def _handle_chain(handle):
    """(armature, pose bones of the RP handle's chain) (None when the chain is gone)."""
    from .skin import ik_constraints_on
    from .ik_fk import chain
    for arm, pb, con in ik_constraints_on(handle):
        return arm, chain(pb, con)
    return None


def handle_root(handle):
    """(armature, start pose bone) of the RP handle's chain (None when the chain is gone)."""
    found = _handle_chain(handle)
    return None if found is None else (found[0], found[1][0])


def _across(arm, bones, goal_distance):
    """A 2-bone chain: whether the angle between the base bone and start -> end is past 90° at rest or for a goal
    ``goal_distance`` away (world), not both. Blender's IK turns the chain so that the pole direction (across the
    base bone) faces the pole; its side of the start -> end line changes with that angle."""
    if len(bones) != 2:
        return False
    m = arm.matrix_world.to_3x3()
    p0, p1, p2 = (m @ bones[0].bone.head_local, m @ bones[1].bone.head_local, m @ bones[1].bone.tail_local)
    a2, b2 = (p1 - p0).length_squared, (p2 - p1).length_squared
    c = min(goal_distance, math.sqrt(a2) + math.sqrt(b2))
    return ((p1 - p0).dot(p2 - p0) < 0.0) != (a2 + c * c < b2)


def pole_vector(handle):
    return to_blender([float(handle.get(n, 0.0)) for n in PV]) * _maya_unit()


def update_handle(handle, depsgraph=None):
    """Put the handle's pole helper at root + R(u, twist)·pv, turned a half turn more about u when ``_across`` (and
    pv = Pole Vector target − start joint)."""
    helper = handle.get(HELPER)
    if helper is None or not isinstance(helper, bpy.types.Object):
        return False
    found = _handle_chain(handle)
    if found is None:
        return False
    arm, bones = found
    root = bones[0]
    k = _maya_unit()
    root_w = arm.matrix_world @ root.head
    target = handle.get(POLE_OBJECT)
    if isinstance(target, bpy.types.Object):
        pv_m = to_maya(target.matrix_world.translation - root_w) / k
        for i, name in enumerate(PV):
            if abs(float(handle.get(name, 0.0)) - pv_m[i]) > 1e-7:
                handle[name] = float(pv_m[i])
    pv = pole_vector(handle)
    goal = handle.matrix_world.translation
    u = goal - root_w
    tw = math.radians(float(handle.get(TWIST, 0.0)))
    if u.length > 1e-9 and _across(arm, bones, u.length):
        tw += math.pi
    off = Quaternion(u.normalized(), tw) @ pv if (abs(tw) > 1e-12 and u.length > 1e-9) else pv
    want = root_w + off
    moved = False
    if (helper.matrix_world.translation - want).length > 1e-7 * max(k, 1e-6):
        helper.matrix_world = Matrix.Translation(want)
        moved = True
    moved = release_multi(handle) or moved
    if kit_solves(arm, bones):
        from .skin import ik_constraints_on
        for _arm, _pb, con in ik_constraints_on(handle):
            moved = solve_chain(handle, arm, bones, con) or moved
            break
    return moved


def solve_plane_normal(handle, root_w, goal):
    """World normal of the RP solve plane for ``goal``: u × (pv turned by twist about u), u = goal − start joint."""
    u = goal - root_w
    pv = pole_vector(handle)
    tw = math.radians(float(handle.get(TWIST, 0.0)))
    if abs(tw) > 1e-12 and u.length > 1e-9:
        pv = Quaternion(u.normalized(), tw) @ pv
    return u.cross(pv)


def follow_turn(handle, root_w, normal_local, start_rot, goal):
    """Maya, Enable IK Handle Snap at Ik Blend 1: a turned joint of an RP chain turns the pole vector about the new
    start -> goal line only, so that the solve plane goes the way the start joint turned: ``normal_local`` = the solve
    plane's normal in the start joint's frame (taken from the solved pose), ``start_rot`` = the turned start joint's
    world rotation (3x3), ``goal`` = where the handle goes. Returns True when the pole vector changed."""
    if HELPER not in handle.keys() or isinstance(handle.get(POLE_OBJECT), bpy.types.Object):
        return False                # a Pole Vector constraint drives the pole vector
    u = goal - root_w
    if u.length < 1e-9:
        return False
    axis = u.normalized()
    want = start_rot @ normal_local
    have = solve_plane_normal(handle, root_w, goal)
    want = want - axis * want.dot(axis)
    have = have - axis * have.dot(axis)
    if want.length < 1e-9 or have.length < 1e-9:
        return False
    phi = _signed(have, want, axis)
    if abs(phi) < 1e-9:
        return False
    k = _maya_unit()
    pv = to_maya(Quaternion(axis, phi) @ pole_vector(handle)) / k
    for i, name in enumerate(PV):
        handle[name] = float(pv[i])
    return True


def rp_handles():
    # a referenced file's linked handles can't be changed (its overrides are the handles in use)
    return [ob for ob in bpy.data.objects if ob.library is None and HELPER in ob]


_busy = []
# (last object count seen, the one before, ``objects_version`` it was read at): drop orphaned 3+ bone pieces after a
# removal
_count = [-1, 0, None]
_found = [None, []]        # (``objects_version`` and object count, ``rp_handles``) of the last look


def _handles():
    """``rp_handles`` of the last look while no object came or went (``objects_version`` and the object count), so a
    click, a move or playback doesn't look through every object of the file."""
    from ..ui.outliner import objects_version
    key = (objects_version(), _count[0])
    if _found[0] != key:
        _found[0], _found[1] = key, rp_handles()
    return _found[1]


def _count_may_change(depsgraph):
    """An object may have been made or removed since the count was read: the update flags Objects (a new object, one
    made in no collection too) or Collections (a removal), or ``objects_version`` moved (load, undo, redo). Counting
    reads every object of the file."""
    from ..ui.outliner import objects_version
    return (depsgraph is None or _count[2] != objects_version() or depsgraph.id_type_updated('OBJECT')
            or depsgraph.id_type_updated('COLLECTION'))


def _update(depsgraph=None, frame=False):
    if _busy:
        return
    _busy.append(1)
    try:
        if frame or _count_may_change(depsgraph):
            from ..ui.outliner import objects_version
            _count[2] = objects_version()
            count = len(bpy.data.objects)
            if count != _count[0]:
                _count[0] = count
                if count < _count[1]:
                    update_summary.wrote()
                    drop_orphan_rotations()    # a handle deleted some other way than the kit's Delete
                _count[1] = count
        moved = False
        for handle in _handles():
            update_summary.wrote()
            moved |= bool(update_handle(handle))
        if moved:
            # the pole / bone helpers moved after this evaluation: the chains are evaluated again without update
            # handlers, so the kit's IK / FK rules read the solved pose once more afterwards
            from . import ik_fk_control
            ik_fk_control.pole_moved()
    except (ReferenceError, AttributeError, RuntimeError):
        _found[0] = None
    finally:
        _busy.clear()


@persistent
def _on_update(_scene=None, depsgraph=None):
    _update(depsgraph)


@persistent
def _on_frame(_scene=None, depsgraph=None):
    _update(depsgraph, frame=True)


def set_pole_object(handle, target):
    """Constrain > Pole Vector on a kit RP handle: Maya pv = target − start joint, kept by ``update``."""
    handle[POLE_OBJECT] = target
    update_handle(handle)


def helpers_of(objs):
    """Pole helpers of the handles in ``objs`` (they go with their handle on Delete)."""
    out = []
    for ob in objs:
        try:
            h = ob.get(HELPER)
        except ReferenceError:
            continue
        if isinstance(h, bpy.types.Object) and h not in objs:
            out.append(h)
    return out


def register_handlers():
    for hs, fn in ((bpy.app.handlers.depsgraph_update_post, _on_update), (bpy.app.handlers.frame_change_post, _on_frame)):
        if fn not in hs:
            hs.append(fn)


def unregister_handlers():
    for hs, fn in ((bpy.app.handlers.depsgraph_update_post, _on_update), (bpy.app.handlers.frame_change_post, _on_frame)):
        if fn in hs:
            hs.remove(fn)
    _found[0], _found[1] = None, []
    _count[2] = None


# --- four joints or more: the kit solves the chain (Maya's rule, ik_rp_chain) ------------------------------------
# Each chain bone gets a Copy Rotation (world) from a hidden empty that holds its solved world rotation; the empties
# are in no collection (fake user) and point at their handle (``SOLVE_OF``). The Copy Rotations' influence is the
# IK's (Ik Blend, off while a turned joint is shown), Solver Enable mutes them with the IK constraint, and the IK
# constraint's position goal is off so Blender's IK leaves the chain alone.

SOLVE = "allset_rp_solve"            # handle: 1 while the kit solves its chain of four joints or more
SOLVE_OF = "allset_rp_solve_of"      # bone empty -> its handle
SOLVE_BONE = "allset_rp_solve_bone"  # bone empty -> the bone name it turns
SOLVE_CON = "IK Solve"               # the Copy Rotation of each chain bone
_chain_cache = {}                     # chain signature -> ik_rp_chain.Chain (its gradient and straight pose)
_solved = {}                          # handle pointer -> what its last solve read


def kit_solves(arm, bones):
    """True for an RP chain the kit solves itself: four joints or more (three bones or more)."""
    return len(bones) >= 3


def _bone_helper(pb, handle):
    """The bone empty the chain bone's Copy Rotation reads (None when it has none of ``handle``'s)."""
    c = pb.constraints.get(SOLVE_CON)
    t = c.target if c is not None and c.type == 'COPY_ROTATION' else None
    return t if t is not None and t.get(SOLVE_OF) == handle else None


def _solve_driver(owner, handle):
    from . import ik_fk
    if ik_fk.HOLD not in handle.keys():
        handle[ik_fk.HOLD] = 0.0
    fc = owner.driver_add("influence")
    drv = fc.driver
    for v in list(drv.variables):
        drv.variables.remove(v)
    ik_fk.add_blend_variables(drv, handle)
    drv.type = 'SCRIPTED'
    drv.expression = ik_fk.blend_expression(handle)


def ensure_solve(handle, arm, bones, con):
    """Give the chain its bone empties and Copy Rotations, and keep their mute on Solver Enable. True when something
    changed."""
    made = False
    if con.use_location:
        con.use_location = False
        made = True
    if not handle.get(SOLVE):
        handle[SOLVE] = 1
        made = True
    for pb in bones:
        helper = _bone_helper(pb, handle)
        c = pb.constraints.get(SOLVE_CON)
        if helper is None:
            helper = bpy.data.objects.new(f"{handle.name}_{pb.name}Solve", None)
            helper.use_fake_user = True
            helper[SOLVE_OF] = handle
            helper[SOLVE_BONE] = pb.name
            helper.matrix_world = arm.matrix_world @ pb.matrix
            if c is None or c.type != 'COPY_ROTATION':
                c = pb.constraints.new('COPY_ROTATION')
                c.name = SOLVE_CON
            c.target = helper
            c.owner_space = 'WORLD'
            c.target_space = 'WORLD'
            c.mix_mode = 'REPLACE'
            _solve_driver(c, handle)
            made = True
        if c.mute != con.mute:
            c.mute = con.mute
            made = True
    if made:
        handle.update_tag()
        arm.update_tag()
    return made


def _orthonormal(m):
    """The rotation nearest to the 3x3 ``m`` (double precision; a bone's single-precision axes are a hair off square,
    which would leave the chain's full length out of reach)."""
    import numpy as np
    u, _s, vt = np.linalg.svd(np.array(m, dtype=float))
    r = u @ vt
    if np.linalg.det(r) < 0.0:
        u[:, -1] *= -1.0
        r = u @ vt
    return r


def _chain(arm, bones):
    """The chain in Maya terms (``ik_rp_chain.Chain``, Blender world numbers), its parent and start set to now."""
    import numpy as np
    from . import ik_rp_chain
    from .joint_frames import translate_frame
    from ..ui import cb_nodes
    from .rig_maya import PREFERRED_PROP
    scale = arm.matrix_world.to_scale()
    size = (abs(scale[0]) + abs(scale[1]) + abs(scale[2])) / 3.0
    frames = [_orthonormal(translate_frame(pb.bone, arm)) for pb in bones]
    orients, offsets, orders, preferred, key = [], [None], [], [], []
    for j, pb in enumerate(bones):
        f = frames[j]
        orients.append(f if j == 0 else frames[j - 1].T @ f)
        if j:
            offsets.append(frames[j - 1].T @ np.array(pb.bone.head_local - bones[j - 1].bone.head_local) * size)
        order = cb_nodes.rotate_order(pb) or "XYZ"      # a Quaternion joint: its turn read in xyz
        orders.append(order)
        pa = pb.get(PREFERRED_PROP)
        if pa is None or len(pa) != 3:
            preferred.append(np.zeros(3))
        elif pb.rotation_mode in cb_nodes.MAYA_ROTATE_ORDERS:
            from mathutils import Euler
            preferred.append(np.array(cb_nodes.joint_rotate(pb, Euler([math.radians(x) for x in pa],
                                                                        pb.rotation_mode))))
        else:
            a = cb_nodes.joint_axes(pb)
            preferred.append(ik_rp_chain.euler_of(np.array(a.transposed() @ _preferred_rot(pb).to_3x3() @ a), order))
    end = bones[-1].bone
    offsets.append(frames[-1].T @ np.array(end.tail_local - end.head_local) * size)
    for m in orients:
        key += [round(float(v), 9) for row in m for v in row]
    for v in offsets[1:]:
        key += [round(float(x), 9) for x in v]
    key += [round(float(x), 9) for p in preferred for x in p] + orders
    key = (arm.name, tuple(b.name for b in bones), tuple(key))
    chain = _chain_cache.get(key)
    if chain is None:
        if len(_chain_cache) > 64:
            _chain_cache.clear()
        chain = ik_rp_chain.Chain(np.eye(3), np.zeros(3), [np.array(m) for m in orients],
                                  [None] + [np.array(v) for v in offsets[1:]], orders, preferred)
        _chain_cache[key] = chain
    root = bones[0]
    chain.parent = np.array(parent_matrix(arm, root).to_3x3().normalized())
    chain.start = np.array(arm.matrix_world @ root.head)
    return chain, frames


def solve_chain(handle, arm, bones, con):
    """Turn the chain's bone empties to Maya's solve for the handle now. True when something changed."""
    import numpy as np
    moved = ensure_solve(handle, arm, bones, con)
    chain, frames = _chain(arm, bones)
    goal = handle.matrix_world.translation
    sign = (id(chain), tuple(round(float(x), 9) for x in (*goal, *pole_vector(handle), *chain.start,
                                                          *chain.parent.ravel(), float(handle.get(TWIST, 0.0)))))
    key = handle.as_pointer()
    if not moved and _solved.get(key) == sign:
        return False                    # nothing the solve reads changed
    _solved[key] = sign
    base = [Vector(p) for p in chain.base_points()]
    start = Matrix([list(r) for r in (chain.parent @ chain.jo[0] @ chain.base_mats[0])])
    ref = default_pole_vector(base, 1.0, start, Matrix([list(r) for r in chain.parent]))
    world_frames, _pts = chain.solve(np.array(goal), np.array(pole_vector(handle)), np.array(ref),
                                     math.radians(float(handle.get(TWIST, 0.0))))
    for pb, f_rest, f in zip(bones, frames, world_frames):
        helper = _bone_helper(pb, handle)
        if helper is None:
            continue
        rest = _orthonormal(pb.bone.matrix_local.to_3x3())
        a = rest.T @ f_rest                             # Maya axes in the bone's rest axes
        rot = Matrix([list(r) for r in (f @ a.T)])
        want = Matrix.Translation(arm.matrix_world @ pb.head) @ rot.to_4x4()
        have = helper.matrix_world
        if any(abs(have[i][j] - want[i][j]) > 1e-6 for i in range(3) for j in range(3)):
            helper.matrix_world = want
            moved = True
    return moved


def release_solve(handle):
    """Remove the kit solve pieces of ``handle`` (its chain then uses Blender's IK again)."""
    from .skin import ik_constraints_on
    for arm, pb, con in ik_constraints_on(handle):
        from .ik_fk import chain
        for b in chain(pb, con):
            c = b.constraints.get(SOLVE_CON)
            if c is not None:
                c.driver_remove("influence")
                b.constraints.remove(c)
        con.use_location = True
    for o in [o for o in bpy.data.objects if o.get(SOLVE_OF) == handle]:
        bpy.data.objects.remove(o)
    if SOLVE in handle.keys():
        del handle[SOLVE]
    _solved.pop(handle.as_pointer(), None)


def is_solve_constraint(con):
    t = getattr(con, "target", None)
    return con.type == 'COPY_ROTATION' and t is not None and SOLVE_OF in t.keys()


def solve_helpers_of(objs):
    """Bone empties of the kit-solved handles in ``objs`` (they go with their handle on Delete)."""
    ids = set(objs)
    return [o for o in bpy.data.objects if o.get(SOLVE_OF) in ids and o not in ids]


def drop_orphan_solves():
    """Remove the Copy Rotations and bone empties whose handle is gone."""
    gone = [o for o in bpy.data.objects if SOLVE_OF in o.keys() and o.get(SOLVE_OF) is None]
    if not gone:
        return
    for arm in bpy.data.objects:
        if arm.type == 'ARMATURE' and arm.pose is not None:
            for pb in arm.pose.bones:
                c = pb.constraints.get(SOLVE_CON)
                if c is not None and (c.target is None or c.target in gone):
                    c.driver_remove("influence")
                    pb.constraints.remove(c)
    for o in gone:
        bpy.data.objects.remove(o)


# --- 3+ bone chains of older scenes ---------------------------------------------------------------------------------
# Earlier kit versions solved RP chains of three or more bones themselves: a hidden helper empty and a Copy Rotation
# per bone, the IK constraint's influence driven to Ik Blend x (1 - kit). A scene saved with those pieces gets them
# removed and its plain Ik Blend driver back the first time its handle updates.

MULTI = "allset_rp_multi"              # handle (older scenes): 1 while the kit solved its 3+ bone chain
ROT_OWNER = "allset_rp_rot_of"         # bone helper empty (older scenes) -> "<handle>\t<bone>"


def is_solver_constraint(con):
    """A Copy Rotation of an older scene's 3+ bone RP solve (not a Maya node of its own: hidden from INPUTS)."""
    t = getattr(con, "target", None)
    return con.type == 'COPY_ROTATION' and t is not None and (ROT_OWNER in t.keys() or SOLVE_OF in t.keys())


def _drop_rotations(arm, helpers):
    """Remove the Copy Rotations reading ``helpers`` from ``arm``'s bones, with their influence drivers."""
    for pb in arm.pose.bones:
        for c in [c for c in pb.constraints if c.type == 'COPY_ROTATION' and c.target in helpers]:
            c.driver_remove("influence")
            pb.constraints.remove(c)


def release_multi(handle):
    """An older scene's 3+ bone RP pieces on ``handle``: drop its Copy Rotations and bone helpers and give the IK
    constraint its plain Ik Blend driver back. True when something changed."""
    if MULTI not in handle.keys():
        return False
    from .skin import ik_constraints_on
    from .ik_fk import add_blend_variables, blend_expression
    del handle[MULTI]
    helpers = [o for o in bpy.data.objects if ROT_OWNER in o.keys()
               and str(o[ROT_OWNER]).split("\t")[0] == handle.name]
    for arm, _pb, con in ik_constraints_on(handle):
        _drop_rotations(arm, set(helpers))
        fc = con.driver_add("influence")
        drv = fc.driver
        for v in list(drv.variables):
            drv.variables.remove(v)
        add_blend_variables(drv, handle)
        drv.type = 'SCRIPTED'
        drv.expression = blend_expression(handle)
    for ob in helpers:
        bpy.data.objects.remove(ob)
    handle.update_tag()
    return True


def drop_orphan_rotations():
    """Remove an older scene's Copy Rotations and bone helpers whose handle is gone (Delete of the handle), and the
    kit solve pieces of a gone handle."""
    drop_orphan_solves()
    names = {ob.name for ob in bpy.data.objects}
    gone = {o for o in bpy.data.objects if ROT_OWNER in o.keys() and str(o[ROT_OWNER]).split("\t")[0] not in names}
    if not gone:
        return
    for arm in bpy.data.objects:
        if arm.type == 'ARMATURE' and arm.pose is not None:
            _drop_rotations(arm, gone)
    for ob in gone:
        bpy.data.objects.remove(ob)
