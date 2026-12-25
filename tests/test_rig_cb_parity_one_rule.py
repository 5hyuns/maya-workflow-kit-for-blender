"""Rigging and Channel Box results that match Maya, entry by entry.

- setAttr past a limit: the script command refuses a number past an attribute's hard maximum / below its hard minimum
  with Maya's error, for custom attributes as for deformer attributes, and the attribute keeps its value; a value
  typed in the Channel Box is clamped into the limits instead (15 -> 10, -5 -> 0).
- Joint marquee: a marquee over a whole shown chain picks its top joint only; over a chain whose top joint is hidden
  (Visibility off, or keyed off at the current frame) it picks nothing."""

from importlib import import_module

import bpy

import kit
import test_joint_visibility_key_one_rule as jv


def _mod(name):
    return import_module(kit.MODULE + "." + name)


cmds = jv.cmds
cb = jv.cb
cb_keys = _mod("ui.cb_keys")
mj = _mod("ui.maya_joints")


# --- setAttr past a limit ---------------------------------------------------------------------------------------

def _limited_cube():
    jv._clear()
    cube = cmds.polyCube()[0]
    cmds.addAttr(cube, ln="foo", at="double", min=0, max=10, k=1)
    cmds.setAttr(cube + ".foo", 3)
    return cube


def _raises(run, text):
    try:
        run()
    except RuntimeError as e:
        assert str(e) == text, (str(e), text)
    else:
        raise AssertionError(f"no error: {text}")


def test_set_attr_refuses_a_custom_attribute_past_its_limits():
    cube = _limited_cube()
    _raises(lambda: cmds.setAttr(cube + ".foo", 15),
            f"setAttr: Cannot set the attribute '{cube}.foo' past its maximum value of 10.")
    assert cmds.getAttr(cube + ".foo") == 3
    _raises(lambda: cmds.setAttr(cube + ".foo", -5),
            f"setAttr: Cannot set the attribute '{cube}.foo' below its minimum value of 0.")
    assert cmds.getAttr(cube + ".foo") == 3
    cmds.setAttr(cube + ".foo", 7)
    assert cmds.getAttr(cube + ".foo") == 7


def test_channel_box_typing_clamps_into_the_limits():
    cube = _limited_cube()
    ob = bpy.data.objects[cube]
    for ob_ in bpy.context.selected_objects:
        ob_.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    key = cb_keys.CUSTOM_PREFIX + "foo"
    for typed, want in (("15", 10), ("-5", 0), ("7", 7)):
        cmds.setAttr(cube + ".foo", 3)
        assert cb.apply_entry(key, typed) == 1, typed
        assert cmds.getAttr(cube + ".foo") == want, (typed, cmds.getAttr(cube + ".foo"))


# --- joint marquee ----------------------------------------------------------------------------------------------

WHOLE = [(0, 0), (200, 0), (200, 100), (0, 100)]


def test_a_marquee_picks_the_top_joint_of_a_shown_chain_only():
    arm, j1, _j2 = jv._chain()
    assert mj.region_pick(jv._front_view(), arm, WHOLE) == [j1]
    jv._clear()


def test_a_marquee_over_a_chain_keyed_hidden_picks_nothing():
    arm, j1, _j2 = jv._chain()
    assert cmds.setKeyframe(j1, at="v", t=1, v=1) == 1
    assert cmds.setKeyframe(j1, at="v", t=5, v=0) == 1
    bpy.context.scene.frame_set(1)
    assert mj.region_pick(jv._front_view(), arm, WHOLE) == [j1]
    bpy.context.scene.frame_set(5)
    assert mj.region_pick(jv._front_view(), arm, WHOLE) == []
    jv._clear()


# --- Channel Box relative typing ------------------------------------------------------------------------------

def _cubes(*names):
    jv._clear()
    obs = [bpy.data.objects[cmds.polyCube(n=n)[0]] for n in names]
    for ob in bpy.context.selected_objects:
        ob.select_set(False)
    for ob in obs:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = obs[-1]
    return [ob.name for ob in obs]


def test_relative_typing_on_one_channel():
    (a,) = _cubes("cA")
    for typed, want in (("+=3", 5), ("-=1", 1), ("*=2", 4), ("/=4", 0.5), ("+=-1", 1)):
        cmds.setAttr(a + ".tx", 2)
        assert cb.apply_entry("tx", typed) == 1, typed
        assert abs(cmds.getAttr(a + ".tx") - want) < 1e-6, (typed, cmds.getAttr(a + ".tx"))
    cmds.setAttr(a + ".rx", 30)
    cb.apply_entry("rx", "+=15")
    assert abs(cmds.getAttr(a + ".rx") - 45) < 1e-4, cmds.getAttr(a + ".rx")


def test_relative_typing_adds_to_each_node_and_skips_a_locked_one():
    a, b = _cubes("cA", "cB")
    cmds.setAttr(a + ".tx", 2)
    cmds.setAttr(b + ".tx", 5)
    assert cb.apply_entry("tx", "+=1") == 2
    assert (cmds.getAttr(a + ".tx"), cmds.getAttr(b + ".tx")) == (3, 6)
    cmds.setAttr(a + ".tx", 2)
    cmds.setAttr(b + ".tx", 5)
    cmds.setAttr(b + ".tx", lock=True)
    cb.apply_entry("tx", "+=1")
    assert (cmds.getAttr(a + ".tx"), cmds.getAttr(b + ".tx")) == (3, 5)
    cmds.setAttr(b + ".tx", lock=False)


# --- Mirror Joints names --------------------------------------------------------------------------------------

joints = _mod("operators.joints")


def _named_chain(names):
    from mathutils import Vector
    jv._clear()
    ob = joints.new_skeleton(bpy.context)
    parent, made = None, []
    for i, _n in enumerate(names):
        parent = joints.add_joint(ob, Vector((2.0 + 2 * i, 0.0, float(i))), parent, up=Vector((0, 0, 1)), length=0.5)
        made.append(parent)
    for old, new in zip(made, names):
        ob.data.edit_bones[old].name = new
    return ob


def test_mirror_joints_search_and_replace_names():
    """Every match in a name is replaced (case counts); a root with no match and a name already taken get the next
    number. A child with no match keeps its name in Maya (names only need to be unique under one parent); joint
    names are unique in a skeleton here, so it gets the next number too."""
    for names, search, replace, want in (
            (("l_arm", "l_hand"), "l_", "r_", ["r_arm", "r_hand"]),
            (("l_l_arm", "l_hand"), "l_", "r_", ["r_r_arm", "r_hand"]),
            (("L_arm", "l_hand"), "l_", "r_", ["L_arm1", "r_hand"]),
            (("arm", "hand"), "l_", "r_", ["arm1", "hand1"]),
            (("l_arm", "l_arm_l"), "_l", "_r", ["l_arm1", "l_arm_r"])):
        ob = _named_chain(names)
        got = joints.mirror(ob, [names[0]], "YZ", True, search, replace)
        assert got == want, (names, got)
    ob = _named_chain(("l_arm", "l_hand"))
    ob.data.edit_bones.new("r_arm").tail = (0, 0, 1)
    assert joints.mirror(ob, ["l_arm"], "YZ", True, "l_", "r_") == ["r_arm1", "r_hand"]
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    jv._clear()


# --- Channel Box middle drag (virtual slider) -------------------------------------------------------------------

def test_slider_translate_counts_the_move_along_the_axis_at_a_length_across_the_view():
    """A selected translate channel moves like that Move manipulator axis: the mouse move counted along the axis's
    screen direction, at the px per unit of a length across the view at the node (an axis leaning away from the
    view moves as far as one across it); an axis seen end-on doesn't move."""
    # orthographic: X drawn 184 px per unit to the right -> 120 px right = 0.652, straight up = 0
    assert abs(cb.projected_delta((184.0, 0.0), 120, 0) - 120 / 184) < 1e-9
    assert cb.projected_delta((184.0, 0.0), 0, 120) == 0.0
    # perspective: X drawn (102.8, -34.9) px per unit, 126.4 px per unit across the view at the node
    assert abs(cb.projected_delta((102.8, -34.9), 120, 0, 126.4) - 0.9) < 0.01
    assert abs(cb.projected_delta((102.8, -34.9), 0, 120, 126.4) - (-0.3055)) < 0.01
    assert cb.projected_delta((0.0, 0.0), 120, 50, 126.4) == 0.0


def test_slider_scale_grows_by_its_value_per_180_px_along_the_axis():
    """A selected scale channel scales like that Scale manipulator axis: by its value once more per 180 px along
    the axis's screen direction (120 px -> x 1.667, -60 px -> x 0.667, a start of 2 -> 3.333); an axis seen end-on
    doesn't scale."""
    assert abs(cb.scale_factor((184.0, 0.0), 120, 0) - (1 + 120 / 180)) < 1e-9
    assert abs(cb.scale_factor((184.0, 0.0), -60, 0) - (1 - 60 / 180)) < 1e-9
    assert abs(2 * cb.scale_factor((92.0, 0.0), 120, 0) - 3.33333) < 1e-4       # the zoom doesn't count
    assert cb.scale_factor((184.0, 0.0), 0, 120) == 1.0
    assert cb.scale_factor((0.0, 0.0), 120, 120) == 1.0
    ob = bpy.data.objects.new("slider_scale", None)
    bpy.context.scene.collection.objects.link(ob)
    ob.rotation_euler.z = 1.5707963267948966
    bpy.context.view_layer.update()
    origin, direction = cb.scale_axes(ob, "sx")
    assert (direction - ob.matrix_world.to_3x3().col[0].normalized()).length < 1e-6     # the object's own X
    assert cb.scale_axes(ob, "tx") is None
    bpy.data.objects.remove(ob)


# --- Unbind Skin history ----------------------------------------------------------------------------------------

import test_step247_skin_basics as sbt     # noqa: E402

skin = _mod("operators.skin")


def _posed_skin():
    """A plane bound to the chain at rest, joint2 then turned (the mesh deformed)."""
    sbt._reset()
    arm = sbt._skeleton(sbt.CHAIN)
    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(7.5, 0, 0.0))
    mesh = bpy.context.active_object
    sbt._select(arm, mesh)
    assert bpy.ops.allset.bind_skin('EXEC_DEFAULT') == {'FINISHED'}
    pb = arm.pose.bones["joint2"]
    pb.rotation_mode = 'XYZ'
    pb.rotation_euler = (0.0, 0.5236, 0.0)
    bpy.context.view_layer.update()
    rest = [v.co.copy() for v in mesh.data.vertices]
    dg = bpy.context.evaluated_depsgraph_get()
    posed = [v.co.copy() for v in mesh.evaluated_get(dg).data.vertices]
    assert max((a - b).length for a, b in zip(rest, posed)) > 0.1
    sbt._select(mesh)
    return arm, mesh, rest, posed


def test_unbind_history_options():
    """Delete history: the skin, its weights and the bind pose go, the mesh is back at its bind shape. Keep history:
    the weights stay, the mesh is back at its bind shape, the bind pose goes. Bake history: the mesh keeps its
    deformed shape, the skin and weights go, the bind pose stays (Go to Bind Pose still works)."""
    for history, weights, shape, bind_pose in (("DELETE", False, "rest", False), ("KEEP", True, "rest", False),
                                                 ("BAKE", False, "posed", True)):
        arm, mesh, rest, posed = _posed_skin()
        assert bpy.ops.allset.unbind_skin('EXEC_DEFAULT', history=history) == {'FINISHED'}
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        now = [v.co.copy() for v in mesh.evaluated_get(dg).data.vertices]
        want = rest if shape == "rest" else posed
        assert skin.armature_modifier(mesh) is None, history
        assert max((a - b).length for a, b in zip(now, want)) < 1e-4, history
        groups = [g.name for g in mesh.vertex_groups if g.name in arm.data.bones]
        assert bool(groups) is weights, (history, groups)
        assert ("allset_bind_pose" in arm) is bind_pose, history
    sbt._reset()


# --- Channel Box INPUTS: a node clicked open --------------------------------------------------------------------

cb_inputs = _mod("ui.cb_inputs")


def test_an_inputs_node_clicked_open_closes_when_the_lead_changes():
    """A click on an INPUTS node name shows its attributes; another lead (also one of the same kind) shows its own
    nodes closed, and the first lead's node is closed again when it comes back (Maya)."""
    a, b = _cubes("cA", "cB")
    oa, ob_ = bpy.data.objects[a], bpy.data.objects[b]
    for o in (oa, ob_):
        o.modifiers.new("smooth", 'SUBSURF')
    na, nb = cb_inputs.mod_node(oa.modifiers["smooth"]), cb_inputs.mod_node(ob_.modifiers["smooth"])
    cb_inputs.reset_open()
    assert not cb_inputs.is_open(oa, na)
    cb_inputs.pick_input_node(bpy.context, oa, na)
    assert cb_inputs.is_open(oa, na)
    assert not cb_inputs.is_open(ob_, nb)           # cB leads: its node starts closed
    assert not cb_inputs.is_open(oa, na)            # cA leads again: closed
    cb_inputs.pick_input_node(bpy.context, oa, na)
    assert cb_inputs.is_open(oa, na)
    cb_inputs.pick_input_node(bpy.context, oa, na)  # a second click hides it
    assert not cb_inputs.is_open(oa, na)
    cb_inputs.reset_open()


# --- Joint Tool: a joint dragged while the button is held -------------------------------------------------------

import test_joint_orient_reroot_one_rule as jo_t     # noqa: E402


def test_joint_tool_drag_ends_as_a_joint_placed_there():
    """Front view, factory options: a click at the origin, then a press at (2, 0) dragged to (2, 2) before the
    release ends as a click at (2, 2) (the dragged joint is placed again where it is let go, see
    test_joint_tool_drag): joint1's Joint Orient Z is 45 and joint2's Translate X the bone length 2.828."""
    jo_t._tool([(0, 0, 0), (2, 2, 0)])
    jo = cmds.getAttr("joint1.jointOrient")[0]
    t = cmds.getAttr("joint2.translate")[0]
    assert max(abs(x - w) for x, w in zip(jo, (0.0, 0.0, 45.0))) < 1e-3, jo
    assert max(abs(x - w) for x, w in zip(t, (2.8284, 0.0, 0.0))) < 1e-3, t
    jo_t._clean()
