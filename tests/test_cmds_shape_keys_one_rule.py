"""A key the script command setKeyframe sets on a Channel Box SHAPES channel (a light's ``intensity``) is the key
Channel Box Key Selected sets on that SHAPES row: the same curve on the light data, the same value at the key's time,
with or without -time and -value, and afterwards the attribute shows its curve's value at the current time (like
Translate X)."""

from importlib import import_module

import bpy

import kit

cb = import_module(kit.MODULE + ".ui.channel_box")
cmds = import_module(kit.MODULE + ".command_line.cmds_shim")

KINDS = ('POINT_LIGHT', 'SPOT_LIGHT', 'DIRECTIONAL_LIGHT')
ROW = "sh:energy"


def _light(kind):
    """A new ``kind`` (a light's intensity 3) alone in the scene at frame 1."""
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    for lt in list(bpy.data.lights):
        bpy.data.lights.remove(lt)
    bpy.context.scene.allset_auto_key = False
    bpy.context.scene.frame_set(1)
    assert bpy.ops.allset.create(kind=kind) == {'FINISHED'}
    ob = bpy.context.active_object
    cb.set_selected_channels([])
    if ob.type == 'LIGHT':
        cb.set_value(ob, ROW, 3.0)
    return ob


def _curves(ob):
    """(owner, data path, index, [(frame, value)]) of every curve on the light object and its data."""
    out = []
    for owner in (ob, ob.data):
        for fc in kit.fcurves(owner) or ():
            out.append((owner.name, fc.data_path, fc.array_index,
                        [(round(k.co.x, 4), round(k.co.y, 4)) for k in fc.keyframe_points]))
    return sorted(out)


def _cb_key(ob, frame, value):
    """Channel Box Key Selected on the SHAPES row at ``frame`` with the row set to ``value``, then back to frame 1."""
    scene = bpy.context.scene
    scene.frame_set(frame)
    cb.set_value(ob, ROW, value)
    cb.set_selected_channels([ROW])
    assert bpy.ops.allset.cb_key_selected() == {'FINISHED'}
    cb.set_selected_channels([])


def _result(ob):
    return _curves(ob), round(cb.get_value(ob, ROW), 4)


def _check(kind, script, by_cb):
    ob = _light(kind)
    script(ob)
    got = _result(ob)
    ob = _light(kind)
    by_cb(ob)
    want = _result(ob)
    assert got == want, (kind, got, want)
    return got


def test_key_at_another_time_with_value():
    """setKeyframe -t 10 -v 5 = Key Selected at frame 10 with 5 on a light that already has a key of 3 at 1."""
    for kind in KINDS:
        def script(ob):
            _cb_key(ob, 1, 3.0)
            bpy.context.scene.frame_set(1)
            assert cmds.setKeyframe(f"{ob.name}.intensity", t=10, v=5) == 1

        def by_cb(ob):
            _cb_key(ob, 1, 3.0)
            _cb_key(ob, 10, 5.0)
            bpy.context.scene.frame_set(1)
        got = _check(kind, script, by_cb)
        print(kind, got)


def test_key_at_another_time_without_value():
    """setKeyframe -t 10 (no -v): the key at 10 takes the value now."""
    for kind in KINDS:
        def script(ob):
            assert cmds.setKeyframe(f"{ob.name}.intensity", t=10) == 1

        def by_cb(ob):
            _cb_key(ob, 10, 3.0)
            bpy.context.scene.frame_set(1)
        _check(kind, script, by_cb)


def test_key_now_with_value():
    """setKeyframe -v 5 (no -t): a key of 5 at the current time."""
    for kind in KINDS:
        def script(ob):
            bpy.context.scene.frame_set(4)
            assert cmds.setKeyframe(f"{ob.name}.intensity", v=5) == 1

        def by_cb(ob):
            _cb_key(ob, 4, 5.0)
        _check(kind, script, by_cb)


def test_key_now():
    """setKeyframe pointLight1.intensity / -at intensity: Key Selected at the current time."""
    for kind in KINDS:
        for script in (lambda ob: cmds.setKeyframe(f"{ob.name}.intensity"),
                       lambda ob: cmds.setKeyframe(ob.name, at="intensity")):
            def run(ob, script=script):
                bpy.context.scene.frame_set(6)
                assert script(ob) == 1

            def by_cb(ob):
                _cb_key(ob, 6, 3.0)
            _check(kind, run, by_cb)

