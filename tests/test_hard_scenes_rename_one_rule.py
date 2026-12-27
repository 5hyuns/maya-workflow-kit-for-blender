"""Rename in the hard scenes, through every entry, like Maya: the Channel Box name field, the Attribute Editor name
field, the Status Line input, the Outliner row and the script command rename (on the picked node and on a named
one). Scenes: one node, several nodes picked, a node under a parent, joints (a child and a root joint in Pose mode,
two joints picked, a joint in skeleton Edit mode). Every entry gives the node the same name; where entries still
differ, ``OPEN`` names the difference and a test holds it as it is.

The name fields and the script command push no undo step of the kit's own."""
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
il = import_module(kit.MODULE + ".ui.input_line")
dag = import_module(kit.MODULE + ".operators.dag")
tree_edit = import_module(kit.MODULE + ".ui.outliner_tree_edit")

OPEN = {
    "several picked / Status Line input":
        "the Status Line input renames every picked node (the lead takes the name, the others the next numbers); "
        "the name fields and the script command rename one node. In Maya the input gives the name to the node "
        "picked first and the next numbers to the others in the order they were picked: a known difference from "
        "Maya.",
    "joint takes an object's name / Outliner":
        "a joint renamed to a name an object has: the Outliner row gives it the next number, the other entries let "
        "it take the name. In Maya a joint below another joint takes the name from the Outliner row, the name "
        "fields and the script command (a name has to differ only from the names under the same parent), and the "
        "Status Line input adds a number to it: the kit's Outliner row and Status Line input differ from Maya here.",
    "skeleton Edit mode / name fields":
        "in skeleton Edit mode the Channel Box and Attribute Editor name fields rename the skeleton object; the "
        "Outliner row, the Status Line input and the script command rename the picked joint. In that mode neither "
        "panel draws its name field: the Channel Box shows the picked joint's name as plain text above its "
        "Translate fields, the Attribute Editor only two lines of guidance text, so the name fields are reached "
        "there through their properties alone.",
}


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
    dag.set_picked(bpy.context, list(obs))
    bpy.context.view_layer.objects.active = obs[-1]
    bpy.context.view_layer.update()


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


# (scene, typed text, the names afterwards)
OBJECT_CASES = [
    (one, "box", {"box": "boxShape"}),
    (one, "my-box 1", {"my_box_1": "my_box_Shape1"}),
    (one, "box#", {"box1": "boxShape1"}),
    (one, "top", {"top1": "topShape1"}),
    (under_a_parent, "box", {"box": "boxShape", "pCube2": "pCubeShape2"}),
    (under_a_parent, "pCube2", {"pCube3": "pCubeShape3", "pCube2": "pCubeShape2"}),
]
JOINTS = "skeleton1"
JOINT_CASES = [
    (child_joint, "box", {JOINTS: ["joint1", "box", "joint3"]}),
    (child_joint, "my-box 1", {JOINTS: ["joint1", "my_box_1", "joint3"]}),
    (child_joint, "box#", {JOINTS: ["joint1", "box1", "joint3"]}),
    (child_joint, "joint3", {JOINTS: ["joint1", "joint4", "joint3"]}),
    (root_joint, "box", {JOINTS: ["box", "joint2", "joint3"]}),
    (root_joint, "joint2", {JOINTS: ["joint4", "joint2", "joint3"]}),
]


def test_one_node_gets_the_same_name_in_every_entry():
    for scene, text, want in OBJECT_CASES + JOINT_CASES:
        for entry in ENTRIES:
            got = _run(scene, entry, text)
            assert got == want, (scene.__name__, text, entry, got)


def test_only_the_lead_is_renamed_by_the_one_node_entries():
    for entry in ONE_NODE:
        got = _run(several, entry, "box")
        assert got == {"pCube1": "pCubeShape1", "pCube2": "pCubeShape2", "box": "boxShape"}, (entry, got)
        got = _run(two_joints, entry, "box")
        assert got == {JOINTS: ["joint1", "box", "joint3"]}, (entry, got)


def test_script_rename_reaches_a_joint_by_name():
    """rename joint3 box with another joint picked, and with nothing picked in Object mode."""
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


def test_several_picked_nodes_keep_valid_shape_names():
    """pCube1, pCube2 and pCube3 picked, a name one of them has typed in the Status Line input: every shape gets the
    name that goes with its transform (never Blender's .001)."""
    got = _run(several, "Status Line input", "pCube2")
    assert got == {"pCube2": "pCubeShape2", "pCube3": "pCubeShape3", "pCube4": "pCubeShape4"}, got
    assert bpy.data.objects["pCube2"].data.name == "pCubeShape2"


# --- the differences that are still open ---------------------------------------------------------------------------------

def test_open_several_picked_status_line_input():
    assert "several picked / Status Line input" in OPEN
    got = _run(several, "Status Line input", "box")
    assert got == {"box": "boxShape", "box1": "boxShape1", "box2": "boxShape2"}, got
    got = _run(two_joints, "Status Line input", "box")
    assert got == {JOINTS: ["joint1", "box", "box1"]}, got


def test_open_joint_takes_an_object_name():
    assert "joint takes an object's name / Outliner" in OPEN
    for entry in ENTRIES:
        got = _run(joint_and_object, entry, "pCube9")
        want = "pCube10" if entry == "Outliner" else "pCube9"
        assert got == {"pCube9": "pCubeShape9", JOINTS: ["joint1", want, "joint3"]}, (entry, got)


def test_open_skeleton_edit_mode():
    assert "skeleton Edit mode / name fields" in OPEN
    for entry in ENTRIES:
        got = _run(edit_mode_joint, entry, "box")
        if entry in ("Channel Box", "Attribute Editor"):
            assert got == {"box": ["joint1", "joint2", "joint3"]}, (entry, got)
        else:
            assert got == {JOINTS: ["joint1", "box", "joint3"]}, (entry, got)
