"""The script command keyframe -edit on a Quaternion or Axis Angle node: its Rotate X / Y / Z are one rotation on four
curves. A time change of any of its Rotate channels moves the keys of all four, so the turn between the keys stays as
it is, and moves them once however many Rotate channels the command takes. A value change is written once too.
Every line here is the kit's own rule."""

import bpy

import hard_scenes as hs

cmds, cb = hs.cmds, hs.cb

# Rotate at 1, 10 and 19
TURNS = ((0.0, 0.0, 0.0), (90.0, 0.0, 0.0), (0.0, 60.0, 30.0))


def _keyed(mode, scene=hs.plain, name="pCube1", more=()):
    """Scene ``scene`` with node ``name`` in rotation ``mode``, its Rotate keyed at 1, 10 and 19 (``TURNS``)."""
    hs.build(scene)
    arm = next((ob for ob in bpy.data.objects if ob.type == 'ARMATURE'), None)
    node = bpy.data.objects.get(name) or arm.pose.bones[name]
    node.rotation_mode = mode
    for frame, turn in zip((1, 10, 19), TURNS):
        bpy.context.scene.frame_set(frame)
        cmds.setAttr(name + ".rotate", *turn)
        cmds.setKeyframe(name, at="rotate")
    for attr in more:
        cmds.setAttr(f"{name}.{attr}", l=True)
    return node


def _curves(action=None):
    """[(time, value)] of the four rotation curves (of the Action named ``action``)."""
    out = [[(round(k[0], 3), round(k[1], 4)) for k in keys] for name, keys in sorted(hs.curves(handles=False).items())
           if "rotation_" in name and (action is None or name.startswith(action + "|"))]
    assert len(out) == 4, sorted(hs.curves())
    return out


def _times(action=None):
    return [[k[0] for k in keys] for keys in _curves(action)]


def _turn_at(name, frame):
    bpy.context.scene.frame_set(int(frame))
    return [round(v, 2) for v in cmds.getAttr(name + ".rotate")[0]]


# entry -> (run, the number returned, the times of all four curves afterwards)
TIMES = {
    "-r -tc 5": (lambda n: cmds.keyframe(n, e=True, r=True, tc=5), 3, [6.0, 15.0, 24.0]),
    "-r -tc 5, the selection": (lambda n: cmds.keyframe(e=True, r=True, tc=5), 3, [6.0, 15.0, 24.0]),
    # 9 is the space between the keys: a second move would take the keys along that the first one put there
    "-r -tc 9": (lambda n: cmds.keyframe(n, e=True, r=True, tc=9), 3, [10.0, 19.0, 28.0]),
    "-r -tc -9 -at rotate": (lambda n: cmds.keyframe(n, e=True, r=True, tc=-9, at="rotate"), 3, [-8.0, 1.0, 10.0]),
    "-r -tc 5 -at rx": (lambda n: cmds.keyframe(n, e=True, r=True, tc=5, at="rx"), 1, [6.0, 15.0, 24.0]),
    "-r -tc 5 .ry": (lambda n: cmds.keyframe(n + ".ry", e=True, r=True, tc=5), 1, [6.0, 15.0, 24.0]),
    "-r -tc 5 .rz": (lambda n: cmds.keyframe(n + ".rz", e=True, r=True, tc=5), 1, [6.0, 15.0, 24.0]),
    "-r -tc 4 -time 10": (lambda n: cmds.keyframe(n, e=True, r=True, tc=4, t=(10, 10)), 3, [1.0, 14.0, 19.0]),
    "-a -tc 12 -time 10": (lambda n: cmds.keyframe(n, e=True, a=True, tc=12, t=(10, 10)), 3, [1.0, 12.0, 19.0]),
}
NODES = {
    "a Quaternion cube": ('QUATERNION', hs.plain, "pCube1"),
    "an Axis Angle cube": ('AXIS_ANGLE', hs.plain, "pCube1"),
    "a Quaternion joint": ('QUATERNION', hs.joint_child, "joint2"),
}


def test_a_time_change_moves_all_four_curves_once():
    bad = []
    for label, (mode, scene, name) in NODES.items():
        for entry, (run, count, times) in TIMES.items():
            _keyed(mode, scene, name)
            values = [[k[1] for k in keys] for keys in _curves()]
            got = run(name)
            if got != count or _times() != [times] * 4 or [[k[1] for k in keys] for keys in _curves()] != values:
                bad.append((label, entry, got, _times()))
    hs.reset()
    assert not bad, bad


def test_the_rotation_between_the_keys_goes_along():
    """Five frames later the node turns through the same rotations: 52.87 0 0 at 6 before, at 11 after."""
    _keyed('QUATERNION')
    assert _turn_at("pCube1", 6) == [52.87, 0.0, 0.0], _turn_at("pCube1", 6)
    before = [_turn_at("pCube1", f) for f in (1, 6, 10, 14, 19)]
    cmds.keyframe("pCube1", e=True, r=True, tc=5)
    assert _turn_at("pCube1", 11) == [52.87, 0.0, 0.0], _turn_at("pCube1", 11)
    after = [_turn_at("pCube1", f) for f in (6, 11, 15, 19, 24)]
    hs.reset()
    assert after == before, (before, after)


def test_a_move_past_another_key_changes_no_curve():
    _keyed('QUATERNION')
    before = _curves()
    try:
        cmds.keyframe("pCube1", e=True, r=True, tc=12, t=(1, 1))
        raise AssertionError("the key at 1 passed the key at 10")
    except RuntimeError as error:
        assert str(error) == "Cannot move keys", error
    after = _curves()
    hs.reset()
    assert after == before, after


def test_a_locked_rotate_channel():
    """Rotate X locked: naming it moves nothing; the node named moves the turn with Rotate Y and Z (2). All three
    locked: nothing moves."""
    kept, later = [[1.0, 10.0, 19.0]] * 4, [[6.0, 15.0, 24.0]] * 4
    bad = []
    for lock, target, want, times in ((("rx",), "pCube1.rx", 0, kept), (("rx",), "pCube1", 2, later),
                                      (("rx", "ry", "rz"), "pCube1", 0, kept)):
        _keyed('QUATERNION', more=lock)
        got = cmds.keyframe(target, e=True, r=True, tc=5)
        if got != want or _times() != times:
            bad.append((lock, target, got, _times()))
    hs.reset()
    assert not bad, bad


def test_a_value_change_is_written_once():
    """The kit's own rule for -valueChange in degrees on such a rotation: it goes on the first curve alone, as one
    Rotate channel named does, and once however many Rotate channels the command takes: 1 0.7071 0.8365 with 30 degrees
    (0.5236) more."""
    want = [1.5236, 1.2307, 1.3601]
    bad = []
    for entry, run, times in (
            ("-r -vc 30", lambda: cmds.keyframe("pCube1", e=True, r=True, vc=30), [1.0, 10.0, 19.0]),
            ("-r -vc 30 -at rx", lambda: cmds.keyframe("pCube1", e=True, r=True, vc=30, at="rx"), [1.0, 10.0, 19.0]),
            ("-r -tc 5 -vc 30", lambda: cmds.keyframe("pCube1", e=True, r=True, tc=5, vc=30), [6.0, 15.0, 24.0])):
        _keyed('QUATERNION')
        rest = [[k[1] for k in keys] for keys in _curves()[1:]]
        run()
        got = [[k[1] for k in keys] for keys in _curves()]
        if any(abs(g - w) > 2e-4 for g, w in zip(got[0], want)) or got[1:] != rest or _times() != [times] * 4:
            bad.append((entry, got, _times()))
    hs.reset()
    assert not bad, bad


def test_on_a_selected_animation_layer_the_layer_s_curves_move():
    """The cube in AnimLayer1 with Rotate keyed there: the four curves of the layer move; with the layer locked
    keyframe has no BaseAnimation rotation to edit and moves nothing."""
    _keyed('QUATERNION', hs.layer)
    got = cmds.keyframe("pCube1", e=True, r=True, tc=5, at="rotate")
    moved = _times("AnimLayer1_pCube1")
    _keyed('QUATERNION', hs.layer)
    bpy.context.scene.allset_anim_layers["AnimLayer1"].lock = True
    locked = cmds.keyframe("pCube1", e=True, r=True, tc=5, at="rotate")
    kept = _times("AnimLayer1_pCube1")
    hs.reset()
    assert (got, moved) == (3, [[6.0, 15.0, 24.0]] * 4), (got, moved)
    assert (locked, kept) == (0, [[1.0, 10.0, 19.0]] * 4), (locked, kept)


# The hard scenes the rule runs in are plain, layer and joint_child, each with a Quaternion node. The others:
SCENES_NOT_USED = {
    "quaternion": "the plain cube above in a Quaternion rotation is this scene, with its Rotate keyed",
    "hidden": "which nodes keyframe takes is checked by test_hard_scenes_cut_keys_one_rule.py",
    "active_out": "as hidden", "several": "as hidden",
    "nonkeyable": "as hidden: which channels keyframe takes is checked there (FLAGGED_MORE has a Quaternion node)",
    "pivot": "key times do not depend on the pivot", "parent": "key times do not depend on the parent",
    "constraint": "key times do not depend on a constraint", "locked": "the lock test above locks Rotate channels",
    "centimetres": "rotations and times have no length unit", "centimetre_units": "as centimetres",
    "layer_base": "with BaseAnimation selected the node's curves are those of the plain cube",
    "joint_root": "a joint's Quaternion rotation is on four curves on every joint", "joint_posed": "as joint_root",
    "skeleton_object": "the skeleton object is an object like the cube",
    "skeleton_edit": "skeleton Edit mode changes how joints are picked, not their curves",
}


def test_the_hard_scenes_left_out_are_named():
    assert set(SCENES_NOT_USED) | {"plain", "layer", "joint_child"} == {make.__name__ for make in hs.SCENES}
