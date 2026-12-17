"""#780: a face click in the side (orthographic) view picks the face in front, never the one behind it.

Face mode in a new Maya scene's side view: clicks across a sphere (solid shading, the view's centre at, in front of
and behind the sphere's centre), and clicks on the cap of a cylinder seen down its axis in wireframe shading
(X-ray: the front and back caps' faces cover the same pixels), with the Select tool and the Move tool. Every click
picks one face, and that face looks toward the viewer, the one the preselection highlight shows."""

import math
import os
import sys

import bmesh
import bpy
from bpy_extras import view3d_utils
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import check, ev, load_maya_layout, run, setup, step, view3d, win  # noqa: E402

C = {"bad": {}, "picked": {}, "clicks": {}}
GRID = (-0.6, -0.3, 0.0, 0.3, 0.6)
# cylinder cap: points around the centre at 0.6 of the radius (inside one cap wedge each)
RING = tuple((0.6 * math.cos(math.radians(a)), 0.6 * math.sin(math.radians(a))) for a in range(15, 360, 30))


@step
def s_setup():
    setup()
    load_maya_layout()


def _scene(case, kind, shading, tool):
    def go():
        area, region = view3d()
        space = area.spaces.active
        with bpy.context.temp_override(window=win(), area=area, region=region):
            if bpy.context.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            for ob in [o for o in bpy.data.objects if o.type == 'MESH']:
                bpy.data.objects.remove(ob)
            bpy.ops.allset.create(kind=kind)
            ob = bpy.context.active_object
            if kind == 'CYLINDER':
                ob.rotation_euler = (0.0, math.radians(90.0), 0.0)     # its caps face +X / -X: the side view's axis
            bpy.context.view_layer.update()
            bpy.ops.view3d.view_axis(type='RIGHT')
            bpy.ops.view3d.view_selected()
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.wm.tool_set_by_id(name=tool)
        space.shading.type = shading
        bpy.context.tool_settings.mesh_select_mode = (False, False, True)
        C["ob"] = ob.name
        C["case"] = case
        for k in ("bad", "picked", "clicks"):
            C[k][case] = [] if k == "bad" else 0
    go.__name__ = f"s_scene_{case}"
    step(go)


def _depth(case, depth):
    def go():
        area, _region = view3d()
        rv3d = area.spaces.active.region_3d
        ob = bpy.data.objects[C["ob"]]
        forward = rv3d.view_rotation @ Vector((0.0, 0.0, -1.0))
        rv3d.view_location = ob.matrix_world.translation - forward * depth * max(ob.dimensions)
        C["forward"] = forward
    go.__name__ = f"s_depth_{case}_{depth}"
    step(go)


def _click(case, gx, gy, look=True, **mods):
    def go():
        area, region = view3d()
        rv3d = area.spaces.active.region_3d
        ob = bpy.data.objects[C["ob"]]
        right = rv3d.view_rotation @ Vector((1.0, 0.0, 0.0))
        up = rv3d.view_rotation @ Vector((0.0, 1.0, 0.0))
        r = min(d for d in ob.dimensions if d > 1e-6) / 2
        p = ob.matrix_world.translation + right * gx * r + up * gy * r
        xy = view3d_utils.location_3d_to_region_2d(region, rv3d, p)
        x, y = region.x + int(xy.x), region.y + int(xy.y)
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
        ev('MOUSEMOVE', 'NOTHING', x=x + 1, y=y)
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
        ev('LEFTMOUSE', 'PRESS', x=x, y=y, **mods)
        ev('LEFTMOUSE', 'RELEASE', x=x, y=y, **mods)
        C["last"] = (round(gx, 2), round(gy, 2))
    go.__name__ = f"s_click_{case}_{gx:.2f}_{gy:.2f}_{'_'.join(mods)}"
    step(go)
    if not look:
        return

    def look():
        ob = bpy.data.objects[C["ob"]]
        bm = bmesh.from_edit_mesh(ob.data)
        faces = [f for f in bm.faces if f.select]
        C["clicks"][case] += 1
        if len(faces) != 1:
            C["bad"][case].append((C["last"], f"{len(faces)} faces"))
            return
        n = (ob.matrix_world.to_3x3() @ faces[0].normal).normalized()
        if n.dot(C["forward"]) >= 0.0:
            C["bad"][case].append((C["last"], "a face behind"))
            return
        C["picked"][case] += 1
    look.__name__ = f"s_look_{case}_{gx:.2f}_{gy:.2f}"
    step(look)


def _report(case):
    def go():
        print("ISSUE780", case, C["picked"][case], C["clicks"][case], C["bad"][case], flush=True)
        check(f"{case}: every click picks one face in front ({C['picked'][case]}/{C['clicks'][case]}; "
              f"{C['bad'][case][:6]})", not C["bad"][case] and C["picked"][case] == C["clicks"][case])
    go.__name__ = f"s_report_{case}"
    step(go)


_scene("sphere_solid", 'SPHERE', 'SOLID', "builtin.select_box")
for _d in (0.0, 0.3, -0.3, 2.0):
    _depth("sphere_solid", _d)
    for _gx in GRID:
        for _gy in GRID:
            _click("sphere_solid", _gx, _gy)
_report("sphere_solid")

for _tool in ("builtin.select_box", "builtin.move"):
    _case = "cylinder_wire_" + _tool.split(".")[1]
    _scene(_case, 'CYLINDER', 'WIREFRAME', _tool)
    for _d in (0.0, 2.0):
        _depth(_case, _d)
        for _gx, _gy in RING:
            _click(_case, _gx, _gy)
    _report(_case)


def _count(label, want):
    def go():
        ob = bpy.data.objects[C["ob"]]
        bm = bmesh.from_edit_mesh(ob.data)
        faces = [f for f in bm.faces if f.select]
        front = all((ob.matrix_world.to_3x3() @ f.normal).dot(C["forward"]) < 0.0 for f in faces)
        check(f"modifiers: {label}: {want} front face(s) selected ({len(faces)}, front {front})",
              len(faces) == want and front)
    go.__name__ = f"s_count_{label.replace(' ', '_')}"
    step(go)


# Maya click modifiers on the wireframe cap: Shift toggles, Ctrl deselects, Ctrl+Shift adds
_scene("mods", 'CYLINDER', 'WIREFRAME', "builtin.select_box")
_depth("mods", 0.0)
A, B = RING[0], RING[3]
_click("mods", *A, look=False)
_count("click", 1)
_click("mods", *B, look=False, shift=True)
_count("Shift+click another", 2)
_click("mods", *B, look=False, shift=True)
_count("Shift+click it again", 1)
_click("mods", *B, look=False, ctrl=True, shift=True)
_count("Ctrl+Shift+click", 2)
_click("mods", *B, look=False, ctrl=True, shift=True)
_count("Ctrl+Shift+click it again", 2)
_click("mods", *A, look=False, ctrl=True)
_count("Ctrl+click", 1)

run()
