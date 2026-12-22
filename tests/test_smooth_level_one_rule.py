"""The smooth preview's division level (Maya smoothLevel) keeps one range whichever way it is set, like Maya:
Page Up / Page Down and the Attribute Editor's Division Levels field stop at the same ends."""
from importlib import import_module

import bpy

import kit

display = import_module(kit.MODULE + ".operators.display")


def _cube():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.object
    assert bpy.ops.allset.smooth_preview(level=3) == {'FINISHED'}
    return ob


def _level(ob):
    return display.preview_modifier(ob, create=False).levels


def test_page_keys_and_the_field_share_the_range():
    lo, hi = display.SMOOTH_LEVELS
    ob = _cube()
    for _ in range(hi + 3):
        bpy.ops.allset.smooth_level(delta=1)
    keys_top = _level(ob)
    for _ in range(hi + 3):
        bpy.ops.allset.smooth_level(delta=-1)
    keys_bottom = _level(ob)
    ob = _cube()
    ob.allset_smooth_level = hi + 3                    # typed in the Attribute Editor (the field's own limit)
    field_top = _level(ob)
    display.set_smoothing_level(ob, hi + 3)
    owner_top = _level(ob)
    ob.allset_smooth_level = lo
    field_bottom = _level(ob)
    assert keys_top == field_top == owner_top == hi, (keys_top, field_top, owner_top)
    assert keys_bottom == field_bottom == lo, (keys_bottom, field_bottom)
    assert ob.allset_smooth_level == lo
