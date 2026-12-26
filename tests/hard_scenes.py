"""Hard scenes for the tests that run one behaviour through every entry (``test_hard_scenes_*_one_rule.py``): a hidden
object in the selection, the active object not in the selection, several objects, a moved pivot, a parent, a
constraint, quaternion rotation, a locked channel, a nonkeyable and a hidden channel, a scene in centimetres (one
Blender unit a metre, or one Blender unit a centimetre), an animation layer (selected, or BaseAnimation selected),
joints (a root joint, a child joint, a posed child joint, the skeleton in Object Mode and in skeleton edit).
Each scene starts from an empty file and leaves the selection the command acts on."""

import math
from importlib import import_module

import bpy

import kit


def mod(name):
    return import_module(kit.MODULE + "." + name)


cmds = mod("command_line.cmds_shim")
cb = mod("ui.channel_box")
dag = mod("operators.dag")
al = mod("operators.anim_layers")
time_keys = mod("operators.time_keys")
key_nodes = mod("operators.key_nodes")
key_scope = mod("operators.key_scope")
joint_free = mod("operators.joint_free")
undo_steps = mod("undo_steps")
shelf_data = mod("ui.shelf_data")
shelf_store = mod("ui.shelf_store")

TEN = ("tx", "ty", "tz", "rx", "ry", "rz", "sx", "sy", "sz", "v")


def reset():
    if bpy.context.active_object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.wm.read_homefile(use_empty=True)
    cb.reset_open()
    cb.set_selected_channels([])
    scene = bpy.context.scene
    scene.allset_auto_key = False
    bpy.context.window_manager.allset_time_range_on = False
    scene.frame_set(1)


def cube(name, t=(1.0, 2.0, 3.0), r=(10.0, 20.0, 30.0)):
    """A cube with Translate ``t`` and Rotate ``r`` (the scene's units, degrees)."""
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.active_object
    ob.name = name
    for axis, v in zip("xyz", t):
        cmds.setAttr(f"{name}.t{axis}", v)
    for axis, v in zip("xyz", r):
        cmds.setAttr(f"{name}.r{axis}", v)
    return ob


def pick(*obs):
    dag.set_picked(bpy.context, list(obs))
    bpy.context.view_layer.objects.active = obs[-1]


def chain():
    """joint1 > joint2 > joint3, a bent chain."""
    cmds.select(clear=True)
    for p in ((1, 2, 3), (1, 5, 3), (1, 8, 5)):
        cmds.joint(p=p)
    return bpy.context.object


def pick_joint(arm, name):
    if bpy.context.mode != 'POSE':
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode='POSE')
    for pb in arm.pose.bones:
        cb.set_bone_selected(pb, pb.name == name)
    arm.data.bones.active = arm.data.bones[name]


# --- the scenes ----------------------------------------------------------------------------------------------------

def plain():
    pick(cube("pCube1"))


def hidden():
    a, b = cube("pCube1"), cube("pCube2", t=(4.0, 5.0, 6.0))
    pick(a, b)
    cmds.setAttr("pCube1.v", 0)


def active_out():
    a, b = cube("pCube1"), cube("pCube2", t=(4.0, 5.0, 6.0))
    pick(b)
    bpy.context.view_layer.objects.active = a
    a.select_set(False)


def several():
    pick(cube("pCube1"), cube("pCube2", t=(4.0, 5.0, 6.0)), cube("pCube3", t=(7.0, 8.0, 9.0)))


def pivot():
    a = cube("pCube1")
    a.delta_location = (0.5, 0.25, 0.0)
    pick(a)


def parent():
    cube("pCube1"), cube("pCube2", t=(4.0, 5.0, 6.0))
    cmds.parent("pCube2", "pCube1")
    pick(bpy.data.objects["pCube2"])


def constraint():
    cube("pCube1"), cube("pCube2", t=(4.0, 5.0, 6.0))
    cmds.parentConstraint("pCube1", "pCube2", mo=True)
    pick(bpy.data.objects["pCube2"])


def quaternion():
    a = cube("pCube1", r=(0.0, 0.0, 0.0))
    a.rotation_mode = 'QUATERNION'
    a.rotation_quaternion = (0.9238795, 0.3826834, 0.0, 0.0)       # 45 degrees about X
    pick(a)


def lock_tx():
    cmds.setAttr("pCube1.tx", lock=True)


def locked():
    pick(cube("pCube1"))
    lock_tx()


def grey_ty_hidden_tz():
    cmds.setAttr("pCube1.ty", k=False)
    cmds.setAttr("pCube1.ty", cb=True)
    cmds.setAttr("pCube1.tz", k=False)
    cmds.setAttr("pCube1.tz", cb=False)


def nonkeyable():
    """Translate Y shown nonkeyable (grey), Translate Z hidden."""
    pick(cube("pCube1"))
    grey_ty_hidden_tz()


def _units(scale):
    us = bpy.context.scene.unit_settings
    us.system, us.scale_length, us.length_unit = 'METRIC', scale, 'CENTIMETERS'


def centimetres():
    """Lengths in centimetres, one Blender unit a metre: Translate X 1 is 0.01 Blender units."""
    _units(1.0)
    pick(cube("pCube1"))


def centimetre_units():
    """Lengths in centimetres, one Blender unit a centimetre: Translate X 1 is 1 Blender unit."""
    _units(0.01)
    pick(cube("pCube1"))


def _layer(selected):
    ob = cube("pCube1")
    for t, v in ((1, 1.0), (10, 11.0)):
        ob.location[0] = v
        ob.keyframe_insert("location", index=0, frame=t)
    ob.location[0] = 1.0
    pick(ob)
    assert bpy.ops.allset.anim_layer_create(from_selected=True) == {'FINISHED'}
    scene = bpy.context.scene
    names = [e.name for e in scene.allset_anim_layers]
    scene.allset_anim_layer_index = names.index(selected)
    al.sync(scene)
    scene.frame_set(1)
    pick(ob)


def layer():
    """Translate X keyed 1 / 11 at 1 / 10 on BaseAnimation, pCube1 in AnimLayer1, AnimLayer1 selected."""
    _layer("AnimLayer1")


def layer_base():
    """The same, BaseAnimation selected."""
    _layer(al.BASE)


def joint_root():
    arm = chain()
    pick_joint(arm, "joint1")


def joint_child():
    arm = chain()
    pick_joint(arm, "joint2")


def joint_posed():
    """joint3 picked, moved 0.5 along its Translate X and turned 25 degrees about its Rotate Z."""
    arm = chain()
    pick_joint(arm, "joint3")
    pb = arm.pose.bones["joint3"]
    cb.enter_value(pb, "tx", cb.get_value(pb, "tx") + 0.5)
    cb.enter_value(pb, "rz", math.radians(25.0))


def skeleton_object():
    arm = chain()
    pick_joint(arm, "joint2")
    bpy.ops.object.mode_set(mode='OBJECT')


def skeleton_edit():
    arm = chain()
    pick_joint(arm, "joint2")
    bpy.ops.object.mode_set(mode='EDIT')


SCENES = (plain, hidden, active_out, several, pivot, parent, constraint, quaternion, locked, nonkeyable, centimetres,
          centimetre_units, layer, layer_base, joint_root, joint_child, joint_posed, skeleton_object, skeleton_edit)
# the scenes whose channel flags go on after the keys are there (a scene with keys to cut)
LATE = {"locked": lock_tx, "nonkeyable": grey_ty_hidden_tz}


def build(make, late=False):
    """A fresh file with scene ``make``; ``late``: without the channel flags of ``LATE`` (the caller sets them)."""
    reset()
    if late and make.__name__ in LATE:
        plain()
    else:
        make()


# --- what a run left -------------------------------------------------------------------------------------------------

def curves(handles=True):
    """{"action|slot|path[index]": [(time, value, key type, interpolation, in type, out type, in dy, out dy)]} of
    every curve in the file (the animation layers' too)."""
    out = {}
    for act in bpy.data.actions:
        for lay in act.layers:
            for strip in lay.strips:
                for bag in strip.channelbags:
                    for fc in bag.fcurves:
                        name = f"{act.name}|{fc.data_path}[{fc.array_index}]"
                        keys = []
                        for kp in fc.keyframe_points:
                            k = (round(kp.co.x, 3), round(kp.co.y, 4), kp.type, kp.interpolation,
                                 kp.handle_left_type, kp.handle_right_type)
                            if handles:
                                k += (round(kp.handle_left.y - kp.co.y, 3), round(kp.handle_right.y - kp.co.y, 3))
                            keys.append(k)
                        out[name] = keys
    return out


def values():
    """{node name: its ten main channel values} of every object and joint in the file."""
    out = {}
    nodes = list(bpy.data.objects)
    for ob in bpy.data.objects:
        if ob.type == 'ARMATURE':
            nodes += list(ob.pose.bones)
    for n in nodes:
        row = []
        for k in TEN:
            if cb.has_channel(n, k):
                v = cb.get_value(n, k)
                row.append(v if isinstance(v, bool) else round(float(v), 4))
        out[n.name] = row
    return out


def nodes():
    return key_nodes.nodes(bpy.context)


class Steps:
    """The undo steps one entry leaves: the kit's named steps (``undo_steps.push``) and the operators Blender
    registered (each is one undo step named after the operator)."""

    def __enter__(self):
        self.names = []
        self._push = undo_steps.push
        undo_steps.push = lambda label: (self.names.append(label), self._push(label))[1]
        self._count = len(bpy.context.window_manager.operators)
        return self

    def __exit__(self, *_exc):
        undo_steps.push = self._push
        ops = list(bpy.context.window_manager.operators)
        self.names += [op.bl_label for op in ops[self._count:]]
        return False


def shelf(label):
    name, index = next((tab[0], i) for tab in shelf_data.SHELVES
                       for i, lab, _a, _icon in shelf_store.all_buttons(tab[0]) if lab == label)
    return bpy.ops.allset.shelf_button(shelf=name, index=index)


def picked_rows(op, keys, **props):
    """Channel Box command ``op`` with rows ``keys`` picked."""
    cb.set_selected_channels(list(keys))
    try:
        return getattr(bpy.ops.allset, op)('EXEC_DEFAULT', True, **props)
    finally:
        cb.set_selected_channels([])


def groups(results):
    """[[entry names]] with the same result, for an assert message."""
    out = []
    for name, got in results.items():
        for names, seen in out:
            if seen == got:
                names.append(name)
                break
        else:
            out.append(([name], got))
    return [names for names, _seen in out]
