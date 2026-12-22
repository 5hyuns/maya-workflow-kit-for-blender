"""Select Hierarchy follows one rule (operators/dag.select_hierarchy) from the Select menu, the marking menu and
maya.cmds select -hi, like Maya: the nodes below come too, hidden ones included; the menu keeps the other picks,
select -hi and the marking menu replace them."""
import bpy

import kit


def _scene():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    col = bpy.context.scene.collection
    obs = {}
    for name in ("group1", "pCube1", "pSphere1", "pCone1"):
        obs[name] = bpy.data.objects.new(name, None)
        col.objects.link(obs[name])
    obs["pCube1"].parent = obs["group1"]
    obs["pSphere1"].parent = obs["group1"]
    obs["pCube1"].hide_set(True)
    return obs


def _pick(*obs):
    from bl_ext.user_default.allset.operators import dag
    dag.set_picked(bpy.context, list(obs))


def _picked():
    from bl_ext.user_default.allset.operators import dag
    return sorted(o.name for o in dag.picked(bpy.context))


def test_menu_keeps_the_picks_and_takes_hidden_nodes():
    obs = _scene()
    _pick(obs["pCone1"], obs["group1"])
    assert bpy.ops.allset.menu_item(item="Select/Hierarchy") == {"FINISHED"}
    assert _picked() == ["group1", "pCone1", "pCube1", "pSphere1"], _picked()


def test_cmds_select_hi_replaces_add_keeps():
    from bl_ext.user_default.allset.command_line import cmds_shim as cmds
    obs = _scene()
    _pick(obs["pCone1"])
    cmds.select("group1", hi=True)
    assert _picked() == ["group1", "pCube1", "pSphere1"], _picked()
    _pick(obs["pCone1"])
    cmds.select("group1", hi=True, add=True)
    assert _picked() == ["group1", "pCone1", "pCube1", "pSphere1"], _picked()


def test_marking_menu_selects_the_hierarchy_of_its_object():
    from bl_ext.user_default.allset.operators import dag
    obs = _scene()
    _pick(obs["pCone1"])
    dag.select_hierarchy(bpy.context, [obs["group1"]], add=False)
    assert _picked() == ["group1", "pCube1", "pSphere1"], _picked()
