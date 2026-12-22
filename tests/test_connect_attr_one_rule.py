"""Connecting onto an attribute that already has an incoming connection is one rule, like Maya: the Connection
Editor (Auto Connect pick, Make) replaces it without a warning, like ``connectAttr -f``: keys on the attribute are
disconnected, another connection is swapped for the new one. Picking the same right attribute again disconnects it,
and the old keys or connection do not come back. The script command connectAttr without -f refuses: "'pCube1.translateX'
already has an incoming connection from 'pCube1_translateX.output'."."""
from importlib import import_module

import bpy

import kit

ce = import_module(kit.MODULE + ".ui.connection_editor")
cb_values = import_module(kit.MODULE + ".ui.cb_values")
cmds = import_module(kit.MODULE + ".command_line.cmds_shim")


def _scene():
    """pCube1 with keys on translateX (frames 1 and 10), locator1 (translateX 2) and locator2 (translateY 3) with
    locator2.translateY -> pCube1.translateY."""
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    cube = bpy.data.objects.new("pCube1", bpy.data.meshes.new("pCube1Shape"))
    l1, l2 = bpy.data.objects.new("locator1", None), bpy.data.objects.new("locator2", None)
    for ob in (cube, l1, l2):
        bpy.context.scene.collection.objects.link(ob)
    bpy.context.scene.frame_set(1)
    cube.location.x = 5.0
    cube.keyframe_insert("location", index=0, frame=1)
    cube.location.x = 7.0
    cube.keyframe_insert("location", index=0, frame=10)
    l1.location.x, l2.location.y = 2.0, 3.0
    ce.connect(bpy.context.scene, l2, "translateY", cube, "translateY")
    bpy.context.view_layer.update()
    wm = bpy.context.window_manager
    wm.allset_cn_left, wm.allset_cn_right = l1.name, cube.name
    wm.allset_cn_mode, wm.allset_cn_auto = "FROM_TO", True
    wm.allset_cn_left_attr = "translateX"
    return cube


def _state(cube):
    bpy.context.view_layer.update()
    return {leaf: (ce.source_of(cube, leaf) and (ce.source_of(cube, leaf)[0].name, ce.source_of(cube, leaf)[1]),
                   bool(cb_values.channel_fcurves(cube, ce.CHANNEL_KEYS[leaf])),
                   round(getattr(cube.location, leaf[-1].lower()), 4))
            for leaf in ("translateX", "translateY")}


def _pick(attr):
    assert bpy.ops.allset.cn_pick(side="RIGHT", attr=attr) == {'FINISHED'}


def _editor(cube):
    _pick("translateX")
    _pick("translateY")


def _make(cube):
    wm = bpy.context.window_manager
    wm.allset_cn_auto = False
    for attr in ("translateX", "translateY"):
        wm.allset_cn_right_attr = attr
        assert bpy.ops.allset.cn_command(action="MAKE") == {'FINISHED'}


def _script_force(cube):
    cmds.connectAttr("locator1.translateX", "pCube1.translateX", f=True)
    cmds.connectAttr("locator1.translateX", "pCube1.translateY", f=True)


WANT = {"translateX": (("locator1", "translateX"), False, 2.0), "translateY": (("locator1", "translateX"), False, 2.0)}


def test_connect_replaces_keys_and_connections():
    got = {}
    for name, run in (("Connection Editor Auto Connect", _editor), ("Connection Editor Make", _make),
                      ("script connectAttr -f", _script_force)):
        cube = _scene()
        run(cube)
        got[name] = _state(cube)
    assert all(g == WANT for g in got.values()), got


def test_pick_again_disconnects_and_nothing_comes_back():
    cube = _scene()
    _editor(cube)
    _pick("translateX")
    _pick("translateY")
    state = _state(cube)
    assert state == {"translateX": (None, False, 2.0), "translateY": (None, False, 2.0)}, state
    bpy.context.scene.frame_set(10)
    assert round(cube.location.x, 4) == 2.0       # the old keys are gone from the attribute


def test_script_without_force_refuses():
    cube = _scene()
    before = _state(cube)
    for dst, src in (("pCube1.translateX", "pCube1_translateX.output"), ("pCube1.translateY", "locator2.translateY")):
        try:
            cmds.connectAttr("locator1.translateX", dst)
        except RuntimeError as ex:
            assert f"'{dst}' already has an incoming connection from '{src}'." in str(ex), str(ex)
        else:
            raise AssertionError(f"connectAttr without -f connected onto {dst}")
    assert _state(cube) == before
