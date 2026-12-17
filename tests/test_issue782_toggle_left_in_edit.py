"""#782: Object/Component (F8, or the user's key) switches with one press every time.

When objects are still in Edit Mode while the active object is not (the view shows their components), one press
leaves components on every object; the next press goes back in. The usual cases stay one press each way."""

import bpy



def _scene():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.ops.mesh.primitive_cube_add()
    a = bpy.context.active_object
    bpy.ops.mesh.primitive_uv_sphere_add(location=(3, 0, 0))
    b = bpy.context.active_object
    a.select_set(True)
    b.select_set(True)
    return a, b


def _modes():
    return {o.name: o.mode for o in bpy.data.objects}


def test_plain_toggle_one_press_each_way():
    a, b = _scene()
    for want in ('EDIT_MESH', 'OBJECT', 'EDIT_MESH', 'OBJECT'):
        bpy.ops.allset.toggle_sel_mode()
        assert bpy.context.mode == want, f"one press gives {want}: {bpy.context.mode} {_modes()}"


def test_active_outside_edit_leaves_components():
    a, b = _scene()
    bpy.ops.object.mode_set(mode='EDIT')
    c = bpy.data.objects.new("C", bpy.data.meshes.new("C"))
    bpy.context.collection.objects.link(c)
    bpy.context.view_layer.objects.active = c
    assert a.mode == 'EDIT' and b.mode == 'EDIT' and c.mode == 'OBJECT', f"setup: {_modes()}"
    bpy.ops.allset.toggle_sel_mode()
    assert all(m == 'OBJECT' for m in _modes().values()), f"one press leaves components on all: {_modes()}"
    assert bpy.context.view_layer.objects.active == c, "the active object stays active"
    assert a.select_get() and b.select_get(), "the selection stays"
    bpy.ops.allset.toggle_sel_mode()
    assert bpy.context.mode == 'EDIT_MESH', f"the next press goes back to components: {bpy.context.mode}"


def test_no_active_with_objects_in_edit():
    a, b = _scene()
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.context.view_layer.objects.active = None
    assert bpy.ops.allset.toggle_sel_mode.poll(), "the toggle runs with no active object"
    bpy.ops.allset.toggle_sel_mode()
    assert all(m == 'OBJECT' for m in _modes().values()), f"one press leaves components: {_modes()}"
