"""Set Driven Key on a joint's Translate uses the Translate numbers the Channel Box shows, like Maya, where a joint's
translateX / Y / Z are plain attributes: a joint Translate driver moves its driven channels when the joint moves
along that Translate axis, a driven joint Translate goes to the keyed numbers, and the driven-key curve keys are those
numbers. One owner (``driven_key_channels.joint_translate_chan``) gives the window's Key, Go to Previous / Next and
the curves the joint's channel; every case is checked against the same keys made with an object's Translate, on a
root joint, a child joint of a chain along X (its Translate X is 2 while the bone's own offset is 0), a chain along
-X and a child of a bent chain."""
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
sdk = import_module(kit.MODULE + ".operators.driven_key")
dkc = import_module(kit.MODULE + ".operators.driven_key_channels")
graph_keys = import_module(kit.MODULE + ".operators.graph_keys")

TOL = 1e-4
SCENES = {
    "root": ([(0, 0, 0), (0, 0, 2)], 0),
    "chain along X": ([(0, 0, 0), (2, 0, 0)], 1),
    "chain along -X": ([(0, 0, 0), (-2, 0, 0)], 1),
    "bent chain": ([(1, 2, 3), (1, 5, 3), (1, 8, 5)], 2),
}


def _clean():
    st = bpy.context.window_manager.allset_sdk
    st.open = False
    st.driven.clear()
    st.driver.object = None
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for coll in (bpy.data.objects, bpy.data.armatures, bpy.data.meshes, bpy.data.textures, bpy.data.actions):
        for idb in list(coll):
            coll.remove(idb)
    cb.set_selected_channels([])


def _empty(name):
    ob = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _scene(name):
    """(ctrl, the scene's joint, an object at the joint's Translate)."""
    _clean()
    ctrl = _empty("ctrl")
    points, nth = SCENES[name]
    cmds.select(clear=True)
    for p in points:
        cmds.joint(p=p)
    arm = bpy.context.view_layer.objects.active
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    pb = arm.pose.bones[nth]
    twin = _empty("twin")
    for k in ("tx", "ty", "tz"):
        cb.set_value(twin, k, cb.get_value(pb, k))
    bpy.context.view_layer.update()
    return ctrl, pb, twin


def _pick(node):
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for o in bpy.context.scene.objects:
        o.select_set(False)
    ob = node.id_data
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    if cb.is_bone(node):
        bpy.ops.object.mode_set(mode='POSE')
        for b in ob.pose.bones:
            cb.set_bone_selected(b, b == node)
        ob.data.bones.active = node.bone


def _load(node, key, which):
    _pick(node)
    cb.set_selected_channels([key])
    assert bpy.ops.allset.sdk_load(which=which) == {'FINISHED'}


def _cb(node, key):
    bpy.context.view_layer.update()
    return cb.get_value(node, key)


def _set(node, key, v):
    cb.set_value(node, key, v)
    node.id_data.update_tag()
    bpy.context.view_layer.update()


def _keys(drv, dk, drn, nk, pairs):
    """Window: load drv.dk and drn.nk, Key at each (driver offset, driven offset) from where they start."""
    bpy.ops.allset.sdk_window()
    _load(drv, dk, 'DRIVER')
    _load(drn, nk, 'DRIVEN')
    d0, n0 = _cb(drv, dk), _cb(drn, nk)
    for dd, nn in pairs:
        _set(drv, dk, d0 + dd)
        _set(drn, nk, n0 + nn)
        assert bpy.ops.allset.sdk_key() == {'FINISHED'}
    bpy.ops.allset.sdk_close()
    return d0, n0


def _curve(drn, nk, drv, dk):
    fc = dkc.driver_curve(drn, nk, drv, dk)
    assert fc is not None, (drn.name, nk)
    return [tuple(kp.co) for kp in fc.keyframe_points]


def _flat(v):
    return [x for e in v for x in (e if isinstance(e, tuple) else (e,))]


def _close(a, b):
    a, b = _flat(a), _flat(b)
    return len(a) == len(b) and all(abs(x - y) < TOL for x, y in zip(a, b))


PAIRS = [(0.0, 0.0), (1.0, 3.0), (2.5, -1.0)]
SAMPLES = (-1.0, 0.0, 0.5, 1.0, 1.7, 2.5, 4.0)


def _driven_at(drv, dk, d0, drn, nk):
    out = []
    for s in SAMPLES:
        _set(drv, dk, d0 + s)
        out.append(_cb(drn, nk))
    _set(drv, dk, d0)
    return out


def test_joint_translate_as_driver():
    """ctrl.ty follows joint.tx exactly as it follows an object's tx keyed with the same numbers; the curve keys sit
    at the joint's Translate X numbers."""
    for name in SCENES:
        ctrl, pb, twin = _scene(name)
        d0, _ = _keys(pb, "tx", ctrl, "ty", PAIRS)
        got = _driven_at(pb, "tx", d0, ctrl, "ty")
        keys = _curve(ctrl, "ty", pb, "tx")
        others = [_cb(pb, k) for k in ("ty", "tz")]
        ctrl2 = _empty("ctrl2")
        t0, _ = _keys(twin, "tx", ctrl2, "ty", PAIRS)
        want = _driven_at(twin, "tx", t0, ctrl2, "ty")
        assert abs(d0 - t0) < TOL, (name, d0, t0)
        assert _close(got, want), (name, got, want)
        assert _close(keys, [(d0 + a, b) for a, b in PAIRS]), (name, keys)
        assert _close(others, [_cb(twin, "ty"), _cb(twin, "tz")]), (name, others)
        fc = dkc.driver_curve(ctrl, "ty", pb, "tx")
        assert fc.driver.type != 'SCRIPTED' or fc.driver.is_simple_expression, (name, fc.driver.expression)
    _clean()


def test_joint_translate_as_driven():
    """joint.tx goes to the keyed Translate numbers, like an object's tx; Translate Y / Z stay; the keys hold the
    Channel Box numbers."""
    for name in SCENES:
        ctrl, pb, twin = _scene(name)
        ty, tz = _cb(pb, "ty"), _cb(pb, "tz")
        _, n0 = _keys(ctrl, "tx", pb, "tx", PAIRS)
        got = _driven_at(ctrl, "tx", 0.0, pb, "tx")
        keys = _curve(pb, "tx", ctrl, "tx")
        assert _close([_cb(pb, "ty"), _cb(pb, "tz")], [ty, tz]), (name, _cb(pb, "ty"), _cb(pb, "tz"), ty, tz)
        ctrl2 = _empty("ctrl2")
        _keys(ctrl2, "tx", twin, "tx", PAIRS)
        want = _driven_at(ctrl2, "tx", 0.0, twin, "tx")
        assert _close(got, want), (name, got, want)
        assert _close(keys, [(a, n0 + b) for a, b in PAIRS]), (name, keys)
    _clean()


def test_two_drivers_on_a_joint_translate():
    """A second driver makes the joint's Translate X a Maya blendWeighted sum, with the same result as an object's."""
    for name in ("chain along X", "chain along -X"):
        ctrl, pb, twin = _scene(name)
        _keys(ctrl, "tx", pb, "tx", [(0.0, 0.0), (1.0, 3.0)])
        _keys(ctrl, "tz", pb, "tx", [(0.0, 0.0), (1.0, 1.0)])
        assert dkc.is_blend(dkc.sdk_fcurve(pb, "tx")), name
        ctrl2 = _empty("ctrl2")
        _keys(ctrl2, "tx", twin, "tx", [(0.0, 0.0), (1.0, 3.0)])
        _keys(ctrl2, "tz", twin, "tx", [(0.0, 0.0), (1.0, 1.0)])
        for tx, tz in ((0, 0), (1, 0), (0, 1), (1, 1), (0.5, 0.25)):
            _set(ctrl, "tx", tx)
            _set(ctrl, "tz", tz)
            _set(ctrl2, "tx", tx)
            _set(ctrl2, "tz", tz)
            assert abs(_cb(pb, "tx") - _cb(twin, "tx")) < TOL, (name, tx, tz, _cb(pb, "tx"), _cb(twin, "tx"))
    _clean()


def test_go_to_driven_keys_on_a_joint_driver():
    """Go to Previous / Next set the joint's Translate X to its keyed numbers."""
    ctrl, pb, _twin = _scene("chain along X")
    d0, _ = _keys(pb, "tx", ctrl, "ty", PAIRS)
    bpy.ops.allset.sdk_window()
    _load(pb, "tx", 'DRIVER')
    _load(ctrl, "ty", 'DRIVEN')
    _set(pb, "tx", d0 + 0.5)
    assert bpy.ops.allset.sdk_go(direction='NEXT') == {'FINISHED'}
    assert abs(_cb(pb, "tx") - (d0 + 1.0)) < TOL and abs(_cb(ctrl, "ty") - 3.0) < TOL, (_cb(pb, "tx"), _cb(ctrl, "ty"))
    assert bpy.ops.allset.sdk_go(direction='PREVIOUS') == {'FINISHED'}
    assert abs(_cb(pb, "tx") - d0) < TOL and abs(_cb(ctrl, "ty")) < TOL, (_cb(pb, "tx"), _cb(ctrl, "ty"))
    bpy.ops.allset.sdk_close()
    _clean()


def test_cycle_infinity_on_a_driven_joint_translate():
    """Post Infinity Cycle on a driven joint Translate repeats the keyed numbers, like an object's."""
    ctrl, pb, twin = _scene("chain along X")
    _keys(ctrl, "tx", pb, "tx", PAIRS)
    ctrl2 = _empty("ctrl2")
    _keys(ctrl2, "tx", twin, "tx", PAIRS)
    for drn in (pb, twin):
        graph_keys.set_infinity(dkc.sdk_fcurve(drn, "tx"), "POST", "CYCLE")
    assert dkc.sdk_fcurve(pb, "tx").modifiers[-1].type == 'ENVELOPE'
    got = _driven_at(ctrl, "tx", 0.0, pb, "tx")
    want = _driven_at(ctrl2, "tx", 0.0, twin, "tx")
    assert _close(got, want), (got, want)
    _clean()
