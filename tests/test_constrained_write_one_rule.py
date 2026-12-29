"""A value given to a Translate channel that a constraint drives, through every entry: the Channel Box, the
Attribute Editor field, the Status Line field, and the script commands setAttr, move -a, move -r, xform -t and
xform -ws -t. No entry raises or warns. Without keys the value is written as the node's own and kept there. One owner:
ui/cb_values.write_channel.

Every line (scene, entry) of the value tests is listed once: in ``BY_THE_RULE`` (the rule of this text), in
``KIT_RULE`` (the rule, with a word on what the entry does there) or in ``OPEN_LINES`` (a known limit, described in
``OPEN``). A line of those tests that is not listed fails. The Auto Key tests name their lines in their own lists
(``AUTO_KEY_BY_THE_RULE``, ``AUTO_KEY_RULE_ROWS`` with ``AUTO_KEY_FOLLOWS_THE_RULE``).

Scenes: a cube at the origin point-constrained to a locator at 4 0 0 (Translate reads 4 0 0, whatever the cube's own
value is); a cube at 1 2 3 parent-constrained to the same locator with Maintain offset (Translate reads 1 2 3, then the
value given: the own values stand on top of the locator's place). Each with the target weight 1 and 0.5 (one target:
the same place). After the value: the frame changes and comes back, the locator moves 1 along Y, the constraint is
deleted (the node stays). An undo after the entry takes the value back.

Auto Key: a channel with a key from before the constraint gets a key at the current time with the value given, from
every entry, when that value differs from both its curve and the value the channel shows (setAttr: from its curve
alone), and the node still stays where its constraint puts it; a channel without keys gets none. A key at the current
time always takes the value given.

Channels something else drives: a connection (setAttr raises "locked or connected", move and xform change nothing
and say nothing), a Set Driven Key and a key (every entry takes the value with no error; the driver's or the key's
value is back when the scene evaluates again).

A joint follows the same owner: a point-constrained child joint reads the constraint's Translate (4 1 0) whichever
entry gives it a value.

The constraints evaluate at once, so a value given without keys lies under the constraint's (``OPEN``, "a value given
without keys").
"""
from importlib import import_module

import contextlib
import io
import math

import bpy
from mathutils import Vector

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
il = import_module(kit.MODULE + ".ui.input_line")
dag = import_module(kit.MODULE + ".operators.dag")
multi = import_module(kit.MODULE + ".operators.constrain_multi")
joints = import_module(kit.MODULE + ".operators.joints")
constraint_nodes = import_module(kit.MODULE + ".operators.constraint_nodes")
ik_handle = import_module(kit.MODULE + ".operators.ik_handle")
sdk = import_module(kit.MODULE + ".operators.driven_key")
undo_text = import_module(kit.MODULE + ".command_line.undo_text")
anim_layers = import_module(kit.MODULE + ".operators.anim_layers")
time_keys = import_module(kit.MODULE + ".operators.time_keys")

TOL = 1e-4


def _clean():
    if bpy.context.object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    sc = bpy.context.scene
    sc.allset_auto_key = False
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for arm in list(bpy.data.armatures):
        bpy.data.armatures.remove(arm)
    for act in list(bpy.data.actions):
        bpy.data.actions.remove(act)
    us = sc.unit_settings
    us.system, us.length_unit, us.scale_length = 'METRIC', 'METERS', 1.0
    sc.frame_set(1)
    sc.allset_input.mode = 'ABS'
    cb.set_selected_channels([])


def _cube(name, loc):
    me = bpy.data.meshes.new(name + "Shape")
    me.from_pydata([(-.5, -.5, -.5), (.5, .5, .5)], [], [])
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    return ob


def _locator(loc=(4.0, 0.0, 0.0)):
    ob = bpy.data.objects.new("locator1", None)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    return ob


def _pick(ob):
    dag.set_picked(bpy.context, [ob])
    bpy.context.view_layer.objects.active = ob
    bpy.context.view_layer.update()


def point(weight=1.0):
    """pCube1 at the origin, point-constrained to locator1 at 4 0 0."""
    _clean()
    _locator()
    cube = _cube("pCube1", (0.0, 0.0, 0.0))
    bpy.context.view_layer.update()
    node = cmds.pointConstraint("locator1", "pCube1")[0]
    return _weighted(cube, node, weight)


def parent_offset(weight=1.0):
    """pCube1 at 1 2 3, parent-constrained to locator1 at 4 0 0 with Maintain offset."""
    _clean()
    _locator()
    cube = _cube("pCube1", (1.0, 2.0, 3.0))
    bpy.context.view_layer.update()
    node = cmds.parentConstraint("locator1", "pCube1", mo=True)[0]
    return _weighted(cube, node, weight)


def _weighted(cube, node, weight):
    if weight != 1.0:
        cmds.setAttr(f"{node}.locator1W0", weight)
        assert abs(cmds.getAttr(f"{node}.locator1W0") - weight) < TOL
    _pick(cube)
    return cube, node


# scene -> (its name in the lists, the Translate it reads)
SCENES = {point: ("point", (4.0, 0.0, 0.0)), parent_offset: ("parent with Maintain offset", (1.0, 2.0, 3.0))}
# entry -> the cube's own Translate afterwards (at 0 0 0 under the point constraint, at 1 2 3 under the other)
OWN = {
    **{name: ((5.0, 0.0, 0.0), (5.0, 2.0, 3.0)) for name in ("Channel Box", "Attribute Editor", "setAttr",
                                                             "Status Line")},
    **{name: ((5.0, 0.0, 0.0), (5.0, 0.0, 0.0)) for name in ("move -a", "xform -t", "xform -ws -t")},
    "move -r": ((1.0, 0.0, 0.0), (2.0, 2.0, 3.0)),
}
# the own value of the point-constrained cube after the entries that count from the 4 0 0 it shows (the way from there)
OWN_POINT = {name: (1.0, 0.0, 0.0) for name in ("move -a", "xform -ws -t", "Status Line")}


def _own(scene, entry):
    if scene is point and entry in OWN_POINT:
        return OWN_POINT[entry]
    return OWN[entry][scene is not point]


# --- the list of every line of the value tests ------------------------------------------------------------------------
# A line is "scene / entry". The eight Translate entries are ENTRIES, the Rotate and Scale ones ROTATE_ENTRIES and
# SCALE_ENTRIES below.
EIGHT = ("Channel Box", "Attribute Editor", "setAttr", "move -a", "move -r", "xform -t", "xform -ws -t", "Status Line")
FOUR = ("Channel Box", "setAttr", "move -a", "xform -t")
NINE = ("Channel Box", "Attribute Editor", "setAttr", "rotate -r", "rotate -a", "xform -ro", "xform -ws -ro",
        "Status Line absolute", "Status Line relative")

# Lines the rule above covers as it stands: scene -> its entries.
BY_THE_RULE = {f"{row} / {entry}" for row, entries in {
    "point, weight 1, the target moved, the constraint deleted": EIGHT,
    "parent with Maintain offset, weight 1": ("Channel Box",),
    "connected Translate X": ("setAttr", "move -a", "xform -t"),
    "Set Driven Key on Translate X": FOUR,
    "key on Translate X": FOUR,
    "point-constrained joint, the target moved, the constraint deleted": EIGHT,
}.items() for entry in entries}

_AS_TYPED = "the value shows and stays on the node, as when it is typed in the Channel Box"
_DRIVER = "the entry takes the value with no error and the driver's value is back when the scene evaluates"
# Lines with a word on what the kit does: "scene / entry, entry" -> what it does.
KIT_RULE = {
    "parent with Maintain offset, weight 1 / Attribute Editor, setAttr, move -a, move -r, xform -t, xform -ws -t, "
    "Status Line": _AS_TYPED,
    "parent with Maintain offset, weight 0.5 / Channel Box, Attribute Editor, setAttr, move -a, move -r, xform -t, "
    "xform -ws -t, Status Line": _AS_TYPED,
    "point, weight 0.5, the target moved, the constraint deleted / Channel Box, Attribute Editor, setAttr, move -a, "
    "move -r, xform -t, xform -ws -t, Status Line": "as at weight 1",
    "point, the channels it does not drive / Channel Box, setAttr":
        "Rotate and Scale of a point-constrained node are written as on any node",
    "connected Translate X / Attribute Editor, move -r, xform -ws -t, Status Line":
        "the value is not taken and nothing is said, as from move -a and xform -t",
    "Set Driven Key on Translate X / Attribute Editor, move -r, xform -ws -t, Status Line": _DRIVER,
    "key on Translate X / Attribute Editor, move -r, xform -ws -t, Status Line":
        "the value shows until the frame changes",
    "point, weight 0, the value given / Channel Box, setAttr, move -a, xform -t, Status Line": _AS_TYPED,
    "parent with Maintain offset, weight 0, the value given / Channel Box, setAttr, move -a, xform -t, Status Line":
        _AS_TYPED,
    "Copy Location at Influence 0.5 / Channel Box, Attribute Editor, setAttr":
        "a constraint made outside the kit that blends the node's own value takes the value",
    "Copy Location with Offset / Channel Box, Attribute Editor, setAttr":
        "a constraint made outside the kit that adds the node's own value takes the value",
    "IK joint, the shown Rotate given back / Attribute Editor, setAttr, setAttr with three values":
        "the shown value given back changes nothing, as in the Channel Box row",
}
# Lines of a known limit -> its entry of OPEN (below).
OPEN_LINES = {
    **{f"{row} / {entry}": "a value given without keys" for row, entries in {
        "point, weight 1": EIGHT, "point, weight 0.5": EIGHT, "point-constrained joint": EIGHT,
        "parent with Maintain offset, weight 1, the target moved": EIGHT,
        "parent with Maintain offset, weight 0.5, the target moved": EIGHT,
        "Rotate under an orient constraint": NINE, "Rotate under a parent constraint": NINE,
        "Scale under a scale constraint": ("Channel Box", "Attribute Editor", "setAttr", "scale -a", "scale -r",
                                           "xform -s", "Status Line absolute"),
    }.items() for entry in entries},
    "connected Translate X / Channel Box": "connected Translate / Channel Box",
    "point, weight 0, where the node rests / Channel Box": "weight 0 / where the node rests",
    "point / setKeyframe -v": "setKeyframe -v / constrained channel",
    "IK joint, another value / setAttr": "IK joint / another value",
}


def _kit_rule_lines():
    out = {}
    for key, why in KIT_RULE.items():
        row, entries = key.rsplit(" / ", 1)
        for entry in entries.split(", "):
            out[f"{row} / {entry}"] = why
    return out


_RAN = set()


def _line(row, entry):
    """Every line of the value tests passes here: it has to be listed."""
    name = f"{row} / {entry}"
    assert name in BY_THE_RULE or name in _kit_rule_lines() or name in OPEN_LINES, ("a line that is not listed", name)
    _RAN.add(name)


# --- the eight entries ------------------------------------------------------------------------------------------------

def _status_line(name):
    inp = bpy.context.scene.allset_input
    orig = il.tool_kind
    il.tool_kind = lambda _c: 'MOVE'
    try:
        inp.mode = 'ABS'
        inp.x = "5"
    finally:
        il.tool_kind = orig


def _attribute_editor(name):
    node = _node(name)
    setattr(node, "allset_ae_tx_text", "5")


ENTRIES = {
    "Channel Box": lambda name: cb.apply_entry("tx", "5"),
    "Attribute Editor": _attribute_editor,
    "setAttr": lambda name: cmds.setAttr(name + ".translateX", 5.0),
    "move -a": lambda name: cmds.move(5, 0, 0, name, a=True),
    "move -r": lambda name: cmds.move(1, 0, 0, name, r=True),
    "xform -t": lambda name: cmds.xform(name, t=(5, 0, 0)),
    "xform -ws -t": lambda name: cmds.xform(name, ws=True, t=(5, 0, 0)),
    "Status Line": _status_line,
}


def _node(name):
    ob = bpy.data.objects.get(name)
    if ob is not None:
        return ob
    for arm in bpy.data.objects:
        if arm.type == 'ARMATURE' and name in arm.pose.bones:
            return arm.pose.bones[name]
    raise KeyError(name)


def _reads(name):
    """Translate as getAttr, the Channel Box row and the Attribute Editor field read it."""
    bpy.context.view_layer.update()
    node = _node(name)
    return {"getAttr": tuple(float(v) for v in cmds.getAttr(name + ".translate")[0]),
            "Channel Box": tuple(float(cmds._from_bu(cb.channel_value(node, k))) for k in ("tx", "ty", "tz")),
            "Attribute Editor": tuple(float(getattr(node, f"allset_ae_{k}_text")) for k in ("tx", "ty", "tz"))}


def _reads_are(name, want, where):
    for place, got in _reads(name).items():
        assert all(abs(g - w) < TOL for g, w in zip(got, want)), (where, place, got, want)


def _world_is(ob, want, where):
    bpy.context.view_layer.update()
    got = tuple(ob.matrix_world.translation)
    assert all(abs(g - w) < TOL for g, w in zip(got, want)), (where, "world", got, want)


def _run(entry, name):
    """The entry runs with no error, and prints no warning or error line (``# Warning: ... #`` / ``# Error: ... #``,
    the lines the Script Editor and the Command Line show)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        entry(name)
    lines = [ln for ln in out.getvalue().splitlines() if ln.startswith(("# Warning", "# Error"))]
    assert not lines, lines
    bpy.context.view_layer.update()


def test_a_value_on_a_constrained_translate_is_the_node_s_own():
    """Every entry, both scenes, weight 1 and 0.5: straight after, after a frame change, after the target moves, and
    after the constraint is deleted. The point-constrained cube reads its constraint's value all along; the other
    one reads the value given and goes on from it when the target moves (``OPEN``, "a value given without keys")."""
    bad = []
    for scene, (row, rest) in SCENES.items():
        for weight in (1.0, 0.5):
            for name, entry in ENTRIES.items():
                marks = f"{row}, weight {weight:g}"
                _line(marks, name)
                _line(marks + ", the target moved" + (", the constraint deleted" if scene is point else ""), name)
                cube, node = scene(weight)
                _reads_are("pCube1", rest, (marks, name, "before"))
                _run(entry, "pCube1")
                own = _own(scene, name)
                shown = rest if scene is point else own
                moved = (shown[0], shown[1] + 1.0, shown[2])
                got = [tuple(cube.location), _reads("pCube1")["getAttr"]]
                _world_is(cube, shown, (marks, name, "after"))
                bpy.context.scene.frame_set(2)
                bpy.context.scene.frame_set(1)
                got += [tuple(cube.location), _reads("pCube1")["getAttr"]]
                cmds.setAttr("locator1.translateY", 1.0)
                got.append(_reads("pCube1")["getAttr"])
                _world_is(cube, moved, (marks, name, "target moved"))
                cmds.delete(node)
                assert not cube.constraints, (marks, name, [c.name for c in cube.constraints])
                got.append(_reads("pCube1")["getAttr"])
                _reads_are("pCube1", moved, (marks, name, "constraint deleted"))
                if any(abs(g - w) > TOL for one, want in zip(got, (own, shown, own, shown, moved, moved))
                       for g, w in zip(one, want)):
                    bad.append((marks, name, [tuple(round(v, 4) for v in one) for one in got]))
    assert not bad, "\n".join(map(str, bad))


def test_a_plain_node_still_takes_the_value():
    """The same entries on a cube without a constraint: Translate X 5 (move -r: 1 more)."""
    for name, entry in ENTRIES.items():
        _clean()
        cube = _cube("pCube1", (0.0, 0.0, 0.0))
        _pick(cube)
        _run(entry, "pCube1")
        _reads_are("pCube1", (1.0, 0.0, 0.0) if name == "move -r" else (5.0, 0.0, 0.0), (name,))


def test_the_other_channels_of_a_point_constrained_node_take_values():
    """A point constraint drives Translate only: Rotate and Scale are written as on any node."""
    _line("point, the channels it does not drive", "Channel Box")
    _line("point, the channels it does not drive", "setAttr")
    cube, _node_name = point()
    cb.apply_entry("ry", "30")
    cmds.setAttr("pCube1.scaleX", 2.0)
    bpy.context.view_layer.update()
    assert abs(cmds.getAttr("pCube1.rotateY") - 30.0) < TOL, cmds.getAttr("pCube1.rotateY")
    assert abs(cmds.getAttr("pCube1.scaleX") - 2.0) < TOL
    _reads_are("pCube1", (4.0, 0.0, 0.0), ("other channels",))


# --- Auto Key ----------------------------------------------------------------------------------------------------------

def _keyed_before(kind, keyed=True):
    """pCube1 with a Translate X key (0, at frame 1) from before its constraint: at the origin under a point
    constraint to locator1 at 4 0 0, at 0 2 0 under a parent constraint with Maintain offset (``kind`` None: no
    constraint). ``keyed`` False: no key. Then frame 10 with Auto Key on."""
    _clean()
    sc = bpy.context.scene
    _locator()
    cube = _cube("pCube1", (0.0, 2.0, 0.0) if kind == "parent" else (0.0, 0.0, 0.0))
    _pick(cube)
    if keyed:
        cmds.setKeyframe("pCube1", at="translateX", t=1, v=0)
    if kind == "point":
        cmds.pointConstraint("locator1", "pCube1")
    elif kind == "parent":
        cmds.parentConstraint("locator1", "pCube1", mo=True)
    _pick(cube)
    sc.frame_set(10)
    sc.allset_auto_key = True
    bpy.context.view_layer.update()
    return cube


def _keys(cube):
    """{curve: [(time, value)]} of the cube's curves."""
    return {(fc.data_path, fc.array_index): [(round(kp.co[0], 4), round(kp.co[1], 4)) for kp in fc.keyframe_points]
            for fc in kit.fcurves(cube) or ()}


# scene -> (Translate the cube reads, entry -> the value of the Translate X key Auto Key adds at frame 10): the value
# given (move -r: 1 more than the Translate X the channel reads).
AUTO_KEY = {
    "point": ((4.0, 0.0, 0.0), {"Channel Box": 5.0, "Attribute Editor": 5.0, "setAttr": 5.0, "move -a": 5.0,
                                "move -r": 5.0, "xform -t": 5.0, "xform -ws -t": 5.0, "Status Line": 5.0}),
    "parent": ((0.0, 2.0, 0.0), {"Channel Box": 5.0, "Attribute Editor": 5.0, "setAttr": 5.0, "move -a": 5.0,
                                 "move -r": 1.0, "xform -t": 5.0, "xform -ws -t": 5.0, "Status Line": 5.0}),
}


def test_auto_key_keys_a_constrained_channel_that_has_keys():
    """Translate X has a key at frame 1 from before the constraint. With Auto Key on, a value given at frame 10
    through any entry adds a key there with that value; no other channel gets a curve, and the cube
    stays where its constraint puts it: straight after, and after the frame changed and came back."""
    bad = []
    for kind, (rest, values) in AUTO_KEY.items():
        for name, entry in ENTRIES.items():
            where = (kind, name)
            cube = _keyed_before(kind)
            _reads_are("pCube1", rest, where + ("before",))
            _run(entry, "pCube1")
            got = _keys(cube)
            if got != {("location", 0): [(1.0, 0.0), (10.0, values[name])]}:
                bad.append((where, got))
            _reads_are("pCube1", rest, where + ("after",))
            _world_is(cube, rest, where + ("after",))
            bpy.context.scene.frame_set(11)
            bpy.context.scene.frame_set(10)
            _reads_are("pCube1", rest, where + ("frame change",))
            _world_is(cube, rest, where + ("frame change",))
    bpy.context.scene.allset_auto_key = False
    assert not bad, bad


def test_auto_key_adds_no_key_on_a_constrained_channel_without_keys():
    """No key on Translate X: with Auto Key on a value through any entry adds none; it becomes the cube's own
    value (at 0 2 0 under the parent constraint)."""
    for kind, (rest, _values) in AUTO_KEY.items():
        for name, entry in ENTRIES.items():
            where = (kind, name, "no key")
            cube = _keyed_before(kind, keyed=False)
            _run(entry, "pCube1")
            assert _keys(cube) == {}, (where, _keys(cube))
            if kind == "point":
                own = _own(point, name)
            else:
                own = (1.0, 2.0, 0.0) if name == "move -r" else (5.0, OWN[name][1][1], 0.0)
            assert all(abs(g - w) < TOL for g, w in zip(cube.location, own)), (where, tuple(cube.location), own)
            _reads_are("pCube1", rest if kind == "point" else own, where)
    bpy.context.scene.allset_auto_key = False


def test_auto_key_keys_a_plain_keyed_channel():
    """The same entries on the keyed cube without a constraint: the key at frame 10 has the value given (move -r:
    1 more than the 0 of the key at frame 1)."""
    for name, entry in ENTRIES.items():
        cube = _keyed_before(None)
        _run(entry, "pCube1")
        want = 1.0 if name == "move -r" else 5.0
        assert _keys(cube) == {("location", 0): [(1.0, 0.0), (10.0, want)]}, (name, _keys(cube))
    bpy.context.scene.allset_auto_key = False


def _keyed_after(kind):
    """pCube1 under a point constraint to locator1 at 4 0 0 (at the origin) or under a parent constraint with
    Maintain offset (at 1 2 3), then keyed with S at frame 1. Auto Key on, frame 10."""
    sc = bpy.context.scene
    cube = (point if kind == "point" else parent_offset)()[0]
    import_module(kit.MODULE + ".operators.time_keys").set_key(bpy.context)
    sc.frame_set(10)
    sc.allset_auto_key = True
    bpy.context.view_layer.update()
    return cube


# scene -> (Translate X of the S key at frame 1, Translate the cube reads after the value: see OPEN, also for the
# 0 of the point-constrained cube's S key)
KEYED_AFTER = {"point": (0.0, (4.0, 0.0, 0.0)), "parent": (1.0, (5.0, 2.0, 3.0))}


def test_auto_key_keys_a_channel_keyed_after_its_constraint():
    """The cube was keyed with S after its constraint was made. With Auto Key on, a value at frame 10 adds a key
    with that value; move -a 5 0 0 keys Translate Y and Z too (0 and 0). The point-constrained cube still reads
    4 0 0 (``OPEN``)."""
    assert "a key made after the constraint / what the channel shows" in OPEN
    assert "a key made after the constraint / the value S keys" in OPEN
    bad = []
    for kind, (first, reads) in KEYED_AFTER.items():
        for name, entry in ENTRIES.items():
            cube = _keyed_after(kind)
            _run(entry, "pCube1")
            keys = {k: v for k, v in _keys(cube).items() if len(v) > 1}
            base = {"point": 4.0, "parent": 1.0}[kind]
            want = {("location", 0): [(1.0, first), (10.0, base + 1.0 if name == "move -r" else 5.0)]}
            if kind == "parent" and name in ("move -a", "xform -t", "xform -ws -t"):
                want.update({("location", 1): [(1.0, 2.0), (10.0, 0.0)], ("location", 2): [(1.0, 3.0), (10.0, 0.0)]})
            if keys != want:
                bad.append((kind, name, keys))
            if name in ("Channel Box", "setAttr", "Status Line"):
                _reads_are("pCube1", reads, (kind, name, "keyed after"))
    bpy.context.scene.allset_auto_key = False
    assert not bad, bad


def test_undo_after_the_entry_takes_the_value_back():
    for scene, (row, rest) in SCENES.items():
        for name, entry in ENTRIES.items():
            cube, _node_name = scene()
            before = tuple(cube.location)
            bpy.ops.ed.undo_push(message="before")
            _run(entry, "pCube1")
            bpy.ops.ed.undo_push(message="value")
            bpy.ops.ed.undo()
            cube = bpy.data.objects["pCube1"]
            where = (row, name, "undo")
            _reads_are("pCube1", rest, where)
            assert tuple(cube.location) == before, (where, tuple(cube.location))
            assert len(cube.constraints) >= 1, where
            bpy.ops.ed.redo()
            own = _own(scene, name)
            _reads_are("pCube1", rest if scene is point else own, (row, name, "redo"))
            assert all(abs(g - w) < TOL for g, w in zip(bpy.data.objects["pCube1"].location, own)), (row, name, "redo")


# --- channels something else drives ------------------------------------------------------------------------------------

def _driven(kind):
    """pCube1's Translate X held at 2: by a connection from locator1.translateX, by a Set Driven Key (locator1's
    ``drv`` 0 -> 2, 10 -> 8), or by a key at frame 1."""
    _clean()
    bpy.context.window_manager.allset_sdk.open = False
    locator = _locator((2.0, 0.0, 0.0))
    cube = _cube("pCube1", (0.0, 0.0, 0.0))
    bpy.context.view_layer.update()
    if kind == "connection":
        cmds.connectAttr("locator1.translateX", "pCube1.translateX")
    elif kind == "Set Driven Key":
        locator["drv"] = 0.0
        for driver_value, value in ((0.0, 2.0), (10.0, 8.0)):
            sdk.set_raw_value(locator, "cp:drv", driver_value)
            locator.update_tag()
            bpy.context.view_layer.update()
            sdk.set_raw_value(cube, "tx", value)
            sdk.set_key(cube, "tx", locator, "cp:drv")
        sdk.set_raw_value(locator, "cp:drv", 0.0)
        locator.update_tag()
    else:
        cube.location.x = 2.0
        cmds.setKeyframe("pCube1", at="translateX", t=1)
    _pick(cube)
    return cube


def _tx():
    bpy.context.view_layer.update()
    return round(cmds.getAttr("pCube1.translateX"), 4)


# Known limits, held as the kit has them.
OPEN = {
    "a value given without keys":
        "a value given to a constrained node that has no keys is the node's own value: under a point, orient or scale "
        "constraint and on a joint the constraint's value shows and the own one lies under it; under a parent "
        "constraint made on channels without keys the own value shows on top of the target's place, also once the "
        "target moved.",
    "weight 0 / where the node rests":
        "at weight 0 a point constraint without offset leaves the node at its own value. With Auto Key on and "
        "Translate X keyed the value given is keyed and the node goes to it; move -r and the Status Line's Relative "
        "fields start from the own value.",
    "setKeyframe -v / constrained channel":
        "setKeyframe -v writes its value to the node's own value under the constraint (the channel still reads the "
        "constraint's value).",
    "IK joint / another value":
        "a Rotate value other than the shown one, given to a joint an IK handle turns, is written to the joint and "
        "the chain's end leaves the handle until the handle moves.",
    "a key made after the constraint / what the channel shows":
        "a constrained node keyed after its constraint was made still follows the constraint: with Auto Key on a "
        "value given adds its key, the point-constrained cube still reads its constraint's value, and the cube under "
        "a parent constraint with Maintain offset takes the value on the keyed channel and follows its target.",
    "a key made after the constraint / the value S keys":
        "S on a channel a point constraint drives keys the node's own value under the constraint, also after the "
        "shown value was typed, which adds no key itself.",
    "Scale keyed after its constraint / Auto Key":
        "Scale X keyed after a scale constraint, Auto Key on: a value given at a later frame adds a key from every "
        "entry, of the value given (scale -r: of the shown value times the factor).",
    "connected Translate / Channel Box":
        "the Channel Box and the Attribute Editor keep the value of a connected channel with no message.",
}


def test_a_connected_translate_refuses_set_attr_only():
    """A channel a connection drives: setAttr raises "locked or connected", like Maya; the other entries change
    nothing and say nothing (the Channel Box: ``OPEN``); the value stays 2 in every entry."""
    assert "connected Translate / Channel Box" in OPEN
    for name, entry in ENTRIES.items():
        _line("connected Translate X", name)
        _driven("connection")
        assert _tx() == 2.0
        try:
            entry("pCube1")
        except RuntimeError as error:
            assert name == "setAttr", (name, error)
            assert str(error) == ("setAttr: The attribute 'pCube1.translateX' is locked or connected and cannot be "
                                  "modified."), error
        else:
            assert name != "setAttr", "setAttr on a connected channel must raise"
        assert _tx() == 2.0, (name, _tx())
        bpy.context.scene.frame_set(2)
        bpy.context.scene.frame_set(1)
        assert _tx() == 2.0, (name, _tx())


def test_a_set_driven_key_translate_raises_nothing():
    """A Set Driven Key channel takes a value from every entry with no error and reads what its driver gives (2)
    once the scene has updated."""
    for name, entry in ENTRIES.items():
        _line("Set Driven Key on Translate X", name)
        _driven("Set Driven Key")
        assert _tx() == 2.0
        entry("pCube1")
        assert _tx() == 2.0, (name, _tx())


def test_a_keyed_translate_takes_the_value_until_the_frame_changes():
    """A keyed channel: the value shows (5; move -r: 3) and the key's value (2) is back after a frame change."""
    for name, entry in ENTRIES.items():
        _line("key on Translate X", name)
        _driven("key")
        entry("pCube1")
        assert _tx() == (3.0 if name == "move -r" else 5.0), (name, _tx())
        bpy.context.scene.frame_set(2)
        bpy.context.scene.frame_set(1)
        assert _tx() == 2.0, (name, _tx())


# --- a joint ----------------------------------------------------------------------------------------------------------

def _pose_pick(arm, *names):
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


def _joint_scene(constrained=True):
    """joint2 (Translate 0 3 0) under joint1 at the origin, joint3 below it; locator1 at 4 1 0 in joint1's axes
    (up is the kit's Z) point-constrains joint2."""
    _clean()
    arm = joints.new_skeleton(bpy.context)
    joints.add_joint(arm, Vector((0.0, 0.0, 0.0)), None, length=0.5)
    driven = joints.add_joint(arm, Vector((0.0, 0.0, 3.0)), None, length=0.5)
    joints.add_joint(arm, Vector((3.0, 0.0, 3.0)), driven, length=0.5)
    names = [eb.name for eb in arm.data.edit_bones]
    joints.orient_new(arm, names)
    joints.finish(bpy.context, arm, names)
    _pose_pick(arm, "joint2", "joint1")
    assert bpy.ops.allset.parent_joint() == {'FINISHED'}
    if constrained:
        _locator((4.0, 0.0, 1.0))
        _pose_pick(arm, "locator1", "joint2")
        assert bpy.ops.allset.menu_item(item="Constrain/Point") == {'FINISHED'}
    _pose_pick(arm, "joint2")
    return arm, arm.pose.bones["joint2"]


# entry -> joint2's own Translate afterwards (0 3 0 before; the world point 5 0 0 is one along X and one along -Y from
# the 4 1 0 it shows)
JOINT_OWN = {"move -r": (1.0, 3.0, 0.0), "move -a": (1.0, 2.0, 0.0), "xform -ws -t": (1.0, 2.0, 0.0),
             "xform -t": (5.0, 0.0, 0.0), "Status Line": (1.0, 3.0, 0.0)}


def test_a_constrained_joint_shows_the_constraint_value():
    """The same owner for a joint: it reads Translate 4 1 0 whichever entry gives joint2 a value (``OPEN``), which
    becomes the joint's own Translate under the constraint."""
    bad = []
    for name, entry in ENTRIES.items():
        _line("point-constrained joint", name)
        arm, _pb = _joint_scene()
        _reads_are("joint2", (4.0, 1.0, 0.0), (name, "joint before"))
        _run(entry, "joint2")
        pb = arm.pose.bones["joint2"]
        _reads_are("joint2", (4.0, 1.0, 0.0), (name, "joint after"))
        own = tuple(cb.get_value(pb, k) for k in ("tx", "ty", "tz"))
        if any(abs(g - w) > TOL for g, w in zip(own, JOINT_OWN.get(name, (5.0, 3.0, 0.0)))):
            bad.append((name, own))
        assert not math.isnan(pb.matrix[0][0])
    assert not bad, bad


def test_an_unconstrained_joint_takes_the_value():
    """Without the constraint every entry reaches joint2: the Channel Box leaves Translate 5 3 0, and each of the
    others changes the joint's Translate."""
    for name, entry in ENTRIES.items():
        arm, pb = _joint_scene(constrained=False)
        assert arm is not None and pb is not None
        _reads_are("joint2", (0.0, 3.0, 0.0), (name, "plain joint before"))
        _run(entry, "joint2")
        got = _reads("joint2")["getAttr"]
        if name == "Channel Box":
            _reads_are("joint2", (5.0, 3.0, 0.0), (name, "plain joint"))
        assert max(abs(g - w) for g, w in zip(got, (0.0, 3.0, 0.0))) > 0.5, (name, got)


# --- Rotate and Scale channels a constraint drives ---------------------------------------------------------------------

def _status_line_field(kind, mode, axis, text):
    inp = bpy.context.scene.allset_input
    orig = il.tool_kind
    il.tool_kind = lambda _c: kind
    try:
        inp.mode = mode
        setattr(inp, axis, text)
    finally:
        il.tool_kind = orig
        inp.mode = 'ABS'


ROTATE_ENTRIES = {
    "Channel Box": lambda name: cb.apply_entry("rx", "50"),
    "Attribute Editor": lambda name: setattr(_node(name), "allset_ae_rx_text", "50"),
    "setAttr": lambda name: cmds.setAttr(name + ".rotateX", 50.0),
    "rotate -r": lambda name: cmds.rotate(0, 30, 0, name, r=True),
    "rotate -a": lambda name: cmds.rotate(0, 30, 0, name, a=True),
    "xform -ro": lambda name: cmds.xform(name, ro=(50, 0, 0)),
    "xform -ws -ro": lambda name: cmds.xform(name, ws=True, ro=(10, 20, 30)),
    "Status Line absolute": lambda name: _status_line_field('ROTATE', 'ABS', "x", "50"),
    "Status Line relative": lambda name: _status_line_field('ROTATE', 'REL', "y", "30"),
}


def _rotate_scene(kind):
    """pCube1 at the origin; locator1 at 4 0 0 turned 10 20 40 drives it by an orient or a parent constraint."""
    _clean()
    _locator()
    cube = _cube("pCube1", (0.0, 0.0, 0.0))
    bpy.context.view_layer.update()
    cmds.setAttr("locator1.rotate", 10.0, 20.0, 40.0)
    node = {"orient": cmds.orientConstraint, "parent": cmds.parentConstraint}[kind]("locator1", "pCube1")[0]
    _pick(cube)
    return cube, node


def _rotate_is(want, where):
    bpy.context.view_layer.update()
    node = bpy.data.objects["pCube1"]
    reads = {"getAttr": cmds.getAttr("pCube1.rotate")[0],
             "Channel Box": [math.degrees(cb.channel_value(node, k)) for k in ("rx", "ry", "rz")],
             "Attribute Editor": [float(getattr(node, f"allset_ae_{k}_text")) for k in ("rx", "ry", "rz")]}
    for place, got in reads.items():
        assert all(abs(g - w) < 1e-3 for g, w in zip(got, want)), (where, place, list(got), want)


# entry -> the cube's own Rotate afterwards (0 0 0 before)
ROTATE_OWN = {"rotate -r": (0.0, 30.0, 0.0), "rotate -a": (0.0, 30.0, 0.0), "Status Line relative": (0.0, 30.0, 0.0),
              "xform -ws -ro": (10.0, 20.0, 30.0)}


def test_a_value_on_a_constrained_rotate_is_the_node_s_own():
    """An orient and a parent constraint to a locator turned 10 20 40. Under the orient constraint Rotate reads
    10 20 40 after every rotate entry, with no error, and the value given is the cube's own under it; under the parent
    constraint it stands on top of the locator's turn, and xform -ws -ro 10 20 30 turns the cube to 10 20 30 in the
    world. The locator's Rotate Z 45 then turns the cube, which keeps its place when the constraint is deleted
    (``OPEN``)."""
    bad = []
    for kind in ("orient", "parent"):
        for name, entry in ROTATE_ENTRIES.items():
            _line(f"Rotate under {'an orient' if kind == 'orient' else 'a parent'} constraint", name)
            where = (kind, name)
            cube, node = _rotate_scene(kind)
            _rotate_is((10.0, 20.0, 40.0), where + ("before",))
            _run(entry, "pCube1")
            if kind == "orient":
                _rotate_is((10.0, 20.0, 40.0), where + ("after",))
            if kind == "parent" and name == "xform -ws -ro":
                _rotate_is((10.0, 20.0, 30.0), where + ("after",))
            else:
                own = [math.degrees(v) for v in cube.rotation_euler]
                if any(abs(g - w) > 1e-3 for g, w in zip(own, ROTATE_OWN.get(name, (50.0, 0.0, 0.0)))):
                    bad.append((where, own))
            cmds.setAttr("locator1.rotateZ", 45.0)
            bpy.context.view_layer.update()
            turned = (10.0, 20.0, 45.0) if kind == "orient" else tuple(cmds.getAttr("pCube1.rotate")[0])
            _rotate_is(turned, where + ("target turned",))
            cmds.delete(node)
            assert not cube.constraints, where
            _rotate_is(turned, where + ("constraint deleted",))
    assert not bad, bad


SCALE_ENTRIES = {
    "Channel Box": lambda name: cb.apply_entry("sx", "5"),
    "Attribute Editor": lambda name: setattr(_node(name), "allset_ae_sx_text", "5"),
    "setAttr": lambda name: cmds.setAttr(name + ".scaleX", 5.0),
    "scale -a": lambda name: cmds.scale(5, 1, 1, name, a=True),
    "scale -r": lambda name: cmds.scale(2, 2, 2, name, r=True),
    "xform -s": lambda name: cmds.xform(name, s=(5, 1, 1)),
    "Status Line absolute": lambda name: _status_line_field('SCALE', 'ABS', "x", "5"),
}


def test_a_value_on_a_constrained_scale_is_the_node_s_own():
    """The same owner for Scale: under a scale constraint to a locator scaled 2 3 4 the cube's Scale reads 2 3 4
    after every scale entry (``OPEN``), and the value given is its own scale under it."""
    for name, entry in SCALE_ENTRIES.items():
        _line("Scale under a scale constraint", name)
        _clean()
        _locator()
        cube = _cube("pCube1", (0.0, 0.0, 0.0))
        bpy.context.view_layer.update()
        cmds.setAttr("locator1.scale", 2.0, 3.0, 4.0)
        cmds.scaleConstraint("locator1", "pCube1")
        _pick(cube)
        _run(entry, "pCube1")
        bpy.context.view_layer.update()
        got = cmds.getAttr("pCube1.scale")[0]
        assert all(abs(g - w) < TOL for g, w in zip(got, (2.0, 3.0, 4.0))), (name, got)
        own = (2.0, 2.0, 2.0) if name == "scale -r" else (5.0, 1.0, 1.0)
        assert all(abs(g - w) < TOL for g, w in zip(cube.scale, own)), (name, tuple(cube.scale))


# --- Auto Key: which channels get a key ------------------------------------------------------------------------------

def _rule_scene(kind=None, cube_at=(0.0, 0.0, 0.0), loc_at=(4.0, 0.0, 0.0), keyed=("translateX",), weight=1.0,
                mode='XYZ', slope=False, place=None):
    """pCube1 at ``cube_at`` with a key at frame 1 on each attribute of ``keyed`` (``slope``: and one 19 higher at
    frame 20), then constrained to locator1 at ``loc_at`` (turned 10 20 40, scaled 2 3 4) by a point, orient or scale
    constraint or a parent constraint with Maintain offset, the target weight ``weight`` (``kind`` None: no
    constraint; "joint": joint2 at 0 3 0 instead of the cube, point-constrained at 4 1 0; "two": a point constraint
    to locator1 and to locator2 at 4 4 0; "Copy Location": Blender's own constraint at Influence 1). ``place``: the
    cube under a group turned 90 about Z ("turned parent"), its pivot moved 0.5 0.25 0 ("moved pivot"), keyed again on
    the selected AnimLayer1 ("layer"), or lengths in 'CENTIMETERS' / 'MILLIMETERS'. Then frame 10 with Auto Key on.
    Returns (the node's name, the ID that holds its curves)."""
    sc = bpy.context.scene
    if kind == "joint":
        arm, _pb = _joint_scene(constrained=False)
        for attr in keyed:
            cmds.setKeyframe("joint2", at=attr, t=1)
        _locator((4.0, 0.0, 1.0))
        _pose_pick(arm, "locator1", "joint2")
        assert bpy.ops.allset.menu_item(item="Constrain/Point") == {'FINISHED'}
        _pose_pick(arm, "joint2")
        name, holder = "joint2", arm
    else:
        _clean()
        if place in ('CENTIMETERS', 'MILLIMETERS'):
            sc.unit_settings.length_unit = place
        _locator()
        cmds.setAttr("locator1.translate", *loc_at)
        name, holder = "pCube1", _cube("pCube1", cube_at)
        holder.rotation_mode = mode
        if place == "turned parent":
            group = bpy.data.objects.new("group1", None)
            sc.collection.objects.link(group)
            group.rotation_euler[2] = math.pi / 2
            holder.parent = group
        if place == "moved pivot":
            holder.delta_location = (0.5, 0.25, 0.0)
        _pick(holder)
        if kind == "orient":
            cmds.setAttr("locator1.rotate", 10.0, 20.0, 40.0)
        if kind == "scale":
            cmds.setAttr("locator1.scale", 2.0, 3.0, 4.0)
        for attr in keyed:
            cmds.setKeyframe("pCube1", at=attr, t=1)
            if slope:
                cmds.setKeyframe("pCube1", at=attr, t=20, v=19.0)
        if place == "layer":
            assert bpy.ops.allset.anim_layer_create(from_selected=True) == {'FINISHED'}
            sc.allset_anim_layer_index = [e.name for e in sc.allset_anim_layers].index("AnimLayer1")
            anim_layers.sync(sc)
            _pick(holder)
            for attr in keyed:
                cmds.setKeyframe("pCube1", at=attr, t=1)
        if kind == "Copy Location":
            holder.constraints.new('COPY_LOCATION').target = bpy.data.objects["locator1"]
        elif kind == "two":
            other = bpy.data.objects.new("locator2", None)
            sc.collection.objects.link(other)
            other.location = (4.0, 4.0, 0.0)
            cmds.pointConstraint("locator1", "locator2", "pCube1")
        elif kind is not None:
            node = {"point": cmds.pointConstraint, "orient": cmds.orientConstraint, "scale": cmds.scaleConstraint,
                    "parent": lambda a, b: cmds.parentConstraint(a, b, mo=True)}[kind]("locator1", "pCube1")[0]
            if weight != 1.0:
                cmds.setAttr(f"{node}.locator1W0", weight)
        _pick(holder)
    sc.frame_set(10)
    sc.allset_auto_key = True
    bpy.context.view_layer.update()
    return name, holder


def _give(attr, value):
    """The entries that give Translate X / Rotate X / Scale X ``value`` alone (move -a and xform: 0 0, scale 1 1 on
    the other two axes)."""
    key, kind = attr[0] + "x", {"translate": 'MOVE', "rotate": 'ROTATE', "scale": 'SCALE'}[attr]
    out = {
        f"Channel Box {value}": lambda name: cb.apply_entry(key, str(value)),
        f"Attribute Editor {value}": lambda name: setattr(_node(name), f"allset_ae_{key}_text", str(value)),
        f"setAttr {value}": lambda name: cmds.setAttr(f"{name}.{key}", float(value)),
        f"Status Line {value}": lambda name: _status_line_field(kind, 'ABS', "x", str(value)),
    }
    if attr == "translate":
        out.update({
            f"move -a {value} 0 0": lambda name: cmds.move(value, 0, 0, name, a=True),
            f"xform -t {value} 0 0": lambda name: cmds.xform(name, t=(value, 0, 0)),
            f"xform -ws -t {value} 0 0": lambda name: cmds.xform(name, ws=True, t=(value, 0, 0)),
        })
    if attr == "scale":
        out[f"scale -a {value} 1 1"] = lambda name: cmds.scale(value, 1, 1, name, a=True)
    return out


def _channel_box_rotate(value):
    """``value`` typed with Rotate X, Y and Z picked in the Channel Box."""
    cb.set_selected_channels(["rx", "ry", "rz"])
    try:
        cb.apply_entry("rx", str(value))
    finally:
        cb.set_selected_channels([])


GIVEN = {
    **{name: entry for table in (ENTRIES, ROTATE_ENTRIES, SCALE_ENTRIES) for name, entry in table.items()
       if name not in ("Channel Box", "Attribute Editor", "setAttr", "Status Line", "Status Line absolute")},
    **{"rotate " + name: entry for value in (0, 10, 50) for name, entry in _give("rotate", value).items()},
    **{"scale " + name: entry for value in (2, 5) for name, entry in _give("scale", value).items()},
    **{name: entry for value in (0, 1, 4, 5) for name, entry in _give("translate", value).items()},
    "Status Line Relative X 1": lambda name: _status_line_field('MOVE', 'REL', "x", "1"),
    "rotate -a 10 20 40": lambda name: cmds.rotate(10, 20, 40, name, a=True),
    "rotate -a 50 20 40": lambda name: cmds.rotate(50, 20, 40, name, a=True),
    "rotate -a 50 20 30": lambda name: cmds.rotate(50, 20, 30, name, a=True),
    "xform -ws -ro 10 20 40": lambda name: cmds.xform(name, ws=True, ro=(10, 20, 40)),
    "xform -ws -ro 50 20 30": lambda name: cmds.xform(name, ws=True, ro=(50, 20, 30)),
    "Channel Box 10 on Rotate X Y Z": lambda name: _channel_box_rotate(10),
    **{name: entry for name, entry in _give("translate", 3.5).items() if name.split(" 3.5")[0] in (
        "Channel Box", "Attribute Editor", "setAttr")},
    "move -r 0 1 0": lambda name: cmds.move(0, 1, 0, name, r=True),
    "move -a 4 0 1": lambda name: cmds.move(4, 0, 1, name, a=True),
    "move -r 0 5 0": lambda name: cmds.move(0, 5, 0, name, r=True),
    "move -r 100 0.0001 0": lambda name: cmds.move(100, 0.0001, 0, name, r=True),
    "Status Line Y 5": lambda name: _status_line_field('MOVE', 'ABS', "y", "5"),
    "Status Line Y 1": lambda name: _status_line_field('MOVE', 'ABS', "y", "1"),
    "S": lambda _name: time_keys.set_key(bpy.context),
}
_TX, _TY = ("location", 0), ("location", 1)
_RX, _RY, _RZ, _SX = ("rotation_euler", 0), ("rotation_euler", 1), ("rotation_euler", 2), ("scale", 0)
_JTX, _JTY = (('pose.bones["joint2"].location', i) for i in (1, 2))     # joint2's Translate X and Y
_Y0 = -3.0      # Translate Y 0 on that curve: joint2 rests at Translate 0 3 0, where its bone's location is 0
_QUAT = tuple(("rotation_quaternion", i) for i in range(4))
FIVE = tuple(_give("translate", 5))
XY = ("translateX", "translateY")
_TURNED = {_RX: 0.6145, _RY: 0.7157, _RZ: 0.928}        # 35.2065 41.0047 53.1679 degrees


def _each(names, added):
    return {name: added for name in names}


# row -> (scene, the attribute read, what it reads afterwards, entry -> {curve: value of the key Auto Key adds at frame
# 10}). The key goes to a channel that has keys when the value differs from its curve and from the value it shows;
# setAttr keys one that differs from its curve.
AUTO_KEY_BY_THE_RULE = {
    "orient, Rotate X keyed": (
        dict(kind="orient", keyed=("rotateX",)), "rotate", (10.0, 20.0, 40.0),
        {**_each(("rotate Channel Box 50", "rotate Attribute Editor 50", "rotate setAttr 50", "xform -ro",
                  "rotate Status Line 50"), {_RX: 0.8727}),
         "rotate -a": {}, "xform -ws -ro": {}, "rotate -r": {_RX: 0.6145}, "Status Line relative": {_RX: 0.6145}}),
    "orient, Rotate X Y Z keyed": (
        dict(kind="orient", keyed=("rotateX", "rotateY", "rotateZ")), "rotate", (10.0, 20.0, 40.0),
        {**_each(("rotate Channel Box 50", "rotate Attribute Editor 50", "rotate setAttr 50", "xform -ro",
                  "rotate Status Line 50"), {_RX: 0.8727}),
         "rotate -a": {_RY: 0.5236}, "xform -ws -ro": {_RZ: 0.5236}, "rotate -r": _TURNED,
         "Status Line relative": _TURNED}),
    "point, locator at 4 3 0, Translate Y keyed": (
        dict(kind="point", loc_at=(4.0, 3.0, 0.0), keyed=("translateY",)), "translate", (4.0, 3.0, 0.0),
        _each(FIVE + ("move -r", "Status Line Relative X 1"), {})),
    "point, locator at 4 3 0, Translate X and Y keyed": (
        dict(kind="point", loc_at=(4.0, 3.0, 0.0), keyed=XY), "translate", (4.0, 3.0, 0.0),
        {**_each(FIVE + ("move -r", "Status Line Relative X 1", ), {_TX: 5.0}),
         **_each(("Channel Box 4", "Status Line 4", "move -a 4 0 0", "Channel Box 0", "Status Line 0", "setAttr 0",
                  "move -a 0 0 0"), {}),
         "setAttr 4": {_TX: 4.0}}),
    "point, weight 0.5": (
        dict(kind="point", weight=0.5), "translate", (4.0, 0.0, 0.0),
        _each(FIVE + ("move -r", "Status Line Relative X 1"), {_TX: 5.0})),
    "point, the value it shows": (
        dict(kind="point"), "translate", (4.0, 0.0, 0.0),
        {**_each(("Channel Box 4", "Status Line 4", "move -a 4 0 0", "Channel Box 0", "Status Line 0", "setAttr 0",
                  "move -a 0 0 0"), {}),
         "setAttr 4": {_TX: 4.0}}),
    "no constraint, the value it shows": (
        dict(), "translate", (0.0, 0.0, 0.0),
        _each(("Channel Box 0", "Status Line 0", "setAttr 0", "move -a 0 0 0"), {})),
    "parent with Maintain offset, weight 0.5": (
        dict(kind="parent", cube_at=(1.0, 2.0, 3.0), weight=0.5), "translate", (1.0, 2.0, 3.0),
        {**_each(FIVE, {_TX: 5.0}), **_each(("move -r", "Status Line Relative X 1"), {_TX: 2.0})}),
    "point-constrained joint": (
        dict(kind="joint"), "translate", (4.0, 1.0, 0.0),
        _each(("Channel Box 5", "Attribute Editor 5", "setAttr 5", "move -a 5 0 0", "move -r", "Status Line 5"),
              {_JTX: 5.0})),
    # weight 0: the channel reads the value given then (OPEN, "weight 0 / where the node rests")
    "point, weight 0": (
        dict(kind="point", weight=0.0), "translate", (5.0, 0.0, 0.0), _each(FIVE, {_TX: 5.0})),
    "parent with Maintain offset, weight 0": (
        dict(kind="parent", cube_at=(1.0, 2.0, 3.0), weight=0.0), "translate", (5.0, 2.0, 3.0),
        _each(("Channel Box 5", "Attribute Editor 5", "setAttr 5", "Status Line 5"), {_TX: 5.0})),
    "parent with Maintain offset, weight 0, Translate Y and Z 0 given too": (
        dict(kind="parent", cube_at=(1.0, 2.0, 3.0), weight=0.0), "translate", (5.0, 0.0, 0.0),
        _each(("move -a 5 0 0", "xform -t 5 0 0", "xform -ws -t 5 0 0"), {_TX: 5.0})),
    "parent with Maintain offset, weight 0, moved 1": (
        dict(kind="parent", cube_at=(1.0, 2.0, 3.0), weight=0.0), "translate", (2.0, 2.0, 3.0),
        _each(("move -r", "Status Line Relative X 1"), {_TX: 2.0})),
}
# The same rule on more rows; a word on each is in AUTO_KEY_FOLLOWS_THE_RULE.
AUTO_KEY_RULE_ROWS = {
    "point, the value it shows, from the other entries": (
        dict(kind="point"), "translate", (4.0, 0.0, 0.0),
        _each(("Attribute Editor 4", "xform -t 4 0 0", "xform -ws -t 4 0 0", "Attribute Editor 0", "xform -t 0 0 0",
               "xform -ws -t 0 0 0"), {})),
    "orient, Rotate X Y Z keyed, the value it shows": (
        dict(kind="orient", keyed=("rotateX", "rotateY", "rotateZ")), "rotate", (10.0, 20.0, 40.0),
        {**_each(("rotate Channel Box 10", "rotate Attribute Editor 10", "rotate Status Line 10", "rotate -a 10 20 40"),
                 {}),
         "rotate setAttr 10": {_RX: 0.1745}}),
    "point, weight 0.5, the value it shows": (
        dict(kind="point", weight=0.5), "translate", (4.0, 0.0, 0.0),
        {**_each(("Channel Box 4", "Attribute Editor 4", "Status Line 4", "move -a 4 0 0", "xform -t 4 0 0"), {}),
         "setAttr 4": {_TX: 4.0}}),
    "point, Translate X on a slope": (
        dict(kind="point", slope=True), "translate", (4.0, 0.0, 0.0),
        {**_each(("Channel Box 4", "Attribute Editor 4", "Status Line 4", "move -a 4 0 0", "xform -t 4 0 0"), {}),
         "setAttr 4": {_TX: 4.0}, "Channel Box 0": {_TX: 0.0}, "move -a 0 0 0": {_TX: 0.0}, "move -r": {_TX: 5.0}}),
    "point-constrained joint, Translate X and Y keyed": (
        dict(kind="joint", keyed=XY), "translate", (4.0, 1.0, 0.0),
        {**_each(("Channel Box 4", "Attribute Editor 4", "Status Line 4"), {}),
         "setAttr 4": {_JTX: 4.0}, "move -r": {_JTX: 5.0}, "Status Line Relative X 1": {_JTX: 5.0},
         "Channel Box 5": {_JTX: 5.0}, "move -a 5 0 0": {_JTX: 5.0, _JTY: _Y0},
         "xform -ws -t 5 0 0": {_JTX: 5.0, _JTY: _Y0}}),
    "orient, a Quaternion cube": (
        dict(kind="orient", keyed=("rotateX",), mode='QUATERNION'), "rotate", (10.0, 20.0, 40.0),
        {**_each(("rotate Channel Box 10", "rotate Attribute Editor 10", "rotate Status Line 10", "rotate -a 10 20 40"),
                 {}),
         "xform -ws -ro 10 20 40": {},
         # Rotate 10 20 30, 50 20 30 and 10 10 10 whole
         "xform -ws -ro": dict(zip(_QUAT, (0.9515, 0.0381, 0.1893, 0.2393))),
         **_each(("rotate -a 50 20 30", "xform -ws -ro 50 20 30"),
                 dict(zip(_QUAT, (0.8811, 0.3613, 0.2597, 0.1601)))),
         "Channel Box 10 on Rotate X Y Z": dict(zip(_QUAT, (0.9893, 0.0789, 0.0941, 0.0789)))}),
    "scale, Scale X keyed": (
        dict(kind="scale", keyed=("scaleX",)), "scale", (2.0, 3.0, 4.0),
        {**_each(("scale Channel Box 5", "scale Attribute Editor 5", "scale setAttr 5", "scale Status Line 5"),
                 {_SX: 5.0}),
         **_each(("scale Channel Box 2", "scale Attribute Editor 2", "scale Status Line 2", "scale scale -a 2 1 1"),
                 {}),
         "scale -r": {_SX: 4.0}, "scale setAttr 2": {_SX: 2.0}}),
    # the locator's 4 0 0 is 0 -4 0 under the turned group, and 5 0 0 is 0 -5 0
    "point, under a parent turned 90 about Z": (
        dict(kind="point", keyed=XY, place="turned parent"), "translate", (0.0, -4.0, 0.0),
        {**_each(("move -a 5 0 0", "move -r", "xform -ws -t 5 0 0", "Status Line 5", "Status Line Relative X 1"),
                 {_TY: -5.0}),
         **_each(("move -a 4 0 0", "xform -ws -t 4 0 0", "Status Line 4", "Channel Box 0", "Attribute Editor 0"), {}),
         "Channel Box 5": {_TX: 5.0}}),
    "point, the pivot moved": (
        dict(kind="point", place="moved pivot"), "translate", (3.5, -0.25, 0.0),
        {"Status Line 4": {}, "Status Line 5": {_TX: 4.5}, "move -r": {_TX: 4.5}, "Status Line Relative X 1": {_TX: 4.5},
         **_each(("Channel Box 5", "xform -t 5 0 0", "move -a 5 0 0", "xform -ws -t 5 0 0"), {_TX: 5.0}),
         "Channel Box 3.5": {}, "Attribute Editor 3.5": {}, "setAttr 3.5": {_TX: 3.5}}),
    "point, two targets": (
        dict(kind="two"), "translate", (4.0, 2.0, 0.0),
        {**_each(("Channel Box 4", "Attribute Editor 4", "Status Line 4", "move -a 4 0 0", "xform -t 4 0 0"), {}),
         **_each(("Channel Box 5", "move -a 5 0 0", "move -r", "xform -t 5 0 0"), {_TX: 5.0}),
         "setAttr 4": {_TX: 4.0}}),
    "a Copy Location at Influence 1": (
        dict(kind="Copy Location"), "translate", (4.0, 0.0, 0.0),
        {**_each(("Channel Box 4", "Attribute Editor 4", "Status Line 4", "move -a 4 0 0", "xform -t 4 0 0"), {}),
         **_each(("Channel Box 5", "move -a 5 0 0", "move -r", "xform -t 5 0 0"), {_TX: 5.0}),
         "setAttr 4": {_TX: 4.0}}),
    **{f"point, lengths in {name}": (
        dict(kind="point", place=unit), "translate", (4.0, 0.0, 0.0),
        {**_each(("Channel Box 4", "Attribute Editor 4", "Status Line 4", "move -a 4 0 0", "xform -t 4 0 0"), {}),
         **_each(("Channel Box 5", "move -a 5 0 0", "move -r", "xform -t 5 0 0"), {_TX: five}),
         "setAttr 4": {_TX: four}})
       for name, unit, four, five in (("centimetres", 'CENTIMETERS', 0.04, 0.05),
                                      ("millimetres", 'MILLIMETERS', 0.004, 0.005))},
    "point, weight 0, moved 1": (
        dict(kind="point", weight=0.0), "translate", (1.0, 0.0, 0.0),
        _each(("move -r", "Status Line Relative X 1"), {_TX: 1.0})),
}
AUTO_KEY_FOLLOWS_THE_RULE = {
    "point, the value it shows, from the other entries":
        "as the Channel Box and move -a, which add no key",
    "orient, Rotate X Y Z keyed, the value it shows":
        "as on Translate X",
    "point, weight 0.5, the value it shows":
        "as at weight 1",
    "point, Translate X on a slope":
        "the curve gives 9.7507 at frame 10, so 0 is keyed and the shown 4 is not (setAttr keys it)",
    "point-constrained joint, Translate X and Y keyed":
        "as on the cube (move -a 5 0 0 also gives Translate Y 0, which is neither its curve's 3 nor the shown 1)",
    "orient, a Quaternion cube":
        "a Quaternion's Rotate is keyed as one turn: it is left out only when all three values given are the shown "
        "ones, and else the whole rotation given is keyed",
    "point, under a parent turned 90 about Z":
        "a world move changes Translate Y there, and Translate X stays the shown 0",
    "point, the pivot moved":
        "as with the pivot at the origin (the pivot rests on the locator, so Translate shows 3.5 -0.25 0)",
    "point, two targets": "as with one target",
    "a Copy Location at Influence 1":
        "a constraint made outside the kit that drives the channel alone, as a point constraint",
    "point, lengths in centimetres": "as in metres",
    "point, lengths in millimetres": "as in metres",
    "scale, Scale X keyed":
        "as on Translate X",
}
# the row of AUTO_KEY_RULE_ROWS that is a known limit -> its entry of OPEN
AUTO_KEY_OPEN = {"point, weight 0, moved 1": "weight 0 / where the node rests"}


def _auto_key_rows(table):
    bad = []
    for row, (scene, attr, reads, wants) in table.items():
        for entry, added in wants.items():
            name, holder = _rule_scene(**scene)
            before = _keys(holder)
            _run(GIVEN[entry], name)
            want = {curve: sorted(keys + ([(10.0, added[curve])] if curve in added else []))
                    for curve, keys in before.items()}
            keys, got = _keys(holder), cmds.getAttr(f"{name}.{attr}")[0]
            if keys != want or any(abs(g - w) > 1e-3 for g, w in zip(got, reads)):
                bad.append((row, entry, {c: k for c, k in keys.items() if k != want.get(c)}, got))
    bpy.context.scene.allset_auto_key = False
    assert not bad, bad


def test_auto_key_keys_a_value_that_differs_from_the_curve_and_the_shown_value():
    """A channel with a key from before its constraint gets a key at frame 10 only when the value given differs from
    both the value of its curve and the value it shows, from every entry; setAttr keys a value that differs
    from the curve. A world move or turn starts from the value the channel shows."""
    _auto_key_rows(AUTO_KEY_BY_THE_RULE)


def test_auto_key_on_more_rows():
    assert set(AUTO_KEY_RULE_ROWS) == set(AUTO_KEY_FOLLOWS_THE_RULE) | set(AUTO_KEY_OPEN)
    assert not set(AUTO_KEY_FOLLOWS_THE_RULE) & set(AUTO_KEY_OPEN)
    assert all(AUTO_KEY_FOLLOWS_THE_RULE.values())
    assert set(AUTO_KEY_OPEN.values()) <= set(OPEN)
    _auto_key_rows(AUTO_KEY_RULE_ROWS)


def _twice(first, second, **scene):
    """The key at frame 10 on the first keyed curve after entry ``first``, and after entry ``second`` following it."""
    name, holder = _rule_scene(**scene)
    out = []
    for entry in (first, second):
        _run(GIVEN[entry], name)
        out.append({c: v for c, keys in _keys(holder).items() for t, v in keys if t == 10.0})
    return out


def test_a_value_typed_again_at_the_same_frame_corrects_the_key():
    """A channel that has a key at the current frame takes the value
    given, the shown one too: 5 typed, then the shown 4, leaves the key at 4 (Rotate X 50, then the shown 10)."""
    bad = []
    for entry in ("Channel Box {} ", "Attribute Editor {} ", "Status Line {} ", "setAttr {} ", "move -a {} 0 0 ",
                  "xform -t {} 0 0 ", "xform -ws -t {} 0 0 "):
        entry = entry.strip()
        got = _twice(entry.format(5), entry.format(4), kind="point")
        if got != [{_TX: 5.0}, {_TX: 4.0}]:
            bad.append((entry, got))
    # a world point under the turned parent is Translate Y; a move that does not give X leaves the X key alone
    got = _twice("Status Line 5", "Status Line 4", kind="point", keyed=XY, place="turned parent")
    if got != [{_TY: -5.0}, {_TY: -4.0}]:
        bad.append(("turned parent", got))
    got = _twice("Channel Box 5", "move -r 0 1 0", kind="point", keyed=XY)
    if got != [{_TX: 5.0}, {_TX: 5.0, _TY: 1.0}]:
        bad.append(("move -r 0 1 0", got))
    got = _twice("Channel Box 5", "Status Line Y 1", kind="point", keyed=XY)
    if got != [{_TX: 5.0}, {_TX: 5.0, _TY: 1.0}]:
        bad.append(("Status Line Y 1", got))
    # (the skeleton's up axis is world Z: joint2 rests at the world point 4 0 1)
    got = _twice("move -a 5 0 0", "move -a 4 0 1", kind="joint", keyed=XY)
    if got != [{_JTX: 5.0, _JTY: _Y0}, {_JTX: 4.0, _JTY: _Y0 + 1.0}]:
        bad.append(("joint", got))
    turns = [(f"rotate {e} 50", f"rotate {e} 10") for e in ("Channel Box", "Attribute Editor", "Status Line", "setAttr")]
    for first, second in turns + [("rotate -a 50 20 40", "rotate -a 10 20 40")]:
        got = _twice(first, second, kind="orient", keyed=("rotateX", "rotateY", "rotateZ"))
        if got != [{_RX: 0.8727}, {_RX: 0.1745}]:
            bad.append((first, second, got))
    # Rotate 50 20 30, then the shown 10 20 40: the whole rotation again
    got = _twice("rotate -a 50 20 30", "rotate -a 10 20 40", kind="orient", keyed=("rotateX",), mode='QUATERNION')
    if got != [dict(zip(_QUAT, q)) for q in ((0.8811, 0.3613, 0.2597, 0.1601), (0.9271, 0.0215, 0.1919, 0.3213))]:
        bad.append(("quaternion", got))
    bpy.context.scene.allset_auto_key = False
    assert not bad, bad


def test_a_move_leaves_the_key_of_an_axis_nobody_gave():
    """Every Translate channel has a key at frame 10 and shows
    another value (its constraint's): a world move along one axis changes the key of the channel along that axis
    alone, under a parent turned 90 about Z (world X is Translate -Y) and on a joint whose parent joint is turned 90
    about X (world Y is Translate -Y). A small step on one axis counts beside a large one on another."""
    bad = []
    xyz, first = ("translateX", "translateY", "translateZ"), (0.25, 3.25, 0.25)
    for scene, reads, rows in (
            (dict(kind="point", place="turned parent"), (0.0, -4.0, 0.0), {
                "Status Line 5": (0.25, -5.0, 0.25), "move -r": (0.25, -5.0, 0.25),
                "Status Line Relative X 1": (0.25, -5.0, 0.25), "move -r 100 0.0001 0": (0.0001, -104.0, 0.25)}),
            (dict(kind="joint"), (4.0, 0.0, -1.0), {
                "Status Line Y 5": (0.25, -5.0, 0.25), "move -r 0 5 0": (0.25, -5.0, 0.25)})):
        for entry, want in rows.items():
            name, holder = _rule_scene(keyed=xyz, **scene)
            if name == "joint2":
                bpy.context.scene.allset_auto_key = False
                cmds.setAttr("joint1.rotateX", 90.0)
                bpy.context.scene.allset_auto_key = True
            for attr, value in zip(xyz, first):
                cmds.setAttr(f"{name}.{attr}", value)
            assert all(len(keys) == 2 for keys in _keys(holder).values()), _keys(holder)
            _run(GIVEN[entry], name)
            got = [cmds.keyframe(name, q=True, at=attr, t=(10, 10), vc=True)[0] for attr in xyz]
            shown = cmds.getAttr(name + ".translate")[0]
            if any(abs(g - w) > 2e-5 for g, w in zip(got, want)) or any(abs(g - w) > TOL for g, w in zip(shown, reads)):
                bad.append((scene["kind"], entry, got, want, shown))
    bpy.context.scene.allset_auto_key = False
    assert not bad, bad


def test_auto_key_in_an_animation_layer():
    """The point-constrained cube keyed on the selected AnimLayer1:
    the shown 4 adds no key to the layer, 5 does."""
    for entry, want in (("Channel Box 4", 0), ("Attribute Editor 4", 0), ("xform -t 4 0 0", 0), ("Channel Box 5", 1)):
        name, cube = _rule_scene(kind="point", place="layer")
        _run(GIVEN[entry], name)
        found = [(round(kp.co.x, 4), round(kp.co.y, 4)) for layer in anim_layers.tracks(cube)
                 for fc in anim_layers.layer_curves(cube, layer) for kp in fc.keyframe_points]
        assert len([k for k in found if k[0] == 10.0]) == want, (entry, found)
    bpy.context.scene.allset_auto_key = False


def test_open_auto_key_on_a_scale_keyed_after_its_constraint():
    """OPEN "Scale keyed after its constraint": the kit adds a key of 5 from six entries and of 4 from scale -r
    2 2 2 (twice the shown 2)."""
    assert "Scale keyed after its constraint / Auto Key" in OPEN
    bad = []
    for entry in ("scale Channel Box 5", "scale Attribute Editor 5", "scale setAttr 5", "scale Status Line 5",
                  "scale scale -a 5 1 1", "xform -s", "scale -r"):
        name, cube = _rule_scene(kind="scale", keyed=())
        bpy.context.scene.allset_auto_key = False
        bpy.context.scene.frame_set(1)
        cmds.setKeyframe(name, at="scaleX", t=1)
        bpy.context.scene.frame_set(10)
        bpy.context.scene.allset_auto_key = True
        _run(GIVEN[entry], name)
        got = [k for k in _keys(cube)[_SX] if k[0] == 10.0]
        if got != [(10.0, 4.0 if entry == "scale -r" else 5.0)]:
            bad.append((entry, got))
    bpy.context.scene.allset_auto_key = False
    assert not bad, bad


def test_open_s_after_the_shown_value_keys_the_own_value():
    """OPEN "a key made after the constraint / the value S keys": the shown 4 typed, then S: the key is 0."""
    assert _twice("Channel Box 4", "S", kind="point")[1][_TX] == 0.0
    bpy.context.scene.allset_auto_key = False


def test_auto_key_compares_with_where_the_target_is_now():
    """The locator turns to 50 0 0 and nothing has drawn since: rotate -a 50 0 0 gives the value the cube shows now
    and keys nothing, rotate -a 10 0 0 (what it showed before) keys Rotate X."""
    for value, want in ((50, []), (10, [(10.0, 0.1745)])):
        _name, cube = _rule_scene(kind="orient", keyed=("rotateX",))
        cmds.setAttr("locator1.rotate", 50.0, 0.0, 0.0)
        cmds.rotate(value, 0, 0, "pCube1", a=True)
        assert _keys(cube)[_RX][1:] == want, (value, _keys(cube))
    bpy.context.scene.allset_auto_key = False


# The Auto Key rule runs on one cube (weights, Rotate, Scale, a target off the cube's axis, two targets, a Quaternion
# cube, a turned parent, a moved pivot, an animation layer, centimetres and millimetres) and on one child joint. The
# hard scenes (tests/hard_scenes.py) it does not run in, each with its reason:
AUTO_KEY_SCENES_NOT_USED = {
    "hidden": "the write is one node's: an entry reaches a hidden picked node like a shown one, which the Translate "
              "value test over the hard scenes checks; a hidden constrained node with keys is not run here",
    "active_out": "which nodes an entry takes is checked by the Translate value test over the hard scenes; the "
                  "write is one node's",
    "several": "which nodes an entry takes is checked by the Translate value test over the hard scenes; the write "
               "is one node's",
    "locked": "a locked channel takes no value from any entry before the constraint is looked at "
              "(cb_values.write_channel), so no key follows",
    "nonkeyable": "not run: a nonkeyable channel that still has keys under a constraint is not pinned here",
    "centimetre_units": "one Blender unit is a centimetre there, so the numbers compared are those of the metre rows",
    "layer_base": "not run: with BaseAnimation selected the key goes to that layer's curves by the same rule as to "
                  "AnimLayer1's; a constrained node there is not pinned here",
    "joint_root": "the joint rows are a child joint (Translate X and Y of a point-constrained joint)",
    "joint_posed": "as joint_root",
    "skeleton_object": "the skeleton object is an object like the cube",
    "skeleton_edit": "no channel is a constrained one in skeleton Edit mode (cb_values.constraint_driven)",
}


def test_the_hard_scenes_left_out_of_the_auto_key_rule_are_named():
    import hard_scenes as hs
    scenes = {make.__name__ for make in hs.SCENES}
    used = {"plain", "constraint", "quaternion", "joint_child", "parent", "pivot", "centimetres", "layer"}
    assert set(AUTO_KEY_SCENES_NOT_USED) | used == scenes, scenes ^ (set(AUTO_KEY_SCENES_NOT_USED) | used)
    assert not set(AUTO_KEY_SCENES_NOT_USED) & used


# --- the undo step of the Auto Key write, and the entries that key after the owner's write -------------------------

def _steps(run):
    """The undo steps ``run`` leaves: their number and the name of the newest."""
    bpy.ops.ed.undo_push(message="start")
    undo_text._scan()
    serial = undo_text._serial[0]
    run()
    undo_text._scan()
    count = undo_text._serial[0] - serial
    return count, (undo_text._stack[-1] if count else None)


# the script entries as typed in the Command Line -> the Translate X key at frame 10
TYPED = {
    "cmds.setAttr('pCube1.translateX', 5)": 5.0,
    "cmds.move(5, 0, 0, 'pCube1', a=True)": 5.0,
    "cmds.move(1, 0, 0, 'pCube1', r=True)": 5.0,
    "cmds.xform('pCube1', t=(5, 0, 0))": 5.0,
    "cmds.xform('pCube1', ws=True, t=(5, 0, 0))": 5.0,
}


def test_the_auto_key_write_on_a_constrained_channel_is_in_the_entry_s_undo_step():
    """The point-constrained cube with a Translate X key from before the constraint, Auto Key on. Run from a script
    or a field, an entry pushes no undo step of its own for the value or the key: they are in the step of the field
    edit or of the caller. The same command typed in the Command Line is one undo step, named by the typed text.
    An undo takes the key and the cube's own value back."""
    first = {("location", 0): [(1.0, 0.0)]}
    bad = []
    for name, entry in ENTRIES.items():
        _keyed_before("point")
        got = _steps(lambda: _run(entry, "pCube1"))
        keys = _keys(bpy.data.objects["pCube1"])
        bpy.ops.ed.undo_push(message="value")
        bpy.ops.ed.undo()
        cube = bpy.data.objects["pCube1"]
        if got != (0, None) or keys != {("location", 0): [(1.0, 0.0), (10.0, 5.0)]} or _keys(cube) != first \
                or tuple(cube.location) != (0.0, 0.0, 0.0):
            bad.append((name, got, keys, _keys(cube), tuple(cube.location)))
    wm = bpy.context.window_manager
    for text, value in TYPED.items():
        _keyed_before("point")
        got = _steps(lambda: setattr(wm, "allset_cmd", text))
        keys = _keys(bpy.data.objects["pCube1"])
        bpy.ops.ed.undo()
        cube = bpy.data.objects["pCube1"]
        if got != (1, text) or keys != {("location", 0): [(1.0, 0.0), (10.0, value)]} or _keys(cube) != first \
                or tuple(cube.location) != (0.0, 0.0, 0.0):
            bad.append((text, got, keys, _keys(cube), tuple(cube.location)))
    bpy.context.scene.allset_auto_key = False
    assert not bad, bad


# The functions that call the owner's write_channel or write_attr, each with the Auto Key call that runs after the write
# there.
# With Auto Key on the owner takes a value on a constrained channel that has keys because the entry keys it next, so
# a new caller has to key too. The list may only get shorter.
WRITE_PLACES = {
    ("ui.cb_values", "enter_value"): "auto_key.key_channels(",
    ("ui.channel_box", "apply_entry"): "auto_key.key_channels(",
    ("ui.attribute_fields", "ChannelField.write"): "auto_key.key_channels(",    # ChannelField.confirm
    ("command_line.cmds_node_attrs", "set_attr"): "auto_key.key_channels(",
    ("command_line.cmds_shim", "_write_channels"): "_auto_key_nodes(",          # move, rotate, scale, xform
    ("command_line.cmds_shim", "_set_key"): "_auto_key_channels(",           # setAttr (write_attr)
    ("ui.cb_values", "write_channel"): "auto_key.key_channels(",             # write_attr, for the callers above
    ("ui.cb_values", "write_held"): "auto_key.key_channels(",    # the drags (cb_slider, cb_drag, attribute_fields)
    # keyed by Auto Key's own look at the changed nodes, like the same commands on a free node
    ("ui.cb_menus", "_act_duplicate"): "(auto_key._on_depsgraph)",
    ("ui.cb_menus", "ALLSET_OT_cb_paste_attr_values.execute"): "(auto_key._on_depsgraph)",
    ("operators.snap_align", "match_transform"): "(auto_key._on_depsgraph)",
}


def _calls_of_write_channel():
    import ast
    import pathlib
    root = pathlib.Path(import_module(kit.MODULE).__file__).parent
    found = set()

    def walk(node, module, path):
        for child in ast.iter_child_nodes(node):
            inner = path + [child.name] if isinstance(child, (ast.FunctionDef, ast.ClassDef)) else path
            if isinstance(child, ast.Call):
                func = child.func
                if (func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)) \
                        in ("write_channel", "write_attr"):
                    found.add((module, ".".join(path)))
            walk(child, module, inner)

    for file in sorted(root.rglob("*.py")):
        module = ".".join(file.relative_to(root).with_suffix("").parts)
        walk(ast.parse(file.read_text(encoding="utf-8")), module, [])
    return found, root


def test_every_caller_of_the_write_owner_keys_after_it():
    found, root = _calls_of_write_channel()
    assert found <= set(WRITE_PLACES), sorted(found - set(WRITE_PLACES))
    gone = sorted(set(WRITE_PLACES) - found)
    assert not gone, ("no longer calls write_channel: take it out of WRITE_PLACES", gone)
    for (module, _function), call in WRITE_PLACES.items():
        text = (root / (module.replace(".", "/") + ".py")).read_text(encoding="utf-8")
        assert call in text, (module, call)


# --- weight 0, constraints that work from the own value, setKeyframe -v -----------------------------------------------

def test_a_value_given_at_weight_0():
    """Weight 0 on the one target: the cube stands at its own value (0 0 0 under the point constraint: ``OPEN``; 1 2 3
    under the parent constraint with Maintain offset), so the value given shows."""
    assert "weight 0 / where the node rests" in OPEN
    _line("point, weight 0, where the node rests", "Channel Box")
    for scene, rest in ((point, (0.0, 0.0, 0.0)), (parent_offset, (1.0, 2.0, 3.0))):
        for name in ("Channel Box", "setAttr", "move -a", "xform -t", "Status Line"):
            _line(f"{SCENES[scene][0]}, weight 0, the value given", name)
            scene(0.0)
            _reads_are("pCube1", rest, (scene.__name__, name, "weight 0 before"))
            _run(ENTRIES[name], "pCube1")
            _reads_are("pCube1", OWN[name][scene is not point], (scene.__name__, name, "weight 0 after"))


def test_a_constraint_that_works_from_the_own_value_takes_it():
    """A Copy Location at Influence 0.5 (outside the kit's weights) blends the cube's own value with the target at
    4 0 0: Translate X 5 is written and reads 4.5. A Copy Location with Offset on adds the own value (the offset
    1 2 3) to the target: Translate X 5 is written and the cube stands at 9 2 3."""
    for label, start, want, own in (("blend", (0.0, 0.0, 0.0), (4.5, 0.0, 0.0), (5.0, 0.0, 0.0)),
                                    ("offset", (1.0, 2.0, 3.0), (9.0, 2.0, 3.0), (5.0, 2.0, 3.0))):
        for name in ("Channel Box", "Attribute Editor", "setAttr"):
            _line({"blend": "Copy Location at Influence 0.5", "offset": "Copy Location with Offset"}[label], name)
            _clean()
            locator = _locator()
            cube = _cube("pCube1", start)
            con = cube.constraints.new('COPY_LOCATION')
            con.target = locator
            if label == "blend":
                con.influence = 0.5
            else:
                con.use_offset = True
            _pick(cube)
            _run(ENTRIES[name], "pCube1")
            _reads_are("pCube1", want, (label, name))
            assert all(abs(g - w) < TOL for g, w in zip(cube.location, own)), (label, name, tuple(cube.location))


def test_open_set_keyframe_value_is_written_under_the_constraint():
    assert "setKeyframe -v / constrained channel" in OPEN
    _line("point", "setKeyframe -v")
    cube, _node_name = point()
    cmds.setKeyframe("pCube1", at="translateX", v=5)
    _reads_are("pCube1", (4.0, 0.0, 0.0), ("setKeyframe -v",))
    assert abs(cube.location.x - 5.0) < TOL, tuple(cube.location)


# --- more rows of the constrained joint --------------------------------------------------------------------------------

def test_a_constrained_joint_follows_the_target_and_keeps_its_place_when_the_constraint_goes():
    """After a value through each entry: the locator moves 1 up and joint2 reads 4 2 0; the constraint is deleted and
    joint2 still reads 4 2 0."""
    for name, entry in ENTRIES.items():
        _line("point-constrained joint, the target moved, the constraint deleted", name)
        arm, pb = _joint_scene()
        _run(entry, "joint2")
        cmds.setAttr("locator1.translateZ", 2.0)        # up, in the kit's axes: Y of joint1's axes
        _reads_are("joint2", (4.0, 2.0, 0.0), (name, "joint, target moved"))
        pb = arm.pose.bones["joint2"]
        nodes = constraint_nodes.nodes(pb)
        assert len(nodes) == 1, (name, nodes)
        constraint_nodes.delete(bpy.context, nodes[0])
        bpy.context.view_layer.update()
        assert not arm.pose.bones["joint2"].constraints, name
        _reads_are("joint2", (4.0, 2.0, 0.0), (name, "joint, constraint deleted"))


# --- a joint an IK handle turns ----------------------------------------------------------------------------------------

def _ik_chain():
    """Joints at 0 0 0, 2 0 1, 4 0 0 and 6 0 1 with an IK handle from joint1 to joint4, moved to 4 2 0."""
    _clean()
    cmds.select(cl=True)
    for p in ((0, 0, 0), (2, 0, 1), (4, 0, 0), (6, 0, 1)):
        cmds.joint(p=p)
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    bpy.ops.object.mode_set(mode='OBJECT')
    handle = ik_handle.create_ik(bpy.context, arm, ("joint1", 'HEAD'), ("joint4", 'HEAD'))
    handle.location = (4.0, 2.0, 0.0)
    bpy.context.view_layer.update()
    return arm


def _chain_end(arm):
    bpy.context.view_layer.update()
    return tuple(arm.matrix_world @ arm.pose.bones["joint4"].head)


def test_the_shown_rotate_given_back_to_an_ik_joint_keeps_the_chain_on_the_handle():
    """joint2 shows the solved Rotate. Given back as shown (the Attribute Editor field's text, the Channel Box
    entry, setAttr with getAttr's value) it changes nothing: the chain's end stays at the handle, 4 2 0."""
    again = {
        "Attribute Editor": lambda pb: setattr(pb, "allset_ae_ry_text", pb.allset_ae_ry_text),
        "setAttr": lambda pb: cmds.setAttr("joint2.rotateY", cmds.getAttr("joint2.rotateY")),
        "setAttr with three values": lambda pb: cmds.setAttr("joint2.rotate", *cmds.getAttr("joint2.rotate")[0]),
    }
    for name, entry in again.items():
        _line("IK joint, the shown Rotate given back", name)
        arm = _ik_chain()
        pb = arm.pose.bones["joint2"]
        before = [round(v, 3) for n in ("joint1", "joint2", "joint3") for v in cmds.getAttr(n + ".rotate")[0]]
        assert abs(cmds.getAttr("joint2.rotateY")) > 20.0, before
        entry(pb)
        end = _chain_end(arm)
        assert all(abs(g - w) < 1e-3 for g, w in zip(end, (4.0, 2.0, 0.0))), (name, end)
        after = [round(v, 3) for n in ("joint1", "joint2", "joint3") for v in cmds.getAttr(n + ".rotate")[0]]
        assert after == before, (name, before, after)


def test_open_another_value_on_an_ik_joint_moves_the_chain_off_the_handle():
    assert "IK joint / another value" in OPEN
    _line("IK joint, another value", "setAttr")
    arm = _ik_chain()
    cmds.setAttr("joint2.rotateY", 10.0)
    end = _chain_end(arm)
    assert max(abs(g - w) for g, w in zip(end, (4.0, 2.0, 0.0))) > 0.1, end


# --- the lists -------------------------------------------------------------------------------------------------------

def test_every_listed_line_is_run_and_every_line_run_is_listed():
    """Runs last: the three lists do not overlap, every line of KIT_RULE says what the kit does,
    every line of OPEN_LINES names an entry of OPEN, and no list names a line the value tests above did not run."""
    rule = _kit_rule_lines()
    assert not BY_THE_RULE & set(rule), sorted(BY_THE_RULE & set(rule))
    assert not (BY_THE_RULE | set(rule)) & set(OPEN_LINES), sorted((BY_THE_RULE | set(rule)) & set(OPEN_LINES))
    assert all(KIT_RULE.values())
    assert set(OPEN_LINES.values()) <= set(OPEN), set(OPEN_LINES.values()) - set(OPEN)
    listed = BY_THE_RULE | set(rule) | set(OPEN_LINES)
    assert _RAN == listed, (sorted(listed - _RAN), sorted(_RAN - listed))
