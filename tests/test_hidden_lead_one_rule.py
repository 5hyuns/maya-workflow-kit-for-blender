"""One rule for a hidden node that is selected. Like Maya, a joint or an object whose Visibility is off stays in the
selection list: the Channel Box shows it as its main node (its usual rows, Visibility off), the Attribute Editor
shows it, the Channel Box Visibility brings it back, and it stays selected after that.

Joints: which joints are picked is decided by their selection flag alone (``cb_nodes.picked_indices``), whatever
hides them: the Channel Box Visibility, the script command setAttr, a Visibility key at the current time. Every reader
of the joint selection agrees (the Channel Box lead and targets, its "+N" count, the Attribute Editor node, the
Graph Editor's list, the picked joints of the marking menus and the script command ls -selection). A joint below a
hidden joint stays the Channel Box node and keeps its manipulator; a marquee over a hidden chain picks nothing.

Objects: Blender drops a hidden object from its selection; the Visibility write (``dag.set_visibility``: the Channel
Box, the Attribute Editor's Visibility, setAttr) keeps it picked, like h does."""

from importlib import import_module

import bpy

import kit
import test_joint_visibility_key_one_rule as jv


def _mod(name):
    return import_module(kit.MODULE + "." + name)


cb = jv.cb
cmds = jv.cmds
ae = _mod("ui.ae_nodes")
cb_keys = _mod("ui.cb_keys")
dag = _mod("operators.dag")
gl = _mod("ui.graph_list")
mf = _mod("ui.manipulator_frame")
mj = _mod("ui.maya_joints")
pn = _mod("operators.picked_nodes")


def _field(key, value):
    """A value entered in the Channel Box field of ``key`` (applies to every target, like Maya)."""
    cb._proxy_set(key)(None, value)


# --- joints --------------------------------------------------------------------------------------------------------

def _joint1_picked():
    """joint1 > joint2, Pose Mode, joint1 picked (the lead)."""
    arm, j1, j2 = jv._chain()
    for pb in arm.pose.bones:
        cb.set_bone_selected(pb, pb.name == j1)
    arm.data.bones.active = arm.data.bones[j1]
    return arm, j1, j2


def _key_hidden(j1):
    cmds.setKeyframe(j1, at="v", t=1, v=0)
    cmds.setKeyframe(j1, at="v", t=10, v=1)
    bpy.context.scene.frame_set(1)


JOINT_HIDES = {
    "Channel Box Visibility": lambda j1: _field("v", False),
    "script setAttr": lambda j1: cmds.setAttr(j1 + ".v", 0),
    "Visibility key at the current time": _key_hidden,
}


def _rows(node):
    return [k for k in cb_keys.MAIN_BY_KEY if cb.has_channel(node, k)]


def _joint_readers(arm, name):
    """What every reader of the joint selection says, for ``name`` picked alone."""
    pb = arm.pose.bones[name]
    ld = cb.lead()
    return {
        "Channel Box lead": ld == pb,
        "Channel Box targets": cb.targets() == [pb],
        "Channel Box +N": cb.target_count() == 1,
        "Attribute Editor node": ae.ae_node(bpy.context) == pb,
        "Graph Editor list": gl._picked_joints(arm) == {name},
        "marking menu joints": pn.joint_names(arm) == [name],
        "script ls -selection": cmds.ls(sl=True) == [name],
    }


def test_a_hidden_joint_stays_the_channel_box_node():
    bad = []
    for how, hide in JOINT_HIDES.items():
        arm, j1, _j2 = _joint1_picked()
        pb = arm.pose.bones[j1]
        rows = _rows(pb)
        hide(j1)
        assert jv.compat.bone_hidden(pb), how
        got = _joint_readers(arm, j1)
        bad += [(how, reader) for reader, ok in got.items() if not ok]
        if cb.lead() == pb:
            if _rows(pb) != rows:
                bad.append((how, "rows", _rows(pb)))
            if cb.get_value(pb, "v") is not False:
                bad.append((how, "Visibility shows on"))
        # the Channel Box Visibility brings it back, still picked
        _field("v", True)
        if pb.hide or cmds.getAttr(j1 + ".v") is not True:
            bad.append((how, "Visibility back on"))
        bad += [(how + " (shown again)", reader) for reader, ok in _joint_readers(arm, j1).items() if not ok]
    jv._clear()
    for b in bad:
        print("DIFF", b)
    assert not bad, bad


def test_a_joint_below_a_hidden_joint_keeps_lead_and_manipulator():
    arm, j1, j2 = jv._chain()               # joint2 picked
    cmds.setAttr(j1 + ".v", 0)
    pb = arm.pose.bones[j2]
    assert cb.lead() == pb and cb.targets() == [pb] and ae.ae_node(bpy.context) == pb
    points, active = mf._armature_points(bpy.context)
    want = arm.matrix_world @ pb.matrix.translation
    assert len(points) == 1 and (points[0] - want).length < 1e-6 and (active - want).length < 1e-6, (points, active)
    jv._clear()


def test_a_marquee_over_a_hidden_chain_picks_nothing():
    whole = [(0, 0), (200, 0), (200, 100), (0, 100)]
    arm, j1, _j2 = jv._chain()
    assert mj.region_pick(jv._front_view(), arm, whole) == [j1]       # shown: the chain's top joint
    cmds.setAttr(j1 + ".v", 0)
    assert mj.region_pick(jv._front_view(), arm, whole) == []
    jv._clear()


def test_a_new_pick_replaces_the_hidden_joint():
    for how, run in (("Select > Deselect All", lambda j2: bpy.ops.allset.menu_item(item="Select/Deselect All")),
                     ("script select", lambda j2: cmds.select(j2))):
        arm, j1, j2 = _joint1_picked()
        cmds.setAttr(j1 + ".v", 0)
        run(j2)
        want = [] if how.startswith("Select") else [j2]
        got = [getattr(n, "name", None) for n in cb.targets()] if cb.pose_armature(bpy.context) else []
        assert got == want and cmds.ls(sl=True) == want, (how, got, cmds.ls(sl=True))
    jv._clear()


# --- objects -------------------------------------------------------------------------------------------------------

def _two_cubes():
    jv._clear()
    a = cmds.polyCube()[0]
    b = cmds.polyCube()[0]
    cmds.select(a, b)
    return a, b


OBJECT_HIDES = {
    "Channel Box Visibility": lambda names: _field("v", False),
    "script setAttr": lambda names: [cmds.setAttr(n + ".v", 0) for n in names],
    "h": lambda names: bpy.ops.allset.visibility(action='TOGGLE'),
}


def _object_readers(a, b):
    obs = bpy.data.objects
    return {
        "Channel Box lead": cb.lead() == obs[b],
        "Channel Box targets": cb.targets() == [obs[b], obs[a]],
        "Channel Box +N": cb.target_count() == 2,
        "Attribute Editor node": ae.ae_node(bpy.context) == obs[b],
        "script ls -selection": cmds.ls(sl=True) == [a, b],
    }


def test_a_hidden_object_stays_picked():
    bad = []
    for how, hide in OBJECT_HIDES.items():
        a, b = _two_cubes()
        hide((a, b))
        bpy.context.view_layer.update()
        obs = bpy.data.objects
        if not (obs[a].hide_viewport and obs[b].hide_viewport):
            bad.append((how, "not hidden"))
        bad += [(how, reader) for reader, ok in _object_readers(a, b).items() if not ok]
        _field("v", True)                   # both come back, still selected
        bpy.context.view_layer.update()
        if obs[a].hide_viewport or obs[b].hide_viewport or not (obs[a].select_get() and obs[b].select_get()):
            bad.append((how, "shown and selected again", [(o.name, o.hide_viewport, o.select_get()) for o in obs]))
        bad += [(how + " (shown again)", reader) for reader, ok in _object_readers(a, b).items() if not ok]
    # the Attribute Editor's Visibility of the lead writes like the Channel Box
    a, b = _two_cubes()
    bpy.context.scene.allset_cb.lead_visible = False
    bpy.context.view_layer.update()
    if not bpy.data.objects[b].hide_viewport or cmds.ls(sl=True) != [a, b]:
        bad.append(("Attribute Editor Visibility", cmds.ls(sl=True)))
    jv._clear()
    for x in bad:
        print("DIFF", x)
    assert not bad, bad
