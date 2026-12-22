"""Group with nothing selected, like Maya: Ctrl+G and Edit > Group in Object Mode make the same empty group null1
as Create > Empty Group (selected, Object Mode); the script command group with nothing given or selected is an
error "Not enough objects or values." and makes nothing."""

import bpy

import kit
import test_group_parent_one_rule as gp


def _object_key(key, **mods):
    km = kit.maya_kc().keymaps["Object Mode"]
    for k in km.keymap_items:
        if (k.active and k.type == key and k.value in ('PRESS', 'CLICK') and bool(k.ctrl) == mods.get("ctrl", False)
                and not k.shift and not k.alt and not k.oskey):
            return k
    raise AssertionError(f"no Object Mode key {key}")


def _ctrl_g():
    k = _object_key('G', ctrl=True)
    props = {p.identifier: getattr(k.properties, p.identifier) for p in k.properties.bl_rna.properties
             if p.identifier != "rna_type" and k.properties.is_property_set(p.identifier)}
    group, name = k.idname.split(".")
    getattr(getattr(bpy.ops, group), name)('EXEC_DEFAULT', **props)


ENTRIES = {
    "Create > Empty Group": lambda: bpy.ops.allset.menu_item(item="Create/Empty Group"),
    "Edit > Group": lambda: bpy.ops.allset.menu_item(item="Edit/Group"),
    "Ctrl+G": _ctrl_g,
    "script group -em": lambda: gp.cmds.group(em=True),
}


def _nothing_picked():
    gp._clean()
    gp._cube("pCube1", (3, 0, 0))
    gp.dag.set_picked(bpy.context, [])
    bpy.context.view_layer.objects.active = None


def test_group_with_nothing_selected_is_an_empty_null():
    seen = {}
    for name, entry in ENTRIES.items():
        _nothing_picked()
        before = {o.name for o in bpy.data.objects}
        entry()
        seen[name] = gp._empty_result(before)
    values = list(seen.values())
    assert all(v == values[0] for v in values), seen
    assert values[0][0] == "null1" and values[0][7] == 'OBJECT' and values[0][8] == ["null1"], seen


def test_script_group_with_nothing_is_an_error():
    _nothing_picked()
    before = {o.name for o in bpy.data.objects}
    try:
        gp.cmds.group()
    except RuntimeError as e:
        assert "Not enough objects or values." in str(e), e
    else:
        raise AssertionError("group with nothing made a group")
    assert {o.name for o in bpy.data.objects} == before
