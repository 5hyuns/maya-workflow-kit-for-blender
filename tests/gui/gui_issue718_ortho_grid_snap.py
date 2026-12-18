# SPDX-License-Identifier: GPL-3.0-or-later
"""#718: X + Move handle drag in an orthographic front view lands on the Maya grid's finest lines (1 cm) at every zoom,
for an object and for a component; with Blender's own ortho grid shown it keeps following that grid."""

import os
import sys
from importlib import import_module

import bmesh
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d, region_2d_to_location_3d
from mathutils import Quaternion, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, load_maya_layout, run, setup, step, win  # noqa: E402

GUI_TIMEOUT = 240
C = {}


def area3d():
    return max((a for a in win().screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)


def region3d():
    return next(r for r in area3d().regions if r.type == 'WINDOW')


def override():
    return bpy.context.temp_override(window=win(), area=area3d(), region=region3d())


def cm():
    return import_module(MODULE + ".operators.units").cm_unit()


def pivot():
    ob = bpy.data.objects[C["ob"]]
    if ob.mode == 'EDIT':
        bm = bmesh.from_edit_mesh(ob.data)
        return ob.matrix_world @ next(v.co.copy() for v in bm.verts if v.select)
    return ob.matrix_world.translation.copy()


def reset():
    """The pivot back on the world origin."""
    ob = bpy.data.objects[C["ob"]]
    if ob.mode == 'EDIT':
        bm = bmesh.from_edit_mesh(ob.data)
        next(v for v in bm.verts if v.select).co = ob.matrix_world.inverted() @ Vector()
        bmesh.update_edit_mesh(ob.data)
    else:
        ob.location = (0, 0, 0)


def case(label, half_cm, blender_grid=False):
    """Steps: front view with ``half_cm`` cm from its middle to its side, then an X drag along the X arrow."""
    @step
    def look():
        space = area3d().spaces.active
        rv = space.region_3d
        rv.view_perspective = 'ORTHO'
        rv.view_rotation = Quaternion((0.7071067811865476, 0.7071067811865475, 0, 0))
        rv.is_orthographic_side_view = True
        rv.view_location = (0, 0, 0)
        rv.view_distance = half_cm * cm() * space.lens / 36.0
        space.overlay.show_ortho_grid = blender_grid
        reset()
        area3d().tag_redraw()

    @step
    def hover():
        region = region3d()
        rv = region.data
        check(f"{label}: an axis-aligned orthographic view", not rv.is_perspective and rv.is_orthographic_side_view)
        o = location_3d_to_region_2d(region, rv, pivot())
        size = bpy.context.preferences.view.gizmo_size * bpy.context.preferences.system.ui_scale
        C["p"] = (int(region.x + o.x + size * 0.75), int(region.y + o.y))
        ev('MOUSEMOVE', 'NOTHING', x=C["p"][0], y=C["p"][1])
        ev('MOUSEMOVE', 'NOTHING', x=C["p"][0] + 1, y=C["p"][1])

    @step
    def drag():
        region = region3d()
        x, y = C["p"]
        unit = cm()
        # an end point whose nearest 1 cm point is off the 10 cm points (far) and off the 0.1 cm points (near)
        for end in range(x + 90, x + 190):
            at = region_2d_to_location_3d(region, region.data, (end - region.x, y - region.y), Vector()).x / unit
            if abs(at / 10 - round(at / 10)) > .25 and .2 < abs(at - round(at)) < .4 and round(at) >= 1:
                break
        C["at"] = at
        ev('X', 'PRESS', x=x, y=y)
        ev('LEFTMOUSE', 'PRESS', x=x, y=y)
        for i in range(1, 9):
            ev('MOUSEMOVE', 'NOTHING', x=x + (end - x) * i // 8, y=y)
        ev('LEFTMOUSE', 'RELEASE', x=end, y=y)
        ev('X', 'RELEASE', x=end, y=y)

    @step
    def done():
        n, want = pivot().x / cm(), round(C["at"])
        if blender_grid:
            check(f"{label}: Blender's grid is followed ({n:.3f} cm, mouse at {C['at']:.3f})",
                  abs(n / 10 - round(n / 10)) < 1e-3 and abs(n - C["at"]) <= 5.01)
        else:
            check(f"{label}: lands on the 1 cm line next to the mouse ({n:.4f} cm, mouse at {C['at']:.3f})",
                  abs(n - want) < 1e-3)


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_cube():
    bpy.ops.allset.keymap_activate()
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    with override():
        bpy.ops.allset.create(kind='CUBE')
        bpy.ops.wm.tool_set_by_id(name="builtin.move")
    C["ob"] = bpy.context.view_layer.objects.active.name


case("object, far", 120.0)
case("object, middle", 14.0)
case("object, near", 6.0)
case("object, Blender's ortho grid, far", 120.0, blender_grid=True)


@step
def s_component():
    with override():
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.context.tool_settings.mesh_select_mode = (True, False, False)
        bm = bmesh.from_edit_mesh(bpy.context.edit_object.data)
        for el in (*bm.faces, *bm.edges, *bm.verts):
            el.select = False
        bm.verts.ensure_lookup_table()
        bm.verts[0].select = True
        bm.select_flush_mode()
        bmesh.update_edit_mesh(bpy.context.edit_object.data)
        bpy.ops.wm.tool_set_by_id(name="builtin.move")


case("vertex, far", 120.0)
case("vertex, near", 6.0)

run()
