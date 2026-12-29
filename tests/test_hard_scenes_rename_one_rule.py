"""Rename in the hard scenes, through every entry: the Channel Box name field, the Attribute Editor name field, the
Status Line input, the Outliner row and the script command rename (on the picked node and on a named one). Scenes:
one node, several nodes picked (in every pick order, some of them hidden, under a parent), a node under a parent,
joints (a child and a root joint in Pose mode, two joints picked, a joint in skeleton Edit mode), a name that a node
of another kind or under another parent has.

Every line (scene, typed name, entry) the tests run has one of three marks: ``BY_THE_RULE``, ``KIT_RULE`` (the kit's
own rule, with its reason) or ``OPEN_LINES`` (a known limit: ``OPEN`` says what the kit gives, and a test holds it). A
line with no mark fails.
``SCENES_NOT_USED`` gives the reason for each hard scene that is not run here.

The name fields and the script command push no undo step of the kit's own."""
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
il = import_module(kit.MODULE + ".ui.input_line")
dag = import_module(kit.MODULE + ".operators.dag")
tree_edit = import_module(kit.MODULE + ".ui.outliner_tree_edit")
pick_order = import_module(kit.MODULE + ".operators.pick_order")

# Known limits, held as the kit has them: a test below holds each one as it is now, so a change to it shows.
OPEN = {
    "the pick order of three joints of one skeleton / Status Line":
        "several picked joints of one skeleton are renamed in the skeleton's order with the lead last (Blender keeps "
        "no pick order among them).",
    "an object and a name used under another parent":
        "Blender keeps one name per object in a file, so an object renamed to a name an object under another "
        "parent has gets the next number (the Status Line input gives a node under a parent a number of its own).",
    "a joint and a name another joint of its skeleton has":
        "Blender keeps one name per joint in a skeleton, so a joint renamed to the name of a joint above or below it "
        "gets the next number (joint1 -> joint2 gives joint4, joint2 -> joint3 gives joint4), or keeps its name when "
        "that is the next number (joint3 -> joint2 stays joint3); the Status Line input does so for a root joint.",
    "a joint and an object picked together / Status Line":
        "the Status Line input renames only the picked joints.",
    "after a refused name / Status Line":
        "after a name it refuses the Status Line field shows the lead's name again, and typing it leaves one undo step "
        "that changes nothing (Blender's text field adds it; tests/gui/gui_status_line_picked.py holds that part).",
    "skeleton Edit mode / name fields":
        "in skeleton Edit mode the Channel Box and Attribute Editor name fields rename the skeleton object; the "
        "Outliner row, the Status Line input and the script command rename the picked joint. In that mode neither "
        "panel draws its name field: the Channel Box shows the picked joint's name as plain text above its "
        "Translate fields, the Attribute Editor only two lines of guidance text, so the name fields are reached "
        "there through their properties alone.",
}

# --- the mark of every line ---------------------------------------------------------------------------------------------
# A line is "scene / typed name / entry". The scenes: one, under_a_parent, child_joint, root_joint, two_joints and
# edit_mode_joint are the functions below; "three, picked 3 1 2" is pCube1, pCube2 and pCube3 picked in that order;
# "crowd, joint2" is the joint2 of the scene _crowd.
FIELDS = ("Channel Box", "Attribute Editor")
COMMAND = ("rename", "rename (named)")
INPUT = ("Status Line input", "Status Line field")
EVERY = FIELDS + ("Status Line input", "Outliner") + COMMAND


def _lines(table):
    return {f"{row} / {entry}" for row, entries in table.items() for entry in entries}


# The names of the rules in the tests below.
BY_THE_RULE = _lines({
    "one / box": EVERY,
    "one / my-box 1": EVERY,
    "one / box#": EVERY,
    "one / #box": ("Status Line input",),
    "one / box##": ("Status Line input",),
    "one / box#a": ("Status Line input",),
    "one / top": EVERY,
    "under_a_parent / box": EVERY,
    "under_a_parent / pCube2": ("Status Line input",),
    "child_joint / box": EVERY,
    "child_joint / my-box 1": EVERY,
    "child_joint / box#": EVERY,
    "root_joint / box": EVERY,
    "script rename / a joint that is not picked": ("rename (named)",),
    "script rename / a name with no usable character": ("rename (named)",),
    "three, picked 1 2 3 / box#": INPUT,
    "three under group1, picked 1 2 3 / box": INPUT,
    "three under group1, picked 3 1 2 / box": INPUT,
    "three under group1, picked 1 2 3 / pCube7": INPUT,
    "three under group1 and pCube5, picked 1 5 2 / box": INPUT,
    "three, picked 1 2 3 / box": INPUT + ("rename", "the field's text afterwards"),
    "three, picked 3 1 2 / box": INPUT + ("rename",),
    "three, picked 2 3 1 / box": INPUT + ("rename",),
    "three, picked 1 2 3 / box5": INPUT,
    "three, picked 1 2 3 / pCube7": INPUT,
    "three, picked 1 2 3 / pCube2": INPUT + ("rename",),
    "three, pCube2 hidden, picked 1 2 / box": INPUT + ("rename",),
    "three, pCube2 hidden, picked 2 1 / box": INPUT + ("rename",),
    "four, pCube2 and pCube3 hidden, picked 1 2 3 4 / box": INPUT,
    "four, pCube2 and pCube3 hidden, picked 4 3 2 1 / box": INPUT,
    "four, pCube2 and pCube3 hidden, picked 3 1 4 2 / box": INPUT,
    "four, pCube1 and pCube3 hidden, picked 1 2 3 4 / box": INPUT,
    "four, pCube1 and pCube3 hidden, picked 4 3 2 1 / box": INPUT,
    "four, pCube1 and pCube3 hidden, picked 3 1 4 2 / box": INPUT,
    "four, pCube2 hidden, picked 1 2 3 4 / box": INPUT,
    "four, pCube2 hidden, picked 4 3 2 1 / box": INPUT,
    "four, pCube2 hidden, picked 3 1 4 2 / box": INPUT,
    "four, all hidden, picked 1 2 3 4 / box": INPUT,
    "four, all hidden, picked 4 3 2 1 / box": INPUT,
    "four, all hidden, picked 3 1 4 2 / box": INPUT,
    "several / box": FIELDS + ("Outliner",) + COMMAND,
    "two_joints / box": EVERY + ("Status Line field",),
    "crowd, joint1 / pCube9": EVERY,
    "crowd, joint1 / top": EVERY,
    "crowd, joint1 / jB1": EVERY,
    "crowd, pCube1 / joint1": EVERY,
    "crowd, pCube1 / joint1, the shape": EVERY,
    "crowd, pCube1 / pCube9": EVERY,
    "crowd, pCube1 / joint3": EVERY,
    "crowd, joint2 / pCube9": EVERY,
    "crowd, joint2 / pCube8": EVERY,
    "crowd, joint2 / top": EVERY,
    "crowd, joint2 / jB2": EVERY,
    "crowd, joint2 / joint3": ("Status Line input",),
    "crowd, joint3 / jB1": EVERY,
    "crowd, joint3 / joint2": ("Status Line input",),
    "two groups, picked 2 3 / box": INPUT,
    "two groups, picked 1 / box": INPUT,
    "two groups, picked 1 2 3 4 / box": INPUT,
    "two groups, picked 5 1 2 / box": INPUT,
    "two groups, picked 4 5 / box": INPUT,
    "two groups, picked grp 1 2 / box": INPUT,
    "two groups, picked 1 2 3 / item5": INPUT,
    "two groups, picked 1 2 3 / pCube2": INPUT,
    "two groups, picked 1 2 3 / pCube5": INPUT,
    "two groups, picked 1 2 3 / grp": INPUT,
    "two groups, box at the top level, picked 1 2 3 / box": INPUT,
    "two groups, box under grp2, picked 1 2 3 / box": INPUT,
    "two groups, box under grp, picked 1 2 3 / box": INPUT,
    "two groups, box1 under grp, picked 1 2 3 / box": INPUT,
    "two skeletons, picked joint2 joint3 / j5": INPUT,
    "two skeletons, picked joint2 joint3 / box": INPUT,
    "two skeletons, picked joint1 joint2 joint3 in the skeleton's order / j5": INPUT,
    "two skeletons, picked joint2 jX / j5": INPUT,
    "two skeletons, picked joint2 jX / box": INPUT,
    "two skeletons, picked joint2 jB2 / box": INPUT,
    "two skeletons, picked joint1 jB1 / j5": INPUT,
    "two skeletons, picked joint1 jB1 / box": INPUT,
    "two skeletons, picked joint2 / jX": INPUT,
    "two skeletons, picked jX / joint2": INPUT,
    "two skeletons, picked joint3 / jX": INPUT,
    "two skeletons, pCube9_1 too, picked joint2 / pCube9": INPUT,
})

_EDIT_MODE = "in skeleton Edit mode the entry renames the picked joint as in Pose mode; the kit's own rule"
# Lines that follow the kit's own rule: "scene / typed name / entry, entry" -> what the kit does. The list may only get
# shorter.
KIT_RULE = {
    "one / my box / Status Line input":
        "the Status Line input reads a space as an underscore; the kit's own rule",
    "one / 1box / Status Line input":
        "a name that starts with a digit is refused, like one with a character a name cannot hold; the kit's own rule",
    "one / \u00e9a / Status Line input":
        "a letter with an accent is refused, like any other character a name cannot hold; the kit's own rule",
    "under_a_parent / box5 / Status Line input":
        "one node under a parent picked alone takes a free name that ends in a digit as typed; the kit's own rule",
    "child_joint / j5 / Status Line input":
        "one joint below another joint picked alone takes a free name that ends in a digit as typed; the kit's own "
        "rule",
    "under_a_parent / pCube1 / Status Line input":
        "one node under a parent picked alone keeps its name when that name is typed; the kit's own rule",
    "two groups, box5 under grp2, picked 1 / box / Status Line input, Status Line field":
        "the number is one more than the highest one in the file, also a number under another parent; the kit's own "
        "rule",
    "two groups, picked 5 1 / pCube1 / Status Line input, Status Line field":
        "the top-level node takes the name the node under a parent had, which gets a number of its own; the kit's own "
        "rule",
    "two skeletons, pCube9_5 too, picked joint2 / pCube9 / Status Line input, Status Line field":
        "the number after the underscore is one more than the highest one in the file; the kit's own rule",
    "two skeletons, picked joint1 joint2 joint3 in the skeleton's order / joint2 / Status Line input, Status Line "
    "field":
        "the root joint takes the name joint2 had, which gets a number of its own; the kit's own rule",
    "two skeletons, joint1's skeleton under grp, picked joint1 / box / Status Line input, Status Line field":
        "a root joint whose skeleton is under a group has a parent, so it gets a number; the kit's own rule",
    "two skeletons, joint1's skeleton under grp, its object picked / box / Status Line input, Status Line field":
        "the skeleton object under a group is numbered like any other node under a parent; the kit's own rule",
    "three, pCube2 hidden, picked 1 2 3 / box / Status Line input, Status Line field":
        "three picked, the hidden one picked second: renamed in pick order as with four picked; the kit's own rule",
    "three, pCube2 hidden, picked 3 2 1 / box / Status Line input, Status Line field":
        "three picked, the hidden one picked second: renamed in pick order as with four picked; the kit's own rule",
    "three, pCube2 hidden, picked 1 2 3 / box / rename":
        "the script command renames the first pick when the hidden one is picked second of three; the kit's own rule",
    "three, pCube2 hidden, picked 3 2 1 / box / rename":
        "the script command renames the first pick when the hidden one is picked second of three; the kit's own rule",
    "four, pCube2 and pCube3 hidden, picked 3 1 4 2 / box / rename":
        "the script command renames the first pick, the hidden pCube3, by the pick order the Status Line input "
        "follows; the kit's own rule",
    "four, pCube2 hidden, picked 1 2 3 / box / Status Line input, Status Line field":
        "three of four nodes picked, the second one hidden: renamed in pick order like four picked; the kit's own rule",
    "four, picked 3 1 4 2, then pCube2 and pCube3 hidden by Visibility off / box / Status Line input, Status Line "
    "field":
        "nodes hidden while picked (Visibility off from the script command) keep the place they were picked at; the "
        "kit's own rule",
    "four, picked 3 1 4 2, then all hidden by Toggle Visibility / box / Status Line input, Status Line field":
        "nodes hidden while picked (Toggle Visibility) keep the place they were picked at; the kit's own rule",
    "four, pCube2 and pCube3 hidden, picked one after the other 3 1 4 2 / box / Status Line input, Status Line "
    "field":
        "nodes added to the picked ones one at a time (select -add), hidden ones among them, are renamed in that "
        "order; the kit's own rule",
    "crowd, joint1 / pCube8 / Channel Box, Attribute Editor, Status Line input, Outliner, rename, rename (named)":
        "a root joint takes a name that is only used under another parent, as a mesh next to it does; the kit's own "
        "rule",
    "crowd, joint1 in skeleton Edit mode / pCube9 / Status Line input, Outliner, rename, rename (named)": _EDIT_MODE,
    "crowd, joint1 in skeleton Edit mode / top / Status Line input, Outliner, rename, rename (named)": _EDIT_MODE,
    "crowd, joint1 in skeleton Edit mode / jB1 / Status Line input, Outliner, rename, rename (named)": _EDIT_MODE,
    "crowd, joint1 in skeleton Edit mode / pCube8 / Status Line input, Outliner, rename, rename (named)": _EDIT_MODE,
    "crowd, joint2 in skeleton Edit mode / pCube9 / Status Line input, Outliner, rename, rename (named)": _EDIT_MODE,
    "crowd, joint2 in skeleton Edit mode / pCube8 / Status Line input, Outliner, rename, rename (named)": _EDIT_MODE,
    "crowd, joint2 in skeleton Edit mode / top / Status Line input, Outliner, rename, rename (named)": _EDIT_MODE,
    "crowd, joint2 in skeleton Edit mode / jB2 / Status Line input, Outliner, rename, rename (named)": _EDIT_MODE,
    "crowd, joint3 in skeleton Edit mode / jB1 / Status Line input, Outliner, rename, rename (named)": _EDIT_MODE,
}


# Hidden picks picked another way (one select of a list, one at a time, hidden after the pick), in another order or
# with three cubes, and the script command with hidden picks: the kit's own rule.
_HIDDEN_PICKS = (
    "three, picked 1 2 3, then pCube2 hidden by Visibility off",
    "three, picked 3 2 1, then pCube2 hidden by Visibility off",
    "three, pCube2 hidden, picked 1 2 3 by one select",
    "three, pCube2 hidden, picked 3 2 1 by one select",
    "three, pCube2 hidden, picked one after the other 1 2 3",
    "three, pCube2 hidden, picked one after the other 3 2 1",
    "four, picked 3 1 4 2, then all hidden by Visibility off",
    "four, all hidden, picked 3 1 4 2 by one select",
    "four, picked 1 2 3 4, then pCube2 and pCube3 hidden by Visibility off",
    "four, picked 2 1 4 3, then pCube2 and pCube3 hidden by Visibility off",
    "four, picked 3 1 2 4, then pCube2 and pCube3 hidden by Visibility off",
    "four, picked 4 3 2 1, then pCube2 and pCube3 hidden by Visibility off",
    "four, pCube2 and pCube3 hidden, picked 2 1 4 3",
    "four, pCube2 and pCube3 hidden, picked 3 1 2 4",
    "four, pCube2 and pCube3 hidden, picked 1 2 3 4 by one select",
    "four, pCube2 and pCube3 hidden, picked 2 1 4 3 by one select",
    "four, pCube2 and pCube3 hidden, picked 3 1 2 4 by one select",
    "four, pCube2 and pCube3 hidden, picked 4 3 2 1 by one select",
    "four, pCube2 and pCube3 hidden, picked one after the other 1 2 3 4",
    "four, pCube2 and pCube3 hidden, picked one after the other 2 1 4 3",
    "four, pCube2 and pCube3 hidden, picked one after the other 3 1 2 4",
    "four, pCube2 and pCube3 hidden, picked one after the other 4 3 2 1",
)
_HIDDEN_PICKS_RENAME = (
    "four, all hidden, picked 3 1 4 2",
    "four, pCube2 and pCube3 hidden, picked 1 2 3 4",
    "four, pCube2 and pCube3 hidden, picked 4 3 2 1",
    "four, pCube2 hidden, picked 1 2 3",
)
KIT_RULE.update({f"{row} / box / Status Line input, Status Line field, rename":
                 "nodes hidden while picked are renamed in the order they were picked in; the kit's own rule"
                 for row in _HIDDEN_PICKS})
KIT_RULE.update({f"{row} / box / rename":
                 "the script command renames the first pick, by the pick order the Status Line input follows; the "
                 "kit's own rule"
                 for row in _HIDDEN_PICKS_RENAME})

KIT_RULE["four, pCube2 and pCube3 hidden, picked 3 1 4 2, then 1 2 3 4, Undo / box / Status Line input, "
         "Status Line field"] = (
    "after an Undo the kit does not know where hidden nodes were picked; the kit's own rule")


for _text in ("top", "jB1", "jB2", "jX", "joint2", "joint3"):
    KIT_RULE[f"two skeletons, picked joint1 jB1 / {_text} / Status Line input, Status Line field"] = (
        "two root joints are renamed one after the other like two meshes at the top level: a name used only under "
        "another parent is free, a name of the same level gets the next number; the kit's own rule")
KIT_RULE["two skeletons, pCube8 under a group too, picked joint1 jB1 / pCube8 / Status Line input, Status Line "
         "field"] = ("the first root joint takes the name used only under a group, the second gets the next "
                     "number; the kit's own rule")
for _text in ("pCube9", "pCube1", "grp"):
    KIT_RULE[f"two skeletons, joint1's skeleton under grp, picked joint1 / {_text} / Outliner"] = (
        "a root joint whose skeleton is under a group takes a name that no node next to it has, as a joint below "
        "another joint does; the kit's own rule")


def _kit_rule_lines():
    out = {}
    for key, why in KIT_RULE.items():
        row, entries = key.rsplit(" / ", 1)
        for entry in entries.split(", "):
            out[f"{row} / {entry}"] = why
    return out


# Lines that are known limits -> the entry of OPEN that says what the kit does.
OPEN_LINES = {line: key for key, table in {
    "the pick order of three joints of one skeleton / Status Line": {
        "two skeletons, picked joint3 joint2 joint1 / box": INPUT,
    },
    "an object and a name used under another parent": {
        "under_a_parent / pCube2": FIELDS + ("Outliner",) + COMMAND,
        "crowd, pCube1 / pCube8": EVERY,
    },
    "a joint and a name another joint of its skeleton has": {
        "root_joint / joint2": EVERY,
        "crowd, joint2 / joint3": FIELDS + ("Outliner",) + COMMAND,
        "crowd, joint3 / joint2": FIELDS + ("Outliner",) + COMMAND,
        "script rename / a joint of its own skeleton's name, nothing picked": ("rename (named)",),
    },
    "a joint and an object picked together / Status Line": {"joint2 and pCube1 picked / box": INPUT},
    "after a refused name / Status Line": {"one / my-box 1, the field's text afterwards": ("Status Line field",)},
    "skeleton Edit mode / name fields": {"edit_mode_joint / box": EVERY},
}.items() for line in _lines(table)}

_RAN = set()


def _line(*parts):
    """Every line a test runs passes here: it has to carry one of the three marks."""
    name = " / ".join(parts)
    assert name in BY_THE_RULE or name in _kit_rule_lines() or name in OPEN_LINES, ("a line with no mark", name)
    _RAN.add(name)


def _clean():
    if bpy.context.object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for coll in (bpy.data.armatures, bpy.data.meshes):
        for d in list(coll):
            coll.remove(d)


def _cube(name="pCube1"):
    ob = bpy.data.objects.new(name, bpy.data.meshes.new(name.replace("pCube", "pCubeShape")))
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _pick(*obs):
    """Pick ``obs`` in this order: the first pick first, the last one the lead."""
    dag.set_picked(bpy.context, list(obs))
    bpy.context.view_layer.objects.active = obs[-1]
    bpy.context.view_layer.update()
    pick_order.set_order(bpy.context, [ob for ob in obs if ob.select_get()])


# --- scenes -----------------------------------------------------------------------------------------------------------

def one():
    _pick(_cube())


def several():
    _pick(_cube(), _cube("pCube2"), _cube("pCube3"))        # the lead: pCube3


def under_a_parent():
    _cube("pCube2")
    a = _cube()
    cmds.parent("pCube1", "pCube2")
    _pick(a)


def _chain(pick, edit=False):
    cmds.select(clear=True)
    for p in ((1, 2, 3), (1, 5, 3), (1, 8, 5)):
        cmds.joint(p=p)
    arm = bpy.context.object
    bpy.context.view_layer.objects.active = arm
    if bpy.context.mode != 'POSE':
        bpy.ops.object.mode_set(mode='POSE')
    for pb in arm.pose.bones:
        cb.set_bone_selected(pb, pb.name in pick)
    arm.data.bones.active = arm.data.bones[pick[-1]]
    if edit:
        bpy.ops.object.mode_set(mode='EDIT')
        for eb in arm.data.edit_bones:
            eb.select = eb.select_head = eb.select_tail = eb.name in pick
        arm.data.edit_bones.active = arm.data.edit_bones[pick[-1]]
    return arm


def child_joint():
    _chain(["joint2"])


def root_joint():
    _chain(["joint1"])


def two_joints():
    _chain(["joint3", "joint2"])        # the lead: joint2


def edit_mode_joint():
    _chain(["joint2"], edit=True)


def joint_and_object():
    _cube("pCube9")
    _chain(["joint2"])


# --- entries ----------------------------------------------------------------------------------------------------------

def _lead_row():
    """The Outliner row of the lead: (kind, object, joint)."""
    context = bpy.context
    arm = context.object
    if context.mode == 'EDIT_ARMATURE':
        return ('JOINT', arm.name, arm.data.edit_bones.active.name)
    lead = cb.lead(context)
    if cb.is_bone(lead):
        return ('JOINT', lead.id_data.name, lead.name)
    return ('OBJECT', lead.name, None)


def _by_channel_box(text):
    bpy.context.scene.allset_cb.lead_name = text


def _by_attribute_editor(text):
    bpy.context.scene.allset_cb.ae_name = text


def _by_input(text):
    il.rename(bpy.context, text)


def _by_outliner(text):
    tree_edit.rename(_lead_row(), text)


def _by_command(text):
    cmds.rename(text)


def _by_command_named(text):
    row = _lead_row()
    cmds.rename(row[2] or row[1], text)


ENTRIES = {"Channel Box": _by_channel_box, "Attribute Editor": _by_attribute_editor, "Status Line input": _by_input,
           "Outliner": _by_outliner, "rename": _by_command, "rename (named)": _by_command_named}
ONE_NODE = [n for n in ENTRIES if n != "Status Line input"]


def _names():
    """Every transform with its shape name; a skeleton with its joint names."""
    if bpy.context.mode == 'EDIT_ARMATURE':
        bpy.ops.object.mode_set(mode='POSE')
    out = {}
    for ob in bpy.data.objects:
        out[ob.name] = [b.name for b in ob.data.bones] if ob.type == 'ARMATURE' else ob.data.name
    return out


def _run(scene, entry, text):
    _clean()
    scene()
    ENTRIES[entry](text)
    return _names()


JOINTS = "skeleton1"
ONE_AS_IT_WAS = {"pCube1": "pCubeShape1"}
CHAIN_AS_IT_WAS = {JOINTS: ["joint1", "joint2", "joint3"]}
# (scene, typed text, the names afterwards, the same for the Status Line input where it gives another name)
ONE_NODE_CASES = [
    (one, "box", {"box": "boxShape"}, None),
    (one, "my-box 1", {"my_box_1": "my_box_Shape1"}, ONE_AS_IT_WAS),
    (one, "box#", {"box1": "boxShape1"}, ONE_AS_IT_WAS),
    (one, "top", {"top1": "topShape1"}, None),
    (under_a_parent, "box", {"box": "boxShape", "pCube2": "pCubeShape2"},
     {"box1": "boxShape1", "pCube2": "pCubeShape2"}),
    (under_a_parent, "pCube2", {"pCube3": "pCubeShape3", "pCube2": "pCubeShape2"},
     {"pCube2_1": "pCube2_Shape1", "pCube2": "pCubeShape2"}),
    (child_joint, "box", {JOINTS: ["joint1", "box", "joint3"]}, {JOINTS: ["joint1", "box1", "joint3"]}),
    (child_joint, "my-box 1", {JOINTS: ["joint1", "my_box_1", "joint3"]}, CHAIN_AS_IT_WAS),
    (child_joint, "box#", {JOINTS: ["joint1", "box1", "joint3"]}, CHAIN_AS_IT_WAS),
    (root_joint, "box", {JOINTS: ["box", "joint2", "joint3"]}, None),
    (root_joint, "joint2", {JOINTS: ["joint4", "joint2", "joint3"]}, None),
]


def test_one_node_renamed_from_every_entry():
    """Every entry gives one node the same name, but for the Status Line input: like Maya it refuses a name with a
    character a name cannot hold, # too, and gives a node under a parent a number of its own."""
    for scene, text, want, status_line in ONE_NODE_CASES:
        for entry in ENTRIES:
            _line(scene.__name__, text, entry)
            got = _run(scene, entry, text)
            expected = status_line if entry == "Status Line input" and status_line else want
            assert got == expected, (scene.__name__, text, entry, got)


def test_status_line_refuses_what_is_not_a_name():
    """The Status Line input renames nothing and says why, with one node or several picked; a space is read as an
    underscore."""
    notices = import_module(kit.MODULE + ".ui.notices")
    for text in ("my-box 1", "box#", "#box", "box##", "box#a", "1box", "\u00e9a"):
        _line("one", text, "Status Line input")
        assert _run(one, "Status Line input", text) == ONE_AS_IT_WAS, text
        assert f'"{text}" is not a name' in notices.current(), (text, notices.current())
    _line("one", "my box", "Status Line input")
    assert _run(one, "Status Line input", "my box") == {"my_box": "my_boxShape"}
    for entry, run in STATUS_LINE.items():
        _line("three, picked 1 2 3", "box#", entry)
        _clean()
        _three(1, 2, 3)()
        run("box#")
        assert _now() == (["pCube1", "pCube2", "pCube3"], ["pCubeShape1", "pCubeShape2", "pCubeShape3"]), entry
    bpy.context.scene.allset_input.mode = 'ABS'


def test_status_line_one_node_under_a_parent_keeps_a_free_name_with_a_number():
    """The kit's own rule (``KIT_RULE``): picked alone, the node takes a free name that ends in a digit as typed,
    and typing its own name changes nothing."""
    for scene, text, want in ((under_a_parent, "box5", {"box5": "boxShape5", "pCube2": "pCubeShape2"}),
                              (under_a_parent, "pCube1", {"pCube1": "pCubeShape1", "pCube2": "pCubeShape2"}),
                              (child_joint, "j5", {JOINTS: ["joint1", "j5", "joint3"]})):
        _line(scene.__name__, text, "Status Line input")
        got = _run(scene, "Status Line input", text)
        assert got == want, (scene.__name__, text, got)


def test_script_rename_reaches_a_joint_by_name():
    """rename joint3 box with another joint picked, and with nothing picked in Object mode."""
    _line("script rename", "a joint that is not picked", "rename (named)")
    _line("script rename", "a joint of its own skeleton's name, nothing picked", "rename (named)")
    _line("script rename", "a name with no usable character", "rename (named)")
    _clean()
    child_joint()
    assert cmds.rename("joint3", "box") == "box"
    assert _names() == {JOINTS: ["joint1", "joint2", "box"]}
    bpy.ops.object.mode_set(mode='OBJECT')
    cmds.select(clear=True)
    assert cmds.rename("joint1", "joint2") == "joint3"       # a taken joint name: the next number
    assert _names() == {JOINTS: ["joint3", "joint2", "box"]}
    try:
        cmds.rename("joint2", "1")
    except RuntimeError as error:
        assert "no legal characters" in str(error), error
    else:
        raise AssertionError("a name with no usable character must raise")


# --- several nodes picked -----------------------------------------------------------------------------------------------

def _three(*order, hide=()):
    """pCube1, pCube2 and pCube3 picked in ``order`` (the last one is the lead); the ones in ``hide`` hidden."""
    def scene():
        cubes = {n: _cube(f"pCube{n}") for n in (1, 2, 3)}
        for n, ob in cubes.items():
            ob["was"] = n
        for n in hide:
            cubes[n].hide_viewport = True
        bpy.context.view_layer.update()
        _pick(*(cubes[n] for n in order))
    return scene


def _now():
    """What pCube1, pCube2 and pCube3 are called now, with their shapes."""
    obs = sorted(bpy.data.objects, key=lambda ob: ob["was"])
    return [ob.name for ob in obs], [ob.data.name for ob in obs]


def _field(text):
    """The Status Line field itself: the mode button on Rename, the name typed (Enter)."""
    inp = bpy.context.scene.allset_input
    inp.mode = 'RENAME'
    inp.text = text


STATUS_LINE = {"Status Line input": _by_input, "Status Line field": _field}


def _order(order):
    return " ".join(str(n) for n in order)


def test_status_line_renames_several_in_pick_order():
    """Like Maya: the first pick takes the typed name, each next pick the next free number, so the lead (picked
    last) gets the highest; a name one of them has goes to each in turn the same way."""
    cases = [
        ((1, 2, 3), "box", ["box", "box1", "box2"], ["boxShape", "boxShape1", "boxShape2"]),
        ((3, 1, 2), "box", ["box1", "box2", "box"], ["boxShape1", "boxShape2", "boxShape"]),
        ((2, 3, 1), "box", ["box2", "box", "box1"], ["boxShape2", "boxShape", "boxShape1"]),
        ((1, 2, 3), "box5", ["box5", "box6", "box7"], ["boxShape5", "boxShape6", "boxShape7"]),
        ((1, 2, 3), "pCube7", ["pCube7", "pCube8", "pCube9"], ["pCubeShape7", "pCubeShape8", "pCubeShape9"]),
        ((1, 2, 3), "pCube2", ["pCube4", "pCube2", "pCube5"], ["pCubeShape4", "pCubeShape2", "pCubeShape5"]),
    ]
    for order, text, names, shapes in cases:
        for entry, run in STATUS_LINE.items():
            _line(f"three, picked {_order(order)}", text, entry)
            _clean()
            _three(*order)()
            run(text)
            assert _now() == (names, shapes), (order, text, entry, _now())
    bpy.context.scene.allset_input.mode = 'ABS'


def test_status_line_shows_the_lead_after_renaming_several():
    """Like Maya, the field shows the lead's new name: box2 after box on pCube1, pCube2 and pCube3."""
    _line("three, picked 1 2 3", "box", "the field's text afterwards")
    _clean()
    _three(1, 2, 3)()
    _field("box")
    assert bpy.context.scene.allset_input.text == "box2", bpy.context.scene.allset_input.text
    bpy.context.scene.allset_input.mode = 'ABS'


def test_a_hidden_picked_node_is_renamed_too():
    """Like Maya: a node hidden while picked is renamed with the others, in pick order. The script command
    renames the first pick, also when that one is hidden. With the hidden pCube2 picked second of three, the same
    order is the kit's own rule (``KIT_RULE``)."""
    for order, names in (((1, 2), ["box", "box1", "pCube3"]), ((2, 1), ["box1", "box", "pCube3"])):
        for entry, run in STATUS_LINE.items():
            _line(f"three, pCube2 hidden, picked {_order(order)}", "box", entry)
            _clean()
            _three(*order, hide=(2,))()
            run("box")
            assert _now()[0] == names, (order, entry, _now())
    for order, names in (((1, 2), ["box", "pCube2", "pCube3"]), ((2, 1), ["pCube1", "box", "pCube3"])):
        _line(f"three, pCube2 hidden, picked {_order(order)}", "box", "rename")
        _clean()
        _three(*order, hide=(2,))()
        assert cmds.rename("box") == "box"
        assert _now()[0] == names, (order, _now())
    for order, names in (((1, 2, 3), ["box", "box1", "box2"]), ((3, 2, 1), ["box2", "box1", "box"])):
        for entry, run in STATUS_LINE.items():
            _line(f"three, pCube2 hidden, picked {_order(order)}", "box", entry)
            _clean()
            _three(*order, hide=(2,))()
            run("box")
            assert _now()[0] == names, (order, entry, _now())
    for order, names in (((1, 2, 3), ["box", "pCube2", "pCube3"]), ((3, 2, 1), ["pCube1", "pCube2", "box"])):
        _line(f"three, pCube2 hidden, picked {_order(order)}", "box", "rename")
        _clean()
        _three(*order, hide=(2,))()
        assert cmds.rename("box") == "box"
        assert _now()[0] == names, (order, _now())
    bpy.context.scene.allset_input.mode = 'ABS'


def test_script_rename_with_several_picked_renames_the_first_pick():
    """Like Maya: rename with no node named and several picked renames only the node picked first; a name another
    picked node has gives it the next number. In the last row pCube1 renamed to pCube2 becomes pCube4."""
    cases = [((1, 2, 3), "box", ["box", "pCube2", "pCube3"]), ((3, 1, 2), "box", ["pCube1", "pCube2", "box"]),
             ((2, 3, 1), "box", ["pCube1", "box", "pCube3"]), ((1, 2, 3), "pCube2", ["pCube4", "pCube2", "pCube3"])]
    for order, text, names in cases:
        _line(f"three, picked {_order(order)}", text, "rename")
        _clean()
        _three(*order)()
        assert cmds.rename(text) == names[order[0] - 1]
        assert _now()[0] == names, (order, text, _now())


def test_one_node_entries_rename_one_of_several():
    """Like Maya: the name fields rename the lead, the Outliner row and rename with a node named that node, rename
    with no node named the first pick; the same for two joints. (Blender keeps no pick order among the joints of one
    skeleton: the kit takes them in the skeleton's order with the lead last, so of joint2 and joint3 with joint2 the
    lead, the script command renames joint3.)"""
    for entry in ONE_NODE:
        _line("several", "box", entry)
        _line("two_joints", "box", entry)
        got = _run(several, entry, "box")
        want = {"pCube1": "pCubeShape1", "pCube2": "pCubeShape2", "box": "boxShape"}
        if entry == "rename":
            want = {"box": "boxShape", "pCube2": "pCubeShape2", "pCube3": "pCubeShape3"}
        assert got == want, (entry, got)
        got = _run(two_joints, entry, "box")
        want = ["joint1", "joint2", "box"] if entry == "rename" else ["joint1", "box", "joint3"]
        assert got == {JOINTS: want}, (entry, got)


def test_status_line_renames_two_child_joints():
    """Like Maya, a joint below another joint gets a number from the first pick on: joint3 and joint2 picked in that
    order are box1 and box2."""
    for entry, run in STATUS_LINE.items():
        _line("two_joints", "box", entry)
        _clean()
        two_joints()
        run("box")
        assert _names() == {JOINTS: ["joint1", "box2", "box1"]}, (entry, _names())
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.scene.allset_input.mode = 'ABS'


# --- a name that is already used ---------------------------------------------------------------------------------------

def _crowd(pick, edit=False):
    """The chain joint1 > joint2 > joint3, a second skeleton jB1 > jB2, the meshes pCube9 and pCube1 at the top
    level and pCube8 under group1. ``pick``: a joint of the chain, or pCube1."""
    def scene():
        cmds.select(clear=True)
        for p in ((6, 0, 0), (6, 3, 0)):
            cmds.joint(p=p)
        other = bpy.context.object
        for bone, name in zip(list(other.data.bones), ("jB1", "jB2")):
            bone.name = name
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        group = bpy.data.objects.new("group1", None)
        bpy.context.scene.collection.objects.link(group)
        _cube("pCube8").parent = group
        _cube("pCube9")
        mesh = _cube()
        if pick == "pCube1":
            _chain(["joint1"])
            bpy.ops.object.mode_set(mode='OBJECT')
            _pick(mesh)
        else:
            _chain([pick], edit=edit)
    return scene


def _renamed(scene, entry, text, node):
    """The name ``node`` of the first chain (0, 1, 2) or the mesh ("mesh") has after ``entry`` typed ``text``."""
    _clean()
    scene()
    chain = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and "jB1" not in o.data.bones)
    mesh = bpy.data.objects["pCube1"]
    ENTRIES[entry](text)
    if bpy.context.mode == 'EDIT_ARMATURE':
        bpy.ops.object.mode_set(mode='POSE')
    return mesh.name if node == "mesh" else chain.data.bones[node].name


def test_a_name_under_the_same_parent_gets_the_next_number_in_every_entry():
    """Joints and meshes count alike, like Maya. A root joint next to the mesh pCube9, the startup camera top and the
    other root joint jB1 gets pCube10, top1 and jB3; the mesh pCube1 next to the root joint joint1 gets joint4 (and its
    shape jointShape4), next to pCube9 it gets pCube10. A name only a joint below another joint has is free at the
    top level: the mesh takes joint3. A root joint that takes pCube8, the name of a mesh under a group, and skeleton
    Edit mode follow the same rule (``KIT_RULE``)."""
    for entry in ENTRIES:
        for text, want in (("pCube9", "pCube10"), ("top", "top1"), ("jB1", "jB3"), ("pCube8", "pCube8")):
            _line("crowd, joint1", text, entry)
            got = _renamed(_crowd("joint1"), entry, text, 0)
            assert got == want, ("joint1", text, entry, got)
        for text, want in (("joint1", "joint4"), ("pCube9", "pCube10"), ("joint3", "joint3")):
            _line("crowd, pCube1", text, entry)
            got = _renamed(_crowd("pCube1"), entry, text, "mesh")
            assert got == want, ("pCube1", text, entry, got)
        _line("crowd, pCube1", "joint1, the shape", entry)
        assert _renamed(_crowd("pCube1"), entry, "joint1", "mesh") == "joint4"
        assert bpy.data.objects["joint4"].data.name == "jointShape4", entry
    # the same in skeleton Edit mode (the name fields rename the skeleton object there: OPEN)
    for entry in ("Status Line input", "Outliner", "rename", "rename (named)"):
        for text, want in (("pCube9", "pCube10"), ("top", "top1"), ("jB1", "jB3"), ("pCube8", "pCube8")):
            _line("crowd, joint1 in skeleton Edit mode", text, entry)
            got = _renamed(_crowd("joint1", edit=True), entry, text, 0)
            assert got == want, ("joint1 (edit)", text, entry, got)


# typed for joint2 / joint3 of the chain -> (every other entry, the Status Line input)
ELSEWHERE = [
    ("joint2", 1, "pCube9", "pCube9", "pCube9_1"),      # a mesh at the top level
    ("joint2", 1, "pCube8", "pCube8", "pCube8_1"),      # a mesh under a group
    ("joint2", 1, "top", "top", "top1"),                # a startup camera
    ("joint2", 1, "jB2", "jB2", "jB2_1"),               # a joint below the other skeleton's root
    ("joint3", 2, "jB1", "jB1", "jB1_1"),               # the other root joint
]


def test_a_child_joint_and_a_name_used_under_another_parent():
    """Like Maya: a joint below another joint takes a name that is only used under another parent from the script
    command, the name fields and the Outliner row; the Status Line input gives it a name of its own, "_1" after a
    name ending in a digit and "1" after any other. Skeleton Edit mode follows the same rule (``KIT_RULE``)."""
    for pick, index, text, taken, own in ELSEWHERE:
        for entry in ENTRIES:
            want = own if entry == "Status Line input" else taken
            _line(f"crowd, {pick}", text, entry)
            got = _renamed(_crowd(pick), entry, text, index)
            assert got == want, (pick, text, entry, got)
            if entry in FIELDS:         # they rename the skeleton object there (OPEN)
                continue
            _line(f"crowd, {pick} in skeleton Edit mode", text, entry)
            got = _renamed(_crowd(pick, edit=True), entry, text, index)
            assert got == want, (pick, text, entry, "edit", got)


def test_a_joint_and_a_name_of_its_own_skeleton():
    """Blender keeps one name per joint in a skeleton, so the kit cannot give two joints of one skeleton the same
    name: from the script command, the name fields and the Outliner row such a name gets the next number, counted
    over the other nodes (joint2 renamed to its child's name joint3 becomes joint4, joint3 renamed to its parent's
    name joint2 stays joint3): a known limit (``OPEN``). The Status Line input gives the joint a
    name of its own like for any other name used elsewhere: joint3_1, joint2_1."""
    assert "a joint and a name another joint of its skeleton has" in OPEN
    for pick, index, text, numbered, own in (("joint2", 1, "joint3", "joint4", "joint3_1"),
                                             ("joint3", 2, "joint2", "joint3", "joint2_1")):
        for entry in ENTRIES:
            _line(f"crowd, {pick}", text, entry)
            got = _renamed(_crowd(pick), entry, text, index)
            assert got == (own if entry == "Status Line input" else numbered), (pick, text, entry, got)


def test_an_object_and_a_name_under_another_parent():
    """Blender keeps one name per object in a file, so the kit cannot give two objects the same name under different
    parents: the mesh pCube1 renamed to pCube8, the name of a mesh under a group, gets the next number in every
    entry (pCube10: pCube9 is there too), a known limit (``OPEN``). The same for the node under a
    parent renamed to its parent's name in the first test of this file."""
    assert "an object and a name used under another parent" in OPEN
    for entry in ENTRIES:
        _line("crowd, pCube1", "pCube8", entry)
        got = _renamed(_crowd("pCube1"), entry, "pCube8", "mesh")
        assert got == "pCube10", (entry, got)


# --- the known limits ----------------------------------------------------------------------------------------------------

def test_open_a_joint_and_an_object_picked_together():
    assert "a joint and an object picked together / Status Line" in OPEN
    for entry, run in STATUS_LINE.items():
        _line("joint2 and pCube1 picked", "box", entry)
        _clean()
        cube = _cube()
        _chain(["joint2"])
        cube.select_set(True)
        assert cube.select_get() and bpy.context.mode == 'POSE'
        run("box")
        assert _names() == {"pCube1": "pCubeShape1", JOINTS: ["joint1", "box1", "joint3"]}, (entry, _names())
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.scene.allset_input.mode = 'ABS'


def test_open_the_field_after_a_refused_name():
    assert "after a refused name / Status Line" in OPEN
    _line("one", "my-box 1, the field's text afterwards", "Status Line field")
    _clean()
    one()
    _field("my-box 1")
    assert bpy.context.scene.allset_input.text == "pCube1", bpy.context.scene.allset_input.text
    assert _names() == ONE_AS_IT_WAS
    bpy.context.scene.allset_input.mode = 'ABS'


def test_open_skeleton_edit_mode():
    assert "skeleton Edit mode / name fields" in OPEN
    for entry in ENTRIES:
        _line("edit_mode_joint", "box", entry)
        got = _run(edit_mode_joint, entry, "box")
        if entry in ("Channel Box", "Attribute Editor"):
            assert got == {"box": ["joint1", "joint2", "joint3"]}, (entry, got)
        else:
            name = "box1" if entry == "Status Line input" else "box"
            assert got == {JOINTS: ["joint1", name, "joint3"]}, (entry, got)


def _under_group1(*order, top=False):
    """pCube1, pCube2 and pCube3 under group1 (and pCube5 at the top level when ``top``), picked in ``order``."""
    def scene():
        group = bpy.data.objects.new("group1", None)
        bpy.context.scene.collection.objects.link(group)
        cubes = {n: _cube(f"pCube{n}") for n in ((1, 2, 3, 5) if top else (1, 2, 3))}
        for n, ob in cubes.items():
            ob["was"] = n
            if n != 5:
                ob.parent = group
        bpy.context.view_layer.update()
        _pick(*(cubes[n] for n in order))
    return scene


def _cubes_now():
    obs = sorted((ob for ob in bpy.data.objects if "was" in ob), key=lambda ob: ob["was"])
    return [ob.name for ob in obs]


def test_status_line_numbers_nodes_under_a_parent():
    """Like Maya: under group1 every pick gets a number after the typed name, in pick order, "_" and a number after
    a name that ends in a digit; a top-level node picked between them takes the name as typed."""
    cases = [("three under group1", (1, 2, 3), "box", ["box1", "box2", "box3"]),
             ("three under group1", (3, 1, 2), "box", ["box2", "box3", "box1"]),
             ("three under group1", (1, 2, 3), "pCube7", ["pCube7_1", "pCube7_2", "pCube7_3"]),
             ("three under group1 and pCube5", (1, 5, 2), "box", ["box1", "box2", "pCube3", "box"])]
    for scene, order, text, names in cases:
        for entry, run in STATUS_LINE.items():
            _line(f"{scene}, picked {_order(order)}", text, entry)
            _clean()
            _under_group1(*order, top="pCube5" in scene)()
            run(text)
            assert _cubes_now() == names, (scene, order, text, entry, _cubes_now())
    bpy.context.scene.allset_input.mode = 'ABS'


def _two_groups(order, more=None):
    """pCube1, pCube2 and pCube3 under grp, pCube4 under grp2, pCube5 at the top level, picked in ``order``.
    ``more``: (name, group or None) of one more cube."""
    _clean()
    nodes = {}
    for name in ("grp", "grp2"):
        nodes[name] = bpy.data.objects.new(name, None)
        bpy.context.scene.collection.objects.link(nodes[name])
    for n, up in ((1, "grp"), (2, "grp"), (3, "grp"), (4, "grp2"), (5, None)):
        nodes[n] = _cube(f"pCube{n}")
        nodes[n]["was"] = n
        nodes[n].parent = nodes.get(up)
    if more:
        _cube(more[0]).parent = nodes.get(more[1])
    bpy.context.view_layer.update()
    _pick(*(nodes[n] for n in order))


# (the scene's words, one more cube, pick order, typed, pCube1 to pCube5 afterwards)
TWO_GROUPS = (
    ("", None, (1,), "box", ["box1", "pCube2", "pCube3", "pCube4", "pCube5"]),
    ("", None, (2, 3), "box", ["pCube1", "box1", "box2", "pCube4", "pCube5"]),
    ("", None, (1, 2, 3, 4), "box", ["box1", "box2", "box3", "box4", "pCube5"]),
    ("", None, (5, 1, 2), "box", ["box1", "box2", "pCube3", "pCube4", "box"]),
    ("", None, (4, 5), "box", ["pCube1", "pCube2", "pCube3", "box1", "box"]),
    ("", None, ("grp", 1, 2), "box", ["box1", "box2", "pCube3", "pCube4", "pCube5"]),
    ("", None, (1, 2, 3), "item5", ["item5_1", "item5_2", "item5_3", "pCube4", "pCube5"]),
    ("", None, (1, 2, 3), "pCube2", ["pCube2_1", "pCube2_2", "pCube2_3", "pCube4", "pCube5"]),
    ("", None, (1, 2, 3), "pCube5", ["pCube5_1", "pCube5_2", "pCube5_3", "pCube4", "pCube5"]),
    ("", None, (1, 2, 3), "grp", ["grp3", "grp4", "grp5", "pCube4", "pCube5"]),
    (", box at the top level", ("box", None), (1, 2, 3), "box", ["box1", "box2", "box3", "pCube4", "pCube5"]),
    (", box under grp2", ("box", "grp2"), (1, 2, 3), "box", ["box1", "box2", "box3", "pCube4", "pCube5"]),
    (", box under grp", ("box", "grp"), (1, 2, 3), "box", ["box1", "box2", "box3", "pCube4", "pCube5"]),
    (", box1 under grp", ("box1", "grp"), (1, 2, 3), "box", ["box2", "box3", "box4", "pCube4", "pCube5"]),
    (", box5 under grp2", ("box5", "grp2"), (1,), "box", ["box6", "pCube2", "pCube3", "pCube4", "pCube5"]),
    ("", None, (5, 1), "pCube1", ["pCube1_1", "pCube2", "pCube3", "pCube4", "pCube1"]),
)


def test_status_line_and_two_groups():
    """Like Maya (``KIT_RULE`` names the lines of the kit's own rule): the numbers go on across groups in
    pick order, past a number a node has already; a name one of the picks has is not kept."""
    for words, more, order, text, names in TWO_GROUPS:
        for entry, run in STATUS_LINE.items():
            _line(f"two groups{words}, picked {_order(order)}", text, entry)
            _two_groups(order, more)
            run(text)
            assert _cubes_now() == names, (words, order, text, entry, _cubes_now())
            if order == ("grp", 1, 2):
                assert "box" in bpy.data.objects and "grp" not in bpy.data.objects, entry
            if text == "pCube1":        # the shapes follow
                assert [bpy.data.objects[n].data.name for n in ("pCube1", "pCube1_1")] == [
                    "pCubeShape1", "pCube1_Shape1"], entry
    bpy.context.scene.allset_input.mode = 'ABS'


def _two_skeletons(picks, more=None, grouped=False, as_object=False):
    """joint1 > joint2 > joint3 and joint1 > jX, jB1 > jB2, the mesh pCube9 (and ``more``), the picked joints with the
    last one the lead (``more`` "grp|pCube8": that mesh under a group grp); ``grouped``: joint1's skeleton is under the
    group grp; ``as_object``: its skeleton object is picked in Object mode. Returns the skeleton of joint1 and the other
    one."""
    _clean()
    cmds.select(clear=True)
    for p in ((6, 0, 0), (6, 3, 0)):
        cmds.joint(p=p)
    other = bpy.context.object
    for bone, name in zip(list(other.data.bones), ("jB1", "jB2")):
        bone.name = name
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    _cube("pCube9")
    if more:
        group, _bar, name = more.rpartition("|")
        mesh = _cube(name)
        if group:
            mesh.parent = bpy.data.objects.new(group, None)
            bpy.context.scene.collection.objects.link(mesh.parent)
    arm = _chain(["joint1"], edit=True)
    bone = arm.data.edit_bones.new("jX")
    bone.head, bone.tail = (2, 0, 0), (2, 1, 0)
    bone.parent = arm.data.edit_bones["joint1"]
    bpy.ops.object.mode_set(mode='OBJECT')
    if grouped:
        arm.parent = bpy.data.objects.new("grp", None)
        bpy.context.scene.collection.objects.link(arm.parent)
    if as_object:
        _pick(arm)
        return arm, other
    skeletons = [arm] + ([other] if any(n.startswith("jB") for n in picks) else [])
    dag.set_picked(bpy.context, skeletons)
    lead = other if picks[-1].startswith("jB") else arm
    bpy.context.view_layer.objects.active = lead
    bpy.ops.object.mode_set(mode='POSE')
    for ob in skeletons:
        for pb in ob.pose.bones:
            cb.set_bone_selected(pb, pb.name in picks)
    lead.data.bones.active = lead.data.bones[picks[-1]]
    return arm, other


SK = "two skeletons"
IN_ORDER = " in the skeleton's order"
# (scene, one more mesh, joints picked, typed, joint1 joint2 joint3 jX and jB1 jB2 afterwards)
TWO_SKELETONS = (
    (f"{SK}, picked joint2 joint3", None, "joint2 joint3", "j5", "joint1 j5_1 j5_2 jX", "jB1 jB2"),
    (f"{SK}, picked joint2 joint3", None, "joint2 joint3", "box", "joint1 box1 box2 jX", "jB1 jB2"),
    (f"{SK}, picked joint1 joint2 joint3{IN_ORDER}", None, "joint1 joint2 joint3", "j5", "j5 j5_1 j5_2 jX", "jB1 jB2"),
    (f"{SK}, picked joint1 joint2 joint3{IN_ORDER}", None, "joint1 joint2 joint3", "joint2",
     "joint2 joint2_1 joint2_2 jX", "jB1 jB2"),
    (f"{SK}, picked joint2 jX", None, "joint2 jX", "j5", "joint1 j5_1 joint3 j5_2", "jB1 jB2"),
    (f"{SK}, picked joint2 jX", None, "joint2 jX", "box", "joint1 box1 joint3 box2", "jB1 jB2"),
    (f"{SK}, picked joint2 jB2", None, "joint2 jB2", "box", "joint1 box1 joint3 jX", "jB1 box2"),
    (f"{SK}, picked joint1 jB1", None, "joint1 jB1", "j5", "j5 joint2 joint3 jX", "j6 jB2"),
    (f"{SK}, picked joint1 jB1", None, "joint1 jB1", "box", "box joint2 joint3 jX", "box1 jB2"),
    (f"{SK}, picked joint2", None, "joint2", "jX", "joint1 jX1 joint3 jX", "jB1 jB2"),
    (f"{SK}, picked jX", None, "jX", "joint2", "joint1 joint2 joint3 joint2_1", "jB1 jB2"),
    (f"{SK}, picked joint3", None, "joint3", "jX", "joint1 joint2 jX1 jX", "jB1 jB2"),
    (f"{SK}, pCube9_1 too, picked joint2", "pCube9_1", "joint2", "pCube9", "joint1 pCube9_2 joint3 jX", "jB1 jB2"),
    (f"{SK}, pCube9_5 too, picked joint2", "pCube9_5", "joint2", "pCube9", "joint1 pCube9_6 joint3 jX", "jB1 jB2"),
    (f"{SK}, picked joint1 jB1", None, "joint1 jB1", "top", "top1 joint2 joint3 jX", "top2 jB2"),
    (f"{SK}, picked joint1 jB1", None, "joint1 jB1", "jB1", "jB3 joint2 joint3 jX", "jB1 jB2"),
    (f"{SK}, picked joint1 jB1", None, "joint1 jB1", "jB2", "jB2 joint2 joint3 jX", "jB3 jB2"),
    (f"{SK}, picked joint1 jB1", None, "joint1 jB1", "jX", "jX1 joint2 joint3 jX", "jX jB2"),
    (f"{SK}, picked joint1 jB1", None, "joint1 jB1", "joint2", "joint4 joint2 joint3 jX", "joint2 jB2"),
    (f"{SK}, picked joint1 jB1", None, "joint1 jB1", "joint3", "joint4 joint2 joint3 jX", "joint3 jB2"),
    (f"{SK}, pCube8 under a group too, picked joint1 jB1", "grp|pCube8", "joint1 jB1", "pCube8",
     "pCube8 joint2 joint3 jX", "pCube10 jB2"),
    # a known limit (``OPEN``)
    (f"{SK}, picked joint3 joint2 joint1", None, "joint3 joint2 joint1", "box", "box box1 box2 jX", "jB1 jB2"),
)


def test_status_line_and_joints_of_two_skeletons():
    """Like Maya: a root joint takes the typed name (the next root joint its next number), every joint below another
    joint a number of its own, also after the name of a joint next to it."""
    assert "the pick order of three joints of one skeleton / Status Line" in OPEN
    for scene, more, picks, text, first, second in TWO_SKELETONS:
        for entry, run in STATUS_LINE.items():
            _line(scene, text, entry)
            arm, other = _two_skeletons(picks.split(), more)
            run(text)
            got = tuple(" ".join(b.name for b in ob.data.bones) for ob in (arm, other))
            assert got == (first, second), (scene, text, entry, got)
    bpy.context.scene.allset_input.mode = 'ABS'


def test_status_line_and_a_skeleton_under_a_group():
    """The kit's rule: a root joint whose skeleton hangs under a group has a parent, and so has the skeleton
    object."""
    for entry, run in STATUS_LINE.items():
        _line("two skeletons, joint1's skeleton under grp, picked joint1", "box", entry)
        arm, _other = _two_skeletons(["joint1"], grouped=True)
        run("box")
        assert [b.name for b in arm.data.bones] == ["box1", "joint2", "joint3", "jX"], entry
        _line("two skeletons, joint1's skeleton under grp, its object picked", "box", entry)
        arm, _other = _two_skeletons([], grouped=True, as_object=True)
        run("box")
        assert arm.name == "box1" and arm.data.bones[0].name == "joint1", (entry, arm.name)
    bpy.context.scene.allset_input.mode = 'ABS'


def test_outliner_and_a_root_joint_under_a_group():
    """The kit's rule: the root joint takes the name of a mesh at the top level and of the group above it."""
    for text in ("pCube9", "pCube1", "grp"):
        _line("two skeletons, joint1's skeleton under grp, picked joint1", text, "Outliner")
        arm, _other = _two_skeletons(["joint1"], more="pCube1", grouped=True)
        tree_edit.rename(('JOINT', arm.name, "joint1"), text)
        assert [b.name for b in arm.data.bones] == [text, "joint2", "joint3", "jX"], (text, arm.data.bones[0].name)


def _four(order, hide, pick=None):
    """pCube1 to pCube4, the ones in ``hide`` hidden, the ones in ``order`` picked in that order."""
    _clean()
    cubes = {n: _cube(f"pCube{n}") for n in (1, 2, 3, 4)}
    for n, ob in cubes.items():
        ob["was"] = n
        ob.hide_viewport = n in hide
    bpy.context.view_layer.update()
    (pick or _pick)(*(cubes[n] for n in order))
    return cubes


def test_hidden_picks_are_renamed_in_pick_order():
    """Like Maya: nodes that are hidden while picked keep their place in the pick order, however many of the picked
    nodes are hidden. The scenes: pCube1 to pCube4 picked 1 2 3 4, 4 3 2 1 and 3 1 4 2 with pCube2 and pCube3, pCube1
    and pCube3, pCube2 alone or all four hidden: the first pick is box, the next ones box1, box2, box3."""
    names = {(1, 2, 3, 4): ["box", "box1", "box2", "box3"], (4, 3, 2, 1): ["box3", "box2", "box1", "box"],
             (3, 1, 4, 2): ["box1", "box3", "box", "box2"]}
    hidden = {"pCube2 and pCube3 hidden": (2, 3), "pCube1 and pCube3 hidden": (1, 3), "pCube2 hidden": (2,),
              "all hidden": (1, 2, 3, 4)}
    for scene, hide in hidden.items():
        for order, want in names.items():
            for entry, run in STATUS_LINE.items():
                _line(f"four, {scene}, picked {_order(order)}", "box", entry)
                _four(order, hide)
                run("box")
                assert _cubes_now() == want, (scene, order, entry, _cubes_now())
    bpy.context.scene.allset_input.mode = 'ABS'


def test_hidden_picks_keep_their_place_by_the_rule():
    """The kit's own rule (``KIT_RULE``): three of four picked with the second one hidden;
    the script command renames the first pick, a hidden one too; nodes hidden after they were picked (Visibility
    off, Toggle Visibility) and nodes added to the picked ones one at a time keep the order they were picked in."""
    visibility = import_module(kit.MODULE + ".operators.visibility")
    for entry, run in STATUS_LINE.items():
        _line("four, pCube2 hidden, picked 1 2 3", "box", entry)
        _four((1, 2, 3), (2,))
        run("box")
        assert _cubes_now() == ["box", "box1", "box2", "pCube4"], (entry, _cubes_now())
    _line("four, pCube2 and pCube3 hidden, picked 3 1 4 2", "box", "rename")
    _four((3, 1, 4, 2), (2, 3))
    assert cmds.rename("box") == "box"
    assert _cubes_now() == ["pCube1", "pCube2", "box", "pCube4"], _cubes_now()

    def one_by_one(*obs):
        cmds.select(obs[0].name)
        for ob in obs[1:]:
            bpy.context.view_layer.update()
            cmds.select(ob.name, add=True)
        bpy.context.view_layer.update()

    def off():
        cmds.setAttr("pCube2.v", 0)
        cmds.setAttr("pCube3.v", 0)

    for scene, hide, pick, then in (
            ("four, picked 3 1 4 2, then pCube2 and pCube3 hidden by Visibility off", (), None, off),
            ("four, picked 3 1 4 2, then all hidden by Toggle Visibility", (), None,
             lambda: visibility.toggle(bpy.context)),
            ("four, pCube2 and pCube3 hidden, picked one after the other 3 1 4 2", (2, 3), one_by_one, None)):
        for entry, run in STATUS_LINE.items():
            _line(scene, "box", entry)
            cubes = _four((3, 1, 4, 2), hide, pick)
            if then is not None:
                then()
                bpy.context.view_layer.update()
            assert [n for n, ob in cubes.items() if ob.hide_viewport] == list(hide or ((2, 3) if then is off
                                                                                       else (1, 2, 3, 4)))
            run("box")
            assert _cubes_now() == ["box1", "box3", "box", "box2"], (scene, entry, _cubes_now())
    bpy.context.scene.allset_input.mode = 'ABS'


# Every Status Line Rename and rename line that the hidden picks' place in the pick order moved: (scene, cubes,
# hidden, pick order, how they are picked, the Status Line's names, rename's names).
HIDDEN_PICK_LINES = (
    ("three, picked 1 2 3, then pCube2 hidden by Visibility off", 3, (2,), (1, 2, 3), "hide after",
     ["box", "box1", "box2"], ["box", "pCube2", "pCube3"]),
    ("three, picked 3 2 1, then pCube2 hidden by Visibility off", 3, (2,), (3, 2, 1), "hide after",
     ["box2", "box1", "box"], ["pCube1", "pCube2", "box"]),
    ("three, pCube2 hidden, picked 1 2 3", 3, (2,), (1, 2, 3), "pick",
     ["box", "box1", "box2"], ["box", "pCube2", "pCube3"]),
    ("three, pCube2 hidden, picked 3 2 1", 3, (2,), (3, 2, 1), "pick",
     ["box2", "box1", "box"], ["pCube1", "pCube2", "box"]),
    ("three, pCube2 hidden, picked 1 2 3 by one select", 3, (2,), (1, 2, 3), "select",
     ["box", "box1", "box2"], ["box", "pCube2", "pCube3"]),
    ("three, pCube2 hidden, picked 3 2 1 by one select", 3, (2,), (3, 2, 1), "select",
     ["box2", "box1", "box"], ["pCube1", "pCube2", "box"]),
    ("three, pCube2 hidden, picked one after the other 1 2 3", 3, (2,), (1, 2, 3), "select one by one",
     ["box", "box1", "box2"], ["box", "pCube2", "pCube3"]),
    ("three, pCube2 hidden, picked one after the other 3 2 1", 3, (2,), (3, 2, 1), "select one by one",
     ["box2", "box1", "box"], ["pCube1", "pCube2", "box"]),
    ("four, picked 3 1 4 2, then all hidden by Visibility off", 4, (1, 2, 3, 4), (3, 1, 4, 2), "hide after",
     ["box1", "box3", "box", "box2"], ["pCube1", "pCube2", "box", "pCube4"]),
    ("four, all hidden, picked 3 1 4 2", 4, (1, 2, 3, 4), (3, 1, 4, 2), "pick",
     ["box1", "box3", "box", "box2"], ["pCube1", "pCube2", "box", "pCube4"]),
    ("four, all hidden, picked 3 1 4 2 by one select", 4, (1, 2, 3, 4), (3, 1, 4, 2), "select",
     ["box1", "box3", "box", "box2"], ["pCube1", "pCube2", "box", "pCube4"]),
    ("four, picked 1 2 3 4, then pCube2 and pCube3 hidden by Visibility off", 4, (2, 3), (1, 2, 3, 4), "hide after",
     ["box", "box1", "box2", "box3"], ["box", "pCube2", "pCube3", "pCube4"]),
    ("four, picked 2 1 4 3, then pCube2 and pCube3 hidden by Visibility off", 4, (2, 3), (2, 1, 4, 3), "hide after",
     ["box1", "box", "box3", "box2"], ["pCube1", "box", "pCube3", "pCube4"]),
    ("four, picked 3 1 2 4, then pCube2 and pCube3 hidden by Visibility off", 4, (2, 3), (3, 1, 2, 4), "hide after",
     ["box1", "box2", "box", "box3"], ["pCube1", "pCube2", "box", "pCube4"]),
    ("four, picked 4 3 2 1, then pCube2 and pCube3 hidden by Visibility off", 4, (2, 3), (4, 3, 2, 1), "hide after",
     ["box3", "box2", "box1", "box"], ["pCube1", "pCube2", "pCube3", "box"]),
    ("four, pCube2 and pCube3 hidden, picked 1 2 3 4", 4, (2, 3), (1, 2, 3, 4), "pick",
     ["box", "box1", "box2", "box3"], ["box", "pCube2", "pCube3", "pCube4"]),
    ("four, pCube2 and pCube3 hidden, picked 2 1 4 3", 4, (2, 3), (2, 1, 4, 3), "pick",
     ["box1", "box", "box3", "box2"], ["pCube1", "box", "pCube3", "pCube4"]),
    ("four, pCube2 and pCube3 hidden, picked 3 1 2 4", 4, (2, 3), (3, 1, 2, 4), "pick",
     ["box1", "box2", "box", "box3"], ["pCube1", "pCube2", "box", "pCube4"]),
    ("four, pCube2 and pCube3 hidden, picked 4 3 2 1", 4, (2, 3), (4, 3, 2, 1), "pick",
     ["box3", "box2", "box1", "box"], ["pCube1", "pCube2", "pCube3", "box"]),
    ("four, pCube2 and pCube3 hidden, picked 1 2 3 4 by one select", 4, (2, 3), (1, 2, 3, 4), "select",
     ["box", "box1", "box2", "box3"], ["box", "pCube2", "pCube3", "pCube4"]),
    ("four, pCube2 and pCube3 hidden, picked 2 1 4 3 by one select", 4, (2, 3), (2, 1, 4, 3), "select",
     ["box1", "box", "box3", "box2"], ["pCube1", "box", "pCube3", "pCube4"]),
    ("four, pCube2 and pCube3 hidden, picked 3 1 2 4 by one select", 4, (2, 3), (3, 1, 2, 4), "select",
     ["box1", "box2", "box", "box3"], ["pCube1", "pCube2", "box", "pCube4"]),
    ("four, pCube2 and pCube3 hidden, picked 4 3 2 1 by one select", 4, (2, 3), (4, 3, 2, 1), "select",
     ["box3", "box2", "box1", "box"], ["pCube1", "pCube2", "pCube3", "box"]),
    ("four, pCube2 and pCube3 hidden, picked one after the other 1 2 3 4", 4, (2, 3), (1, 2, 3, 4), "select one by one",
     ["box", "box1", "box2", "box3"], ["box", "pCube2", "pCube3", "pCube4"]),
    ("four, pCube2 and pCube3 hidden, picked one after the other 2 1 4 3", 4, (2, 3), (2, 1, 4, 3), "select one by one",
     ["box1", "box", "box3", "box2"], ["pCube1", "box", "pCube3", "pCube4"]),
    ("four, pCube2 and pCube3 hidden, picked one after the other 3 1 2 4", 4, (2, 3), (3, 1, 2, 4), "select one by one",
     ["box1", "box2", "box", "box3"], ["pCube1", "pCube2", "box", "pCube4"]),
    ("four, pCube2 and pCube3 hidden, picked one after the other 4 3 2 1", 4, (2, 3), (4, 3, 2, 1), "select one by one",
     ["box3", "box2", "box1", "box"], ["pCube1", "pCube2", "pCube3", "box"]),
    ("four, pCube2 hidden, picked 1 2 3", 4, (2,), (1, 2, 3), "pick",
     ["box", "box1", "box2", "pCube4"], ["box", "pCube2", "pCube3", "pCube4"]),
)


def _hidden_pick_scene(count, hide, order, how):
    """pCube1 to pCube<count> with the ones in ``hide`` hidden, picked in ``order``: by ``_pick`` ("pick"), by one
    script select of the list ("select"), one at a time with select -add ("select one by one"), or picked and then
    hidden by Visibility off ("hide after")."""
    _clean()
    cubes = {n: _cube(f"pCube{n}") for n in range(1, count + 1)}
    for n, ob in cubes.items():
        ob["was"] = n
        ob.hide_viewport = n in hide and how != "hide after"
    bpy.context.view_layer.update()
    names = [f"pCube{n}" for n in order]
    if how in ("pick", "hide after"):
        _pick(*(cubes[n] for n in order))
    elif how == "select":
        cmds.select(names)
    else:
        cmds.select(names[0])
        for name in names[1:]:
            bpy.context.view_layer.update()
            cmds.select(name, add=True)
    if how == "hide after":
        for n in hide:
            cmds.setAttr(f"pCube{n}.v", 0)
    bpy.context.view_layer.update()


def test_every_line_the_hidden_picks_moved():
    """Each Status Line Rename and rename line that the place of the hidden picks in the pick order changed gives
    the names in ``HIDDEN_PICK_LINES``: the Status Line names every pick in pick order, rename only the first
    pick."""
    for scene, count, hide, order, how, status_line, script in HIDDEN_PICK_LINES:
        for entry, run in STATUS_LINE.items():
            _line(scene, "box", entry)
            _hidden_pick_scene(count, hide, order, how)
            run("box")
            assert _cubes_now() == status_line, (scene, entry, _cubes_now())
        _line(scene, "box", "rename")
        _hidden_pick_scene(count, hide, order, how)
        assert cmds.rename("box") == "box"
        assert _cubes_now() == script, (scene, _cubes_now())
    bpy.context.scene.allset_input.mode = 'ABS'


def test_hidden_picks_after_an_undo_of_a_pick():
    """The kit's rule: pCube2 and pCube3 hidden, picked 3 1 4 2, then 1 2 3 4, then Undo: the pick 3 1 4 2 is back,
    but the kit has forgotten where the hidden ones were picked, so they are renamed as nodes whose place is not
    known: pCube1 and pCube4 first, then pCube3, and the hidden lead pCube2 last (box, box3, box2, box1)."""
    for entry, run in STATUS_LINE.items():
        _line("four, pCube2 and pCube3 hidden, picked 3 1 4 2, then 1 2 3 4, Undo", "box", entry)
        cubes = _four((3, 1, 4, 2), (2, 3))
        bpy.ops.ed.undo_push(message="pick 3 1 4 2")
        _pick(*(cubes[n] for n in (1, 2, 3, 4)))
        bpy.ops.ed.undo_push(message="pick 1 2 3 4")
        bpy.ops.ed.undo()
        bpy.context.view_layer.update()
        run("box")
        assert _cubes_now() == ["box", "box3", "box2", "box1"], (entry, _cubes_now())
    bpy.context.scene.allset_input.mode = 'ABS'


# --- the hard scenes that are not run ---------------------------------------------------------------------------------

# A rename reads the node's name, what hangs above it, the names in the file and the picks, nothing else.
_NOT_READ = "not run: a rename does not read it"
SCENES_NOT_USED = {
    "active_out": "not run: with the active object not picked, which node an entry takes is not pinned here",
    "pivot": _NOT_READ + " (a moved pivot)",
    "constraint": _NOT_READ + " (a constraint on the node)",
    "quaternion": _NOT_READ + " (the rotation mode)",
    "locked": _NOT_READ + " (a locked channel locks a value, not the name)",
    "nonkeyable": _NOT_READ + " (a grey or hidden channel)",
    "centimetres": _NOT_READ + " (the length unit)",
    "centimetre_units": _NOT_READ + " (the length unit)",
    "layer": _NOT_READ + " (animation layers)",
    "layer_base": _NOT_READ + " (animation layers)",
    "joint_posed": _NOT_READ + " (a joint's pose)",
}
# run above with scenes of this file's own
SCENES_USED = {"plain", "hidden", "several", "parent", "joint_root", "joint_child", "skeleton_object", "skeleton_edit"}


def test_the_hard_scenes_left_out_are_named():
    import hard_scenes as hs
    scenes = {make.__name__ for make in hs.SCENES}
    assert set(SCENES_NOT_USED) | SCENES_USED == scenes, scenes ^ (set(SCENES_NOT_USED) | SCENES_USED)
    assert not set(SCENES_NOT_USED) & SCENES_USED


# --- the marks -------------------------------------------------------------------------------------------------------

def test_every_line_has_one_mark_and_every_mark_a_line():
    """Runs last: the three lists do not overlap, every reason of KIT_RULE says that it is the kit's own rule,
    every entry of OPEN has a line, and no list names a line the tests above did not run."""
    rule = _kit_rule_lines()
    assert not BY_THE_RULE & set(rule), sorted(BY_THE_RULE & set(rule))
    assert not BY_THE_RULE & set(OPEN_LINES), sorted(BY_THE_RULE & set(OPEN_LINES))
    assert not set(rule) & set(OPEN_LINES), sorted(set(rule) & set(OPEN_LINES))
    assert all(why.endswith("the kit's own rule") for why in KIT_RULE.values()), [
        k for k, v in KIT_RULE.items() if not v.endswith("the kit's own rule")]
    assert set(OPEN_LINES.values()) == set(OPEN), set(OPEN) ^ set(OPEN_LINES.values())
    marked = BY_THE_RULE | set(rule) | set(OPEN_LINES)
    assert _RAN == marked, (sorted(marked - _RAN), sorted(_RAN - marked))
