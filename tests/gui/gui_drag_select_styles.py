"""Drag selection of faces in the Maya Workflow Kit layout, like Maya: Tab held + drag, the Modeling Toolkit's Drag
style and the Paint Selection Tool, each plain and with Shift, Ctrl and Ctrl+Shift, from a selected face and from one
that isn't. Seven faces in a row, the faces 1 - 3 selected before every stroke."""

import os
import sys

import bmesh
import bpy
from bpy_extras import view3d_utils
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import check, ev, load_maya_layout, modal_names, run, setup, step, view3d, win  # noqa: E402

ADD_ON, ADD_OFF, LESS, KEEP = {1, 2, 3, 4, 5, 6}, {1, 2, 3, 5, 6, 7}, {1, 2}, {1, 2, 3}
SET_ON, SET_OFF = {3, 4, 5, 6}, {5, 6, 7}
# style -> (after a stroke 3 - 6, after a stroke 5 - 7) plain, with Shift, with Ctrl, with Ctrl+Shift
WANT = {
    'TAB': ((LESS, ADD_OFF), (LESS, ADD_OFF), (ADD_ON, ADD_OFF), (ADD_ON, ADD_OFF)),
    'DRAG': ((SET_ON, SET_OFF), (LESS, ADD_OFF), (LESS, KEEP), (ADD_ON, ADD_OFF)),
    'PAINT': ((ADD_ON, ADD_OFF), (ADD_ON, ADD_OFF), (LESS, KEEP), (LESS, KEEP)),
}
MODS = ((False, False), (True, False), (False, True), (True, True))
NAMES = ("plain", "Shift", "Ctrl", "Ctrl+Shift")


def v3d():
    area, region = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=region)


def in_row(bm):
    return sorted(bm.faces, key=lambda f: f.calc_center_median().x)


def picked():
    bm = bmesh.from_edit_mesh(bpy.context.edit_object.data)
    return {i for i, f in enumerate(in_row(bm), 1) if f.select}


def pick_first_three():
    ob = bpy.context.edit_object
    bm = bmesh.from_edit_mesh(ob.data)
    for f in bm.faces:
        f.select_set(False)
    for f in in_row(bm)[:3]:
        f.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data)


def screen_of(n):
    """Window position of the middle of the face ``n`` (1 - 7)."""
    area, region = view3d()
    p = view3d_utils.location_3d_to_region_2d(region, area.spaces.active.region_3d, Vector((n - 4.0, 0.0, 0.0)))
    return region.x + int(p.x), region.y + int(p.y)


def stroke(style, first, last, shift, ctrl):
    (x0, y0), (x1, y1) = screen_of(first), screen_of(last)
    ev('MOUSEMOVE', 'NOTHING', x=x0, y=y0)
    if style == 'TAB':
        ev('TAB', 'PRESS')
    ev('LEFTMOUSE', 'PRESS', shift=shift, ctrl=ctrl)
    for i in range(1, 17):
        ev('MOUSEMOVE', 'NOTHING', x=int(x0 + (x1 - x0) * i / 16), y=int(y0 + (y1 - y0) * i / 16), shift=shift,
           ctrl=ctrl)
    ev('LEFTMOUSE', 'RELEASE', shift=shift, ctrl=ctrl)
    if style == 'TAB':
        ev('TAB', 'RELEASE')


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_scene():
    bpy.ops.allset.keymap_activate()
    area, _region = view3d()
    with v3d():
        mesh = bpy.data.meshes.new("row")
        verts = [(x - 3.5, y, 0.0) for x in range(8) for y in (-0.5, 0.5)]
        mesh.from_pydata(verts, [], [(2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1) for i in range(7)])
        ob = bpy.data.objects.new("row", mesh)
        bpy.context.scene.collection.objects.link(ob)
        for other in bpy.context.selected_objects:
            other.select_set(False)
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.context.tool_settings.mesh_select_mode = (False, False, True)
    rv3d = area.spaces.active.region_3d
    rv3d.view_perspective = 'ORTHO'
    rv3d.view_rotation = (1.0, 0.0, 0.0, 0.0)       # from the top
    rv3d.view_location = (0.0, 0.0, 0.0)
    rv3d.view_distance = 12.0


def _pick_tool(style):
    with v3d():
        if style == 'TAB':
            bpy.ops.wm.tool_set_by_id(name="builtin.select_box")
        else:
            bpy.ops.allset.drag_tool(style=style)
            tool = bpy.context.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
            tool.operator_properties("view3d.select_circle").radius = 5      # far less than one face


def _steps(style, k, column):
    shift, ctrl = MODS[k]
    first, last = ((3, 6), (5, 7))[column]
    want = WANT[style][k][column]

    def start():
        _pick_tool(style)
        pick_first_three()

    def go():
        stroke(style, first, last, shift, ctrl)

    def done():
        check(f"{style} {NAMES[k]}: a stroke {first} - {last} leaves {sorted(want)} (got {sorted(picked())})",
              picked() == want)
        check(f"{style} {NAMES[k]}: no stroke left running ({modal_names()})",
              not {"ALLSET_OT_tap_hold", "ALLSET_OT_circle_stroke", "VIEW3D_OT_select_circle"} & set(modal_names()))

    for fn in (start, go, done):
        fn.__name__ = f"s_{style}_{k}_{column}_{fn.__name__}"
        step(fn)


for _style in WANT:
    for _k in range(4):
        for _column in (0, 1):
            _steps(_style, _k, _column)

run()
