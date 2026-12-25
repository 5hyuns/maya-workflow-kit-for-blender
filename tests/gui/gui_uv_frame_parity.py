"""UV Editor Frame All (A) / Frame Selection (F) in edit mode, like Maya: the framed UVs fill 1 / 1.3 of the view
(the box with 15 % of its size as a margin on each side, centred), F frames the selected UVs, F with nothing selected
frames all of them like A, and a single selected UV is framed as 0.1 of UV space."""

import os
import sys
from importlib import import_module

import bmesh
import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import check, run, setup, step, view3d, win  # noqa: E402

C = {}


def mod(name):
    return import_module(sys.modules["sim"].MODULE + name)


def uv_window():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            if a.ui_type == 'UV':
                return w, a, next(r for r in a.regions if r.type == 'WINDOW')
    return None, None, None


def uv_ev(type, value, x, y, **kw):
    down = sys.modules["sim"]._down
    if value == 'PRESS':
        down.add(type)
    elif value == 'RELEASE':
        down.discard(type)
    w, _a, _r = uv_window()
    w.event_simulate(type=type, value=value, x=x, y=y, **kw)


def centre():
    _w, _a, r = uv_window()
    return r.x + r.width // 2, r.y + r.height // 2


def view_centre():
    _w, _a, r = uv_window()
    u, v = r.view2d.region_to_view(r.width / 2, r.height / 2)
    return round(u, 3), round(v, 3)


def press(key):
    x, y = centre()
    uv_ev('MOUSEMOVE', 'NOTHING', x, y)
    uv_ev(key, 'PRESS', x, y)
    uv_ev(key, 'RELEASE', x, y)


def park_view():
    """Look far away first (the view centre away from both the image and the UVs)."""
    w, a, r = uv_window()
    with bpy.context.temp_override(window=w, area=a, region=r):
        bpy.ops.image.view_pan(offset=(-3000.0, -3000.0))



@step
def s_setup():
    setup()
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        for ob in list(bpy.data.objects):
            ob.select_set(False)
        bpy.ops.mesh.primitive_grid_add(x_subdivisions=4, y_subdivisions=4, size=2.0)
        ob = bpy.context.active_object
        C["grid"] = ob.name
        for d in ob.data.uv_layers.active.data:          # U 2-3, V 1-2: away from the image
            d.uv = (d.uv.x + 2.0, d.uv.y + 1.0)
        mod(".marking.modal").run_action(bpy.context, mod(".ui.menu_map").MAP["UV/UV Editor"])


@step
def s_wait_uv_window():
    import sim
    C.setdefault("wait_uv", 0)
    if uv_window()[1] is None and C["wait_uv"] < 15:
        C["wait_uv"] += 1
        sim._steps.insert(0, s_wait_uv_window)


@step
def s_edit():
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.object.mode_set(mode='EDIT')
    bpy.context.scene.tool_settings.use_uv_select_sync = True


def framed(box):
    """(share of the view the box fills along its limiting side, box centre - view centre in UV)."""
    _w, _a, r = uv_window()
    x0, y0 = r.view2d.view_to_region(box[0], box[1], clip=False)
    x1, y1 = r.view2d.view_to_region(box[2], box[3], clip=False)
    share = max((x1 - x0) / r.width, (y1 - y0) / r.height)
    u, v = r.view2d.region_to_view(r.width / 2, r.height / 2)
    return share, (u - (box[0] + box[2]) / 2, v - (box[1] + box[3]) / 2)


def pick(what):
    ob = bpy.data.objects[C["grid"]]
    b = bmesh.from_edit_mesh(ob.data)
    for el in (*b.verts, *b.edges, *b.faces):
        el.select = False
    b.verts.ensure_lookup_table()
    b.faces.ensure_lookup_table()
    uv = b.loops.layers.uv.active
    if what == "face":
        f = b.faces[0]
        f.select_set(True)
        us = [l[uv].uv for l in f.loops]
        box = (min(p.x for p in us), min(p.y for p in us), max(p.x for p in us), max(p.y for p in us))
    elif what == "uv":
        v = b.verts[12]                  # an inner vertex: one UV
        v.select_set(True)
        p = v.link_loops[0][uv].uv
        box = (p.x - 0.05, p.y - 0.05, p.x + 0.05, p.y + 0.05)
    else:
        box = (2.0, 1.0, 3.0, 2.0)
    bmesh.update_edit_mesh(ob.data)
    return box


def frame_case(tag, key, what, expect):
    @step
    def s_prepare():
        C[tag] = pick(what)
        park_view()

    @step
    def s_settle():
        uv_window()[1].tag_redraw()

    @step
    def s_press():
        press(key)

    @step
    def s_check():
        share, (du, dv) = framed(C[tag])
        check(f"{tag}: {key} frames {C[tag]} at {share:.3f} of the view (want {expect:.3f}), centred ({du:.4f}, {dv:.4f})",
              abs(share - expect) < 0.01 and abs(du) < 0.002 and abs(dv) < 0.002)


frame_case("a_all", 'A', "none", 1 / 1.3)
frame_case("f_face", 'F', "face", 1 / 1.3)
frame_case("f_one_uv", 'F', "uv", 1 / 1.3)          # 0.1 of UV space around the UV fills 1 / 1.3
frame_case("f_nothing", 'F', "none", 1 / 1.3)       # nothing selected: all UVs, like A


run()
