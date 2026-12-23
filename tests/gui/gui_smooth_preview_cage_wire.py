"""Smooth Mesh Preview 3 in a real UI (Maya layout): a selected 10 x 6 sphere shows only its 110 base edges, laid on
the smooth surface, not the edges the smoothing adds; with Wireframe on Shaded, unselected, in wireframe shading and
in component mode too. Shots: ALLSET_GUI_SHOTS."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, load_maya_layout, run, screenshot, setup, step, tap, view3d, win  # noqa: E402

SHOTS = os.path.join(os.environ.get("ALLSET_GUI_SHOTS", ""), "") or None
C = {}


def _shot(name):
    if SHOTS:
        screenshot(os.path.join(SHOTS, f"smooth_cage_{bpy.app.version_string[:3]}_{name}.png"))


def _space():
    return view3d()[0].spaces.active


def _wire_edges():
    sw = import_module(MODULE + ".ui.selection_wire")
    ob = bpy.data.objects[C["name"]]
    return sw._entry(ob, bpy.context.evaluated_depsgraph_get())[1]


@step
def s_setup():
    setup()
    load_maya_layout()
    bpy.ops.allset.keymap_activate()
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=6)
        ob = bpy.context.active_object
        C["name"] = ob.name
        bpy.ops.view3d.view_selected()
    _space().overlay.show_wireframes = False
    _shot("0_before")


@step
def s_three():
    tap('THREE')


@step
def s_three_check():
    sub = import_module(MODULE + ".operators.display").preview_modifier(bpy.data.objects[C["name"]], create=False)
    check("3 makes the preview, shown on the smooth surface, Blender's wire on the base edges only",
          sub is not None and sub.show_viewport and sub.show_on_cage and sub.show_only_control_edges)
    n = _wire_edges()
    check(f"3: the selection wire is the 110 base edges on the smooth surface ({n} edges = 110 x 4)", n == 440)
    _shot("1_selected_3")
    _space().overlay.show_wireframes = True


@step
def s_wos():
    _shot("2_selected_wireframe_on_shaded")
    bpy.data.objects[C["name"]].select_set(False)


@step
def s_wos_unselected():
    _shot("3_unselected_wireframe_on_shaded")
    _space().overlay.show_wireframes = False
    bpy.data.objects[C["name"]].select_set(True)
    _space().shading.type = 'WIREFRAME'


@step
def s_wireframe():
    _shot("4_selected_wireframe_shading")
    _space().shading.type = 'SOLID'
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='EDGE')
        bpy.ops.mesh.select_all(action='DESELECT')


@step
def s_edit():
    _shot("5_edge_mode")
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.object.mode_set(mode='OBJECT')
    tap('TWO')


@step
def s_two_check():
    n = _wire_edges()
    me = bpy.data.objects[C["name"]].evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    check(f"2 keeps the whole wire ({n} edges)", n == len(me.edges) > 440)
    _shot("6_selected_2")


run()
