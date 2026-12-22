"""#880 in a real UI: an edge picked in edge mode draws no thick line once face mode (F11) is on.

Maya layout, a cube. F10, a top edge clicked, F11: face mode shows its own picks and no edge mark. The same with the
top face picked in face mode first (F11 brings it back beside the picked edge), and with the smooth preview (3) on.
Like Maya, the edge picked in edge mode gives Edit Mesh > Wedge no hinge when a face beside it is picked after F11.
Shots: ALLSET_GUI_SHOTS."""

import os
import sys
import tempfile
from importlib import import_module

import bmesh
import bpy
from bpy_extras import view3d_utils

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, run, setup, step, tap, view3d, win, load_maya_layout  # noqa: E402

GUI_TIMEOUT = 240
SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")
S = {}


def mod(name):
    return import_module(MODULE + name)


def ob():
    return bpy.data.objects[S["name"]]


def ctx():
    area, r = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=r)


def redraw_all():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            a.tag_redraw()


def wait():
    step(lambda: redraw_all())
    step(lambda: None)


def shot(name):
    path = os.path.join(S.setdefault("dir", SHOTS or tempfile.mkdtemp()), name + "_" +
                        ".".join(map(str, bpy.app.version[:2])) + ".png")
    with bpy.context.temp_override(window=win()):
        bpy.ops.screen.screenshot(filepath=path)
    return path


def whites(path, x, y, r=6):
    """Near-white pixels in the (2r)^2 block around window point (x, y) (the edge mark's colour, theme active)."""
    img = bpy.data.images.load(path, check_existing=False)
    try:
        w, _h = img.size
        px = img.pixels[:]
    finally:
        bpy.data.images.remove(img)
    n = 0
    for dx in range(-r, r):
        for dy in range(-r, r):
            i = ((y + dy) * w + x + dx) * 4
            if min(px[i:i + 3]) > 0.9:
                n += 1
    return n


def top_face(bm):
    return max(bm.faces, key=lambda f: f.calc_center_median().z)


def top_points():
    """World midpoints of the top face's edges (sorted by angle) and the top face's centre."""
    import math
    bm = bmesh.from_edit_mesh(ob().data)
    f = top_face(bm)
    c = f.calc_center_median()
    mids = [((e.verts[0].co + e.verts[1].co) / 2) for e in f.edges]
    mids.sort(key=lambda m: math.atan2(m.y - c.y, m.x - c.x))
    return [ob().matrix_world @ m for m in mids], ob().matrix_world @ c


def screen(world):
    _area, region = view3d()
    p = view3d_utils.location_3d_to_region_2d(region, region.data, world)
    return int(region.x + p.x), int(region.y + p.y)


def park():
    _area, region = view3d()
    ev('MOUSEMOVE', 'NOTHING', x=region.x + 40, y=region.y + 40)


def click(world, shift=False):
    x, y = screen(world)
    ev('MOUSEMOVE', 'NOTHING', x=x - 1, y=y)
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
    if shift:
        ev('LEFT_SHIFT', 'PRESS', shift=True)
    ev('LEFTMOUSE', 'PRESS', x=x, y=y, shift=shift)
    ev('LEFTMOUSE', 'RELEASE', x=x, y=y, shift=shift)
    if shift:
        ev('LEFT_SHIFT', 'RELEASE')
    park()


def key(k):
    def fn():
        park()
        tap(k)
    fn.__name__ = "key_" + k
    return fn


def pick_edge(i, shift=False):
    def fn():
        mids, _c = top_points()
        click(mids[i], shift=shift)
    return fn


def pick_face(shift=False):
    def fn():
        _mids, c = top_points()
        click(c, shift=shift)
    return fn


def state():
    bm = bmesh.from_edit_mesh(ob().data)
    act = bm.select_history.active
    hinge = mod(".operators.wedge_hinge").shown_hinge(ob(), bm)
    return {"mode": tuple(bpy.context.tool_settings.mesh_select_mode),
            "faces": sum(f.select for f in bm.faces), "edges": sum(e.select for e in bm.edges),
            "history": [type(e).__name__ for e in bm.select_history],
            "active": type(act).__name__, "hinge": None if hinge is None else sorted(v.index for v in hinge.verts)}


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_cube():
    with ctx():
        bpy.ops.allset.create(kind='CUBE')
        S["name"] = bpy.context.view_layer.objects.active.name
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.view3d.view_selected()
        bpy.ops.mesh.select_all(action='DESELECT')
        bpy.ops.object.mode_set(mode='OBJECT')
    view3d()[0].spaces.active.region_3d.view_distance *= 1.3


def reset():
    def s_reset():
        if ob().mode == 'EDIT':
            with ctx():
                bpy.ops.mesh.select_all(action='DESELECT')
                bpy.ops.object.mode_set(mode='OBJECT')
        for seq in (ob().data.polygons, ob().data.edges, ob().data.vertices):
            for el in seq:
                el.select = False
        mod(".operators.mode_selection").forget()
        mod(".operators.wedge_hinge").clear()
        park()
    step(s_reset)
    wait()


def face_case(name, picks, last=3):
    """``picks`` run in order (the last one ends in face mode); then the edge ``last`` is sampled for a mark."""
    for fn in picks:
        step(fn)
        wait()

    def s_check():
        mids, _c = top_points()
        path = shot("gui_issue880_" + name)
        x, y = screen(mids[last])
        n = whites(path, x, y)
        st = state()
        S[name] = (n, st, path)
        check(f"{name}: face mode draws no mark on the edge picked in edge mode ({n} white px, {st})",
              st["mode"] == (False, False, True) and st["hinge"] is None and n == 0)
    s_check.__name__ = "s_check_" + name
    step(s_check)


# 1. the issue's steps: F10, an edge clicked, F11
reset()
face_case("edge_then_f11", [key('F10'), pick_edge(3), key('F11')])

# 2. the top face picked in face mode first: F11 brings it back beside the edge picked in edge mode
reset()
face_case("face_edge_f11", [key('F11'), pick_face(), key('F10'), pick_edge(3), key('F11')])

# 3. the same with the smooth preview on (the edge mark was drawn on the cage, off the smoothed surface)
reset()
face_case("face_edge_f11_smooth", [key('F11'), pick_face(), key('F10'), pick_edge(3), key('F11'), key('THREE')])
step(key('ONE'))
wait()

# 4. an edge, F11, then a face beside it Shift+clicked: the edge was dropped, so Wedge has no hinge (Maya)


reset()
for _fn in (key('F10'), pick_edge(3), key('F11'), pick_face(shift=True)):
    step(_fn)
    wait()


@step
def s_wedge_hinge():
    bm = bmesh.from_edit_mesh(ob().data)
    faces = [f for f in bm.faces if f.select]
    e = mod(".operators.wedge_hinge").hinge_edge(ob(), bm, faces)
    mids, _c = top_points()
    path = shot("gui_issue880_wedge")
    x, y = screen(mids[3])
    st = state()
    check(f"edge, F11, face Shift+clicked: no hinge from the edge picked before ({e}, {whites(path, x, y)} white px, "
          f"{st})", e is None and len(faces) == 1)


run()
