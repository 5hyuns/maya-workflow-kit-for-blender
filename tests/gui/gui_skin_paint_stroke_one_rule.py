"""A Paint Skin Weights brush stroke on a skin with Normalize Weights Interactive gives each painted vertex what the
Component Editor / skinPercent -tv give it (skin_set_weight.set_weights). Every vertex starts all joint1 (joint2 and
joint3 weigh 0); a Replace 0.3 stroke over the low front of the cylinder leaves joint1 at 0.3 there and shares the
rest between joint2 and joint3 by bone distance, like Maya (Blender's own Auto Normalize would give joint1 back 1).
One Ctrl+Z takes the stroke and the sharing back together."""

import os
import sys
from importlib import import_module

import bmesh
import bpy
from bpy_extras import view3d_utils
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, modal_names, run, setup, step, win, load_maya_layout  # noqa: E402

GUI_TIMEOUT = 200
C = {}
NAMES = ("joint1", "joint2", "joint3")


def mod(name):
    return import_module(MODULE + name)


def main_view():
    toolbox = mod(".ui.toolbox")
    areas = [a for a in win().screen.areas if a.type == 'VIEW_3D' and not toolbox.is_toolbox(a.spaces.active)]
    area = max(areas, key=lambda a: a.width * a.height)
    return area, next(r for r in area.regions if r.type == 'WINDOW')


def screen_of(world):
    _area, r = main_view()
    p = view3d_utils.location_3d_to_region_2d(r, r.data, world)
    return r.x + int(p.x), r.y + int(p.y)


def rows(ob):
    idx = [ob.vertex_groups[n].index for n in NAMES]
    out = []
    for v in ob.data.vertices:
        w = {g.group: g.weight for g in v.groups}
        out.append([w.get(i, 0.0) for i in idx])
    return out


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_scene():
    bpy.ops.allset.keymap_activate()
    joints = mod(".operators.joints")
    k = mod(".operators.units").maya_unit()
    area, r = main_view()
    with bpy.context.temp_override(window=win(), area=area, region=r):
        bpy.ops.allset.create(kind='CYLINDER')
        c = bpy.context.active_object
        bm = bmesh.new()
        bm.from_mesh(c.data)
        vertical = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) > 1e-9]
        bmesh.ops.subdivide_edges(bm, edges=vertical, cuts=9, use_grid_fill=True)
        bm.to_mesh(c.data)
        bm.free()
        bpy.ops.object.select_all(action='DESELECT')
        sk = joints.new_skeleton(bpy.context)
        parent = None
        for z in (-1.0, 0.0, 1.0):
            parent = joints.add_joint(sk, Vector((0, 0, z * k)), parent, length=k)
        joints.finish(bpy.context, sk, list(NAMES))
        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')
        sk.select_set(True)
        c.select_set(True)
        bpy.context.view_layer.objects.active = c
        bpy.ops.allset.bind_skin()
        everything = list(range(len(c.data.vertices)))
        c.vertex_groups["joint1"].add(everything, 1.0, 'REPLACE')
        for n in NAMES[1:]:
            c.vertex_groups[n].remove(everything)
        bpy.ops.object.select_all(action='DESELECT')
        c.select_set(True)
        bpy.context.view_layer.objects.active = c
        bpy.ops.allset.frame(selected=False)
        bpy.ops.allset.paint_skin_weights()
        bpy.ops.allset.paint_skin_weights(settings=True, operation='REPLACE', profile='SOLID', value=0.3,
                                          opacity=1.0, radius=0.4)
    c.vertex_groups.active_index = c.vertex_groups["joint1"].index
    C["k"] = k
    C["mesh"] = c.name
    ts = bpy.context.scene.tool_settings
    check(f"painting ({bpy.context.mode}), Auto Normalize {ts.use_auto_normalize}",
          bpy.context.mode == 'PAINT_WEIGHT' and ts.use_auto_normalize)
    copy = c.copy()                     # the same skin, unlinked: set_weights gives it the expected weights
    copy.data = c.data.copy()
    C["copy"] = copy.name
    with bpy.context.temp_override(window=win(), area=area, region=r):
        bpy.ops.ed.undo_push(message="skin made")       # what one Ctrl+Z after the stroke comes back to
    C["stroke"] = [screen_of(Vector((x * k, -k, -0.7 * k))) for x in (-0.6, -0.3, 0.0, 0.3, 0.6)]
    x, y = C["stroke"][0]
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)


@step
def s_press():
    x, y = C["stroke"][0]
    ev('LEFTMOUSE', 'PRESS', x=x, y=y)


@step
def s_move():
    names = modal_names()
    check(f"the press runs the kit's stroke around Blender's ({names})",
          'ALLSET_OT_skin_paint_stroke' in names and 'PAINT_OT_weight_paint' in names)
    for x, y in C["stroke"][1:]:
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)


@step
def s_release():
    x, y = C["stroke"][-1]
    ev('LEFTMOUSE', 'RELEASE', x=x, y=y)


@step
def s_painted():
    c = bpy.data.objects[C["mesh"]]
    got = rows(c)
    painted = [i for i, w in enumerate(got) if w[0] < 0.999]
    copy = bpy.data.objects[C["copy"]]
    sw = mod(".operators.skin_set_weight")
    sw.set_weights(copy, copy.vertex_groups["joint1"].index, {i: got[i][0] for i in painted}, mode="INTERACTIVE",
                   warn=False)
    want = rows(copy)
    worst = max((abs(a - b) for g, w in zip(got, want) for a, b in zip(g, w)), default=0.0)
    sums = [sum(w) for w in got]
    j1 = [got[i][0] for i in painted]
    split = [got[i] for i in painted if got[i][1] > 0.0 and got[i][2] > 0.0]
    check(f"painted {len(painted)} vertices, joint1 {min(j1, default=0):.3f}-{max(j1, default=0):.3f}, the rest "
          f"split between joint2 and joint3 on {len(split)} (e.g. {split[0] if split else None})",
          painted and abs(min(j1) - 0.3) < 1e-3 and abs(max(j1) - 0.3) < 1e-3 and len(split) > 0)
    check(f"every vertex = set_weights' result (worst difference {worst:.2e}), sums 1 "
          f"({min(sums):.4f}-{max(sums):.4f})", worst < 1e-5 and abs(min(sums) - 1) < 1e-5 and abs(max(sums) - 1) < 1e-5)
    check(f"Auto Normalize is back on ({bpy.context.scene.tool_settings.use_auto_normalize}), the stroke ended "
          f"({modal_names()})", bpy.context.scene.tool_settings.use_auto_normalize
          and 'ALLSET_OT_skin_paint_stroke' not in modal_names())
    _area, r = main_view()
    ev('MOUSEMOVE', 'NOTHING', x=r.x + r.width // 2, y=r.y + r.height - 40)
    ev('Z', 'PRESS', ctrl=True)
    ev('Z', 'RELEASE', ctrl=True)


@step
def s_undone():
    c = bpy.data.objects[C["mesh"]]
    got = rows(c)
    back = all(abs(w[0] - 1.0) < 1e-6 and w[1] == 0.0 and w[2] == 0.0 for w in got)
    check(f"one Ctrl+Z takes the stroke and the sharing back ({bpy.context.mode}, every vertex all joint1: {back})",
          back and bpy.context.mode == 'PAINT_WEIGHT')


run()
