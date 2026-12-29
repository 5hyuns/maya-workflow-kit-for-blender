"""A value given to a channel a constraint drives alone, through the entries that do not type it: ``+=``, the Status
Line's Relative fields, the drags (a middle drag in the view, a value field, an Attribute Editor field), Duplicate
Values, Paste Selected Attribute Values, Match Transformations and the script commands with -relative. One owner:
``ui/cb_values.write_channel`` takes the value (typed values: ``test_constrained_write_one_rule``) and
``ui/cb_values.start_value`` says what a relative edit starts from, the value the channel shows.

With Auto Key on a channel that has keys gets a key at the current frame with the value given. Without keys, or with
Auto Key off, every entry works from the node's own value, and the value given stays on the node
(``WITHOUT_KEYS_BY_THE_RULE``; where it shows and where the constraint's does: ``OPEN``).

``BY_THE_RULE`` and ``RULE_ROWS`` hold the lines, ``KIT_RULE`` a word on each row of the second one. ``OPEN``: known
limits, with what the kit does.

A value given counts until the time changes: an edit after it goes on from there (``ORDERS_BY_THE_RULE``,
``MORE_ORDERS``; ``ui/cb_given``). A node keyed after its parent constraint, and one a Blender constraint adds
its own value to, is edited from its own values (``AFTER_THE_CONSTRAINT``).

Hard scenes in here: a constraint, a parent (an object, a joint), a moved pivot, a quaternion rotation, joints in Pose
mode, a locked channel (also of a quaternion), several objects, centimetres; those that need no key from before the
constraint come from ``hard_scenes``. Left out: a hidden object and an active object out of the selection (which
nodes an entry takes is settled before the owner), an animation layer (``test_auto_key_in_an_animation_layer`` runs the
owner in one), skeleton Edit mode (no channel is a constrained one there)."""

import math
import types
from importlib import import_module
from types import SimpleNamespace

import bpy

import hard_scenes as hs
import kit
import test_constrained_write_one_rule as cw

cb, cmds, dag = cw.cb, cw.cmds, cw.dag
values = import_module(kit.MODULE + ".ui.cb_values")
menus = import_module(kit.MODULE + ".ui.cb_menus")
cb_drag = import_module(kit.MODULE + ".ui.cb_drag")
cb_slider = import_module(kit.MODULE + ".ui.cb_slider")
fields = import_module(kit.MODULE + ".ui.attribute_fields")
auto_key = import_module(kit.MODULE + ".operators.auto_key")

T, R, S = ("tx", "ty", "tz"), ("rx", "ry", "rz"), ("sx", "sy", "sz")


# --- the drags, run through their operators' own methods -------------------------------------------------------------

class _WindowManager:
    """The window manager, but a modal operator is not handed over to it."""

    def modal_handler_add(self, _op):
        return None

    def __getattr__(self, name):
        return getattr(bpy.context.window_manager, name)


class _Context:
    """``bpy.context`` with a view to drag in (a headless Blender has none)."""

    def __init__(self, **more):
        self.window = bpy.context.window or bpy.context.window_manager.windows[0]
        self.window_manager = _WindowManager()
        self.region = SimpleNamespace(width=4000, height=4000)
        self.region_data = None
        self.header = []
        self.area = SimpleNamespace(type='VIEW_3D', header_text_set=self.header.append, tag_redraw=lambda: None)
        self.__dict__.update(more)

    def __getattr__(self, name):
        return getattr(bpy.context, name)


def _operator(cls):
    op = SimpleNamespace(report=lambda *_a: None)
    for name, value in vars(cls).items():
        if isinstance(value, types.FunctionType):
            setattr(op, name, types.MethodType(value, op))
        elif isinstance(value, staticmethod):
            setattr(op, name, value.__func__)
    return op


def _event(kind, value='NOTHING', x=0):
    return SimpleNamespace(type=kind, value=value, mouse_x=x, mouse_y=0, mouse_region_x=x, mouse_region_y=0,
                           ctrl=False, shift=False, alt=False)


def _pull(op, context, px, button, end='RELEASE'):
    for x in (px // 2, px):
        op.modal(context, _event('MOUSEMOVE', x=x))
        bpy.context.view_layer.update()
    return op.modal(context, _event('ESC', 'PRESS', px) if end == 'ESC' else _event(button, end, px))


def middle_drag(keys, px, end='RELEASE'):
    """A middle drag in the view with the channels ``keys`` picked: 100 px = 1, 20 px = 10 degrees."""
    def run(_name):
        cb.set_selected_channels(list(keys))
        op, context = _operator(cb_slider.ALLSET_OT_cb_virtual_slider), _Context()
        assert op.invoke(context, _event('MIDDLEMOUSE', 'PRESS')) == {'RUNNING_MODAL'}
        _pull(op, context, px, 'MIDDLEMOUSE', end)
        cb.set_selected_channels([])
        return [text for text in context.header if text]
    return run


def field_drag(keys, px, end='RELEASE'):
    """A left drag across the value field of ``keys[0]``."""
    def run(_name):
        cb.set_selected_channels(list(keys))
        op, context = _operator(cb_drag.ALLSET_OT_cb_field_drag), _Context()
        op.key, op.start_x = keys[0], 0
        if op.invoke(context, _event('MOUSEMOVE', x=px // 4)) == {'RUNNING_MODAL'}:
            _pull(op, context, px, 'LEFTMOUSE', end)
        cb.set_selected_channels([])
    return run


def ae_drag(key, px, end='RELEASE'):
    """A middle drag on an Attribute Editor field."""
    def run(name):
        node = cw._node(name)
        path = f"allset_ae_{key}_text"
        if node.id_data is not node:
            path = f"{node.path_from_id()}.{path}"
        context = _Context()
        context.property = (node.id_data, path, -1)
        fields._handoff[context.window.as_pointer()] = fields.under_pointer(context), 'MIDDLEMOUSE', 0
        op = _operator(fields.ALLSET_OT_attribute_field_drag)
        try:
            assert op.invoke(context, _event('MIDDLEMOUSE', 'PRESS')) == {'RUNNING_MODAL'}
        finally:
            fields._handoff.clear()
        _pull(op, context, px, 'MIDDLEMOUSE', end)
    return run


# --- the other entries -----------------------------------------------------------------------------------------------

def typed(keys, text):
    def run(_name):
        cb.set_selected_channels(list(keys))
        cb.apply_entry(keys[0], text)
        cb.set_selected_channels([])
    return run


def _raw(key, value):
    return math.radians(value) if key in R else cmds._to_bu(value) if key in T else value


def paste(keys, numbers):
    def run(_name):
        menus._values_clipboard.clear()
        menus._values_clipboard.update({k: _raw(k, v) for k, v in zip(keys, numbers)})
        assert bpy.ops.allset.cb_paste_attr_values('EXEC_DEFAULT', True) == {'FINISHED'}
    return run


def _from_other(keys, numbers, act):
    """locator9 with ``numbers`` on ``keys`` is picked after the node, so it leads."""
    def run(name):
        node = cw._node(name)
        other = bpy.data.objects.new("locator9", None)
        bpy.context.scene.collection.objects.link(other)
        for key, value in zip(keys, numbers):
            cb.set_value(other, key, _raw(key, value))
        dag.set_picked(bpy.context, [node, other])
        bpy.context.view_layer.objects.active = other
        bpy.context.view_layer.update()
        cb.set_selected_channels(list(keys))
        act()
        cb.set_selected_channels([])
    return run


def duplicate(keys, numbers):
    return _from_other(keys, numbers, lambda: bpy.ops.allset.cb_duplicate_values('EXEC_DEFAULT', True))


def match(kind, keys, numbers):
    return _from_other(keys, numbers, lambda: bpy.ops.allset.match_transform('EXEC_DEFAULT', True, kind=kind))


def _ae(key, text):
    return lambda name: setattr(cw._node(name), f"allset_ae_{key}_text", text)


ENTRIES = {
    "Channel Box X +=1": typed(("tx",), "+=1"),
    "Attribute Editor X +=1": _ae("tx", "+=1"),
    "Status Line Relative X 1": lambda n: cw._status_line_field('MOVE', 'REL', "x", "1"),
    "xform -r -t 1 0 0": lambda n: cmds.xform(n, r=True, t=(1, 0, 0)),
    "xform -r -ws -t 1 0 0": lambda n: cmds.xform(n, r=True, ws=True, t=(1, 0, 0)),
    "move -r 1 0 0": lambda n: cmds.move(1, 0, 0, n, r=True),
    "move -a 5 0 0": lambda n: cmds.move(5, 0, 0, n, a=True),
    "xform -ws -t 5 0 0": lambda n: cmds.xform(n, ws=True, t=(5, 0, 0)),
    "Status Line X 5": lambda n: cw._status_line_field('MOVE', 'ABS', "x", "5"),
    "move -r -os 1 0 0": lambda n: cmds.move(1, 0, 0, n, r=True, os=True),
    "middle drag X": middle_drag(("tx",), 100),
    "middle drag X Y Z": middle_drag(T, 100),
    "field drag X": field_drag(("tx",), 100),
    "Attribute Editor drag X": ae_drag("tx", 100),
    "Paste 7 8 9": paste(T, (7, 8, 9)),
    "Duplicate Values 7 8 9": duplicate(T, (7, 8, 9)),
    "Match Translation 7 7 7": match('TRANSLATE', T, (7, 7, 7)),
    "Channel Box Rotate X 50": typed(("rx",), "50"),
    "Attribute Editor Rotate X 50": _ae("rx", "50"),
    "Status Line Rotate X 50": lambda n: cw._status_line_field('ROTATE', 'ABS', "x", "50"),
    "setAttr .rx 50": lambda n: cmds.setAttr(n + ".rx", 50.0),
    "setAttr .rotate 50 20 30": lambda n: cmds.setAttr(n + ".rotate", 50.0, 20.0, 30.0),
    "Channel Box Rotate X +=10": typed(("rx",), "+=10"),
    "middle drag Rotate X": middle_drag(("rx",), 20),
    "rotate -r 0 0 30": lambda n: cmds.rotate(0, 0, 30, n, r=True),
    "rotate -r 0 30 0": lambda n: cmds.rotate(0, 30, 0, n, r=True),
    "rotate -r -os 0 0 30": lambda n: cmds.rotate(0, 0, 30, n, r=True, os=True),
    "xform -r -ro 0 0 30": lambda n: cmds.xform(n, r=True, ro=(0, 0, 30)),
    "Status Line Relative Z 30": lambda n: cw._status_line_field('ROTATE', 'REL', "z", "30"),
    "Paste Rotate 50 60 70": paste(R, (50, 60, 70)),
    "Duplicate Values Rotate 50 60 70": duplicate(R, (50, 60, 70)),
    "Match Rotation 50 60 70": match('ROTATE', R, (50, 60, 70)),
    "scale -r 2 2 2": lambda n: cmds.scale(2, 2, 2, n, r=True),
    "xform -r -s 2 2 2": lambda n: cmds.xform(n, r=True, s=(2, 2, 2)),
    "Status Line Relative Scale X 2": lambda n: cw._status_line_field('SCALE', 'REL', "x", "2"),
    "Channel Box Scale X +=1": typed(("sx",), "+=1"),
}


# --- the scenes ------------------------------------------------------------------------------------------------------

def _ten(ob_name, holder, auto=True):
    scene = bpy.context.scene
    scene.frame_set(10)
    scene.allset_auto_key = auto
    bpy.context.view_layer.update()
    return ob_name, holder


def quarter_turn(offset, keyed=("translateX", "translateY", "translateZ"), kind="parent"):
    """pCube1 at the origin, keyed at frame 1, held by a parent (or orient) constraint to locator1 at 4 0 0 turned 90
    about Z: with Maintain offset (the locator turned afterwards) Translate shows 4 -4 0, without 4 0 0."""
    cw._clean()
    cw._locator()
    cube = cw._cube("pCube1", (0.0, 0.0, 0.0))
    cw._pick(cube)
    for attr in keyed:
        cmds.setKeyframe("pCube1", at=attr, t=1)
    if not offset:
        cmds.setAttr("locator1.rotateZ", 90.0)
    constrain = cmds.parentConstraint if kind == "parent" else cmds.orientConstraint
    constrain("locator1", "pCube1", mo=offset)
    if offset:
        cmds.setAttr("locator1.rotateZ", 90.0)
    cw._pick(cube)
    return _ten("pCube1", cube)


def turned_joint(kind, keyed):
    """joint2 (Translate 0 3 0) held by locator1 at 4 0 1: an orient constraint to it turned 10 20 40, or a parent
    constraint and the locator turned 90 about Z afterwards (joint2 stands at 4 -4 3, Translate 4 3 4)."""
    arm, _pb = cw._joint_scene(constrained=False)
    for attr in keyed:
        cmds.setKeyframe("joint2", at=attr, t=1)
    cw._locator((4.0, 0.0, 1.0))
    if kind == "Orient":
        cmds.setAttr("locator1.rotate", 10.0, 20.0, 40.0)
    cw._pose_pick(arm, "locator1", "joint2")
    assert bpy.ops.allset.menu_item(item="Constrain/" + kind) == {'FINISHED'}
    if kind == "Parent":
        cmds.setAttr("locator1.rotateZ", 90.0)
    cw._pose_pick(arm, "joint2")
    return _ten("joint2", arm)


def _rule(**scene):
    return lambda: cw._rule_scene(**scene)


POINT = dict(kind="point", loc_at=(4.0, 3.0, 2.0))
TURN3 = ("rotateX", "rotateY", "rotateZ")
_TX, _TY, _TZ = (("location", i) for i in range(3))
_RX, _RY, _RZ = (("rotation_euler", i) for i in range(3))
_SX = ("scale", 0)
_JX, _JY, _JZ = (('pose.bones["joint2"].location', i) for i in (1, 2, 0))


def _turn(*q):
    return dict(zip(cw._QUAT, q))


_W70 = _turn(0.8123, -0.0289, 0.1909, 0.5503)           # Rotate 10 20 70 whole
_W502040 = _turn(0.8638, 0.3373, 0.2902, 0.2363)        # Rotate 50 20 40 whole
_each = cw._each

# row -> (scene, the attribute read, what it reads afterwards, entry -> {curve: value of the key at frame 10})
BY_THE_RULE = {
    "point at 4 3 2, Translate X keyed": (
        _rule(**POINT), "translate", (4.0, 3.0, 2.0),
        {"Channel Box X +=1": {_TX: 5.0},
         **_each(("Paste 7 8 9", "Duplicate Values 7 8 9", "Match Translation 7 7 7"), {_TX: 7.0})}),
    "point at 4 0 0, Translate X keyed": (
        _rule(kind="point"), "translate", (4.0, 0.0, 0.0),
        _each(("Channel Box X +=1", "xform -r -t 1 0 0", "Status Line Relative X 1", "move -r 1 0 0"), {_TX: 5.0})),
    "parent constraint, Maintain offset, the locator turned 90": (
        lambda: quarter_turn(True), "translate", (4.0, -4.0, 0.0),
        {"move -r 1 0 0": {_TX: 5.0}, "move -a 5 0 0": {_TX: 5.0}, "move -r -os 1 0 0": {_TY: -3.0}}),
    "parent constraint to a locator turned 90": (
        lambda: quarter_turn(False), "translate", (4.0, 0.0, 0.0),
        {"move -r 1 0 0": {_TX: 5.0}, "move -a 5 0 0": {_TX: 5.0}, "move -r -os 1 0 0": {_TY: 1.0}}),
    "orient, Rotate X keyed": (
        _rule(kind="orient", keyed=("rotateX",)), "rotate", (10.0, 20.0, 40.0),
        {"Channel Box Rotate X +=10": {_RX: 0.3491},
         **_each(("rotate -r 0 0 30", "xform -r -ro 0 0 30"), {_RX: 0.1745})}),
    "orient, Rotate X Y Z keyed": (
        _rule(kind="orient", keyed=TURN3), "rotate", (10.0, 20.0, 40.0),
        {**_each(("rotate -r 0 0 30", "xform -r -ro 0 0 30"), {_RX: 0.1745, _RY: 0.3491, _RZ: 1.2217}),
         "Channel Box Rotate X +=10": {_RX: 0.3491},
         "rotate -r 0 30 0": cw._TURNED, "rotate -r -os 0 0 30": {_RX: 0.3255, _RY: 0.2163, _RZ: 1.2265}}),
    # the four quaternion channels are keyed, with the same rotations
    "orient, a Quaternion cube": (
        _rule(kind="orient", keyed=TURN3, mode='QUATERNION'), "rotate", (10.0, 20.0, 40.0),
        {"rotate -r 0 0 30": _W70, "rotate -r 0 30 0": _turn(0.8458, 0.1039, 0.4253, 0.3048),
         "rotate -r -os 0 0 30": _turn(0.8123, 0.0704, 0.1798, 0.5503)}),
}
RULE_ROWS = {
    "point at 4 3 2, the other entries": (
        _rule(**POINT), "translate", (4.0, 3.0, 2.0),
        _each(("Attribute Editor X +=1", "xform -r -ws -t 1 0 0", "move -r -os 1 0 0", "middle drag X",
               "middle drag X Y Z", "field drag X", "Attribute Editor drag X"), {_TX: 5.0})),
    "point at 4 3 2, Translate X Y Z keyed": (
        _rule(keyed=("translateX", "translateY", "translateZ"), **POINT), "translate", (4.0, 3.0, 2.0),
        {"middle drag X Y Z": {_TX: 5.0, _TY: 4.0, _TZ: 3.0},
         **_each(("Paste 7 8 9", "Duplicate Values 7 8 9"), {_TX: 7.0, _TY: 8.0, _TZ: 9.0}),
         "Match Translation 7 7 7": {_TX: 7.0, _TY: 7.0, _TZ: 7.0}}),
    "parent constraint, Maintain offset, the locator turned 90, the other entries": (
        lambda: quarter_turn(True), "translate", (4.0, -4.0, 0.0),
        {**_each(("xform -r -ws -t 1 0 0", "Status Line Relative X 1", "xform -ws -t 5 0 0", "Status Line X 5",
                  "middle drag X"), {_TX: 5.0})}),
    "point under a parent turned 90 about Z": (
        _rule(kind="point", keyed=cw.XY, place="turned parent"), "translate", (0.0, -4.0, 0.0),
        {"Match Translation 7 7 7": {_TX: 7.0, _TY: -7.0}, "Channel Box X +=1": {_TX: 1.0}}),
    "point, the pivot moved": (
        _rule(kind="point", place="moved pivot"), "translate", (3.5, -0.25, 0.0),
        _each(("Channel Box X +=1", "middle drag X", "xform -r -t 1 0 0"), {_TX: 4.5})),
    "point, lengths in centimetres": (
        _rule(kind="point", place='CENTIMETERS'), "translate", (4.0, 0.0, 0.0),
        {"Channel Box X +=1": {_TX: 0.05}, "Paste 7 8 9": {_TX: 0.07}, "Match Translation 7 7 7": {_TX: 0.07}}),
    "point-constrained joint": (
        _rule(kind="joint"), "translate", (4.0, 1.0, 0.0),
        {**_each(("Channel Box X +=1", "Attribute Editor X +=1", "middle drag X", "field drag X", "xform -r -t 1 0 0",
                  "Attribute Editor drag X"), {_JX: 5.0}), "Paste 7 8 9": {_JX: 7.0}}),
    "orient, Rotate X Y Z keyed, the other entries": (
        _rule(kind="orient", keyed=TURN3), "rotate", (10.0, 20.0, 40.0),
        {"middle drag Rotate X": {_RX: 0.3491}, "Status Line Relative Z 30": {_RX: 0.1745, _RY: 0.3491, _RZ: 1.2217},
         **_each(("Paste Rotate 50 60 70", "Duplicate Values Rotate 50 60 70", "Match Rotation 50 60 70"),
                 {_RX: 0.8727, _RY: 1.0472, _RZ: 1.2217})}),
    "orient, a Quaternion cube, the other entries": (
        _rule(kind="orient", keyed=TURN3, mode='QUATERNION'), "rotate", (10.0, 20.0, 40.0),
        {**_each(("Channel Box Rotate X 50", "Attribute Editor Rotate X 50", "Status Line Rotate X 50",
                  "setAttr .rx 50"), _W502040),
         "setAttr .rotate 50 20 30": _turn(0.8811, 0.3613, 0.2597, 0.1601),
         **_each(("Channel Box Rotate X +=10", "middle drag Rotate X"), _turn(0.9217, 0.1022, 0.2192, 0.3034)),
         **_each(("xform -r -ro 0 0 30", "Status Line Relative Z 30"), _W70),
         **_each(("Paste Rotate 50 60 70", "Duplicate Values Rotate 50 60 70", "Match Rotation 50 60 70"),
                 _turn(0.7641, 0.0399, 0.5811, 0.2771))}),
    "scale, Scale X keyed": (
        _rule(kind="scale", keyed=("scaleX",)), "scale", (2.0, 3.0, 4.0),
        {**_each(("scale -r 2 2 2", "xform -r -s 2 2 2", "Status Line Relative Scale X 2"), {_SX: 4.0}),
         "Channel Box Scale X +=1": {_SX: 3.0}}),
}
KIT_RULE = {
    "point at 4 3 2, the other entries": "as Channel Box += and move -r",
    "point at 4 3 2, Translate X Y Z keyed": "as with Translate X alone",
    "parent constraint, Maintain offset, the locator turned 90, the other entries": "as move -r and -a",
    "point under a parent turned 90 about Z": "as without a parent",
    "point, the pivot moved": "as with the pivot at the origin",
    "point, lengths in centimetres": "as in metres",
    "point-constrained joint": "as on the cube",
    "orient, Rotate X Y Z keyed, the other entries": "as rotate -r",
    "orient, a Quaternion cube, the other entries":
        "the Rotate values nobody gave are the ones it shows, as from rotate -r",
    "scale, Scale X keyed": "as on Translate X",
}
# Known limits, held as the kit has them.
OPEN = {
    "the value shown after it was typed":
        "the channel shows the constraint's value at once after a value is typed (an edit after it does go on from "
        "the value given). After going to the next frame and back, the value shown again, given in the Channel Box "
        "or the Status Line, goes into the key at the current frame.",
    "keyed after the parent constraint":
        "a cube held by a parent constraint, then a key on Translate X. The constraint adds the cube's own value to "
        "the target's place: += 1 counts from the own value, and the cube stands at the value keyed plus the "
        "target's place. A drag over its Channel Box field does nothing. Rotate the same, with keys and without: "
        "held to a locator turned 90 about Z, Rotate Z 30 typed, rotate -a, xform -ro and setAttr turn the cube to "
        "120 in the world, and Match Rotation to a node at 50 60 70 to 50 60 160.",
    "rotate -r under a turned parent constraint":
        "a parent constraint to a locator turned 90 about Z: rotate -r 0 30 0 turns the cube to 0 30 90 in the world, "
        "xform -r -ws -ro 0 30 0 to 30 0 90, the turn about the world's Y.",
    "an object under a joint":
        "an object parented to a joint, turned by an orient constraint: move -r and -a run along the axes the "
        "constraint gives it, not the world's, as they do without a parent.",
    "values given without keys":
        "a value typed, += 1, Match Translation, Duplicate Values and Paste write the own value of a constrained "
        "node that has no keys and count from it: under a point constraint the constraint's value stays shown and "
        "+= 1 changes the hidden own value (once the constraint is deleted the node stays where the constraint held "
        "it). A parent constraint made on channels without keys shows the own values on top of the target's place.",
    "values given while another channel has keys":
        "where another channel of the node, or the target, has keys, a value given to a constrained channel without "
        "keys stays on the node, as without any key.",
    "a drag over a Channel Box field without keys":
        "a drag over the value field of a constrained channel that Auto Key does not key does nothing; a middle drag "
        "in the view and an Attribute Editor drag change the node's own value.",
    "the target moved away and back":
        "5 typed, the locator moved to 7 and back to 4, += 1: counts from the 5 again (6).",
    "move, Undo, move":
        "a value typed, move -r, Undo and the same move -r again, and the same with += 1 in the Channel Box: the "
        "second one counts from the constraint's value.",
    "a tool in the view":
        "the Move, Rotate and Scale tools change the node's own value under the constraint, also without keys, and "
        "Auto Key keys that.",
}


def _new_keys(holder, before):
    return {c: [v for t, v in keys if t == 10.0] for c, keys in cw._keys(holder).items() if keys != before.get(c)}


def _settle():
    """What runs after an entry in the UI: the update, then Auto Key's own look at the changed nodes."""
    bpy.context.view_layer.update()
    auto_key._flush()


def _rows(table):
    bad = []
    for row, (scene, attr, reads, wants) in table.items():
        for entry, want in wants.items():
            name, holder = scene()
            before = cw._keys(holder)
            ENTRIES[entry](name)
            _settle()
            got, shown = _new_keys(holder, before), cmds.getAttr(f"{name}.{attr}")[0]
            same = set(got) == set(want) and all(len(got[c]) == 1 and abs(got[c][0] - want[c]) < 2e-4 for c in want)
            if not same or any(abs(g - w) > 1e-3 for g, w in zip(shown, reads)):
                bad.append((row, entry, got, tuple(round(v, 4) for v in shown)))
    bpy.context.scene.allset_auto_key = False
    assert not bad, "\n".join(map(str, bad))


def test_keys_by_the_rule():
    _rows(BY_THE_RULE)


def test_keys_of_the_other_rows():
    assert set(RULE_ROWS) == set(KIT_RULE) and all(KIT_RULE.values())
    assert not set(RULE_ROWS) & set(BY_THE_RULE)
    _rows(RULE_ROWS)


# --- no keys, or Auto Key off ----------------------------------------------------------------------------------------

def held_without_keys():
    """pCube1 at the origin under a parent constraint with Maintain offset to locator1 at 4 3 2, no keys; frame 10,
    Auto Key on."""
    cw._clean()
    cw._locator((4.0, 3.0, 2.0))
    cube = cw._cube("pCube1", (0.0, 0.0, 0.0))
    bpy.context.view_layer.update()
    cmds.parentConstraint("locator1", "pCube1", mo=True)
    cw._pick(cube)
    return _ten("pCube1", cube)


# The edits one after the other -> the cube's own Translate afterwards. Under the parent constraint it is the one shown,
# under the point constraint 4 3 2 shows (OPEN, "values given without keys").
WITHOUT_KEYS_BY_THE_RULE = {
    ("5",): (5.0, 0.0, 0.0), ("+=1",): (1.0, 0.0, 0.0), ("5", "+=1"): (6.0, 0.0, 0.0),
    ("Match Translation 7 7 7",): (7.0, 7.0, 7.0), ("Paste 7 8 9",): (7.0, 8.0, 9.0),
    ("Duplicate Values 7 8 9",): (7.0, 8.0, 9.0),
}
MORE_WITHOUT_KEYS = {
    ("Attribute Editor X +=1",): (1.0, 0.0, 0.0), ("middle drag X",): (1.0, 0.0, 0.0),
    ("middle drag X Y Z",): (1.0, 1.0, 1.0), ("Attribute Editor drag X",): (1.0, 0.0, 0.0),
    ("Status Line Relative X 1",): (1.0, 0.0, 0.0), ("xform -r -t 1 0 0",): (1.0, 0.0, 0.0),
    ("move -r 1 0 0",): (1.0, 0.0, 0.0), ("move -r -os 1 0 0",): (1.0, 0.0, 0.0),
    ("5", "move -r 1 0 0"): (6.0, 0.0, 0.0), ("middle drag X", "middle drag X"): (2.0, 0.0, 0.0),
    ("5", "frame 11 and back", "+=1"): (6.0, 0.0, 0.0), ("field drag X",): (0.0, 0.0, 0.0),
}


def test_a_value_without_keys_stays_on_the_node():
    """No keys: every entry changes the node's own value, adds no key, and the value stays when the frame changes."""
    bad = []
    for acts, want in {**WITHOUT_KEYS_BY_THE_RULE, **MORE_WITHOUT_KEYS}.items():
        for scene in (held_without_keys, _rule(keyed=(), **POINT)):
            name, cube = scene()
            for act in acts:
                ACTS[act](name)
                _settle()
            shows = want if scene is held_without_keys else (4.0, 3.0, 2.0)
            for when in ("after", "frame 11 and back"):
                got = tuple(cube.location) + tuple(cmds.getAttr("pCube1.translate")[0])
                if cw._keys(cube) or any(abs(g - w) > 1e-4 for g, w in zip(got, want + shows)):
                    bad.append((acts, when, cw._keys(cube), got))
                _away(name)
    bpy.context.scene.allset_auto_key = False
    assert not bad, "\n".join(map(str, bad))


def test_a_value_without_keys_stays_when_the_constraint_is_deleted():
    """5 typed, then the parent constraint deleted: Translate 5 0 0. Under a point constraint the cube keeps the 4 3 2
    it shows (``OPEN``, "values given without keys")."""
    for scene, want in ((held_without_keys, (5.0, 0.0, 0.0)), (_rule(keyed=(), **POINT), (4.0, 3.0, 2.0))):
        name, cube = scene()
        ACTS["5"](name)
        _settle()
        cmds.delete(cw.constraint_nodes.nodes(cube)[0].name)
        bpy.context.view_layer.update()
        assert not cube.constraints
        assert all(abs(g - w) < 1e-4 for g, w in zip(cube.location, want)), (want, tuple(cube.location))
    bpy.context.scene.allset_auto_key = False


def test_a_value_with_auto_key_off_stays_until_the_frame_changes():
    """Translate X has a key from before its point constraint and Auto Key is off: no key is added, the channel shows
    its constraint's 4, and once the frame changes the own value is the curve's 0 again."""
    for entry in ("Channel Box X +=1", "Attribute Editor X +=1", "middle drag X", "Attribute Editor drag X",
                  "Match Translation 7 7 7", "move -r -os 1 0 0"):
        name, cube = cw._rule_scene(**POINT)
        bpy.context.scene.allset_auto_key = False
        before = cw._keys(cube)
        ENTRIES[entry](name)
        _settle()
        own = [cube.location.x]
        _away(name)
        own.append(cube.location.x)
        assert cw._keys(cube) == before, (entry, cw._keys(cube))
        assert own == [7.0 if entry.startswith("Match") else 1.0, 0.0], (entry, own)
        assert all(abs(g - w) < 1e-3 for g, w in zip(cmds.getAttr("pCube1.translate")[0], (4.0, 3.0, 2.0))), entry


def test_a_cancelled_drag_gives_no_value():
    """Esc in the drag that keys 5 when it is let go."""
    for drag, args in ((middle_drag, ("tx",)), (field_drag, ("tx",)), (ae_drag, "tx")):
        for end, x in (('ESC', 0.0), ('RELEASE', 5.0)):
            name, cube = cw._rule_scene(**POINT)
            drag(args, 100, end)(name)
            _settle()
            want = {_TX: [(1.0, 0.0)] + ([(10.0, 5.0)] if x else [])}
            assert cw._keys(cube) == want and tuple(cube.location) == (x, 0.0, 0.0), (end, cw._keys(cube))
    bpy.context.scene.allset_auto_key = False


def test_the_header_reads_the_dragged_value():
    name, _cube = cw._rule_scene(**POINT)
    assert ENTRIES["middle drag X"](name) == ["Translate X: 4.500", "Translate X: 5.000"]
    bpy.context.scene.allset_auto_key = False


def test_the_value_shown_gets_no_key():
    """Pasted, duplicated or matched to where the node stands: what the channel shows already is not keyed, as from
    the Channel Box."""
    for entry in (paste(T, (4, 3, 2)), duplicate(T, (4, 3, 2)), match('TRANSLATE', T, (4, 3, 2))):
        name, cube = cw._rule_scene(keyed=("translateX", "translateY", "translateZ"), **POINT)
        before = cw._keys(cube)
        entry(name)
        _settle()
        assert cw._keys(cube) == before, cw._keys(cube)
    bpy.context.scene.allset_auto_key = False


def test_a_locked_channel_gets_no_key():
    """Translate X is locked, Y is not: the entries that give both leave X alone."""
    for entry in ("Paste 7 8 9", "Duplicate Values 7 8 9", "middle drag X Y Z"):
        name, cube = cw._rule_scene(keyed=cw.XY, **POINT)
        cmds.setAttr("pCube1.tx", lock=True)
        before = cw._keys(cube)
        ENTRIES[entry](name)
        _settle()
        assert _new_keys(cube, before) == {_TY: [4.0 if entry.startswith("middle") else 8.0]}, (entry, cw._keys(cube))
    bpy.context.scene.allset_auto_key = False


def test_a_free_and_a_constrained_node_dragged_together():
    """pCube2 (free, Translate X 1, keyed) and the point-constrained pCube1: a middle drag of 1 keys 2 and 5."""
    _name, cube = cw._rule_scene(**POINT)
    bpy.context.scene.allset_auto_key = False
    bpy.context.scene.frame_set(1)
    free = cw._cube("pCube2", (1.0, 0.0, 0.0))
    cmds.setKeyframe("pCube2", at="translateX", t=1)
    bpy.context.scene.frame_set(10)
    dag.set_picked(bpy.context, [free, cube])
    bpy.context.view_layer.objects.active = cube
    bpy.context.view_layer.update()
    bpy.context.scene.allset_auto_key = True
    ENTRIES["middle drag X"]("pCube1")
    _settle()
    assert cw._keys(cube)[_TX] == [(1.0, 0.0), (10.0, 5.0)], cw._keys(cube)
    assert cw._keys(free)[_TX] == [(1.0, 1.0), (10.0, 2.0)], cw._keys(free)
    bpy.context.scene.allset_auto_key = False


def test_the_shown_value_of_a_constrained_lead_is_the_one_copied():
    """Duplicate Values and Copy Selected Attribute Values take the value the lead's channel shows (4 3 2), not the
    own one under its constraint (0 0 0)."""
    for copy in ("duplicate", "paste"):
        _name, cube = cw._rule_scene(keyed=(), **POINT)
        other = cw._cube("pCube2", (1.0, 1.0, 1.0))
        cb.set_selected_channels(list(T))
        if copy == "paste":
            assert bpy.ops.allset.cb_copy_attr_values('EXEC_DEFAULT') == {'FINISHED'}
        dag.set_picked(bpy.context, [other] if copy == "paste" else [other, cube])
        bpy.context.view_layer.objects.active = other if copy == "paste" else cube
        bpy.context.view_layer.update()
        if copy == "paste":
            assert bpy.ops.allset.cb_paste_attr_values('EXEC_DEFAULT', True) == {'FINISHED'}
        else:
            assert bpy.ops.allset.cb_duplicate_values('EXEC_DEFAULT', True) == {'FINISHED'}
        cb.set_selected_channels([])
        assert all(abs(g - w) < 1e-5 for g, w in zip(other.location, (4.0, 3.0, 2.0))), (copy, tuple(other.location))
    bpy.context.scene.allset_auto_key = False


# --- the turn a constraint gives is not above the node ---------------------------------------------------------------

def test_a_world_move_of_an_orient_constrained_node_changes_its_translate_x():
    """An orient constraint to a locator turned 90 about Z leaves Translate free: 1 along world X is Translate X 1, and
    the Status Line's X 5 is Translate X 5."""
    for entry, want in (("move -r 1 0 0", 1.0), ("Status Line Relative X 1", 1.0), ("Status Line X 5", 5.0),
                        ("move -a 5 0 0", 5.0), ("xform -ws -t 5 0 0", 5.0)):
        name, cube = quarter_turn(False, keyed=(), kind="orient")
        ENTRIES[entry](name)
        assert all(abs(g - w) < 1e-5 for g, w in zip(cube.location, (want, 0.0, 0.0))), (entry, tuple(cube.location))
    bpy.context.scene.allset_auto_key = False


def turned_cube(keyed, constrained=True):
    """pCube1 at 1 2 3 with the keys at frame 1, turned 90 about Z by an orient constraint to locator1 (or by itself);
    frame 10, Auto Key on."""
    cw._clean()
    cw._locator()
    cmds.setAttr("locator1.rotateZ", 90.0)
    cube = cw._cube("pCube1", (1.0, 2.0, 3.0))
    if not constrained:
        cube.rotation_euler[2] = math.pi / 2
    for attr in keyed:
        cmds.setKeyframe("pCube1", at=attr, t=1)
    cw._pick(cube)
    if constrained:
        cmds.orientConstraint("locator1", "pCube1")
        cw._pick(cube)
    _ten("pCube1", cube)
    return "pCube1", cube


# entry -> Translate afterwards, the channels keyed with X Y Z keyed (with X alone: X of these)
FREE_TRANSLATE_BY_THE_RULE = {
    "move -a 5 0 0": ((5.0, 0.0, 0.0), "xyz"), "move -r 1 0 0": ((2.0, 2.0, 3.0), "x"),
    "move -r -ws 1 0 0": ((2.0, 2.0, 3.0), "x"), "move -r -os 1 0 0": ((1.0, 3.0, 3.0), "y"),
    "5": ((5.0, 2.0, 3.0), "x"), "+=1": ((2.0, 2.0, 3.0), "x"),
}


def test_the_free_translate_of_an_orient_constrained_node():
    """The same as on a node turned as much without a constraint, and it stays when the frame changes."""
    bad = []
    for entry, (want, moved) in FREE_TRANSLATE_BY_THE_RULE.items():
        for keyed in (_XYZ, ("translateX",), ()):
            for constrained in (True, False):
                name, cube = turned_cube(keyed, constrained)
                before = cw._keys(cube)
                ACTS[entry](name)
                _settle()
                got = {c: round(v[0], 4) for c, v in _new_keys(cube, before).items()}
                keys = {("location", i): want[i] for i in range(3) if "xyz"[i] in moved and _XYZ[i] in keyed}
                at = [tuple(cube.location)]
                _away(name)
                at.append(tuple(cube.location))
                # without its key, a moved keyed channel would go back to its curve; one with no curve stays
                if got != keys or any(abs(g - w) > 1e-4 for one in at for g, w in zip(one, want)):
                    bad.append((entry, keyed, constrained, got, at))
    bpy.context.scene.allset_auto_key = False
    assert not bad, "\n".join(map(str, bad))


def test_a_parent_constrained_joint_moves_along_the_world_axis():
    """joint2, Translate 4 3 4, turned 90 about the scene's Z by its constraint: 1 along world X keys Translate X 5
    alone."""
    for entry in ("move -r 1 0 0", "Status Line Relative X 1"):
        name, arm = turned_joint("Parent", cw.XY)
        assert all(abs(g - w) < 1e-3 for g, w in zip(cmds.getAttr("joint2.translate")[0], (4.0, 3.0, 4.0)))
        before = cw._keys(arm)
        ENTRIES[entry](name)
        _settle()
        got = _new_keys(arm, before)
        assert set(got) == {_JX} and abs(got[_JX][0] - 5.0) < 1e-4, (entry, cw._keys(arm))
    bpy.context.scene.allset_auto_key = False


def test_a_relative_turn_of_an_orient_constrained_joint_starts_from_the_shown_rotate():
    """rotate -r 0 0 30 and the Status Line's Relative Z 30 key 30 more than the Rotate Z joint2 shows."""
    for entry in ("rotate -r 0 0 30", "Status Line Relative Z 30", "xform -r -ro 0 0 30"):
        name, _arm = turned_joint("Orient", TURN3)
        shown = cmds.getAttr("joint2.rotate")[0]
        assert max(map(abs, shown)) > 5.0, shown
        ENTRIES[entry](name)
        _settle()
        got = [cmds.keyframe("joint2", q=True, at=a, t=(10, 10), vc=True) for a in TURN3]
        assert got[2] and abs(got[2][0] - shown[2] - 30.0) < 1e-3, (entry, shown, got)
    turned_joint("Orient", TURN3)
    cmds.xform("joint2", ws=True, ro=(50, 20, 30))          # its parent is at rest: the same three values
    _settle()
    got = [cmds.keyframe("joint2", q=True, at=a, t=(10, 10), vc=True) for a in TURN3]
    assert all(len(g) == 1 and abs(g[0] - w) < 1e-3 for g, w in zip(got, (50.0, 20.0, 30.0))), got
    bpy.context.scene.allset_auto_key = False


# --- a node keyed after its constraint, a constraint that adds the node's own value --------------------------------

def keyed_after(turn=0.0, keyed=("translateX",), at=2.0):
    """pCube1 at the origin, held at 2 0 0 (``at``) by a parent constraint to locator1 (turned ``turn`` about Z), and
    then the keys at frame 1; frame 10, Auto Key on."""
    cw._clean()
    cw._locator((at, 0.0, 0.0))
    cmds.setAttr("locator1.rotateZ", turn)
    cube = cw._cube("pCube1", (0.0, 0.0, 0.0))
    cw._pick(cube)
    cmds.parentConstraint("locator1", "pCube1")
    for attr in keyed:
        cmds.setKeyframe("pCube1", at=attr, t=1)
    cw._pick(cube)
    _ten("pCube1", cube)
    cw._world_is(cube, (at, 0.0, 0.0), "before")
    return cube


def under_a_joint():
    """pCube1 at the origin, parented to joint1 at the origin, turned by an orient constraint to locator1 (turned 90
    about Z)."""
    hs.reset()
    cmds.select(clear=True)
    cmds.joint(p=(0, 0, 0))
    cmds.joint(p=(0, 5, 0))
    bpy.ops.object.mode_set(mode='OBJECT')
    cube = hs.cube("pCube1", (0.0, 0.0, 0.0), (0.0, 0.0, 0.0))
    cmds.parent("pCube1", "joint1")
    assert cube.parent_type == 'BONE'
    cw._locator()
    cmds.setAttr("locator1.rotateZ", 90.0)
    cmds.orientConstraint("locator1", "pCube1")
    cw._pick(cube)
    assert max(map(abs, cube.matrix_world.translation)) < 1e-4, tuple(cube.matrix_world.translation)
    return cube


# the locator's turn about Z, the keyed channels -> entry -> where the cube stands afterwards (OPEN,
# "keyed after the parent constraint").
AFTER_THE_CONSTRAINT = (
    (0.0, ("translateX",), {
        **_each(("Channel Box X +=1", "Attribute Editor X +=1", "middle drag X", "move -r 1 0 0",
                 "Attribute Editor drag X", "move -r -os 1 0 0", "xform -r -t 1 0 0", "Status Line Relative X 1"),
                (3.0, 0.0, 0.0)),
        "field drag X": (2.0, 0.0, 0.0),
        **_each(("move -a 5 0 0", "xform -ws -t 5 0 0", "Status Line X 5"), (5.0, 0.0, 0.0))}),
    (90.0, ("translateX", "translateY", "translateZ"), {
        **_each(("move -r 1 0 0", "Status Line Relative X 1", "xform -r -ws -t 1 0 0"), (3.0, 0.0, 0.0)),
        **_each(("move -a 5 0 0", "xform -ws -t 5 0 0", "Status Line X 5"), (5.0, 0.0, 0.0))}),
    # only a channel that is not moved has a key (OPEN, "values given while another channel has keys")
    (0.0, ("rotateX",), {
        **_each(("Channel Box X +=1", "Attribute Editor X +=1", "middle drag X", "move -r 1 0 0",
                 "Attribute Editor drag X", "xform -r -t 1 0 0", "Status Line Relative X 1"), (3.0, 0.0, 0.0)),
        **_each(("move -a 5 0 0", "Status Line X 5"), (5.0, 0.0, 0.0))}),
)


def test_a_node_keyed_after_its_parent_constraint_moves_by_what_is_given():
    bad = []
    for turn, keyed, wants in AFTER_THE_CONSTRAINT:
        for entry, want in wants.items():
            cube = keyed_after(turn, keyed)
            ENTRIES[entry]("pCube1")
            _settle()
            for when in ("after", "frame 11 and back"):
                got = tuple(cube.matrix_world.translation)
                if any(abs(g - w) > 1e-4 for g, w in zip(got, want)):
                    bad.append((turn, entry, when, got))
                bpy.context.scene.frame_set(11)
                bpy.context.scene.frame_set(10)
                bpy.context.view_layer.update()
    bpy.context.scene.allset_auto_key = False
    assert not bad, "\n".join(map(str, bad))


def test_a_result_equal_to_the_value_shown_is_still_given():
    """The cube's own value and the one it shows are two numbers there. Held at 1 0 0, 1 more: the own value becomes 1,
    the number the channel shows. Held with Maintain offset and the locator turned 90 about Z afterwards it shows
    2 -2 0: move -a 5 0 0 gives the own values 2 3 0."""
    for entry in ("Channel Box X +=1", "Attribute Editor X +=1", "move -r 1 0 0", "Status Line Relative X 1",
                  "middle drag X"):
        cube = keyed_after(at=1.0)
        ENTRIES[entry]("pCube1")
        _settle()
        cw._world_is(cube, (2.0, 0.0, 0.0), entry)
        assert cw._keys(cube)[_TX] == [(1.0, 0.0), (10.0, 1.0)], (entry, cw._keys(cube))
    for entry in ("move -a 5 0 0", "xform -ws -t 5 0 0"):
        cw._clean()
        cw._locator((2.0, 0.0, 0.0))
        cube = cw._cube("pCube1", (0.0, 0.0, 0.0))
        bpy.context.view_layer.update()
        cmds.parentConstraint("locator1", "pCube1", mo=True)
        cmds.setAttr("locator1.rotateZ", 90.0)
        for attr in _XYZ:
            cmds.setKeyframe("pCube1", at=attr, t=1)
        cw._pick(cube)
        _ten("pCube1", cube)
        cw._world_is(cube, (2.0, -2.0, 0.0), "before")
        ENTRIES[entry]("pCube1")
        _settle()
        cw._world_is(cube, (5.0, 0.0, 0.0), entry)
    bpy.context.scene.allset_auto_key = False


# Under a parent constraint made without keys to a locator turned 90 about Z, with keys made afterwards and without:
# the command's flags -> the cube's world rotation.
WORLD_TURNS_BY_THE_RULE = {
    "xform -ws -ro 0 0 30": (dict(ws=True, ro=(0, 0, 30)), (0.0, 0.0, 30.0)),
    "xform -r -ws -ro 0 30 0": (dict(r=True, ws=True, ro=(0, 30, 0)), (30.0, 0.0, 90.0)),
}


def _world_turn_is(cube, want, what):
    bpy.context.view_layer.update()
    got = [math.degrees(v) for v in cube.matrix_world.to_euler()]
    x, y, z = got       # the same rotation has two sets of numbers
    assert any(all(abs((g - w + 180.0) % 360.0 - 180.0) < 1e-3 for g, w in zip(numbers, want))
               for numbers in (got, (x + 180.0, 180.0 - y, z + 180.0))), (what, got)


def test_a_world_rotation_of_a_node_on_a_turned_target():
    """``xform -ws -ro`` gives the world rotation, with -r it turns about the world axes."""
    for entry, (flags, want) in WORLD_TURNS_BY_THE_RULE.items():
        for keyed in ((), TURN3):
            cube = keyed_after(90.0, keyed)
            cmds.xform("pCube1", **flags)
            _settle()
            _world_turn_is(cube, want, (entry, keyed))
    bpy.context.scene.allset_auto_key = False


def test_a_world_move_of_a_scale_constrained_node_is_not_scaled():
    """A scale constraint to a locator scaled 2 3 4, no keys: ``move -r 1 0 0`` moves the cube 1 along world X."""
    for entry in ("move -r 1 0 0", "xform -r -ws -t 1 0 0", "Status Line Relative X 1"):
        name, cube = cw._rule_scene(kind="scale", keyed=())
        x, y, z = cube.matrix_world.translation
        ENTRIES[entry](name)
        _settle()
        cw._world_is(cube, (x + 1.0, y, z), entry)
    bpy.context.scene.allset_auto_key = False


def test_an_offset_node_keyed_after_its_constraint_moves_by_what_is_given():
    """``hard_scenes.constraint`` (pCube2 at 4 5 6, Maintain offset), keyed afterwards."""
    for entry, want in (("Channel Box X +=1", (5.0, 5.0, 6.0)), ("middle drag X", (5.0, 5.0, 6.0)),
                        ("move -r 1 0 0", (5.0, 5.0, 6.0)), ("move -a 5 0 0", (5.0, 0.0, 0.0))):
        hs.build(hs.constraint)
        for attr in ("translateX", "translateY", "translateZ"):
            cmds.setKeyframe("pCube2", at=attr, t=1)
        cube = bpy.data.objects["pCube2"]
        cw._pick(cube)
        _ten("pCube2", cube)
        ENTRIES[entry]("pCube2")
        _settle()
        got = tuple(cube.matrix_world.translation)
        assert all(abs(g - w) < 1e-3 for g, w in zip(got, want)), (entry, got)
    bpy.context.scene.allset_auto_key = False


def test_a_blender_constraint_that_adds_the_own_value_keeps_its_axes():
    """Copy Transforms, Mix Before Original (Full), to a locator at 4 0 0 turned 90 about Z: 1 along world X."""
    cw._clean()
    cw._locator()
    cmds.setAttr("locator1.rotateZ", 90.0)
    cube = cw._cube("pCube1", (0.0, 0.0, 0.0))
    con = cube.constraints.new('COPY_TRANSFORMS')
    con.target, con.mix_mode = bpy.data.objects["locator1"], 'BEFORE_FULL'
    cw._pick(cube)
    cmds.move(1, 0, 0, "pCube1", r=True)
    cw._world_is(cube, (5.0, 0.0, 0.0), "move -r")


# --- a locked Rotate channel of a Quaternion node -------------------------------------------------------------------

def test_a_locked_rotate_of_a_constrained_quaternion_keeps_its_value():
    """Rotate Y is locked at 0 under the constraint that shows 10 20 40."""
    for entry in ("Channel Box Rotate X 50", "Attribute Editor Rotate X 50", "Status Line Rotate X 50",
                  "setAttr .rx 50", "Channel Box Rotate X +=10", "middle drag Rotate X", "rotate -r 0 0 30",
                  "Status Line Relative Z 30", "Paste Rotate 50 60 70", "Duplicate Values Rotate 50 60 70",
                  "Match Rotation 50 60 70"):
        name, cube = cw._rule_scene(kind="orient", keyed=TURN3, mode='QUATERNION')
        cmds.setAttr("pCube1.ry", lock=True)
        ENTRIES[entry](name)
        _settle()
        got = [math.degrees(cb.get_value(cube, k)) for k in R]
        assert abs(got[1]) < 1e-3 and max(map(abs, got)) > 5.0, (entry, got)
    bpy.context.scene.allset_auto_key = False


# --- edits in a row --------------------------------------------------------------------------------------------------

def _away(_name):
    bpy.context.scene.frame_set(11)
    bpy.context.scene.frame_set(10)


def _undo(_name):
    bpy.ops.ed.undo()
    auto_key._reload_seen()             # its timer in the UI


def _redo(_name):
    bpy.ops.ed.redo()
    auto_key._reload_seen()


def _target_to(x):
    return lambda _name: cmds.setAttr("locator1.translateX", x)


ACTS = {**ENTRIES, "5": cw.GIVEN["Channel Box 5"], "Status Line 5": cw.GIVEN["Status Line 5"],
        "setAttr 5": cw.GIVEN["setAttr 5"], "+=1": typed(("tx",), "+=1"), "Y += 1": typed(("ty",), "+=1"),
        "rx +=10": typed(("rx",), "+=10"), "sx +=1": typed(("sx",), "+=1"),
        "move -r -ws 1 0 0": lambda n: cmds.move(1, 0, 0, n, r=True, ws=True),
        "frame 11 and back": _away, "Z": _undo, "Shift+Z": _redo, "target to 7": _target_to(7.0),
        "target to 4": _target_to(4.0)}
_MOVE = "move -r 1 0 0"
# scene -> [(edits one after the other, {curve: the value of the key at frame 10 after the last one})]
_IN_A_ROW = [
    (("+=1",), {_TX: 5.0}), (("5", "+=1"), {_TX: 6.0}), (("5", "+=1", "+=1"), {_TX: 7.0}),
    (("+=1", "+=1"), {_TX: 6.0}), (("5", "frame 11 and back", "+=1"), {_TX: 5.0}),
    (("+=1", "frame 11 and back", "+=1"), {_TX: 5.0}), (("5", "Z", "+=1"), {_TX: 5.0}),
    (("5", "+=1", "Z", "+=1"), {_TX: 5.0}), (("+=1", "Z", "+=1"), {_TX: 5.0}), (("5", _MOVE), {_TX: 6.0}),
    (("5", _MOVE, _MOVE), {_TX: 7.0}), ((_MOVE, _MOVE), {_TX: 6.0}), (("5", "frame 11 and back", _MOVE), {_TX: 5.0}),
    (("5", "Z", _MOVE), {_TX: 5.0}), ((_MOVE, "Z", _MOVE), {_TX: 5.0}),
]
_XYZ = ("translateX", "translateY", "translateZ")
ORDERS_BY_THE_RULE = {
    "point": (_rule(kind="point"), _IN_A_ROW + [
        (("Status Line 5", _MOVE), {_TX: 6.0}), (("setAttr 5", _MOVE), {_TX: 6.0})]),
    "point, Translate X Y Z keyed": (_rule(kind="point", keyed=_XYZ), _IN_A_ROW),
    "point, weight 0.5": (_rule(kind="point", weight=0.5), [(("5", "+=1"), {_TX: 6.0}), (("5", _MOVE), {_TX: 6.0})]),
    # the group's turn: 1 along world X is Translate Y -1; the Y key takes X back to the 3 its constraint shows
    "point under a parent turned 90 about Z": (
        _rule(kind="point", keyed=_XYZ, loc_at=(4.0, 3.0, 2.0), place="turned parent"),
        [((_MOVE,), {_TY: -5.0}), (("5",), {_TX: 5.0}), (("+=1",), {_TX: 4.0}), (("5", "+=1"), {_TX: 6.0}),
         (("5", _MOVE), {_TX: 5.0, _TY: -5.0}), (("5", "frame 11 and back", _MOVE), {_TX: 5.0, _TY: -5.0})]),
    "point under a parent turned 90 about Z, Translate X keyed": (
        _rule(kind="point", loc_at=(4.0, 3.0, 2.0), place="turned parent"),
        [((_MOVE,), {}), (("5",), {_TX: 5.0}), (("+=1",), {_TX: 4.0}), (("5", "+=1"), {_TX: 6.0}),
         (("5", _MOVE), {_TX: 5.0}), (("5", "frame 11 and back", _MOVE), {_TX: 5.0}), (("move -a 5 0 0",), {})]),
    "Match under a parent constraint": (
        lambda: match_scene(("translateX",)), [(("Match Translation 7 7 7",), {_TX: 7.0})]),
    "Match under a parent constraint, Translate X Y Z keyed": (
        lambda: match_scene(_XYZ), [(("Match Translation 7 7 7",), {_TX: 7.0, _TY: 7.0, _TZ: 7.0})]),
    "no constraint": (_rule(), [
        (("5", "+=1", "+=1"), {_TX: 7.0}), (("5", "frame 11 and back", "+=1"), {_TX: 6.0}),
        (("5", "+=1", "Z", "+=1"), {_TX: 6.0}), (("5", _MOVE, "Z", _MOVE), {_TX: 6.0})]),
}
MORE_ORDERS = {
    "point": (_rule(kind="point"), [
        ((first, again), {_TX: 6.0}) for first in ("5", "+=1", _MOVE, "move -a 5 0 0", "middle drag X", "field drag X")
        for again in ("+=1", "Attribute Editor X +=1", "Status Line Relative X 1", "xform -r -t 1 0 0", "middle drag X",
                      "field drag X", "Attribute Editor drag X")] + [
        (("5", "+=1", "move -a 5 0 0"), {_TX: 5.0}),
        (("Paste 7 8 9", "+=1"), {_TX: 8.0}), (("Match Translation 7 7 7",), {_TX: 7.0}),
        (("5", "Z", "Shift+Z", "+=1"), {_TX: 5.0}),         # a redo is an evaluation too
        (("5", "target to 7", "+=1"), {_TX: 8.0})]),        # so is a moved target
    "point under a parent turned 90 about Z": (
        _rule(kind="point", keyed=_XYZ, loc_at=(4.0, 3.0, 2.0), place="turned parent"),
        [(("5", _MOVE, "+=1"), {_TX: 4.0, _TY: -5.0})]),
    "point, centimetres": (_rule(kind="point", place='CENTIMETERS'), [(("5", "+=1"), {_TX: 0.06})]),
    "point-constrained joint": (_rule(kind="joint"), [
        (("5", again), {_JX: 6.0}) for again in ("+=1", _MOVE, "middle drag X")]),
    "orient": (_rule(kind="orient", keyed=TURN3), [
        (("Channel Box Rotate X 50", "rx +=10"), {_RX: 1.0472}), (("rx +=10", "rx +=10"), {_RX: 0.5236}),
        (("rotate -r 0 0 30", "rotate -r 0 0 30"), {_RX: 0.1745, _RY: 0.3491, _RZ: 1.7453}),
        (("Status Line Relative Z 30", "Status Line Relative Z 30"), {_RX: 0.1745, _RY: 0.3491, _RZ: 1.7453})]),
    # Rotate 10 20 100 and 30 20 40 whole
    "orient, a Quaternion cube": (_rule(kind="orient", keyed=TURN3, mode='QUATERNION'), [
        (("rotate -r 0 0 30", "rotate -r 0 0 30"), _turn(0.6422, -0.0773, 0.1769, 0.7418)),
        (("rx +=10", "rx +=10"), _turn(0.9093, 0.1821, 0.2448, 0.2831))]),
    "scale": (_rule(kind="scale", keyed=("scaleX",)), [
        (("scale -r 2 2 2", "scale -r 2 2 2"), {_SX: 8.0}), (("sx +=1", "sx +=1"), {_SX: 4.0})]),
}


def match_scene(keyed):
    """pCube1 with the keys at frame 1, then held at 4 3 2 by a parent constraint; frame 10."""
    cw._clean()
    cw._locator((4.0, 3.0, 2.0))
    cube = cw._cube("pCube1", (0.0, 0.0, 0.0))
    for attr in keyed:
        cmds.setKeyframe("pCube1", at=attr, t=1)
    cw._pick(cube)
    cmds.parentConstraint("locator1", "pCube1")
    cw._pick(cube)
    _ten("pCube1", cube)
    return "pCube1", cube


def _orders(table):
    bad = []
    for row, (scene, lines) in table.items():
        for acts, want in lines:
            name, _holder = scene()
            bpy.ops.ed.undo_push(message="start")
            for act in acts:
                ACTS[act](name)
                _settle()
                if act not in ("Z", "Shift+Z"):
                    bpy.ops.ed.undo_push(message=act)
            holder = cw._node(name).id_data
            got = {c: v for c, keys in cw._keys(holder).items() for t, v in keys if t == 10.0}
            if set(got) != set(want) or any(abs(got[c] - want[c]) > 2e-4 for c in want):
                bad.append((row, acts, got))
    bpy.context.scene.allset_auto_key = False
    assert not bad, "\n".join(map(str, bad))


def test_edits_in_a_row_by_the_rule():
    _orders(ORDERS_BY_THE_RULE)


def test_more_edits_in_a_row():
    _orders(MORE_ORDERS)


def test_a_value_changed_by_something_else_does_not_count():
    """5 given, then the key moved to 7 and the scene evaluated by something other than an edit of the channel."""
    _name, cube = cw._rule_scene(kind="point")
    cb.apply_entry("tx", "5")
    _settle()
    cb.set_value(cube, "tx", 7.0)
    cb.apply_entry("tx", "+=1")
    _settle()
    assert cw._keys(cube)[_TX][1:] == [(10.0, 5.0)], cw._keys(cube)
    bpy.context.scene.allset_auto_key = False


# --- the key at the current frame ------------------------------------------------------------------------------------

def test_a_key_that_a_new_one_replaces_is_the_key_at_the_current_frame():
    """The shown 4 typed at frame 10: a key at 10.005 (a new key at 10 takes its place) is corrected to 4, one at 10.3
    is another key and stays, and 4 adds none."""
    for at, want in ((10.005, 4.0), (10.3, 7.0)):
        _name, cube = cw._rule_scene(**POINT)
        curve = kit.fcurves(cube)[0]
        curve.keyframe_points.insert(at, 7.0)
        bpy.context.scene.frame_set(10)
        cb.apply_entry("tx", "4")
        _settle()
        keys = cw._keys(cube)[_TX]
        assert len(keys) == 2 and keys[1][1] == want, (at, keys)
    bpy.context.scene.allset_auto_key = False


def test_a_quaternion_value_added_at_a_keyed_frame_keeps_the_key_s_rotation():
    """Rotate X 50, then Rotate Z 30 at the same frame: 50 20 30 whole, not the shown 10 again."""
    name, cube = cw._rule_scene(kind="orient", keyed=TURN3, mode='QUATERNION')
    cb.apply_entry("rx", "50")
    cb.apply_entry("rz", "30")
    got = {c: v for c, keys in cw._keys(cube).items() for t, v in keys if t == 10.0}
    want = _turn(0.8811, 0.3613, 0.2597, 0.1601)
    assert set(got) == set(want) and all(abs(got[c] - want[c]) < 2e-4 for c in want), (name, got)
    bpy.context.scene.allset_auto_key = False


# --- the undo step ---------------------------------------------------------------------------------------------------

def test_one_undo_takes_a_dragged_value_and_its_key_back():
    """A middle drag is one undo step with its key, named as on a free node (there 0 to 1, here from the shown 4)."""
    names = []
    for kind, value in ((None, 1.0), ("point", 5.0)):
        name, cube = cw._rule_scene(kind=kind)
        names.append(cw._steps(lambda: ENTRIES["middle drag X"](name)))
        assert cw._keys(cube)[_TX] == [(1.0, 0.0), (10.0, value)], cw._keys(cube)
        bpy.ops.ed.undo()
        auto_key._reloaded[0] = False       # what its timer does in the UI
        assert cw._keys(bpy.data.objects["pCube1"]) == {_TX: [(1.0, 0.0)]}, kind
    assert names[0] == names[1] and names[0][0] == 1, names
    bpy.context.scene.allset_auto_key = False


# --- the known limits -------------------------------------------------------------------------------------------------

def test_open_lines():
    """Each entry of ``OPEN``, as the kit has it now."""
    assert set(OPEN) == {"the value shown after it was typed", "values given without keys", "move, Undo, move",
                         "a tool in the view", "keyed after the parent constraint", "an object under a joint",
                         "values given while another channel has keys", "the target moved away and back",
                         "a drag over a Channel Box field without keys",
                         "rotate -r under a turned parent constraint"}

    def after(first, back, second):
        name, cube = cw._rule_scene(kind="point")
        cw.GIVEN[first](name)
        if back:
            _away(None)
        second(name)
        _settle()
        return cw._keys(cube)[_TX][1:]

    for entry in ("Channel Box", "Status Line"):      # typed, away and back, typed again
        assert after(entry + " 5", True, cw.GIVEN[entry + " 4"]) == [(10.0, 4.0)], entry
    _orders({"point": (_rule(kind="point"), [(("5", _MOVE, "Z", _MOVE), {_TX: 5.0}),
                                             (("5", "target to 7", "target to 4", "+=1"), {_TX: 6.0})])})
    after("Channel Box 5", False, lambda name: None)
    assert abs(cmds.getAttr("pCube1.tx") - 4.0) < 1e-5
    for acts, key, world in ((("+=1",), 1.0, 3.0), (("5",), 5.0, 7.0), (("5", "+=1"), 6.0, 8.0)):
        cube = keyed_after()
        for text in acts:
            cb.apply_entry("tx", text)
            _settle()
        assert cw._keys(cube)[_TX][1:] == [(10.0, key)], (acts, cw._keys(cube))
        cw._world_is(cube, (world, 0.0, 0.0), acts)
    for entry, want in (("move -r 1 0 0", (0.0, -1.0, 0.0)), ("move -a 5 0 0", (0.0, -5.0, 0.0))):
        cube = under_a_joint()
        ENTRIES[entry]("pCube1")
        bpy.context.view_layer.update()
        assert all(abs(g - w) < 1e-4 for g, w in zip(cube.matrix_world.translation, want)), (
            entry, tuple(cube.matrix_world.translation))
    turned = (0.0, 0.0, 120.0)
    for what, edit, want in (
            ("rotate -r", lambda: cmds.rotate(0, 30, 0, "pCube1", r=True), (0.0, 30.0, 90.0)),
            ("Channel Box", lambda: cb.apply_entry("rz", "30"), turned),
            ("rotate -a", lambda: cmds.rotate(0, 0, 30, "pCube1", a=True), turned),
            ("xform -ro", lambda: cmds.xform("pCube1", ro=(0, 0, 30)), turned),
            ("setAttr", lambda: cmds.setAttr("pCube1.rotateZ", 30.0), turned),
            ("Match", lambda: ENTRIES["Match Rotation 50 60 70"]("pCube1"), (50.0, 60.0, 160.0))):
        for keyed in ((), TURN3):
            cube = keyed_after(90.0, keyed)
            edit()
            _settle()
            _world_turn_is(cube, want, (what, keyed))
    name, cube = cw._rule_scene(kind="point")                       # the Move tool
    _settle()
    bpy.ops.transform.translate('EXEC_DEFAULT', True, value=(1.0, 0.0, 0.0))
    _settle()
    assert cw._keys(cube)[_TX][1:] == [(10.0, 1.0)], (name, cw._keys(cube))
    bpy.context.scene.allset_auto_key = False
