"""Translate / Rotate / Scale values in the hard scenes, through every entry, like Maya: the Channel Box, the
Attribute Editor field, the Status Line input (absolute and relative), and the script commands setAttr, move / rotate /
scale and xform. Scenes: several nodes picked, a moved pivot, a parent with its own transform, quaternion rotation, a
locked channel, a centimetre scene and a metre scene shown in centimetres, an animation layer, a hidden picked node,
an active node that is not picked, a constraint. Every entry gives the same values on the same nodes; where two
entries still differ, ``OPEN`` names the difference and the test holds it as it is.

The entries here are value fields and script commands: none of them pushes an undo step of the kit's own."""
from importlib import import_module
import math

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
il = import_module(kit.MODULE + ".ui.input_line")
dag = import_module(kit.MODULE + ".operators.dag")
pivot = import_module(kit.MODULE + ".operators.pivot")

# Differences between entries that are still there, each with why it is left. A test below holds each one as it is
# now, so a change to it shows.
OPEN = {
    "hidden picked node / Status Line input":
        "the Status Line input changes only the shown picked nodes; the Channel Box and the script commands change "
        "a hidden picked node too. In Maya the input changes a hidden picked node too: a known difference from "
        "Maya.",
    "active node not picked / Channel Box":
        "the Channel Box (and the Attribute Editor) take the active node as the lead when it is not picked; the "
        "Status Line input and the script commands change only the picked nodes. Maya has no such state.",
    "constrained Translate / setAttr":
        "setAttr refuses a Translate a constraint drives; the Channel Box, the Attribute Editor and xform write the "
        "value under the constraint (every one of them reads the value the constraint gives). Maya takes the typed "
        "value from every entry without an error, and the constraint's value is back at the next update: a known "
        "difference from Maya.",
}


def _clean():
    if bpy.context.object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    sc = bpy.context.scene
    sc.allset_auto_key = False
    while len(sc.allset_anim_layers) > 0 and bpy.ops.allset.anim_layer_delete.poll():
        if bpy.ops.allset.anim_layer_delete() != {'FINISHED'}:
            break
    sc.allset_anim_layers.clear()
    sc.allset_anim_layer_index = 0
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for coll in (bpy.data.actions, bpy.data.meshes):
        for d in list(coll):
            coll.remove(d)
    us = sc.unit_settings
    us.system, us.length_unit, us.scale_length = 'METRIC', 'METERS', 1.0
    sc.frame_set(1)
    cb.set_selected_channels([])


def _cube(name="pCube1", loc=(1.0, 2.0, 3.0)):
    me = bpy.data.meshes.new(name.replace("pCube", "pCubeShape"))
    me.from_pydata([(-.5, -.5, -.5), (.5, .5, .5)], [], [])
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    bpy.context.view_layer.update()
    return ob


def _pick(*obs, active=None):
    dag.set_picked(bpy.context, list(obs))
    bpy.context.view_layer.objects.active = active if active is not None else obs[-1]
    bpy.context.view_layer.update()


# --- scenes: each builds its nodes and picks them -------------------------------------------------------------------

def plain():
    _pick(_cube())


def several():
    _pick(_cube(), _cube("pCube2", (4.0, 5.0, 6.0)), _cube("pCube3", (7.0, 8.0, 9.0)))


def moved_pivot():
    a = _cube()
    pivot.match_pivot(a, (2.0, 2.0, 3.0))       # the pivot sits 1 to the +X side of the Translate point
    _pick(a)


def parent():
    p = _cube("pCube2", (10.0, 0.0, 0.0))
    p.rotation_euler = (0.0, 0.0, math.radians(90.0))
    p.scale = (2.0, 2.0, 2.0)
    a = _cube()
    cmds.parent("pCube1", "pCube2")
    _pick(a)


def quaternion():
    a = _cube()
    a.rotation_mode = 'QUATERNION'
    _pick(a)


def cm_scene():
    us = bpy.context.scene.unit_settings
    us.length_unit, us.scale_length = 'CENTIMETERS', 0.01
    _pick(_cube())


def metres_shown_in_cm():
    bpy.context.scene.unit_settings.length_unit = 'CENTIMETERS'
    _pick(_cube(loc=(0.01, 0.02, 0.03)))


def anim_layer():
    a = _cube()
    for frame, value in ((1, 1.0), (10, 10.0)):
        a.location[0] = value
        a.keyframe_insert("location", index=0, frame=frame)
    a.location[0] = 1.0
    _pick(a)
    assert bpy.ops.allset.anim_layer_create(from_selected=True) == {'FINISHED'}
    bpy.context.scene.frame_set(1)


SCENES = (plain, several, moved_pivot, parent, quaternion, cm_scene, metres_shown_in_cm, anim_layer)


# --- entries ----------------------------------------------------------------------------------------------------------

_ATTR = {"tx": "translateX", "ry": "rotateY", "sx": "scaleX"}
_GROUP = {"t": "translate", "r": "rotate", "s": "scale"}


def _picked():
    return cmds.ls(sl=True)


def _by_channel_box(key, value):
    cb.apply_entry(key, f"{value:g}")


def _by_attribute_editor(key, value):
    """The Attribute Editor shows one node: type the value on each picked node in turn."""
    for name in _picked():
        setattr(bpy.data.objects[name], f"allset_ae_{key}_text", f"{value:g}")


def _by_set_attr(key, value):
    for name in _picked():
        cmds.setAttr(f"{name}.{_ATTR[key]}", value)


def _three(name, key, value):
    now = list(cmds.getAttr(f"{name}.{_GROUP[key[0]]}")[0])
    now["xyz".index(key[1])] = value
    return now


def _by_xform(key, value):
    for name in _picked():
        cmds.xform(name, **{{"t": "t", "r": "ro", "s": "s"}[key[0]]: _three(name, key, value)})


def _by_command(key, value):
    """rotate / scale -a with the other two channels as they are (move -a is a world point: the world tests)."""
    for name in _picked():
        {"r": cmds.rotate, "s": cmds.scale}[key[0]](*_three(name, key, value), name, a=True)


def _input(kind, texts, relative):
    orig = il.tool_kind
    il.tool_kind = lambda _c: kind
    try:
        il.transform(bpy.context, texts, relative)
    finally:
        il.tool_kind = orig


def _by_input(key, value):
    texts = ["", "", ""]
    texts["xyz".index(key[1])] = f"{value:g}"
    _input({"r": 'ROTATE', "s": 'SCALE'}[key[0]], texts, False)


VALUE_ENTRIES = {"Channel Box": _by_channel_box, "Attribute Editor": _by_attribute_editor, "setAttr": _by_set_attr,
                 "xform": _by_xform}
TURN_ENTRIES = dict(VALUE_ENTRIES, **{"rotate / scale -a": _by_command, "Status Line input": _by_input})


def _values():
    """Every node: (Translate, Rotate in degrees, Scale) as Blender holds them."""
    bpy.context.view_layer.update()
    return {o.name: (tuple(round(v, 4) for v in o.location),
                     tuple(round(math.degrees(cb.get_value(o, k)), 3) + 0.0 for k in ("rx", "ry", "rz")),
                     tuple(round(v, 4) for v in o.scale)) for o in bpy.data.objects}


def _run(scene, entry, *args):
    _clean()
    scene()
    before = _values()
    entry(*args)
    after = _values()
    return {n: v for n, v in after.items() if before[n] != v}


# what Translate X = 5 leaves in each scene: node -> its Blender location
TRANSLATE_X_5 = {
    plain: {"pCube1": (5.0, 2.0, 3.0)},
    several: {"pCube1": (5.0, 2.0, 3.0), "pCube2": (5.0, 5.0, 6.0), "pCube3": (5.0, 8.0, 9.0)},
    moved_pivot: {"pCube1": (5.0, 2.0, 3.0)},
    parent: {"pCube1": (5.0, 4.5, 1.5)},
    quaternion: {"pCube1": (5.0, 2.0, 3.0)},
    cm_scene: {"pCube1": (5.0, 2.0, 3.0)},
    metres_shown_in_cm: {"pCube1": (0.05, 0.02, 0.03)},
    anim_layer: {"pCube1": (5.0, 2.0, 3.0)},
}


def test_translate_x_5_in_every_scene_and_entry():
    for scene, want in TRANSLATE_X_5.items():
        for name, entry in VALUE_ENTRIES.items():
            got = {n: v[0] for n, v in _run(scene, entry, "tx", 5.0).items()}
            assert got == want, (scene.__name__, name, got)


def test_rotate_y_30_in_every_scene_and_entry():
    """The node under the parent keeps the Rotate Z -90 that parenting gave it."""
    for scene in SCENES:
        want = (0.0, 30.0, -90.0) if scene is parent else (0.0, 30.0, 0.0)
        for name, entry in TURN_ENTRIES.items():
            got = {n: v[1] for n, v in _run(scene, entry, "ry", 30.0).items()}
            assert got == {n: want for n in TRANSLATE_X_5[scene]}, (scene.__name__, name, got)


def test_scale_x_2_in_every_scene_and_entry():
    """The node under the parent (scale 2) keeps the Scale Y / Z 0.5 that parenting gave it."""
    for scene in SCENES:
        want = (2.0, 0.5, 0.5) if scene is parent else (2.0, 1.0, 1.0)
        for name, entry in TURN_ENTRIES.items():
            got = {n: v[2] for n, v in _run(scene, entry, "sx", 2.0).items()}
            assert got == {n: want for n in TRANSLATE_X_5[scene]}, (scene.__name__, name, got)


# --- a world point ----------------------------------------------------------------------------------------------------

WORLD_ENTRIES = {
    "Status Line input": lambda: _input('MOVE', ["5", "6", "7"], False),
    "move -a": lambda: cmds.move(5, 6, 7, a=True),
    "xform -ws -t": lambda: cmds.xform(ws=True, t=(5, 6, 7)),
}
# the Blender location that puts each scene's nodes at the world point 5 6 7
WORLD_5_6_7 = {
    plain: {"pCube1": (5.0, 6.0, 7.0)},
    several: {"pCube1": (5.0, 6.0, 7.0), "pCube2": (5.0, 6.0, 7.0), "pCube3": (5.0, 6.0, 7.0)},
    parent: {"pCube1": (3.0, 2.5, 3.5)},
    quaternion: {"pCube1": (5.0, 6.0, 7.0)},
    cm_scene: {"pCube1": (5.0, 6.0, 7.0)},
    metres_shown_in_cm: {"pCube1": (0.05, 0.06, 0.07)},
    anim_layer: {"pCube1": (5.0, 6.0, 7.0)},
}


def test_world_point_5_6_7_in_every_scene_and_entry():
    for scene, want in WORLD_5_6_7.items():
        for name, entry in WORLD_ENTRIES.items():
            got = {n: v[0] for n, v in _run(scene, entry).items()}
            assert got == want, (scene.__name__, name, got)


def test_world_point_with_a_moved_pivot():
    """Like Maya: an absolute value in the Status Line input places the pivot at the point, move -a and xform -ws -t
    place the Translate point there. The pivot sits 1 to the +X side: Translate X 4 against 5."""
    want = {"Status Line input": (4.0, 6.0, 7.0), "move -a": (5.0, 6.0, 7.0), "xform -ws -t": (5.0, 6.0, 7.0)}
    for name, entry in WORLD_ENTRIES.items():
        got = _run(moved_pivot, entry)
        assert got["pCube1"][0] == want[name], (name, got)
        assert tuple(round(v, 4) for v in bpy.data.objects["pCube1"].delta_location) == (1.0, 0.0, 0.0), name


def test_world_move_by_1_2_3_in_every_scene_and_entry():
    entries = {"Status Line input": lambda: _input('MOVE', ["1", "2", "3"], True),
               "move -r": lambda: cmds.move(1, 2, 3, r=True),
               "xform -ws -r -t": lambda: cmds.xform(ws=True, r=True, t=(1, 2, 3))}
    want = {
        plain: {"pCube1": (2.0, 4.0, 6.0)},
        several: {"pCube1": (2.0, 4.0, 6.0), "pCube2": (5.0, 7.0, 9.0), "pCube3": (8.0, 10.0, 12.0)},
        moved_pivot: {"pCube1": (2.0, 4.0, 6.0)},
        parent: {"pCube1": (2.0, 4.0, 3.0)},
        cm_scene: {"pCube1": (2.0, 4.0, 6.0)},
        metres_shown_in_cm: {"pCube1": (0.02, 0.04, 0.06)},
    }
    for scene, numbers in want.items():
        for name, entry in entries.items():
            got = {n: v[0] for n, v in _run(scene, entry).items()}
            assert got == numbers, (scene.__name__, name, got)


# --- a locked channel -------------------------------------------------------------------------------------------------

def _locked():
    a = _cube()
    a.lock_location[0] = a.lock_rotation[1] = a.lock_scale[0] = True
    _pick(a)


def test_a_locked_channel_keeps_its_value_in_every_entry():
    """Like Maya: a locked channel keeps its value with no message; setAttr on it raises. A world point moves the
    node on the axes that are free."""
    for key, entries in (("tx", VALUE_ENTRIES), ("ry", TURN_ENTRIES), ("sx", TURN_ENTRIES)):
        for name, entry in entries.items():
            if name == "setAttr":
                continue
            assert _run(_locked, entry, key, 5.0) == {}, (key, name)
        try:
            _run(_locked, _by_set_attr, key, 5.0)
        except RuntimeError as error:
            assert "locked or connected" in str(error), error
        else:
            raise AssertionError("setAttr on a locked channel must raise")
    for name, entry in WORLD_ENTRIES.items():
        got = _run(_locked, entry)
        assert got["pCube1"][0] == (1.0, 6.0, 7.0), (name, got)


# --- the differences that are still open ---------------------------------------------------------------------------------

def _hidden_picked():
    a, b = _cube(), _cube("pCube2", (4.0, 5.0, 6.0))
    _pick(a, b, active=a)
    b.hide_viewport = True
    bpy.context.view_layer.update()
    dag.set_picked(bpy.context, [b, a])
    bpy.context.view_layer.objects.active = a


def test_open_hidden_picked_node():
    assert "hidden picked node / Status Line input" in OPEN
    both = {"pCube1": (5.0, 6.0, 7.0), "pCube2": (5.0, 6.0, 7.0)}
    for name, entry in WORLD_ENTRIES.items():
        got = {n: v[0] for n, v in _run(_hidden_picked, entry).items()}
        want = {"pCube1": (5.0, 6.0, 7.0)} if name == "Status Line input" else both
        assert got == want, (name, got)
    got = {n: v[0] for n, v in _run(_hidden_picked, _by_channel_box, "tx", 5.0).items()}
    assert got == {"pCube1": (5.0, 2.0, 3.0), "pCube2": (5.0, 5.0, 6.0)}, got


def _active_not_picked():
    a, b = _cube(), _cube("pCube2", (4.0, 5.0, 6.0))
    dag.set_picked(bpy.context, [a])
    bpy.context.view_layer.objects.active = b


def test_open_active_node_not_picked():
    assert "active node not picked / Channel Box" in OPEN
    got = {n: v[0] for n, v in _run(_active_not_picked, _by_channel_box, "tx", 5.0).items()}
    assert got == {"pCube1": (5.0, 2.0, 3.0), "pCube2": (5.0, 5.0, 6.0)}, got
    for name, entry in (("setAttr", _by_set_attr), ("xform", _by_xform)):
        got = {n: v[0] for n, v in _run(_active_not_picked, entry, "tx", 5.0).items()}
        assert got == {"pCube1": (5.0, 2.0, 3.0)}, (name, got)
    for name, entry in WORLD_ENTRIES.items():
        got = {n: v[0] for n, v in _run(_active_not_picked, entry).items()}
        assert got == {"pCube1": (5.0, 6.0, 7.0)}, (name, got)


def _constrained():
    _cube("pCube2", (4.0, 5.0, 6.0))
    a = _cube()
    cmds.pointConstraint("pCube2", "pCube1", mo=True)
    _pick(a)


def test_open_constrained_translate():
    assert "constrained Translate / setAttr" in OPEN
    for name, entry in VALUE_ENTRIES.items():
        if name == "setAttr":
            try:
                _run(_constrained, entry, "tx", 5.0)
            except RuntimeError as error:
                assert "locked or connected" in str(error), error
            else:
                raise AssertionError("setAttr on a constrained Translate raises today")
            continue
        got = {n: v[0] for n, v in _run(_constrained, entry, "tx", 5.0).items()}
        assert got == {"pCube1": (5.0, 2.0, 3.0)}, (name, got)
