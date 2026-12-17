"""#784 in a real UI: the UV Editor's Shift+RMB Rotate Clockwise / Counterclockwise and Modify > Rotate
(counterclockwise) turn the selected UVs by 90 degrees at once, without starting an interactive rotate."""

import math
import os
import sys

import bmesh
import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import check, ev, run, setup, step, view3d, win  # noqa: E402

C = {}


def uv_area():
    return next(a for a in win().screen.areas if a.as_pointer() == C["area"])


def uv_override():
    area = uv_area()
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return bpy.context.temp_override(window=win(), area=area, region=region)


def uvs():
    ob = bpy.context.edit_object
    bm = bmesh.from_edit_mesh(ob.data)
    layer = bm.loops.layers.uv.active
    return [tuple(lp[layer].uv) for f in bm.faces for lp in f.loops]


def modal_names():
    return [op.bl_idname for op in win().modal_operators]


def angle_turned(before, after):
    """The turn (degrees, counterclockwise positive) from ``before`` to ``after`` about their centre."""
    cx = sum(p[0] for p in before) / len(before)
    cy = sum(p[1] for p in before) / len(before)
    a0 = math.atan2(before[0][1] - cy, before[0][0] - cx)
    a1 = math.atan2(after[0][1] - cy, after[0][0] - cx)
    return round(math.degrees(math.atan2(math.sin(a1 - a0), math.cos(a1 - a0))))


@step
def s_setup():
    setup()
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob)
        bpy.ops.mesh.primitive_plane_add(size=2)
        bpy.context.object.scale.x = 1.0
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
    ob = bpy.context.edit_object
    bm = bmesh.from_edit_mesh(ob.data)
    layer = bm.loops.layers.uv.active
    for lp in (lp for f in bm.faces for lp in f.loops):        # a tall shell: 0.2 wide, 0.8 high
        u, v = lp[layer].uv
        lp[layer].uv = (0.4 + 0.2 * u, 0.1 + 0.8 * v)
    bmesh.update_edit_mesh(ob.data)
    C["area"] = area.as_pointer()
    area.ui_type = 'UV'


def turn(name, run_it, want):
    @step
    def s_run():
        with uv_override():
            bpy.ops.uv.select_all(action='SELECT')
            C["before"] = uvs()
            run_it()

    @step
    def s_check():
        running = modal_names()
        after = uvs()
        got = angle_turned(C["before"], after)
        print("ISSUE784", name, running, got, flush=True)
        check(f"{name}: no interactive rotate left running ({running})",
              not any("rotate" in n.lower() or "transform" in n.lower() for n in running))
        check(f"{name}: the UVs turned {want} degrees at once ({got})", got == want)
        if running:
            ev('ESC', 'PRESS')
            ev('ESC', 'RELEASE')


def marking(direction):
    def go():
        from importlib import import_module
        from sim import MODULE
        menus = import_module(MODULE + ".marking.menus")
        modal = import_module(MODULE + ".marking.modal")
        action = menus._ROTATE.radial[direction][1]
        modal.run_action(bpy.context, action)
    return go


def menu_rotate():
    bpy.ops.allset.menu_item(item="UV Editor/Modify/Rotate")


turn("marking_clockwise", marking("E"), -90)
turn("marking_counterclockwise", marking("W"), 90)
turn("modify_rotate", menu_rotate, 90)

run()
