"""The skinCluster node in the Channel Box INPUTS shows Maya's skinCluster attributes, like Maya: Envelope, Skinning
Method (Classic Linear / Dual Quaternion / Weight Blended), Use Components, Normalize Weights (None / Interactive /
Post), Deform User Normals. Skinning Method typed there is the same attribute as the Attribute Editor's skinCluster
Skinning Method; Normalize Weights is the same setting as Skin > Normalize Weights > Enable / Disable / Post."""
import types
from importlib import import_module

import bpy

import kit
import test_skin_normalize_one_rule as sn

cb = import_module(kit.MODULE + ".ui.channel_box")
cb_inputs = import_module(kit.MODULE + ".ui.cb_inputs")
cb_entry = import_module(kit.MODULE + ".ui.cb_entry")
skin = import_module(kit.MODULE + ".operators.skin")
skin_method = import_module(kit.MODULE + ".operators.skin_method")
nw = import_module(kit.MODULE + ".operators.skin_normalize_weights")

ROWS = ["maya:envelope", "maya:skinningMethod", "maya:useComponents", "maya:normalizeWeights",
        "maya:deformUserNormals"]


def _scene():
    box = sn._skinned()[0]
    md = skin.armature_modifier(box)
    return box, md


def _row(md, name):
    return types.SimpleNamespace(kind="INPUT", name=name, mod_type=md.type, nth=0)


def _shown(box, md, name):
    kind = cb_inputs._row_kind(md, "INPUT", name)
    return cb_entry.format_value(cb_inputs._row_read(md, "INPUT", name), kind, bpy.context.scene,
                                 cb_inputs.row_choices(md, name))


def _type(md, name, text):
    return cb.apply_row_entry(_row(md, name), text)


def test_rows_are_maya_attributes():
    box, md = _scene()
    assert cb_inputs._modifier_props(md) == ROWS, cb_inputs._modifier_props(md)
    labels = [cb_inputs.input_label(md, n) for n in ROWS]
    assert labels == ["Envelope", "Skinning Method", "Use Components", "Normalize Weights", "Deform User Normals"]
    texts = [_shown(box, md, n) for n in ROWS]
    assert texts == ["1", "Classic Linear", "off", "Interactive", "on"], texts
    wanted = [r for r in cb_inputs.wanted_rows(box) if r[0] == "INPUT"]
    assert not wanted                                   # rows come only once the node is expanded
    cb_inputs.set_open(box, cb_inputs.mod_node(md))
    wanted = [r[1] for r in cb_inputs.wanted_rows(box) if r[0] == "INPUT"]
    assert wanted == ROWS, wanted


def test_skinning_method_same_as_attribute_editor():
    box, md = _scene()
    assert _type(md, "maya:skinningMethod", "Weight Blended") == 1
    assert skin_method.method_of(box) == "WEIGHT_BLENDED" and skin_method.part_of(box) is not None
    cb_result = [(m.name, m.type, getattr(m, "use_deform_preserve_volume", None)) for m in box.modifiers]
    box, md = _scene()
    box.allset_skinning_method = "WEIGHT_BLENDED"       # the Attribute Editor's Skinning Method
    ae_result = [(m.name, m.type, getattr(m, "use_deform_preserve_volume", None)) for m in box.modifiers]
    assert cb_result == ae_result, (cb_result, ae_result)
    assert _shown(box, md, "maya:skinningMethod") == "Weight Blended"
    # back to Classic Linear by a typed start of the name: the Weight Blended half goes, like the AE
    assert _type(md, "maya:skinningMethod", "cl") == 1
    assert skin_method.method_of(box) == "CLASSIC_LINEAR" and skin_method.part_of(box) is None
    assert _type(md, "maya:skinningMethod", "1") == 1     # the index (setAttr value)
    assert skin_method.method_of(box) == "DUAL_QUATERNION" and md.use_deform_preserve_volume
    assert _shown(box, md, "maya:skinningMethod") == "Dual Quaternion"
    assert _type(md, "maya:skinningMethod", "7") == 0     # no such method: nothing changes
    assert skin_method.method_of(box) == "DUAL_QUATERNION"


def test_normalize_weights_same_as_skin_menu():
    box, md = _scene()
    assert _type(md, "maya:normalizeWeights", "Post") == 1
    cb_result = (skin.normalize_mode(box), nw.sum_modifier(box) is None,
                 bpy.context.tool_settings.use_auto_normalize)
    box, md = _scene()
    bpy.context.tool_settings.use_auto_normalize = True
    assert bpy.ops.allset.menu_item(item="Skin/Normalize Weights/Enable Weight Post Normalization") == {'FINISHED'}
    menu_result = (skin.normalize_mode(box), nw.sum_modifier(box) is None,
                   bpy.context.tool_settings.use_auto_normalize)
    assert cb_result == menu_result == ("POST", True, False), (cb_result, menu_result)
    assert _shown(box, md, "maya:normalizeWeights") == "Post"
    assert _type(md, "maya:normalizeWeights", "none") == 1
    assert skin.normalize_mode(box) == "NONE" and nw.sum_modifier(box) is not None
    assert _shown(box, md, "maya:normalizeWeights") == "None"


def test_fixed_rows_keep_their_value():
    box, md = _scene()
    before = [(m.name, m.type) for m in box.modifiers]
    _type(md, "maya:envelope", "0.5")
    _type(md, "maya:useComponents", "on")
    assert [_shown(box, md, n) for n in ("maya:envelope", "maya:useComponents")] == ["1", "off"]
    assert [(m.name, m.type) for m in box.modifiers] == before
