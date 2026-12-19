"""#795, #796 in a UV Editor: the Status Line's grid button snaps UVs moved with the manipulator and the middle drag to
the kit's grid (the 0.1 lines and the halves between them), inside 0-1 and outside; off again it doesn't; Blender's own
grid inside 0-1 lies on the same lines while the kit's grid shows and is its own again when that goes off."""

import os
import sys
from importlib import import_module

import bmesh
import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, load_maya_layout, run, screenshot, setup, step, view3d  # noqa: E402

GUI_TIMEOUT = 300
SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")
C = {}


def mod(name):
    return import_module(f"{MODULE}.{name}")


def uv_window():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            if a.type == 'IMAGE_EDITOR' and a.ui_type == 'UV':
                return w, a, next(r for r in a.regions if r.type == 'WINDOW')
    return None, None, None


def in_uv(fn):
    w, a, r = uv_window()
    with bpy.context.temp_override(window=w, area=a, region=r):
        return fn()


def centre():
    um = mod("ui.uv_manipulator")
    b = in_uv(lambda: um.selected_uv_bounds(bpy.context))
    _w, _a, r = uv_window()
    x, y = in_uv(lambda: um.center_px(bpy.context, b))
    return r.x + x, r.y + y


def uv_bounds():
    bm = bmesh.from_edit_mesh(bpy.context.edit_object.data)
    lay = bm.loops.layers.uv.active
    us = [lp[lay].uv.x for f in bm.faces for lp in f.loops]
    vs = [lp[lay].uv.y for f in bm.faces for lp in f.loops]
    return (min(us) + max(us)) / 2, (min(vs) + max(vs)) / 2


def place(u, v):
    """The whole shell, 0.2 wide, its middle at (u, v)."""
    me = bpy.context.edit_object.data
    bm = bmesh.from_edit_mesh(me)
    lay = bm.loops.layers.uv.active
    for f in bm.faces:
        for lp in f.loops:
            lp[lay].uv = (u + lp.vert.co.x * 0.1, v + lp.vert.co.y * 0.1)
    bmesh.update_edit_mesh(me)


def drag(button, du, dv):
    """Drag by (du, dv) in UV, from the manipulator's centre."""
    _w, _a, r = uv_window()
    x, y = centre()
    ax, ay = r.view2d.view_to_region(0, 0, clip=False)
    bx, by = r.view2d.view_to_region(du, dv, clip=False)
    ev('MOUSEMOVE', 'NOTHING', x=int(x), y=int(y))
    ev(button, 'PRESS', x=int(x), y=int(y))
    for i in range(1, 9):
        ev('MOUSEMOVE', 'NOTHING', x=int(x + (bx - ax) * i / 8), y=int(y + (by - ay) * i / 8))
    ev(button, 'RELEASE', x=int(x + bx - ax), y=int(y + by - ay))


def on_grid(p):
    return all(abs(c / 0.05 - round(c / 0.05)) < 1e-3 for c in p)


def snap_button():
    bpy.ops.allset.snap_toggle(snap='GRID')


def wait(n=2):
    for i in range(n):
        def s_wait():
            for w in bpy.context.window_manager.windows:
                for a in w.screen.areas:
                    a.tag_redraw()
        s_wait.__name__ = f"s_wait_{i}"
        step(s_wait)


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_scene():
    area, r = view3d()
    with bpy.context.temp_override(window=bpy.context.window_manager.windows[0], area=area, region=r):
        bpy.ops.mesh.primitive_plane_add(size=2.0)
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
    mod("switch").append_workspace(bpy.context.window_manager.windows[0], "UV Editing")


wait(3)


@step
def s_frame():
    w, a, r = uv_window()
    check("a UV Editor", w is not None)
    ts = bpy.context.scene.tool_settings
    ts.use_uv_select_sync = True
    ts.use_snap = ts.use_snap_uv = False
    ts.snap_elements = {'INCREMENT'}
    a.spaces.active.pivot_point = 'BOUNDING_BOX_CENTER'
    place(0.5, 0.5)
    in_uv(lambda: bpy.ops.image.view_all(fit_view=True))
    for _ in range(2):          # room beside 0-1
        in_uv(lambda: bpy.ops.image.view_zoom_out(location=(0.5, 0.5)))
    in_uv(lambda: bpy.ops.wm.tool_set_by_id(name="builtin.move", space_type='IMAGE_EDITOR'))


wait(3)


@step
def s_lines():
    _w, a, _r = uv_window()
    ed = a.spaces.active.uv_editor
    check(f"the kit's UV grid shows ({mod('ui.uv_grid').enabled(a.spaces.active)})",
          mod("ui.uv_grid").enabled(a.spaces.active))
    check(f"#796: Blender's grid lies on the kit's lines ({ed.grid_shape_source}, "
          f"{tuple(ed.custom_grid_subdivisions)})",
          ed.grid_shape_source == 'FIXED' and tuple(ed.custom_grid_subdivisions) == (10, 10))
    if SHOTS:
        screenshot(os.path.join(SHOTS, "issue796_grid.png"))


def case(label, button, start, delta, snapped):
    @step
    def s_place():
        place(*start)
    s_place.__name__ = f"s_place_{label}"
    wait(2)

    @step
    def s_drag():
        C["before"] = uv_bounds()
        drag(button, *delta)
    s_drag.__name__ = f"s_drag_{label}"
    wait(2)

    @step
    def s_look():
        p = uv_bounds()
        moved = max(abs(p[i] - C["before"][i]) for i in (0, 1)) > 0.05
        near = all(abs(p[i] - C["before"][i] - delta[i]) < 0.04 for i in (0, 1))
        check(f"#795 {label}: {C['before'][0]:.4f}, {C['before'][1]:.4f} -> {p[0]:.4f}, {p[1]:.4f}, "
              f"{'on' if snapped else 'not on'} the grid", moved and near and on_grid(p) == snapped)
    s_look.__name__ = f"s_look_{label}"


case("button off, centre", 'LEFTMOUSE', (0.4167, 0.4167), (0.207, 0.262), False)


@step
def s_on():
    snap_button()
    check("the grid button is on for the UV Editor too", bpy.context.scene.tool_settings.use_snap_uv)


case("button on, centre, inside 0-1", 'LEFTMOUSE', (0.4167, 0.4167), (0.207, 0.262), True)
case("button on, middle drag, inside 0-1", 'MIDDLEMOUSE', (0.4167, 0.4167), (0.207, 0.262), True)
case("button on, centre, outside 0-1", 'LEFTMOUSE', (1.1167, 0.4167), (0.157, 0.262), True)


@step
def s_off():
    snap_button()
    check("the grid button is off for the UV Editor too", not bpy.context.scene.tool_settings.use_snap_uv)


case("button off again", 'LEFTMOUSE', (0.4167, 0.4167), (0.207, 0.262), False)


@step
def s_grid_off():
    _w, a, _r = uv_window()
    a.spaces.active.overlay.show_grid_background = False


wait(3)


@step
def s_given_back():
    _w, a, _r = uv_window()
    ed = a.spaces.active.uv_editor
    check(f"grid off: Blender's own grid again ({ed.grid_shape_source})", ed.grid_shape_source == 'DYNAMIC')


run()
