"""Set Driven Key window like Maya's: Key keys the picked attributes of the driven nodes picked in the node list
(one key per node and attribute, the same driver value again replaces the key). Load Driven with one object picks
it; with several, none is picked until the user picks them (a click picks one, Ctrl adds). Another channel of the
driver can be driven by it."""

from importlib import import_module

import bpy

import kit

cb = import_module(kit.MODULE + ".ui.channel_box")
sdk = import_module(kit.MODULE + ".operators.driven_key")


def _clear():
    st = bpy.context.window_manager.allset_sdk
    st.open = False
    st.driven.clear()
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)


def _cube(name):
    ob = bpy.data.objects.new(name, bpy.data.meshes.new(name))
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _select(*obs):
    for o in bpy.context.scene.objects:
        o.select_set(o in obs)
    bpy.context.view_layer.objects.active = obs[-1]
    bpy.context.view_layer.update()


def _load(which, obs, channels):
    _select(*obs)
    cb.set_selected_channels(channels)
    assert bpy.ops.allset.sdk_load(which=which) == {'FINISHED'}


def _keys(ob, key):
    fc = sdk.sdk_fcurve(ob, key)
    return [tuple(round(v, 4) for v in k.co) for k in fc.keyframe_points] if fc is not None else None


def _node_index(st, ob):
    return next(i for i, item in enumerate(st.driven) if sdk.item_node(item) == ob)


def test_key_takes_the_picked_driven_nodes():
    _clear()
    drv, dvn, dvn2 = _cube("drv"), _cube("dvn"), _cube("dvn2")
    st = bpy.context.window_manager.allset_sdk
    bpy.ops.allset.sdk_window()
    _load('DRIVER', [drv], ["ty"])
    _load('DRIVEN', [dvn, dvn2], ["tx", "tz"])
    assert sdk.picked_nodes(st) == [], "several loaded: none picked"
    assert bpy.ops.allset.sdk_key() == {'FINISHED'}
    assert all(_keys(o, k) is None for o in (dvn, dvn2) for k in ("tx", "tz")), "nothing picked: no key"
    bpy.ops.allset.sdk_pick(which='NODE', index=_node_index(st, dvn))
    bpy.ops.allset.sdk_pick(which='NODE', index=_node_index(st, dvn2), toggle=True)
    assert set(sdk.picked_nodes(st)) == {dvn, dvn2}, sdk.picked_nodes(st)
    assert bpy.ops.allset.sdk_key() == {'FINISHED'}
    for o in (dvn, dvn2):
        for k in ("tx", "tz"):
            assert _keys(o, k) == [(0.0, 0.0)], (o.name, k, _keys(o, k))
    for ob, key, value in ((drv, "ty", 2.0), (dvn, "tx", 3.0), (dvn2, "tx", 5.0), (dvn, "tz", 1.0)):
        cb.set_value(ob, key, value)          # a driven channel posed while the window is open is held
    bpy.context.view_layer.update()
    bpy.ops.allset.sdk_key()
    assert _keys(dvn, "tx") == [(0.0, 0.0), (2.0, 3.0)] and _keys(dvn2, "tx") == [(0.0, 0.0), (2.0, 5.0)]
    assert _keys(dvn, "tz") == [(0.0, 0.0), (2.0, 1.0)] and _keys(dvn2, "tz") == [(0.0, 0.0), (2.0, 0.0)]
    # one node picked by a click: only it gets the new keys
    bpy.ops.allset.sdk_pick(which='NODE', index=_node_index(st, dvn2))
    assert sdk.picked_nodes(st) == [dvn2]
    bpy.ops.allset.sdk_pick(which='DRIVEN', key="rx")
    bpy.ops.allset.sdk_pick(which='DRIVEN', key="ry", toggle=True)
    assert bpy.ops.allset.sdk_key() == {'FINISHED'}
    assert _keys(dvn2, "rx") is not None and _keys(dvn2, "ry") is not None
    assert _keys(dvn, "rx") is None and _keys(dvn, "ry") is None
    # Ctrl on a picked node takes it out
    bpy.ops.allset.sdk_pick(which='NODE', index=_node_index(st, dvn2), toggle=True)
    assert sdk.picked_nodes(st) == []
    bpy.ops.allset.sdk_close()


def test_one_loaded_node_is_picked():
    _clear()
    drv, dvn = _cube("drv"), _cube("dvn")
    st = bpy.context.window_manager.allset_sdk
    bpy.ops.allset.sdk_window()
    _load('DRIVER', [drv], ["ty"])
    _load('DRIVEN', [dvn], ["tx"])
    assert sdk.picked_nodes(st) == [dvn]
    assert bpy.ops.allset.sdk_key() == {'FINISHED'}
    assert _keys(dvn, "tx") == [(0.0, 0.0)]
    bpy.ops.allset.sdk_close()


def test_the_driver_drives_its_other_channel():
    _clear()
    drv, dvn = _cube("drv"), _cube("dvn")
    st = bpy.context.window_manager.allset_sdk
    bpy.ops.allset.sdk_window()
    _load('DRIVER', [drv], ["ty"])
    _load('DRIVEN', [drv, dvn], ["tx"])
    bpy.ops.allset.sdk_pick(which='NODE', index=_node_index(st, drv))
    bpy.ops.allset.sdk_pick(which='NODE', index=_node_index(st, dvn), toggle=True)
    drv.location.y, drv.location.x, dvn.location.x = 1.0, 2.0, 3.0
    bpy.context.view_layer.update()
    assert bpy.ops.allset.sdk_key() == {'FINISHED'}
    assert _keys(drv, "tx") == [(1.0, 2.0)] and _keys(dvn, "tx") == [(1.0, 3.0)]
    bpy.ops.allset.sdk_pick(which='DRIVEN', key="ty")
    assert bpy.ops.allset.sdk_key() == {'FINISHED'}
    assert _keys(drv, "ty") is None, "the driver's own channel isn't keyed against itself"
    bpy.ops.allset.sdk_close()
