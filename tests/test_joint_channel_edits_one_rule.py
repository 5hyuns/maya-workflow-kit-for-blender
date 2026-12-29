"""Editing a joint's Translate / Rotate channel through its plug acts on every bone curve the channel reads, like
Maya, where each of a joint's translateX / Y / Z and rotateX / Y / Z is one plug with one curve: on a joint whose axes
don't lie along its bone's axes one channel reads more than one bone curve (``cb_values.channel_fcurves``).
keyframe -e -tc moves the channel's keys on all of them (``key_nodes.plug_curves``), keyframe -e -vc gives the channel
the value at its key times (every bone curve it reads keyed there), and a driver on any bone curve the channel reads
makes it driven (``cb_values.joint_drivers``: the Channel Box colour, the Attribute Editor row, Break Connections).
A joint whose axes lie on the bone's (one curve per channel) is unchanged."""
from importlib import import_module

import bpy

import kit
import test_joint_channel_state_one_rule as js

cmds = js.cmds
cb = js.cb
cb_values = js.cb_values
cb_nodes = js.cb_nodes
graph_channels = import_module(kit.MODULE + ".ui.graph_channels")
compat = import_module(kit.MODULE + ".compat")

ATTRS = js.ATTRS


def _get(pb, key, frame):
    return cmds.getAttr(f"{pb.name}.{ATTRS[key]}", time=frame)


def _bent(kind):
    """A bent joint and a channel of ``kind`` reading more than one bone curve: a key at 5 on the curve it reads
    most, a key at 9 on another curve it reads."""
    pb = js._joint(js.BENT)
    key, path, main, other = js._mixed(pb, kind)
    js._key_component(pb, path, main, (5,))
    js._key_component(pb, path, other, (9,))
    return pb, key, path, main, other


def _close(a, b, tol=1e-4):
    return abs(a - b) <= tol


def test_time_change_moves_the_channel_keys_on_every_curve():
    for kind in ("LOC", "ROT"):
        pb, key, _path, _main, _other = _bent(kind)
        before = {f: _get(pb, key, f) for f in (5, 9)}
        assert cmds.keyframe(pb.name, q=True, at=ATTRS[key], tc=True) == [5.0, 9.0], kind
        assert cmds.keyframe(pb.name, e=True, at=ATTRS[key], r=True, tc=2) == 1
        assert cmds.keyframe(pb.name, q=True, at=ATTRS[key], tc=True) == [7.0, 11.0], kind
        for fc in cb_values.channel_fcurves(pb, key):
            assert all(kp.co.x in (7.0, 11.0) for kp in fc.keyframe_points), (kind, fc.array_index,
                                                                              [kp.co.x for kp in fc.keyframe_points])
        for f, v in before.items():
            assert _close(_get(pb, key, f + 2), v), (kind, f, _get(pb, key, f + 2), v)
        # absolute: one key time (the channel's key at 7, on one curve only) to 3
        assert cmds.keyframe(pb.name, e=True, at=ATTRS[key], t=(7, 7), tc=3) == 1
        assert cmds.keyframe(pb.name, q=True, at=ATTRS[key], tc=True) == [3.0, 11.0], kind
        # several key times to one time: refused, nothing moves
        try:
            cmds.keyframe(pb.name, e=True, at=ATTRS[key], tc=20)
        except RuntimeError:
            pass
        else:
            raise AssertionError("two key times moved to one")
        assert cmds.keyframe(pb.name, q=True, at=ATTRS[key], tc=True) == [3.0, 11.0], kind
    js._clean()


def test_a_move_may_not_pass_a_key_of_another_curve_of_the_channel():
    pb, key, _path, _main, _other = _bent("LOC")
    # the key at 5 (main curve only) moved past the key at 9 (other curve only): the channel's keys keep their order
    try:
        cmds.keyframe(pb.name, e=True, at=ATTRS[key], t=(5, 5), r=True, tc=6)
    except RuntimeError:
        pass
    else:
        raise AssertionError("a key moved past another key of the channel")
    assert cmds.keyframe(pb.name, q=True, at=ATTRS[key], tc=True) == [5.0, 9.0]
    js._clean()


def test_value_change_gives_the_channel_its_value_at_its_key_times():
    for kind in ("LOC", "ROT"):
        pb, key, _path, _main, _other = _bent(kind)
        others = [k for k in (("tx", "ty", "tz") if kind == "LOC" else ("rx", "ry", "rz")) if k != key]
        keep = {(k, f): _get(pb, k, f) for k in others for f in (5, 9)}
        assert cmds.keyframe(pb.name, e=True, at=ATTRS[key], vc=1.5) == 1
        for f in (5, 9):
            assert _close(_get(pb, key, f), 1.5), (kind, f, _get(pb, key, f))
        assert [round(v, 4) for v in cmds.keyframe(pb.name, q=True, at=ATTRS[key], vc=True)] == [1.5, 1.5], kind
        for (k, f), v in keep.items():
            assert _close(_get(pb, k, f), v), (kind, k, f, _get(pb, k, f), v)
        # every curve the channel reads has its keys at the channel's key times
        for fc in cb_values.channel_fcurves(pb, key):
            assert sorted(kp.co.x for kp in fc.keyframe_points) == [5.0, 9.0], (kind, fc.array_index)
        assert cmds.keyframe(pb.name, e=True, at=ATTRS[key], t=(9, 9), r=True, vc=0.5) == 1
        assert _close(_get(pb, key, 9), 2.0) and _close(_get(pb, key, 5), 1.5), kind
        # the Channel Box shows it at that time
        bpy.context.scene.frame_set(9)
        assert _close(cb.get_value(pb, key), cmds.to_internal(key, 2.0)), (kind, cb.get_value(pb, key))
    js._clean()


def test_a_driver_on_any_curve_the_channel_reads_drives_it():
    for kind in ("LOC", "ROT"):
        pb = js._joint(js.BENT)
        key, path, main, other = js._mixed(pb, kind)
        assert cb.driver(pb, key) is None and cb.row_state(pb, key) is None
        pb.driver_add(path, other)          # on a curve the channel reads, not its main one
        assert cb.driver(pb, key) is not None, kind
        assert cb.row_state(pb, key) == 'DRIVEN' == cb.channel_state(pb, key), (kind, cb.row_state(pb, key))
        assert len(cb_values.joint_drivers(pb, key)) == 1
        pb.driver_add(path, main)
        assert cb.driver(pb, key).array_index == main, "the driven key's component first"
        assert len(cb_values.joint_drivers(pb, key)) == 2
        # Break Connections: whatever feeds the channel goes, on every curve it reads
        assert cb_values.break_connection(pb, key)
        assert cb.driver(pb, key) is None and cb_values.joint_drivers(pb, key) == [], kind
        assert cb.row_state(pb, key) is None, kind
    js._clean()


def test_graph_editor_names_each_curve_by_the_channel_it_carries():
    pb, key, path, main, other = _bent("LOC")
    labels = {fc.array_index: graph_channels.attr_label(fc) for fc in cb_values.channel_fcurves(pb, key)}
    axis = ("tx", "ty", "tz").index(key)
    assert labels[main] == "Translate " + "XYZ"[axis], labels
    # the other curve carries the channel that reads it most
    owner_axis = cb_nodes.joint_curve_axis(pb, "LOC", other)
    assert cb_nodes.joint_channel_index(pb, "LOC", owner_axis) == other
    assert labels[other] == "Translate " + "XYZ"[owner_axis], labels
    js._clean()


def test_a_channel_reading_one_curve_is_unchanged():
    pb = js._joint(js.ALONG)
    ids = cb_values.joint_curve_indices(pb, "tx")
    assert len(ids) == 1, ids
    js._key_component(pb, "location", ids[0], (3, 6))
    other = next(i for i in (0, 1, 2) if i != ids[0])
    js._key_component(pb, "location", other, (4,))       # another channel's curve
    cmds.keyframe(pb.name, e=True, at="translateX", r=True, tc=1)
    assert cmds.keyframe(pb.name, q=True, at="translateX", tc=True) == [4.0, 7.0]
    fc = next(c for c in compat.id_fcurves(pb.id_data) if c.data_path.endswith("location") and c.array_index == other)
    assert [kp.co.x for kp in fc.keyframe_points] == [4.0], "another channel's curve stays"
    cmds.keyframe(pb.name, e=True, at="translateX", vc=0.25)
    assert _close(_get(pb, "tx", 4), 0.25) and _close(_get(pb, "tx", 7), 0.25)
    pb.driver_add("location", other)
    assert cb.driver(pb, "tx") is None, "a driver on another channel's curve"
    js._clean()


def test_a_locked_channel_keeps_its_keys():
    pb, key, _path, _main, _other = _bent("LOC")
    cb.set_locked(pb, key, True)
    before = {f: _get(pb, key, f) for f in (5, 9)}
    assert cmds.keyframe(pb.name, e=True, at=ATTRS[key], r=True, tc=2) == 0
    assert cmds.keyframe(pb.name, e=True, at=ATTRS[key], vc=3) == 0
    assert not cmds.keyframe(pb.name, q=True, at=ATTRS[key], tc=True), "a locked channel's keys are left out"
    cb.set_locked(pb, key, False)
    assert cmds.keyframe(pb.name, q=True, at=ATTRS[key], tc=True) == [5.0, 9.0]
    assert all(_close(_get(pb, key, f), v) for f, v in before.items())
    js._clean()
