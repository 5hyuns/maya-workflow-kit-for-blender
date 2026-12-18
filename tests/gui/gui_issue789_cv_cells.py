"""#789 in a real UI: Channel Box, a cube's points selected, the CVs table open. Like Maya, a drag down the Y cells of
points 0-3 picks those cells (blue); typing 0 and Enter sets Y of those four points to 0 and leaves their X / Z and
the other points as they were. A click on one cell, then Shift+click on another picks the block between them
(rows x columns); Ctrl+click takes a picked cell out again."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, dock_area, dock_region, ev, find_button, run, screenshot, setup, step, tap, view3d, win  # noqa: E402,E501

C = {}
GUI_TIMEOUT = 240


def redraw():
    for a in win().screen.areas:
        a.tag_redraw()


def dock():
    return dock_area(), dock_region()


def pts():
    return import_module(MODULE + ".ui.cb_points")


def cube():
    return bpy.data.objects["Cube"]


def coords():
    import bmesh
    bm = bmesh.from_edit_mesh(cube().data)
    bm.verts.ensure_lookup_table()
    return [tuple(round(c, 4) for c in v.co) for v in bm.verts]


def cell(slot, axis):
    return lambda p, _c: p.endswith(f"allset_cb_points.p{slot}_{axis}")


@step
def s_setup():
    setup()
    ob = cube()
    for o in bpy.context.view_layer.objects:
        o.select_set(o == ob)
    bpy.context.view_layer.objects.active = ob
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.context.tool_settings.mesh_select_mode = (True, False, False)
        bpy.ops.mesh.select_all(action='SELECT')
    bpy.context.window_manager.allset_cb_points = True
    dock_area('CHANNEL_BOX')
    redraw()


@step
def s_wait():
    redraw()


@step
def s_before():
    C["before"] = coords()
    check(f"the CVs table lists the eight points ({pts()._state['points']})", pts()._state["points"] == list(range(8)))


step(find_button(dock, cell(0, "y"), C, "p0y", x_frac=0.58, step_px=3))
step(find_button(dock, cell(3, "y"), C, "p3y", x_frac=0.58, step_px=3))


@step
def s_found():
    found = {k: C.get(k) for k in ("p0y", "p3y")}
    check(f"the Y cells of points 0 and 3 found ({found})", all(found.values()))
    if not all(found.values()):
        raise RuntimeError("cells not found")
    x, y = C["p0y"]
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)


@step
def s_hover():
    x, y = C["p0y"]
    ev('MOUSEMOVE', 'NOTHING', x=x + 1, y=y)


@step
def s_press():
    x, y = C["p0y"]
    ev('LEFTMOUSE', 'PRESS', x=x + 1, y=y)


def _drag(key_from, key_to, tag, n=6):
    for i in range(1, n + 1):
        def move(i=i):
            x0, y0 = C[key_from]
            x1, y1 = C[key_to]
            ev('MOUSEMOVE', 'NOTHING', x=x0 + 1, y=round(y0 + (y1 - y0) * i / n))
        move.__name__ = f"s_drag_{tag}_{i}"
        step(move)


_drag("p0y", "p3y", "column")


@step
def s_release():
    x, y = C["p3y"]
    ev('LEFTMOUSE', 'RELEASE', x=x + 1, y=y)
    redraw()


@step
def s_picked():
    picked = sorted(pts().picked_cells())
    check(f"a drag down the Y cells of points 0-3 picks them ({picked})",
          picked == [(i, "y") for i in range(4)])


@step
def s_type():
    ev('A', 'PRESS', ctrl=True)
    ev('A', 'RELEASE', ctrl=True)
    ev('TEXTINPUT', 'PRESS', unicode="0")
    redraw()


@step
def s_enter():
    tap('RET')
    redraw()


@step
def s_applied():
    before, now = C["before"], coords()
    check(f"typing 0 sets Y of points 0-3 to 0 ({now[:4]})", all(now[i][1] == 0.0 for i in range(4)))
    check("... and leaves their X / Z as they were",
          all((now[i][0], now[i][2]) == (before[i][0], before[i][2]) for i in range(4)))
    check(f"... and the other points as they were ({now[4:]})", now[4:] == before[4:])
    C["after_type"] = now
    shots = os.environ.get("ALLSET_GUI_SHOTS", "")
    if shots:
        screenshot(os.path.join(shots, "gui_issue789_picked.png"))


# Maya: the picked cells are blue (a pressed toggle of the twin ``p<slot>_<axis>_on``)
step(find_button(dock, lambda p, _c: p.endswith("allset_cb_points.p1_y_on"), C, "p1y_blue", x_frac=0.58,
                 step_px=3))
step(find_button(dock, cell(1, "x"), C, "p1x", x_frac=0.33, step_px=3))
step(find_button(dock, cell(2, "x"), C, "p2x", x_frac=0.33, step_px=3))
step(find_button(dock, cell(2, "z"), C, "p2z", y_from="p2x", step_px=4))


@step
def s_blue():
    check(f"a picked cell is blue (point 1 Y: {C.get('p1y_blue')})", C.get("p1y_blue") is not None)
    found = {k: C.get(k) for k in ("p1x", "p2z")}
    check(f"the X cell of point 1 and the Z cell of point 2 found ({found})", all(found.values()))
    if not all(found.values()):
        raise RuntimeError("cells not found")
    x, y = C["p1x"]
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)


@step
def s_click_hover():
    x, y = C["p1x"]
    ev('MOUSEMOVE', 'NOTHING', x=x + 1, y=y)


@step
def s_click():
    x, y = C["p1x"]
    ev('LEFTMOUSE', 'PRESS', x=x + 1, y=y)
    ev('LEFTMOUSE', 'RELEASE', x=x + 1, y=y)


@step
def s_click_escape():
    check(f"a click picks only that cell ({pts().picked_cells()})", pts().picked_cells() == [(1, "x")])
    tap('ESC')       # the value editor the click opened closes without writing


@step
def s_shift_hover():
    x, y = C["p2z"]
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)


@step
def s_shift_hover2():
    x, y = C["p2z"]
    ev('MOUSEMOVE', 'NOTHING', x=x + 1, y=y)


@step
def s_shift_click():
    x, y = C["p2z"]
    ev('LEFTMOUSE', 'PRESS', x=x + 1, y=y, shift=True)
    ev('LEFTMOUSE', 'RELEASE', x=x + 1, y=y, shift=True)


@step
def s_block():
    picked = sorted(pts().picked_cells())
    check(f"Shift+click picks the block from the last clicked cell ({picked})",
          picked == sorted((i, a) for i in (1, 2) for a in "xyz"))


@step
def s_ctrl_click():
    x, y = C["p2z"]
    ev('LEFTMOUSE', 'PRESS', x=x + 1, y=y, ctrl=True)
    ev('LEFTMOUSE', 'RELEASE', x=x + 1, y=y, ctrl=True)


@step
def s_toggled():
    picked = pts().picked_cells()
    check(f"Ctrl+click takes a picked cell out ({sorted(picked)})",
          (2, "z") not in picked and len(picked) == 5)
    check("the clicks moved no point (Esc closed the value editor without writing)", coords() == C["after_type"])


run(interval=0.15)
