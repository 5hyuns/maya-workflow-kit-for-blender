"""The value of a Translate / Rotate / Scale channel a constraint drives is the value the constraint gives it, like
Maya, in every place that shows or reads it: the Channel Box row, the Channel Box field, the Attribute Editor field
and the script commands getAttr (one channel and the group of three). One owner: ui/cb_values.channel_value.

Scenes: Constrain > Parent with the target moved afterwards; a point constraint in a metre scene, in a centimetre
scene, under a parent and on a quaternion node; an orient
constraint; a second, unconstrained node picked together with the constrained one. Expected values are plain numbers
in the scene's units.
"""
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
cb_entry = import_module(kit.MODULE + ".ui.cb_entry")
dag = import_module(kit.MODULE + ".operators.dag")
multi = import_module(kit.MODULE + ".operators.constrain_multi")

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


def test_one_owner_reads_a_constrained_channel():
    """The Channel Box row, its field, the Attribute Editor field and getAttr all go through
    cb_values.channel_value: no other place works out a constrained channel's value."""
    import pathlib
    src = pathlib.Path(import_module(kit.MODULE).__file__).parent
    hits = [p.relative_to(src).as_posix() for p in src.rglob("*.py")
            if "evaluated_local(" in p.read_text(encoding="utf-8")]
    assert sorted(hits) == ["command_line/cmds_rig_common.py", "ui/cb_values.py"], hits
