"""Modify > Center Pivot, Freeze Transformations and Reset Transformations act on Maya's selection list, the same
nodes the script commands xform -centerPivots and makeIdentity take with no names: an object hidden with h stays
picked and is changed by every entry, like Maya."""

from importlib import import_module

import bpy
from mathutils import Vector

import kit

dag = import_module(kit.MODULE + ".operators.dag")
cmds = import_module(kit.MODULE + ".command_line.cmds_shim")


def _clear():
    if bpy.context.active_object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)


def _hidden_picked():
    """pCube1 at (2, 0, 0), rotated and scaled, its geometry off its pivot; picked, then hidden with h."""
    _clear()
    bpy.ops.mesh.primitive_cube_add(size=1, location=(2, 0, 0))
    ob = bpy.context.object
    ob.name = "pCube1"
    for v in ob.data.vertices:
        v.co += Vector((1.0, 0.5, 0.0))
    ob.rotation_euler = (0.0, 0.0, 0.5)
    ob.scale = (2.0, 1.0, 1.0)
    dag.set_picked(bpy.context, [ob])
    assert bpy.ops.allset.visibility(action='TOGGLE') == {'FINISHED'}
    bpy.context.view_layer.update()
    assert ob.hide_viewport and dag.picked(bpy.context) == [ob], dag.picked(bpy.context)
    return ob


def _state(ob):
    bpy.context.view_layer.update()
    return ([round(x, 4) for x in ob.matrix_world.translation], [round(x, 4) for x in ob.rotation_euler],
            [round(x, 4) for x in ob.scale], [round(x, 4) for x in ob.data.vertices[0].co])


def _menu(path):
    def run():
        assert bpy.ops.allset.menu_item(item=path) == {'FINISHED'}, path
    return run


def _compare(entries):
    got = {}
    for name, run in entries.items():
        ob = _hidden_picked()
        before = _state(ob)
        run()
        got[name] = _state(ob)
        assert got[name] != before, (name, "the hidden picked object was not changed")
    first = next(iter(got.values()))
    assert all(v == first for v in got.values()), got


def test_center_pivot_takes_the_hidden_pick():
    _compare({
        "Modify > Center Pivot": _menu("Modify/Center Pivot"),
        "script xform -cp": lambda: cmds.xform(cp=True),
    })


def test_freeze_takes_the_hidden_pick():
    _compare({
        "Modify > Freeze Transformations": _menu("Modify/Freeze Transformations"),
        "script makeIdentity -apply": lambda: cmds.makeIdentity(apply=True),
    })


def test_reset_takes_the_hidden_pick():
    _compare({
        "Modify > Reset Transformations": _menu("Modify/Reset Transformations"),
        "script makeIdentity": lambda: cmds.makeIdentity(),
    })
