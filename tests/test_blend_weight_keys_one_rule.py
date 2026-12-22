"""Key > Set Blend Shape Target Weight Keys sets no key, like Maya 2026, whatever is selected (with no shape selected
it reports "No shape was selected."). The Channel Box's Key Selected on a weight row keys that weight: with the
default tangents, and on the selected animation layer (solved so the weight shows the same value) when the
blendShape node is in animation layers, its BaseAnimation keys left alone."""

from importlib import import_module

import bpy

import kit

al = import_module(kit.MODULE + ".operators.anim_layers")
cb = import_module(kit.MODULE + ".ui.channel_box")
compat = import_module(kit.MODULE + ".compat")

PATH = 'key_blocks["smile"].value'


def _scene(layered):
    """pCube1 with one target "smile" keyed 0.2 / 0.4 at frames 1 / 10; with ``layered`` the weight is in AnimLayer1
    (selected). The weight then reads 0.9 at frame 10."""
    sc = bpy.context.scene
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for coll in (bpy.data.actions, bpy.data.meshes, bpy.data.shape_keys):
        for d in list(coll):
            if d.users == 0:
                try:
                    coll.remove(d)
                except (AttributeError, RuntimeError):
                    pass
    sc.allset_anim_layers.clear()
    sc.allset_anim_layer_index = 0
    cb.set_selected_channels([])
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.active_object
    ob.name = "pCube1"
    ob.shape_key_add(name="Basis")
    ob.shape_key_add(name="smile")
    for o in sc.objects:
        o.select_set(o == ob)
    bpy.context.view_layer.objects.active = ob
    key = ob.data.shape_keys
    for frame, value in ((1, 0.2), (10, 0.4)):
        sc.frame_set(frame)
        key.key_blocks["smile"].value = value
        key.keyframe_insert(PATH, frame=frame)
    if layered:
        bpy.ops.allset.anim_layer_create(from_selected=False)
        cb.set_selected_channels(["bw:smile"])
        assert bpy.ops.allset.anim_layer_attrs(add=True) == {'FINISHED'}
        assert al.has_layers(key)
    sc.frame_set(10)
    key.key_blocks["smile"].value = 0.9
    return sc, ob, key


def _result(sc, key):
    base = al.base_curve(key, PATH, -1) if al.has_layers(key) else next(
        fc for fc in compat.id_fcurves(key) if fc.data_path == PATH)
    base_keys = [(round(k.co.x, 4), round(k.co.y, 4), k.interpolation) for k in base.keyframe_points]
    layer = None
    if al.has_layers(key):
        name = sc.allset_anim_layers[sc.allset_anim_layer_index].name
        fc = al._fcurve(al.tracks(key)[name].strips[0].action, PATH, 0)
        layer = None if fc is None else [(round(k.co.x, 4), round(k.co.y, 4)) for k in fc.keyframe_points]
    sc.frame_set(11)
    sc.frame_set(10)
    return base_keys, layer, round(key.key_blocks["smile"].value, 4)


def _menu(_ob):
    assert bpy.ops.allset.menu_item(item="Key/Set Blend Shape Target Weight Keys") == {'FINISHED'}


def _cb_key_selected(_ob):
    cb.set_selected_channels(["bw:smile"])
    assert bpy.ops.allset.cb_key_selected() == {'FINISHED'}


def _key_menu():
    """The Key menu item, the operator itself and a weight row picked in the Channel Box first: no key from any."""
    def picked_row(ob):
        cb.set_selected_channels(["bw:smile"])
        _menu(ob)
    return {"Key > Set Blend Shape Target Weight Keys": _menu,
            "operator allset.key_blend_shape_weights": lambda _ob: bpy.ops.allset.key_blend_shape_weights(),
            "Key menu with the weight row picked": picked_row}


def test_menu_sets_no_key():
    for layered in (False, True):
        for name, run in _key_menu().items():
            sc, ob, key = _scene(layered)
            before = _result(sc, key)[:2]
            sc, ob, key = _scene(layered)
            run(ob)
            after = _result(sc, key)[:2]
            assert after == before, (name, layered, before, after)
            assert [k[:2] for k in after[0]] == [(1.0, 0.2), (10.0, 0.4)], (name, after)


def test_menu_with_no_shape_selected_reports_it():
    sc, ob, key = _scene(False)
    for o in sc.objects:
        o.select_set(False)
    try:
        bpy.ops.allset.menu_item(item="Key/Set Blend Shape Target Weight Keys")
    except RuntimeError as ex:
        assert "No shape was selected." in str(ex), ex
    else:
        raise AssertionError("no message with nothing selected")
    assert [k[:2] for k in _result(sc, key)[0]] == [(1.0, 0.2), (10.0, 0.4)]


def test_channel_box_keys_the_weight():
    sc, ob, key = _scene(False)
    _cb_key_selected(ob)
    base, layer, value = _result(sc, key)
    assert [k[:2] for k in base] == [(1.0, 0.2), (10.0, 0.9)] and layer is None and value == 0.9, (base, value)


def test_channel_box_keys_the_weight_on_the_selected_layer():
    sc, ob, key = _scene(True)
    _cb_key_selected(ob)
    base, layer, value = _result(sc, key)
    assert [k[:2] for k in base] == [(1.0, 0.2), (10.0, 0.4)], ("BaseAnimation keeps its keys", base)
    assert layer == [(10.0, 0.5)], layer                       # 0.9 shown = base 0.4 + layer 0.5
    assert value == 0.9, value
