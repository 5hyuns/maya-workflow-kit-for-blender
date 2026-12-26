"""A joint's Translate / Rotate / Scale through every entry, like Maya: the Channel Box, the Attribute Editor field,
the Status Line input, and the script commands setAttr, move / rotate / scale and xform, on a joint named in the
command and on the picked joint. Scenes: a child joint held at its parent's end, a root joint, a skeleton with its
own transform, a locked channel, a metre scene shown in centimetres, skeleton Edit mode. A world point puts the joint
there in every entry, the joints below follow, and a child joint held at its parent's end is freed so the value
moves it. In skeleton Edit mode the script commands move the joint itself, like the Translate fields there. Where
entries still differ, ``OPEN`` names the difference and a test holds it as it is.

The joints are made at 1 2 3, 1 5 3 and 1 8 5. The fields and script commands push no undo step of the kit's own."""
from importlib import import_module
import math

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
il = import_module(kit.MODULE + ".ui.input_line")
joint_free = import_module(kit.MODULE + ".operators.joint_free")

# Differences between entries that are still there, each with why it is left (none now).
OPEN = {}


def _clean():
    if bpy.context.object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    sc = bpy.context.scene
    sc.allset_auto_key = False
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for coll in (bpy.data.actions, bpy.data.armatures):
        for d in list(coll):
            coll.remove(d)
    us = sc.unit_settings
    us.system, us.length_unit, us.scale_length = 'METRIC', 'METERS', 1.0
    sc.frame_set(1)
    cb.set_selected_channels([])


def _chain(pick="joint2", edit=False):
    cmds.select(clear=True)
    for p in ((1, 2, 3), (1, 5, 3), (1, 8, 5)):
        cmds.joint(p=p)
    arm = bpy.context.object
    bpy.context.view_layer.objects.active = arm
    if bpy.context.mode != 'POSE':
        bpy.ops.object.mode_set(mode='POSE')
    for pb in arm.pose.bones:
        cb.set_bone_selected(pb, pb.name == pick)
    arm.data.bones.active = arm.data.bones[pick]
    if edit:
        bpy.ops.object.mode_set(mode='EDIT')
        for eb in arm.data.edit_bones:
            eb.select = eb.select_head = eb.select_tail = eb.name == pick
        arm.data.edit_bones.active = arm.data.edit_bones[pick]
    return arm


# --- scenes: each leaves one joint picked ------------------------------------------------------------------------------

def child_joint():
    _chain("joint2")


def root_joint():
    _chain("joint1")


def moved_skeleton():
    """The skeleton object has its own Translate: every joint sits 10 further along X."""
    arm = _chain("joint2")
    arm.location.x += 10.0
    bpy.context.view_layer.update()


def locked_translate_x():
    _chain("joint2")
    cmds.setAttr("joint2.tx", lock=True)


def metres_shown_in_cm():
    bpy.context.scene.unit_settings.length_unit = 'CENTIMETERS'
    _chain("joint2")


# --- entries ----------------------------------------------------------------------------------------------------------

_ATTR = {"tx": "translateX", "ry": "rotateY", "sx": "scaleX"}


def _lead():
    return cb.lead(bpy.context)


def _input(kind, texts, relative):
    orig = il.tool_kind
    il.tool_kind = lambda _c: kind
    try:
        il.transform(bpy.context, texts, relative)
    finally:
        il.tool_kind = orig


def _one(key, value):
    texts = ["", "", ""]
    texts["xyz".index(key[1])] = f"{value:g}"
    return texts


VALUE_ENTRIES = {
    "Channel Box": lambda key, value: cb.apply_entry(key, f"{value:g}"),
    "Attribute Editor": lambda key, value: setattr(_lead(), f"allset_ae_{key}_text", f"{value:g}"),
    "setAttr": lambda key, value: cmds.setAttr(f"{_lead().name}.{_ATTR[key]}", value),
}
TRANSLATE_ENTRIES = dict(VALUE_ENTRIES, **{
    "xform -t": lambda key, value: cmds.xform(_lead().name, t=(value, 3, 0)),
})
ROTATE_ENTRIES = dict(VALUE_ENTRIES, **{
    "Status Line input": lambda key, value: _input('ROTATE', _one(key, value), False),
    "rotate -a (named)": lambda key, value: cmds.rotate(0, value, 0, _lead().name, a=True),
    "rotate -a (picked)": lambda key, value: cmds.rotate(0, value, 0, a=True),
    "xform -ro": lambda key, value: cmds.xform(_lead().name, ro=(0, value, 0)),
})
SCALE_ENTRIES = dict(VALUE_ENTRIES, **{
    "Status Line input": lambda key, value: _input('SCALE', _one(key, value), False),
    "scale -a (named)": lambda key, value: cmds.scale(value, 1, 1, _lead().name, a=True),
    "scale -a (picked)": lambda key, value: cmds.scale(value, 1, 1, a=True),
    "xform -s": lambda key, value: cmds.xform(_lead().name, s=(value, 1, 1)),
})
WORLD_ENTRIES = {
    "Status Line input": lambda: _input('MOVE', ["5", "6", "7"], False),
    "move -a (named)": lambda: cmds.move(5, 6, 7, _lead().name, a=True),
    "move -a (picked)": lambda: cmds.move(5, 6, 7, a=True),
    "xform -ws -t (named)": lambda: cmds.xform(_lead().name, ws=True, t=(5, 6, 7)),
    "xform -ws -t (picked)": lambda: cmds.xform(ws=True, t=(5, 6, 7)),
}
WORLD_BY_ENTRIES = {
    "Status Line input": lambda: _input('MOVE', ["1", "2", "3"], True),
    "move -r (named)": lambda: cmds.move(1, 2, 3, _lead().name, r=True),
    "move -r (picked)": lambda: cmds.move(1, 2, 3, r=True),
    "xform -ws -r -t (named)": lambda: cmds.xform(_lead().name, ws=True, r=True, t=(1, 2, 3)),
}


def _world():
    """World position of every joint (Blender length)."""
    if bpy.context.mode == 'EDIT_ARMATURE':
        bpy.ops.object.mode_set(mode='POSE')
    bpy.context.view_layer.update()
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    return {pb.name: tuple(round(v, 4) + 0.0 for v in (arm.matrix_world @ pb.matrix).translation)
            for pb in arm.pose.bones}


def _channels(name, keys):
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    return tuple(round(cb.get_value(arm.pose.bones[name], k), 4) + 0.0 for k in keys)


def _run(scene, entry, *args):
    _clean()
    scene()
    entry(*args)
    joint_free.flush(bpy.context)       # a field's entry frees the joint from a one-shot timer: run it now
    return _world()


def test_translate_x_5_in_every_entry():
    want = {child_joint: {"joint1": (1.0, 2.0, 3.0), "joint2": (6.0, 5.0, 3.0), "joint3": (6.0, 8.0, 5.0)},
            root_joint: {"joint1": (5.0, 2.0, 3.0), "joint2": (5.0, 5.0, 3.0), "joint3": (5.0, 8.0, 5.0)}}
    for name, entry in TRANSLATE_ENTRIES.items():
        got = _run(child_joint, entry, "tx", 5.0)
        assert got == want[child_joint], (name, got)
        assert _channels("joint2", ("tx", "ty", "tz")) == (5.0, 3.0, 0.0), name
    for name, entry in VALUE_ENTRIES.items():
        got = _run(root_joint, entry, "tx", 5.0)
        assert got == want[root_joint], (name, got)
        assert _channels("joint1", ("tx", "ty", "tz")) == (5.0, 2.0, 3.0), name


# the world position of the three joints after the picked joint is put at the world point 5 6 7
WORLD_5_6_7 = {
    child_joint: {"joint1": (1.0, 2.0, 3.0), "joint2": (5.0, 6.0, 7.0), "joint3": (5.0, 9.0, 9.0)},
    root_joint: {"joint1": (5.0, 6.0, 7.0), "joint2": (5.0, 9.0, 7.0), "joint3": (5.0, 12.0, 9.0)},
    moved_skeleton: {"joint1": (11.0, 2.0, 3.0), "joint2": (5.0, 6.0, 7.0), "joint3": (5.0, 9.0, 9.0)},
    locked_translate_x: {"joint1": (1.0, 2.0, 3.0), "joint2": (1.0, 6.0, 7.0), "joint3": (1.0, 9.0, 9.0)},
    metres_shown_in_cm: {"joint1": (0.01, 0.02, 0.03), "joint2": (0.05, 0.06, 0.07), "joint3": (0.05, 0.09, 0.09)},
}


def test_world_point_5_6_7_in_every_scene_and_entry():
    for scene, want in WORLD_5_6_7.items():
        for name, entry in WORLD_ENTRIES.items():
            got = _run(scene, entry)
            assert got == want, (scene.__name__, name, got)
    # the child joint's Translate: the point in its parent's frame (5 6 7 - 1 2 3)
    for name, entry in WORLD_ENTRIES.items():
        _run(child_joint, entry)
        assert _channels("joint2", ("tx", "ty", "tz")) == (4.0, 4.0, 4.0), name
        arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
        assert not arm.data.bones["joint2"].use_connect, name       # freed: the value moves it
        assert arm.data.bones["joint3"].use_connect, name


def test_world_move_by_1_2_3_in_every_entry():
    want = {child_joint: {"joint1": (1.0, 2.0, 3.0), "joint2": (2.0, 7.0, 6.0), "joint3": (2.0, 10.0, 8.0)},
            root_joint: {"joint1": (2.0, 4.0, 6.0), "joint2": (2.0, 7.0, 6.0), "joint3": (2.0, 10.0, 8.0)}}
    for scene, numbers in want.items():
        for name, entry in WORLD_BY_ENTRIES.items():
            got = _run(scene, entry)
            assert got == numbers, (scene.__name__, name, got)


def test_rotate_y_30_in_every_entry():
    for name, entry in ROTATE_ENTRIES.items():
        got = _run(child_joint, entry, "ry", 30.0)
        assert got == {"joint1": (1.0, 2.0, 3.0), "joint2": (1.0, 5.0, 3.0), "joint3": (2.0, 8.0, 4.7321)}, (name, got)
        r = tuple(round(math.degrees(v), 3) + 0.0 for v in _channels("joint2", ("rx", "ry", "rz")))
        assert r == (0.0, 30.0, 0.0), (name, r)
        assert _channels("joint3", ("rx", "ry", "rz")) == (0.0, 0.0, 0.0), name


def test_scale_x_2_in_every_entry():
    for name, entry in SCALE_ENTRIES.items():
        _run(child_joint, entry, "sx", 2.0)
        assert _channels("joint2", ("sx", "sy", "sz")) == (2.0, 1.0, 1.0), name
        assert _channels("joint1", ("sx", "sy", "sz")) == (1.0, 1.0, 1.0), name
        assert _channels("joint3", ("sx", "sy", "sz")) == (1.0, 1.0, 1.0), name


def test_script_commands_leave_the_skeleton_object_alone():
    """With a joint picked, move / rotate / scale with no name change that joint, not the skeleton object."""
    for run in (lambda: cmds.move(5, 6, 7, a=True), lambda: cmds.rotate(0, 30, 0, a=True),
                lambda: cmds.scale(2, 1, 1, a=True), lambda: cmds.xform(ws=True, t=(5, 6, 7))):
        _clean()
        arm = _chain("joint2")
        before = [tuple(arm.location), tuple(arm.rotation_euler), tuple(arm.scale)]
        run()
        assert [tuple(arm.location), tuple(arm.rotation_euler), tuple(arm.scale)] == before


def test_skeleton_edit_mode_fields_and_input_move_the_joint():
    entries = {"Channel Box Translate X": lambda: setattr(bpy.context.scene, "allset_joint_tx", "5"),
               "Status Line input": lambda: _input('MOVE', ["6", "", ""], False)}
    for name, entry in entries.items():
        _clean()
        _chain("joint2", edit=True)
        entry()
        got = _world()
        assert got == {"joint1": (1.0, 2.0, 3.0), "joint2": (6.0, 5.0, 3.0), "joint3": (6.0, 8.0, 5.0)}, (name, got)
        assert _channels("joint2", ("tx", "ty", "tz")) == (5.0, 3.0, 0.0), name


def _edit_joint2():
    return _chain("joint2", edit=True)


def _in_edit_mode(name):
    assert bpy.context.mode == 'EDIT_ARMATURE', (name, "the entry left skeleton Edit mode")


def test_skeleton_edit_mode_translate_x_5_in_every_entry():
    """Skeleton Edit mode: Translate X = 5 on joint2 moves the joint itself (the joints below follow) through the
    Translate field of that mode and through the script commands on the named joint, and reads back 5 there."""
    entries = {"Channel Box Translate X": lambda: setattr(bpy.context.scene, "allset_joint_tx", "5"),
               "setAttr": lambda: cmds.setAttr("joint2.translateX", 5.0),
               "setAttr (group)": lambda: cmds.setAttr("joint2.translate", 5.0, 3.0, 0.0),
               "xform -t": lambda: cmds.xform("joint2", t=(5, 3, 0))}
    for name, entry in entries.items():
        _clean()
        arm = _edit_joint2()
        home = tuple(arm.location)
        entry()
        _in_edit_mode(name)
        got = tuple(round(v, 4) for v in cmds.getAttr("joint2.translate")[0])
        assert got == (5.0, 3.0, 0.0), (name, got)
        assert cmds.getAttr("joint2.translateX") == 5.0, name
        got = _world()
        assert got == {"joint1": (1.0, 2.0, 3.0), "joint2": (6.0, 5.0, 3.0), "joint3": (6.0, 8.0, 5.0)}, (name, got)
        assert _channels("joint2", ("tx", "ty", "tz")) == (5.0, 3.0, 0.0), name
        assert tuple(arm.location) == home, name


def test_skeleton_edit_mode_world_point_in_every_entry():
    """Skeleton Edit mode: joint2 put at the world point 5 6 7, and moved by 1 2 3, by the Status Line input and the
    script commands (joint named, and no name = the picked joint); the skeleton object stays."""
    cases = ((WORLD_ENTRIES, {"joint1": (1.0, 2.0, 3.0), "joint2": (5.0, 6.0, 7.0), "joint3": (5.0, 9.0, 9.0)}),
             (WORLD_BY_ENTRIES, {"joint1": (1.0, 2.0, 3.0), "joint2": (2.0, 7.0, 6.0), "joint3": (2.0, 10.0, 8.0)}))
    for entries, want in cases:
        for name, entry in entries.items():
            _clean()
            _chain("joint2", edit=True)
            arm = bpy.context.object
            home = tuple(arm.location)
            if "named" in name:        # the entries name the lead joint: joint2
                entry = {"move -a (named)": lambda: cmds.move(5, 6, 7, "joint2", a=True),
                         "xform -ws -t (named)": lambda: cmds.xform("joint2", ws=True, t=(5, 6, 7)),
                         "move -r (named)": lambda: cmds.move(1, 2, 3, "joint2", r=True),
                         "xform -ws -r -t (named)": lambda: cmds.xform("joint2", ws=True, r=True, t=(1, 2, 3))}[name]
            entry()
            _in_edit_mode(name)
            assert tuple(arm.location) == home, name
            got = _world()
            assert got == want, (name, got)
