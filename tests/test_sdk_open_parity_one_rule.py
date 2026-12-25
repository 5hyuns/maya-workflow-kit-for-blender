"""Set Driven Key window like Maya's: opening it (Key > Set Driven Key > Set..., the shelf button, the Channel Box
menu) loads the selection as driven through the same rule as Load Driven (one node is picked), opening it again
loads the new selection, with nothing selected the driven list is empty; a click on a node in the driven list
selects that node in the scene, Ctrl adds / removes it."""

from importlib import import_module

import bpy

import kit

cb = import_module(kit.MODULE + ".ui.channel_box")
sdk = import_module(kit.MODULE + ".operators.driven_key")


def _clear():
    st = bpy.context.window_manager.allset_sdk
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    st.open = False
    st.driven.clear()
    st.driven_attrs = ""
    st.driver.object = None
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)


def _cube(name):
    ob = bpy.data.objects.new(name, bpy.data.meshes.new(name))
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _select(*obs):
    for o in bpy.context.scene.objects:
        o.select_set(o in obs)
    bpy.context.view_layer.objects.active = obs[-1] if obs else None
    bpy.context.view_layer.update()


def _driven(st):
    return [(sdk.node_label(sdk.item_node(i)), i.picked) for i in st.driven]


def _index(st, name):
    return next(i for i, item in enumerate(st.driven) if sdk.node_label(sdk.item_node(item)) == name)


def _selected():
    return sorted(o.name for o in bpy.context.selected_objects)


def test_opening_loads_the_selection_as_driven():
    _clear()
    _cube("drv"), _cube("dvn2")
    dvn = _cube("dvn")
    st = bpy.context.window_manager.allset_sdk
    _select(dvn)
    assert bpy.ops.allset.sdk_window() == {'FINISHED'}
    assert _driven(st) == [("dvn", True)], _driven(st)
    assert "tx" in [i.key for i in st.driven_items], "the picked node's attributes are listed"
    bpy.ops.allset.sdk_close()


def test_opening_again_loads_the_new_selection_and_nothing_empties():
    _clear()
    dvn, dvn2 = _cube("dvn"), _cube("dvn2")
    st = bpy.context.window_manager.allset_sdk
    _select(dvn)
    bpy.ops.allset.sdk_window()
    _select(dvn2)
    bpy.ops.allset.sdk_window()               # the menu item again while the window is open
    assert st.open
    assert _driven(st) == [("dvn2", True)], _driven(st)
    _select()
    bpy.ops.allset.sdk_window()
    assert _driven(st) == [] and len(st.driven_items) == 0, _driven(st)
    bpy.ops.allset.sdk_close()


def test_load_driven_and_opening_are_one_rule():
    """Opening and Load Driven give the same lists (the kit keeps the Channel Box channels picked on both)."""
    _clear()
    a, b = _cube("dvn"), _cube("dvn2")
    st = bpy.context.window_manager.allset_sdk
    results = []
    for entry in ("open", "load"):
        _select(a, b)
        cb.set_selected_channels(["tx"])
        if entry == "open":
            bpy.ops.allset.sdk_window()
        else:
            st.driven.clear()
            bpy.ops.allset.sdk_load(which='DRIVEN')
        results.append((_driven(st), st.driven_attrs))
    assert results[0] == results[1], results
    assert sorted(results[0][0]) == [("dvn", False), ("dvn2", False)], results   # several: none picked
    bpy.ops.allset.sdk_close()


def test_load_driven_with_nothing_selected_keeps_the_list():
    _clear()
    dvn = _cube("dvn")
    st = bpy.context.window_manager.allset_sdk
    _select(dvn)
    bpy.ops.allset.sdk_window()
    _select()
    assert bpy.ops.allset.sdk_load(which='DRIVEN') == {'CANCELLED'}
    assert _driven(st) == [("dvn", True)]
    bpy.ops.allset.sdk_close()


def test_node_click_selects_it_in_the_scene():
    _clear()
    drv, dvn, dvn2 = _cube("drv"), _cube("dvn"), _cube("dvn2")
    st = bpy.context.window_manager.allset_sdk
    _select(drv)
    bpy.ops.allset.sdk_window()
    bpy.ops.allset.sdk_load(which='DRIVER')
    _select(dvn, dvn2)
    bpy.ops.allset.sdk_load(which='DRIVEN')
    _select(drv)
    bpy.ops.allset.sdk_pick(which='NODE', index=_index(st, "dvn"))
    assert _selected() == ["dvn"] and bpy.context.view_layer.objects.active == dvn, _selected()
    bpy.ops.allset.sdk_pick(which='NODE', index=_index(st, "dvn2"), toggle=True)
    assert _selected() == ["dvn", "dvn2"] and bpy.context.view_layer.objects.active == dvn2, _selected()
    assert sorted(n for n, p in _driven(st) if p) == ["dvn", "dvn2"]
    bpy.ops.allset.sdk_pick(which='NODE', index=_index(st, "dvn"), toggle=True)
    assert _selected() == ["dvn2"], _selected()
    assert [n for n, p in _driven(st) if p] == ["dvn2"]
    bpy.ops.allset.sdk_close()


def test_node_click_selects_a_joint():
    _clear()
    arm = bpy.data.armatures.new("skel")
    ob = bpy.data.objects.new("skel", arm)
    bpy.context.scene.collection.objects.link(ob)
    _select(ob)
    bpy.ops.object.mode_set(mode='EDIT')
    for i, name in enumerate(("joint1", "joint2")):
        eb = arm.edit_bones.new(name)
        eb.head, eb.tail = (i, 0, 0), (i, 0, 1)
    bpy.ops.object.mode_set(mode='POSE')
    pbs = ob.pose.bones
    for pb in pbs:
        cb.set_bone_selected(pb, True)
    arm.bones.active = arm.bones["joint2"]
    st = bpy.context.window_manager.allset_sdk
    bpy.ops.allset.sdk_window()
    assert sorted(n for n, _p in _driven(st)) == ["joint1", "joint2"], _driven(st)
    bpy.ops.allset.sdk_pick(which='NODE', index=_index(st, "joint1"))
    assert [pb.name for pb in pbs if cb.bone_selected(pb)] == ["joint1"]
    assert arm.bones.active.name == "joint1"
    bpy.ops.allset.sdk_pick(which='NODE', index=_index(st, "joint2"), toggle=True)
    assert sorted(pb.name for pb in pbs if cb.bone_selected(pb)) == ["joint1", "joint2"]
    assert arm.bones.active.name == "joint2"
    bpy.ops.allset.sdk_close()
    bpy.ops.object.mode_set(mode='OBJECT')
