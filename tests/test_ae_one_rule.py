"""Attribute Editor rows and buttons follow the Channel Box and the AE's own node, like Maya."""
from importlib import import_module

import bpy

import kit

ae_rows = import_module(kit.MODULE + ".ui.ae_rows")
channel_box = import_module(kit.MODULE + ".ui.channel_box")


class _Layout:
    """Records the properties an AE draw puts in its fields."""
    def __init__(self, props):
        self.props = props
        self.alert = False
        self.enabled = True

    def column(self, **_kw):
        return self

    def split(self, **_kw):
        return self

    def row(self, **_kw):
        return self

    def label(self, **_kw):
        pass

    def prop(self, owner, attr, **kw):
        self.props.append((owner, attr, kw.get("index")))


def _root_joint_at(x, y, z):
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.ops.object.armature_add(location=(x, y, z))
    arm = bpy.context.object
    bpy.ops.object.mode_set(mode='POSE')
    pb = arm.pose.bones[0]
    pb.rotation_mode = 'XYZ'                # a kit joint (Maya Euler rotation)
    for b in arm.pose.bones:
        b.select = b == pb
    arm.data.bones.active = pb.bone
    return arm, pb


def test_a_root_joint_s_translate_is_its_position():
    """Maya's AE shows a root joint's Translate as its position (the Channel Box's numbers), not 0 0 0."""
    _arm, pb = _root_joint_at(1.0, 2.0, 3.0)
    assert channel_box.lead(bpy.context) == pb, channel_box.lead(bpy.context)
    props = []
    ae_rows.draw_transform_channels(_Layout(props), bpy.context, pb)
    cb = bpy.context.scene.allset_cb
    assert (cb, "tx_text", None) in props, props
    assert [float(getattr(cb, k + "_text")) for k in ("tx", "ty", "tz")] == [1.0, 2.0, 3.0], \
        [getattr(cb, k + "_text") for k in ("tx", "ty", "tz")]


def _ae_shows_cube_with_sphere_selected():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.ops.mesh.primitive_cube_add()
    cube = bpy.context.object
    bpy.ops.mesh.primitive_uv_sphere_add(location=(4, 0, 0))
    sphere = bpy.context.object
    for o in bpy.context.view_layer.objects:
        o.select_set(o is sphere)
    bpy.context.view_layer.objects.active = sphere
    wm = bpy.context.window_manager
    wm.allset_ae_auto_load = False
    wm.allset_ae_node = cube.name
    return cube, sphere


def test_ae_buttons_act_on_the_ae_node_not_the_selection():
    """Maya: an AE button names the node the AE shows (Load Attributes alone takes the selection)."""
    ae_ops = import_module(kit.MODULE + ".ui.ae_operators")
    cube, sphere = _ae_shows_cube_with_sphere_selected()
    try:
        for p in (*cube.data.polygons, *sphere.data.polygons):
            p.use_smooth = False
        assert bpy.ops.allset.ae_on_node(op="object.shade_smooth") == {'FINISHED'}
        assert all(p.use_smooth for p in cube.data.polygons)
        assert not any(p.use_smooth for p in sphere.data.polygons)
        assert ae_ops.run_on_node(bpy.context, "allset.smooth_preview", {"level": 3}) == {'FINISHED'}
        display = import_module(kit.MODULE + ".operators.display")
        assert display.preview_modifier(cube, create=False) is not None
        assert display.preview_modifier(sphere, create=False) is None
        md = cube.modifiers.new("bevel1", 'BEVEL')
        sphere.modifiers.new("bevel1", 'BEVEL')
        assert bpy.ops.allset.ae_modifier(modifier=md.name, action='REMOVE') == {'FINISHED'}
        assert "bevel1" not in cube.modifiers and "bevel1" in sphere.modifiers
        assert bpy.ops.allset.ae_add_limit(type='LIMIT_LOCATION') == {'FINISHED'}
        assert len(cube.constraints) == 1 and len(sphere.constraints) == 0
        assert sphere.select_get() and bpy.context.view_layer.objects.active is sphere   # the selection stays
    finally:
        bpy.context.window_manager.allset_ae_auto_load = True


def test_deformer_tabs_newest_first_and_a_blend_shape_tab():
    """Maya's AE: transform | shape | the history, newest first (polyBevel2, polyBevel1) | blendShape1 | ..."""
    ae_nodes = import_module(kit.MODULE + ".ui.ae_nodes")
    cb_inputs = import_module(kit.MODULE + ".ui.cb_inputs")
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.object
    first = ob.modifiers.new("Bevel", 'BEVEL')
    second = ob.modifiers.new("Bevel.001", 'BEVEL')
    ob.shape_key_add(name="Basis")
    ob.shape_key_add(name="smile")
    keys = [t[0] for t in ae_nodes.tabs(ob)]
    mods = [k for k in keys if k.startswith("M:")]
    assert mods == [f"M:{second.name}", f"M:{first.name}"], keys
    bs = next(k for k in keys if k.startswith("BS"))
    assert keys.index(bs) > keys.index(mods[-1]), keys
    assert ae_nodes.tab_target(ob, bs) == ob.data.shape_keys
    assert [m.name for m in cb_inputs.shown_inputs(ob)] == [second.name, first.name]   # the Channel Box INPUTS too
