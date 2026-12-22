"""What Show Last Hidden brings back, like Maya: a hide from Ctrl+H (viewport or Outliner key), the last one only;
a Visibility value set to 0 in the Channel Box or with setAttr is no hide command and stays hidden."""
from importlib import import_module

import bpy

import kit

cb = import_module(kit.MODULE + ".ui.channel_box")
cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
dag = import_module(kit.MODULE + ".operators.dag")


def _scene():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    out = []
    for name in ("pCube1", "pSphere1"):
        ob = bpy.data.objects.new(name, None)
        bpy.context.scene.collection.objects.link(ob)
        out.append(ob)
    return out


def _vis(action):
    assert bpy.ops.allset.visibility(action=action) == {'FINISHED'}, action


def test_show_last_hidden_brings_back_the_last_hide_command():
    cube, sphere = _scene()
    dag.set_picked(bpy.context, [cube])
    _vis('HIDE')
    assert cube.hide_viewport or cube.hide_get()
    assert not dag.picked(bpy.context), "a hidden object is deselected"
    dag.set_picked(bpy.context, [sphere])
    _vis('HIDE')
    _vis('SHOW_LAST')
    assert sphere.visible_get() and not cube.visible_get()
    _vis('SHOW_LAST')
    assert not cube.visible_get(), "only the last hide comes back"


def test_visibility_value_is_not_a_hide_command():
    for entry in ("channel box", "setAttr"):
        cube, _sphere = _scene()
        if entry == "channel box":
            cb.set_value(cube, "v", 0)
        else:
            cmds.setAttr("pCube1.visibility", 0)
        assert not cube.visible_get(), entry
        _vis('SHOW_LAST')
        assert not cube.visible_get(), entry
