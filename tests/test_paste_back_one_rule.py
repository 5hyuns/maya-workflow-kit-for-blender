"""Keys copied and pasted onto the same nodes go back onto the nodes they came from, from the Key menu, the Time Slider,
the Channel Box, the Graph Editor and the Dope Sheet: after the selection was changed and brought back by an Undo, by
opening the file again or by picking the nodes anew in another order. In the two editors a copied channel goes onto the
same channel of these nodes, or of the nodes picked since; where the user has selected keys since the copy, onto
the curves of those keys alone. The keys that Set Key, Auto Key or a paste leave selected don't count."""
import math
import os
import random
from importlib import import_module

import bpy

import kit
import test_graph_joint_rotate_parity_one_rule as gj
import test_joint_rotate_paste_one_rule as jp
import test_keys_one_rule as kr
import test_paste_nodes_one_rule as pn

pick_order = import_module(kit.MODULE + ".operators.pick_order")
compat = import_module(kit.MODULE + ".compat")
cmds = gj.cmds

VALUE = {"a": 1.0, "b": 2.0, "c": 3.0, "d": 4.0, "e": 5.0}
EDITORS = {"Graph Editor": 'FCURVES', "Dope Sheet": 'DOPESHEET'}


def _filter(only_selected):
    for ui_type in EDITORS.values():
        with kr.Editor(ui_type):
            bpy.context.space_data.dopesheet.show_only_selected = only_selected


def _editor(action, ui_type, names=None):
    """Copy, cut or paste in an editor; before a copy the keys of ``names`` (None: every key) are selected."""
    for ob in bpy.data.objects:
        for fc in compat.id_fcurves(ob):
            fc.select = True
            if action != "PASTE":
                for kp in fc.keyframe_points:
                    on = names is None or ob.name in names
                    kp.select_control_point = kp.select_left_handle = kp.select_right_handle = on
    with kr.Editor(ui_type):
        jp._ok(bpy.ops.allset.key_edit(action=action))


ENTRIES = {
    "Key menu": (lambda: jp.COPIES["Key > Copy Keys"](None), lambda: jp.PASTES["Key > Paste Keys"](None)),
    "Time Slider": (lambda: jp.COPIES["Key > Copy Keys"](None), lambda: jp.PASTES["Time Slider Paste"](None)),
    "Channel Box": (lambda: jp.COPIES["Channel Box Copy Selected"](None),
                    lambda: jp.PASTES["Channel Box Paste Selected"](None)),
    "Graph Editor": (lambda: _editor("COPY", 'FCURVES'), lambda: _editor("PASTE", 'FCURVES')),
    "Dope Sheet": (lambda: _editor("COPY", 'DOPESHEET'), lambda: _editor("PASTE", 'DOPESHEET')),
}


def _scene(names="abcde", keyed="abcde"):
    gj._clean()
    for name in names:
        ob = pn._cube(name)
        for t in (1, 10):
            if name in keyed:
                ob.location.x = VALUE[name]
                ob.keyframe_insert("location", index=0, frame=t)


def _pick(names, active=None):
    """Pick ``names``, first pick first; ``active`` (default: the last one) is the active object, picked or not."""
    pn._object_mode()
    layer = bpy.context.view_layer
    for ob in layer.objects:
        ob.select_set(False)
    pick_order.ordered(bpy.context)
    for name in names:
        bpy.data.objects[name].select_set(True)
        layer.objects.active = bpy.data.objects[name]
        pick_order.ordered(bpy.context)
    if active is not None:
        layer.objects.active = bpy.data.objects[active]


def _new(start=20):
    """{cube: the Translate X values of its keys from ``start`` on}."""
    out = {}
    for name in VALUE:
        ob = bpy.data.objects.get(name)
        keys = [v for t, v in (pn._keys(ob, "location") if ob is not None else None) or () if t >= start]
        if keys:
            out[name] = keys
    return out


def _own(names):
    return {name: [VALUE[name]] * 2 for name in names}


def _undone():
    bpy.ops.ed.undo_push(message="copied")
    _pick("d")
    bpy.ops.ed.undo_push(message="another pick")
    bpy.ops.ed.undo()


def _reopened():
    path = os.path.join(bpy.app.tempdir, "paste_back.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
    bpy.ops.wm.open_mainfile(filepath=path)


def _all_but_the_others():
    _pick("")
    for ob in bpy.context.view_layer.objects:
        ob.select_set(True)
    pick_order.ordered(bpy.context)
    for name in "de":
        bpy.data.objects[name].select_set(False)
    bpy.context.view_layer.objects.active = bpy.data.objects["b"]
    pick_order.ordered(bpy.context)


WANDERS = {"nothing": lambda: None, "undo": _undone, "the file opened again": _reopened,
           "all picked, the others taken out": _all_but_the_others, "another order": lambda: _pick("bca")}


def test_the_same_nodes_get_their_own_keys_back():
    bad = {}
    _filter(True)
    for entry, (copy, paste) in ENTRIES.items():
        for wander, run in WANDERS.items():
            for keyed in ("abcde", "acde"):         # b without keys: it gets none and the others their own
                _scene(keyed=keyed)
                _pick("cab")
                bpy.context.scene.frame_set(1)
                copy()
                run()
                bpy.context.scene.frame_set(20)
                paste()
                if _new() != _own(n for n in "abc" if n in keyed):
                    bad[(entry, wander, keyed)] = _new()
    assert not bad, bad


# (nodes picked, first pick first, and the active one at the copy, the nodes whose keys are selected in the editor,
# nodes picked and the active one at the paste (None: as at the copy), the nodes that get keys in the Graph Editor; in
# a Dope Sheet the same, but nothing with nothing picked at the paste)
BACK = (
    ("", "c", "a", None, "a"),
    ("", "c", "abc", None, "abc"),
    ("a", "a", "abc", None, "abc"),
    ("c", "c", "a", None, "a"),
    ("ab", "b", "a", None, "a"),
    ("ab", "b", "ab", None, "ab"),
    ("a", "a", "a", ("", "c"), "a"),
    ("a", "a", "a", ("", "a"), "a"),
)


def test_an_editor_pastes_onto_no_node_that_is_neither_picked_nor_copied():
    """With Only Show Selected off, the Graph Editor and the Dope Sheet show every node's keys. (On, only the rows whose
    selected keys are shown at the copy can be run, and nothing is shown with nothing picked.)"""
    bad = {}
    for only in (False, True):
        _filter(only)
        for entry, ui_type in EDITORS.items():
            for picked, active, keysof, later, want in BACK:
                if only and not set(keysof) <= set(picked):
                    continue
                for cut in (False, True):
                    _scene("abc")
                    _pick(picked, active)
                    bpy.context.scene.frame_set(1)
                    _editor("CUT" if cut else "COPY", ui_type, keysof)
                    if later is not None:
                        _pick(*later)
                    bpy.context.scene.frame_set(20)
                    if only and later is not None:
                        continue
                    _editor("PASTE", ui_type)
                    before = {n: [t for t, _v in pn._keys(bpy.data.objects[n], "location") or () if t < 20]
                              for n in "abc"}
                    nothing = entry == "Dope Sheet" and not (picked if later is None else later[0])
                    if (_new() != ({} if nothing else _own(want))
                            or before != {n: [] if cut and n in keysof else [1.0, 10.0] for n in "abc"}):
                        bad[(only, entry, picked, active, keysof, later, cut)] = _new(), before
    _filter(True)
    assert not bad, bad


CHANNELS = {"tx": ("location", 0), "ty": ("location", 1), "ry": ("rotation_euler", 1), "sx": ("scale", 0),
            "rz": ("rotation_euler", 2), "tz": ("location", 2), "rx": ("rotation_euler", 0), "sy": ("scale", 1),
            "sz": ("scale", 2)}
ALL = "tx ty ry sx"
NINE = "tx ty tz rx ry rz sx sy sz"


def channel_scene(b=ALL, names="abc", rest=ALL):
    """Three cubes keyed at 1 and 10 on ``rest`` (b on ``b``); a value tells its node and channel: 101 = a's Translate
    X, 302 = b's Translate Y."""
    gj._clean()
    for i, name in enumerate(names):
        ob = pn._cube(name)
        for attr in (b if name == "b" else rest).split():
            path, index = CHANNELS[attr]
            for t in (1, 10):
                getattr(ob, path)[index] = code(name, attr)
                ob.keyframe_insert(path, index=index, frame=t)


def code(name, attr):
    return 200.0 * "abc".index(name) + 101.0 + list(CHANNELS).index(attr)


def select_keys(wanted, times=(1, 10)):
    """Select the keys of ``wanted`` = {node: "tx ty"} at ``times`` alone, like clicks on them: the curves of these keys
    are the ones marked in the editor's list."""
    for ob in bpy.data.objects:
        chosen = [CHANNELS[attr] for attr in wanted.get(ob.name, "").split()]
        for fc in compat.id_fcurves(ob):
            fc.select = (fc.data_path, fc.array_index) in chosen
            for kp in fc.keyframe_points:
                on = (fc.data_path, fc.array_index) in chosen and round(kp.co.x) in times
                kp.select_control_point = kp.select_left_handle = kp.select_right_handle = on


def run_key_edit(action, ui_type):
    with kr.Editor(ui_type):
        try:
            jp._ok(bpy.ops.allset.key_edit(action=action))
        except RuntimeError as error:
            return str(error)


def landed(start=40):
    """{"b.ty": "a.tx"}: the curves with keys from ``start`` on and the channel those keys came from: the number the
    Channel Box shows stays."""
    def number(attr, value):
        return round(math.degrees(value) if attr[0] == "r" else value, 1)
    source = {number(attr, code(name, attr)): f"{name}.{attr}" for name in "abc" for attr in CHANNELS}
    out = {}
    for name in "abc":
        for attr, (path, index) in CHANNELS.items():
            fc = next((fc for fc in compat.id_fcurves(bpy.data.objects[name])
                       if fc.data_path == path and fc.array_index == index), None)
            new = [source[number(attr, kp.co.y)] for kp in (fc.keyframe_points if fc is not None else ())
                   if kp.co.x >= start]
            if new:
                assert len(set(new)) == 1, new
                out[f"{name}.{attr}"] = new[0]
    return out


def own(name, attrs=ALL, source=None):
    return {f"{name}.{attr}": f"{source or name}.{attr}" for attr in attrs.split()}


A, B, C3 = own("a"), own("b"), own("c")
# (nodes picked, every node shown, keys selected at the copy, nodes picked later or None, keys selected later (None:
# left as they are), b's channels, the result in the Graph Editor, in the Dope Sheet (None: the same))
KEYS_PICKED = (
    # two nodes picked, one node's keys copied: only the curves of the selected keys
    ("ab", False, {"a": ALL}, None, None, ALL, A, None),
    ("ba", False, {"a": ALL}, None, None, ALL, A, None),
    ("ab", False, {"a": "tx"}, None, None, ALL, own("a", "tx"), None),
    ("abc", False, {"a": ALL, "b": ALL}, None, None, ALL, {**A, **B}, None),
    ("ab", False, {"b": ALL}, None, None, ALL, B, None),
    ("ab", False, {"a": ALL}, None, None, "tx", A, None),
    ("ab", False, {"a": ALL}, None, None, "rz", A, None),
    ("ab", False, {"a": ALL}, None, None, "", A, None),
    ("ab", False, {"a": "tx", "b": "ry"}, None, None, ALL, {**own("a", "tx"), **own("b", "ry")}, None),
    # every node shown
    ("", True, {"a": ALL}, None, None, ALL, A, {}),
    ("", True, {"a": "tx"}, None, None, ALL, own("a", "tx"), {}),
    ("", True, {"a": ALL, "b": ALL, "c": ALL}, None, None, ALL, {**A, **B, **C3}, {}),
    ("a", True, {"a": ALL}, None, None, ALL, A, None),
    ("a", True, {"a": ALL, "b": ALL, "c": ALL}, None, None, ALL, {**A, **B, **C3}, None),
    ("a", True, {"b": ALL}, None, None, ALL, B, None),
    ("c", True, {"a": ALL}, None, None, ALL, A, None),
    # other nodes picked after the copy: they get the keys, channel by channel
    *((("a", every, {"a": ALL}, "b", None, ALL, own("b", ALL, "a"), None)) for every in (False, True)),
    *((("a", every, {"a": "tx"}, "b", None, ALL, own("b", "tx", "a"), None)) for every in (False, True)),
    *((("a", every, {"a": ALL}, "b", None, "", own("b", ALL, "a"), None)) for every in (False, True)),
    *((("a", every, {"a": ALL}, "b", None, "rz", own("b", ALL, "a"), None)) for every in (False, True)),
    *((("a", every, {"a": ALL}, "bc", None, ALL, {**own("b", ALL, "a"), **own("c", ALL, "a")}, None))
      for every in (False, True)),
    ("a", False, {"a": ALL}, "", None, ALL, {}, {}),
    ("a", True, {"a": ALL}, "b", {"c": ALL}, ALL, own("c", ALL, "a"), None),
    # some channels of one node
    ("a", False, {"a": "tx ry"}, None, None, ALL, own("a", "tx ry"), None),
    ("a", False, {"a": "ry sx"}, None, None, ALL, own("a", "ry sx"), None),
    ("a", False, {"a": "tx"}, None, None, ALL, own("a", "tx"), None),
    ("ab", False, {"a": "tx ry"}, None, None, ALL, own("a", "tx ry"), None),
    ("", True, {"a": "tx ry"}, None, None, ALL, own("a", "tx ry"), {}),
    # no key selected at the paste: home all the same
    ("ab", False, {"a": ALL}, None, {}, ALL, A, None),
    ("ab", False, {"a": "tx"}, None, {}, ALL, own("a", "tx"), None),
    ("", True, {"a": ALL}, None, {}, ALL, A, {}),
    ("a", True, {"a": ALL}, None, {}, ALL, A, None),
    ("a", True, {"b": ALL}, None, {}, ALL, B, None),
    # other keys selected at the paste
    ("ab", False, {"a": ALL}, None, {"b": ALL}, ALL, own("b", ALL, "a"), None),
    ("ab", False, {"a": "tx"}, None, {"b": "ry"}, ALL, {"b.ry": "a.tx"}, None),
    ("ab", False, {"a": ALL}, None, {"a": "tx"}, ALL, own("a", "tx"), None),
    ("ab", False, {"a": "tx"}, None, {"a": "tx ty"}, ALL, {"a.tx": "a.tx", "a.ty": "a.tx"}, None),
    ("ab", False, {"a": "tx"}, None, {"b": "ry sx"}, ALL, {"b.ry": "a.tx", "b.sx": "a.tx"}, None),
    ("a", False, {"a": "tx ty"}, None, {"a": "ry sx"}, ALL, {"a.ry": "a.tx", "a.sx": "a.ty"}, None),
    ("a", False, {"a": "tx ty"}, None, {"a": "sx"}, ALL, {"a.sx": "a.tx"}, None),
    ("a", False, {"a": "tx"}, "b", {"b": "ry sx"}, ALL, {"b.ry": "a.tx", "b.sx": "a.tx"}, None),
    ("a", False, {"a": ALL}, "b", {"b": "tx"}, ALL, own("b", "tx", "a"), None),
    ("a", False, {"a": "tx"}, "b", {"b": "ry"}, ALL, {"b.ry": "a.tx"}, None),
    ("ab", False, {"a": "tx ry"}, None, {"b": "ry sx"}, ALL, {"b.ry": "a.ry", "b.sx": "a.tx"}, None),
)
# (keys copied, keys selected at the paste, what takes what): every curve with selected keys takes some, by its own
# name, by its channel's, else the copied curves one after another
OTHER_KEYS = (
    ({"a": "tx ty"}, {"a": "sx sy"}, "a.sx=a.tx a.sy=a.ty"),
    ({"a": "rx ry"}, {"a": "tx ty"}, "a.tx=a.rx a.ty=a.ry"),
    ({"a": "tx ty"}, {"a": "sx"}, "a.sx=a.tx"),
    ({"a": "tx"}, {"a": "sx sy"}, "a.sx=a.tx a.sy=a.tx"),
    ({"a": "tx"}, {"a": "sx sy sz"}, "a.sx=a.tx a.sy=a.tx a.sz=a.tx"),
    ({"a": "tx ty tz"}, {"a": "sx sy"}, "a.sx=a.tx a.sy=a.ty"),
    ({"a": "tx ty"}, {"a": "sx sy sz"}, "a.sx=a.tx a.sy=a.ty a.sz=a.tx"),
    ({"a": "tx ty"}, {"a": "rx ry rz sx sy sz"}, "a.rx=a.tx a.ry=a.ty a.rz=a.tx a.sx=a.ty a.sy=a.tx a.sz=a.ty"),
    ({"a": "tx ty"}, {"a": "ty sx"}, "a.ty=a.ty a.sx=a.tx"),
    ({"a": "tx ty"}, {"a": "tx sx"}, "a.tx=a.tx a.sx=a.tx"),
    ({"a": "tx ty tz"}, {"a": "ty sx sy"}, "a.ty=a.ty a.sx=a.tx a.sy=a.ty"),
    ({"a": "tx ty"}, {"b": "sx sy"}, "b.sx=a.tx b.sy=a.ty"),
    ({"a": "tx ty"}, {"b": "tx ty"}, "b.tx=a.tx b.ty=a.ty"),
    ({"a": "tx ty"}, {"b": "ty sx"}, "b.ty=a.ty b.sx=a.tx"),
    ({"a": "tx ty"}, {"a": "sx", "b": "sx"}, "a.sx=a.tx b.sx=a.ty"),
    ({"a": "tx", "b": "tx"}, {"a": "sx", "b": "sx"}, "a.sx=a.tx b.sx=b.tx"),
    ({"a": "tx", "b": "ty"}, {"a": "ty"}, "a.ty=b.ty"),
    ({"a": NINE}, {"a": "tx"}, "a.tx=a.tx"),
    ({"a": NINE}, {"b": "ry"}, "b.ry=a.ry"),
)


def test_every_curve_with_selected_keys_takes_some():
    bad = {}
    for only in (True, False):
        _filter(only)
        for entry, ui_type in EDITORS.items():
            for picked in ("ab", "ba"):
                for keys, selected, want in OTHER_KEYS:
                    channel_scene(NINE, rest=NINE)
                    _pick(picked)
                    select_keys(keys)
                    bpy.context.scene.frame_set(1)
                    run_key_edit("COPY", ui_type)
                    select_keys(selected)
                    bpy.context.scene.frame_set(40)
                    run_key_edit("PASTE", ui_type)
                    if landed() != dict(pair.split("=") for pair in want.split()):
                        bad[(only, entry, picked, want)] = landed()
    _filter(True)
    assert not bad, (len(bad), bad)


def test_a_quaternion_s_curves_take_the_keys_of_another_channel():
    """Translate X, then keys on the rotation curves of a node turned by a quaternion: its Rotate channels show the
    number; Rotate Y copied from another node goes onto Rotate Y."""
    bad = {}
    for entry, ui_type in EDITORS.items():
        for attr, want in (("tx", (30.0, 30.0, 30.0)), ("ry", (0.0, 30.0, 0.0))):
            gj._clean()
            a, b = pn._cube("a"), pn._cube("b")
            b.rotation_mode = 'QUATERNION'
            for t in (1, 10):
                a.location.x, a.rotation_euler.y = 30.0, math.radians(30.0)
                a.keyframe_insert("location", index=0, frame=t)
                a.keyframe_insert("rotation_euler", index=1, frame=t)
                b.keyframe_insert("rotation_quaternion", frame=t)
            _pick("ab")
            select_keys({"a": attr})
            run_key_edit("COPY", ui_type)
            for fc in compat.id_fcurves(a):
                for kp in fc.keyframe_points:
                    kp.select_control_point = kp.select_left_handle = kp.select_right_handle = False
            for fc in compat.id_fcurves(b):
                for kp in fc.keyframe_points:
                    kp.select_control_point = True
            bpy.context.scene.frame_set(40)
            run_key_edit("PASTE", ui_type)
            bpy.context.scene.frame_set(40)
            got = [round(math.degrees(v), 2) for v in b.rotation_quaternion.to_euler('XYZ')]
            if max(abs(x - y) for x, y in zip(got, want)) > 0.02 or any(
                    len(fc.keyframe_points) != 2 for fc in compat.id_fcurves(a)):
                bad[(entry, attr)] = got
    assert not bad, bad


def test_the_selected_keys_say_which_curves_take_the_keys():
    bad = {}
    for row, (picked, every, keys, later, selected, b, graph, dope) in enumerate(KEYS_PICKED):
        _filter(not every)
        for entry, ui_type in EDITORS.items():
            channel_scene(b)
            _pick(picked, None if picked else "c")
            select_keys(keys)
            bpy.context.scene.frame_set(1)
            run_key_edit("COPY", ui_type)
            if later is not None:
                _pick(later, None if later else "c")
            if selected is not None:
                select_keys(selected)
            bpy.context.scene.frame_set(40)
            run_key_edit("PASTE", ui_type)
            want = dope if entry == "Dope Sheet" and dope is not None else graph
            if landed() != want:
                bad[(row, entry)] = landed(), want
    _filter(True)
    assert not bad, bad


def test_one_copy_goes_onto_one_node_after_another():
    """a copied; b picked, paste, undo, paste; c picked, paste; a picked again, paste; b picked again, paste: each time
    the picked node alone, whatever keys the paste before left selected."""
    bad = {}
    for every in (False, True):
        _filter(not every)
        for entry, ui_type in EDITORS.items():
            channel_scene()
            _pick("a")
            select_keys({"a": ALL})
            bpy.context.scene.frame_set(1)
            run_key_edit("COPY", ui_type)
            _pick("b")
            bpy.context.scene.frame_set(40)
            bpy.ops.ed.undo_push(message="b picked")
            run_key_edit("PASTE", ui_type)
            bpy.ops.ed.undo_push(message="pasted")
            bpy.ops.ed.undo()
            assert not landed(), (every, entry, landed())
            for step, name in enumerate("bcab"):
                _pick(name)
                bpy.context.scene.frame_set(40 + 20 * step)
                run_key_edit("PASTE", ui_type)
                new = {}
                for curve in own(name):
                    path, index = CHANNELS[curve[2:]]
                    for ob in "abc":
                        keys = [t for t, _v in pn._keys(bpy.data.objects[ob], path, index) if t >= 40 + 20 * step]
                        if keys:
                            new.setdefault(ob, []).append(len(keys))
                if new != {name: [2] * 4}:
                    bad[(every, entry, step, name)] = new
    _filter(True)
    assert not bad, bad


def test_an_editor_says_that_nothing_is_picked():
    _filter(False)
    channel_scene()
    _pick("", "c")
    select_keys({"a": ALL})
    run_key_edit("COPY", 'DOPESHEET')
    said = import_module(kit.MODULE + ".operators.graph_key_menu")
    text = {}
    for only in (False, True):
        _filter(only)
        for entry, ui_type in EDITORS.items():
            with kr.Editor(ui_type):
                text[(entry, only)] = said.nothing_pasted(bpy.context)
    _filter(True)
    picked = "No objects selected to paste keys"
    assert text == {("Graph Editor", False): "Nothing keyable selected", ("Dope Sheet", False): picked,
                    ("Graph Editor", True): picked, ("Dope Sheet", True): picked}, text


def _set_key(channels='ALL', at=20):
    def run():
        bpy.context.scene.frame_set(at)
        for ob in bpy.context.selected_objects:         # other values than the keys there
            ob.location.x += 0.25
            ob.scale.x += 0.25
        jp._ok(bpy.ops.allset.set_key(channels=channels))
    return run


def _auto_key(at=20, axes=(1,)):
    def run():
        auto = import_module(kit.MODULE + ".operators.auto_key")
        scene = bpy.context.scene
        scene.frame_set(at)
        scene.allset_auto_key = True
        nodes = list(bpy.context.selected_objects)
        for ob in nodes:
            for axis in axes:
                ob.location[axis] += 1.0
        auto.key_now(nodes, scene)
        scene.allset_auto_key = False
    return run


def _edit_keys(time=0.0, value=0.0, scale=1.0):
    """The selected keys moved in time and value, or their times scaled about frame 1."""
    def run():
        for ob in bpy.data.objects:
            for fc in compat.id_fcurves(ob):
                for kp in fc.keyframe_points:
                    if kp.select_control_point:
                        kp.co = (1.0 + (kp.co.x - 1.0) * scale + time, kp.co.y + value)
                fc.update()
    return run


def _add_c():
    bpy.data.objects["c"].select_set(True)
    pick_order.ordered(bpy.context)


# what happens between Copy and Paste -> the curves that take keys, by the channels of a copied (Translate X alone, all)
# and the nodes picked; None: as with nothing in between, a's own curves
BETWEEN = {
    "nothing": (lambda: None, None),
    "Set Key": (_set_key(), None),
    "Set Key on keys": (_set_key(at=10), None),
    "Set Key on Translate": (_set_key('TRANSLATE'), None),
    "Set Key on Rotate": (_set_key('ROTATE'), None),
    "Auto Key": (_auto_key(), None),
    "Auto Key on keys": (_auto_key(10), None),
    "a click on empty space": (lambda: select_keys({}), None),
    "empty space, then Set Key on keys": (lambda: (select_keys({}), _set_key(at=10)()), None),
    "empty space, then Set Key on Rotate": (lambda: (select_keys({}), _set_key('ROTATE')()), None),
    "empty space, then Auto Key": (lambda: (select_keys({}), _auto_key()()), None),
    "a key of a's Translate Y": (lambda: select_keys({"a": "ty"}, (10,)),
                                 lambda what, picked: {"a.ty": "a.tx"} if what == "tx" else own("a", "ty")),
    "a key of a's Translate X": (lambda: select_keys({"a": "tx"}, (10,)), lambda what, picked: own("a", "tx")),
    "a key of b's Translate X": (lambda: select_keys({"b": "tx"}, (10,)), lambda what, picked: own("b", "tx", "a")),
    "a key of a's Translate X moved": (lambda: (select_keys({"a": "tx"}, (10,)), _edit_keys(value=5.0)()),
                                       lambda what, picked: own("a", "tx")),
    "a key of b's Translate X moved": (lambda: (select_keys({"b": "tx"}, (10,)), _edit_keys(value=5.0)()),
                                       lambda what, picked: own("b", "tx", "a")),
    "a key of b's Translate X moved in time": (lambda: (select_keys({"b": "tx"}, (10,)), _edit_keys(time=2.0)()),
                                               lambda what, picked: own("b", "tx", "a")),
    "keys of b's Translate X and Rotate Y scaled": (
        lambda: (select_keys({"b": "tx ry"}), _edit_keys(scale=1.5)()),
        lambda what, picked: {"b.tx": "a.tx", "b.ry": "a.tx" if what == "tx" else "a.ry"}),
    "Set Key, then its key of a's Translate Y": (
        lambda: (_set_key()(), select_keys({"a": "ty"}, (20,))),
        lambda what, picked: {"a.ty": "a.tx"} if what == "tx" else own("a", "ty")),
    "c picked, a key of a's Translate X": (lambda: (_pick("c"), select_keys({"a": "tx"}, (10,))),
                                           lambda what, picked: own("a", "tx")),
    # (both keys of the one copied curve again: the selection of the copy, so c takes it)
    "c picked, the keys of a's Translate X": (lambda: (_pick("c"), select_keys({"a": "tx"})),
                                              lambda what, picked: own("c" if what == "tx" else "a", "tx", "a")),
    "c picked, a key of its Translate X moved": (
        lambda: (_pick("c"), select_keys({"c": "tx"}, (10,)), _edit_keys(time=1.0, value=2.0)()),
        lambda what, picked: own("c", "tx", "a")),
    "all keys moved": (_edit_keys(value=3.0), None),
    "c picked": (lambda: _pick("c"), lambda what, picked: own("c", what, "a")),
    "c picked, Set Key": (lambda: (_pick("c"), _set_key()()), lambda what, picked: own("c", what, "a")),
    "c picked, Set Key on Translate": (lambda: (_pick("c"), _set_key('TRANSLATE')()),
                                       lambda what, picked: own("c", what, "a")),
    "c picked, a key of its Translate X": (lambda: (_pick("c"), select_keys({"c": "tx"}, (10,))),
                                           lambda what, picked: own("c", "tx", "a")),
    "c picked, Set Key, a key of its Translate X": (
        lambda: (_pick("c"), _set_key()(), select_keys({"c": "tx"}, (10,))), lambda what, picked: own("c", "tx", "a")),
    "c added": (_add_c, lambda what, picked: {k: v for name in picked + "c" for k, v in own(name, what, "a").items()}),
}


def _all_keys():
    """{(node, path, index): {time: value}} of every curve."""
    return {(ob.name, fc.data_path, fc.array_index): {round(kp.co.x, 2): round(kp.co.y, 3) for kp in fc.keyframe_points}
            for ob in bpy.data.objects for fc in compat.id_fcurves(ob)}


def _touched(before):
    """The curves ("a.tx", or their path where it is none of ``CHANNELS``) whose keys are not as in ``before``."""
    names = {where: attr for attr, where in CHANNELS.items()}
    return {f"{node}.{names.get((path, index), (path, index))}" for (node, path, index), keys in _all_keys().items()
            if keys != before.get((node, path, index), {})}


def test_what_happens_between_copy_and_paste():
    bad, rows = {}, 0
    for only in (True, False):
        _filter(only)
        for entry, ui_type in EDITORS.items():
            for cut in (False, True):
                for what in ("tx", ALL):
                    for picked in ("a", "ab"):
                        for name, (between, want) in BETWEEN.items():
                            if only and ("of b" in name and picked == "a"
                                         or name.startswith("c picked, ") and " of a's " in name):
                                continue                    # its keys are not shown
                            if cut and "of a" in name:
                                continue                    # they are gone
                            channel_scene()
                            _pick(picked)
                            select_keys({"a": what})
                            bpy.context.scene.frame_set(1)
                            run_key_edit("CUT" if cut else "COPY", ui_type)
                            between()
                            bpy.context.scene.frame_set(40)
                            before = _all_keys()
                            run_key_edit("PASTE", ui_type)
                            expected = own("a", what) if want is None else want(what, picked)
                            rows += 1
                            if landed() != expected or _touched(before) != set(expected):
                                bad[(only, entry, cut, what, picked, name)] = landed(), expected
    _filter(True)
    assert rows > 700 and not bad, (rows, len(bad), list(bad.items())[:6])


def _clicked(name, attr, times=(10,)):
    return lambda: select_keys({name: attr}, times)


KEYING = {
    "S": _set_key(),
    "S on the keys": _set_key(at=10),
    "Shift+W": _set_key('TRANSLATE'),
    "Auto Key": _auto_key(),
    "Auto Key on the keys": _auto_key(10),
    "S twice": lambda: (_set_key()(), _set_key(at=25)()),
    "S, then the selected keys moved": lambda: (_set_key()(), _edit_keys(time=1.0)()),
    "setKeyframe": lambda: (bpy.context.scene.frame_set(20),
                            [cmds.setKeyframe(ob.name) for ob in bpy.context.selected_objects]),
    "Insert Key": lambda: _insert_key(),
}


def _insert_key():
    bpy.context.scene.frame_set(20)
    with kr.Editor('FCURVES'):
        bpy.ops.allset.insert_key('EXEC_DEFAULT')


def test_a_key_command_leaves_the_curves_the_user_pointed_at():
    """a's keys copied, a key of b (or of a itself) clicked, a key command, paste: onto the clicked curve alone, like
    without the command. A click after the command counts instead of the one before it; the paste after an undo of the
    command, and the one after a redo, go the same way; another node picked since takes them all, unless the editor
    shows the clicked curve still."""
    bad, rows = {}, 0

    def check(row, want, frame=40):
        nonlocal rows
        rows += 1
        bpy.context.scene.frame_set(frame)
        before = _all_keys()
        run_key_edit("PASTE", row[0])
        if _touched(before) != want:
            bad[row] = _touched(before), want

    def copied(ui_type, picked, node, attr):
        channel_scene()
        _pick("a")
        select_keys({"a": ALL})
        bpy.context.scene.frame_set(1)
        run_key_edit("COPY", ui_type)
        _pick(picked)
        select_keys({node: attr}, (10,))
        bpy.ops.ed.undo_push(message="clicked")

    for only in (True, False):
        _filter(only)
        for ui_type in EDITORS.values():
            for picked in ("a", "b"):
                for name, command in KEYING.items():
                    row = (ui_type, only, picked, name)
                    copied(ui_type, picked, picked, "tx")
                    command()
                    check((*row, "paste"), {f"{picked}.tx"})
                    copied(ui_type, picked, picked, "tx")
                    check((*row, "paste before it"), {f"{picked}.tx"})
                    command()
                    check((*row, "paste, command, paste"), {f"{picked}.tx"}, 60)
                    copied(ui_type, picked, picked, "tx")
                    command()
                    select_keys({picked: "sx"}, (10,))
                    check((*row, "a click after it"), {f"{picked}.sx"})
                    copied(ui_type, picked, picked, "tx")
                    command()
                    _pick("c")
                    # a's (b's) key is still selected; an editor that shows only picked nodes doesn't show it
                    check((*row, "another node picked"), set(own("c", ALL)) if only else {f"{picked}.tx"})
                copied(ui_type, picked, picked, "tx")
                _set_key()()
                bpy.ops.ed.undo_push(message="S")
                bpy.ops.ed.undo()
                check((ui_type, only, picked, "S undone"), {f"{picked}.tx"})
                copied(ui_type, picked, picked, "tx")
                _set_key()()
                bpy.ops.ed.undo_push(message="S")
                bpy.ops.ed.undo()
                bpy.ops.ed.redo()
                check((ui_type, only, picked, "S undone and redone"), {f"{picked}.tx"})
    _filter(True)
    assert rows > 280 and not bad, (rows, len(bad), list(bad.items())[:6])


def _merged(ui_type):
    """All the selected keys onto one time, in Blender's own scale: those of one curve become one."""
    with kr.Editor(ui_type):
        if ui_type == 'FCURVES':
            bpy.ops.transform.resize(value=(0.0, 1.0, 1.0))
        else:
            bpy.ops.transform.transform(mode='TIME_SCALE', value=(0.0, 0.0, 0.0, 0.0))


def _renamed():
    bpy.data.objects["b"].name = "renamed"


TEN = own("b", NINE) | {f"b.{('hide_viewport', 0)}": "a.tx"}      # S keys Visibility too, and the box takes it


def _box(attrs, times):
    """b's keys at ``times`` selected: those of the channels ``attrs``, or of every curve (None)."""
    select_keys({"b": attrs or NINE}, times)
    for fc in compat.id_fcurves(bpy.data.objects["b"]) if attrs is None else ():
        for kp in fc.keyframe_points:
            kp.select_control_point = round(kp.co.x) in times


# A box after the click and the key command: (the command, the keys in the box, the curves that take the paste). The
# command's own selection (a "None" box, or one that changes no number) leaves the click.
BOXES = {
    "the column S made": (_set_key(), (None, (20,)), TEN),
    "every key": (_set_key(), (None, (1, 10, 20)), TEN),
    "another column": (_set_key(), (NINE, (1,)), own("b", NINE)),
    "two of the keys S made": (_set_key(), ("ty sx", (20,)), own("b", "ty sx")),
    "every key after S on the keys": (_set_key(at=10), (None, (1, 10)), TEN),
    "the Translates after Shift+W": (_set_key('TRANSLATE'), ("tx ty tz", (20,)), own("b", "tx ty tz")),
    "every Translate key after Shift+W": (_set_key('TRANSLATE'), ("tx ty tz", (1, 10, 20)), own("b", "tx ty tz")),
    "every key after Auto Key": (_auto_key(), ("ty", (1, 10, 20)), own("b", "ty")),
    "no box": (_set_key(), None, own("b", "tx")),
}


def test_a_box_after_a_key_command_counts():
    """a's keys copied, a key of b's Translate X clicked, a key command, then keys of b selected in a box: the paste
    goes onto the curves of the box, also when the command had selected keys on the same ones. The keys of the box
    moved, scaled or undone since leave it so, a second S too."""
    bad, rows = {}, 0
    after = {
        "nothing": lambda: None,
        "the keys moved": _edit_keys(time=2.0),      # (another value would hide b: S keys its Visibility)
        "S again": _set_key(at=30),
        "the box undone and redone": lambda: (bpy.ops.ed.undo(), bpy.ops.ed.redo()),
    }
    for ui_type in EDITORS.values():
        for only in (True, False):
            _filter(only)
            for what, (command, box, want) in BOXES.items():
                for name, then in after.items():
                    channel_scene(b=NINE, rest=NINE)
                    _pick("a")
                    select_keys({"a": NINE})
                    bpy.context.scene.frame_set(1)
                    run_key_edit("COPY", ui_type)
                    _pick("b")
                    select_keys({"b": "tx"}, (10,))
                    bpy.ops.ed.undo_push(message="clicked")
                    command()
                    bpy.ops.ed.undo_push(message="key")
                    if box is not None:
                        _box(*box)
                    bpy.ops.ed.undo_push(message="box")
                    then()
                    bpy.context.scene.frame_set(60)
                    before = _all_keys()
                    run_key_edit("PASTE", ui_type)
                    rows += 1
                    if _touched(before) != set(want):
                        bad[(ui_type, only, what, name)] = _touched(before)
    _filter(True)
    assert rows == 144 and not bad, (rows, len(bad), list(bad.items())[:6])


def _set_attribute(name):
    def run():
        bpy.context.scene.frame_set(20)
        cmds.setKeyframe("b", attribute=name)
    return run


# Keys made on some channels of b with none clicked before, then other keys of those channels selected: (the command,
# the channels, the times selected then)
OTHER_KEYS_OF_THEM = {
    "Shift+W, the Translates at 10": (_set_key('TRANSLATE'), "tx ty tz", (10,)),
    "Shift+W, the Translates at 1": (_set_key('TRANSLATE'), "tx ty tz", (1,)),
    "Shift+E, the Rotates at 10": (_set_key('ROTATE'), "rx ry rz", (10,)),
    "setKeyframe of Translate X, its key at 10": (_set_attribute("translateX"), "tx", (10,)),
    "Auto Key of Translate Y, its key at 10": (_auto_key(), "ty", (10,)),
    "Auto Key on the key at 10 of Translate Y, its key at 1": (_auto_key(10), "ty", (1,)),
    "Shift+W twice, the Translates at 1 and 10": (
        lambda: (_set_key('TRANSLATE')(), _set_key('TRANSLATE', 25)()), "tx ty tz", (1, 10)),
}


def test_another_key_of_the_channels_just_keyed():
    """a's keys copied, some channels of b keyed, as many other keys of the same channels selected: the paste goes onto
    those channels alone, also when the selected keys were moved then."""
    bad, rows = {}, 0
    after = {"nothing": lambda: None, "moved": _edit_keys(time=2.0)}
    for ui_type in EDITORS.values():
        for what, (command, attrs, times) in OTHER_KEYS_OF_THEM.items():
            for name, then in after.items():
                channel_scene(b=NINE, rest=NINE)
                _pick("a")
                select_keys({"a": NINE})
                bpy.context.scene.frame_set(1)
                run_key_edit("COPY", ui_type)
                _pick("b")
                select_keys({})
                command()
                select_keys({"b": attrs}, times)
                then()
                bpy.context.scene.frame_set(60)
                before = _all_keys()
                run_key_edit("PASTE", ui_type)
                rows += 1
                if _touched(before) != set(own("b", attrs)):
                    bad[(ui_type, what, name)] = _touched(before)
    assert rows == 28 and not bad, (rows, len(bad), list(bad.items())[:6])


def _auto_key_all(at):
    """Auto Key of the three Translates."""
    return _auto_key(at, (0, 1, 2))


def _undo_after(run):
    def both():
        bpy.ops.ed.undo_push(message="before it")
        run()
        bpy.ops.ed.undo_push(message="keys")
        bpy.ops.ed.undo()
    return both


T3 = "tx ty tz"
# commands that make keys, then keys of the same channels selected: (the command, the channels, the times selected)
KEYED_THEN_PICKED = {
    **{f"{name} at {times}, the keys at {at}": (lambda key=key, times=times: [key(t)() for t in times], T3, (at,))
       for name, key in (("Shift+W", lambda t: _set_key('TRANSLATE', t)), ("Auto Key", _auto_key_all))
       for times in ((20, 30), (20, 30, 35)) for at in (*times, 10)},
    "Shift+W, Undo, the keys at 10": (_undo_after(_set_key('TRANSLATE')), T3, (10,)),
    "Shift+W, Undo, the keys at 1": (_undo_after(_set_key('TRANSLATE')), T3, (1,)),
    "Shift+E, Undo, the keys at 10": (_undo_after(_set_key('ROTATE')), "rx ry rz", (10,)),
    "Auto Key, Undo, the keys at 10": (_undo_after(_auto_key_all(20)), T3, (10,)),
}


def _nine_copied(ui_type, picked="b"):
    """a's nine channels copied in the editor, then ``picked`` picked with no key selected."""
    channel_scene(b=NINE, rest=NINE)
    _pick("a")
    select_keys({"a": NINE})
    bpy.context.scene.frame_set(1)
    run_key_edit("COPY", ui_type)
    _pick(picked)
    select_keys({})


def _paste(ui_type, frame):
    """The curves a paste at ``frame`` changes."""
    bpy.context.scene.frame_set(frame)
    before = _all_keys()
    run_key_edit("PASTE", ui_type)
    return _touched(before)


def test_keys_picked_after_keys_were_made_at_several_times():
    bad = {}
    for ui_type in EDITORS.values():
        for name, (command, attrs, times) in KEYED_THEN_PICKED.items():
            _nine_copied(ui_type)
            command()
            select_keys({"b": attrs}, times)
            got = _paste(ui_type, 60)
            if got != set(own("b", attrs)):
                bad[ui_type, name] = got
    assert not bad, bad


def test_paste_selected_between_copy_and_paste():
    """Channel Box Paste Selected onto b's Translate X, then a paste in the editor: all of b's channels."""
    for ui_type in EDITORS.values():
        _nine_copied(ui_type)
        bpy.context.scene.frame_set(20)
        jp._cb_paste(None, ("tx",))
        got = _paste(ui_type, 60)
        assert got == set(own("b", NINE)), (ui_type, got)


def test_a_paste_leaves_the_marks_of_the_curves():
    """Two channels copied and pasted back onto their node: the curves marked in the editor's list stay the two, and
    Lock Channel locks those."""
    bad = {}
    for ui_type in EDITORS.values():
        channel_scene(b=NINE, rest=NINE)
        _pick("a")
        select_keys({"a": "tx ty"})
        bpy.context.scene.frame_set(1)
        run_key_edit("COPY", ui_type)
        assert _paste(ui_type, 40) == {"a.tx", "a.ty"}
        curves = {f"{ob.name}.{attr}": fc for ob in bpy.data.objects for fc in compat.id_fcurves(ob)
                  for attr, where in CHANNELS.items() if where == (fc.data_path, fc.array_index)}
        marked = {name for name, fc in curves.items() if fc.select}
        with kr.Editor(ui_type):
            jp._ok(bpy.ops.allset.lock_channel(lock=True))
        locked = {name for name, fc in curves.items() if fc.lock}
        if marked != {"a.tx", "a.ty"} or locked != marked:
            bad[ui_type] = marked, locked
    assert not bad, bad


def test_one_channel_after_another():
    """a's Translate X copied and pasted onto b, then its Rotate X, then its Scale Y: each onto its own channel."""
    bad = {}
    for only in (True, False):
        _filter(only)
        for ui_type in EDITORS.values():
            channel_scene(b=NINE, rest=NINE)
            for k, attr in enumerate(("tx", "rx", "sy", "tx")):
                _pick("a")
                select_keys({"a": attr})
                bpy.context.scene.frame_set(1)
                run_key_edit("COPY", ui_type)
                _pick("b")
                for again in range(2):
                    got = _paste(ui_type, 40 + 40 * k + 20 * again)
                    if got != {f"b.{attr}"}:
                        bad[only, ui_type, k, attr, again] = got
    _filter(True)
    assert not bad, bad


def test_a_change_of_keys_that_is_no_selection():
    """a's keys copied, keys of b's Translate X selected, S, then something that changes how many keys are selected, or
    the object's name, but is no new selection: the paste goes onto that curve. When the selected key itself is
    deleted none is selected: onto the channels copied."""
    bad = {}
    cut = lambda **kw: import_module(kit.MODULE + ".operators.key_scope").delete_scope(     # noqa: E731
        bpy.context, import_module(kit.MODULE + ".operators.key_scope").KeyScope(time_range="Start/End", **kw))
    for ui_type in EDITORS.values():
        after = {
            "the selected keys scaled onto one time": lambda: _merged(ui_type),
            "scaled onto one time, undone": lambda: (_merged(ui_type), bpy.ops.ed.undo_push(message="scaled"),
                                                     bpy.ops.ed.undo()),
            "scaled onto one time, undone, redone": lambda: (
                _merged(ui_type), bpy.ops.ed.undo_push(message="scaled"), bpy.ops.ed.undo(), bpy.ops.ed.redo()),
            "S again, undone": lambda: (_set_key(at=30)(), bpy.ops.ed.undo_push(message="S"), bpy.ops.ed.undo()),
            "S again, undone, redone": lambda: (_set_key(at=30)(), bpy.ops.ed.undo_push(message="S"),
                                                bpy.ops.ed.undo(), bpy.ops.ed.redo()),
            "the keys at frame 1 deleted": lambda: cut(start=1.0, end=1.0),
            "the keys at frame 10 deleted": lambda: cut(start=10.0, end=10.0),
            "S again, the keys from 1 to 20 deleted": lambda: (_set_key(at=30)(), cut(start=1.0, end=20.0)),
            "the object renamed": _renamed,
        }
        for name, then in after.items():
            channel_scene(b=NINE, rest=NINE)
            _pick("a")
            select_keys({"a": NINE})
            bpy.context.scene.frame_set(1)
            run_key_edit("COPY", ui_type)
            _pick("b")
            select_keys({"b": "tx"}, (1, 10) if "scaled" in name else (10,))
            _set_key()()
            bpy.ops.ed.undo_push(message="S")
            count = sum(len(keys) for keys in _all_keys().values())
            then()
            if name == "the selected keys scaled onto one time" and sum(map(len, _all_keys().values())) >= count:
                bad[(ui_type, name)] = "no keys merged"
            bpy.context.scene.frame_set(60)
            before = _all_keys()
            run_key_edit("PASTE", ui_type)
            got = {row.replace("renamed", "b") for row in _touched(before)}
            gone = name in ("the keys at frame 10 deleted", "S again, the keys from 1 to 20 deleted")
            if got != (set(own("b", NINE)) if gone else {"b.tx"}):
                bad[(ui_type, name)] = got
    assert not bad, bad


def test_set_key_on_a_character_set():
    """S with a current character set keys its members, a path that is no channel (Disable in Renders) first: none of
    them counts as picked by the user, and the curve clicked before S still does."""
    bad = {}
    keying_sets = bpy.context.scene.keying_sets
    for ui_type in EDITORS.values():
        for clicked, want in ((None, set(own("b", ALL))), ("tx", {"b.tx"})):
            channel_scene()
            character = keying_sets.new(idname="hero", name="hero")
            character.paths.add(bpy.data.objects["b"], "hide_render", index=-1)
            for axis in range(3):
                character.paths.add(bpy.data.objects["b"], "location", index=axis)
            _pick("a")
            select_keys({"a": ALL})
            bpy.context.scene.frame_set(1)
            run_key_edit("COPY", ui_type)
            _pick("b")
            select_keys({"b": clicked} if clicked else {}, (10,))
            keying_sets.active = character
            _set_key()()
            made = any(fc.data_path == "hide_render" for fc in compat.id_fcurves(bpy.data.objects["b"]))
            bpy.context.scene.frame_set(40)
            before = _all_keys()
            run_key_edit("PASTE", ui_type)
            bpy.ops.anim.keying_set_remove()        # the active one
            if not made or _touched(before) != want:
                bad[ui_type, clicked] = made, _touched(before), want
    assert not bad, bad


def test_the_next_paste_goes_where_the_last_one_went():
    """a's keys copied; the user points at a curve, pastes twice, undoes, picks another node."""
    bad = {}
    def check(step, entry, ui_type, frame, want):
        bpy.context.scene.frame_set(frame)
        before = _all_keys()
        run_key_edit("PASTE", ui_type)
        if _touched(before) != want:
            bad[(entry, cut, step)] = _touched(before), want
        bpy.ops.ed.undo_push(message=step)
    _filter(False)
    for entry, ui_type in EDITORS.items():
        for cut in (False, True):
            for clicked in ({"b": "tx"}, {"b": "ty"}, {"a": "tx"}):
                node, attr = next(iter(clicked.items()))
                if cut and node == "a":
                    continue
                where = {f"{node}.{attr}"}
                channel_scene()
                _pick("ab")
                select_keys({"a": ALL})
                bpy.context.scene.frame_set(1)
                run_key_edit("CUT" if cut else "COPY", ui_type)
                bpy.ops.ed.undo_push(message="copied")
                select_keys(clicked)
                bpy.ops.ed.undo_push(message="clicked")
                check("first", entry, ui_type, 40, where)
                check("second", entry, ui_type, 60, where)
                bpy.ops.ed.undo()
                check("after an undo", entry, ui_type, 80, where)
                for _i in range(3):                     # back to before the click
                    bpy.ops.ed.undo()
                check("the click undone", entry, ui_type, 40, set(own("a", ALL)))
                select_keys(clicked)
                check("clicked again", entry, ui_type, 60, where)
                _pick("c")
                check("c picked", entry, ui_type, 80, set(own("c", ALL)))
    _filter(True)
    assert not bad, bad


def test_a_click_on_a_pasted_key():
    """a's keys pasted onto b, then the pasted key of b's Translate Y clicked: that curve alone takes the next ones."""
    for entry, ui_type in EDITORS.items():
        channel_scene()
        _pick("a")
        select_keys({"a": ALL})
        bpy.context.scene.frame_set(1)
        run_key_edit("COPY", ui_type)
        _pick("b")
        for frame, want in ((40, own("b", ALL)), (60, {"b.ty": ""})):
            bpy.context.scene.frame_set(frame)
            before = _all_keys()
            run_key_edit("PASTE", ui_type)
            assert _touched(before) == set(want), (entry, frame, _touched(before))
            select_keys({"b": "ty"}, (40,))


def test_a_file_opened_again_gives_no_other_channel():
    """a's Translate X copied, a key of b's Rotate Y selected, the file opened again: a's Translate X takes the key."""
    for entry, ui_type in EDITORS.items():
        channel_scene()
        _pick("ab")
        select_keys({"a": "tx"})
        bpy.context.scene.frame_set(1)
        run_key_edit("COPY", ui_type)
        uid = bpy.data.objects["a"].session_uid
        select_keys({"b": "ry"})
        _reopened()
        assert bpy.data.objects["a"].session_uid != uid
        bpy.context.scene.frame_set(40)
        before = _all_keys()
        run_key_edit("PASTE", ui_type)
        assert _touched(before) == {"a.tx"}, (entry, _touched(before))


def test_one_time_copied_and_the_keys_there_set_again():
    """The keys of one time and of two channels copied, Set Key at that time: Translate X and Scale X have other values
    there, the other channels the same ones. The two channels take their keys."""
    bad = {}
    for only in (True, False):
        _filter(only)
        for entry, ui_type in EDITORS.items():
            for picked in ("a", "ab"):
                channel_scene()
                _pick(picked)
                select_keys({"a": "tx ry"}, (10,))
                bpy.context.scene.frame_set(1)
                run_key_edit("COPY", ui_type)
                _set_key(at=10)()
                bpy.context.scene.frame_set(40)
                before = _all_keys()
                run_key_edit("PASTE", ui_type)
                if _touched(before) != {"a.tx", "a.ry"}:
                    bad[(only, entry, picked)] = _touched(before)
    _filter(True)
    assert not bad, bad


def test_a_paste_touches_no_other_channel_and_no_other_node():
    """Any walk of picks, keys, clicks, drags, undos and pastes: a paste changes only copied channels of copied or
    picked nodes, or curves on which a key was selected since the copy, and always some of them, unless no node is
    picked in an editor that shows or takes only picked ones."""
    rng = random.Random(1229)
    bad = []
    for only in (True, False):
        _filter(only)
        for n in range(60):
            channel_scene()
            ui_type = rng.choice(list(EDITORS.values()))
            picked = "".join(rng.sample("abc", rng.randint(1, 3)))
            _pick(picked)
            nodes = rng.sample(picked if only else "abc", rng.randint(1, len(picked)))
            attrs = " ".join(rng.sample(ALL.split(), rng.randint(1, 4)))
            select_keys({name: attrs for name in nodes})
            bpy.context.scene.frame_set(1)
            run_key_edit(rng.choice(("COPY", "CUT")), ui_type)
            bpy.ops.ed.undo_push(message="copied")
            allowed, log, undo, frame = set(), [picked, nodes, attrs], 0, 40
            for _i in range(rng.randint(1, 8)):
                step = rng.choice(("key", "translate", "auto", "click", "drag", "empty", "pick", "undo", "paste"))
                if step == "undo" and not undo:
                    continue
                log.append(step)
                now = "".join(ob.name for ob in bpy.context.selected_objects)
                if step == "undo":
                    bpy.ops.ed.undo()
                    undo -= 1
                    continue
                frame += 20
                if step == "key":
                    _set_key(at=frame - 5)()
                elif step == "translate":
                    _set_key('TRANSLATE', frame - 5)()
                elif step == "auto" and now:
                    _auto_key(frame - 5)()
                elif step == "click" and now:
                    where = {rng.choice(now if only else "abc"): rng.choice(ALL.split())}
                    log.append(where)
                    select_keys(where)
                    allowed |= {f"{k}.{v}" for k, v in where.items()}
                elif step == "drag":
                    _edit_keys(time=rng.choice((0.0, 1.0)), value=0.5)()
                elif step == "empty":
                    select_keys({})
                elif step == "pick":
                    now = "".join(rng.sample("abc", rng.randint(0, 3)))
                    log.append(now)
                    _pick(now)
                elif step == "paste":
                    bpy.context.scene.frame_set(frame)
                    before = _all_keys()
                    run_key_edit("PASTE", ui_type)
                    may = allowed | {f"{name}.{attr}" for name in set(nodes) | set(now) for attr in attrs.split()}
                    nothing = not now and (only or ui_type == 'DOPESHEET')
                    if not _touched(before) <= may or bool(_touched(before)) == nothing:
                        bad.append((only, ui_type, log, sorted(_touched(before)), sorted(may)))
                bpy.ops.ed.undo_push(message=step)
                undo += 1
    _filter(True)
    assert not bad, (len(bad), bad[:4])


def test_the_noted_keys_are_dropped_safely():
    """A renamed, deleted or new node, another file: a paste goes to the node picked and to the keys selected there."""
    def renamed():
        bpy.data.objects["b"].name = "z"
        bpy.data.objects["z"].name = "b"

    def deleted():
        bpy.data.objects.remove(bpy.data.objects["a"])

    def new():
        ob = pn._cube("d")
        ob.keyframe_insert("location", frame=1)
    for wander in (renamed, deleted, new, _reopened):
        for entry, ui_type in EDITORS.items():
            for clicked in ({}, {"b": "ty"}):
                channel_scene()
                _pick("a")
                select_keys({"a": ALL})
                bpy.context.scene.frame_set(1)
                run_key_edit("COPY", ui_type)
                wander()
                _pick("b")
                if clicked:
                    select_keys(clicked)
                bpy.context.scene.frame_set(40)
                run_key_edit("PASTE", ui_type)
                got = {name: [t for t, _v in pn._keys(bpy.data.objects["b"], *CHANNELS[name]) or () if t >= 40]
                       for name in ALL.split()}
                want = {name: [40.0, 49.0] if not clicked or name == "ty" else [] for name in ALL.split()}
                assert got == want, (wander.__name__, entry, clicked, got)


def _grease_pencil(keys):
    """a with Translate X keys and the picked Grease Pencil object g with frames 1 and 10 and Translate keys there; the
    frames are selected, the keys when ``keys``."""
    channel_scene()
    for data in list(bpy.data.grease_pencils):
        bpy.data.grease_pencils.remove(data)
    data = bpy.data.grease_pencils.new("g")
    ob = bpy.data.objects.new("g", data)
    bpy.context.scene.collection.objects.link(ob)
    layer = data.layers.new("lines")
    for t in (1, 10):
        ob.keyframe_insert("location", frame=t)
        layer.frames.new(t).select = True
    _pick("ag")
    select_keys({"a": "tx", "g": "tx ty"} if keys else {})
    for frame in layer.frames:
        frame.select = True
    bpy.context.scene.frame_set(1)


def _frames():
    return sorted(frame.frame_number for frame in bpy.data.objects["g"].data.layers[0].frames)


def dope_edit(action, mode):
    with kr.Editor('DOPESHEET'):
        bpy.context.space_data.mode = mode
        try:
            jp._ok(bpy.ops.allset.key_edit(action=action))
        finally:
            bpy.context.space_data.mode = 'DOPESHEET'


def test_grease_pencil_frames():
    """Frames copied in a Dope Sheet are pasted, along with the keys copied; the Grease Pencil and Mask modes touch no
    key of the objects."""
    keyed = {"a.tx", "g.tx", "g.ty"}
    rows = [('DOPESHEET', "COPY", keys, between, [1, 10, 40, 49], keyed if keys else set())
            for keys in (True, False) for between in (lambda: None, _set_key())]
    rows += [('GPENCIL', "COPY", keys, between, [1, 10, 40, 49], set())
             for keys in (True, False) for between in (lambda: None, _set_key())]
    # Cut leaves the frames: a layer it empties would take none back
    rows += [('GPENCIL', "CUT", keys, lambda: None, [1, 10, 40, 49], set()) for keys in (True, False)]
    rows += [('DOPESHEET', "CUT", False, lambda: None, [1, 10, 40, 49], set()),
             ('DOPESHEET', "CUT", True, lambda: None, [1, 10, 40, 49], keyed),
             ('MASK', "COPY", True, lambda: None, [1, 10], set()), ('MASK', "CUT", True, lambda: None, [1, 10], set())]
    bad = {}
    for only in (True, False):
        _filter(only)
        for k, (ui_type, copy, keys, between, frames, curves) in enumerate(rows):
            _grease_pencil(keys)
            dope_edit(copy, ui_type)
            if _frames() != [1, 10]:
                bad[(only, k, ui_type, copy, keys, "after it")] = _frames()
            between()
            bpy.context.scene.frame_set(40)
            before = _all_keys()
            dope_edit("PASTE", ui_type)
            if _frames() != frames or _touched(before) != curves or any(
                    fc.lock for ob in bpy.data.objects for fc in compat.id_fcurves(ob)):
                bad[(only, k, ui_type, copy, keys)] = _frames(), _touched(before)
    _filter(True)
    assert not bad, bad


def test_the_other_entries_with_no_node_picked():
    """The Key menu, the Time Slider and the Channel Box work on the active object then, copy and paste alike."""
    bad = {}
    for entry in ("Key menu", "Time Slider", "Channel Box"):
        copy, paste = ENTRIES[entry]
        for picked, want in (("", "c"), ("ab", "ab")):
            _scene("abc")
            _pick(picked, "c" if not picked else None)
            bpy.context.scene.frame_set(1)
            copy()
            bpy.context.scene.frame_set(20)
            paste()
            if _new() != _own(want):
                bad[(entry, picked)] = _new()
    assert not bad, bad


def test_a_material_s_keys_go_back_onto_it_alone():
    """Two cubes with a keyed material each, all shown; the keys of one of them copied with none or that one picked."""
    bad = {}
    _filter(False)
    for entry, ui_type in EDITORS.items():
        for picked, active in (("", "b"), ("a", "a"), ("ab", "b")):
            if entry == "Dope Sheet" and not picked:
                continue                            # pastes nothing
            _scene("ab", "")
            mats = {}
            for name in "ab":
                mat = mats[name] = bpy.data.materials.new("mat_" + name)
                bpy.data.objects[name].data.materials.append(mat)
                for t in (1, 10):
                    mat.roughness = VALUE[name] / 10.0
                    mat.keyframe_insert("roughness", frame=t)
            _pick(picked, active)
            bpy.context.scene.frame_set(1)
            for name, mat in mats.items():
                for fc in compat.id_fcurves(mat):
                    fc.select = True
                    for kp in fc.keyframe_points:
                        kp.select_control_point = kp.select_left_handle = kp.select_right_handle = name == "a"
            with kr.Editor(ui_type):
                jp._ok(bpy.ops.allset.key_edit(action="COPY"))
            bpy.context.scene.frame_set(20)
            with kr.Editor(ui_type):
                jp._ok(bpy.ops.allset.key_edit(action="PASTE"))
            got = {name: [round(kp.co.y, 3) for fc in compat.id_fcurves(mat) for kp in fc.keyframe_points]
                   for name, mat in mats.items()}
            if got != {"a": [0.1] * 4, "b": [0.2] * 2}:
                bad[(entry, picked)] = got
    _filter(True)
    assert not bad, bad


def test_keys_come_back_after_any_walk_through_the_selection():
    """Pick some cubes, copy, pick others and undo at random, come back to the same cubes, paste."""
    rng = random.Random(1028)
    bad = []
    for only in (True, False):
        _filter(only)
        for n in range(40):
            _scene()
            entry = rng.choice(list(ENTRIES))
            copy, paste = ENTRIES[entry]
            names = rng.sample("abcde", rng.randint(1, 4))
            _pick(names)
            bpy.ops.ed.undo_push(message="picked")
            bpy.context.scene.frame_set(1)
            if entry in EDITORS:
                _editor("COPY", EDITORS[entry], names)
            else:
                copy()
            bpy.ops.ed.undo_push(message="copied")
            log, back = [], [sorted(names)]
            for _i in range(rng.randint(0, 6)):
                if len(back) > 1 and rng.random() < 0.4:
                    bpy.ops.ed.undo()
                    back.pop()
                    log.append("undo")
                else:
                    other = rng.sample("abcde", rng.randint(0, 5))
                    _pick(other)
                    bpy.ops.ed.undo_push(message="other")
                    back.append(sorted(other))
                    log.append("".join(other))
            if rng.random() < 0.5:
                while len(back) > 1:
                    bpy.ops.ed.undo()
                    back.pop()
                log.append("undone")
            else:
                again = rng.sample(names, len(names))
                _pick(again)
                log.append("again " + "".join(again))
            assert sorted(ob.name for ob in bpy.context.selected_objects) == sorted(names), (n, log)
            bpy.context.scene.frame_set(20)
            paste()
            if _new() != _own(names):
                bad.append((only, entry, "".join(names), log, _new()))
    _filter(True)
    assert not bad, (len(bad), bad[:4])
