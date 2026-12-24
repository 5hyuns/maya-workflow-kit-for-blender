"""One rule for which channels a key on a node's channels keys, node kind by node kind, like Maya.

With no attribute named, the S key and Key > Set Key key the selected node's keyable attributes (setKeyframe
-shape 0: not the shape's); the script command setKeyframe and Channel Box Key All Keyable key the shape's keyable
attributes too (a camera's Film Aperture ... Center Of Interest, a light's Color ... Dmap Bias; not a camera's Locator
Scale). A keyable extra attribute is keyed, one shown nonkeyable (grey) is not. Opening the blendShape node in the
Channel Box INPUTS picks it, so every one of them keys its target weights too; opening a constraint node does not
pick it, so only Key All Keyable keys its weights. One owner, ``time_keys.selection_keys``, gives every entry its list.

A row keyed by name takes the key when it is keyable or shown nonkeyable (Maya: getAttr -keyable or -channelBox, then
setKeyframe): Channel Box Key Selected and Breakdown Selected on a grey row key it, and Breakdown All keys every row
the Channel Box shows (Locator Scale and grey rows too), unlike Key All Keyable (``cb_keys.takes_row_key``)."""

from importlib import import_module

import bpy
from mathutils import Vector

import kit


def _mod(name):
    return import_module(kit.MODULE + "." + name)


cmds = _mod("command_line.cmds_shim")
cb = _mod("ui.channel_box")
compat = _mod("compat")
joints = _mod("operators.joints")
cb_inputs = _mod("ui.cb_inputs")

TRANSFORM = 10      # Translate / Rotate / Scale X Y Z and Visibility


def _reset():
    if bpy.context.active_object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.wm.read_homefile(use_empty=True)
    cb.reset_open()
    cb.set_selected_channels([])
    bpy.context.scene.frame_set(1)


def _pick(*obs):
    for o in bpy.context.scene.objects:
        o.select_set(o in obs)
    bpy.context.view_layer.objects.active = obs[-1]


def _create(kind):
    assert bpy.ops.allset.create(kind=kind) == {'FINISHED'}
    return bpy.context.active_object


def _simple(kind):
    def make():
        _reset()
        _pick(_create(kind))
    return make


def _handle(op, **props):
    def make():
        _reset()
        _pick(_create('CUBE'))
        assert getattr(bpy.ops.allset, op)(**props) == {'FINISHED'}
        _pick(next(o for o in bpy.data.objects if o.name != "pCube1"))
    return make


def _ik():
    _reset()
    arm = joints.new_skeleton(bpy.context)
    j1 = joints.add_joint(arm, Vector((0.0, 0.0, 0.0)), None, length=0.5)
    j2 = joints.add_joint(arm, Vector((2.0, 0.0, 1.0)), j1, length=0.5)
    j3 = joints.add_joint(arm, Vector((4.0, 0.0, 0.0)), j2, length=0.5)
    joints.finish(bpy.context, arm, [j1, j2, j3])
    if bpy.context.mode != 'POSE':
        bpy.ops.object.mode_set(mode='POSE')
    for pb in arm.pose.bones:
        cb.set_bone_selected(pb, pb.name in (j1, j3))
    arm.data.bones.active = arm.data.bones[j3]
    assert bpy.ops.allset.ik_handle() == {'FINISHED'}
    handle = bpy.context.active_object
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    _pick(handle)


def _joint():
    _reset()
    arm = joints.new_skeleton(bpy.context)
    j1 = joints.add_joint(arm, Vector((0.0, 0.0, 0.0)), None, length=0.5)
    j2 = joints.add_joint(arm, Vector((2.0, 0.0, 0.0)), j1, length=0.5)
    joints.finish(bpy.context, arm, [j1, j2])
    if bpy.context.mode != 'POSE':
        bpy.ops.object.mode_set(mode='POSE')
    for pb in arm.pose.bones:
        cb.set_bone_selected(pb, pb.name == j1)
    arm.data.bones.active = arm.data.bones[j1]


def _user():
    """pCube1 with extra attributes: kd (double) and kb (bool) keyable, cd shown nonkeyable, hd hidden."""
    _reset()
    ob = _create('CUBE')
    _pick(ob)
    cmds.addAttr("pCube1", ln="kd", at="double", k=True)
    cmds.addAttr("pCube1", ln="kb", at="bool", k=True)
    cmds.addAttr("pCube1", ln="cd", at="double")
    cmds.setAttr("pCube1.cd", cb=True)
    cmds.addAttr("pCube1", ln="hd", at="double")
    _pick(ob)


def _blend(opened):
    """pCube1 with blendShape1 (target pCube2), pCube1 selected; ``opened``: blendShape1 clicked open in INPUTS."""
    def make():
        _reset()
        a, b = _create('CUBE'), _create('CUBE')
        b.location.x = 3.0
        _pick(b, a)
        assert bpy.ops.allset.blend_shape() == {'FINISHED'}
        _pick(a)
        if opened:
            node = cb_inputs.blend_shape_node(a.data.shape_keys)
            assert bpy.ops.allset.cb_node_toggle(node=node) == {'FINISHED'}
            cb.rebuild_rows()
            assert [(r.kind, r.name) for r in bpy.context.scene.allset_cb.rows] == [("BLEND", "pCube2")]
    return make


def _constraint():
    """pCube2 parent-constrained to pCube1, pCube2 selected, its constraint node clicked open in INPUTS."""
    _reset()
    a, b = _create('CUBE'), _create('CUBE')
    b.location.x = 3.0
    cmds.parentConstraint("pCube1", "pCube2")
    _pick(b)
    assert bpy.ops.allset.cb_node_toggle(node=cb.con_node(b, b.constraints[0])) == {'FINISHED'}
    cb.rebuild_rows()
    assert any(r.kind in ("CONSTRAINT", "CUSTOM") for r in bpy.context.scene.allset_cb.rows)


def _s_key():
    for km in kit.maya_kc().keymaps:
        for k in km.keymap_items:
            if (k.active and k.idname == "allset.set_key" and k.type == 'S'
                    and not (k.ctrl or k.shift or k.alt or k.oskey)):
                assert bpy.ops.allset.set_key('EXEC_DEFAULT') == {'FINISHED'}
                return
    raise AssertionError("no S key")


def _ok(res):
    assert res == {'FINISHED'}, res


ENTRIES = {
    "S": _s_key,
    "Key > Set Key": lambda: _ok(bpy.ops.allset.menu_item(item="Key/Set Key")),
    "script setKeyframe": lambda: cmds.setKeyframe(),
    "Channel Box Key All Keyable": lambda: _ok(bpy.ops.allset.cb_key_all()),
}


def _curves():
    """{datablock name: number of curves} over every datablock that can hold a key."""
    out = {}
    for coll in ("objects", "meshes", "cameras", "lights", "lattices", "curves", "armatures", "shape_keys",
                 "node_groups"):
        for idb in getattr(bpy.data, coll):
            fcs = compat.id_fcurve_collection(idb)
            if fcs is not None and len(fcs):
                out[idb.name] = out.get(idb.name, 0) + len(fcs)
    return out


def _both(own, shape_name=None, shape=0):
    """S / Key > Set Key: the node's own; setKeyframe / Key All Keyable: its shape's keyable attributes too."""
    with_shape = dict(own, **({shape_name: shape} if shape else {}))
    return {"S": own, "Key > Set Key": own, "script setKeyframe": with_shape, "Channel Box Key All Keyable": with_shape}


def _all(own):
    return {e: own for e in ENTRIES}


# node kind -> (scene, {entry: {datablock: curves}})
KINDS = {
    "mesh": (_simple('CUBE'), _all({"pCube1": TRANSFORM})),
    "empty group": (_simple('EMPTY_GROUP'), _all({"null1": TRANSFORM})),
    "locator": (_simple('LOCATOR'), _all({"locator1": TRANSFORM})),
    "camera": (_simple('CAMERA'), _both({"camera1": TRANSFORM}, "cameraShape1", 8)),
    "point light": (_simple('POINT_LIGHT'), _both({"pointLight1": TRANSFORM}, "pointLightShape1", 10)),
    "spot light": (_simple('SPOT_LIGHT'), _both({"spotLight1": TRANSFORM}, "spotLightShape1", 13)),
    "directional light": (_simple('DIRECTIONAL_LIGHT'),
                          _both({"directionalLight1": TRANSFORM}, "directionalLightShape1", 10)),
    "area light": (_simple('AREA_LIGHT'), _both({"areaLight1": TRANSFORM}, "areaLightShape1", 10)),
    "NURBS curve": (_simple('CV_CURVE'), _all({"curve1": TRANSFORM})),
    "NURBS circle (history)": (_simple('NURBS_CIRCLE'), _all({"nurbsCircle1": TRANSFORM})),
    "NURBS sphere (history)": (_simple('NURBS_SPHERE'), _all({"nurbsSphere1": TRANSFORM})),
    "lattice": (_handle("deformer", kind='LATTICE'), _all({"ffd1Lattice": TRANSFORM})),
    "bend handle": (_handle("deformer", kind='BEND'), _all({"bend1Handle": TRANSFORM})),
    "cluster handle": (_handle("cluster"), _all({"cluster1Handle": TRANSFORM})),
    # the kit's IK handle channels: Pole Vector X / Y / Z, Twist, Ik Blend
    "IK handle": (_ik, _all({"ikHandle1": TRANSFORM + 5})),
    "joint": (_joint, _all({"skeleton1": TRANSFORM})),
    "mesh with a blendShape": (_blend(False), _all({"pCube1": TRANSFORM})),
    "blendShape1 open in INPUTS": (_blend(True), _all({"pCube1": TRANSFORM, "blendShape1": 1})),
    "extra attributes": (_user, _all({"pCube1": TRANSFORM + 2})),
    # opening the constraint node does not pick it: Key All Keyable keys its weight, the others don't
    "constraint open in INPUTS": (_constraint, dict(_all({"pCube2": TRANSFORM}),
                                                    **{"Channel Box Key All Keyable": {"pCube2": TRANSFORM + 1}})),
}


def _run(make, entry):
    make()
    ENTRIES[entry]()
    return _curves()


def test_every_key_entry_keys_what_maya_keys_on_each_node_kind():
    bad = []
    for kind, (make, want) in KINDS.items():
        for entry in ENTRIES:
            got = _run(make, entry)
            if got != want[entry]:
                bad.append((kind, entry, got, want[entry]))
    _reset()
    for b in bad:
        print("DIFF", b)
    assert not bad, bad


def _row(make, key, op):
    make()
    cb.set_selected_channels([key])
    _ok(op())
    return _curves()


def test_a_picked_grey_row_takes_the_key():
    cases = (
        ("Key Selected on cd", _user, "cp:cd", lambda: bpy.ops.allset.cb_key_selected()),
        ("Breakdown Selected on cd", _user, "cp:cd", lambda: bpy.ops.allset.cb_breakdown_selected()),
        ("Key Selected on kd", _user, "cp:kd", lambda: bpy.ops.allset.cb_key_selected()),
    )
    bad = []
    for name, make, key, op in cases:
        got = _row(make, key, op)
        if got != {"pCube1": 1}:
            bad.append((name, got))
    # Translate X made nonkeyable (shown grey): Key Selected keys it, S leaves it
    _user()
    cmds.setAttr("pCube1.tx", k=False)
    cmds.setAttr("pCube1.tx", cb=True)
    cb.set_selected_channels(["tx"])
    _ok(bpy.ops.allset.cb_key_selected())
    if _curves() != {"pCube1": 1}:
        bad.append(("Key Selected on a nonkeyable Translate X", _curves()))
    _user()
    cmds.setAttr("pCube1.tx", cb=True)
    _s_key()
    if _curves() != {"pCube1": TRANSFORM + 2 - 1}:
        bad.append(("S with Translate X nonkeyable", _curves()))
    for b in bad:
        print("DIFF", b)
    # a hidden extra attribute is no row: nothing to pick, the owner says no
    _user()
    assert not cb.takes_row_key(bpy.data.objects["pCube1"], "cp:hd")
    _reset()
    assert not bad, bad


def test_breakdown_all_keys_every_shown_row_and_key_all_the_keyable_ones():
    bad = []
    for kind, make, key_all, breakdown_all in (
            # Locator Scale shows but is not keyable
            ("camera", _simple('CAMERA'), {"camera1": TRANSFORM, "cameraShape1": 8},
             {"camera1": TRANSFORM, "cameraShape1": 9}),
            # cd shows grey: Breakdown All keys it, Key All Keyable does not
            ("extra attributes", _user, {"pCube1": TRANSFORM + 2}, {"pCube1": TRANSFORM + 3}),
            ("blendShape1 open in INPUTS", _blend(True), {"pCube1": TRANSFORM, "blendShape1": 1},
             {"pCube1": TRANSFORM, "blendShape1": 1})):
        make()
        _ok(bpy.ops.allset.cb_key_all())
        if _curves() != key_all:
            bad.append((kind, "Key All Keyable", _curves(), key_all))
        make()
        _ok(bpy.ops.allset.cb_breakdown_all())
        if _curves() != breakdown_all:
            bad.append((kind, "Breakdown All", _curves(), breakdown_all))
    _reset()
    for b in bad:
        print("DIFF", b)
    assert not bad, bad
