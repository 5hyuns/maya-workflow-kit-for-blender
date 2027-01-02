"""Which node a pasted key goes to, and that a paste leaves every other key alone.

Copied and pasted in a Graph Editor or a Dope Sheet, a node's keys go back onto it whatever else is picked (a joint
without keys, a camera with keys on its lens, an object with keys on its material); onto other nodes the copied nodes'
keys go in the order the nodes were picked in, as they always do from the Key menu and the Time Slider. From every
entry the keys outside the pasted times stay: their number, times, values, easing and tangents, also where three curves
hold Rotate X / Y / Z together or four a quaternion."""
import math

import bpy

import kit
import test_graph_joint_rotate_parity_one_rule as gj
import test_joint_rotate_paste_one_rule as jp
import test_keys_one_rule as kr

cmds, cb, key_scope = gj.cmds, gj.cb, gj.key_scope

EDITORS = {"Graph Editor": 'FCURVES', "Dope Sheet": 'DOPESHEET'}


def _actions():
    from importlib import import_module
    compat = import_module(kit.MODULE + ".compat")
    return [fc for act in bpy.data.actions for fc in compat.action_fcurves(act)]


def _edit(action, ui_type):
    for fc in _actions():
        fc.select = True
        if action == "COPY":
            for kp in fc.keyframe_points:
                kp.select_control_point = kp.select_left_handle = kp.select_right_handle = True
    with kr.Editor(ui_type):
        return bpy.ops.allset.key_edit(action=action)


def _object_mode():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')


def _rig(tag, names=("hips", "spine", "head")):
    """A skeleton of three joints one above the other, their axes turned off the world's."""
    _object_mode()
    data = bpy.data.armatures.new(tag)
    arm = bpy.data.objects.new(tag, data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    parent = None
    for i, name in enumerate(names):
        bone = data.edit_bones.new(name)
        bone.head, bone.tail, bone.roll, bone.parent = (0, 0, i), (0, 0.1, i + 1), 0.3, parent
        parent = bone
    bpy.ops.object.mode_set(mode='POSE')
    for pb in arm.pose.bones:
        pb.rotation_mode = 'XYZ'
    return arm


def _key(node, first, last):
    """rotation_euler X keyed ``first`` at 1 and ``last`` at 10 (Y and Z 0)."""
    for t, v in ((1, first), (10, last)):
        node.rotation_euler = (v, 0.0, 0.0)
        node.keyframe_insert("rotation_euler", frame=t)


def _joints(arm, picked, active):
    gj._pose(arm)
    for i, pb in enumerate(arm.pose.bones):
        cb.set_bone_selected(pb, i in picked)
    arm.data.bones.active = arm.pose.bones[active].bone


def _keys(ob, path, index=0):
    fc = next((fc for fc in kit.fcurves(ob) or () if fc.data_path == path and fc.array_index == index), None)
    return None if fc is None else [(round(kp.co.x, 2), round(kp.co.y, 3)) for kp in fc.keyframe_points]


def _bone_keys(arm):
    return [_keys(arm, pb.path_from_id("rotation_euler")) for pb in arm.pose.bones]


def test_a_pose_goes_back_onto_its_joints_with_a_joint_without_keys_picked():
    bad = {}
    for entry, ui_type in EDITORS.items():
        for active in (0, 1, 2):
            gj._clean()
            arm = _rig("rig")
            _key(arm.pose.bones["hips"], 0.1, 0.2)
            _key(arm.pose.bones["head"], 2.1, 2.2)
            _joints(arm, (0, 1, 2), active)
            bpy.context.scene.frame_set(1)
            jp._ok(_edit("COPY", ui_type))
            bpy.context.scene.frame_set(20)
            jp._ok(_edit("PASTE", ui_type))
            got = _bone_keys(arm)
            if got != [[(1.0, 0.1), (10.0, 0.2), (20.0, 0.1), (29.0, 0.2)], None,
                       [(1.0, 2.1), (10.0, 2.2), (20.0, 2.1), (29.0, 2.2)]]:
                bad[(entry, active)] = got
    assert not bad, bad


def _cube(name):
    _object_mode()
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.object
    ob.name = name
    return ob


def _second(kind):
    """(object, its datablock with two keys, 30 at 1 and 60 at 10, path): no key on the object's own channels."""
    if kind == "camera":
        data = bpy.data.cameras.new("second")
        ob = bpy.data.objects.new("second", data)
        bpy.context.scene.collection.objects.link(ob)
        idb, owner, path = data, data, "lens"
    else:
        ob = _cube("second")
        if kind == "shape":
            ob.shape_key_add(name="Basis")
            owner, path = ob.shape_key_add(name="smile"), "value"
            owner.slider_max = 100.0
            idb = ob.data.shape_keys
        else:
            idb = owner = bpy.data.materials.new("second")
            ob.data.materials.append(owner)
            path = "roughness"
    for t, v in ((1, 0.25), (10, 0.75)) if kind != "camera" else ((1, 30.0), (10, 60.0)):
        setattr(owner, path, v)
        owner.keyframe_insert(path, frame=t)
    return ob, idb, 'key_blocks["smile"].value' if kind == "shape" else path


def test_keys_of_an_object_and_of_another_one_s_camera_shape_or_material_go_back():
    bad = {}
    for entry, ui_type in EDITORS.items():
        for kind in ("camera", "shape", "material"):
            for lead in (0, 1):
                gj._clean()
                first = _cube("first")
                for t, x in ((1, 2.0), (10, 5.0)):
                    first.location.x = x
                    first.keyframe_insert("location", index=0, frame=t)
                second, idb, path = _second(kind)
                jp.hs.pick(*((second, first) if lead == 0 else (first, second)))
                bpy.context.scene.frame_set(1)
                jp._ok(_edit("COPY", ui_type))
                bpy.context.scene.frame_set(20)
                jp._ok(_edit("PASTE", ui_type))
                a, b = (30.0, 60.0) if kind == "camera" else (0.25, 0.75)
                got = _keys(first, "location"), _keys(idb, path), _keys(second, "location")
                if got != ([(1.0, 2.0), (10.0, 5.0), (20.0, 2.0), (29.0, 5.0)],
                           [(1.0, a), (10.0, b), (20.0, a), (29.0, b)], None):
                    bad[(entry, kind, lead)] = got
    assert not bad, bad


def test_a_material_s_keys_go_onto_another_material_with_a_node_that_goes_by_channel():
    """A cube with keys and a material's keys onto a cube without keys and with another keyed material: the cube gets
    curves of its own and the material the copied material's keys."""
    for entry, ui_type in EDITORS.items():
        gj._clean()
        ob, mat, path = _second("material")
        for t, x in ((1, 2.0), (10, 5.0)):
            ob.location.x = x
            ob.keyframe_insert("location", index=0, frame=t)
        mat.name = "first material"
        ob.name = "first"
        other, into, path = _second("material")
        jp.hs.pick(ob)
        bpy.context.scene.frame_set(1)
        jp._ok(_edit("COPY", ui_type))
        jp.hs.pick(other)
        bpy.context.scene.frame_set(20)
        jp._ok(_edit("PASTE", ui_type))
        got = _keys(into, path), _keys(other, "location")
        assert got == ([(1.0, 0.25), (10.0, 0.75), (20.0, 0.25), (29.0, 0.75)],
                       [(20.0, 2.0), (29.0, 5.0)]), (entry, got)


def test_shape_and_material_keys_of_one_object_both_go_back():
    for entry, ui_type in EDITORS.items():
        gj._clean()
        ob, keys, path = _second("shape")
        mat = bpy.data.materials.new("mat")
        ob.data.materials.append(mat)
        for t, v in ((1, 0.2), (10, 0.6)):
            mat.roughness = v
            mat.keyframe_insert("roughness", frame=t)
        jp.hs.pick(ob)
        bpy.context.scene.frame_set(1)
        jp._ok(_edit("COPY", ui_type))
        bpy.context.scene.frame_set(20)
        jp._ok(_edit("PASTE", ui_type))
        assert _keys(keys, path) == [(1.0, 0.25), (10.0, 0.75), (20.0, 0.25), (29.0, 0.75)], (entry, _keys(keys, path))
        assert _keys(mat, "roughness") == [(1.0, 0.2), (10.0, 0.6), (20.0, 0.2), (29.0, 0.6)], (
            entry, _keys(mat, "roughness"))


def _from_a_to_b(ui_type, names, active, picked, into):
    """The Rotate X curve values at 1 of a second skeleton's joints after a pose of the first is pasted onto it."""
    with kr.Editor('DOPESHEET'):
        bpy.context.space_data.dopesheet.show_only_selected = True
    gj._clean()
    a, b = _rig("charA"), _rig("charB", names)
    for i in range(3):
        _key(a.pose.bones[i], 0.1 + i, 0.2 + i)
        _key(b.pose.bones[i], 10.0, 11.0)
    _joints(a, (0, 1, 2), active)
    bpy.context.scene.frame_set(1)
    jp._ok(_edit("COPY", ui_type))
    _joints(b, picked, into)
    bpy.context.scene.frame_set(1)
    jp._ok(_edit("PASTE", ui_type))
    return [keys[0][1] for keys in _bone_keys(b)]


def test_a_pose_goes_onto_another_skeleton_joint_by_joint():
    """In the skeleton's order whichever joints are active, with the same names or others. Fewer joints than copied
    take the first ones, like Maya, also when a joint of their name was copied."""
    bad = {}
    for entry, ui_type in EDITORS.items():
        for names in (("hips", "spine", "head"), ("a", "b", "c")):
            for active in (0, 1, 2):
                for into in (0, 1, 2):
                    got = _from_a_to_b(ui_type, names, active, (0, 1, 2), into)
                    if got != [0.1, 1.1, 2.1]:
                        bad[(entry, names, active, into)] = got
        for picked, want in {(1,): [10.0, 0.1, 10.0], (0, 2): [0.1, 10.0, 1.1]}.items():
            got = _from_a_to_b(ui_type, ("hips", "spine", "head"), 0, picked, picked[0])
            if got != want:
                bad[(entry, picked)] = got
    assert not bad, bad


# (scene, nodes copied in pick order ("-" = without keys), nodes pasted onto in pick order, the ones of them that have
# keys though not copied, {node: the copied node whose keys it takes} for the Key menu and the Time Slider, the same for
# the key editors; None = as the Key menu)
PAIRS = (
    ("the same selection", "a -b c", "a b c", "", {"a": "a", "c": "c"}, None),
    ("the same nodes in another order", "a -b c", "c a b", "", {"a": "a", "c": "c"}, None),
    ("the same nodes, the one without keys first", "a -b c", "b c a", "", {"a": "a", "c": "c"}, None),
    ("the copied ones with keys", "a -b c", "c a", "", {"a": "a", "c": "c"}, None),
    ("others, one without keys copied", "a -b c", "f e d", "", {"f": "a", "d": "c"}, {"f": "a", "e": "c"}),
    ("others without keys", "a b c", "d e f", "", {"d": "a", "e": "b", "f": "c"}, None),
    ("others with keys", "a b c", "d e f", "d e f", {"d": "a", "e": "b", "f": "c"}, None),
    ("others the other way round", "a b c", "f e d", "d e f", {"f": "a", "e": "b", "d": "c"}, None),
    ("fewer nodes", "a b c", "d e", "", {"d": "a", "e": "b"}, None),
    ("more nodes", "a b", "d e f g", "", {"d": "a", "e": "b"}, None),
    ("one onto three", "a", "d e f", "", {"d": "a", "e": "a", "f": "a"}, None),
    ("one of the copied", "a b c", "b", "", {"b": "a"}, {"b": "b"}),
    ("a copied one and one without keys", "a b c", "b d", "", {"b": "a", "d": "b"}, {"b": "b"}),
    ("one with keys and a copied one", "a b", "d b", "d", {"d": "a", "b": "b"}, None),
)
VALUE = {"a": 1.0, "b": 2.0, "c": 3.0}
# The Dope Sheet follows the Graph Editor's rule in every scene
FOLLOWS = {"Dope Sheet Paste": "Graph Editor Paste"}


def _order(names):
    """Pick the cubes ``names``, first pick first: the last one is active."""
    from importlib import import_module
    obs = [bpy.data.objects[name] for name in names]
    jp.hs.pick(*obs)
    bpy.context.view_layer.objects.active = obs[-1]
    import_module(kit.MODULE + ".operators.pick_order").set_order(bpy.context, obs)


def _paired(copied, onto, keyed, copy, paste):
    """{node: the copied node whose keys it got}: Translate X keys at 1 and 10 pasted at 20."""
    gj._clean()
    for name in "abcdefg":
        _cube(name)
    copied = copied.split()
    for name in [n for n in copied if n[0] != "-"] + keyed.split():
        for t in (1, 10):
            bpy.data.objects[name].location.x = VALUE.get(name, 9.0)
            bpy.data.objects[name].keyframe_insert("location", index=0, frame=t)
    _order([n.strip("-") for n in copied])
    bpy.context.scene.frame_set(1)
    copy()
    _order(onto.split())
    bpy.context.scene.frame_set(20)
    paste()
    out = {}
    for name in "abcdefg":
        new = [v for t, v in _keys(bpy.data.objects[name], "location") or () if t in (20.0, 29.0)]
        if new:
            out[name] = next(n for n, v in VALUE.items() if [v] * 2 == new)
    return out


def test_which_node_takes_which():
    with kr.Editor('DOPESHEET'):
        bpy.context.space_data.dopesheet.show_only_selected = True
    key_copy = lambda: jp.COPIES["Key > Copy Keys"](None)
    runs = {
        "Key > Paste Keys": (key_copy, lambda: jp.PASTES["Key > Paste Keys"](None)),
        "Time Slider Paste": (key_copy, lambda: jp.PASTES["Time Slider Paste"](None)),
        "Graph Editor Paste": (lambda: jp._ok(_edit("COPY", 'FCURVES')), lambda: jp._ok(_edit("PASTE", 'FCURVES'))),
        "Dope Sheet Paste": (lambda: jp._ok(_edit("COPY", 'DOPESHEET')), lambda: jp._ok(_edit("PASTE", 'DOPESHEET'))),
    }
    assert set(FOLLOWS) < set(runs)
    bad = {}
    for scene, copied, onto, keyed, menu, editor in PAIRS:
        for entry, (copy, paste) in runs.items():
            want = menu if editor is None or entry in ("Key > Paste Keys", "Time Slider Paste") else editor
            got = _paired(copied, onto, keyed, copy, paste)
            if got != want:
                bad[(scene, entry)] = got
    assert not bad, bad


def test_a_hidden_node_keeps_its_place():
    """Three cubes picked b a c, a hidden; pasted onto e d f, d hidden: e takes b's keys, d a's, f c's."""
    from importlib import import_module
    dag = import_module(kit.MODULE + ".operators.dag")
    bad = {}
    for entry in ("Key > Paste Keys", "Time Slider Paste"):
        gj._clean()
        for name in "abcdef":
            _cube(name)
        for name in "abc":
            for t in (1, 10):
                bpy.data.objects[name].location.x = VALUE[name]
                bpy.data.objects[name].keyframe_insert("location", index=0, frame=t)
        bpy.data.objects["a"].hide_set(True)
        bpy.data.objects["d"].hide_set(True)
        dag.set_picked(bpy.context, [bpy.data.objects[name] for name in "bac"])
        bpy.context.scene.frame_set(1)
        jp.COPIES["Key > Copy Keys"](None)
        dag.set_picked(bpy.context, [bpy.data.objects[name] for name in "edf"])
        bpy.context.scene.frame_set(20)
        jp.PASTES[entry](None)
        got = {name: _keys(bpy.data.objects[name], "location") for name in "edf"}
        want = {"e": [(20.0, 2.0), (29.0, 2.0)], "d": [(20.0, 1.0), (29.0, 1.0)], "f": [(20.0, 3.0), (29.0, 3.0)]}
        if got != want:
            bad[entry] = got
    assert not bad, bad


# --- the keys outside the paste --------------------------------------------------------------------------------------

DEG = math.pi / 180.0
# target -> its rotation curves' keys after the pasted times, (time, value)
LATE = {
    "spin": (((60, 0.0), (80, 720 * DEG)), ((60, 0.1), (80, 0.2)), ((60, 0.0), (80, -400 * DEG))),
    "steps": (((60, 0.0), (65, 170 * DEG), (70, 340 * DEG), (80, 720 * DEG)),) * 3,
    "apart": (((60, 0.0), (80, 0.7)), ((65, 0.1), (75, 0.4)), ((70, 0.2),)),
}
QUATERNION = (((60, 1.0), (80, 0.5)), ((60, 0.0), (80, 0.5)), ((60, 0.0), (80, 0.5)), ((60, 0.0), (80, 0.5)))


def _set_curves(node, path, rows):
    for i, keys in enumerate(rows):
        for t, v in keys:
            getattr(node, path)[i] = v
            node.keyframe_insert(path, index=i, frame=t)
    for fc in jp._curves(node, (path,)):
        for kp in fc.keyframe_points:
            kp.interpolation, kp.easing, kp.back, kp.amplitude, kp.period = 'BACK', 'EASE_IN', 3.0, 1.5, 7.0
        fc.update()


def _late(node, path, shift=0):
    """Per curve (time, value, easing, back, amplitude, period) of the keys that were there."""
    return [[(round(kp.co.x - shift, 2), round(kp.co.y, 4), kp.interpolation, kp.easing, round(kp.back, 2),
              round(kp.amplitude, 2), round(kp.period, 2)) for kp in fc.keyframe_points if kp.co.x > 40]
            for fc in sorted(jp._curves(node, (path,)), key=lambda fc: fc.array_index)]


def _paste_before(paste, target, rows, path="rotation_euler"):
    """The late keys of a joint before and after Rotate X Y Z of an object, 10 20 30 at 1 and -40 50 70 at 10, are
    pasted at 1 with ``paste``, and the Rotate shown at the pasted keys."""
    gj._clean()
    a, b = jp._node("object"), jp._node(target)
    if path == "rotation_quaternion":
        b[1].rotation_mode = 'QUATERNION'
    gj._pick(*a)
    for t, values in jp.KEYS:
        for axis, v in zip("XYZ", values):
            cmds.setKeyframe(a[1].name, at="rotate" + axis, t=t, v=v)
    gj._pick(*b)
    _set_curves(b[1], path, rows)
    before = _late(b[1], path)
    gj._pick(*a)
    bpy.context.scene.frame_set(1)
    jp.COPIES[jp.COPY_FOR.get(paste, "Key > Copy Keys")](a[1])
    gj._pick(*b)
    for fc in jp._curves(b[1], (path,)):
        fc.select = True
    bpy.context.scene.frame_set(1)
    if paste.startswith("Channel Box"):
        jp._cb_paste(b[1], ["rx", "ry", "rz"])
    else:
        jp.PASTES[paste](b[1])
    # the Channel Box's paste moves the later keys by the pasted length
    return b[1], before, _late(b[1], path, 9 if paste.startswith("Channel Box") else 0)


def test_the_keys_outside_the_pasted_times_stay():
    bad = {}
    with kr.Editor('DOPESHEET'):            # else the keys go back onto the node they came from too, which is shown
        bpy.context.space_data.dopesheet.show_only_selected = True
    for paste in jp.PASTES:
        for target in ("object", "along X", "off axis"):
            for kind, rows in LATE.items():
                node, before, after = _paste_before(paste, target, rows)
                wanted = [[(float(t), round(v, 4), 'BACK', 'EASE_IN', 3.0, 1.5, 7.0) for t, v in keys] for keys in rows]
                assert before == wanted, (target, kind, before)
                if after != wanted:
                    bad[(paste, target, kind)] = after
                if not paste.startswith("Channel Box"):         # it joins the keys to the curve's value there
                    for t, values in jp.KEYS:
                        if not gj._close(jp._rotate(node, t), values, jp.TOL):
                            bad[(paste, target, kind, t)] = jp._rotate(node, t)
        for target in ("object", "off axis"):
            _node, before, after = _paste_before(paste, target, QUATERNION, "rotation_quaternion")
            if after != before or len(after) != 4 or [len(keys) for keys in after] != [2] * 4:
                bad[(paste, target, "quaternion")] = after
    assert not bad, bad


# the keys at 1, 15, 25, 60, 80 and 100 of a node's Rotate curves; three keys at 1, 5 and 10 are pasted at 20
THERE = (((1, 0), (15, 30), (25, 200), (60, 0), (80, 720), (100, 340)),
         ((1, 0), (25, 200), (60, 0), (80, 720)),
         ((15, 170), (60, 90), (80, 720), (100, -200)))
# (method, options) -> {time of a key there: its time after the paste} for the keys that stay, the times pasted
METHODS = {
    ("Merge", ()): ({1: 1, 15: 15, 25: 25, 60: 60, 80: 80, 100: 100}, (20, 24, 29)),
    ("Insert", ()): ({1: 1, 15: 15, 25: 34, 60: 69, 80: 89, 100: 109}, (20, 24, 29)),
    ("Replace", ()): ({1: 1, 15: 15, 60: 60, 80: 80, 100: 100}, (20, 24, 29)),
    ("Replace", (("time_range", "Start/End"), ("start", 10.0), ("end", 40.0))): (
        {1: 1, 60: 60, 80: 80, 100: 100}, (10, 14, 19)),
    ("Replace", (("replace_region", "Entire curve"),)): ({}, (20, 24, 29)),
}


def test_every_method_keeps_the_keys_it_does_not_name():
    """A cube, a joint along its bone, one whose three curves hold Rotate together: each curve keeps its own times (a
    key at 60 on one is none on the next) and its values, 720 degrees too; new keys only where some were pasted."""
    bad = {}
    for target in ("object", "along X", "off axis"):
        for (method, options), (stay, new) in METHODS.items():
            gj._clean()
            a, b = jp._node("object"), jp._node(target)
            gj._pick(*a)
            for t, v in ((1, 10.0), (5, 25.0), (10, -40.0)):
                for axis in "XYZ":
                    cmds.setKeyframe(a[1].name, at="rotate" + axis, t=t, v=v)
            jp.COPIES["Key > Copy Keys"](a[1])
            gj._pick(*b)
            b[1].rotation_mode = 'XYZ'
            _set_curves(b[1], "rotation_euler", [[(t, v * DEG) for t, v in keys] for keys in THERE])
            bpy.context.scene.frame_set(20)
            assert key_scope.paste_scope(bpy.context, method=method, **dict(options)) == 9
            got, want = [], []
            for fc, keys in zip(sorted(jp._curves(b[1]), key=lambda fc: fc.array_index), THERE):
                got.append({round(kp.co.x): round(math.degrees(kp.co.y), 2) for kp in fc.keyframe_points})
                want.append({**{stay[t]: float(v) for t, v in keys if t in stay}, **{t: got[-1].get(t) for t in new}})
            if got != want:
                bad[(target, method, options)] = got
            if not all(gj._close(jp._rotate(b[1], t), (v,) * 3, jp.TOL) for t, v in zip(new, (10.0, 25.0, -40.0))):
                bad[(target, method, options, "values")] = [jp._rotate(b[1], t) for t in new]
    assert not bad, bad


def test_a_pasted_spin_keeps_its_turns():
    """Rotate X 0 170 340 720 with Rotate Y and Z keyed at the ends only, pasted later on the same node: the same keys
    again, on each curve at its own times, from every entry; pasted from a cube onto a joint: the same turns."""
    spin = (((1, 0), (7, 170), (13, 340), (21, 720)), ((1, 5), (21, 5)), ((1, 0), (21, 0)))
    want = [{31: 0.0, 37: 170.0, 43: 340.0, 51: 720.0}, {31: 5.0, 51: 5.0}, {31: 0.0, 51: 0.0}]
    bad = {}
    for target in ("object", "along X", "off axis"):
        for copy, paste in (("Key > Copy Keys", "Key > Paste Keys"), ("Key > Copy Keys", "Time Slider Paste")):
            gj._clean()
            node = jp._node(target)
            gj._pick(*node)
            node[1].rotation_mode = 'XYZ'
            _set_curves(node[1], "rotation_euler", [[(t, v * DEG) for t, v in keys] for keys in spin])
            bpy.context.scene.frame_set(1)
            jp.COPIES[copy](node[1])
            bpy.context.scene.frame_set(31)
            jp.PASTES[paste](node[1])
            got = [{round(kp.co.x): round(math.degrees(kp.co.y), 2) + 0.0 for kp in fc.keyframe_points if kp.co.x > 30}
                   for fc in sorted(jp._curves(node[1]), key=lambda fc: fc.array_index)]
            if got != want:
                bad[(target, paste)] = got
    for target in ("along X", "off axis"):
        gj._clean()
        a, b = jp._node("object"), jp._node(target)
        gj._pick(*a)
        a[1].rotation_mode = 'XYZ'
        _set_curves(a[1], "rotation_euler", [[(t, v * DEG) for t, v in keys] for keys in spin])
        bpy.context.scene.frame_set(1)
        jp.COPIES["Key > Copy Keys"](a[1])
        gj._pick(*b)
        b[1].rotation_mode = 'XYZ'
        jp.PASTES["Key > Paste Keys"](b[1])
        ends = [[math.degrees(kp.co.y) for kp in fc.keyframe_points if round(kp.co.x) in (1, 21)]
                for fc in jp._curves(b[1])]
        if max(abs(keys[-1] - keys[0]) for keys in ends) < 700.0:
            bad[(target, "from a cube")] = ends
    assert not bad, bad


# method -> (Rotate X shown at 1, 5, 14 and 40, the times of the joint's keys) after Rotate X 10 at 1 and -40 at 10 is
# pasted at 5 onto a joint keyed at 1, 5 and 40 with Rotate X 1 2 3, Y 11 12 13, Z 21 22 23
ONE_CHANNEL = {
    "Merge": ((1.0, 10.0, -40.0, 3.0), (1, 5, 14, 40)),
    "Replace": ((1.0, 10.0, -40.0, 3.0), (1, 5, 14, 40)),
    "Insert": ((1.0, 10.0, -40.0, None), (1, 5, 14, 40, 49)),
}


def test_one_pasted_channel_leaves_the_other_two():
    """Rotate X alone onto a joint whose three curves hold Rotate together: Y and Z show what they showed."""
    bad = {}
    for method, (want, times) in ONE_CHANNEL.items():
        gj._clean()
        a, b = jp._node("object"), jp._node("off axis")
        gj._pick(*a)
        for t, v in ((1, 10.0), (10, -40.0)):
            cmds.setKeyframe(a[1].name, at="rotateX", t=t, v=v)
        gj._pick(*b)
        for t, values in ((1, (1.0, 11.0, 21.0)), (5, (2.0, 12.0, 22.0)), (40, (3.0, 13.0, 23.0))):
            for axis, v in zip("XYZ", values):
                cmds.setKeyframe(b[1].name, at="rotate" + axis, t=t, v=v)
        others = {t: jp._rotate(b[1], t)[1:] for t in (1, 5, 14, 40)}
        gj._pick(*a)
        jp.COPIES["Key > Copy Keys"](a[1])
        gj._pick(*b)
        bpy.context.scene.frame_set(5)
        assert key_scope.paste_scope(bpy.context, method=method) == 2
        got = {tuple(round(kp.co.x) for kp in fc.keyframe_points) for fc in jp._curves(b[1])}
        if got != {times}:
            bad[(method, "times")] = got
        for t, x in zip((1, 5, 14, 40), want):
            shown = jp._rotate(b[1], t)
            if x is not None and abs(shown[0] - x) > jp.TOL or not gj._close(shown[1:], others[t], jp.TOL):
                bad[(method, t)] = shown, others[t]
        if method == "Insert" and abs(jp._rotate(b[1], 49)[0] - 3.0) > jp.TOL:
            bad[(method, 49)] = jp._rotate(b[1], 49)
    assert not bad, bad
