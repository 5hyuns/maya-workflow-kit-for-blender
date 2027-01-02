"""Translate, Rotate and Scale keys copied from a joint arrive with the values the Channel Box shows for the joint,
like Maya, where each channel has its own curve and the animation clipboard holds those: Rotate 10 20 30 pastes as
10 20 30 and Translate 1 2 3 as 1 2 3, also when the joint's axes lie off its bone (a script joint chain off the
world axes, a Mirror Joints copy made with Orientation), onto an object, onto a joint whose axes lie another way and
back. Every entry that copies (Key menu, Channel Box, cutKey, Graph Editor, Dope Sheet) and every entry that pastes
(Key menu, Time Slider, Channel Box, Graph Editor, Dope Sheet)."""
import math
from importlib import import_module

import bpy

import hard_scenes as hs
import kit
import test_graph_joint_rotate_parity_one_rule as gj
import test_keys_one_rule as kr

cmds, cb, cb_nodes, key_scope = gj.cmds, gj.cb, gj.cb_nodes, gj.key_scope

KEYS = gj.KEYS                  # (10 20 30) at 1, (-40 50 70) at 10
OLD = ((1, (1.0, 2.0, 3.0)), (10, (4.0, 5.0, 6.0)))
# every channel of the table runs: attribute -> (keys copied, keys there before)
CHANNELS = {
    "rotate": (KEYS, OLD),
    "translate": (((1, (1.0, 2.0, 3.0)), (10, (-4.0, 5.5, 0.25))), ((1, (7.0, 8.0, 9.0)), (10, (6.0, 5.0, 4.0)))),
    "scale": (((1, (1.5, 2.0, 3.0)), (10, (0.5, 0.75, 1.25))), ((1, (4.0, 5.0, 6.0)), (10, (1.0, 1.0, 2.0)))),
}
ROWS = [k + a for k in "trs" for a in "xyz"]
PATHS = ("location", "rotation_euler", "scale", "rotation_quaternion")
TOL = 0.01
OFF = ("script", ((0, 6, 0), (2, 7, 0.5), (4, 7, 2)), None)
OFF_2 = ("script", ((0, 9, 0), (-1, 10, 2), (-1, 12, 1)), None)
CHAINS = {
    "along X": ("tool", ((0, 0, 0), (2, 0, 0), (4, 0, 0)), None),
    "zxy": ("tool", ((0, 3, 0), (2, 3, 0.5), (4, 3, 0)), "zxy"),
    "along -X": ("script", ((0, 0, 3), (-2, 0, 3), (-4, 0, 3)), None),
    "off axis": OFF,
    "off axis 2": OFF_2,
}
MIRRORS = {"mirror behavior": "BEHAVIOR", "mirror orientation": "ORIENTATION"}
NODES = ("object",) + tuple(CHAINS) + tuple(MIRRORS)


def _node(kind):
    """(owner object, node) of a new ``kind``, in a scene that keeps what is there."""
    if kind == "object":
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.mesh.primitive_cube_add()
        ob = bpy.context.object
        ob.name = f"cube{len(bpy.data.objects)}"
        return ob, ob
    if kind in CHAINS:
        gj.KINDS[kind] = CHAINS[kind]
        arm = gj._make(kind, clean=False)
        return arm, arm.pose.bones[1]
    gj.KINDS[kind] = ("tool", ((1, 0, 5), (3, 0.2, 5.5), (5, 0, 5)), "xyz")
    arm = gj._make(kind, clean=False)
    gj._pose(arm, arm.pose.bones[0])
    before = {b.name for b in arm.pose.bones}
    assert bpy.ops.allset.mirror_joints(plane="YZ", function=MIRRORS[kind]) == {'FINISHED'}
    gj._pose(arm)
    return arm, next(b for b in arm.pose.bones if b.name not in before and b.parent is not None)


def _curves(node, paths=("rotation_euler",)):
    paths = [p if not cb.is_bone(node) else node.path_from_id(p) for p in paths]
    return [fc for fc in cb._fcurves(node) or () if fc.data_path in paths]


def _pick_keys(node):
    for fc in _curves(node, PATHS):
        fc.select = True
        for kp in fc.keyframe_points:
            kp.select_control_point = kp.select_left_handle = kp.select_right_handle = True


def _ok(res):
    assert res == {'FINISHED'}, res


def _editor(action, ui_type):
    def run(node):
        if action == "COPY":
            _pick_keys(node)
        with kr.Editor(ui_type):
            _ok(bpy.ops.allset.key_edit(action=action))
    return run


def _cb_copy(_node):
    cb.set_selected_channels(ROWS)
    _ok(bpy.ops.allset.cb_clipboard(action="COPY"))


def _cb_paste(_node, rows=ROWS):
    cb.set_selected_channels(rows)
    _ok(bpy.ops.allset.cb_clipboard(action="PASTE"))


COPIES = {
    "Key > Copy Keys": lambda _n: _ok(bpy.ops.allset.menu_item(item="Key/Copy Keys")),
    "Channel Box Copy Selected": _cb_copy,
    "cutKey": lambda n: cmds.cutKey(n.name, at=[c + a for c in CHANNELS for a in "XYZ"], clear=False),
    "Graph Editor Copy": _editor("COPY", 'FCURVES'),
    "Dope Sheet Copy": _editor("COPY", 'DOPESHEET'),
}
PASTES = {
    "Key > Paste Keys": lambda _n: _ok(bpy.ops.allset.menu_item(item="Key/Paste Keys")),
    "Time Slider Paste": lambda _n: _ok(bpy.ops.allset.time_keys(action="PASTE")),
    "Channel Box Paste Selected": _cb_paste,
    "Graph Editor Paste": _editor("PASTE", 'FCURVES'),
    "Dope Sheet Paste": _editor("PASTE", 'DOPESHEET'),
}


def _read(node, attr, t):
    bpy.context.scene.frame_set(int(t), subframe=t % 1.0)
    return tuple(cmds.getAttr(f"{node.name}.{attr}{a}") for a in "XYZ")


def _read_curves(node, attr, t):
    """The same from the curves: a hidden object is not evaluated."""
    return tuple(cmds.getAttr(f"{node.name}.{attr}{a}", time=t) for a in "XYZ")


def _rotate(node, t):
    return _read(node, "rotate", t)


def _key_all(node, which):
    """Every channel of ``CHANNELS`` keyed: ``which`` 0 = the keys copied, 1 = the keys there before."""
    for attr, keys in CHANNELS.items():
        for t, values in keys[which]:
            whole = attr == "rotate" and node.rotation_mode == 'QUATERNION'      # one key holds Rotate X / Y / Z
            if whole:
                bpy.context.scene.frame_set(t)
            for a, v in zip("XYZ", values):
                if whole:
                    cmds.setAttr(f"{node.name}.rotate{a}", v)
                else:
                    cmds.setKeyframe(node.name, at=attr + a, t=t, v=v)
            if whole:
                cmds.setKeyframe(node.name, at="rotateX")


def _wrong(node, wanted=None, read=_read):
    """{attribute: the values at the copied keys' times} of the channels that don't show the copied keys."""
    out = {}
    for attr, (keys, _old) in (wanted or CHANNELS).items():
        got = [read(node, attr, t) for t, _v in keys]
        if not all(gj._close(g, v, TOL) for g, (_t, v) in zip(got, keys)):
            out[attr] = [tuple(round(x, 2) for x in g) for g in got]
    return out


def _unkey(node):
    fcs = cb._fcurves(node)
    for fc in _curves(node, PATHS):
        fcs.remove(fc)
    node.rotation_euler, node.scale = (0.0, 0.0, 0.0), (1.0, 1.0, 1.0)


def _run(source, copy, paste, keyed):
    """{target kind: the wrong values read after the paste, or None when all are right}."""
    gj._clean()
    owner, node = _node(source)
    targets = [(kind,) + _node(kind) for kind in NODES]
    gj._pick(owner, node)
    _key_all(node, 0)
    bpy.context.scene.frame_set(1)
    assert not _wrong(node), (source, "keyed", _wrong(node))
    COPIES[copy](node)
    out = {}
    for kind, towner, target in targets:
        gj._pick(towner, target)
        _unkey(target)
        if keyed:
            _key_all(target, 1)
            for fc in _curves(target, PATHS):      # a Dope Sheet pastes into the picked channels
                fc.select = True
        bpy.context.scene.frame_set(1)
        try:
            PASTES[paste](target)
        except (AssertionError, RuntimeError) as err:
            out[kind] = str(err)[:60]
            continue
        out[kind] = _wrong(target) or None
    return out


def _table(pairs, sources=NODES):
    """{(source, copy, paste, keyed, target): the wrong values} of every source onto every target."""
    bad = {}
    for source in sources:
        for copy, paste, keyed in pairs:
            got = _run(source, copy, paste, keyed)
            wrong = {k: v for k, v in got.items() if v is not None}
            bad.update({(source, copy, paste, keyed, k): v for k, v in wrong.items()})
    return bad


def test_every_copy_entry_gives_the_joints_values():
    bad = _table([(copy, "Key > Paste Keys", False) for copy in COPIES])
    assert not bad, bad


def test_every_paste_entry_gives_the_copied_values():
    # the Channel Box's paste adds its keys to the value there (a channel with keys), so it goes onto unkeyed nodes
    editors = ("Editor Paste", "Sheet Paste")
    bad = _table([("Graph Editor Copy" if paste.endswith(editors) else "Key > Copy Keys", paste, True)
                  for paste in PASTES if not paste.startswith("Channel Box")]
                 + [("Graph Editor Copy", "Graph Editor Paste", False), ("Dope Sheet Copy", "Dope Sheet Paste", False),
                    ("Key > Copy Keys", "Channel Box Paste Selected", False),
                    ("Channel Box Copy Selected", "Channel Box Paste Selected", False)])
    assert not bad, bad


# --- one channel, options, the motion between keys -------------------------------------------------------------------

def _pair(source, target):
    """((owner, node) of ``source`` with Rotate keys, picked; (owner, node) of ``target``)."""
    gj._clean()
    a, b = _node(source), _node(target)
    gj._pick(*a)
    gj._key(a[1].name, KEYS)
    bpy.context.scene.frame_set(1)
    return a, b


def _times(node):
    return sorted({round(kp.co.x, 3) for fc in _curves(node) for kp in fc.keyframe_points})


def _expect(node, rows):
    for t, want in rows:
        got = _rotate(node, t)
        assert gj._close(got, want, TOL), (node.name, t, got, want)


def test_one_channel_leaves_the_others():
    """Rotate X copied alone (picked in the Channel Box, or its curve's keys picked in the Graph Editor) is one
    channel, and pasted it changes Rotate X alone."""
    def cb_x(_node_):
        cb.set_selected_channels(["rx"])
        _ok(bpy.ops.allset.cb_clipboard(action="COPY"))

    def graph_x(node):
        _pick_keys(node)
        for fc in _curves(node):
            if gj.graph_channels.attr_label(fc) != "Rotate X":
                for kp in fc.keyframe_points:
                    kp.select_control_point = kp.select_left_handle = kp.select_right_handle = False
        with kr.Editor():
            _ok(bpy.ops.allset.key_edit(action="COPY"))

    def cut_x(node):
        cmds.cutKey(node.name, at="rotateX", clear=False)

    for copy in (cb_x, graph_x, cut_x):
        for source in ("object", "off axis", "mirror orientation"):
            for target in ("object", "along -X", "off axis 2", "mirror orientation"):
                for keyed in (False, True):
                    a, b = _pair(source, target)
                    copy(a[1])
                    assert [[axis for _p, _r, axis in curves] for curves in key_scope.clipboard_nodes()] == [[0]], (
                        copy.__name__, source, key_scope.clipboard_nodes())
                    gj._pick(*b)
                    if keyed:
                        gj._key(b[1].name, OLD)
                    else:
                        for a_, v in zip("XYZ", OLD[0][1]):
                            cmds.setAttr(f"{b[1].name}.rotate{a_}", v)
                    bpy.context.scene.frame_set(1)
                    PASTES["Key > Paste Keys"](b[1])
                    rest = OLD if keyed else ((1, OLD[0][1]), (10, OLD[0][1]))
                    _expect(b[1], [(t, (k[0],) + r[1:]) for (t, k), (_t, r) in zip(KEYS, rest)])
                    assert _times(b[1]) == [1, 10], (_times(b[1]), source, target)


def test_one_copied_channel_onto_picked_channels():
    """Rotate X onto the rows Rotate Y and Z: the first row takes it, the next is left out."""
    for target in ("object", "off axis 2", "mirror orientation"):
        a, b = _pair("off axis", target)
        cb.set_selected_channels(["rx"])
        _ok(bpy.ops.allset.cb_clipboard(action="COPY"))
        gj._pick(*b)
        bpy.context.scene.frame_set(1)
        cb.set_selected_channels(["ry", "rz"])
        _ok(bpy.ops.allset.cb_clipboard(action="PASTE"))
        _expect(b[1], ((1, (0.0, 10.0, 0.0)), (10, (0.0, -40.0, 0.0))))


def test_another_channel_s_keys_onto_the_selected_curve_of_a_joint():
    """An object's Translate X keys (10, -40), pasted in a key editor with the keys of a joint's Rotate Y selected: its
    Rotate Y takes the numbers, its Rotate X and Z keep theirs."""
    units = import_module(kit.MODULE + ".operators.units")
    bad = {}
    for target in NODES:
        for ui_type in ('FCURVES', 'DOPESHEET'):
            a, b = _pair("object", target)
            for t, x in ((1, 10.0), (10, -40.0)):
                a[1].location.x = x * units.maya_unit()
                a[1].keyframe_insert("location", index=0, frame=t)
            gj._pick(*b)
            gj._key(b[1].name, OLD)
            index = cb_nodes.joint_channel_index(b[1], "ROT", 1) if cb.is_bone(b[1]) else 1

            def select(name, i):
                for node in (a[1], b[1]):
                    for fc in _curves(node, PATHS):
                        on = (node is a[1]) == (name == "location") and fc.data_path.endswith(name) and (
                            fc.array_index == i)
                        for kp in fc.keyframe_points:
                            kp.select_control_point = kp.select_left_handle = kp.select_right_handle = on

            gj._pick(*a)
            select("location", 0)
            with kr.Editor(ui_type):
                _ok(bpy.ops.allset.key_edit(action="COPY"))
            gj._pick(*b)
            select("rotation_euler", index)
            bpy.context.scene.frame_set(1)
            with kr.Editor(ui_type):
                _ok(bpy.ops.allset.key_edit(action="PASTE"))
            got = [_rotate(b[1], t) for t in (1, 10)]
            if not all(gj._close(g, w, TOL) for g, w in zip(got, ((1.0, 10.0, 3.0), (4.0, -40.0, 6.0)))):
                bad[(target, ui_type)] = got
    assert not bad, bad


def test_paste_options():
    """Value offset, Insert (the keys after the paste time move right by the copied length) and Replace."""
    for target in ("object", "along -X", "off axis 2"):
        for method, offset, rows in (("Merge", 10.0, ((1, (20, 30, 40)), (10, (-30, 60, 80)))),
                                     ("Insert", 0.0, ((1, (10, 20, 30)), (10, (-40, 50, 70)), (19, (4, 5, 6)))),
                                     ("Replace", 0.0, KEYS)):
            a, b = _pair("off axis", target)
            key_scope.copy_scope(bpy.context, key_scope.KeyScope())
            gj._pick(*b)
            gj._key(b[1].name, OLD)
            bpy.context.scene.frame_set(1)
            assert key_scope.paste_scope(bpy.context, method=method, value_offset=offset) == 6
            _expect(b[1], rows)
            assert _times(b[1]) == [t for t, _v in rows], (target, method, _times(b[1]))


def test_the_motion_between_the_keys_goes_along():
    """The pasted tangents follow the joint's turn: halfway, the object's Rotate is close to the joint's."""
    for source, target in (("off axis", "object"), ("object", "off axis"), ("mirror orientation", "along X"),
                           ("off axis", "off axis 2")):
        a, b = _pair(source, target)
        key_scope.copy_scope(bpy.context, key_scope.KeyScope())
        gj._pick(*b)
        key_scope.paste_scope(bpy.context)
        for t in (3, 5, 7.5):
            got, want = _rotate(b[1], t), _rotate(a[1], t)
            assert gj._close(got, want, 6.0), (source, target, t, got, want)


def test_the_motion_stays_exact_onto_a_like_node():
    """Onto a node whose curves hold its channels the same way the whole motion arrives, not the keys alone."""
    for source, quaternion in (("off axis", False), ("off axis", True), ("along X", True), ("object", True)):
        a, b = _pair(source, source)
        for _owner, node in (a, b) if quaternion else ():
            _unkey(node)
            node.rotation_mode = 'QUATERNION'
        gj._pick(*a)
        _key_all(a[1], 0)
        key_scope.copy_scope(bpy.context, key_scope.KeyScope())
        gj._pick(*b)
        bpy.context.scene.frame_set(1)
        key_scope.paste_scope(bpy.context)
        for t in (3, 5, 7.5):
            for attr in CHANNELS:
                got, want = _read(b[1], attr, t), _read(a[1], attr, t)
                assert gj._close(got, want, TOL), (source, quaternion, attr, t, got, want)


def test_a_locked_channel_and_the_scene_stay():
    """A Rotate X locked in the Channel Box takes nothing from the Channel Box's and the key editors' paste, Rotate Y
    and Z do; no paste leaves an action behind; a paste onto the joint itself changes nothing."""
    for target in ("object", "along -X", "off axis"):
        for name in ("key editor", "Channel Box"):
            _a, b = _pair("off axis 2", target)
            key_scope.copy_scope(bpy.context, key_scope.KeyScope())
            gj._pick(*b)
            gj._key(b[1].name, OLD)
            cmds.setAttr(b[1].name + ".rotateX", lock=True)
            bpy.context.scene.frame_set(1)
            count = len(bpy.data.actions)
            if name == "Channel Box":           # its keys start at the value there
                _cb_paste(b[1], ["rx", "ry", "rz"])
                rows = ((1, (1.0, 2.0, 3.0)), (10, (4.0, 32.0, 43.0)))
            else:
                assert key_scope.paste_scope(bpy.context, edit='CHANNEL') == 4, target
                rows = ((1, (1.0, 20.0, 30.0)), (10, (4.0, 50.0, 70.0)))
            assert len(bpy.data.actions) == count, (target, name)
            _expect(b[1], rows)

    gj._clean()
    owner, node = _node("off axis")
    gj._pick(owner, node)
    gj._key(node.name, KEYS)
    bpy.context.scene.frame_set(1)
    key_scope.copy_scope(bpy.context, key_scope.KeyScope())
    before = [[tuple(kp.co) for kp in fc.keyframe_points] for fc in _curves(node)]
    key_scope.paste_scope(bpy.context)
    after = [[tuple(kp.co) for kp in fc.keyframe_points] for fc in _curves(node)]
    assert all(abs(x - y) < 1e-4 for f, g in zip(before, after) for k, m in zip(f, g) for x, y in zip(k, m)), (
        before, after)


def _up(_a, b):
    up = bpy.data.objects.new("up", None)
    bpy.context.scene.collection.objects.link(up)
    up.rotation_euler = (0.4, 0.2, 0.1)
    b[0].parent = up


def _rotate_order(a, b):
    for _owner, node in (a, b):
        cmds.setAttr(node.name + ".rotateOrder", 2)


def _moved_pivot(_a, b):
    b[0].delta_location = (1.0, 2.0, 0.0)


def _quaternion(*ends):
    def make(a, b):
        for i in ends:
            (a, b)[i][1].rotation_mode = 'QUATERNION'
    return make


def _constrained(_a, b):
    goal = bpy.data.objects.new("goal", None)
    bpy.context.scene.collection.objects.link(goal)
    goal.location, goal.rotation_euler = (3.0, 1.0, 2.0), (0.3, 0.5, 0.7)
    for kind in ('COPY_LOCATION', 'COPY_ROTATION'):
        b[1].constraints.new(kind).target = goal


def _nothing(_a, _b):
    pass


# scene -> (what it does to the two (owner, node), length unit scale or None = metres)
HARD = {
    "a parent": (_up, None),
    "Rotate Order zxy": (_rotate_order, None),
    "a moved pivot": (_moved_pivot, None),
    "quaternion source": (_quaternion(0), None),
    "quaternion target": (_quaternion(1), None),
    "quaternion both": (_quaternion(0, 1), None),
    "a constraint on the target": (_constrained, None),
    "centimetres, one unit a metre": (_nothing, 1.0),
    "centimetres, one unit a centimetre": (_nothing, 0.01),
}
HARD_PAIRS = (("off axis", "object"), ("object", "off axis"), ("zxy", "along -X"), ("mirror orientation", "off axis 2"),
              ("off axis", "off axis"), ("object", "object"))


# paste entry -> the copy entry it goes with
COPY_FOR = {"Graph Editor Paste": "Graph Editor Copy",
            "Dope Sheet Paste": "Dope Sheet Copy"}


def _hard(scene, source, target, paste):
    make, scale = HARD[scene]
    gj._clean()
    us = bpy.context.scene.unit_settings
    keep = us.system, us.scale_length, us.length_unit
    try:
        if scale is not None:
            us.system, us.scale_length, us.length_unit = 'METRIC', scale, 'CENTIMETERS'
        a, b = _node(source), _node(target)
        make(a, b)
        gj._pick(*a)
        _key_all(a[1], 0)
        bpy.context.scene.frame_set(1)
        assert not _wrong(a[1]), (scene, source, "keyed", _wrong(a[1]))
        COPIES[COPY_FOR.get(paste, "Key > Copy Keys")](a[1])
        gj._pick(*b)
        if not paste.startswith("Channel Box"):         # it joins the keys to the value there
            _key_all(b[1], 1)
        for fc in _curves(b[1], PATHS):
            fc.select = True
        bpy.context.scene.frame_set(1)
        try:
            PASTES[paste](b[1])
        except (AssertionError, RuntimeError) as err:
            return str(err)[:80]
        for con in b[1].constraints:        # the values under it
            con.mute = True
        return _wrong(b[1])
    finally:
        us.system, us.scale_length, us.length_unit = keep


def test_hard_scenes():
    """The same values arrive with a parent, a moved pivot, a Rotate Order, Quaternion rotation, a constraint on the
    target, in a scene in centimetres."""
    bad = {}
    for scene in HARD:
        for source, target in HARD_PAIRS:
            for paste in PASTES:
                wrong = _hard(scene, source, target, paste)
                if wrong:
                    bad[(scene, source, target, paste)] = wrong
    assert not bad, bad


def test_a_hidden_object_among_the_targets():
    """A hidden object picked with a shown one takes the keys too."""
    for paste in PASTES:
        gj._clean()
        a, b, c = _node("off axis"), _node("object"), _node("object")
        gj._pick(*a)
        _key_all(a[1], 0)
        bpy.context.scene.frame_set(1)
        COPIES[COPY_FOR.get(paste, "Key > Copy Keys")](a[1])
        bpy.ops.object.mode_set(mode='OBJECT')
        hs.pick(b[0], c[0])
        cmds.setAttr(b[0].name + ".v", 0)
        bpy.context.scene.frame_set(1)
        PASTES[paste](c[1])
        for _owner, node in (b, c):
            assert not _wrong(node, read=_read_curves), (paste, node.name, _wrong(node, read=_read_curves))


# paste entry -> a channel locked in the Channel Box takes the keys: one that has keys, one without
LOCKED = {
    "Key > Paste Keys": (True, False),
    "Time Slider Paste": (True, False),
    "Channel Box Paste Selected": (False, False),
    "Graph Editor Paste": (False, False),
    "Dope Sheet Paste": (False, False),
}
# entries that follow the rule of another one
FOLLOWS = {"Dope Sheet Paste": "the Graph Editor's, for a locked channel, an animation layer and a node "
                               "without curves"}


def test_a_locked_channel_is_one_rule_for_every_node():
    """Whatever curves hold its channels, a node's locked Rotate X and Translate X take a paste or don't by the entry
    alone; the channels next to them always do."""
    bad = {}
    for target in ("object", "along X", "off axis"):
        for paste, takes in LOCKED.items():
            for keyed, want in zip((True, False), takes):
                gj._clean()
                a, b = _node("zxy"), _node(target)
                gj._pick(*a)
                _key_all(a[1], 0)
                bpy.context.scene.frame_set(1)
                COPIES[COPY_FOR.get(paste, "Key > Copy Keys")](a[1])
                gj._pick(*b)
                if keyed:
                    _key_all(b[1], 1)
                for fc in _curves(b[1], PATHS):
                    fc.select = True
                for attr in ("rotateX", "translateX"):
                    cmds.setAttr(f"{b[1].name}.{attr}", lock=True)
                before = [_read(b[1], attr, 10) for attr in ("rotate", "translate")]
                bpy.context.scene.frame_set(1)
                PASTES[paste](b[1])
                after = [_read(b[1], attr, 10) for attr in ("rotate", "translate")]
                got = [[abs(x - y) > TOL for x, y in zip(u, v)] for u, v in zip(before, after)]
                if got != [[want, True, True]] * 2:
                    bad[(target, paste, keyed)] = got
    assert not bad, bad
    assert set(FOLLOWS) < set(LOCKED) == set(PASTES)


# the shown values with the copied keys on an additive layer over ``CHANNELS``' keys there before: added, Scale
# multiplied; on an override layer the copied keys' own
ADDED = {
    "rotate": (((1, (11.0, 22.0, 33.0)), (10, (-36.0, 55.0, 76.0))), None),
    "translate": (((1, (8.0, 10.0, 12.0)), (10, (2.0, 10.5, 4.25))), None),
    "scale": (((1, (6.0, 10.0, 18.0)), (10, (0.5, 0.75, 2.5))), None),
}
# target: a turn that three curves hold together does not add up on them as Rotate X / Y / Z do
OPEN_LAYER = {"off axis": "rotate"}


def test_a_selected_animation_layer_takes_the_keys():
    """The keys go to the selected animation layer with their own numbers, also when the node has no curve there yet;
    a key editor's paste goes to BaseAnimation when only that has a curve. Nodes with keys on BaseAnimation."""
    bad = {}
    for override in (False, True):
        for source, target in (("off axis", "object"), ("object", "object"), ("object", "zxy"), ("zxy", "along -X"),
                               ("object", "off axis")):
            for paste in PASTES:
                b = _layered(source, target, paste, True, override)
                base = paste in ("Graph Editor Paste", "Dope Sheet Paste")
                wrong = _wrong(b, CHANNELS if override or base else ADDED)
                if not override and not base and target in OPEN_LAYER:
                    wrong.pop(OPEN_LAYER[target], None)
                if wrong or _layer_keyed(b) == base:
                    bad[(override, source, target, paste)] = wrong, _layer_keyed(b)
    bpy.context.scene.allset_anim_layers.clear()
    assert not bad, bad


def test_a_selected_animation_layer_of_a_node_without_keys():
    """Every paste makes the curves on the selected layer."""
    bad = {}
    for source, target in (("off axis", "object"), ("object", "object"), ("object", "zxy"), ("object", "off axis")):
        for paste in PASTES:
            b = _layered(source, target, paste, False, True)
            if _wrong(b) or not _layer_keyed(b):
                bad[(source, target, paste)] = _wrong(b), _layer_keyed(b)
    bpy.context.scene.allset_anim_layers.clear()
    assert not bad, bad


def _layer_keyed(node):
    return bool(hs.al.layer_curves(node.id_data, "AnimLayer1"))


def _layered(source, target, paste, keyed, override):
    """The target node after ``paste`` with AnimLayer1 selected; ``keyed``: with keys on BaseAnimation."""
    gj._clean()
    scene = bpy.context.scene
    scene.allset_anim_layers.clear()
    a, b = _node(source), _node(target)
    gj._pick(*a)
    _key_all(a[1], 0)
    scene.frame_set(1)
    COPIES[COPY_FOR.get(paste, "Key > Copy Keys")](a[1])
    gj._pick(*b)
    if keyed:
        _key_all(b[1], 1)
    assert bpy.ops.allset.anim_layer_create(from_selected=True) == {'FINISHED'}
    scene.allset_anim_layers["AnimLayer1"].override = override
    scene.allset_anim_layer_index = [e.name for e in scene.allset_anim_layers].index("AnimLayer1")
    hs.al.sync(scene)
    scene.frame_set(1)
    PASTES[paste](b[1])
    return b[1]


# copied channels -> (rows picked, value at the paste time per row; None = the row takes nothing). Rotate is keyed
# before Translate; the copied values are Translate 1 2 3, Rotate 11 12 13, Scale 21 22 23
T, R, S = ("tx", "ty", "tz"), ("rx", "ry", "rz"), ("sx", "sy", "sz")
ROW_ORDER = (
    (T + R, T + R, (1, 2, 3, 11, 12, 13)),
    (T + R, R, (11, 12, 13)),
    (T + R, ("ry",), (12,)),
    (T + R, S, (1, 2, 3)),
    (R, T, (11, 12, 13)),
    (R, T + R, (11, 12, 13, 11, 12, 13)),
    (("tx", "rx"), T, (1, 1, 11)),
    (("ty", "tz"), T, (2, 2, 3)),
    (("tx", "rx"), S, (1, 11, None)),
    (("rx",), T, (11, None, 11)),
    (S, T + R, (21, 22, 23, None, 21, 22)),
)
# not covered: a row with its own copied channel right after the copied channels ran out (tz and rx onto all six)


def test_picked_rows_take_the_channel_of_their_name_then_the_others_in_order():
    value = dict(zip(R + T + S, (11, 12, 13, 1, 2, 3, 21, 22, 23)))
    bad = {}
    for copied, rows, want in ROW_ORDER:
        gj._clean()
        a, b = _node("object"), _node("object")
        gj._pick(*a)
        for key in value:
            if key in copied:
                cmds.setKeyframe(a[1].name, at=key, t=1, v=value[key])
        COPIES["Key > Copy Keys"](a[1])
        gj._pick(*b)
        _cb_paste(b[1], list(rows))
        got = [None if cb.fcurve(b[1], key) is None else round(cmds.getAttr(f"{b[1].name}.{key}"), 3) for key in rows]
        if got != list(want):
            bad[(copied, rows)] = got
    assert not bad, bad


def test_paste_selected_with_no_row_picked_does_nothing():
    for keyed in (False, True):
        a, b = _pair("off axis", "object")
        COPIES["Key > Copy Keys"](a[1])
        gj._pick(*b)
        if keyed:
            _key_all(b[1], 1)
        cb.set_selected_channels([])
        assert bpy.ops.allset.cb_clipboard(action="PASTE") == {'CANCELLED'}
        assert [len(fc.keyframe_points) for fc in _curves(b[1], PATHS)] == [2] * 9 * keyed
