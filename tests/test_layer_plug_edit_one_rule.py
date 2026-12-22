"""The script command keyframe -edit on a node's attribute (pCube1.tx) with animation layers, like Maya: it edits the
attribute's curve on the selected animation layer; when that layer is locked, or BaseAnimation is selected, the
BaseAnimation curve. -relative adds to the curve it edits. The curve comes from ``key_nodes.plug_curve``."""

from importlib import import_module

import bpy

import kit


def _mod(name):
    return import_module(kit.MODULE + "." + name)


cmds = _mod("command_line.cmds_shim")
cb = _mod("ui.channel_box")
dag = _mod("operators.dag")
al = _mod("operators.anim_layers")


def _layers_off():
    sc = bpy.context.scene
    while len(sc.allset_anim_layers) > 0 and bpy.ops.allset.anim_layer_delete.poll():
        if bpy.ops.allset.anim_layer_delete() != {'FINISHED'}:
            break
    sc.allset_anim_layers.clear()
    sc.allset_anim_layer_index = 0


def _scene(selected, locked):
    """pCube1 Translate X keyed 0 / 10 at frames 1 / 10 on BaseAnimation; AnimLayer1 (from the selection) keyed at
    the same frames with layer values 0. ``selected`` = the layer picked in the Layer Editor, ``locked`` = AnimLayer1
    locked."""
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    _layers_off()
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    sc = bpy.context.scene
    sc.allset_auto_key = False
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.active_object
    ob.name = "pCube1"
    for t, v in ((1, 0.0), (10, 10.0)):
        ob.location[0] = v
        ob.keyframe_insert("location", index=0, frame=t)
    dag.set_picked(bpy.context, [ob])
    bpy.context.view_layer.objects.active = ob
    cb.set_selected_channels([])
    assert bpy.ops.allset.anim_layer_create(from_selected=True) == {'FINISHED'}
    for t, v in ((1, 0.0), (10, 10.0)):        # the result stays the base value: layer value 0
        sc.frame_set(t)
        assert al.key(ob, "location", 0, frame=t, value=v)
    names = [e.name for e in sc.allset_anim_layers]
    assert names == [al.BASE, "AnimLayer1"], names
    sc.allset_anim_layers["AnimLayer1"].lock = locked
    sc.allset_anim_layer_index = names.index(selected)
    al.sync(sc)
    sc.frame_set(1)
    return ob


def _curves(ob):
    """(BaseAnimation values, AnimLayer1 values) of Translate X at frames 1 / 10."""
    base = al.base_curve(ob, "location", 0)
    layer = al._fcurve(al.tracks(ob)["AnimLayer1"].strips[0].action, "location", 0)
    return ([round(k.co.y, 4) for k in base.keyframe_points], [round(k.co.y, 4) for k in layer.keyframe_points])


# (selected layer, AnimLayer1 locked, relative) -> (base, layer) after keyframe -e -t 10 -vc 5 (relative: -vc 1)
CASES = [
    ("AnimLayer1", False, False, ([0.0, 10.0], [0.0, 5.0])),
    ("AnimLayer1", False, True, ([0.0, 10.0], [0.0, 1.0])),
    ("AnimLayer1", True, False, ([0.0, 5.0], [0.0, 0.0])),
    ("AnimLayer1", True, True, ([0.0, 11.0], [0.0, 0.0])),
    (al.BASE, False, False, ([0.0, 5.0], [0.0, 0.0])),
]


def test_keyframe_edit_value_with_layers():
    bad = []
    try:
        for selected, locked, relative, want in CASES:
            ob = _scene(selected, locked)
            if relative:
                cmds.keyframe("pCube1.tx", e=True, t=(10, 10), r=True, vc=1)
            else:
                cmds.keyframe("pCube1.tx", e=True, t=(10, 10), vc=5)
            got = _curves(ob)
            if got != want:
                bad.append((selected, locked, relative, got, want))
    finally:
        _layers_off()
    assert not bad, bad


def test_keyframe_edit_time_on_a_locked_layer_moves_the_base_key():
    try:
        ob = _scene("AnimLayer1", True)
        cmds.keyframe("pCube1.tx", e=True, t=(10, 10), r=True, tc=2)
        base = al.base_curve(ob, "location", 0)
        layer = al._fcurve(al.tracks(ob)["AnimLayer1"].strips[0].action, "location", 0)
        assert [k.co.x for k in base.keyframe_points] == [1.0, 12.0], [k.co.x for k in base.keyframe_points]
        assert [k.co.x for k in layer.keyframe_points] == [1.0, 10.0], [k.co.x for k in layer.keyframe_points]
    finally:
        _layers_off()
