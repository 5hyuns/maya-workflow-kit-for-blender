"""Soften / Harden Edge follow one rule (allset.soften_harden) from the Mesh Display menu and the Attribute Editor
buttons: the same edges, no Smooth by Angle modifier left, like Maya's polySoftEdge -a 180 / -a 0."""
import json

import bpy


def _cube(name):
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.object
    ob.name = name
    return ob


def _state(ob):
    me = ob.data
    smooth = [e.use_edge_sharp for e in me.edges]
    faces = [p.use_smooth for p in me.polygons]
    return smooth, faces, [m.type for m in ob.modifiers]


def _only(ob):
    for o in bpy.context.view_layer.objects:
        o.select_set(o == ob)
    bpy.context.view_layer.objects.active = ob


def test_ae_buttons_give_the_menu_result():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for angle, item in ((180.0, "Mesh Display/Soften Edge"), (0.0, "Mesh Display/Harden Edge")):
        a, b = _cube("menu"), _cube("ae")
        for ob in (a, b):
            _only(ob)
            assert bpy.ops.object.shade_auto_smooth() == {'FINISHED'}    # an older Smooth by Angle
        _only(a)
        assert bpy.ops.allset.menu_item(item=item) == {'FINISHED'}
        _only(b)
        assert bpy.ops.allset.ae_on_node(op="allset.soften_harden",
                                         args=json.dumps({"angle": angle, "method": 'ANGLE'})) == {'FINISHED'}
        assert _state(a) == _state(b), (item, _state(a), _state(b))
        assert not _state(b)[2], _state(b)
        bpy.data.objects.remove(a)
        bpy.data.objects.remove(b)
