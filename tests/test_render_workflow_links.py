"""Render workflow links: Select Lights Illuminating / Shadowing Object pick the lights whose Blender light linking
reaches the selected objects; Rendering Flags and Render Pass Sets open the matching Properties tabs; the Render
Settings tab row (Common / renderer / AOVs) sits on the Render, Output and View Layer tabs and names the renderer
tab after the render engine."""

from importlib import import_module

import bpy

import kit

menu_map = import_module(kit.MODULE + ".ui.menu_map")
notices = import_module(kit.MODULE + ".ui.notices")
lls = import_module(kit.MODULE + ".operators.light_link_select")
rsp = import_module(kit.MODULE + ".ui.render_settings_panel")
compat = import_module(kit.MODULE + ".compat")


def _clear():
    if bpy.context.active_object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for col in list(bpy.data.collections):
        bpy.data.collections.remove(col)


def _mesh(name):
    me = bpy.data.meshes.new(name)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _light(name):
    ob = bpy.data.objects.new(name, bpy.data.lights.new(name, 'POINT'))
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _link(light, ob, state, kind='RECEIVER'):
    links = light.light_linking
    attr = "receiver_collection" if kind == 'RECEIVER' else "blocker_collection"
    col = getattr(links, attr)
    if col is None:
        col = bpy.data.collections.new(f"{light.name}_{kind}")
        setattr(links, attr, col)
    col.objects.link(ob)
    col.collection_objects[list(col.objects).index(ob)].light_linking.link_state = state


def _select(*obs):
    for o in bpy.context.scene.objects:
        o.select_set(False)
    for o in obs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = obs[-1]


def _scene():
    _clear()
    cube, sphere = _mesh("pCube1"), _mesh("pSphere1")
    every, minus_cube, only_sphere = _light("allLight"), _light("noCubeLight"), _light("sphereLight")
    _link(minus_cube, cube, 'EXCLUDE')
    _link(only_sphere, sphere, 'INCLUDE')
    return cube, sphere, every, minus_cube, only_sphere


def _selected_names():
    return sorted(o.name for o in bpy.context.selected_objects)


def test_reach_rules():
    cube, sphere, every, minus_cube, only_sphere = _scene()
    assert lls.reaches(every, cube) and lls.reaches(every, sphere)
    assert not lls.reaches(minus_cube, cube) and lls.reaches(minus_cube, sphere)
    assert not lls.reaches(only_sphere, cube) and lls.reaches(only_sphere, sphere)
    # a child collection entry covers its objects
    col = bpy.data.collections.new("group")
    col.objects.link(cube)
    parent = every.light_linking.receiver_collection = bpy.data.collections.new("allLight_links")
    parent.children.link(col)
    parent.collection_children[0].light_linking.link_state = 'EXCLUDE'
    assert not lls.reaches(every, cube) and lls.reaches(every, sphere)


def test_select_lights_illuminating_object():
    cube, sphere, every, minus_cube, only_sphere = _scene()
    _select(cube)
    assert bpy.ops.allset.select_linking_lights(kind='RECEIVER') == {'FINISHED'}
    assert _selected_names() == ["allLight"], _selected_names()
    _select(sphere)
    bpy.ops.allset.select_linking_lights(kind='RECEIVER')
    assert _selected_names() == ["allLight", "noCubeLight", "sphereLight"], _selected_names()


def test_select_lights_shadowing_object():
    cube, sphere, every, minus_cube, only_sphere = _scene()
    _link(every, cube, 'EXCLUDE', kind='BLOCKER')
    _select(cube)
    bpy.ops.allset.select_linking_lights(kind='BLOCKER')
    # light links don't change shadow links: only allLight's shadow link leaves the cube out
    assert _selected_names() == ["noCubeLight", "sphereLight"], _selected_names()


def test_nothing_selected_keeps_selection():
    cube, sphere, every, *_ = _scene()
    _select(every)          # only a light: no object to read
    assert bpy.ops.allset.select_linking_lights(kind='RECEIVER') == {'CANCELLED'}
    assert _selected_names() == ["allLight"]


def test_menu_rows_mapped():
    rows = {
        "Lighting/Shading/Select Lights Illuminating Object": ("allset.select_linking_lights", {"kind": 'RECEIVER'}),
        "Lighting/Shading/Select Lights Shadowing Object": ("allset.select_linking_lights", {"kind": 'BLOCKER'}),
        "Windows/Rendering Editors/Rendering Flags": ("allset.open_editor", {"ui_type": 'PROPERTIES', "tab": 'OBJECT',
                                                                             "search": "Visibility"}),
        "Windows/Relationship Editors/Render Pass Sets": ("allset.open_editor", {"ui_type": 'PROPERTIES',
                                                                                 "tab": 'VIEW_LAYER'}),
    }
    for path, (op, props) in rows.items():
        kind, target, got = menu_map.spec(path)
        assert (kind, target, got) == ("op", op, props), (path, menu_map.spec(path))
        mod, name = op.split(".")
        assert compat.has_op(getattr(bpy.ops, mod), name), op
        assert path not in notices.NOTICES, path
    # the Properties search text matches Blender's object Visibility panel
    assert bpy.types.OBJECT_PT_visibility.bl_label == "Visibility"


def test_render_settings_tab_row():
    contexts = {cls.bl_context for cls in (rsp.ALLSET_PT_render_tabs_output, rsp.ALLSET_PT_render_tabs_view_layer)}
    assert contexts == {"output", "view_layer"}
    # Render tab: drawn in Blender's engine panel, right under Render Engine
    assert rsp._draw_in_engine_panel in bpy.types.RENDER_PT_context._dyn_ui_initialize()
    tabs = {item.identifier for item in bpy.types.SpaceProperties.bl_rna.properties["context"].enum_items}
    assert {tab for _text, tab in rsp.TABS} <= tabs, tabs
    assert [text for text, _tab in rsp.TABS] == ["Common", None, "AOVs"]
    for cls in (rsp.ALLSET_PT_render_tabs_output, rsp.ALLSET_PT_render_tabs_view_layer):
        assert hasattr(bpy.types, cls.__name__), cls.__name__     # registered while Maya mode is on
        assert cls.bl_order < 0 and 'HIDE_HEADER' in cls.bl_options
    scene = bpy.context.scene
    for engine, label in (('CYCLES', "Cycles"), ('BLENDER_WORKBENCH', "Workbench")):
        scene.render.engine = engine
        assert rsp.engine_label(scene) == label, (engine, rsp.engine_label(scene))
    scene.render.engine = 'BLENDER_EEVEE'
    assert "EEVEE" in rsp.engine_label(scene)
