"""Moving keys in time follows one rule from Nudge Keys, the Time Slider and Graph Editor drags and the script command
keyframe -timeChange, like Maya: a dragged key replaces the key it lands on, Nudge Keys and keyframe -timeChange keep
both keys (the moved one just beside the other) and refuses to pass a key unless -option over; a locked channel keeps its
keys; the keys take Maya's tangent shapes again after the move."""

from importlib import import_module

import bpy

import kit
from test_key_rules_one_rule import (_fresh, _graph_nudge, _lock_channel, _slider_drag, _slider_nudge, _channel_box,
                                     START)
from test_keys_one_rule import Editor, _fc, _keys, _pick

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
insert = import_module(kit.MODULE + ".operators.key_insert")
move = import_module(kit.MODULE + ".operators.graph_move")
maya_tangents = import_module(kit.MODULE + ".operators.maya_tangents")


def _graph_drag(ob, dt):
    _pick(ob, (10,))
    with Editor():
        keys = move.KeySet(bpy.context)
        if keys:
            keys.apply(dt, 0.0, True)
            keys.finish()


def _graph_nudge_by(ob, dx):
    _pick(ob, (10,))
    with Editor():
        insert.nudge(bpy.context, dx)


def _slider_nudge_by(_ob, dx):
    bpy.context.scene.frame_set(10)
    insert.nudge(bpy.context, dx)


def _cmds(ob, **kw):
    return cmds.keyframe(ob.name + ".tx", e=True, t=(10, 10), **kw)


def test_a_key_moved_onto_another_key():
    """A drag replaces the key at the time it lands on; Nudge Keys and keyframe -timeChange keep both keys, the moved
    one just beside the other (Maya keyframe -option over)."""
    ob = _fresh()
    _graph_drag(ob, 10.0)
    assert _keys(ob) == [(1, 0), (20, 5)], ("graph drag", _keys(ob))
    for name, run in (("graph nudge", lambda ob: _graph_nudge_by(ob, 10)),
                      ("time slider nudge", lambda ob: _slider_nudge_by(ob, 10))):
        ob = _fresh()
        run(ob)
        got = _keys(ob)
        assert len(got) == 3 and got[0] == (1, 0) and got[2] == (20, 8), (name, got)
        assert got[1][1] == 5 and 19.95 < got[1][0] < 20, (name, got)
    for kw in ({"tc": 20}, {"r": True, "tc": 10}, {"tc": 20, "o": "over"}):
        ob = _fresh()
        assert _cmds(ob, **kw) == 1, kw
        got = _keys(ob)
        assert len(got) == 3 and got[0] == (1, 0) and got[2] == (20, 8), (kw, got)
        assert got[1][1] == 5 and 19.95 < got[1][0] < 20, (kw, got)


def test_keyframe_time_change_keeps_the_key_order():
    """Without -option over a key may not pass another one: nothing moves and the command fails, like Maya; with
    over it passes. Several keys moved to one absolute time fail too."""
    for kw in ({"tc": 25}, {"r": True, "tc": -15}):
        ob = _fresh()
        try:
            _cmds(ob, **kw)
        except RuntimeError as e:
            assert "Cannot move keys" in str(e), e
        else:
            raise AssertionError(f"{kw}: moved past a key")
        assert _keys(ob) == START, (kw, _keys(ob))
    ob = _fresh()
    assert _cmds(ob, tc=25, o="over") == 1
    assert _keys(ob) == [(1, 0), (20, 8), (25, 5)], _keys(ob)
    ob = _fresh()
    try:
        cmds.keyframe(ob.name + ".tx", e=True, t=(10, 20), tc=50)
    except RuntimeError:
        pass
    else:
        raise AssertionError("two keys moved to one time")
    assert _keys(ob) == START, _keys(ob)


def test_a_locked_channel_keeps_its_keys():
    """keyframe -e leaves a channel locked in the Channel Box (as the Time Slider drag does) and a Lock Channel curve
    (as every entry does) alone and counts no curve."""
    for lock in (_channel_box, _lock_channel):
        ob = _fresh()
        lock(ob)
        assert _cmds(ob, r=True, tc=3) == 0, lock.__name__
        assert _cmds(ob, vc=2) == 0, lock.__name__
        assert _keys(ob) == START, (lock.__name__, _keys(ob))
        ob = _fresh()
        lock(ob)
        _slider_drag(ob)
        assert _keys(ob) == START, (lock.__name__, "time slider drag", _keys(ob))
    for edit in (_graph_nudge, _slider_nudge, lambda ob: _graph_drag(ob, 3.0)):
        ob = _fresh()
        _lock_channel(ob)
        edit(ob)
        assert _keys(ob) == START, ("lock channel", _keys(ob))


def _handles(ob):
    return [(round(kp.handle_left.x, 4), round(kp.handle_left.y, 4), round(kp.handle_right.x, 4),
             round(kp.handle_right.y, 4)) for kp in _fc(ob).keyframe_points]


def test_moved_keys_take_maya_tangents():
    """keyframe -timeChange and Nudge Keys leave the same curve: Maya's tangent shapes for the keys' new times."""
    ob = _fresh()
    assert _cmds(ob, r=True, tc=3) == 1
    assert _keys(ob) == [(1, 0), (13, 5), (20, 8)], _keys(ob)
    assert maya_tangents.apply(_fc(ob)) == 0, "keyframe -timeChange left Blender's handles"
    by_cmds = _handles(ob)
    ob = _fresh()
    _graph_nudge_by(ob, 3)
    assert _keys(ob) == [(1, 0), (13, 5), (20, 8)], _keys(ob)
    assert maya_tangents.apply(_fc(ob)) == 0, "Nudge Keys left Blender's handles"
    assert _handles(ob) == by_cmds, (_handles(ob), by_cmds)
