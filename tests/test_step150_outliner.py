"""#96: the kit's Maya Graph Editor outliner — Maya attribute names (Visibility, not Hide
Viewport), joints and blendShape nodes as their own rows, Maya's highlight rule (only picked rows, not every
attribute of a selected node), scrolling, a click on a joint row shows only its curves."""

import types
from importlib import import_module

import bpy

import kit

chrome = import_module(kit.MODULE + ".ui.editor_chrome")
cb = import_module(kit.MODULE + ".ui.channel_box")
outer = import_module(kit.MODULE + ".ui.graph_outliner")


def _clear():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for coll in (bpy.data.meshes, bpy.data.armatures, bpy.data.actions):     # their shape keys go with them
        for d in list(coll):
            coll.remove(d)
    chrome._expanded.clear()
    chrome._scroll.clear()
    chrome._picked["ids"], chrome._picked["sig"] = set(), None


def _space(only_selected=False):
    return types.SimpleNamespace(dopesheet=types.SimpleNamespace(show_only_selected=only_selected,
                                                                 show_hidden=False, filter_text=""))


def _ctx(space=None):
    return types.SimpleNamespace(scene=bpy.context.scene, space_data=space or _space(), area=None)


def _cube(name="pCube1"):
    ob = bpy.data.objects.new(name, bpy.data.meshes.new(name + "Shape"))
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _rig():
    """pCube1 keyed on translateX + visibility, joint1 / joint2 keyed (joint3 not), a blendShape1 on pSphere1."""
    _clear()
    cube = _cube()
    cube.keyframe_insert("location", index=0, frame=1)
    cube.keyframe_insert("hide_viewport", frame=1)
    arm = bpy.data.objects.new("skeleton1", bpy.data.armatures.new("skeleton1"))
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='EDIT')
    for i, name in enumerate(("joint1", "joint2", "joint3")):
        eb = arm.data.edit_bones.new(name)
        eb.head, eb.tail = (0, 0, i), (0, 0, i + 1)
    bpy.ops.object.mode_set(mode='OBJECT')
    for name in ("joint1", "joint2"):
        pb = arm.pose.bones[name]
        pb.rotation_mode = 'XYZ'                                    # a Maya joint's Rotate Order
        pb.keyframe_insert("rotation_euler", index=2, frame=1)     # keyed before translate: listed after it
        pb.keyframe_insert("location", index=1, frame=1)
    sphere = _cube("pSphere1")
    sphere.shape_key_add(name="Basis")
    smile = sphere.shape_key_add(name="smile")
    sphere.data.shape_keys.name = "blendShape1"
    smile.keyframe_insert("value", frame=1)
    for ob in bpy.context.scene.objects:
        ob.select_set(False)
    return cube, arm, sphere


def _labels(rows):
    return [(k, n.name if k != "ATTR" else chrome.attr_label(fc)) for k, n, fc in rows]


def test_maya_names_visibility_not_hide_viewport():
    cube, _arm, _sphere = _rig()
    fcs = chrome.object_curves(cube)
    assert [chrome.attr_label(fc) for fc in fcs] == ["Translate X", "Visibility"], \
        [chrome.attr_label(fc) for fc in fcs]
    cube.keyframe_insert("hide_render", frame=1)
    cube.keyframe_insert("scale", index=2, frame=1)
    labels = [chrome.attr_label(fc) for fc in chrome.object_curves(cube)]
    assert "Primary Visibility" in labels and "Scale Z" in labels, labels
    assert not any("Hide" in s for s in labels), labels


def test_joint_and_blendshape_rows():
    _rig()
    rows = chrome.rows(_ctx(), _space())
    assert _labels(rows) == [
        ("OBJECT", "pCube1"), ("ATTR", "Translate X"), ("ATTR", "Visibility"),
        ("SHAPES", "blendShape1"), ("ATTR", "smile"),
        ("JOINT", "joint1"), ("ATTR", "Translate Z"), ("ATTR", "Rotate Y"),
        ("JOINT", "joint2"), ("ATTR", "Translate Z"), ("ATTR", "Rotate Y")], _labels(rows)
    # a joint's curve is named by the Channel Box channel that keys it, in the joint's own axes (a root joint up
    # the world Z: its bone location Y is Translate Z, its bone Euler Z is Rotate Y)
    arm = bpy.data.objects["skeleton1"]
    for kind, node, fc in rows:
        if kind != "ATTR" or not fc.data_path.startswith("pose.bones"):
            continue
        pb = arm.pose.bones[fc.data_path.split('"')[1]]
        keys = [k for k in ("tx", "ty", "tz", "rx", "ry", "rz") if cb.fcurve(pb, k) == fc]
        assert len(keys) == 1 and cb.channel_label(keys[0]) == chrome.attr_label(fc), (keys, chrome.attr_label(fc))
    # the armature has no curves of its own: no "skeleton1" row (Maya: joints are the nodes); joint3 isn't keyed
    chrome._expanded[("JOINT", "skeleton1", "joint1")] = False
    assert ("ATTR", "Translate Z") in _labels(chrome.rows(_ctx(), _space())) and \
        len(chrome.rows(_ctx(), _space())) == len(rows) - 2


def test_only_selected_lists_selected_joints_in_pose_mode():
    _cube_ob, arm, _sphere = _rig()
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    names = [n.name for k, n, _fc in chrome.rows(_ctx(_space(True)), _space(True)) if k != "ATTR"]
    assert names == [], names       # object mode, no joint selected: Blender's filter draws none of their curves
    bpy.ops.object.mode_set(mode='POSE')
    try:
        for pb in arm.pose.bones:
            chrome_cb = import_module(kit.MODULE + ".ui.channel_box")
            chrome_cb.set_bone_selected(pb, pb.name == "joint2")
        names = [n.name for k, n, _fc in chrome.rows(_ctx(_space(True)), _space(True)) if k != "ATTR"]
        assert names == ["joint2"], names
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')


def test_highlight_only_picked_rows():
    cube, _arm, _sphere = _rig()
    cube.select_set(True)
    ctx = _ctx()
    rows = chrome.rows(ctx, ctx.space_data)

    def lit():
        picked = chrome.picked_ids(ctx, rows)
        return [chrome.attr_label(fc) if k == "ATTR" else n.name for k, n, fc in rows
                if chrome.highlighted(k, chrome.row_id((k, n, fc)),
                                      k != "ATTR" and chrome.node_selected(ctx, k, n), picked)]
    # nothing picked: the selected node only (Maya e02_graph_editor_win1.png), never its attribute rows
    assert lit() == ["pCube1"], lit()
    assert all(fc.select for fc in chrome.object_curves(cube))       # Blender: every curve selected
    tx = next(r for r in rows if r[0] == "ATTR" and chrome.attr_label(r[2]) == "Translate X")
    chrome.pick_row(ctx, tx)
    assert lit() == ["Translate X"], lit()
    smile = next(r for r in rows if r[0] == "SHAPES")
    chrome.pick_row(ctx, smile, ctrl=True)
    assert lit() == ["Translate X", "blendShape1"], lit()
    chrome.pick_row(ctx, tx, ctrl=True)
    assert lit() == ["blendShape1"], lit()
    # a new scene selection = a new load: picks are dropped, the selected nodes light up again
    cube.select_set(False)
    assert lit() == [], lit()


def _six_channels():
    """pCube1 and pCube2, each keyed on Translate X / Y / Z and Rotate X / Y / Z."""
    _clear()
    cubes = []
    for name in ("pCube1", "pCube2"):
        cube = _cube(name)
        cube.rotation_mode = 'XYZ'
        for path in ("location", "rotation_euler"):
            for i in range(3):
                cube.keyframe_insert(path, index=i, frame=1)
        cubes.append(cube)
    return cubes


def _row_names(rows):
    return [chrome.attr_label(fc) if k == "ATTR" else n.name for k, n, fc in rows]


# The list rows by a short name: "1" = the pCube1 row, "1TX" = pCube1's Translate X, "2RZ" = pCube2's Rotate Z.
SHORT = ["1", "1TX", "1TY", "1TZ", "1RX", "1RY", "1RZ", "2", "2TX", "2TY", "2TZ", "2RX", "2RY", "2RZ"]
ALL_1 = "1TX 1TY 1TZ 1RX 1RY 1RZ"
ALL_2 = "2TX 2TY 2TZ 2RX 2RY 2RZ"
# (clicks, the rows picked after the last click, the curves shown; None = the picked rows). A click is a row name,
# with "C+" (Ctrl), "S+" (Shift) or "CS+" (Ctrl + Shift) in front. Like Maya's Graph Editor outliner.
SHIFT_CASES = [
    # one object: Shift and Ctrl + Shift add the rows up to the nearest picked row
    ("1TX S+1TZ", "1TX 1TY 1TZ", None),
    ("1TX C+1RZ S+1TZ", "1TX 1TY 1TZ 1RZ", None),
    ("1RX C+1TX S+1TZ", "1TX 1TZ 1RX", None),
    ("1TX C+1RZ C+1TY S+1RX", "1TX 1TY 1TZ 1RX 1RZ", None),
    ("1TX S+1TZ C+1TY S+1RY", "1TX 1TZ 1RX 1RY", None),
    ("1TX C+1RZ C+1TX S+1TZ", "1TZ 1RX 1RY 1RZ", None),
    ("1TY C+1TY S+1RX", "1RX", None),                           # nothing picked: only the clicked row
    ("1RZ C+1TX CS+1TZ", "1TX 1TY 1TZ 1RZ", None),
    ("1TX C+1RZ CS+1RX", "1TX 1RX 1RY 1RZ", None),
    ("1TX C+1TZ CS+1RY", "1TX 1TZ 1RX 1RY", None),
    ("1TX C+1RZ S+1RZ", ALL_1, None),                           # a picked row: up to the nearest other picked row
    # a second Shift click never takes rows out
    ("1TX S+1RY S+1TZ", "1TX 1TY 1TZ 1RX 1RY", None),
    ("1TX S+1RZ S+1TY", ALL_1, None),
    ("1RZ S+1TY S+1RX", "1TY 1TZ 1RX 1RY 1RZ", None),
    # two picked rows equally near: the upper one, whichever was clicked last
    ("1TX C+1RY S+1TZ", "1TX 1TY 1TZ 1RY", None),
    ("1RY C+1TX S+1TZ", "1TX 1TY 1TZ 1RY", None),
    ("1TY C+1RZ S+1RX", "1TY 1TZ 1RX 1RZ", None),
    ("1RZ C+1TY S+1RX", "1TY 1TZ 1RX 1RZ", None),
    ("1TX C+1TZ S+1TY", "1TX 1TY 1TZ", None),
    # a node row inside the range is picked too, and all its curves are shown
    ("1RZ S+2TX", "1RZ 2 2TX", "1RZ " + ALL_2),
    ("2TX S+1RZ", "1RZ 2 2TX", "1RZ " + ALL_2),
    ("1RY S+2TY", "1RY 1RZ 2 2TX 2TY", "1RY 1RZ " + ALL_2),
    # from a node row
    ("1 S+2TY", "1 " + ALL_1 + " 2 2TX 2TY", ALL_1 + " " + ALL_2),
    ("1 S+1TZ", "1 1TX 1TY 1TZ", ALL_1),
    ("2 S+1RY", "1RY 1RZ 2", "1RY 1RZ " + ALL_2),
    ("1 S+2", "1 " + ALL_1 + " 2", ALL_1 + " " + ALL_2),
    # asked again in the two-object scene
    ("1TX S+1TZ", "1TX 1TY 1TZ", None),
    ("1TX C+1RZ S+1TZ", "1TX 1TY 1TZ 1RZ", None),
]


def test_shift_click_adds_up_to_the_nearest_picked_row():
    """#1039: Shift + click and Ctrl + Shift + click both add the rows between the clicked row and the nearest other
    picked row, like Maya: picked rows stay, two picked rows equally near give the upper one, a node row inside the
    range is picked with all its curves, and with nothing picked only the clicked row is picked."""
    cube, _other = _six_channels()
    ctx = _ctx()
    rows = chrome.rows(ctx, ctx.space_data)
    six = ["Translate X", "Translate Y", "Translate Z", "Rotate X", "Rotate Y", "Rotate Z"]
    assert _row_names(rows) == ["pCube1"] + six + ["pCube2"] + six, _row_names(rows)

    def lit():
        picked = chrome.picked_ids(ctx, rows)
        return " ".join(SHORT[i] for i, r in enumerate(rows) if chrome.row_id(r) in picked)

    def shown():
        return " ".join(SHORT[i] for i, (k, _n, fc) in enumerate(rows) if k == "ATTR" and fc.select and not fc.hide)

    wrong = []
    for clicks, want_rows, want_curves in SHIFT_CASES:
        for click in clicks.split():
            mods, _plus, name = click.rpartition("+")
            chrome.pick_row(ctx, rows[SHORT.index(name)], ctrl="C" in mods, shift="S" in mods)
        if want_curves is None:
            want_curves = want_rows
        if (lit(), shown()) != (want_rows, want_curves):
            wrong.append(f"{clicks}: rows {lit()} (want {want_rows}), curves {shown()} (want {want_curves})")
    assert not wrong, "\n".join(wrong)
    assert len(SHIFT_CASES) == 28
    # a new scene selection drops the picks: Shift picks only the clicked row, the next Shift click reaches it
    cube.select_set(True)
    chrome.pick_row(ctx, rows[2], shift=True)
    assert lit() == "1TY" and shown() == "1TY", (lit(), shown())
    chrome.pick_row(ctx, rows[4], shift=True)
    assert lit() == "1TY 1TZ 1RX", lit()
    cube.select_set(False)


def test_shift_range_function():
    """The range a Shift click adds: the clicked row to the nearest other picked row, the upper one on a tie."""
    _six_channels()
    ctx = _ctx()
    rows = chrome.rows(ctx, ctx.space_data)
    ids = [chrome.row_id(r) for r in rows]

    def span(picked, at):
        got = outer.row_range(rows, {ids[i] for i in picked}, rows[at])
        return [ids.index(chrome.row_id(r)) for r in got]
    assert span([], 3) == [3]
    assert span([3], 3) == [3]
    assert span([1], 3) == [1, 2, 3]
    assert span([1, 5], 3) == [1, 2, 3]            # equally near: the upper row
    assert span([1, 4], 3) == [3, 4]
    assert span([1, 6], 6) == [1, 2, 3, 4, 5, 6]   # the clicked row itself does not count
    assert span([6, 8], 7) == [6, 7]


def test_click_joint_row_shows_only_its_curves():
    cube, arm, sphere = _rig()
    ctx = _ctx()
    rows = chrome.rows(ctx, ctx.space_data)
    j2 = next(r for r in rows if r[0] == "JOINT" and r[1].name == "joint2")
    chosen = chrome.pick_row(ctx, j2)
    j2_curves = [fc for fc in chrome.object_curves(arm) if 'pose.bones["joint2"]' in fc.data_path]
    assert len(j2_curves) == 2 and chosen == set(j2_curves)
    for fc in chrome.listed_curves(ctx, ctx.space_data):
        on = fc in j2_curves
        assert fc.select == on and fc.hide == (not on), (fc.data_path, fc.select, fc.hide)
    # the blendShape node: its curve lives in the Key ID's action (compat.id_fcurves), shown alone
    shapes = next(r for r in rows if r[0] == "SHAPES")
    chrome.pick_row(ctx, shapes)
    key_fc = chrome.object_curves(sphere.data.shape_keys)
    assert len(key_fc) == 1 and key_fc[0].select and not key_fc[0].hide
    assert all(fc.hide for fc in chrome.object_curves(arm) + chrome.object_curves(cube))


def test_scroll_offset_clamped():
    assert chrome.clamp_scroll(5, 10, 4) == 5
    assert chrome.clamp_scroll(9, 10, 4) == 6           # the last full page
    assert chrome.clamp_scroll(-3, 10, 4) == 0
    assert chrome.clamp_scroll(3, 3, 8) == 0            # a list that fits doesn't scroll
    _rig()
    ctx = _ctx()
    rows = chrome.rows(ctx, ctx.space_data)
    top_pad, h = chrome.metrics(types.SimpleNamespace(height=0))
    region = types.SimpleNamespace(height=-top_pad + 4 * h)       # room for 4 rows
    assert chrome.visible_rows(region) == 4 and len(rows) == 11
    top = chrome.metrics(region)[0]
    first_row_y = top - h // 2
    assert chrome.row_at(ctx, region, first_row_y) == rows[0]
    chrome._scroll[0] = 3
    assert chrome.row_at(ctx, region, first_row_y) == rows[3]
    chrome._scroll[0] = 99
    assert chrome.scroll_offset(ctx, region, len(rows)) == 7
    assert chrome.row_at(ctx, region, first_row_y) == rows[7]
    chrome._scroll.clear()


def test_scroll_operator_safe_without_graph_editor():
    assert hasattr(bpy.ops.allset, "graph_channel_scroll")
    assert bpy.ops.allset.graph_channel_scroll(delta=3) == {'PASS_THROUGH'}
    assert bpy.ops.allset.graph_channel_scroll(delta=-3) == {'PASS_THROUGH'}
