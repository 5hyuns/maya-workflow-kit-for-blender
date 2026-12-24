"""Owner rows (see tests/test_owner_routes.py) for a hidden node that is selected: every reader of the joint selection
asks the one owner of which joints are picked (ui.cb_nodes.picked_indices: the selection flag, a hidden joint too),
and every entry that writes an object's Visibility goes through operators.dag.set_visibility (a picked object stays
picked while hidden)."""
from importlib import import_module

import bpy

import kit
import test_hidden_lead_one_rule as hl
import test_owner_routes as orr

gl = import_module(kit.MODULE + ".ui.graph_list")
pn = import_module(kit.MODULE + ".operators.picked_nodes")


def _hidden_joint():
    arm, j1, j2 = hl._joint1_picked()
    hl.cmds.setAttr(j1 + ".v", 0)
    return arm


def test_hidden_lead_rows():
    readers = {
        "Channel Box lead": lambda _a: hl.cb.lead(),
        "Channel Box targets": lambda _a: hl.cb.targets(),
        "Channel Box +N": lambda _a: hl.cb.target_count(),
        "Attribute Editor node": lambda _a: hl.ae.ae_node(bpy.context),
        "Graph Editor list": lambda a: gl._picked_joints(a),
        "marking menu joints": lambda a: pn.joint_names(a),
    }
    writes = {
        "Channel Box Visibility": lambda _s: hl._field("v", False),
        "Attribute Editor Visibility": lambda _s: setattr(bpy.context.scene.allset_cb, "lead_visible", False),
        "script setAttr": lambda s: hl.cmds.setAttr(s[1] + ".v", 0),
    }
    orr.run_rows([
        ("Which joints are picked (a hidden one too)", "ui.cb_nodes.picked_indices", _hidden_joint, readers),
        ("Write an object's Visibility", "operators.dag.set_visibility", hl._two_cubes, writes),
    ])
    hl.jv._clear()
