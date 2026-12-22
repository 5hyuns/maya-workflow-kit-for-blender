"""An object's Template is one attribute, like Maya: Display > Object Display > Template / Untemplate and the
Attribute Editor's Template check write it the same way (wireframe, unselectable), each reads what the other wrote,
and a Template display layer leaves it off."""
from importlib import import_module

import bpy

import kit

dag = import_module(kit.MODULE + ".operators.dag")
display_layers = import_module(kit.MODULE + ".ui.display_layers")


def _cube():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.object
    ob.name = "pCube1"
    dag.set_picked(bpy.context, [ob])
    return ob


def _state(ob):
    return ob.display_type, ob.hide_select, ob.allset_templated


def test_menu_and_attribute_editor_template_alike():
    ob = _cube()
    assert bpy.ops.allset.menu_item(item="Display/Object Display/Template") == {'FINISHED'}
    menu = _state(ob)
    ob = _cube()
    ob.allset_templated = True                           # the Attribute Editor's Template check
    ae = _state(ob)
    assert menu == ae == ('WIRE', True, True), (menu, ae)


def test_untemplate_finds_what_the_attribute_editor_templated():
    ob = _cube()
    ob.allset_templated = True
    dag.set_picked(bpy.context, [])
    assert bpy.ops.allset.menu_item(item="Display/Object Display/Untemplate") == {'FINISHED'}
    assert _state(ob) == ('TEXTURED', False, False), _state(ob)
    ob.allset_templated = True
    ob.allset_templated = False
    assert _state(ob) == ('TEXTURED', False, False), _state(ob)


def test_a_template_layer_leaves_the_attribute_off():
    ob = _cube()
    display_layers.apply_display(ob, "TEMPLATE")        # a Template layer's override
    assert ob.hide_select and not ob.allset_templated
    display_layers.apply_display(ob, None)
    assert not ob.hide_select and not ob.allset_templated
