"""A keyed joint keeps its keys on its own channels when an edit changes its rest axes. In Maya each of a joint's
translateX / Y / Z, rotateX / Y / Z and scaleX / Y / Z has its own curve on that attribute: Orient Joint, Insert
Joint, the script command joint adding a child, a move in Edit mode and Mirror Joints leave every curve on its
attribute with its keys, so the joint reads the same numbers at every key and its Set Driven Keys (as the driven
joint or as the driver) give the same results. The kit keys a joint channel on the bone component it lies on; one
owner (``joint_rest_curves.keep_curves``, run by ``joint_common.end_rest_edit``) moves the curves and turns their
values when an edit puts the channel on another component.

Checked on a Joint Tool chain whose joints have four different rotate orders: Rotate keys at frames 1 and 10 on three
joints (different values on each channel), Scale keys on one, Translate keys on one, a driven key on one joint's Rotate
Z and one joint's Rotate Y driving an empty's Translate X (a joint whose axes stay on its bone's: one whose axes end
off them drives from the bone axis nearest its Rotate axis). After each edit: getAttr -time, the Channel Box at each
key frame and keyframe -query -timeChange / -valueChange per channel equal the numbers before; the driven joint and
the driven empty give the same values at the same driver values."""
import math
from importlib import import_module

import bpy

import kit
import test_joint_rest_edit_order_one_rule as rest

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
cb_nodes = import_module(kit.MODULE + ".ui.cb_nodes")
units = import_module(kit.MODULE + ".operators.units")

FRAMES = (1, 10)
ROTATE = {           # joint -> Rotate X / Y / Z at frame 10 (0 at frame 1: Orient Joint orients unrotated joints)
    "joint1": (15.0, -25.0, 40.0),
    "joint2": (-30.0, 12.0, 65.0),
    "joint3": (22.0, 48.0, -17.0),
}
SCALE = {"joint2": (1.2, 0.8, 1.5)}
TRANSLATE = {"joint3": (0.5, 1.0, -0.7)}         # added to the joint's Translate at frame 10
CHANNELS = {"rotate": ("rx", "ry", "rz"), "scale": ("sx", "sy", "sz"), "translate": ("tx", "ty", "tz")}
DRIVER_VALUES = (0.0, 2.0, 5.0)
TOL = 1e-3

EDITS = {
    "Orient Joint yzx": rest.EDITS["Orient Joint yzx"],
    "Insert Joint Tool": rest.EDITS["Insert Joint Tool"],
    "script joint adds a child": rest.EDITS["script joint adds a child"],
    "Edit mode move": rest.EDITS["Edit mode move"],
    "Mirror Joints": rest.EDITS["Mirror Joints"],
}


def _clean():
    st = bpy.context.window_manager.allset_sdk
    st.open = False
    st.driven.clear()
    st.driver.object = None
    rest.jr._clean()
    for coll in (bpy.data.textures, bpy.data.actions):
        for idb in list(coll):
            coll.remove(idb)


def _empty(name):
    ob = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _sdk(driver, dk, driven, nk, pairs):
    """Set Driven Key window: load ``driver``.``dk`` and ``driven``.``nk``, Key at each (driver, driven) offset."""
    import test_driven_key_joint_one_rule as dj
    bpy.ops.allset.sdk_window()
    dj._load(driver, dk, 'DRIVER')
    dj._load(driven, nk, 'DRIVEN')
    d0, n0 = dj._cb(driver, dk), dj._cb(driven, nk)
    for dd, nn in pairs:
        dj._set(driver, dk, d0 + dd)
        dj._set(driven, nk, n0 + nn)
        assert bpy.ops.allset.sdk_key() == {'FINISHED'}
    bpy.ops.allset.sdk_close()
    dj._set(driver, dk, d0)


def _scene():
    """The keyed chain (``ROTATE`` / ``SCALE`` / ``TRANSLATE``), joint4's Rotate Z driven by ctrl's Translate X,
    joint1's Rotate Y driving follower's Translate X; frame 1, Pose Mode."""
    _clean()
    arm = rest._chain(False)
    ctrl, follower = _empty("ctrl"), _empty("follower")
    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        _sdk(ctrl, "tx", arm.pose.bones["joint4"], "rz", [(0.0, 0.0), (5.0, math.radians(60.0))])
        _sdk(arm.pose.bones["joint1"], "ry", follower, "tx", [(0.0, 0.0), (math.radians(-30.0), 3.0)])
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for o in bpy.context.scene.objects:
        o.select_set(o == arm)
    bpy.context.view_layer.objects.active = arm         # the skeleton picked, as the edits expect
    if arm.mode != 'POSE':
        bpy.ops.object.mode_set(mode='POSE')
    scene = bpy.context.scene
    scene.frame_set(1)
    keyed = {}
    for name, values in ROTATE.items():
        for a, v in zip("XYZ", values):
            cmds.setKeyframe(name, at="rotate" + a, t=1, v=0.0)
            cmds.setKeyframe(name, at="rotate" + a, t=10, v=v)
        keyed.setdefault(name, []).append("rotate")
    for name, values in SCALE.items():
        for a, v in zip("XYZ", values):
            cmds.setKeyframe(name, at="scale" + a, t=1, v=1.0)
            cmds.setKeyframe(name, at="scale" + a, t=10, v=v)
        keyed.setdefault(name, []).append("scale")
    for name, add in TRANSLATE.items():
        t0 = cmds.getAttr(name + ".translate")[0]
        for a, v0, dv in zip("XYZ", t0, add):
            cmds.setKeyframe(name, at="translate" + a, t=1, v=v0)
            cmds.setKeyframe(name, at="translate" + a, t=10, v=v0 + dv)
        keyed.setdefault(name, []).append("translate")
    scene.frame_set(1)
    return arm, ctrl, follower, keyed


def _round(v):
    return round(float(v), 3) + 0.0


def _readings(arm, ctrl, follower, keyed):
    """Everything a Maya user reads of the keys: per joint channel getAttr -t and the Channel Box at each key frame,
    keyframe -q -tc / -vc; joint4's Rotate Z and follower's Translate X at each driver value."""
    scene = bpy.context.scene
    out = {}
    for name, kinds in keyed.items():
        for kind in kinds:
            for a, key in zip("XYZ", CHANNELS[kind]):
                attr = f"{name}.{kind}{a}"
                out[attr, "keyframe -tc"] = [_round(x) for x in cmds.keyframe(name, q=True, at=kind + a, tc=True)]
                out[attr, "keyframe -vc"] = [_round(x) for x in cmds.keyframe(name, q=True, at=kind + a, vc=True)]
                for f in FRAMES:
                    out[attr, f"getAttr -t {f}"] = _round(cmds.getAttr(attr, t=f))
    for f in FRAMES:
        scene.frame_set(f)
        bpy.context.view_layer.update()
        for name, kinds in keyed.items():
            pb = arm.pose.bones[name]
            for kind in kinds:
                for key in CHANNELS[kind]:
                    v = cb.get_value(pb, key)
                    out[f"{name}.{key}", f"Channel Box frame {f}"] = _round(math.degrees(v) if kind == "rotate"
                                                                            else v)
    scene.frame_set(1)
    k = units.maya_unit(scene)
    for d in DRIVER_VALUES:
        ctrl.location.x = d * k
        ctrl.update_tag()
        bpy.context.view_layer.update()
        out["joint4.rz", f"ctrl.tx {d}"] = _round(math.degrees(cb.get_value(arm.pose.bones["joint4"], "rz")))
    ctrl.location.x = 0.0
    for f in FRAMES:
        scene.frame_set(f)
        arm.update_tag()
        bpy.context.view_layer.update()
        out["follower.tx", f"frame {f}"] = _round(cb.get_value(follower, "tx"))
    scene.frame_set(1)
    bpy.context.view_layer.update()
    return out


def _differences(before, after):
    bad = []
    for k, v in before.items():
        w = after.get(k)
        same = (isinstance(v, list) and isinstance(w, list) and len(v) == len(w)
                and all(abs(x - y) < TOL for x, y in zip(v, w))) or \
               (not isinstance(v, list) and w is not None and not isinstance(w, list) and abs(v - w) < TOL)
        if not same:
            bad.append((k, v, w))
    return bad


def test_rest_edits_keep_each_channels_keys():
    """Every edit: each keyed channel reads its keys, the driven keys give the same values."""
    bad = []
    for entry, (edit, names, _posed) in EDITS.items():
        arm, ctrl, follower, keyed = _scene()
        before = _readings(arm, ctrl, follower, keyed)
        count = len(bpy.data.armatures)
        edit(arm, names)
        assert len(bpy.data.armatures) == count, (entry, "made another skeleton")
        bpy.context.view_layer.objects.active = arm
        if arm.mode != 'POSE':
            bpy.ops.object.mode_set(mode='POSE')
        after = _readings(arm, ctrl, follower, keyed)
        for b in _differences(before, after):
            bad.append((entry,) + b)
    for b in bad:
        print("BAD", b)
    _clean()
    assert not bad, bad[:10]


def test_the_edits_move_keyed_channels_onto_other_bone_axes():
    """The check above is not empty: Orient Joint (primary Y), the script joint child and the Edit-mode move put
    keyed or driven channels on other bone components or off the bone axes."""
    jrc = import_module(kit.MODULE + ".operators.joint_rest_curves")
    moved = {}
    for entry in ("Orient Joint yzx", "script joint adds a child", "Edit mode move"):
        edit, names, _posed = EDITS[entry]
        arm, *_rest = _scene()
        before = {pb.name: jrc.channel_maps(pb) for pb in arm.pose.bones}
        edit(arm, names)
        if arm.mode != 'POSE':
            bpy.ops.object.mode_set(mode='POSE')
        moved[entry] = [n for n in ("joint1", "joint2", "joint3", "joint4")
                        if jrc._changes(before[n], jrc.channel_maps(arm.pose.bones[n]))
                        or jrc._mixed(before[n], jrc.channel_maps(arm.pose.bones[n]))]
    print("moved:", moved)
    _clean()
    assert all(moved.values()), moved
