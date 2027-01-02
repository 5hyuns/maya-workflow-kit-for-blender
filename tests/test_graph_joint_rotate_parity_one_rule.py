"""A joint's Rotate curves in the Graph Editor hold its Rotate values, like Maya, where rotateX / Y / Z each drive one
curve: the curve named Rotate X (``graph_channels.attr_label``) has the Channel Box / getAttr Rotate X at every key,
so a key's value edited on the curve is that Rotate. Joints made with the Joint Tool, oriented by Orient Joint in any
axis order or made by the script command joint along a world axis have their bone rolled onto their own axes
(``joint_frames.fit_roll``), so every Rotate runs the same way as its bone curve.
The animation clipboard holds channels, like Maya: Rotate X keys copied from a joint paste onto Rotate X of an object
or of a joint whose axes lie another way on its bone, with the same values (Key menu Copy / Paste Keys, Channel Box
Copy / Paste Selected, cutKey and a key editor's paste of them; ``key_scope.clip_curve``)."""
import json
import math
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
cb_nodes = import_module(kit.MODULE + ".ui.cb_nodes")
cb_channels = import_module(kit.MODULE + ".ui.cb_channels")
graph_channels = import_module(kit.MODULE + ".ui.graph_channels")
key_scope = import_module(kit.MODULE + ".operators.key_scope")
joints = import_module(kit.MODULE + ".operators.joints")
units = import_module(kit.MODULE + ".operators.units")

TOL = 1e-3
AXES = "XYZ"
KEYS = ((1, (10.0, 20.0, 30.0)), (10, (-40.0, 50.0, 70.0)))
BENT = ((0, 0, 0), (2, 0, 0.5), (4, 0, 0))
# (how the chain is made, its points in Blender world numbers, an Orient Joint axis order or None)
KINDS = {
    "Joint Tool along +X": ("tool", ((0, 0, 0), (2, 0, 0), (4, 0, 0)), None),
    "Joint Tool along -X": ("tool", ((0, 0, 0), (-2, 0, 0), (-4, 0, 0)), None),
    "Joint Tool up": ("tool", ((0, 0, 0), (0, 0, 2), (0, 0, 4)), None),
    "Joint Tool along -Y": ("tool", ((0, 0, 0), (0, -2, 0), (0, -4, 0)), None),
    "Joint Tool leg": ("tool", ((1, 0, 5), (1, -0.3, 3), (1, 0, 0.5), (1, -1, 0)), None),
    "script joints along X": ("script", ((0, 0, 0), (2, 0, 0), (4, 0, 0)), None),
    "script joints up": ("script", ((0, 0, 0), (0, 0, 2), (0, 0, 4)), None),
    "script joints along Y then X": ("script", ((0, 0, 0), (0, 2, 0), (2, 2, 0)), None),
}
for _oj in ("xyz", "yzx", "zxy", "xzy", "yxz", "zyx"):
    KINDS["Orient Joint " + _oj] = ("tool", BENT, _oj)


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


def _make(kind, clean=True):
    """The skeleton of ``kind`` (its joints at Rotate 0), in Pose Mode."""
    if clean:
        _clean()
    how, points, oj = KINDS[kind]
    before = {o.name for o in bpy.data.objects}
    if how == "tool":
        k = units.maya_unit(bpy.context.scene)
        assert bpy.ops.allset.joint_tool(points=json.dumps([[c * k for c in p] for p in points])) == {'FINISHED'}
    else:
        cmds.select(clear=True)
        for p in points:
            cmds.joint(p=p)
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and o.name not in before)
    if oj is not None:
        assert joints.orient(arm, [arm.data.bones[0].name], "Z+", True, oj, True) > 0, kind
    _pose(arm)
    return arm


def _pose(arm, pb=None):
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for o in bpy.context.scene.objects:
        o.select_set(o == arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='POSE')
    for b in arm.pose.bones:
        cb.set_bone_selected(b, pb is None or b == pb)
    if pb is not None:
        arm.data.bones.active = pb.bone


def _key(name, keys=KEYS):
    for t, values in keys:
        for a, v in zip(AXES, values):
            cmds.setKeyframe(name, at="rotate" + a, t=t, v=v)


def _curves(arm, pb):
    ad = arm.animation_data
    path = f'pose.bones["{pb.name}"].rotation_euler'
    return [fc for fc in cb._fcurves(pb) if fc.data_path == path] if ad is not None else []


def _rotate(name, frame):
    return tuple(cmds.getAttr(f"{name}.rotate{a}", time=frame) for a in AXES)


def _close(a, b, tol=TOL):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def test_rotate_curves_hold_the_rotate_values():
    for kind in KINDS:
        arm = _make(kind)
        for pb in arm.pose.bones:
            pairs, aligned = cb_nodes.joint_axis_map(pb)
            assert aligned and all(s > 0 for _j, s in pairs), (kind, pb.name, pairs)
            _key(pb.name)
            fcs = _curves(arm, pb)
            assert sorted(graph_channels.attr_label(fc) for fc in fcs) == ["Rotate X", "Rotate Y", "Rotate Z"], (
                kind, pb.name, [graph_channels.attr_label(fc) for fc in fcs])
            for fc in fcs:
                axis = AXES.index(graph_channels.attr_label(fc)[-1])
                for kp in fc.keyframe_points:
                    want = _rotate(pb.name, kp.co.x)[axis]
                    assert abs(math.degrees(kp.co.y) - want) < TOL, (kind, pb.name, axis, kp.co.x,
                                                                    math.degrees(kp.co.y), want)
                    assert abs(want - dict(KEYS)[int(kp.co.x)][axis]) < TOL, (kind, pb.name, axis, want)


def test_a_key_value_changed_on_the_curve_is_that_rotate():
    for kind in ("Joint Tool along +X", "script joints up", "Orient Joint zxy"):
        arm = _make(kind)
        pb = arm.pose.bones[1]
        _key(pb.name)
        for fc in _curves(arm, pb):
            axis = AXES.index(graph_channels.attr_label(fc)[-1])
            before = _rotate(pb.name, 10)
            kp = next(k for k in fc.keyframe_points if abs(k.co.x - 10) < 1e-6)
            for v in (kp.co, kp.handle_left, kp.handle_right):      # the Graph Editor's key move: value up 5
                v.y += math.radians(5.0)
            fc.update()
            after = _rotate(pb.name, 10)
            want = tuple(b + (5.0 if i == axis else 0.0) for i, b in enumerate(before))
            assert _close(after, want), (kind, axis, before, after)


# --- the animation clipboard: channels -------------------------------------------------------------------------------

def _source():
    """A Joint Tool chain's joint2 with Rotate keys (KEYS), picked alone: (skeleton, joint)."""
    arm = _make("Joint Tool along +X")
    pb = arm.pose.bones["joint2"]
    _key(pb.name)
    _pose(arm, pb)
    return arm, pb


def _targets():
    """Nodes whose Rotate X / Y / Z lie on other curves than the source joint's, or run the other way: an object, a
    joint whose X points away from its child (a script chain toward -X: Rotate X and Y run against its bone curves),
    a joint oriented zxy."""
    out = []
    bpy.ops.mesh.primitive_cube_add()
    out.append(("object", bpy.context.object, bpy.context.object))
    for kind, points, oj in (("flipped joint", ((0, 0, 3), (-2, 0, 3), (-4, 0, 3)), None),
                             ("zxy joint", ((0, 3, 0), (2, 3, 0.5), (4, 3, 0)), "zxy")):
        KINDS[kind] = ("script" if oj is None else "tool", points, oj)
        arm = _make(kind, clean=False)
        pb = arm.pose.bones[1]
        if kind == "flipped joint":
            assert any(s < 0 for _j, s in cb_nodes.joint_axis_map(pb)[0]), cb_nodes.joint_axis_map(pb)
        out.append((kind, arm, pb))
    return out


def _pick(owner, node):
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    if node is owner:
        for o in bpy.context.scene.objects:
            o.select_set(o == owner)
        bpy.context.view_layer.objects.active = owner
        return
    _pose(owner, node)


def _name(node):
    return node.name


def _check_pasted(tag, kind, node, shift=0.0):
    for t, values in KEYS:
        got = _rotate(_name(node), t + shift)
        assert _close(got, values), (tag, kind, t, got, values)


def _entries():
    """(entry, copy(context), paste(context)) of every animation clipboard entry."""
    def key_menu_copy(context):
        assert bpy.ops.allset.time_keys(action="COPY", time_range='ALL') == {'FINISHED'}

    def key_menu_paste(context):
        context.scene.frame_set(1)
        assert bpy.ops.allset.time_keys(action="PASTE") == {'FINISHED'}

    def cb_copy(context):
        cb.set_selected_channels(["rx", "ry", "rz"])
        assert bpy.ops.allset.cb_clipboard(action="COPY") == {'FINISHED'}

    def cb_paste(context):
        context.scene.frame_set(1)
        cb.set_selected_channels(["rx", "ry", "rz"])
        assert bpy.ops.allset.cb_clipboard(action="PASTE") == {'FINISHED'}

    def cut_key(context):
        node = cb.lead(context)
        cmds.cutKey(node.name, at=["rotateX", "rotateY", "rotateZ"], clear=False)

    return (("Key > Copy / Paste Keys", key_menu_copy, key_menu_paste),
            ("Channel Box Copy / Paste Selected", cb_copy, cb_paste),
            ("cutKey, Key > Paste Keys", cut_key, key_menu_paste))


def test_rotate_keys_paste_onto_the_same_rotate():
    for entry, copy, paste in _entries():
        arm, pb = _source()
        targets = _targets()
        _pick(arm, pb)
        copy(bpy.context)
        assert key_scope.clipboard_nodes(), entry
        for kind, owner, node in targets:
            _pick(owner, node)
            paste(bpy.context)
            _check_pasted(entry, kind, node)


def test_a_value_offset_is_added_to_the_rotate():
    arm, pb = _source()
    targets = _targets()
    _pick(arm, pb)
    assert key_scope.copy_scope(bpy.context, key_scope.KeyScope()) == 6
    for kind, owner, node in targets:
        _pick(owner, node)
        assert key_scope.paste_scope(bpy.context, time_range="Clipboard", value_offset=10.0) == 6, kind
        for t, values in KEYS:
            got = _rotate(_name(node), t)
            assert _close(got, [v + 10.0 for v in values]), (kind, t, got)


def test_one_channel_pasted_onto_a_picked_channel_keeps_its_values():
    """Channel Box Paste Selected of one copied curve onto the picked channels (Rotate X runs against its bone curve
    on the flipped joint)."""
    arm, pb = _source()
    targets = _targets()
    _pick(arm, pb)
    cb.set_selected_channels(["rx"])
    assert bpy.ops.allset.cb_clipboard(action="COPY") == {'FINISHED'}
    for kind, owner, node in targets:
        _pick(owner, node)
        bpy.context.scene.frame_set(1)
        cb.set_selected_channels(["rx", "ry"])
        assert bpy.ops.allset.cb_clipboard(action="PASTE") == {'FINISHED'}, kind
        for t, values in KEYS:
            for a in "XY":
                got = cmds.getAttr(f"{_name(node)}.rotate{a}", time=t)
                assert abs(got - values[0]) < TOL, (kind, a, t, got, values[0])
