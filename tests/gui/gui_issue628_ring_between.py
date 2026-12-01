"""#628 in the Maya Workflow Kit layout: click an edge, Shift+double-click a parallel edge on the same edge ring =
the edges of the ring between the two (then Edit Mesh > Collapse takes that row of quads away).
Event simulation can't send DOUBLE_CLICK, so the double-click's operator (``allset.loop_pick``, the "Mesh"
LEFTMOUSE DOUBLE_CLICK item) is invoked at the simulated mouse after real select-tool clicks (click, Shift+click),
so the select history is the one a user makes."""

import os
import sys

import bmesh
import bpy
from bpy_extras import view3d_utils

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import check, ev, run, setup, step, view3d, win, load_maya_layout  # noqa: E402

C = {}


def edit():
    ob = bpy.context.edit_object
    return ob, bmesh.from_edit_mesh(ob.data)


def screen_of(ob, co):
    area, region = view3d()
    p = view3d_utils.location_3d_to_region_2d(region, area.spaces.active.region_3d, ob.matrix_world @ co)
    return region.x + int(p.x), region.y + int(p.y)


def front_ring():
    """Vertical edges of the cube's front face (-Y) in the middle row of quads, sorted by x (4 after 2 cuts)."""
    ob, bm = edit()
    zs = sorted({round(v.co.z, 6) for v in bm.verts})
    y = min(v.co.y for v in bm.verts)
    tol = (zs[1] - zs[0]) * 0.01
    es = [e for e in bm.edges if all(abs(v.co.y - y) < tol for v in e.verts)
          and {round(v.co.z, 6) for v in e.verts} == {zs[1], zs[2]}]
    return ob, sorted(es, key=lambda e: sum(v.co.x for v in e.verts))


def mid(e):
    return (e.verts[0].co + e.verts[1].co) / 2


def invoke(between):
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        return bpy.ops.allset.loop_pick('INVOKE_DEFAULT', True, between=between)


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_scene():
    bpy.ops.allset.keymap_activate()
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.allset.create(kind='CUBE')
        ob = bpy.context.active_object
        ob.scale = (4, 4, 4)
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')     # a kit primitive enters edit mode with nothing selected (Maya)
        bpy.ops.mesh.subdivide(number_cuts=2)
        bpy.context.tool_settings.mesh_select_mode = (False, True, False)
        bpy.ops.mesh.select_all(action='DESELECT')
        rv3d = area.spaces.active.region_3d
        rv3d.view_perspective = 'ORTHO'
        rv3d.view_rotation = (0.7071068, 0.7071068, 0.0, 0.0)      # front view: -Y faces the camera
        bpy.ops.view3d.view_selected()


@step
def s_pick_first():
    ob, ring = front_ring()
    check("the front row of quads has 4 vertical edges", len(ring) == 4)
    x, y = screen_of(ob, mid(ring[0]))
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)


@step
def s_click_first():
    ev('LEFTMOUSE', 'PRESS')
    ev('LEFTMOUSE', 'RELEASE')


@step
def s_pick_second():
    _ob, bm = edit()
    check("the first pick selected one edge", sum(1 for e in bm.edges if e.select) == 1)
    ob, ring = front_ring()
    x, y = screen_of(ob, mid(ring[2]))
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)


@step
def s_shift_click_second():
    ev('LEFTMOUSE', 'PRESS', shift=True)
    ev('LEFTMOUSE', 'RELEASE', shift=True)


@step
def s_between():
    _ob, bm = edit()
    check("Shift+click added the second edge", sum(1 for e in bm.edges if e.select) == 2)
    got = invoke(True)
    ob, ring = front_ring()
    sel = [e for e in bmesh.from_edit_mesh(ob.data).edges if e.select]
    check(f"#628: Shift+double-click a parallel edge selects the ring between ({got}, {len(sel)} edges)",
          len(sel) == 3 and all(e.select for e in ring[:3]) and not ring[3].select)
    C["faces"] = len(bmesh.from_edit_mesh(ob.data).faces)


@step
def s_collapse():
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.mesh.edge_collapse('EXEC_DEFAULT', True)
    _ob, bm = edit()
    check(f"Collapse removes the two quads between the three edges ({C['faces']} -> {len(bm.faces)} faces)",
          len(bm.faces) == C["faces"] - 2)


@step
def s_undo():
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.ed.undo()
        bpy.ops.ed.undo()
    _ob, bm = edit()
    n = sum(1 for e in bm.edges if e.select)
    check(f"undo steps back over the collapse, then over the ring pick ({len(bm.faces)} faces, {n} edges)",
          len(bm.faces) == C["faces"] and n == 2)


run()
