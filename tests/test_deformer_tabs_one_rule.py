"""One list of an object's deformer nodes, like Maya: the Attribute Editor's history tabs are the Channel Box INPUTS
nodes in the same order, newest first; a lattice's base (ffd1Base) is part of ffd1, not a tab of its own."""

from importlib import import_module

import bpy

import kit
from test_deformer_nodes_one_rule import MAKE, _clear, _cube, _select

ae_nodes = import_module(kit.MODULE + ".ui.ae_nodes")
cb_inputs = import_module(kit.MODULE + ".ui.cb_inputs")


def _ae_history(ob):
    return [label for key, label, _t in ae_nodes.tabs(ob) if key.startswith("M:")]


def _cb_inputs(ob):
    return [ae_nodes.modifier_node(ob, m)[0] for m in cb_inputs.shown_inputs(ob) if m.id_data == ob]


def test_ae_tabs_are_the_inputs_nodes():
    _clear()
    ob = _cube()
    for kind in ("cluster", "lattice", "bend", "cluster"):
        _select(ob)
        assert MAKE[kind]() == {'FINISHED'}, kind
        bpy.context.view_layer.update()
    ae, cb = _ae_history(ob), _cb_inputs(ob)
    assert ae == cb, (ae, cb)
    assert {"cluster1", "cluster2", "ffd1", "bend1"} == set(ae), ae
    assert not [n for n in ae if n.endswith("Base")], ae
