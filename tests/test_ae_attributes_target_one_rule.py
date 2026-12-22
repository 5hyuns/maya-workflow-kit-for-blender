"""Attributes > Add / Delete Attributes act on the selected node, like Maya, not on the node the Attribute Editor
shows: with pSphere1 selected and the Attribute Editor turned to pCube1 (its node list), Add Attributes puts the new
attribute on pSphere1 only, the same as the Channel Box's Edit > Add Attribute and the script command addAttr; Delete
Attributes deletes pSphere1's attribute and leaves pCube1's."""

from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
dag = import_module(kit.MODULE + ".operators.dag")


def _scene():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    obs = []
    for name, x in (("pCube1", 0), ("pSphere1", 3)):
        bpy.ops.mesh.primitive_cube_add(location=(x, 0, 0))
        ob = bpy.context.active_object
        ob.name = name
        obs.append(ob)
    cube, sphere = obs
    cube["barA"] = 0.0
    sphere["barB"] = 0.0
    dag.set_picked(bpy.context, [sphere])
    bpy.context.view_layer.objects.active = sphere
    cb.set_selected_channels([])
    # the Attribute Editor turned to pCube1 from its node list
    assert bpy.ops.allset.ae_show_node(name="pCube1") == {'FINISHED'}
    return cube, sphere


ADD = {
    "Attribute Editor Attributes > Add Attributes": lambda: bpy.ops.allset.add_attribute(long_name="foo"),
    "Channel Box Edit > Add Attribute": lambda: bpy.ops.allset.add_attribute(long_name="foo"),
    "script addAttr": lambda: cmds.addAttr(ln="foo", at="double", k=True),
}


def test_add_attributes_goes_on_the_selected_node():
    seen = {}
    for name, entry in ADD.items():
        cube, sphere = _scene()
        entry()
        seen[name] = ("foo" in cube.keys(), "foo" in sphere.keys())
    assert set(seen.values()) == {(False, True)}, seen


def test_delete_attributes_deletes_from_the_selected_node():
    cube, sphere = _scene()
    cb.set_selected_channels([cb.CUSTOM_PREFIX + "barB"])
    assert bpy.ops.allset.delete_attribute() == {'FINISHED'}
    assert "barB" not in sphere.keys() and "barA" in cube.keys(), (list(sphere.keys()), list(cube.keys()))
