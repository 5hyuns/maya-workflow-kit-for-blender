"""#791: Multi-Cut's Ctrl+click and Ctrl+middle-click cut the loop the preview shows, never through an edge hidden
behind the mesh that happens to be nearer to the mouse on screen; the Insert Edge Loop and Offset Edge Loop tools
take the edge in sight too."""

import os
import sys
from importlib import import_module

import bmesh
import bpy
from mathutils import Quaternion

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, run, setup, step, view3d, win  # noqa: E402

C = {}


def op(name):
    return import_module(MODULE + ".operators." + name)


def override():
    area, region = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=region)


def mesh():
    b = bmesh.from_edit_mesh(bpy.context.edit_object.data)
    b.verts.ensure_lookup_table()
    b.edges.ensure_lookup_table()
    return b


def cube(tool):
    """A cube of 4 x 4 x 4 faces seen from a corner, with ``tool`` on."""
    with override():
        if bpy.context.object and bpy.context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='SELECT')
        bpy.ops.object.delete(use_global=False)
        bpy.ops.mesh.primitive_cube_add(size=2)
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.subdivide(number_cuts=3)
        space = view3d()[0].spaces.active
        space.shading.type = 'SOLID'
        space.shading.show_xray = False
        rv = space.region_3d
        rv.view_rotation = Quaternion((0.82, 0.42, 0.17, 0.35)).normalized()
        rv.view_perspective = 'PERSP'
        rv.view_location = (0, 0, 0)
        rv.view_distance = 7
        bpy.ops.wm.tool_set_by_id(name=tool, space_type='VIEW_3D')
        bpy.ops.ed.undo_push(message="cube")


def spot():
    """A region point where the nearest edge on screen is hidden and another edge is in sight: (x, y, edge in sight)."""
    with override():
        ctx = bpy.context
        region, rv3d = ctx.region, ctx.region_data
        mt, mc = op("mesh_tools"), op("multi_cut")
        cx, cy = region.width // 2, region.height // 2
        for dy in range(-90, 91, 7):
            for dx in range(-90, 91, 7):
                m = (cx + dx, cy + dy)
                seen = mc.pick(ctx, region, rv3d, m, edges_only=True)
                _ob, any_edge = mt.pick((region, rv3d), mt._mesh_objects(ctx), m, 'EDGE', mt.PICK_RADIUS)
                if seen is not None and any_edge not in (-1, seen[1][1]) and 0.1 < seen[1][2] < 0.9:
                    return m[0], m[1], seen[1][1]
    return None


def where(x, y):
    region = view3d()[1]
    return {"x": region.x + x, "y": region.y + y}


def on_edge(co):
    """A vertex of the mesh lies inside the edge ``co`` (its two ends before the cut)."""
    a, b = co
    return any(abs((v.co - a).length + (v.co - b).length - (b - a).length) < 1e-5
               and min((v.co - a).length, (v.co - b).length) > 1e-3 for v in mesh().verts)


def case(name, tool, press, middle=False):
    def ready():
        cube(tool)

    def hover():
        C["spot"] = spot()
        check(f"{name}: a place with a hidden edge nearer to the mouse ({C['spot']})", C["spot"] is not None)
        x, y, i = C["spot"]
        C["edge"] = tuple(v.co.copy() for v in mesh().edges[i].verts)
        C["count"] = len(mesh().verts)
        ev('MOUSEMOVE', 'NOTHING', **where(x - 1, y))
        press(where(x, y))

    def verify():
        added = len(mesh().verts) - C["count"]
        check(f"{name}: a loop was cut ({added} new vertices)", added > 0)
        if middle is None:            # Offset Edge Loop: a new loop on each side, the edge itself stays
            a, b = C["edge"]
            near = [min(e.calc_length() for e in v.link_edges) for v in mesh().verts
                    if min((v.co - a).length, (v.co - b).length) < 1e-5]
            check(f"{name}: beside the edge in sight ({near})", len(near) == 2 and max(near) < 0.49)
        else:
            check(f"{name}: through the edge in sight", on_edge(C["edge"]))
            a, b = C["edge"]
            mid = any((v.co - (a + b) / 2).length < 1e-4 for v in mesh().verts)
            check(f"{name}: in its middle: {middle}", mid == middle)
    for f in (ready, lambda: None, hover, verify):
        step(f)


def ctrl(button):
    def press(p):
        ev('LEFT_CTRL', 'PRESS', ctrl=True, **p)
        ev('MOUSEMOVE', 'NOTHING', ctrl=True, **p)
        ev(button, 'PRESS', ctrl=True, **p)
        ev(button, 'RELEASE', ctrl=True, **p)
        ev('LEFT_CTRL', 'RELEASE', **p)
    return press


def click(p):
    ev('LEFTMOUSE', 'PRESS', **p)
    ev('LEFTMOUSE', 'RELEASE', **p)


def drag(p):
    ev('LEFTMOUSE', 'PRESS', **p)
    for i in (10, 20, 30):
        ev('MOUSEMOVE', 'NOTHING', x=p["x"] + i, y=p["y"])
    ev('LEFTMOUSE', 'RELEASE', x=p["x"] + 30, y=p["y"])


@step
def s_setup():
    setup()


case("Ctrl+middle-click", "allset.multi_cut_tool", ctrl('MIDDLEMOUSE'), middle=True)
case("Ctrl+click", "allset.multi_cut_tool", ctrl('LEFTMOUSE'))
case("Insert Edge Loop", "allset.insert_edge_loop_tool", click)
case("Offset Edge Loop", "allset.offset_edge_loop_tool", drag, middle=None)

run()
