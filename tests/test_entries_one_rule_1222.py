"""One rule per Maya command across its entries, like Maya: picking (maya.cmds select picks a hidden node, like
the Outliner), Group (Ctrl+G and maya.cmds group share group.make_group; the command centres the pivot), Rotate
Order (the Channel Box / Attribute Editor menu and setAttr keep the values)."""
from importlib import import_module
import math

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
dag = import_module(kit.MODULE + ".operators.dag")


def _clean():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)


def _cube(name="pCube1", x=0.0):
    me = bpy.data.meshes.new(name.replace("pCube", "pCubeShape"))
    me.from_pydata([(-.5, -.5, -.5), (.5, .5, .5)], [], [])
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.location.x = x
    return ob


def _pick(*obs):
    for o in bpy.context.scene.objects:
        o.select_set(o in obs)
    bpy.context.view_layer.objects.active = obs[-1] if obs else None


def test_cmds_select_picks_a_hidden_node():
    _clean()
    a, b = _cube(), _cube("pCube2", 3)
    a.hide_set(True)
    cmds.select("pCube1")
    assert cmds.ls(sl=True) == ["pCube1"], cmds.ls(sl=True)
    assert [o.name for o in dag.picked(bpy.context)] == ["pCube1"]
    cmds.select("pCube2", add=True)
    assert cmds.ls(sl=True) == ["pCube1", "pCube2"], cmds.ls(sl=True)
    cmds.select("pCube1", d=True)
    assert cmds.ls(sl=True) == ["pCube2"], cmds.ls(sl=True)
    cmds.select(cl=True)
    assert cmds.ls(sl=True) == []
    cmds.select("pCube1")
    cmds.delete()
    assert "pCube1" not in bpy.data.objects, "a picked hidden node is deleted, like Maya"


def test_group_menu_and_command_share_the_rule():
    out = {}
    for entry in ("menu", "cmds"):
        _clean()
        p = bpy.data.objects.new("group0", None)
        bpy.context.scene.collection.objects.link(p)
        p.location.z = 3.0
        a, b = _cube(x=2.0), _cube("pCube2", x=-0.5)
        bpy.context.view_layer.update()
        for ob in (a, b):
            w = ob.matrix_world.copy()
            ob.parent = p
            ob.matrix_world = w
        bpy.context.view_layer.update()
        before = [ob.matrix_world.translation.copy() for ob in (a, b)]
        _pick(a, b)
        if entry == "menu":
            assert bpy.ops.allset.group() == {'FINISHED'}
            g = a.parent
        else:
            g = bpy.data.objects[cmds.group("pCube1", "pCube2")]
        bpy.context.view_layer.update()
        assert g.parent == p, (entry, g.parent)
        assert all((ob.matrix_world.translation - w).length < 1e-6 for ob, w in zip((a, b), before)), entry
        out[entry] = g.matrix_world.translation.copy()
    assert (out["menu"] - bpy.data.objects["group0"].matrix_world.translation).length < 1e-6, out["menu"]
    # the command: the pivot at the bounding box's centre, like Maya (x from -1 to 2.5; the cubes at height 0)
    assert abs(out["cmds"].x - 0.75) < 1e-6 and abs(out["cmds"].z) < 1e-6, out["cmds"]


def test_rotate_order_keeps_the_values_everywhere():
    for entry in ("menu", "setattr"):
        _clean()
        ob = _cube()
        ob.rotation_euler = [math.radians(v) for v in (30, 40, 50)]
        _pick(ob)
        if entry == "menu":
            assert bpy.ops.allset.cb_rotate_order(order='ZXY') == {'FINISHED'}
        else:
            cmds.setAttr("pCube1.rotateOrder", 2)
        assert ob.rotation_mode == 'ZXY', (entry, ob.rotation_mode)
        assert [round(math.degrees(v), 4) for v in ob.rotation_euler] == [30.0, 40.0, 50.0], entry
    items = [i.identifier for i in bpy.ops.allset.cb_rotate_order.get_rna_type().properties["order"].enum_items]
    assert items == ['XYZ', 'YZX', 'ZXY', 'XZY', 'YXZ', 'ZYX'], items      # Maya's menu order


def test_cmds_move_absolute_sets_the_translate():
    """maya.cmds move -a puts a transform's translate at the point, also when its pivot is centred (like Maya)."""
    _clean()
    _cube(), _cube("pCube2")
    bpy.data.objects["pCube2"].location.z = 2.0
    bpy.context.view_layer.update()
    g = cmds.group("pCube1", "pCube2", n="rig")
    cmds.move(5, 0, 0, g)
    assert [round(v, 6) for v in cmds.getAttr("rig.translate")[0]] == [5.0, 0.0, 0.0], cmds.getAttr("rig.translate")
    assert abs(bpy.data.objects["pCube2"].matrix_world.translation.z - 2.0) < 1e-6
