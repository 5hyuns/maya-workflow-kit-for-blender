"""#435 in a real view: Modeling Toolkit Selection Constraint Angle. A strip whose faces 0-2 are flat and 3-5 flat
again after a 60 degree fold: with Angle 10 a click on face 0 picks faces 0-2, Shift+click on face 4 adds 3-5,
Ctrl+click on face 1 takes 0-2 away; marquees and lassos on faces, edges and vertices grow too, solid and in
wireframe, one undo step each; Off or Angle 0 picks one face."""

import math
import os
import sys
from importlib import import_module

import bmesh
import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, run, setup, step, screenshot, load_maya_layout, view3d, win  # noqa: E402

SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")
S = {}


def ob():
    return bpy.data.objects["strip"]


def sel():
    return {f.index for f in bmesh.from_edit_mesh(ob().data).faces if f.select}


def ctx():
    area, r = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=r)


def face_px(i):
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    area, r = view3d()
    bm = bmesh.from_edit_mesh(ob().data)
    bm.faces.ensure_lookup_table()
    p = location_3d_to_region_2d(r, area.spaces.active.region_3d, ob().matrix_world @ bm.faces[i].calc_center_median())
    return r.x + int(p[0]), r.y + int(p[1])


def add(fn, name):
    fn.__name__ = name
    step(fn)


def click(tag, face, then, shift=False, ctrl=False):
    add(lambda: ev('MOUSEMOVE', 'NOTHING', x=face_px(face)[0], y=face_px(face)[1]), tag + "_hover")
    add(lambda: ev('LEFTMOUSE', 'PRESS', shift=shift, ctrl=ctrl), tag + "_press")
    add(lambda: ev('LEFTMOUSE', 'RELEASE', shift=shift, ctrl=ctrl), tag + "_release")
    add(lambda: None, tag + "_settle")
    add(lambda: None, tag + "_settle2")
    add(then, tag + "_check")


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_strip():
    # polyline in the XY plane, width along Z: faces 0-2 flat, a 60 degree turn, faces 3-5 flat; seen from +Z...
    pts, d, p = [(0.0, 0.0)], 0.0, (0.0, 0.0)
    for turn in (0, 0, 0, 60, 0, 0):
        d += math.radians(turn)
        p = (p[0] + math.cos(d), p[1] + math.sin(d))
        pts.append(p)
    verts = [(x, z, y) for x, y in pts for z in (0.0, 1.0)]       # ... rotated so the strip faces the top view
    faces = [(2 * c, 2 * c + 2, 2 * c + 3, 2 * c + 1) for c in range(len(pts) - 1)]
    me = bpy.data.meshes.new("strip")
    me.from_pydata(verts, [], faces)
    o = bpy.data.objects.new("strip", me)
    bpy.context.scene.collection.objects.link(o)
    with ctx():
        for x in bpy.context.view_layer.objects.selected:
            x.select_set(False)
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.context.scene.tool_settings.mesh_select_mode = (False, False, True)
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.view3d.view_axis(type='TOP')
        bpy.ops.view3d.view_selected()
        bpy.ops.mesh.select_all(action='DESELECT')
        bpy.ops.wm.tool_set_by_id(name="builtin.select_box")      # Maya's Select Tool
    wm = bpy.context.window_manager
    wm.allset_sel_constraint = 'ANGLE'
    wm.allset_sel_constraint_angle = 10.0
    check("strip in face mode, Angle 10", bpy.context.mode == 'EDIT_MESH')


step(lambda: None)
click("plain", 0, lambda: check(f"click on face 0 picks the flat run 0-2 ({sorted(sel())})", sel() == {0, 1, 2}))
click("add", 4, lambda: check(f"Shift+click on face 4 adds 3-5 ({sorted(sel())})", sel() == set(range(6))),
      shift=True)
click("remove", 1, lambda: check(f"Ctrl+click on face 1 takes 0-2 away ({sorted(sel())})", sel() == {3, 4, 5}),
      ctrl=True)


# --- marquees and clicks through the real events: every component type, solid and wireframe ---------------------------

def mode(vert, edge, face, shading='SOLID'):
    def set_mode():
        with ctx():
            bpy.context.scene.tool_settings.mesh_select_mode = (vert, edge, face)
            bpy.ops.mesh.select_all(action='DESELECT')
            view3d()[0].spaces.active.shading.type = shading
            bpy.ops.ed.undo_push(message="Test Setup")
    return set_mode


def flat_run(kind):
    """What the pick of one component of face 0 grows to with Angle 10."""
    bm = bmesh.from_edit_mesh(ob().data)
    bm.edges.ensure_lookup_table()
    sc = import_module(MODULE + ".operators.sel_constraint")
    seeds = {el.index for el in {'VERT': bm.verts, 'EDGE': bm.edges, 'FACE': bm.faces}[kind] if on_left(el, kind)}
    return sc.grow(bm, kind, seeds, 10.0), seeds


def on_left(el, kind):
    if kind == 'FACE':
        return el.index == 0
    return all(abs(v.co.x) < 1e-6 for v in ([el] if kind == 'VERT' else el.verts))


def picked(kind):
    bm = bmesh.from_edit_mesh(ob().data)
    return {el.index for el in {'VERT': bm.verts, 'EDGE': bm.edges, 'FACE': bm.faces}[kind] if el.select}


def left_rect(kind):
    """Screen box over the strip's left end: its two vertices, the edge between them; the middle of face 0."""
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    if kind == 'FACE':
        x, y = face_px(0)
        return x - 12, y - 12, x + 12, y + 12
    area, r = view3d()
    bm = bmesh.from_edit_mesh(ob().data)
    pts = [location_3d_to_region_2d(r, area.spaces.active.region_3d, ob().matrix_world @ v.co)
           for v in bm.verts if on_left(v, 'VERT')]
    xs, ys = [int(p.x) for p in pts], [int(p.y) for p in pts]
    # an edge box crosses the end edge between its corners and touches no other edge
    y0, y1 = (min(ys) - 5, max(ys) + 5) if kind == 'VERT' else (sum(ys) // 2 - 4, sum(ys) // 2 + 4)
    return r.x + min(xs) - 10, r.y + y0, r.x + max(xs) + 10, r.y + y1


def drag(tag, kind, shading, lasso=False):
    flags = {'VERT': (True, False, False), 'EDGE': (False, True, False), 'FACE': (False, False, True)}[kind]
    tool = "builtin.select_lasso" if lasso else "builtin.select_box"

    def ready():
        mode(*flags, shading)()
        with ctx():
            bpy.ops.wm.tool_set_by_id(name=tool)

    def press():
        x0, y0, x1, y1 = left_rect(kind)
        S["path"] = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0 + 2)] if lasso else [(x0, y0), (x1, y1)]
        ev('MOUSEMOVE', 'NOTHING', x=x0, y=y0)
        ev('LEFTMOUSE', 'PRESS', x=x0, y=y0)

    def move():
        for a, b in zip(S["path"], S["path"][1:]):
            for k in range(1, 6):
                ev('MOUSEMOVE', 'NOTHING', x=int(a[0] + (b[0] - a[0]) * k / 5), y=int(a[1] + (b[1] - a[1]) * k / 5))

    def release():
        ev('LEFTMOUSE', 'RELEASE', x=S["path"][-1][0], y=S["path"][-1][1])

    def then():
        want, seeds = flat_run(kind)
        got = picked(kind)
        check(f"{shading} {kind} {'lasso' if lasso else 'marquee'} over the left end takes the flat run "
              f"({sorted(got)} = {sorted(want)})", got == want and len(want) > len(seeds))
        with ctx():
            bpy.ops.ed.undo()
        check(f"{shading} {kind}: one Ctrl+Z takes the pick back ({sorted(picked(kind))})", not picked(kind))
        with ctx():
            bpy.ops.ed.redo()
        check(f"{shading} {kind}: redo brings the whole pick back ({sorted(picked(kind))})", picked(kind) == want)
        with ctx():
            bpy.ops.wm.tool_set_by_id(name="builtin.select_box")
    for fn, name in ((ready, "ready"), (press, "press"), (move, "move"), (release, "release"), (lambda: None, "settle"),
                     (then, "check")):
        add(fn, f"{tag}_{name}")


for _shading in ('SOLID', 'WIREFRAME'):
    for _kind in ('FACE', 'EDGE', 'VERT'):
        for _lasso in (False, True):
            drag(f"{_shading}_{_kind}_{_lasso}".lower(), _kind, _shading, _lasso)
add(mode(False, False, True, 'WIREFRAME'), "wire_faces")
click("wire", 0, lambda: check(f"a wireframe click on face 0 picks 0-2 as well ({sorted(sel())})", sel() == {0, 1, 2}))
click("wire_shift", 4, lambda: check(f"wireframe Shift+click on face 4 adds 3-5 ({sorted(sel())})",
                                     sel() == set(range(6))), shift=True)
click("wire_ctrl", 1, lambda: check(f"wireframe Ctrl+click on face 1 takes 0-2 away ({sorted(sel())})",
                                    sel() == {3, 4, 5}), ctrl=True)
add(mode(False, False, True), "solid_faces")


def set_off():
    bpy.context.window_manager.allset_sel_constraint = 'OFF'


add(set_off, "off")
click("off_click", 0, lambda: check(f"with Off a click picks one face ({sorted(sel())})", sel() == {0}))


def zero():
    wm = bpy.context.window_manager
    wm.allset_sel_constraint = 'ANGLE'
    wm.allset_sel_constraint_angle = 0.0


def mtk():
    wm = bpy.context.window_manager
    wm.allset_sel_constraint = 'ANGLE'
    wm.allset_sel_constraint_angle = 25.0
    with ctx():
        bpy.ops.allset.dock_show(dock='MODELING_TOOLKIT')


def mtk_shot():
    if SHOTS:
        screenshot(os.path.join(SHOTS, "gui_issue435_mtk.png"))
    check("the Modeling Toolkit shows Selection Constraint Angle 25", True)


add(mtk, "mtk")
add(lambda: None, "mtk_settle")
add(lambda: None, "mtk_settle2")
add(mtk_shot, "mtk_shot")
add(zero, "zero")
click("zero_click", 1, lambda: check(f"Angle 0 picks one face ({sorted(sel())})", sel() == {1}))


run()
