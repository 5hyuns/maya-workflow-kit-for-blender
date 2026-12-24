"""A joint's Translate / Rotate channel is keyed, animated or not by every bone curve it reads, like Maya, where each
of a joint's translateX / Y / Z and rotateX / Y / Z is one plug with one curve: on a joint whose axes don't lie along
its bone's axes one channel reads more than one bone curve (``cb_values.channel_fcurves``), and a key on any of them
makes the channel keyed on that frame. The Channel Box row colour, the row state held while a move runs, Set Key on
Animated, Auto Key, keyframe -q and getAttr -time agree. A joint whose axes lie on the bone's (one curve per channel)
is unchanged."""
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
cb_values = import_module(kit.MODULE + ".ui.cb_values")
cb_nodes = import_module(kit.MODULE + ".ui.cb_nodes")
time_keys = import_module(kit.MODULE + ".operators.time_keys")
mj = import_module(kit.MODULE + ".ui.maya_joints")

BENT = [(1, 2, 3), (1, 5, 3), (1, 8, 5)]       # joint2's bone runs off the world axes; its Translate / Rotate don't
ALONG = [(0, 0, 0), (2, 0, 0)]                 # joint2's Translate X reads one bone curve


def _clean():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.scene.allset_auto_key = False
    for coll in (bpy.data.objects, bpy.data.armatures, bpy.data.actions):
        for idb in list(coll):
            coll.remove(idb)
    bpy.context.scene.frame_set(1)
    cb.set_selected_channels([])
    cmds.select(clear=True)


def _joint(points):
    _clean()
    for p in points:
        cmds.joint(p=p)
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    for o in bpy.context.scene.objects:
        o.select_set(o == arm)
    bpy.context.view_layer.objects.active = arm
    if bpy.context.mode != 'POSE':
        bpy.ops.object.mode_set(mode='POSE')
    pb = arm.pose.bones[1]
    for b in arm.pose.bones:
        cb.set_bone_selected(b, b == pb)
    arm.data.bones.active = pb.bone
    return pb


def _mixed(pb, kind):
    """(channel key, bone path, the component the channel reads most, another component it reads) of a channel of
    ``pb`` that reads more than one bone curve."""
    for axis, key in enumerate({"LOC": ("tx", "ty", "tz"), "ROT": ("rx", "ry", "rz")}[kind]):
        ids = cb_values.joint_curve_indices(pb, key)
        if ids and len(ids) > 1:
            main = cb_nodes.joint_channel_index(pb, kind, axis)
            return key, cb_values.joint_curve_path(key), main, next(i for i in ids if i != main)
    raise AssertionError(f"no {kind} channel of {pb.name} reads more than one bone curve")


def _key_component(pb, path, index, frames):
    for f in frames:
        assert pb.keyframe_insert(path, index=index, frame=f)


def _held_state(pb, key):
    """The row state the Channel Box draws while a move runs (found once, then held)."""
    real = mj.transforming
    mj.transforming = lambda: True
    cb._held_states.clear()
    try:
        cb._holding[0] = True
        return cb.row_state(pb, key), cb.row_state(pb, key)
    finally:
        cb._holding[0] = False
        cb._held_states.clear()
        mj.transforming = real


ATTRS = {"tx": "translateX", "ty": "translateY", "tz": "translateZ",
         "rx": "rotateX", "ry": "rotateY", "rz": "rotateZ"}


def _states(pb, key):
    """What every entry says of channel ``key`` at the current frame."""
    held = _held_state(pb, key)
    assert held[0] == held[1], held
    frame = bpy.context.scene.frame_current
    count = cmds.keyframe(pb.name, q=True, at=ATTRS[key], t=(frame, frame), kc=True)
    return {
        "Channel Box row": cb.row_state(pb, key),
        "Channel Box row while moving": held[0],
        "Attribute Editor row": cb.channel_state(pb, key),
        "Set Key on Animated": time_keys.animated(pb, key),
        "Auto Key": cb.auto_keys(pb, key),
        "keyframe -q -kc at this time": count,
    }


def test_a_key_on_any_curve_the_channel_reads_keys_it():
    for kind in ("LOC", "ROT"):
        pb = _joint(BENT)
        key, path, main, other = _mixed(pb, kind)
        assert cb_values.fcurve(pb, key) is None
        assert _states(pb, key)["Channel Box row"] is None
        _key_component(pb, path, other, (5, 9))       # only the other curve the channel reads has keys
        assert cb_values.fcurve(pb, key) is None, "the channel's main curve has none"
        bpy.context.scene.frame_set(5)
        assert _states(pb, key) == {
            "Channel Box row": 'KEYED', "Channel Box row while moving": 'KEYED', "Attribute Editor row": 'KEYED',
            "Set Key on Animated": True, "Auto Key": True, "keyframe -q -kc at this time": 1,
        }, (kind, _states(pb, key))
        bpy.context.scene.frame_set(7)
        assert _states(pb, key) == {
            "Channel Box row": 'ANIMATED', "Channel Box row while moving": 'ANIMATED',
            "Attribute Editor row": 'ANIMATED', "Set Key on Animated": True, "Auto Key": True,
            "keyframe -q -kc at this time": 0,
        }, (kind, _states(pb, key))
        assert cmds.keyframe(pb.name, q=True, at=ATTRS[key], tc=True) == [5.0, 9.0], kind
        # the main curve keyed on another frame: the channel is keyed on both curves' frames
        _key_component(pb, path, main, (7,))
        for f, want in ((5, 'KEYED'), (6, 'ANIMATED'), (7, 'KEYED'), (9, 'KEYED')):
            bpy.context.scene.frame_set(f)
            assert cb.row_state(pb, key) == want == _held_state(pb, key)[0], (kind, f, cb.row_state(pb, key))
        assert cmds.keyframe(pb.name, q=True, at=ATTRS[key], tc=True) == [5.0, 7.0, 9.0], kind
        assert cmds.keyframe(pb.name, q=True, at=ATTRS[key], kc=True) == 3, kind
    _clean()


def test_muted_only_when_every_curve_is():
    pb = _joint(BENT)
    key, path, main, other = _mixed(pb, "LOC")
    _key_component(pb, path, main, (1,))
    _key_component(pb, path, other, (5,))
    bpy.context.scene.frame_set(5)
    fcs = cb_values.channel_fcurves(pb, key)
    assert len(fcs) >= 2
    main_fc = next(fc for fc in fcs if fc.array_index == main)
    main_fc.mute = True
    assert cb.row_state(pb, key) == 'KEYED', "the other curve still keys it here"
    for fc in fcs:
        fc.mute = True
    assert cb.row_state(pb, key) == 'MUTED'
    _clean()


def test_a_channel_reading_one_curve_is_unchanged():
    pb = _joint(ALONG)
    ids = cb_values.joint_curve_indices(pb, "tx")
    assert len(ids) == 1, ids
    for other in {0, 1, 2} - set(ids):
        _key_component(pb, "location", other, (5,))     # another channel's curve: not Translate X's
    bpy.context.scene.frame_set(5)
    assert cb.row_state(pb, "tx") is None and not time_keys.animated(pb, "tx") and not cb.auto_keys(pb, "tx")
    _key_component(pb, "location", ids[0], (3,))
    assert cb.row_state(pb, "tx") == 'ANIMATED' == _held_state(pb, "tx")[0]
    bpy.context.scene.frame_set(3)
    assert cb.row_state(pb, "tx") == 'KEYED' == _held_state(pb, "tx")[0]
    assert cmds.keyframe(pb.name, q=True, at="translateX", tc=True) == [3.0]
    _clean()
