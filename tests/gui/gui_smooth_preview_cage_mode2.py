"""Smooth Mesh Preview 2 in a real UI (Maya layout), like Maya: the cage (the base mesh's edges as straight lines
around the smooth surface) and the same edges as curves on the smooth surface, never the edges the smoothing adds.
Selected: both in the selection colour; unselected: only the cage, in the dormant wire colour; Wireframe on Shaded
adds Blender's wire on the base edges; component mode: the cage in component colours. A cube and a 10 x 6 sphere.
Shots: ALLSET_GUI_SHOTS."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, load_maya_layout, run, screenshot, setup, step, tap, view3d, win  # noqa: E402

SHOTS = os.path.join(os.environ.get("ALLSET_GUI_SHOTS", ""), "") or None
C = {}
SHAPES = (("cube", 12, 8), ("sphere", 110, 60))     # name, base edges, base points


def _shot(name):
    if SHOTS:
        screenshot(os.path.join(SHOTS, f"smooth_mode2_{bpy.app.version_string[:3]}_{C['shape']}_{name}.png"))


def _space():
    return view3d()[0].spaces.active


def _ob():
    return bpy.data.objects[C["name"]]


def _sw():
    return import_module(MODULE + ".ui.selection_wire")


def _override():
    area, region = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=region)


def _make(shape):
    C["shape"] = shape
    if bpy.context.mode != 'OBJECT':
        with _override():
            bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    space = _space()
    space.overlay.show_wireframes = False
    space.shading.type = 'SOLID'
    with _override():
        if shape == "cube":
            bpy.ops.mesh.primitive_cube_add()
        else:
            bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=6)
        ob = bpy.context.active_object
        C["name"] = ob.name
        bpy.ops.view3d.view_selected()


def _checks(base_edges, base_points):
    ob = _ob()
    sub = import_module(MODULE + ".operators.display").preview_modifier(ob, create=False)
    check(f"{C['shape']} 2: the preview on the smooth surface, the components on the cage",
          sub is not None and sub.show_viewport and not sub.show_on_cage)
    dg = bpy.context.evaluated_depsgraph_get()
    entry = _sw()._entry(ob, dg)
    want = base_edges * 2 ** sub.levels + base_edges
    check(f"{C['shape']} 2: the selected wire = the {base_edges} base edges on the surface + the cage "
          f"({entry[1]} edges, want {want})", entry[1] == want)
    check(f"{C['shape']} 2: Blender's own wire of the object stays off", not ob.show_wire)


def _steps(shape, base_edges, base_points):
    @step
    def s_make():
        _make(shape)

    @step
    def s_two():
        tap('TWO')

    @step
    def s_selected():
        _checks(base_edges, base_points)
        _shot("B_selected")
        _space().overlay.show_wireframes = True

    @step
    def s_wos_selected():
        _shot("D_selected_wos")
        _ob().select_set(False)

    @step
    def s_wos_unselected():
        _shot("D2_unselected_wos")
        _space().overlay.show_wireframes = False

    @step
    def s_unselected():
        cages = [ob.name for ob in _sw().cage_objects(bpy.context)]
        check(f"{C['shape']} 2 unselected: the kit draws its cage ({cages})", cages == [C["name"]])
        _shot("C_unselected")
        _ob().select_set(True)
        bpy.context.view_layer.objects.active = _ob()
        with _override():
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_mode(type='EDGE')
            bpy.ops.mesh.select_all(action='DESELECT')
        import bmesh
        bm = bmesh.from_edit_mesh(_ob().data)
        bm.edges.ensure_lookup_table()
        bm.edges[0].select_set(True)
        bmesh.update_edit_mesh(_ob().data)

    @step
    def s_edge():
        _shot("H_edge")
        with _override():
            bpy.ops.mesh.select_mode(type='VERT')
            bpy.ops.mesh.select_all(action='DESELECT')

    @step
    def s_vertex():
        _shot("H2_vertex")


@step
def s_setup():
    setup()
    load_maya_layout()
    bpy.ops.allset.keymap_activate()


for _shape, _edges, _points in SHAPES:
    _steps(_shape, _edges, _points)

run()
