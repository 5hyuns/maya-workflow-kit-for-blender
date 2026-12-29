"""Auto Key follows one rule whichever entry changes a channel, like Maya: the Channel Box (typed value, drag,
virtual slider), the Attribute Editor, a viewport transform and the script commands setAttr / move / rotate / scale /
xform all key the changed channels that already have keys, at the current frame, and nothing else. A channel without
keys is never keyed, and with Auto Key off nothing is. A joint's Translate keys the bone location curves that changed;
a quaternion node keys its whole rotation."""
from importlib import import_module
from types import SimpleNamespace

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
cb_drag = import_module(kit.MODULE + ".ui.cb_drag")
cb_slider = import_module(kit.MODULE + ".ui.cb_slider")
fields = import_module(kit.MODULE + ".ui.attribute_fields")
auto_key = import_module(kit.MODULE + ".operators.auto_key")
units = import_module(kit.MODULE + ".operators.units")


def _clear():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.scene.allset_auto_key = False
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.context.scene.frame_set(1)


def _cube():
    """pCube1 with Translate X and Rotate Y keyed at frame 1; Auto Key on, current time 10."""
    _clear()
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.active_object
    ob.name = "pCube1"
    assert cb.keyframe(ob, "tx") and cb.keyframe(ob, "ry")
    _at_ten()
    return ob


def _at_ten(on=True):
    bpy.context.scene.frame_set(10)
    bpy.context.scene.allset_auto_key = on


def _key_times(anim_id):
    return {(fc.data_path, fc.array_index): sorted(round(kp.co.x) for kp in fc.keyframe_points)
            for fc in kit.fcurves(anim_id) or ()}


def _bu(x):
    return x * units.maya_unit(bpy.context.scene)


# --- the entries: each sets channel ``key`` of ``ob`` (a Channel Box key) to ``value`` (Maya units / degrees) -----

def _raw(key, value):
    import math
    return _bu(value) if key[0] == "t" else math.radians(value) if key[0] == "r" else value


def _typed(ob, key, value):
    assert cb.enter_value(ob, key, _raw(key, value))


def _cb_drag(ob, key, value):
    start = cb.get_value(ob, key)
    _typed_raw(ob, key, value)
    op = SimpleNamespace(_held={}, _scene=bpy.context.scene, _frame=bpy.context.scene.frame_current,
                         _starts={(ob, key): (start, None)}, _restore=lambda: None)
    assert cb_drag.ALLSET_OT_cb_field_drag._confirm(op, bpy.context) == {'FINISHED'}


def _cb_slider(ob, key, value):
    start = cb.get_value(ob, key)
    _typed_raw(ob, key, value)
    op = SimpleNamespace(_finished=False, _held={}, _nodes={}, _node_starts={}, _starts={(ob, key): start},
                         _header=lambda *_a: None, _window=bpy.context.window)
    cb_slider.ALLSET_OT_cb_virtual_slider._finish(op, bpy.context)


def _typed_raw(ob, key, value):
    cb.set_value(ob, key, _raw(key, value))


def _ae(ob, key, value):
    if cb.is_bone(ob) and key[0] == "t":
        _typed_raw(ob, key, value)              # the joint's Translate fields write the bone location
        field = fields.NumericField(ob, "location", 0)
    elif key[0] == "r" and ob.rotation_mode == 'QUATERNION':
        _typed_raw(ob, key, value)
        field = fields.NumericField(ob, "rotation_quaternion", 0)
    else:
        path, index, _kind = cb.channel_path(key)
        field = fields.NumericField(ob, path, index)
        field.write(_raw(key, value))
    field.confirm(bpy.context)


def _viewport(ob, key, value):
    """A transform in the viewport: the change is seen by the depsgraph and keyed once no transform runs."""
    _typed_raw(ob, key, value)
    bpy.context.view_layer.update()
    auto_key._flush()


def _set_attr(ob, key, value):
    cmds.setAttr(f"{ob.name}.{key}", value)


def _move(ob, key, value):
    v = [cmds.getAttr(f"{ob.name}.t{a}") for a in "xyz"]
    v["xyz".index(key[1])] = value
    cmds.move(*v, ob.name, a=True)


def _rotate(ob, key, value):
    v = [cmds.getAttr(f"{ob.name}.r{a}") for a in "xyz"]
    v["xyz".index(key[1])] = value
    cmds.rotate(*v, ob.name, a=True)


def _xform(ob, key, value):
    v = [cmds.getAttr(f"{ob.name}.t{a}") for a in "xyz"]
    v["xyz".index(key[1])] = value
    cmds.xform(ob.name, t=v)


ENTRIES = (_typed, _cb_drag, _cb_slider, _ae, _viewport, _set_attr)
TRANSLATE_ENTRIES = ENTRIES + (_move, _xform)


# --- an object ---------------------------------------------------------------------------------------------------

def test_every_entry_keys_only_the_changed_keyed_channel():
    for entry in TRANSLATE_ENTRIES:
        ob = _cube()
        entry(ob, "tx", 4.0)
        got = _key_times(ob)
        assert got == {("location", 0): [1, 10], ("rotation_euler", 1): [1]}, (entry.__name__, got)
        assert abs(ob.location.x - _bu(4.0)) < 1e-5, entry.__name__


def test_every_entry_keys_a_changed_rotate():
    for entry in ENTRIES + (_rotate,):
        ob = _cube()
        entry(ob, "ry", 30.0)
        got = _key_times(ob)
        assert got == {("location", 0): [1], ("rotation_euler", 1): [1, 10]}, (entry.__name__, got)


def test_a_channel_without_keys_is_not_keyed_by_any_entry():
    for entry in TRANSLATE_ENTRIES:
        ob = _cube()
        entry(ob, "ty", 2.0)
        got = _key_times(ob)
        assert got == {("location", 0): [1], ("rotation_euler", 1): [1]}, (entry.__name__, got)


def test_auto_key_off_keys_nothing():
    for entry in TRANSLATE_ENTRIES:
        ob = _cube()
        bpy.context.scene.allset_auto_key = False
        entry(ob, "tx", 4.0)
        got = _key_times(ob)
        assert got == {("location", 0): [1], ("rotation_euler", 1): [1]}, (entry.__name__, got)


def test_scale_command_keys_a_keyed_scale():
    ob = _cube()
    bpy.context.scene.allset_auto_key = False
    bpy.context.scene.frame_set(1)
    assert cb.keyframe(ob, "sz")
    _at_ten()
    cmds.scale(1, 1, 2, ob.name, a=True)
    assert _key_times(ob)[("scale", 2)] == [1, 10]
    assert ("scale", 0) not in _key_times(ob)


# --- a joint -------------------------------------------------------------------------------------------------------

def _joint(keyed="tx"):
    """A two-joint chain; the child's channel ``keyed`` is keyed at frame 1 ("tx": Translate X, Y and Z, each on the
    bone location curve it reads); Auto Key on at frame 10."""
    _clear()
    cmds.select(clear=True)
    cmds.joint(p=(0, 0, 0))
    cmds.joint(p=(0, 3, 0))
    arm = bpy.context.object
    bpy.ops.object.mode_set(mode='POSE')
    pb = arm.pose.bones[1]
    assert all([cb.keyframe(pb, k) for k in (("tx", "ty", "tz") if keyed == "tx" else (keyed,))])
    _at_ten()
    return arm, pb


def test_joint_translate_keys_only_the_bone_location_that_changed():
    for entry in (_typed, _cb_drag, _cb_slider, _viewport):     # the kit refuses setAttr on a joint
        arm, pb = _joint()
        before = [cb.get_value(pb, k) for k in ("tx", "ty", "tz")]
        entry(pb, "tx", before[0] + 1.5)
        after = [cb.get_value(pb, k) for k in ("tx", "ty", "tz")]
        assert abs(after[0] - before[0] - 1.5) < 1e-4 and after[1:] == before[1:], (entry.__name__, after)
        loc = pb.path_from_id("location")
        got = _key_times(arm)
        keyed = sorted(i for i in range(3) if got[(loc, i)] == [1, 10])
        assert len(keyed) == 1, (entry.__name__, got)        # the one bone component Translate X moved
        assert all(got[(loc, i)] == [1] for i in range(3) if i not in keyed), (entry.__name__, got)


def test_joint_without_translate_keys_gets_none():
    for entry in (_typed, _cb_drag, _cb_slider, _viewport):
        arm, pb = _joint(keyed="rx")
        entry(pb, "tx", 2.0)
        loc = pb.path_from_id("location")
        assert not any(k[0] == loc for k in _key_times(arm)), (entry.__name__, _key_times(arm))


# --- a quaternion node ---------------------------------------------------------------------------------------------

def test_quaternion_node_keys_its_whole_rotation():
    for entry in (_typed, _cb_drag, _cb_slider, _ae, _viewport, _set_attr):
        _clear()
        bpy.ops.mesh.primitive_cube_add()
        ob = bpy.context.active_object
        ob.rotation_mode = 'QUATERNION'
        assert cb.keyframe(ob, "rx")
        _at_ten()
        entry(ob, "rx", 40.0)
        got = _key_times(ob)
        assert got == {("rotation_quaternion", i): [1, 10] for i in range(4)}, (entry.__name__, got)
