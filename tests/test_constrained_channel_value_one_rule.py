"""The value of a Translate / Rotate / Scale channel a constraint drives is the value the constraint gives it, in
every place that shows or reads it: the Channel Box row, the Channel Box field, the Attribute Editor field
and the script commands getAttr (one channel and the group of three). One owner: ui/cb_values.channel_value.

Scenes: Constrain > Parent with the target moved afterwards; a point constraint in a metre scene, in a centimetre
scene, under a parent and on a quaternion node; an orient constraint; a second, unconstrained node picked together with the constrained one. Expected values are plain numbers
in the scene's units.

Joints: a child joint (Translate 0 3 0, Joint Orient 0 0 10, Rotate 5 6 7, under a joint at the origin) and a root
joint with the same Joint Orient and Rotate, in Pose mode and in Object Mode; the target stands at 4 1 0 in the child
joint's parent axes, turned 30 about the up axis. Point: Translate 4 1 0; orient: Rotate 0 30 -10 (the target's turn
without the Joint Orient); parent: both; parent with Maintain offset: the joint's own values.

The lines of the joint tests (joint, what drives it, the place that reads) are each listed once: in ``BY_THE_RULE`` or,
with a word on what the place reads, in ``KIT_RULE``. A line of those tests that is not listed fails.
"""
from importlib import import_module

import math

import bpy
from mathutils import Vector

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
cb_entry = import_module(kit.MODULE + ".ui.cb_entry")
dag = import_module(kit.MODULE + ".operators.dag")
multi = import_module(kit.MODULE + ".operators.constrain_multi")
joints = import_module(kit.MODULE + ".operators.joints")
ow = import_module(kit.MODULE + ".operators.option_windows")
ik_handle = import_module(kit.MODULE + ".operators.ik_handle")
cmds_joints = import_module(kit.MODULE + ".command_line.cmds_joints")
cb_nodes = import_module(kit.MODULE + ".ui.cb_nodes")

TOL = 1e-4
KEYS = ("tx", "ty", "tz", "rx", "ry", "rz", "sx", "sy", "sz")
LONG = {"tx": "translateX", "ty": "translateY", "tz": "translateZ", "rx": "rotateX", "ry": "rotateY", "rz": "rotateZ",
        "sx": "scaleX", "sy": "scaleY", "sz": "scaleZ"}
GROUP = {"t": "translate", "r": "rotate", "s": "scale"}


def _clean():
    if bpy.context.object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for arm in list(bpy.data.armatures):
        bpy.data.armatures.remove(arm)
    coll = bpy.data.collections.get(multi.HELPERS)
    if coll is not None:
        for ob in list(coll.objects):
            bpy.data.objects.remove(ob)
    us = bpy.context.scene.unit_settings
    us.system, us.length_unit, us.scale_length = 'METRIC', 'METERS', 1.0
    bpy.context.scene.frame_set(1)
    cb.set_selected_channels([])


def _node(name, loc=(0.0, 0.0, 0.0)):
    ob = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    bpy.context.view_layer.update()
    return ob


def _pick(*obs):
    dag.set_picked(bpy.context, list(obs))
    bpy.context.view_layer.objects.active = obs[-1]
    bpy.context.view_layer.update()


# --- the places that show or read a channel: each returns {key: number in the scene's units / degrees} ----------------

def _number(text):
    return float(text)


def _channel_box_row(ob):
    """The text the Channel Box draws on the row of a constrained channel."""
    scene = bpy.context.scene
    return {k: _number(cb_entry.format_value(cb.channel_value(ob, k), cb.entry_kind(ob, k), scene)) for k in KEYS}


def _channel_box_field(ob):
    """The Channel Box's value field of the lead node (also the Attribute Editor's field of a single node)."""
    assert cb.lead(bpy.context) == ob, cb.lead(bpy.context)
    store = bpy.context.scene.allset_cb
    return {k: _number(getattr(store, k + "_text")) for k in KEYS}


def _attribute_editor(ob):
    return {k: _number(getattr(ob, f"allset_ae_{k}_text")) for k in KEYS}


def _get_attr(ob):
    return {k: float(cmds.getAttr(f"{ob.name}.{LONG[k]}")) for k in KEYS}


def _get_attr_short(ob):
    return {k: float(cmds.getAttr(f"{ob.name}.{k}")) for k in KEYS}


def _get_attr_group(ob):
    out = {}
    for g, name in GROUP.items():
        for a, v in zip("xyz", cmds.getAttr(f"{ob.name}.{name}")[0]):
            out[g + a] = float(v)
    return out


READS = {"Channel Box row": _channel_box_row, "Channel Box field": _channel_box_field,
         "Attribute Editor": _attribute_editor, "getAttr": _get_attr, "getAttr (short name)": _get_attr_short,
         "getAttr (group)": _get_attr_group}


# --- the list of every line of the joint tests ------------------------------------------------------------------------
# A line is "joint / what drives it / place". "Object Mode" stands for every place read again in Object Mode.
ROW_AND_COMMAND = ("Channel Box row", "getAttr", "getAttr (short name)", "getAttr (group)")
THE_FIELDS = ("Channel Box field", "Attribute Editor", "Object Mode")
PLACES = ROW_AND_COMMAND + THE_FIELDS


def _lines(table):
    return {f"{row} / {place}" for row, places in table.items() for place in places}


# Lines the rule above covers as it stands: joint / what drives it -> the places.
BY_THE_RULE = _lines({
    "child joint / no constraint": ROW_AND_COMMAND,
    "child joint / Point": ROW_AND_COMMAND,
    "child joint / Orient": ROW_AND_COMMAND,
    "child joint / Parent": ROW_AND_COMMAND,
    "child joint / Parent, offset": ROW_AND_COMMAND,
    "child joint / Point, the target moved": ROW_AND_COMMAND,
    "three joints / IK handle": ROW_AND_COMMAND + ("Attribute Editor",),
    "four joints / IK handle": ROW_AND_COMMAND,
    "five joints / IK handle": ROW_AND_COMMAND,
})

_FIELD = "the fields and Object Mode read the number the Channel Box row reads, from the same owner"
_ROOT = "a root joint reads what its constraint gives it, as a child joint does (its Translate in the kit's axes)"
# Lines with a word on what the kit does: "joint / what drives it / place, place" -> what it does.
KIT_RULE = {
    "child joint / no constraint / Channel Box field, Attribute Editor, Object Mode": _FIELD,
    "child joint / Point / Channel Box field, Attribute Editor, Object Mode": _FIELD,
    "child joint / Orient / Channel Box field, Attribute Editor, Object Mode": _FIELD,
    "child joint / Parent / Channel Box field, Attribute Editor, Object Mode": _FIELD,
    "child joint / Parent, offset / Channel Box field, Attribute Editor, Object Mode": _FIELD,
    "child joint / Point, the target moved / Channel Box field, Attribute Editor, Object Mode": _FIELD,
    "root joint / no constraint / Channel Box row, getAttr, getAttr (short name), getAttr (group), "
    "Channel Box field, Attribute Editor, Object Mode":
        "a root joint reads its own values (its Translate in the kit's axes)",
    "root joint / Point / Channel Box row, getAttr, getAttr (short name), getAttr (group), Channel Box field, "
    "Attribute Editor, Object Mode": _ROOT,
    "root joint / Orient / Channel Box row, getAttr, getAttr (short name), getAttr (group), Channel Box field, "
    "Attribute Editor, Object Mode": _ROOT,
    "root joint / Parent / Channel Box row, getAttr, getAttr (short name), getAttr (group), Channel Box field, "
    "Attribute Editor, Object Mode": _ROOT,
    "root joint / Parent, offset / Channel Box row, getAttr, getAttr (short name), getAttr (group), "
    "Channel Box field, Attribute Editor, Object Mode": _ROOT,
    "three joints / IK handle / Channel Box field, Object Mode": _FIELD,
    "four joints / IK handle / Channel Box field, Attribute Editor, Object Mode": _FIELD,
    "five joints / IK handle / Channel Box field, Attribute Editor, Object Mode": _FIELD,
    "four joints / IK handle, Ik Blend 0 / Channel Box row, getAttr, getAttr (short name), getAttr (group), "
    "Channel Box field, Attribute Editor, Object Mode":
        "with Ik Blend 0 and no value given the joints still read the solved rotation",
    "five joints / IK handle, Ik Blend 0 / Channel Box row, getAttr, getAttr (short name), getAttr (group), "
    "Channel Box field, Attribute Editor, Object Mode":
        "with Ik Blend 0 and no value given the joints still read the solved rotation",
}


def _kit_rule_lines():
    out = {}
    for key, why in KIT_RULE.items():
        row, places = key.rsplit(" / ", 1)
        for place in places.split(", "):
            out[f"{row} / {place}"] = why
    return out


_RAN = set()


def _lines_of(joint, driven):
    """A joint test reads every place: each of its lines has to be listed."""
    for place in PLACES:
        name = f"{joint} / {driven} / {place}"
        assert name in BY_THE_RULE or name in _kit_rule_lines(), ("a line that is not listed", name)
        _RAN.add(name)


def _same(ob, want, tol=TOL):
    """Every place reads ``want`` ({key: number}; the keys left out are not looked at)."""
    bpy.context.view_layer.update()
    for name, read in READS.items():
        got = read(ob)
        bad = {k: (round(got[k], 5), v) for k, v in want.items() if abs(got[k] - v) > tol}
        assert not bad, (name, bad)


# --- scenes ---------------------------------------------------------------------------------------------------------

def test_parent_constraint_follows_the_moved_target():
    """Constrain > Parent (the menu item: the object keeps its place), then the target moves 2 along X: Translate X
    reads 2 everywhere, the object's stored value under the constraint is not what is shown."""
    _clean()
    sphere, cube = _node("pSphere1"), _node("pCube1")
    _pick(sphere, cube)
    assert bpy.ops.allset.menu_item(item="Constrain/Parent") == {'FINISHED'}
    _pick(cube)
    _same(cube, {"tx": 0.0, "ty": 0.0, "tz": 0.0, "rx": 0.0, "ry": 0.0, "rz": 0.0})
    cmds.setAttr("pSphere1.translateX", 2.0)
    _same(cube, {"tx": 2.0, "ty": 0.0, "tz": 0.0, "rx": 0.0, "ry": 0.0, "rz": 0.0, "sx": 1.0, "sy": 1.0, "sz": 1.0})
    cmds.setAttr("pSphere1.rotateZ", 90.0)       # Maya Y up: the target turns about its Z; the cube stays on it
    _same(cube, {"tx": 2.0, "ty": 0.0, "tz": 0.0, "rz": 90.0})


def test_parent_constraint_with_an_offset():
    """The cube starts 3 to the +X side of the sphere and keeps that offset: after the sphere turns 90 about Maya Z
    and moves to X 2 the cube reads Translate 2 3 0, Rotate 0 0 90."""
    _clean()
    sphere, cube = _node("pSphere1"), _node("pCube1")
    cmds.setAttr("pCube1.translateX", 3.0)
    _pick(sphere, cube)
    assert bpy.ops.allset.menu_item(item="Constrain/Parent") == {'FINISHED'}
    _pick(cube)
    _same(cube, {"tx": 3.0, "ty": 0.0, "tz": 0.0})
    cmds.setAttr("pSphere1.translateX", 2.0)
    cmds.setAttr("pSphere1.rotateZ", 90.0)
    _same(cube, {"tx": 2.0, "ty": 3.0, "tz": 0.0, "rx": 0.0, "ry": 0.0, "rz": 90.0})


def _point(target_at=(4.0, 5.0, 6.0)):
    target, cube = _node("pCube2"), _node("pCube1")
    cmds.setAttr("pCube2.translate", *target_at)
    cmds.setAttr("pCube1.translate", 1.0, 2.0, 3.0)
    cmds.pointConstraint("pCube2", "pCube1")
    _pick(cube)
    return target, cube


def test_point_constraint_reads_the_target_position():
    _clean()
    _target, cube = _point()
    _same(cube, {"tx": 4.0, "ty": 5.0, "tz": 6.0, "rx": 0.0, "sx": 1.0})
    cmds.setAttr("pCube2.translateY", 7.5)
    _same(cube, {"tx": 4.0, "ty": 7.5, "tz": 6.0})


def test_point_constraint_in_a_centimetre_scene():
    """A scene whose unit is the centimetre, and a metre scene shown in centimetres: Translate reads 4 5 6 in both."""
    for scale, world_want in ((0.01, [4.0, 5.0, 6.0]), (1.0, [0.04, 0.05, 0.06])):
        _clean()
        us = bpy.context.scene.unit_settings
        us.length_unit, us.scale_length = 'CENTIMETERS', scale
        _target, cube = _point()
        _same(cube, {"tx": 4.0, "ty": 5.0, "tz": 6.0})
        world = sorted(round(abs(v), 6) for v in cube.matrix_world.translation)
        assert world == world_want, (scale, world)       # where the object is, in Blender units


def test_point_constraint_under_a_parent():
    """The constrained cube sits under a group at Translate X 10: its world place is the target's (4 5 6), so its own
    Translate reads -6 5 6."""
    _clean()
    group = _node("group1")
    cmds.setAttr("group1.translateX", 10.0)
    _target, cube = _point()
    cmds.delete(cmds.listRelatives("pCube1", type="pointConstraint") or [])
    cmds.parent("pCube1", "group1")
    cmds.pointConstraint("pCube2", "pCube1")
    _pick(cube)
    assert group is not None
    _same(cube, {"tx": -6.0, "ty": 5.0, "tz": 6.0})


def test_point_constraint_on_a_quaternion_node():
    _clean()
    _target, cube = _point()
    cube.rotation_mode = 'QUATERNION'
    _same(cube, {"tx": 4.0, "ty": 5.0, "tz": 6.0, "rx": 0.0, "ry": 0.0, "rz": 0.0})


def test_orient_constraint_reads_the_target_rotation():
    _clean()
    target, cube = _node("pCube2"), _node("pCube1")
    cmds.setAttr("pCube2.rotate", 10.0, 20.0, 30.0)
    cmds.setAttr("pCube1.translate", 1.0, 2.0, 3.0)
    cmds.orientConstraint("pCube2", "pCube1")
    _pick(cube)
    assert target is not None
    _same(cube, {"tx": 1.0, "ty": 2.0, "tz": 3.0, "rx": 10.0, "ry": 20.0, "rz": 30.0}, tol=1e-3)


def test_an_unconstrained_node_reads_its_own_values():
    """Picked together with a constrained node: the plain node's channels are its own values in every place."""
    _clean()
    _target, cube = _point()
    other = _node("pCube3")
    cmds.setAttr("pCube3.translate", 7.0, 8.0, 9.0)
    _pick(cube, other)
    _same(other, {"tx": 7.0, "ty": 8.0, "tz": 9.0})
    _pick(other, cube)
    _same(cube, {"tx": 4.0, "ty": 5.0, "tz": 6.0})


# --- joints ---------------------------------------------------------------------------------------------------------

def _skeleton(child):
    """The driven joint: joint2 under joint1 (at the origin, the world's axes) when ``child``, else the root joint1.
    It stands 3 above the origin, its X axis 10 degrees off the world's (Joint Orient 0 0 10), Rotate 5 6 7."""
    _clean()
    c, s = math.cos(math.radians(10.0)), math.sin(math.radians(10.0))
    arm = joints.new_skeleton(bpy.context)
    if child:
        joints.add_joint(arm, Vector((0.0, 0.0, 0.0)), None, length=0.5)
    driven = joints.add_joint(arm, Vector((0.0, 0.0, 3.0)), None, length=0.5)
    joints.add_joint(arm, Vector((3.0 * c, 0.0, 3.0 + 3.0 * s)), driven, length=0.5)
    names = [eb.name for eb in arm.data.edit_bones]
    joints.orient_new(arm, names)
    joints.finish(bpy.context, arm, names)
    if child:
        assert driven == "joint2", driven
        _pose_pick(arm, "joint2", "joint1")
        assert bpy.ops.allset.parent_joint() == {'FINISHED'}
        assert arm.data.bones["joint2"].parent.name == "joint1"
    else:
        assert driven == "joint1", driven
    cmds.setAttr(driven + ".rotate", 5.0, 6.0, 7.0)
    bpy.context.view_layer.update()
    jo = [round(v, 4) + 0.0 for v in cmds.getAttr(driven + ".jointOrient")[0]]
    assert jo == [0.0, 0.0, 10.0], jo
    return arm, arm.pose.bones[driven]


def _pose_pick(arm, *names):
    """The joints ``names`` picked in Pose mode, the last one the lead."""
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in bpy.context.view_layer.objects:
        ob.select_set(ob is arm or (ob.name == "locator1" and "locator1" in names))
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='POSE')
    for pb in arm.pose.bones:
        cb.set_bone_selected(pb, pb.name in names)
    arm.data.bones.active = arm.data.bones[[n for n in names if n != "locator1"][-1]]
    bpy.context.view_layer.update()


def _constrain(arm, pb, kind):
    """locator1 at 4 1 0 in the parent joint's axes (up is the kit's Z), turned 30 about the up axis, drives ``pb``
    through the Constrain menu (Parent: its option box, Maintain offset off or on)."""
    locator = _node("locator1")
    cmds.setAttr("locator1.translate", 4.0, 0.0, 1.0)
    cmds.setAttr("locator1.rotate", 0.0, 0.0, 30.0)
    assert locator is not None
    _pose_pick(arm, "locator1", pb.name)
    if kind in ("Point", "Orient"):
        assert bpy.ops.allset.menu_item(item="Constrain/" + kind) == {'FINISHED'}
    else:
        res = ow.run(ow.find_path("Constrain/Parent"), bpy.context, {"maintain_offset": kind == "Parent, offset"})
        assert res == {'FINISHED'}, res
    _pose_pick(arm, pb.name)


def _own(child):
    """The joint's own Translate (a root joint's is its place in the kit's axes, Z up) and Rotate."""
    t = (0.0, 3.0, 0.0) if child else (0.0, 0.0, 3.0)
    return dict(zip(KEYS, t + (5.0, 6.0, 7.0, 1.0, 1.0, 1.0)))


def _driven(child, kind):
    want = _own(child)
    if kind in ("Point", "Parent"):
        want.update(zip(("tx", "ty", "tz"), (4.0, 1.0, 0.0) if child else (4.0, 0.0, 1.0)))
    if kind in ("Orient", "Parent"):
        want.update(rx=0.0, ry=30.0, rz=-10.0)
    return want


def _joint_same(arm, pb, want, tol=1e-3):
    """Every place reads ``want`` for the joint, in Pose mode and in Object Mode (where the Channel Box field shows
    the skeleton, not the joint)."""
    _pose_pick(arm, pb.name)
    _same(pb, want, tol)
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.view_layer.update()
    for name, read in READS.items():
        if name == "Channel Box field":
            continue
        got = read(pb)
        bad = {k: (round(got[k], 5), v) for k, v in want.items() if abs(got[k] - v) > tol}
        assert not bad, ("Object Mode", name, bad)


def test_a_joint_reads_its_own_values_without_a_constraint():
    for child in (True, False):
        _lines_of("child joint" if child else "root joint", "no constraint")
        arm, pb = _skeleton(child)
        _joint_same(arm, pb, _own(child))


def test_constrained_joint_reads_the_constrained_value():
    """A point constraint gives the joint's Translate, an orient constraint its Rotate (the target's turn without the
    Joint Orient), a parent constraint both; with Maintain offset the joint stays, so its own values read."""
    for child in (True, False):
        for kind in ("Point", "Orient", "Parent", "Parent, offset"):
            _lines_of("child joint" if child else "root joint", kind)
            arm, pb = _skeleton(child)
            _constrain(arm, pb, kind)
            try:
                _joint_same(arm, pb, _driven(child, kind))
            except AssertionError as error:
                raise AssertionError(("child joint" if child else "root joint", kind, *error.args)) from None


def test_constrained_joint_follows_the_moved_target():
    """The target moves 2 further along X: the point-constrained child joint's Translate X reads 6."""
    _lines_of("child joint", "Point, the target moved")
    arm, pb = _skeleton(True)
    _constrain(arm, pb, "Point")
    cmds.setAttr("locator1.translateX", 6.0)
    _joint_same(arm, pb, dict(_driven(True, "Point"), tx=6.0))


def test_an_ik_joint_reads_the_solved_rotation_everywhere():
    """Joints at 0 0 0, 3 0 1 and 6 0 0 (Joint Orient 0 0 0), an IK handle from joint1 to joint3 moved to 4 2 0:
    the solved Rotate (0 -26.5651 26.5651 on joint1, 0 53.1301 0 on joint2) reads the same in the Channel Box row,
    its field, the Attribute Editor field and getAttr; the joint's own values and the pose the handle gives are the
    same numbers."""
    _lines_of("three joints", "IK handle")
    _clean()
    cmds.select(cl=True)
    for p in ((0, 0, 0), (3, 0, 1), (6, 0, 0)):
        cmds.joint(p=p)
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    bpy.ops.object.mode_set(mode='OBJECT')
    handle = ik_handle.create_ik(bpy.context, arm, ("joint1", 'HEAD'), ("joint3", 'HEAD'))
    handle.location = (4.0, 2.0, 0.0)
    bpy.context.view_layer.update()
    for name, rotate in (("joint1", (0.0, -26.5651, 26.5651)), ("joint2", (0.0, 53.1301, 0.0)),
                         ("joint3", (0.0, 0.0, 0.0))):
        pb = arm.pose.bones[name]
        want = dict(zip(("rx", "ry", "rz"), rotate))
        try:
            _joint_same(arm, pb, want)
        except AssertionError as error:
            raise AssertionError((name, *error.args)) from None
        posed = cmds_joints.posed_pose(pb)       # getAttr's reading of a joint that IK or a constraint turns
        euler = cb_nodes.joint_rotate(pb, posed[0] if posed is not None else None)
        own = [math.degrees(cb.get_value(pb, k)) for k in ("rx", "ry", "rz")]
        assert all(abs(math.degrees(e) - o) < 1e-3 for e, o in zip(euler, own)), (name, list(euler), own)


def _ik_chain(points):
    """Joints at ``points`` (Joint Orient 0 0 0) with an IK handle from the first to the last, moved to 4 2 0."""
    _clean()
    cmds.select(cl=True)
    for p in points:
        cmds.joint(p=p)
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    bpy.ops.object.mode_set(mode='OBJECT')
    handle = ik_handle.create_ik(bpy.context, arm, ("joint1", 'HEAD'), (f"joint{len(points)}", 'HEAD'))
    handle.location = (4.0, 2.0, 0.0)
    bpy.context.view_layer.update()
    return arm, handle


def test_a_longer_ik_chain_reads_the_solved_rotation_everywhere():
    """Four and five joints under one IK handle moved to 4 2 0: every joint's Rotate reads the solved rotation in
    the Channel Box row, its field, the Attribute Editor field and getAttr (four joints: -4.2664 -2.3834 26.7428,
    0 51.3474 0, 0 -51.3474 0 and 0 0 0; five: 0 -57.3748 26.5651, 0 57.3748 0, 0 0 0, 0 57.3748 0 and 0 0 0). With
    Ik Blend 0 the places still read those numbers."""
    chains = {
        "four joints": (((0, 0, 0), (2, 0, 1), (4, 0, 0), (6, 0, 1)),
                        ((-4.2664, -2.3834, 26.7428), (0.0, 51.3474, 0.0), (0.0, -51.3474, 0.0), (0.0, 0.0, 0.0))),
        "five joints": (((0, 0, 0), (2, 0, 1), (4, 0, 0), (6, 0, 1), (8, 0, 0)),
                        ((0.0, -57.3748, 26.5651), (0.0, 57.3748, 0.0), (0.0, 0.0, 0.0), (0.0, 57.3748, 0.0),
                         (0.0, 0.0, 0.0))),
    }
    for label, (points, rotates) in chains.items():
        _lines_of(label, "IK handle")
        _lines_of(label, "IK handle, Ik Blend 0")
        arm, handle = _ik_chain(points)
        for pb, rotate in zip(arm.pose.bones, rotates):
            want = dict(zip(("rx", "ry", "rz"), rotate))
            try:
                _joint_same(arm, pb, want)
            except AssertionError as error:
                raise AssertionError((len(points), pb.name, *error.args)) from None
        cmds.setAttr(handle.name + ".ikBlend", 0.0)
        bpy.context.view_layer.update()
        for pb, rotate in zip(arm.pose.bones, rotates):
            want = dict(zip(("rx", "ry", "rz"), rotate))
            try:
                _joint_same(arm, pb, want)
            except AssertionError as error:
                raise AssertionError((len(points), pb.name, "Ik Blend 0", *error.args)) from None


def test_one_owner_reads_a_constrained_channel():
    """The Channel Box row, its field, the Attribute Editor field and getAttr all go through
    cb_values.channel_value: no other place works out a constrained channel's value."""
    import pathlib
    src = pathlib.Path(import_module(kit.MODULE).__file__).parent
    hits = [p.relative_to(src).as_posix() for p in src.rglob("*.py")
            if "evaluated_local(" in p.read_text(encoding="utf-8")]
    assert hits == ["ui/cb_values.py"], hits


# --- the lists -------------------------------------------------------------------------------------------------------

def test_every_listed_line_is_run_and_every_line_run_is_listed():
    """Runs last: the two lists do not overlap, every line of KIT_RULE says what the kit does, and no
    list names a line the joint tests above did not run."""
    rule = _kit_rule_lines()
    assert not BY_THE_RULE & set(rule), sorted(BY_THE_RULE & set(rule))
    assert all(KIT_RULE.values())
    listed = BY_THE_RULE | set(rule)
    assert _RAN == listed, (sorted(listed - _RAN), sorted(_RAN - listed))
