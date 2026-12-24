"""Owner rows (see tests/test_owner_routes.py) for a joint's Visibility channel: every way to key it and every reader
of its curve ask the one owner of the property behind it (cb_nodes.channel_prop: the pose bone's hide), and every
joint reader that leaves out a joint hidden by a hidden joint above it asks ui/layer_joints.state."""
from importlib import import_module

import bpy

import kit
import test_joint_visibility_key_one_rule as jv
import test_owner_routes as orr

cmds = jv.cmds
js = import_module(kit.MODULE + ".operators.joint_selection")
jl = import_module(kit.MODULE + ".operators.joint_labels")


def _hidden_parent():
    arm, j1, j2 = jv._chain()
    cmds.setAttr(j1 + ".v", 0)
    return arm, j1, j2


def _labels(_s):
    from types import SimpleNamespace
    jl.label_points(SimpleNamespace(view_layer=bpy.context.view_layer, screen=None))


def test_joint_visibility_rows():
    keys = {name: run for name, (run, _alone) in jv.ENTRIES.items()}
    reads = {
        "script keyframe -query": lambda _a: cmds.keyframe("joint1.v", q=True, vc=True),
        "script getAttr -time": lambda _a: cmds.getAttr("joint1.v", t=5),
        "Channel Box key state": lambda a: jv.cb.channel_state(a.pose.bones["joint1"], "v"),
        "script cutKey": lambda _a: cmds.cutKey("joint1.v"),
    }
    picks = {
        "joint pick": lambda s: js.pick(jv._front_view(), s[0], (100, 90), 6),
        "Joint Tool branch pick": lambda s: jv.joints.pick_branch_joint(
            jv._front_view().region, jv._front_view().region_data, [s[0]], (100, 90), 10),
        "joint labels": _labels,
        "root joints": lambda s: js.root_joints(s[0]),
    }
    orr.run_rows([
        ("Key a joint's Visibility", "ui.cb_nodes.channel_prop", jv._scene, keys),
        ("Read a joint's Visibility curve", "ui.cb_nodes.channel_prop", jv._two_keys, reads),
        ("A joint below a hidden joint is not shown", "ui.layer_joints.state", _hidden_parent, picks),
    ])
    jv._clear()
