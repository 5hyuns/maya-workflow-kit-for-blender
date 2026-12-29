"""Translate / Rotate / Scale values in the hard scenes, through every entry: the Channel Box, the Attribute Editor
field, the Status Line input (absolute and relative), and the script commands setAttr, move / rotate / scale and
xform. Scenes: several nodes picked, a moved pivot, a parent with its own transform, quaternion rotation, a locked
channel, a centimetre scene and a metre scene shown in centimetres, an animation layer, a hidden picked node (every
entry changes it too), an active node that is not picked, a constraint. Every entry gives the same values on the
same nodes; where two entries still differ, ``OPEN`` names the known limit and the test holds it as it is.

The lines (scene, what is given, entry) of the hidden picked node and of the constrained node carry a mark:
``BY_THE_RULE`` or, with its reason, ``KIT_RULE`` (the kit's own rule). A line of those tests with no mark fails.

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

# Known limits, held as the kit has them: a test below holds each one as it is now, so a change to it shows.
OPEN = {
    "active node not picked / Channel Box":
        "the Channel Box (and the Attribute Editor) take the active node as the lead when it is not picked; the "
        "Status Line input and the script commands change only the picked nodes. A known limit.",
}


# --- the mark of every line of the hidden picked node and of the constrained node ------------------------------------
# A line is "scene / what is given / entry". Scenes: "hidden, shown lead" (pCube1 and the hidden pCube2 picked, pCube1
# the lead), "hidden lead" (the hidden pCube2 picked last), "point constraint with Maintain offset".
HIDDEN = ("hidden, shown lead", "hidden lead")
FIELD = ("Status Line input", "Status Line field")


def _lines(table):
    return {f"{row} / {entry}" for row, entries in table.items() for entry in entries}


# The values and the move of the rule at the top.
BY_THE_RULE = _lines({
    "hidden, shown lead / Translate X 5": FIELD,
    "hidden lead / Translate X 5": FIELD,
    "hidden, shown lead / move by X 1": FIELD,
    "hidden lead / move by X 1": FIELD,
    "point constraint with Maintain offset / Translate X 5": ("Channel Box",),
    "point constraint with Maintain offset / Rotate Y 30": ("Channel Box", "setAttr", "rotate or scale -a"),
})

_AS_SHOWN = "the entry changes a node that is hidden while picked like a shown one; the kit's own rule"
_PLACED = ("a hidden node is placed from its own values and the nodes above it, so the second point lands where the "
           "first one would; the kit's own rule")
# Lines that follow the kit's own rule: "scene / what is given / entry, entry" -> what the kit does. The list may only
# get shorter.
KIT_RULE = {
    "hidden, shown lead / world point 5 6 7 / Status Line input, move -a, xform -ws -t": _AS_SHOWN,
    "hidden lead / world point 5 6 7 / Status Line input, move -a, xform -ws -t": _AS_SHOWN,
    "hidden, shown lead / Translate X 5 / Channel Box, Attribute Editor, setAttr, xform": _AS_SHOWN,
    "hidden lead / Translate X 5 / Channel Box, Attribute Editor, setAttr, xform": _AS_SHOWN,
    "hidden, shown lead / move by X 1 / move -r": _AS_SHOWN,
    "hidden lead / move by X 1 / move -r": _AS_SHOWN,
    "hidden, shown lead / Rotate Y 30 / Channel Box, Attribute Editor, setAttr, xform, rotate or scale -a, "
    "Status Line input": _AS_SHOWN,
    "hidden lead / Rotate Y 30 / Channel Box, Attribute Editor, setAttr, xform, rotate or scale -a, "
    "Status Line input": _AS_SHOWN,
    "hidden, shown lead / Scale X 2 / Channel Box, Attribute Editor, setAttr, xform, rotate or scale -a, "
    "Status Line input": _AS_SHOWN,
    "hidden lead / Scale X 2 / Channel Box, Attribute Editor, setAttr, xform, rotate or scale -a, "
    "Status Line input": _AS_SHOWN,
    "hidden, shown lead / world X 5, then 7 / Status Line input, Status Line field, move -a, xform -ws -t, "
    "Channel Box": _PLACED,
    "hidden lead / world X 5, then 7 / Status Line input, Status Line field, move -a, xform -ws -t, "
    "Channel Box": _PLACED,
    "child under a turned parent, nothing hidden / world X 5, then 7, then the parent moved / Status Line input, "
    "Status Line field, move -a, xform -ws -t":
        "the child's values put it at the world point under a parent that is turned and scaled; the kit's own rule",
    "child under a turned parent, the child hidden / world X 5, then 7, then the parent moved / Status Line input, "
    "Status Line field, move -a, xform -ws -t": _PLACED,
    "child under a turned parent, the parent hidden / world X 5, then 7, then the parent moved / Status Line input, "
    "Status Line field, move -a, xform -ws -t": _PLACED,
    "child under a turned parent, both hidden / world X 5, then 7, then the parent moved / Status Line input, "
    "Status Line field, move -a, xform -ws -t": _PLACED,
    "point constraint with Maintain offset / Translate X 5 / Attribute Editor, setAttr, xform, Status Line input, "
    "Status Line field, move -a, move -r, xform -ws -t":
        "the value stays on the node and nothing is said, as from the Channel Box; the kit's own rule",
    "point constraint with Maintain offset / Rotate Y 30 / Attribute Editor, xform, Status Line input":
        "Rotate, which the point constraint leaves alone, is written, as from the Channel Box; the kit's own rule",
}


def _kit_rule_lines():
    out = {}
    for key, why in KIT_RULE.items():
        row, entries = key.rsplit(" / ", 1)
        for entry in entries.split(", "):
            out[f"{row} / {entry}"] = why
    return out


_RAN = set()


def _line(*parts):
    """Every line of the hidden picked node and of the constrained node passes here: it has to carry a mark."""
    name = " / ".join(parts)
    assert name in BY_THE_RULE or name in _kit_rule_lines(), ("a line with no mark", name)
    _RAN.add(name)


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
    """rotate or scale -a with the other two channels as they are (move -a is a world point: the world tests)."""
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
TURN_ENTRIES = dict(VALUE_ENTRIES, **{"rotate or scale -a": _by_command, "Status Line input": _by_input})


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


# --- a hidden picked node ---------------------------------------------------------------------------------------------

def _hidden_picked():
    a, b = _cube(), _cube("pCube2", (4.0, 5.0, 6.0))
    _pick(a, b, active=a)
    b.hide_viewport = True
    bpy.context.view_layer.update()
    dag.set_picked(bpy.context, [b, a])
    bpy.context.view_layer.objects.active = a


def _hidden_picked_lead():
    """The hidden node picked last: it is the lead."""
    a, b = _cube(), _cube("pCube2", (4.0, 5.0, 6.0))
    b.hide_viewport = True
    bpy.context.view_layer.update()
    dag.set_picked(bpy.context, [a, b])


def _by_input_field(mode, axis, text):
    """The Status Line field itself: the mode button, then a value typed in X / Y / Z (Enter)."""
    inp = bpy.context.scene.allset_input
    inp.mode = mode
    setattr(inp, axis, text)


def test_a_hidden_picked_node_changes_in_every_entry():
    """Like Maya, a node that is hidden while picked is changed with the shown ones by one Translate value in the Status
    Line input; a world point, Rotate, Scale and the other entries follow the same rule (``KIT_RULE``). pCube1 is at 1 2
    3 and the hidden pCube2 at 4 5 6: Absolute X 5 leaves 5 2 3 and 5 5 6, Relative X 1 leaves 2 2 3 and 5 5 6."""
    for scene, label in zip((_hidden_picked, _hidden_picked_lead), HIDDEN):
        for name, entry in WORLD_ENTRIES.items():
            _line(label, "world point 5 6 7", name)
            got = {n: v[0] for n, v in _run(scene, entry).items()}
            assert got == {"pCube1": (5.0, 6.0, 7.0), "pCube2": (5.0, 6.0, 7.0)}, (scene.__name__, name, got)
        entries = dict(VALUE_ENTRIES, **{"Status Line input": lambda _k, _v: _input('MOVE', ["5", "", ""], False),
                                         "Status Line field": lambda _k, _v: _by_input_field('ABS', "x", "5")})
        for name, entry in entries.items():
            _line(label, "Translate X 5", name)
            got = {n: v[0] for n, v in _run(scene, entry, "tx", 5.0).items()}
            assert got == {"pCube1": (5.0, 2.0, 3.0), "pCube2": (5.0, 5.0, 6.0)}, (scene.__name__, name, got)
        relative = {"Status Line input": lambda: _input('MOVE', ["1", "", ""], True),
                    "Status Line field": lambda: _by_input_field('REL', "x", "1"),
                    "move -r": lambda: cmds.move(1, 0, 0, r=True)}
        for name, entry in relative.items():
            _line(label, "move by X 1", name)
            got = {n: v[0] for n, v in _run(scene, entry).items()}
            assert got == {"pCube1": (2.0, 2.0, 3.0), "pCube2": (5.0, 5.0, 6.0)}, (scene.__name__, name, got)
        for name, entry in TURN_ENTRIES.items():
            _line(label, "Rotate Y 30", name)
            _line(label, "Scale X 2", name)
            got = {n: v[1] for n, v in _run(scene, entry, "ry", 30.0).items()}
            assert got == {"pCube1": (0.0, 30.0, 0.0), "pCube2": (0.0, 30.0, 0.0)}, (scene.__name__, name, got)
            got = {n: v[2] for n, v in _run(scene, entry, "sx", 2.0).items()}
            assert got == {"pCube1": (2.0, 1.0, 1.0), "pCube2": (2.0, 1.0, 1.0)}, (scene.__name__, name, got)
        bpy.context.scene.allset_input.mode = 'ABS'


def _world_twice(nodes):
    """Entries that put each of ``nodes`` (name -> its Y, Z world values) at world X ``x``."""
    return {
        "Status Line input": lambda x: _input('MOVE', [f"{x:g}", "", ""], False),
        "Status Line field": lambda x: _by_input_field('ABS', "x", f"{x:g}"),
        "move -a": lambda x: [cmds.move(x, y, z, name, a=True) for name, (y, z) in nodes.items()],
        "xform -ws -t": lambda x: [cmds.xform(name, ws=True, t=(x, y, z)) for name, (y, z) in nodes.items()],
    }


def test_a_second_world_point_on_a_hidden_picked_node():
    """A hidden node is placed from its values as they are now, not from where it stood when it was hidden: world X
    5 and then world X 7 leave 7, like the Channel Box field (Translate X 5, then 7)."""
    entries = dict(_world_twice({"pCube1": (2, 3), "pCube2": (5, 6)}),
                   **{"Channel Box": lambda x: _by_channel_box("tx", x)})
    for scene, label in zip((_hidden_picked, _hidden_picked_lead), HIDDEN):
        for name, entry in entries.items():
            _line(label, "world X 5, then 7", name)
            _clean()
            scene()
            entry(5.0)
            got = {n: v[0] for n, v in _values().items()}
            assert got == {"pCube1": (5.0, 2.0, 3.0), "pCube2": (5.0, 5.0, 6.0)}, (scene.__name__, name, got)
            entry(7.0)
            got = {n: v[0] for n, v in _values().items()}
            assert got == {"pCube1": (7.0, 2.0, 3.0), "pCube2": (7.0, 5.0, 6.0)}, (scene.__name__, name, got)
    bpy.context.scene.allset_input.mode = 'ABS'


def _family(hide):
    """pCube2 at 10 0 0, turned 90 about Z and scaled 2, with the child pCube1 (world 1 2 3) under it; the nodes
    named in ``hide`` hidden, the child picked."""
    def scene():
        p = _cube("pCube2", (10.0, 0.0, 0.0))
        p.rotation_euler = (0.0, 0.0, math.radians(90.0))
        p.scale = (2.0, 2.0, 2.0)
        a = _cube()
        cmds.parent("pCube1", "pCube2")
        for ob in (p, a):
            ob.hide_viewport = ob.name in hide
        bpy.context.view_layer.update()
        dag.set_picked(bpy.context, [a])
    return scene


def test_a_world_point_twice_under_a_hidden_or_turned_parent():
    """The child's Blender location under the parent at 10 0 0 (turned 90 about Z, scale 2): world X 5 leaves
    1 2.5 1.5, then world X 7 leaves 1 1.5 1.5, whichever of the two is hidden. A parent that is moved while hidden
    counts where it is now: after it goes to 20 0 0, world X 7 on the child leaves 1 6.5 1.5."""
    labels = {(): "nothing hidden", ("pCube1",): "the child hidden", ("pCube2",): "the parent hidden",
              ("pCube1", "pCube2"): "both hidden"}
    for hide in ((), ("pCube1",), ("pCube2",), ("pCube1", "pCube2")):
        for name, entry in _world_twice({"pCube1": (2, 3)}).items():
            _line(f"child under a turned parent, {labels[hide]}", "world X 5, then 7, then the parent moved", name)
            _clean()
            _family(hide)()
            child, parent_ = bpy.data.objects["pCube1"], bpy.data.objects["pCube2"]
            assert tuple(round(v, 4) for v in child.location) == (1.0, 4.5, 1.5), (hide, name)
            entry(5.0)
            assert tuple(round(v, 4) for v in child.location) == (1.0, 2.5, 1.5), (hide, name, tuple(child.location))
            entry(7.0)
            assert tuple(round(v, 4) for v in child.location) == (1.0, 1.5, 1.5), (hide, name, tuple(child.location))
            parent_.location[0] = 20.0
            bpy.context.view_layer.update()
            entry(7.0)
            assert tuple(round(v, 4) for v in child.location) == (1.0, 6.5, 1.5), (hide, name, tuple(child.location))
    bpy.context.scene.allset_input.mode = 'ABS'


# --- the known limits ----------------------------------------------------------------------------------------------------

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


def test_a_constrained_translate_without_keys_takes_the_value():
    """The node stands at 1 2 3, where its point constraint (Maintain offset) holds it, and has no keys. A value given
    to its Translate X, in every entry, is written with no error and shows, on top of the constraint's offset. Rotate,
    which the point constraint leaves alone, is written too (``KIT_RULE`` names the lines of the kit's own rule)."""
    entries = dict(VALUE_ENTRIES, **{"Status Line input": lambda _k, _v: _input('MOVE', ["5", "", ""], False),
                                     "Status Line field": lambda _k, _v: _by_input_field('ABS', "x", "5"),
                                     "move -a": lambda _k, _v: cmds.move(5, 2, 3, "pCube1", a=True),
                                     "move -r": lambda _k, _v: cmds.move(1, 0, 0, "pCube1", r=True),
                                     "xform -ws -t": lambda _k, _v: cmds.xform("pCube1", ws=True, t=(5, 2, 3))})
    for name, entry in entries.items():
        _line("point constraint with Maintain offset", "Translate X 5", name)
        got = {n: v[0] for n, v in _run(_constrained, entry, "tx", 5.0).items()}
        x = 2.0 if name == "move -r" else 5.0
        assert got == {"pCube1": (x, 2.0, 3.0)}, (name, got)
        shown = [round(v, 4) for v in cmds.getAttr("pCube1.translate")[0]]
        assert shown == [x, 2.0, 3.0], (name, shown)
    for name, entry in TURN_ENTRIES.items():
        _line("point constraint with Maintain offset", "Rotate Y 30", name)
        got = {n: v[1] for n, v in _run(_constrained, entry, "ry", 30.0).items()}
        assert got == {"pCube1": (0.0, 30.0, 0.0)}, (name, got)
    bpy.context.scene.allset_input.mode = 'ABS'


# --- the marks -------------------------------------------------------------------------------------------------------

def test_every_marked_line_is_run_and_every_line_run_is_marked():
    """Runs last: the two lists do not overlap, every reason of KIT_RULE says that it is the kit's own rule, and no list
    names a line the tests above did not run."""
    rule = _kit_rule_lines()
    assert not BY_THE_RULE & set(rule), sorted(BY_THE_RULE & set(rule))
    assert all(why.endswith("the kit's own rule") for why in KIT_RULE.values())
    marked = BY_THE_RULE | set(rule)
    assert _RAN == marked, (sorted(marked - _RAN), sorted(_RAN - marked))
