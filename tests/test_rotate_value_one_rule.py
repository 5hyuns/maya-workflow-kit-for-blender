"""A rotation value through every entry that takes one: the Status Line input (Relative and Absolute), the script
commands ``rotate`` and ``xform -ro`` (on a named node and on the picked ones), with the Channel Box, the Attribute
Editor field and setAttr as the plain value entries.

- A relative rotation turns the node; it does not add to each Rotate channel. With no space flag (``rotate -r``,
  ``xform -r -ro``, the Status Line's Relative field) the turn is about the axes of the node above, so a parent's
  rotation and a joint's Joint Orient change nothing: Rotate 10 20 40 turned by 0 30 0 reads 35.2065 41.0047 53.1679.
  ``-os`` turns it about its own axes: 14.5117 49.3679 47.662. ``xform -r -ws -ro`` turns it about the world's axes:
  under a node turned 90 about Z it reads 32.5214 -0.3331 43.9572.
- ``xform -ws -ro`` gives the node that world rotation: under a node turned 90 about Z, 10 20 30 reads 10 20 -60
  whatever the Rotate was before; a joint's own Joint Orient comes off as well.
- An absolute value with no ``-ws`` goes into the channels as it is.
- A locked channel keeps its value and the other two take theirs, with no error.
- The new values are the ones nearest the values before, so a value past 180 goes on (10 20 200 turned by 0 0 30
  reads 10 20 230). Where two axes line up the values are read anew: 0 90 0 turned by 0 0 45 reads -45 90 0.
- Each of several picked nodes turns about its own pivot and keeps its place.

Scenes: a cube, a cube under a turned group, a hidden picked cube, several picked cubes, a locked Rotate Y, Rotate
Order zxy, a Quaternion cube (it turns the same way, in the Rotate X / Y / Z it shows), a child joint held at its
parent's end, a root joint, a child joint under a turned joint, joints with a Joint Orient, the six Rotate Orders,
scaled parents. A scene's length unit plays no part in a rotation. Called from a script the entries push no undo
step of their own; a command typed in the command line is one undo step named by its text.

Every line (scene, entry) the tests run is listed once: in ``BY_THE_RULE`` (the rule above, nothing to add), in
``KIT_RULE`` (the rule above, with a word on what the entry does there) or in ``OPEN_LINES`` (a known limit, described
in ``OPEN`` and held as the kit has it). A line that is not listed fails."""
from importlib import import_module
import json
import math

import bpy
from mathutils import Euler, Matrix

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
il = import_module(kit.MODULE + ".ui.input_line")
dag = import_module(kit.MODULE + ".operators.dag")

undo_text = import_module(kit.MODULE + ".command_line.undo_text")

TOL = 2e-3          # degrees

# Known limits, held as the kit has them: a test below runs each one.
OPEN = {
    "xform -ws -ro under a parent mirrored in X and not turned":
        "the cube gets the world rotation asked for; of the two ways to write it the kit writes the one with the "
        "smaller numbers (10 20 30 reads 10 200 -30), as it does under every other mirrored parent.",
    "a half turn written under a parent mirrored in Y and not turned":
        "the world rotation 0 0 0 reads Rotate X 180 there: the kit writes a half turn it works out as 180.",
    "Status Line fields filled and one Enter":
        "each field is applied when it is confirmed (Enter, Tab or leaving the field), so three values are three "
        "turns one after the other; the Status Line input turns once when it gets the three values together.",
}


# --- the list of every line -----------------------------------------------------------------------------------------
# A line is "scene / entry". The scene is the name of its function below, or the kind a scene maker gives ("cube at a
# start value"), or a row named in its test. The entry is the entry's label without "(picked)" / "(named)"; the Status
# Line's field counts with the Status Line input, and xform -a -ws -ro with xform -ws -ro.
REL = ("Status Line Relative", "rotate -r", "xform -r -ro")
OWN = ("rotate -r -os", "xform -r -os -ro")
PLAIN = ("Channel Box", "Attribute Editor", "setAttr", "Status Line Absolute", "rotate -a", "xform -ro",
         "xform -a -os -ro")

# Lines the rule of the text above covers as it stands: scene -> its entries.
BY_THE_RULE = {f"{row} / {entry}" for row, entries in {
    "cube": REL + OWN + ("xform -r -ws -ro", "xform -ws -ro", "Status Line Absolute", "rotate -a", "xform -ro"),
    "cube_under_turned_group": REL + OWN + ("xform -r -ws -ro", "xform -ro", "Status Line Absolute"),
    "several_cubes": REL + ("rotate -r -os",),
    "three cubes with their own Rotate values": REL + ("rotate -r -os",),
    "child_joint": REL + OWN + ("xform -r -ws -ro", "rotate -a", "xform -ro"),
    "root_joint": ("Status Line Relative", "rotate -r", "rotate -r -os", "xform -ws -ro"),
    "child_joint_under_turned_joint": REL + OWN + ("xform -r -ws -ro", "xform -ws -ro", "Status Line Absolute"),
    "joint_with_joint_orient": ("Status Line Relative", "rotate -r", "rotate -r -os", "xform -ws -ro",
                                "Status Line Absolute"),
    "locked_rotate_y": ("rotate -r", "rotate -r -os"),
    "rotate_order_zxy": ("Status Line Relative", "rotate -r", "rotate -r -os"),
    "cube at a start value": ("rotate -r", "rotate -r -os", "xform -ws -ro"),
    "cube, other turns": ("rotate -r", "rotate -r -os"),
    "child_joint, other turns": ("rotate -r", "rotate -r -os"),
    "joint at a start value": ("rotate -r", "xform -ws -ro"),
    "joint at a start value under a turned joint": ("xform -ws -ro",),
    "cube under a group": ("xform -ws -ro", "xform -ro"),
    "_joint2_from_5_6_7": ("xform -ws -ro",),
    "_joint2_under_oriented_joint1": ("xform -ws -ro",),
    "joint2 with a Joint Orient": ("xform -ws -ro",),
    "cube under scaled groups": ("rotate -r", "xform -r -ro", "xform -r -ws -ro", "xform -ws -ro"),
    "cube put under a scaled group": ("rotate -r", "xform -ws -ro"),
    "turns one after the other": ("rotate -r",),
    "three Status Line values together": ("Status Line Relative",),
    "Status Line fields confirmed one by one": ("Status Line Relative",),
    "Relative Scale Y 2": ("Status Line Relative",),
}.items() for entry in entries}

_HIDDEN = "a cube that is hidden while picked turns like the shown one"
_QUATERNION = "a Quaternion cube turns the same way, in the Rotate X / Y / Z it shows"
_AS_TYPED = "an absolute value with no -ws goes into the channels as typed"
_AS_ROTATE = "the entry turns the node as rotate -r does"
_AS_OWN = "the entry turns the node as rotate -r -os does"
_WORLD_AS_ROTATE = "the turn about the world's axes"
_ORIENTATION = "the node's world orientation is the one asked for, worked out by the test"
# Lines with a word on what the kit does: "scene / entry, entry" -> what it does.
KIT_RULE = {
    "hidden_picked_cube / Status Line Relative, rotate -r, xform -r -ro, rotate -r -os, xform -r -os -ro, "
    "xform -r -ws -ro, xform -ws -ro": _HIDDEN,
    "quaternion_cube / Status Line Relative, rotate -r, xform -r -ro, rotate -r -os, xform -r -os -ro, "
    "xform -r -ws -ro, Channel Box, Attribute Editor, setAttr, Status Line Absolute, rotate -a, xform -ro, "
    "xform -a -os -ro": _QUATERNION,
    "several_cubes / xform -r -os -ro": _AS_OWN,
    "three cubes with their own Rotate values / xform -r -os -ro": _AS_OWN,
    "root_joint / xform -r -ro": _AS_ROTATE,
    "root_joint / xform -r -os -ro": _AS_OWN,
    "root_joint / xform -r -ws -ro": _WORLD_AS_ROTATE,
    "joint_with_joint_orient / xform -r -ro": _AS_ROTATE,
    "joint_with_joint_orient / xform -r -os -ro": _AS_OWN,
    "joint_with_joint_orient / xform -r -ws -ro": _WORLD_AS_ROTATE,
    "locked_rotate_y / Status Line Relative, xform -r -ro":
        "the locked channel keeps its value and the other two turn, as from rotate -r",
    "locked_rotate_y / xform -r -os -ro":
        "the locked channel keeps its value and the other two turn, as from rotate -r -os",
    "rotate_order_zxy / xform -r -ro": _AS_ROTATE,
    "rotate_order_zxy / xform -r -os -ro": _AS_OWN,
    "cube / Channel Box, Attribute Editor, setAttr, xform -a -os -ro": _AS_TYPED,
    "cube_under_turned_group / Channel Box, Attribute Editor, setAttr, rotate -a, xform -a -os -ro": _AS_TYPED,
    "rotate_order_zxy / Channel Box, Attribute Editor, setAttr, Status Line Absolute, rotate -a, xform -ro, "
    "xform -a -os -ro": _AS_TYPED,
    "child_joint / Channel Box, Attribute Editor, setAttr, Status Line Absolute, xform -a -os -ro": _AS_TYPED,
    "child_joint_under_turned_joint / Channel Box, Attribute Editor, setAttr, rotate -a, xform -ro, "
    "xform -a -os -ro": _AS_TYPED,
    "joint_with_joint_orient / Channel Box, Attribute Editor, setAttr, rotate -a, xform -ro, xform -a -os -ro":
        _AS_TYPED,
    "child_joint / xform -ws -ro":
        "a joint with nothing turned above it and no Joint Orient takes the world rotation as typed",
    "cube at a start value / Status Line Relative, xform -r -ro": _AS_ROTATE,
    "cube, other turns / Status Line Relative, xform -r -ro": _AS_ROTATE,
    "cube, other turns / xform -r -os -ro": _AS_OWN,
    "child_joint, other turns / Status Line Relative, xform -r -ro": _AS_ROTATE,
    "child_joint, other turns / xform -r -os -ro": _AS_OWN,
    "cube at a start value / xform -r -os -ro": _AS_OWN,
    "joint at a start value / Status Line Relative, xform -r -ro": _AS_ROTATE,
    "cube under a group / rotate -a": _AS_TYPED,
    "cube under scaled groups / Status Line Relative": _AS_ROTATE,
    "cube put under a scaled group / Status Line Relative, xform -r -ro": _AS_ROTATE,
    "turns one after the other / Status Line Relative, xform -r -ro": _AS_ROTATE,
    "Auto Key, keys on Rotate X and Z / Status Line Relative, rotate -r, xform -r -ro":
        "a relative turn keys the channels that have keys and leaves the one without a curve alone",
    "undo steps / every entry":
        "called from a script an entry pushes no undo step of its own, and a command typed in the command line is "
        "one step named by its text",
    "the world orientation / xform -r -ws -ro by 0 0 0, two axes lined up": _ORIENTATION,
    "the world orientation / xform -ws -ro to values with two axes lined up": _ORIENTATION,
    "the world orientation / xform -ws -ro on an oriented joint, two axes lined up": _ORIENTATION,
    "the world orientation / xform -ws -ro in every Rotate Order": _ORIENTATION,
    "the world orientation / a relative turn in every Rotate Order":
        "the turn comes before the orientation (rotate -r) or after it (-os), worked out by the test",
}
# Lines of a known limit -> its entry of OPEN.
OPEN_LINES = {
    "cube under a parent mirrored in X and not turned / xform -ws -ro":
        "xform -ws -ro under a parent mirrored in X and not turned",
    "cube under a parent mirrored in Y and not turned / xform -ws -ro":
        "a half turn written under a parent mirrored in Y and not turned",
    "three Status Line fields filled / Status Line Relative": "Status Line fields filled and one Enter",
}


def _kit_rule_lines():
    out = {}
    for key, why in KIT_RULE.items():
        row, entries = key.split(" / ", 1)
        named = [entries] if row in ("the world orientation", "undo steps") else entries.split(", ")
        for entry in named:
            out[f"{row} / {entry}"] = why
    return out


_RAN = set()


def _line(row, entry):
    """Every line a test runs passes here: it has to be listed."""
    for cut in (" (picked)", " (named)"):
        entry = entry.replace(cut, "")
    entry = {"Status Line field, Relative": "Status Line Relative",
             "Status Line field, Absolute": "Status Line Absolute",
             "xform -a -ws -ro": "xform -ws -ro"}.get(entry, entry)
    name = f"{row} / {entry}"
    assert name in BY_THE_RULE or name in _kit_rule_lines() or name in OPEN_LINES, ("a line that is not listed", name)
    _RAN.add(name)


def _clean():
    if bpy.context.object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    sc = bpy.context.scene
    sc.allset_auto_key = False
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for coll in (bpy.data.actions, bpy.data.meshes, bpy.data.armatures):
        for d in list(coll):
            coll.remove(d)
    us = sc.unit_settings
    us.system, us.length_unit, us.scale_length = 'METRIC', 'METERS', 1.0
    sc.frame_set(1)
    cb.set_selected_channels([])


def _cube(name="pCube1"):
    me = bpy.data.meshes.new(name.replace("pCube", "pCubeShape"))
    me.from_pydata([(-.5, -.5, -.5), (.5, .5, .5)], [], [])
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _group(rotate):
    ob = bpy.data.objects.new("group1", None)
    bpy.context.scene.collection.objects.link(ob)
    ob.rotation_euler = [math.radians(v) for v in rotate]
    bpy.context.view_layer.update()
    return ob


def _pick(*obs):
    dag.set_picked(bpy.context, list(obs))
    bpy.context.view_layer.objects.active = obs[-1]
    bpy.context.view_layer.update()


def _pick_joint(name):
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    for o in bpy.context.scene.objects:
        o.select_set(o == arm)
    bpy.context.view_layer.objects.active = arm
    if bpy.context.mode != 'POSE':
        bpy.ops.object.mode_set(mode='POSE')
    for pb in arm.pose.bones:
        cb.set_bone_selected(pb, pb.name == name)
    arm.data.bones.active = arm.data.bones[name]
    bpy.context.view_layer.update()


def _script_chain():
    """Joints made by the script command, with no Joint Orient: joint2 is held at joint1's end."""
    cmds.select(clear=True)
    for p in ((0, 0, 0), (2, 0, 0), (4, 0, 0)):
        cmds.joint(p=p)


def _tool_chain(points):
    """Joints drawn with the Joint Tool (X down each bone, Y toward the world's up), points with Y up."""
    pts = [[p[0], -p[2], p[1]] for p in points]
    assert bpy.ops.allset.joint_tool(points=json.dumps(pts), auto_secondary=False) == {'FINISHED'}


def _orient(name):
    return [round(v, 2) + 0.0 for v in cmds.getAttr(name + ".jointOrient")[0]]


def _set(name, rotate):
    cmds.setAttr(name + ".rotate", *rotate)


START = (10.0, 20.0, 40.0)


# --- scenes: each returns the nodes it leaves picked, all at Rotate 10 20 40 (the last one leads) --------------------

def cube():
    _pick(_cube())
    _set("pCube1", START)
    return ["pCube1"]


def cube_under_turned_group():
    """The group is turned 90 about Z."""
    _group((0, 0, 90))
    a = _cube()
    cmds.parent("pCube1", "group1")
    _pick(a)
    _set("pCube1", START)
    return ["pCube1"]


def hidden_picked_cube():
    """pCube2 is hidden while picked; the shown pCube1 leads."""
    a, b = _cube(), _cube("pCube2")
    _pick(b, a)
    for o in (a, b):
        _set(o.name, START)
    b.hide_viewport = True
    bpy.context.view_layer.update()
    dag.set_picked(bpy.context, [b, a])
    bpy.context.view_layer.objects.active = a
    return ["pCube2", "pCube1"]


def several_cubes():
    obs = [_cube(n) for n in ("pCube1", "pCube2", "pCube3")]
    _pick(*obs)
    for o in obs:
        _set(o.name, START)
    return ["pCube1", "pCube2", "pCube3"]


def locked_rotate_y():
    _pick(_cube())
    _set("pCube1", START)
    cmds.setAttr("pCube1.ry", lock=True)
    return ["pCube1"]


def rotate_order_zxy():
    _pick(_cube())
    cmds.setAttr("pCube1.rotateOrder", 2)
    _set("pCube1", START)
    return ["pCube1"]


def quaternion_cube():
    a = _cube()
    a.rotation_mode = 'QUATERNION'
    _pick(a)
    _set("pCube1", START)
    return ["pCube1"]


def child_joint():
    _script_chain()
    _pick_joint("joint2")
    _set("joint2", START)
    return ["joint2"]


def root_joint():
    _script_chain()
    _pick_joint("joint1")
    _set("joint1", START)
    return ["joint1"]


def child_joint_under_turned_joint():
    """joint1 has Rotate 0 0 90."""
    _script_chain()
    _pick_joint("joint2")
    _set("joint1", (0, 0, 90))
    _set("joint2", START)
    return ["joint2"]


def joint_with_joint_orient():
    """A top joint whose Joint Orient is 0 0 10."""
    _tool_chain(((0, 0, 0), (1.9696155, 0.3472964, 0), (3.939231, 0.6945927, 0)))
    assert _orient("joint1") == [0.0, 0.0, 10.0], _orient("joint1")
    _pick_joint("joint1")
    _set("joint1", START)
    return ["joint1"]


def _rotate(name):
    return tuple(cmds.getAttr(name + ".rotate")[0])


def _all_rotates():
    names = [o.name for o in bpy.data.objects if o.type != 'ARMATURE']
    names += [pb.name for o in bpy.data.objects if o.type == 'ARMATURE' for pb in o.pose.bones]
    return {n: _rotate(n) for n in names}


def _near(a, b, tol=TOL):
    return all(abs(x - y) < tol for x, y in zip(a, b))


def _input(texts, relative):
    orig = il.tool_kind
    il.tool_kind = lambda _c: 'ROTATE'
    try:
        il.transform(bpy.context, texts, relative)
    finally:
        il.tool_kind = orig


def _field(v, mode):
    """The Status Line field itself: the mode button, then the values typed in X / Y / Z (Enter)."""
    inp = bpy.context.scene.allset_input
    orig = il.tool_kind
    il.tool_kind = lambda _c: 'ROTATE'
    try:
        inp.mode = mode
        for axis, x in zip("xyz", v):
            if x != 0:
                setattr(inp, axis, f"{x:g}")
    finally:
        il.tool_kind = orig
        inp.mode = 'ABS'


def _texts(v):
    return ["" if x == 0 else f"{x:g}" for x in v]


def _check(scene, entries, want, value=None, bad=None, row=None):
    """Run each entry in a fresh ``scene``; every picked node must read ``want`` and no other node may change. The
    line is looked up under ``row``, or under the scene's kind or name."""
    bad = [] if bad is None else bad
    for label, entry in entries.items():
        if "field" in label and value is not None and sum(1 for x in value if x != 0) > 1:
            continue        # each field is its own turn: three typed values are three turns, one after the other
        _line(row or getattr(scene, "kind", scene.__name__), label)
        _clean()
        picked = scene()
        before = _all_rotates()
        if value is None:
            entry(picked[-1])
        else:
            entry(picked[-1], value)
        after = _all_rotates()
        for n in picked:
            if not _near(after[n], want):
                bad.append((scene.__name__, label, n, tuple(round(v, 4) for v in after[n]), want))
        for n in after:
            if n not in picked and not _near(after[n], before[n], 1e-4):
                bad.append((scene.__name__, label, n, "changed", after[n]))
    return bad


# --- a relative rotation about the axes of the node above ------------------------------------------------------------

RELATIVE = {
    "Status Line Relative": lambda lead, v: _input(_texts(v), True),
    "Status Line field, Relative": lambda lead, v: _field(v, 'REL'),
    "rotate -r (picked)": lambda lead, v: cmds.rotate(*v, r=True),
    "xform -r -ro (picked)": lambda lead, v: cmds.xform(r=True, ro=v),
}
RELATIVE_NAMED = {
    "rotate -r (named)": lambda lead, v: cmds.rotate(*v, lead, r=True),
    "xform -r -ro (named)": lambda lead, v: cmds.xform(lead, r=True, ro=v),
}
OWN_AXES = {
    "rotate -r -os (picked)": lambda lead, v: cmds.rotate(*v, r=True, os=True),
    "xform -r -os -ro (picked)": lambda lead, v: cmds.xform(r=True, os=True, ro=v),
}
OWN_AXES_NAMED = {
    "rotate -r -os (named)": lambda lead, v: cmds.rotate(*v, lead, r=True, os=True),
    "xform -r -os -ro (named)": lambda lead, v: cmds.xform(lead, r=True, os=True, ro=v),
}
SAME_IN_EVERY_SCENE = (cube, cube_under_turned_group, hidden_picked_cube, several_cubes, quaternion_cube, child_joint,
                       root_joint, child_joint_under_turned_joint, joint_with_joint_orient)


def _with_named(scene, picked_entries, named_entries):
    """A command that names a node changes only that node: the named entries stay out of the scene with several."""
    return picked_entries if scene in (several_cubes, hidden_picked_cube) else dict(picked_entries, **named_entries)


def test_relative_y_30_turns_the_node_in_every_scene_and_entry():
    """Rotate 10 20 40, Relative Y 30: 35.2065 41.0047 53.1679 on a cube, under a turned group, on a hidden picked
    cube, on each of several picked cubes, on a joint, a child joint under a turned joint and a joint with a Joint
    Orient; a Quaternion cube shows the same numbers."""
    bad = []
    for scene in SAME_IN_EVERY_SCENE:
        _check(scene, _with_named(scene, RELATIVE, RELATIVE_NAMED), (35.2065, 41.0047, 53.1679), (0, 30, 0), bad)
    assert not bad, bad


def test_relative_y_30_about_the_nodes_own_axes():
    """``rotate -r -os`` and ``xform -r -os -ro``: 14.5117 49.3679 47.662 in every scene."""
    bad = []
    for scene in SAME_IN_EVERY_SCENE:
        _check(scene, _with_named(scene, OWN_AXES, OWN_AXES_NAMED), (14.5117, 49.3679, 47.6620), (0, 30, 0), bad)
    assert not bad, bad


def test_other_relative_values():
    """10 10 10, 30 0 0 and 0 0 30 on a cube and on a child joint: the last axis of Rotate Order xyz just adds. Every
    entry gives the same numbers."""
    bad = []
    for scene in (cube, child_joint):
        both = dict(RELATIVE, **RELATIVE_NAMED)
        row = f"{scene.__name__}, other turns"
        _check(scene, both, (25.0319, 20.6962, 54.3765), (10, 10, 10), bad, row=row)
        _check(scene, both, (32.5214, -0.3331, 43.9572), (30, 0, 0), bad, row=row)
        _check(scene, both, (10.0, 20.0, 70.0), (0, 0, 30), bad, row=row)
        _check(scene, dict(OWN_AXES, **OWN_AXES_NAMED), (24.3903, 27.6778, 52.9572), (10, 10, 10), bad, row=row)
    assert not bad, bad


def test_a_locked_rotate_y_keeps_its_value_and_the_others_turn():
    """Rotate Y locked: X and Z take the numbers of the unlocked turn, Y stays 20, and nothing is refused."""
    bad = []
    both = dict(RELATIVE, **RELATIVE_NAMED)
    _check(locked_rotate_y, both, (35.2065, 20.0, 53.1679), (0, 30, 0), bad)
    _check(locked_rotate_y, both, (25.0319, 20.0, 54.3765), (10, 10, 10), bad)
    _check(locked_rotate_y, dict(OWN_AXES, **OWN_AXES_NAMED), (14.5117, 20.0, 47.6620), (0, 30, 0), bad)
    assert not bad, bad


def test_rotate_order_zxy():
    """Rotate Order zxy: Y is its last axis, so Relative Y 30 just adds (10 50 40); a turn about more axes mixes all
    three."""
    bad = []
    both = dict(RELATIVE, **RELATIVE_NAMED)
    _check(rotate_order_zxy, both, (10.0, 50.0, 40.0), (0, 30, 0), bad)
    _check(rotate_order_zxy, both, (15.7541, 32.0852, 53.2193), (10, 10, 10), bad)
    _check(rotate_order_zxy, dict(OWN_AXES, **OWN_AXES_NAMED), (-9.5627, 42.8562, 40.0897), (0, 30, 0), bad)
    assert not bad, bad


# --- a relative rotation about the world's axes ----------------------------------------------------------------------

WORLD_AXES = {
    "xform -r -ws -ro (picked)": lambda lead, v: cmds.xform(r=True, ws=True, ro=v),
    "xform -r -ws -ro (named)": lambda lead, v: cmds.xform(lead, r=True, ws=True, ro=v),
}


def test_relative_y_30_about_the_worlds_axes():
    """``xform -r -ws -ro 0 30 0``: with nothing turned above the node the same as with no flag; under a group or a
    joint turned 90 about Z 32.5214 -0.3331 43.9572; on a joint with Joint Orient 0 0 10, 38.5534 36.7418 53.936."""
    bad = []
    for scene in (cube, hidden_picked_cube, quaternion_cube, child_joint, root_joint):
        entries = {k: e for k, e in WORLD_AXES.items() if "picked" in k or scene is not hidden_picked_cube}
        _check(scene, entries, (35.2065, 41.0047, 53.1679), (0, 30, 0), bad)
    for scene in (cube_under_turned_group, child_joint_under_turned_joint):
        _check(scene, WORLD_AXES, (32.5214, -0.3331, 43.9572), (0, 30, 0), bad)
    _check(joint_with_joint_orient, WORLD_AXES, (38.5534, 36.7418, 53.9360), (0, 30, 0), bad)
    assert not bad, bad


# --- an absolute value -----------------------------------------------------------------------------------------------

ABSOLUTE_Y = {
    "Channel Box": lambda lead: cb.apply_entry("ry", "30"),
    "Attribute Editor": lambda lead: setattr(cb.lead(bpy.context), "allset_ae_ry_text", "30"),
    "setAttr": lambda lead: cmds.setAttr(lead + ".rotateY", 30),
    "Status Line Absolute": lambda lead: _input(["", "30", ""], False),
    "Status Line field, Absolute": lambda lead: _field((0, 30, 0), 'ABS'),
    "rotate -a": lambda lead: cmds.rotate(10, 30, 40, lead, a=True),
    "xform -ro": lambda lead: cmds.xform(lead, ro=(10, 30, 40)),
    "xform -a -os -ro": lambda lead: cmds.xform(lead, a=True, os=True, ro=(10, 30, 40)),
}


def test_an_absolute_y_30_goes_into_the_channel():
    """Rotate 10 20 40, Rotate Y = 30 in every value entry: 10 30 40, also under a turned group or joint and on a
    joint with a Joint Orient."""
    bad = []
    for scene in (cube, cube_under_turned_group, quaternion_cube, rotate_order_zxy, child_joint,
                  child_joint_under_turned_joint, joint_with_joint_orient):
        _check(scene, ABSOLUTE_Y, (10.0, 30.0, 40.0), None, bad)
    assert not bad, bad


WORLD_VALUE = {
    "xform -ws -ro (named)": lambda lead, v: cmds.xform(lead, ws=True, ro=v),
    "xform -ws -ro (picked)": lambda lead, v: cmds.xform(ws=True, ro=v),
    "xform -a -ws -ro": lambda lead, v: cmds.xform(lead, a=True, ws=True, ro=v),
}


def _cube_under(group, start=START, order=None):
    def scene():
        _group(group)
        a = _cube()
        cmds.parent("pCube1", "group1")
        _pick(a)
        if order is not None:
            cmds.setAttr("pCube1.rotateOrder", order)
        _set("pCube1", start)
        return ["pCube1"]
    scene.__name__ = f"cube under group {group}, from {start}, order {order}"
    scene.kind = "cube under a group"
    return scene


def test_a_world_rotation_on_objects():
    """``xform -ws -ro 10 20 30`` on a cube under a group: the Rotate values at which its world rotation is 10 20
    30, whatever they were before; ``xform -q -ws -ro`` then reads 10 20 30."""
    bad = []
    for scene, want in ((_cube_under((0, 0, 90)), (10.0, 20.0, -60.0)),
                        (_cube_under((0, 0, 90), start=(0, 0, 0)), (10.0, 20.0, -60.0)),
                        (_cube_under((20, 30, 90)), (23.9961, -12.7534, -53.6635)),
                        (_cube_under((0, 0, 90), order=2), (19.6835, -10.6276, -63.6164)),
                        (_cube_under((0, 0, 0)), (10.0, 20.0, 30.0)),
                        (cube, (10.0, 20.0, 30.0)),
                        (hidden_picked_cube, (10.0, 20.0, 30.0))):
        entries = WORLD_VALUE if scene is not hidden_picked_cube else {
            "xform -ws -ro (picked)": WORLD_VALUE["xform -ws -ro (picked)"]}
        _check(scene, entries, want, (10, 20, 30), bad)
        world = cmds.xform("pCube1", q=True, ws=True, ro=True)
        if not _near(world, (10.0, 20.0, 30.0)):
            bad.append((scene.__name__, "xform -q -ws -ro", world))
    _check(_cube_under((0, 0, 90)), WORLD_VALUE, (0.0, 0.0, -90.0), (0, 0, 0), bad)
    # with no -ws the values go into the channels (the world rotation is then 10 20 120)
    _check(_cube_under((0, 0, 90)), {"xform -ro": lambda lead, v: cmds.xform(lead, ro=v)}, (10.0, 20.0, 30.0),
           (10, 20, 30), bad)
    if not _near(cmds.xform("pCube1", q=True, ws=True, ro=True), (10.0, 20.0, 120.0)):
        bad.append(("xform -ro under a turned group", cmds.xform("pCube1", q=True, ws=True, ro=True)))
    assert not bad, bad


def _joint2_from_5_6_7():
    _script_chain()
    _pick_joint("joint2")
    _set("joint1", (0, 0, 90))
    _set("joint2", (5, 6, 7))
    return ["joint2"]


def _joint2_under_oriented_joint1():
    """joint1 has Joint Orient 0 0 90, joint2 has none."""
    _tool_chain(((0, 0, 0), (0, 2, 0), (0, 4, 0), (0, 6, 0)))
    assert _orient("joint1") == [0.0, 0.0, 90.0] and _orient("joint2") == [0.0, 0.0, 0.0], _orient("joint1")
    _pick_joint("joint2")
    return ["joint2"]


def _oriented_joint2(turn_joint1):
    def scene():
        _tool_chain(((0, 0, 0), (2, 0, 0), (3.9696155, 0.3472964, 0), (5.939231, 0.6945927, 0)))
        assert _orient("joint1") == [0.0, 0.0, 0.0] and _orient("joint2") == [0.0, 0.0, 10.0], _orient("joint2")
        _pick_joint("joint2")
        if turn_joint1:
            _set("joint1", (0, 0, 90))
        return ["joint2"]
    scene.__name__ = f"joint2 with Joint Orient 0 0 10, joint1 turned: {turn_joint1}"
    scene.kind = "joint2 with a Joint Orient"
    return scene


def test_a_world_rotation_on_joints():
    """``xform -ws -ro 10 20 30`` on a joint: the turn of the joints above and its own Joint Orient come off. Under
    joint1 with Rotate 0 0 90 or Joint Orient 0 0 90: 10 20 -60; with its own Joint Orient 0 0 10 as well: 10 20
    -70; Joint Orient 0 0 10 alone (a child or a top joint): 10 20 20; a joint with nothing turned: 10 20 30."""
    bad = []
    for scene, want in ((child_joint_under_turned_joint, (10.0, 20.0, -60.0)),
                        (_joint2_from_5_6_7, (10.0, 20.0, -60.0)),
                        (_joint2_under_oriented_joint1, (10.0, 20.0, -60.0)),
                        (_oriented_joint2(True), (10.0, 20.0, -70.0)),
                        (_oriented_joint2(False), (10.0, 20.0, 20.0)),
                        (joint_with_joint_orient, (10.0, 20.0, 20.0)),
                        (child_joint, (10.0, 20.0, 30.0)),
                        (root_joint, (10.0, 20.0, 30.0))):
        _check(scene, WORLD_VALUE, want, (10, 20, 30), bad)
    _check(child_joint_under_turned_joint, WORLD_VALUE, (0.0, 0.0, -90.0), (0, 0, 0), bad)
    assert not bad, bad


def test_the_other_status_line_values_stay_plain():
    """Relative Scale Y 2 multiplies the channel (1 2 1) and leaves the Rotate values alone."""
    _line("Relative Scale Y 2", "Status Line Relative")
    _clean()
    cube()
    orig = il.tool_kind
    il.tool_kind = lambda _c: 'SCALE'
    try:
        il.transform(bpy.context, ["", "2", ""], True)
    finally:
        il.tool_kind = orig
    ob = bpy.data.objects["pCube1"]
    assert tuple(round(v, 6) for v in ob.scale) == (1.0, 2.0, 1.0), tuple(ob.scale)
    assert _near(_rotate("pCube1"), START)


def test_auto_key_keys_the_turned_channels_that_have_keys():
    """Auto Key on, keys on Rotate X and Z at frame 1: a relative turn at frame 5 keys those two channels in every
    entry and leaves Rotate Y (no curve) without one."""
    bad = []
    for label, entry in dict(RELATIVE, **RELATIVE_NAMED).items():
        _line("Auto Key, keys on Rotate X and Z", label)
        _clean()
        cube()
        ob = bpy.data.objects["pCube1"]
        ob.keyframe_insert("rotation_euler", index=0, frame=1)
        ob.keyframe_insert("rotation_euler", index=2, frame=1)
        sc = bpy.context.scene
        sc.frame_set(5)
        sc.allset_auto_key = True
        try:
            entry("pCube1", (0, 30, 0))
        finally:
            sc.allset_auto_key = False
        keys = {i: sorted(round(k.co[0]) for k in fc.keyframe_points)
                for i in range(3) for fc in [cb.fcurve(ob, ("rx", "ry", "rz")[i])] if fc is not None}
        if keys != {0: [1, 5], 2: [1, 5]} or not _near(_rotate("pCube1"), (35.2065, 41.0047, 53.1679)):
            bad.append((label, keys, _rotate("pCube1")))
    assert not bad, bad


# --- more start values, Rotate Orders and parents ------------------------------------------------------------------

def _cube_at(start, order=None, name=None):
    def scene():
        _pick(_cube())
        if order is not None:
            cmds.setAttr("pCube1.rotateOrder", order)
        _set("pCube1", start)
        return ["pCube1"]
    scene.__name__ = name or f"cube at {start}, order {order}"
    scene.kind = "cube at a start value"
    return scene


def _joint_at(start, order, joint="joint2", turn_joint1=False):
    def scene():
        _script_chain()
        _pick_joint(joint)
        if turn_joint1:
            _set("joint1", (0, 0, 90))
        cmds.setAttr(joint + ".rotateOrder", order)
        _set(joint, start)
        return [joint]
    scene.__name__ = f"{joint} at {start}, order {order}, joint1 turned: {turn_joint1}"
    scene.kind = "joint at a start value" + (" under a turned joint" if turn_joint1 else "")
    return scene


BOTH = dict(RELATIVE, **RELATIVE_NAMED)
OWN_BOTH = dict(OWN_AXES, **OWN_AXES_NAMED)


def test_values_past_a_half_turn_go_on():
    """The new values are the ones nearest the values before plus the turn: a turn about the last axis of Rotate
    Order xyz adds past 180, and any other turn stays beside the start values (400 stays near 400)."""
    bad = []
    for start, turn, want in (
            ((10, 20, 170), (0, 0, 30), (10.0, 20.0, 200.0)),
            ((10, 20, -170), (0, 0, -30), (10.0, 20.0, -200.0)),
            ((10, 20, 400), (0, 30, 0), (35.2065, 41.0047, 413.1679)),
            ((10, 200, 40), (0, 0, 30), (10.0, 200.0, 70.0))):
        _check(_cube_at(start), BOTH, want, turn, bad)
    assert not bad, bad


def test_where_two_axes_line_up():
    """Rotate Y 90 (Rotate Order xyz): X and Z turn about the same line, and the values are read anew. 0 90 0
    turned by 0 0 45 reads -45 90 0, turned by 45 0 0 it reads 90 45 90."""
    bad = []
    for start, turn, want in (
            ((0, 90, 0), (0, 0, 45), (-45.0, 90.0, 0.0)),
            ((0, 90, 0), (45, 0, 0), (90.0, 45.0, 90.0)),
            ((0, 90, 0), (0, 45, 0), (0.0, 135.0, 0.0)),
            ((0, -90, 0), (45, 0, 0), (90.0, -45.0, -90.0))):
        _check(_cube_at(start), BOTH, want, turn, bad)
    _check(_cube_at((0, 90, 0)), OWN_BOTH, (45.0, 90.0, 0.0), (45, 0, 0), bad)
    _check(_cube_at((0, 90, 0)), OWN_BOTH, (90.0, 45.0, 90.0), (0, 0, 45), bad)
    assert not bad, bad


# Rotate 10 20 40: Rotate Order (setAttr rotateOrder 0 - 5), the turn, about the node's own axes, Rotate after
ORDERS = (
    (0, (0, 0, 30), False, (10.0, 20.0, 70.0)), (1, (30, 0, 0), False, (40.0, 20.0, 40.0)),
    (3, (0, 30, 0), False, (10.0, 50.0, 40.0)), (4, (0, 0, 30), False, (10.0, 20.0, 70.0)),
    (5, (30, 0, 0), False, (40.0, 20.0, 40.0)), (5, (0, 30, 0), False, (14.5117, 49.3679, 32.338)),
    (1, (0, 30, 0), True, (10.0, 50.0, 40.0)), (4, (0, 30, 0), True, (10.0, 50.0, 40.0)),
)


def test_every_rotate_order():
    """A turn about the last axis of the Rotate Order adds to that channel, about the node's own axes the first axis
    does; any other turn mixes the three. A child joint and a root joint read the same numbers."""
    bad = []
    for order, turn, own, want in ORDERS:
        _check(_cube_at(START, order), OWN_BOTH if own else BOTH, want, turn, bad)
        if not own:
            _check(_joint_at(START, order), BOTH, want, turn, bad)
            _check(_joint_at(START, order, "joint1"), BOTH, want, turn, bad)
    assert not bad, bad


def test_a_world_rotation_in_every_rotate_order():
    """``xform -ws -ro 10 20 30`` under a group turned 90 about Z reads 10 20 -60 where Z is turned last. In every
    Rotate Order a cube under a turned group reads 10 20 30 with ``xform -q -ws -ro`` afterwards."""
    bad = []
    for order in (0, 4):
        _check(_cube_under((0, 0, 90), order=order), WORLD_VALUE, (10.0, 20.0, -60.0), (10, 20, 30), bad)
        _check(_joint_at(START, order, turn_joint1=True), WORLD_VALUE, (10.0, 20.0, -60.0), (10, 20, 30), bad)
    for order in range(6):
        for label, entry in WORLD_VALUE.items():
            _line("cube under a group", label)
            _clean()
            _cube_under((20, 30, 90), order=order)()
            entry("pCube1", (10, 20, 30))
            world = cmds.xform("pCube1", q=True, ws=True, ro=True)
            if not _near(world, (10.0, 20.0, 30.0)):
                bad.append((order, label, world))
    assert not bad, bad


def test_several_picked_nodes_each_turn_about_their_own_pivot():
    """Three cubes at 0 0 0, 3 1 -1 and 6 2 -2 with Rotate 10 20 40, 0 0 0 and 50 60 70: each turns by its own
    values and none moves."""
    places = {"pCube1": (0.0, 0.0, 0.0), "pCube2": (3.0, 1.0, -1.0), "pCube3": (6.0, 2.0, -2.0)}
    starts = {"pCube1": (10, 20, 40), "pCube2": (0, 0, 0), "pCube3": (50, 60, 70)}
    bad = []
    for entries, want in ((RELATIVE, {"pCube1": (35.2065, 41.0047, 53.1679), "pCube2": (0.0, 30.0, 0.0),
                                      "pCube3": (108.7675, 56.6685, 121.2325)}),
                          (OWN_AXES, {"pCube1": (14.5117, 49.3679, 47.662), "pCube2": (0.0, 30.0, 0.0),
                                      "pCube3": (111.9905, 65.6018, 138.0095)})):
        for label, entry in entries.items():
            _line("three cubes with their own Rotate values", label)
            _clean()
            obs = [_cube(n) for n in places]
            for o in obs:
                o.location = places[o.name]
            _pick(*obs)
            for n, start in starts.items():
                _set(n, start)
            entry("pCube3", (0, 30, 0))
            for o in obs:
                if not _near(_rotate(o.name), want[o.name]) or not _near(o.location, places[o.name], 1e-6):
                    bad.append((label, o.name, _rotate(o.name), tuple(o.location)))
    assert not bad, bad


def test_a_world_rotation_past_a_turn():
    """``xform -ws -ro`` with nothing turned above the node: the first and last axis of the Rotate Order come
    within half a turn (10 20 400 reads 10 20 40) and the middle one may stay past 90 (10 200 30). Under a group
    turned 90 about Z the middle axis reads within 90 degrees. With no ``-ws`` the values go in as typed."""
    bad = []
    for scene in (cube, _cube_under((0, 0, 0)), root_joint):
        for value, want in (((10, 20, 400), (10.0, 20.0, 40.0)), ((10, 200, 30), (10.0, 200.0, 30.0))):
            _check(scene, WORLD_VALUE, want, value, bad)
    for value, want in (((10, 20, 400), (10.0, 20.0, -50.0)), ((10, 200, 30), (-170.0, -20.0, 120.0))):
        _check(_cube_under((0, 0, 90)), WORLD_VALUE, want, value, bad)
    plain = {"xform -ro": lambda lead, v: cmds.xform(lead, ro=v), "rotate -a": lambda lead, v: cmds.rotate(*v, lead)}
    _check(cube, plain, (10.0, 20.0, 400.0), (10, 20, 400), bad)
    _check(_cube_under((0, 0, 90)), plain, (10.0, 20.0, 400.0), (10, 20, 400), bad)
    assert not bad, bad


def _cube_in_groups(*groups, start=START):
    """pCube1 (Rotate 10 20 40) under the groups, the outermost first: each (Rotate, Scale), set after the cube is
    in it."""
    def scene():
        above = None
        for i, (rotate, scale) in enumerate(groups):
            g = bpy.data.objects.new(f"group{len(groups) - i}", None)
            bpy.context.scene.collection.objects.link(g)
            g.parent = above
            g.rotation_euler = [math.radians(v) for v in rotate]
            g.scale = scale
            above = g
        a = _cube()
        a.parent = above
        _pick(a)
        _set("pCube1", start)
        return ["pCube1"]
    scene.__name__ = f"cube in groups {groups} from {start}"
    scene.kind = "cube under scaled groups"
    return scene


def test_a_world_rotation_under_scaled_parents():
    """A parent's scale takes no part while the turn and the scale are on the same parent; a scaled group above a
    turned one skews the cube, and the Rotate values follow."""
    bad = []
    for groups, want, zero in (
            ((((0, 0, 90), (1, 2, 3)),), (10.0, 20.0, -60.0), (0.0, 0.0, -90.0)),
            ((((20, 30, 90), (1, 2, 3)),), (23.9961, -12.7534, -53.6635), (30.0, -20.0, -90.0)),
            ((((0, 0, 0), (1, 2, 3)),), (10.0, 20.0, 30.0), (0.0, 0.0, 0.0)),
            ((((0, 0, 0), (1, 2, 3)), ((20, 30, 90), (1, 1, 1))), (14.6785, -36.6527, -43.797),
             (40.8934, -43.6243, -90.0))):
        _check(_cube_in_groups(*groups), WORLD_VALUE, want, (10, 20, 30), bad)
        _check(_cube_in_groups(*groups), WORLD_VALUE, zero, (0, 0, 0), bad)
    # a mirrored parent
    mirrored = _cube_in_groups(((20, 30, 90), (-1, 1, 1)))
    _check(mirrored, WORLD_VALUE, (-150.0, 20.0, -90.0), (0, 0, 0), bad)
    # the relative turn about the parent's axes does not see the parents at all
    for groups in ((((0, 0, 90), (1, 2, 3)),), (((0, 0, 0), (1, 2, 3)), ((20, 30, 90), (1, 1, 1))),
                   (((20, 30, 90), (-1, 1, 1)),)):
        _check(_cube_in_groups(*groups), BOTH, (35.2065, 41.0047, 53.1679), (0, 30, 0), bad)
    assert not bad, bad


# --- the Status Line: three values --------------------------------------------------------------------------------

def test_three_status_line_values_together_are_one_turn():
    """The Status Line input given X, Y and Z together turns once, like ``rotate -r 10 10 10``: Rotate Order zxy
    15.7541 32.0852 53.2193, xyz 25.0319 20.6962 54.3765."""
    bad = []
    entry = {"Status Line Relative": RELATIVE["Status Line Relative"]}
    for order, want in ((2, (15.7541, 32.0852, 53.2193)), (0, (25.0319, 20.6962, 54.3765))):
        _check(_cube_at(START, order), entry, want, (10, 10, 10), bad, row="three Status Line values together")
    assert not bad, bad


def test_a_status_line_field_confirmed_on_its_own_is_its_own_turn():
    """A value confirmed in one field turns the node by that value alone; the next field starts from the result.
    Rotate Order zxy, 10 in X, then Y, then Z: 14.0339 33.4646 52.4425; in Z, Y, X: 14.9607 32.3576 54.8186."""
    bad = []
    _line("Status Line fields confirmed one by one", "Status Line Relative")
    for order, axes, want in ((2, "xyz", (14.0339, 33.4646, 52.4425)), (2, "zyx", (14.9607, 32.3576, 54.8186))):
        _clean()
        _cube_at(START, order)()
        for axis in axes:
            _field([10 if a == axis else 0 for a in "xyz"], 'REL')
        if not _near(_rotate("pCube1"), want):
            bad.append((order, axes, _rotate("pCube1"), want))
    assert not bad, bad


# --- undo steps -----------------------------------------------------------------------------------------------------

def _steps(run):
    """The undo steps ``run`` leaves: their number and the name of the newest."""
    bpy.ops.ed.undo_push(message="start")
    undo_text._scan()
    serial = undo_text._serial[0]
    run()
    undo_text._scan()
    count = undo_text._serial[0] - serial
    return count, (undo_text._stack[-1] if count else None)


def test_undo_steps_of_every_entry():
    """Called from a script, every entry changes the values and pushes no undo step of its own (the caller's step
    holds them). The same command typed in the command line is one undo step, named by the typed text."""
    bad = []
    _line("undo steps", "every entry")
    entries = dict(BOTH, **OWN_BOTH)
    entries.update({k: (lambda e: lambda lead, v: e(lead, (10, 20, 30)))(e) for k, e in WORLD_VALUE.items()})
    entries.update(WORLD_AXES)
    for label, entry in entries.items():
        _clean()
        cube()
        got = _steps(lambda: entry("pCube1", (0, 30, 0)))
        if got != (0, None):
            bad.append((label, got))
    wm = bpy.context.window_manager
    for text, want in (("cmds.rotate(0, 30, 0, r=True)", (35.2065, 41.0047, 53.1679)),
                       ("cmds.rotate(0, 30, 0, r=True, os=True)", (14.5117, 49.3679, 47.662)),
                       ("cmds.xform(r=True, ro=(0, 30, 0))", (35.2065, 41.0047, 53.1679)),
                       ("cmds.xform(ws=True, ro=(10, 20, 30))", (10.0, 20.0, 30.0))):
        _clean()
        cube()
        got = _steps(lambda: setattr(wm, "allset_cmd", text))
        if got != (1, text) or not _near(_rotate("pCube1"), want):
            bad.append((text, got, _rotate("pCube1")))
    assert not bad, bad


# --- the known limits ----------------------------------------------------------------------------------------------

def test_open_rows_are_as_listed():
    """Each entry of ``OPEN``, as the kit has it now."""
    bad = []
    assert "xform -ws -ro under a parent mirrored in X and not turned" in OPEN
    _check(_cube_in_groups(((0, 0, 0), (-1, 1, 1))), WORLD_VALUE, (10.0, 200.0, -30.0), (10, 20, 30), bad,
           row="cube under a parent mirrored in X and not turned")
    assert "a half turn written under a parent mirrored in Y and not turned" in OPEN
    _check(_cube_in_groups(((0, 0, 0), (1, -1, 1))), WORLD_VALUE, (180.0, 0.0, 0.0), (0, 0, 0), bad,
           row="cube under a parent mirrored in Y and not turned")
    assert "Status Line fields filled and one Enter" in OPEN
    _line("three Status Line fields filled", "Status Line Relative")
    _clean()
    _cube_at(START, 2)()
    _field((10, 10, 10), 'REL')
    if not _near(_rotate("pCube1"), (14.0339, 33.4646, 52.4425)):
        bad.append(("fields", _rotate("pCube1")))
    assert not bad, bad


# --- the world orientation itself -----------------------------------------------------------------------------------

TURN_TOL = 1e-4         # largest difference of a cell of the 3x3 world orientation

_ORDER_NAMES = ('XYZ', 'YZX', 'ZXY', 'XZY', 'YXZ', 'ZYX')
# axes with Y up in the kit's world (X, Y up -> Z, Z -> -Y): the world a Joint Tool joint's Joint Orient is read in
_Y_UP = Matrix(((1.0, 0.0, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0)))


def _world_turn(name):
    """The 3x3 world orientation of an object, or of a joint's bone, without scale."""
    bpy.context.view_layer.update()
    ob = bpy.data.objects.get(name)
    if ob is not None:
        return ob.matrix_world.to_3x3().normalized()
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    return (arm.matrix_world @ arm.pose.bones[name].matrix).to_3x3().normalized()


def _apart(a, b):
    return max(abs(a[i][j] - b[i][j]) for i in range(3) for j in range(3))


def test_a_turn_of_nothing_about_the_worlds_axes_leaves_the_orientation():
    """A cube with Rotate Order zxy and Rotate 90 161 -33 (two of its axes lined up) under a group turned 20 30 90:
    ``xform -r -ws -ro 0 0 0`` leaves its world orientation as it is."""
    want = ((0.082742, -0.331861, 0.939693), (-0.726635, -0.6654, -0.17101), (0.682023, -0.668663, -0.296198))
    _line("the world orientation", "xform -r -ws -ro by 0 0 0, two axes lined up")
    for label, entry in WORLD_AXES.items():
        _clean()
        _cube_under((20, 30, 90), start=(90, 161, -33), order=2)()
        assert _apart(_world_turn("pCube1"), want) < TURN_TOL, (label, "before")
        entry("pCube1", (0, 0, 0))
        assert _apart(_world_turn("pCube1"), want) < TURN_TOL, (label, _rotate("pCube1"))


def test_a_world_rotation_whose_values_line_two_axes_up():
    """``xform -ws -ro -18.297986 -9.416438 48.530171`` on a Rotate Order yzx cube under a group turned -65.5 12 140
    reads 0 70 -90 (the middle axis at 90): the cube's world orientation is the one asked for."""
    want = ((0.653302, -0.749305, -0.108346), (0.753197, 0.628741, 0.193334), (-0.076745, -0.207912, 0.975132))
    _line("the world orientation", "xform -ws -ro to values with two axes lined up")
    for label, entry in WORLD_VALUE.items():
        _clean()
        _cube_under((-65.5, 12, 140), order=1)()
        entry("pCube1", (-18.297986, -9.416438, 48.530171))
        assert _apart(_world_turn("pCube1"), want) < TURN_TOL, (label, _rotate("pCube1"))
        assert _near(_rotate("pCube1"), (0.0, 70.0, -90.0), 1e-2), (label, _rotate("pCube1"))


def _oriented_root(points, order):
    def scene():
        _tool_chain(points)
        _pick_joint("joint1")
        cmds.setAttr("joint1.rotateOrder", order)
        return ["joint1"]
    return scene


def test_a_world_rotation_on_an_oriented_joint_whose_values_line_two_axes_up():
    """Rotate Order yxz joints: with Joint Orient 0 0 90, ``xform -ws -ro -90 102 36`` leaves the joint where Rotate
    -90 156 0 puts it; with Joint Orient 0 0 10, ``xform -ws -ro 90 -66 -144`` where Rotate 90 140 0 puts it."""
    bad = []
    _line("the world orientation", "xform -ws -ro on an oriented joint, two axes lined up")
    for points, orient, value, same_as in (
            (((0, 0, 0), (0, 2, 0), (0, 4, 0)), [0.0, 0.0, 90.0], (-90, 102, 36), (-90, 156, 0)),
            (((0, 0, 0), (1.9696155, 0.3472964, 0), (3.939231, 0.6945927, 0)), [0.0, 0.0, 10.0], (90, -66, -144),
             (90, 140, 0))):
        _clean()
        _oriented_root(points, 4)()
        assert _orient("joint1") == orient, _orient("joint1")
        _set("joint1", same_as)
        want = [list(row) for row in _world_turn("joint1")]
        for label, entry in WORLD_VALUE.items():
            _clean()
            _oriented_root(points, 4)()
            entry("joint1", value)
            if _apart(_world_turn("joint1"), want) >= TURN_TOL:
                bad.append((orient, label, _rotate("joint1")))
    assert not bad, bad


def test_the_orientation_after_a_relative_turn_in_every_order():
    """A turn of 30 about one axis on a cube at 10 20 40, in the six Rotate Orders: ``rotate -r``, ``xform -r -ro`` and
    the Status Line's Relative field put the turn before the cube's orientation, ``-os`` puts it after."""
    _line("the world orientation", "a relative turn in every Rotate Order")
    bad = []
    for order in range(6):
        for axis in range(3):
            turn = tuple(30 if i == axis else 0 for i in range(3))
            part = Matrix.Rotation(math.radians(30), 3, "XYZ"[axis])
            for own, entries in ((False, BOTH), (True, OWN_BOTH)):
                for label, entry in entries.items():
                    _clean()
                    _cube_at(START, order)()
                    before = _world_turn("pCube1").copy()
                    entry("pCube1", turn)
                    apart = _apart(_world_turn("pCube1"), before @ part if own else part @ before)
                    if apart >= TURN_TOL:
                        bad.append((_ORDER_NAMES[order], turn, label, _rotate("pCube1"), round(apart, 5)))
    assert not bad, bad[:12]


def _sweep_values(rng, lined_up, order):
    """Rotate values in half degrees; ``lined_up``: the middle axis of the order at 90 or -90."""
    v = [rng.randrange(-360, 361) / 2.0 for _ in range(3)]
    if lined_up:
        v["XYZ".index(_ORDER_NAMES[order][1])] = rng.choice((90.0, -90.0))
    return v


def test_the_world_orientation_after_a_world_rotation_in_every_order():
    """A sweep with a fixed seed: Rotate values L (every second one with two axes lined up) put a node in a world
    orientation; that orientation's values V, given back with ``xform -ws -ro V`` from another Rotate, bring the
    node to the same orientation. Cubes under turned groups, a child joint under a turned joint and a top joint
    with Joint Orient 0 0 10, in the six Rotate Orders."""
    import random
    _line("the world orientation", "xform -ws -ro in every Rotate Order")
    rng = random.Random(1227)
    bad = []
    for order in range(6):
        name = _ORDER_NAMES[order]

        def run(node, to_values, label, count):
            """``to_values``: the world orientation (3x3) -> the values ``xform -ws -ro`` takes for it."""
            for n in range(count):
                local = _sweep_values(rng, n % 2 == 0, order)
                _set(node, local)
                want = _world_turn(node).copy()
                value = [math.degrees(a) for a in to_values(want).to_euler(name)]
                _set(node, (5, 6, 7))
                cmds.xform(node, ws=True, ro=value)
                apart = _apart(_world_turn(node), want)
                if apart >= TURN_TOL:
                    bad.append((label, name, local, value, _rotate(node), round(apart, 5)))

        for group in ((20, 30, 90), (-65.5, 12, 140), (0, 0, 90)):
            _clean()
            _cube_under(group, order=order)()
            run("pCube1", lambda world: world, f"cube under {group}", 8)
        # a child joint of a script chain: at rest its axes are the world's
        _clean()
        _script_chain()
        _pick_joint("joint2")
        rest = _world_turn("joint2").copy()
        cmds.setAttr("joint2.rotateOrder", order)
        _set("joint1", (25, -40, 110))
        run("joint2", lambda world: world @ rest.inverted(), "joint under a turned joint", 8)
        # a top joint with Joint Orient 0 0 10: at rest its world rotation is 0 0 10 in the Y-up world
        _clean()
        _oriented_root(((0, 0, 0), (1.9696155, 0.3472964, 0), (3.939231, 0.6945927, 0)), order)()
        zero = _Y_UP @ Euler((0.0, 0.0, math.radians(-10.0)), 'XYZ').to_matrix() @ _Y_UP.transposed() \
            @ _world_turn("joint1")
        run("joint1", lambda world: _Y_UP.transposed() @ world @ zero.inverted() @ _Y_UP, "joint with Joint Orient",
            8)
    assert not bad, bad[:12]


# --- more rows ------------------------------------------------------------------------------------------------------

# Rotate Order xyz: Rotate before, the relative turn, about the node's own axes, Rotate after
ONE_TURN = (
    ((0, 0, 0), (0, 0, 270), False, (0.0, 0.0, 270.0)), ((0, 0, 0), (270, 0, 0), True, (270.0, 0.0, 0.0)),
    ((0, 0, 0), (0, 0, 720), False, (0.0, 0.0, 720.0)), ((10, 20, 40), (0, 0, 200), False, (10.0, 20.0, 240.0)),
)

# Rotate before, the relative turns one after the other, Rotate after each
TURNS_IN_A_ROW = (
    ((0, 0, 0), ((0, 0, 200), (0, 0, 200), (0, 0, 200)), ((0.0, 0.0, 200.0), (0.0, 0.0, 400.0), (0.0, 0.0, 600.0))),
    ((0, 0, 0), ((0, 0, 180), (0, 0, -180)), ((0.0, 0.0, 180.0), (0.0, 0.0, 0.0))),
)

# Rotate values with two axes lined up: Rotate Order, Rotate before, what ('turn' a relative turn, 'own' one
# about the node's own axes, 'world' the world rotation given), its values, Rotate after
LINED_UP = (
    (0, (0, 90, 20), 'turn', (0, 0, 45), (-65.0, 90.0, 0.0)), (0, (0, 90, 20), 'turn', (0, 0, 0), (-20.0, 90.0, 0.0)),
    (0, (0, 90, 200), 'turn', (0, 0, 45), (115.0, 90.0, 360.0)),
    (0, (0, 90, 45), 'turn', (10, 10, 10), (-89.5615, 104.106, -35.4385)),      # both readings are as near
    (0, (0, 90, 20), 'world', (0, 90, 65), (-65.0, 90.0, 0.0)), (2, (90, 20, 0), 'turn', (0, 0, 0), (90.0, 0.0, -20.0)),
    (2, (90, 0, 20), 'own', (0, 0, 45), (90.0, 0.0, 65.0)),
)

# Rotate before, the relative turn, Rotate after in Rotate Order xyz and in zxy
ORDINARY_TURNS = (
    ((10, 20, 40), (0, 30, 0), (35.2065, 41.0047, 53.1679), (10.0, 50.0, 40.0)),
    ((45, 45, 45), (45, 45, 45), (118.6751, 27.2006, 118.6751), (27.2006, 118.6751, 118.6751)),
    ((10, 120, 30), (0, 0, 30), (10.0, 120.0, 60.0), (-16.0246, 120.8179, 14.9236)),
)

# Rotate Order, Rotate before, the turn, Rotate after (a cube and a joint), after about the own axes
TURNS_ON_JOINTS_AND_OWN_AXES = (
    (0, (10, 120, 30), (30, 0, 0), (-53.4349, 118.955, -26.5651), (40.0, 120.0, 30.0)),
    (2, (10, 120, 30), (0, 30, 0), (10.0, 150.0, 30.0), (-5.4984, 145.7862, 31.0396)),
)

# Rotate Order, Rotate before, the turn, Rotate after: the reading nearest the old values plus the turn
TURNS_THAT_PART_THE_READINGS = (
    (0, (132, 68, 165), (-75, 0, 0), (50.2235, 160.5111, 67.4287)),
    (0, (-169, 63, -135), (115, 0, 90), (-128.9678, 184.9113, 18.7962)),
    (2, (-153, 154, -126), (120, 0, 0), (67.0045, 268.9369, -49.6402)),
)

# xform -ws -ro with nothing turned above the node: the values given, Rotate Order -> Rotate after
WORLD_VALUES = (
    ((10, 400, 30), {0: (10.0, 40.0, 30.0), 3: (10.0, 40.0, 30.0)}),
    ((10, -100, 30), {0: (10.0, 260.0, 30.0), 1: (10.0, -100.0, 30.0)}),
    ((200, 200, 200), {0: (20.0, -20.0, 20.0), 4: (-20.0, 20.0, 20.0)}),
    ((10, 270, 30), {0: (40.0, -90.0, 0.0), 5: (0.0, -90.0, 20.0)}),
    ((-180, 20, 30), {0: (-180.0, 20.0, 30.0), 2: (180.0, 20.0, 30.0)}),
)

# under a group turned 0 0 90: Rotate Order, the values given, Rotate after
WORLD_VALUES_UNDER_Z_90 = (
    (0, (-100, 20, 30), (-100.0, 20.0, -60.0)), (0, (10, 270, 30), (-50.0, -90.0, 0.0)),
    (2, (270, 20, 30), (0.0, 90.0, -40.0)),
)

# xform -ws -ro under a group with a negative scale: the group's Rotate and Scale, the values given, Rotate after
MIRRORED = (
    ((20, 30, 90), (-1, 1, 1), (0, 0, 0), (-150.0, 20.0, -90.0)),
    ((20, 30, 90), (1, -1, 1), (0, 0, 0), (-150.0, 20.0, 90.0)),
    ((0, 0, 90), (-1, 1, 1), (10, 20, 30), (10.0, 200.0, 60.0)),
    ((20, 30, 90), (-1, -1, 1), (0, 0, 0), (30.0, -20.0, 90.0)),
    ((0, 0, 0), (1, 1, -1), (10, 20, 30), (10.0, 20.0, 30.0)),
)

# xform -r -ws -ro 0 30 0 under a group turned 20 30 90: the group's Scale, Rotate before, Rotate after
MIRRORED_WORLD_TURN = (
    ((-1, 1, 1), (0, 0, 0), (-26.3588, 1.7759, -14.7669)), ((1, 1, -1), (10, 20, 40), (31.1331, 3.4726, 58.7425)),
)

# xform -r -ws -ro under a scaled group: the group's Rotate and Scale, Rotate before, the turn, Rotate after
SCALED_WORLD_TURN = (
    ((0, 0, 90), (1, 2, 3), (10, 20, 40), (0, 0, 30), (10.0, 20.0, 70.0)),
    ((0, 0, 90), (1, 2, 3), (0, 0, 0), (0, 30, 0), (30.0, 0.0, 0.0)),
    ((0, 0, 90), (3, 1, 0.5), (0, 0, 0), (0, 30, 0), (30.0, 0.0, 0.0)),
    ((20, 30, 90), (3, 2, 1), (10, 20, 40), (0, 30, 0), (31.1331, 3.4726, 58.7425)),
    ((0, 0, 0), (1, 2, 3), (10, 20, 40), (0, 30, 0), (35.2065, 41.0047, 53.1679)),
)

# a cube put under a group with the parent command, its world placement kept: the group's Rotate and Scale; the
# cube's Rotate 'set' to 10 20 40 after, 'left' as the command made it, or the cube 'turned before' to 10 20 40;
# 'world' xform -ws -ro or 'turn' rotate -r; the values; Rotate after
PARENTED = (
    ((20, 30, 90), (1, 2, 3), 'set', 'world', (0, 0, 0), (30.0, -20.0, -90.0)),
    ((20, 30, 90), (1, 2, 3), 'set', 'turn', (0, 30, 0), (35.2065, 41.0047, 53.1679)),
    ((20, 30, 90), (1, 2, 3), 'left', 'world', (0, 0, 0), (30.0, -20.0, -90.0)),
    ((0, 0, 90), (1, 2, 3), 'turned before', 'world', (10, 20, 30), (10.0, 20.0, -60.0)),
    ((20, 30, 90), (-1, 1, 1), 'set', 'world', (0, 0, 0), (-150.0, 20.0, -90.0)),
)


SCRIPT_TURN = {k: v for k, v in BOTH.items() if "Status Line" not in k}


def _turn_entries(turn, own=False):
    """The entries of a relative turn; one of 0 0 0 can only be given by a script command."""
    if own:
        return OWN_BOTH
    return BOTH if any(turn) else SCRIPT_TURN


def test_one_turn_past_half_a_turn_adds():
    """A turn about one axis that changes no other value adds what was given, past half a turn and past whole
    turns: 0 0 0 turned by 0 0 270 reads 0 0 270, by 0 0 720 it reads 0 0 720."""
    bad = []
    for start, turn, own, want in ONE_TURN:
        _check(_cube_at(start), _turn_entries(turn, own), want, turn, bad)
    assert not bad, bad


def test_turns_one_after_the_other_go_on_adding():
    """Three turns of 0 0 200 read 0 0 200, 400, 600; 0 0 180 and then 0 0 -180 read 0 0 180 and 0 0 0."""
    bad = []
    for start, turns, wants in TURNS_IN_A_ROW:
        for label, entry in BOTH.items():
            _line("turns one after the other", label)
            _clean()
            _cube_at(start)()
            for n, (turn, want) in enumerate(zip(turns, wants)):
                entry("pCube1", turn)
                if not _near(_rotate("pCube1"), want):
                    bad.append((start, label, n, _rotate("pCube1"), want))
                    break
    assert not bad, bad


def test_turns_from_values_with_two_axes_lined_up():
    """From Rotate 0 90 20 (Rotate Order xyz) a turn of 0 0 45 reads -65 90 0 and a turn of 0 0 0 reads -20 90 0:
    the last axis of the order reads 0, or the whole turn nearest its old value (0 90 200 turned by 0 0 45 reads
    115 90 360). Rotate Order zxy has X in the middle: 90 20 0 turned by 0 0 0 reads 90 0 -20."""
    bad = []
    for order, start, what, values, want in LINED_UP:
        entries = WORLD_VALUE if what == 'world' else _turn_entries(values, what == 'own')
        _check(_cube_at(start, order), entries, want, values, bad)
    assert not bad, bad


def test_ordinary_turns_in_two_rotate_orders():
    bad = []
    for start, turn, xyz, zxy in ORDINARY_TURNS:
        for order, want in ((0, xyz), (2, zxy)):
            _check(_cube_at(start, order), BOTH, want, turn, bad)
    assert not bad, bad


def test_turns_on_joints_and_about_the_own_axes():
    bad = []
    for order, start, turn, want, own in TURNS_ON_JOINTS_AND_OWN_AXES:
        _check(_joint_at(start, order), BOTH, want, turn, bad)
        _check(_cube_at(start, order), OWN_BOTH, own, turn, bad)
    assert not bad, bad


def test_turns_whose_two_readings_part():
    """Rotate 132 68 165 turned by -75 0 0 reads 50.2235 160.5111 67.4287: of the two ways to write the new
    rotation the one nearest 57 68 165, the old values plus the turn."""
    bad = []
    for order, start, turn, want in TURNS_THAT_PART_THE_READINGS:
        _check(_cube_at(start, order), BOTH, want, turn, bad)
    assert not bad, bad


def test_world_values_in_every_rotate_order():
    """``xform -ws -ro`` with nothing turned above the node writes the smaller numbers: 10 400 30 reads 10 40 30,
    10 -200 30 reads 10 160 30, 10 -100 30 reads 10 260 30 where Y is the middle axis of the Rotate Order and
    10 -100 30 where it is not. The node's Rotate before changes nothing, and a joint reads the same."""
    bad = []
    for values, wants in WORLD_VALUES:
        for order, want in wants.items():
            _check(_cube_at(START, order), WORLD_VALUE, want, values, bad)
    for order in (0, 2):
        for values, want in (((10, 400, 30), (10.0, 40.0, 30.0)), ((10, -200, 30), (10.0, 160.0, 30.0))):
            for scene in (_cube_at((0, 0, 0), order), _cube_at((300, 300, 300), order),
                          _cube_under((0, 0, 0), order=order), _joint_at(START, order, joint="joint1")):
                _check(scene, WORLD_VALUE, want, values, bad)
    for order, values, want in WORLD_VALUES_UNDER_Z_90:
        _check(_cube_under((0, 0, 90), order=order), WORLD_VALUE, want, values, bad)
    assert not bad, bad


def test_a_world_rotation_under_a_mirrored_parent():
    """Under a group turned 20 30 90 with Scale -1 1 1 the world rotation 0 0 0 reads -150 20 -90, with Scale 1 -1 1
    it reads -150 20 90. The cube's Rotate before changes nothing."""
    bad = []
    for group, scale, values, want in MIRRORED:
        for start in (START, (170, 160, -150)):
            _check(_cube_in_groups((group, scale), start=start), WORLD_VALUE, want, values, bad)
    for scale, start, want in MIRRORED_WORLD_TURN:
        _check(_cube_in_groups(((20, 30, 90), scale), start=start), WORLD_AXES, want, (0, 30, 0), bad)
    assert not bad, bad


def test_a_turn_about_the_worlds_axes_under_a_scaled_parent():
    """``xform -r -ws -ro`` leaves a parent's scale out: under a group turned 0 0 90, Rotate 0 0 0 turned by 0 30 0
    reads 30 0 0 whatever the group's Scale."""
    bad = []
    for group, scale, start, turn, want in SCALED_WORLD_TURN:
        _check(_cube_in_groups((group, scale), start=start), WORLD_AXES, want, turn, bad)
    assert not bad, bad


def _parented(group, scale, how):
    def scene():
        g = _group(group)
        g.scale = scale
        a = _cube()
        if how == 'turned before':
            a.rotation_euler = [math.radians(v) for v in START]
        bpy.context.view_layer.update()
        cmds.parent("pCube1", "group1")
        _pick(a)
        if how == 'set':
            _set("pCube1", START)
        return ["pCube1"]
    scene.__name__ = f"cube put under group {group} scale {scale}, Rotate {how}"
    scene.kind = "cube put under a scaled group"
    return scene


def test_a_cube_put_under_a_scaled_turned_group():
    """The parent command keeps the cube's world placement, so under a group turned 20 30 90 with Scale 1 2 3 the
    cube is skewed. The skew is no turn above its Rotate values: ``xform -ws -ro 0 0 0`` reads 30 -20 -90 as under
    the group with no scale, and ``rotate -r 0 30 0`` from 10 20 40 reads 35.2065 41.0047 53.1679."""
    bad = []
    for group, scale, how, what, values, want in PARENTED:
        _check(_parented(group, scale, how), WORLD_VALUE if what == 'world' else BOTH, want, values, bad)
    assert not bad, bad


# --- the lists -------------------------------------------------------------------------------------------------------

def test_every_line_is_listed_once_and_every_listed_line_runs():
    """Runs last: the three lists do not overlap, every line of KIT_RULE says what the kit does, every entry of OPEN
    has a line, and no list names a line the tests above did not run."""
    rule = _kit_rule_lines()
    assert not BY_THE_RULE & set(rule), sorted(BY_THE_RULE & set(rule))
    assert not (BY_THE_RULE | set(rule)) & set(OPEN_LINES), sorted((BY_THE_RULE | set(rule)) & set(OPEN_LINES))
    assert all(KIT_RULE.values())
    assert set(OPEN_LINES.values()) == set(OPEN), set(OPEN) ^ set(OPEN_LINES.values())
    listed = BY_THE_RULE | set(rule) | set(OPEN_LINES)
    assert _RAN == listed, (sorted(listed - _RAN), sorted(_RAN - listed))
