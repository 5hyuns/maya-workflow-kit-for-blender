"""In a real UI, Ctrl+RMB held on a mesh (Convert Selection): a rest exactly on the diagonal opens the submenu down left,
up right and up left with its centre under the pointer, and nothing down right, like Maya; a little to the right of
that diagonal Edge Loop Utilities opens. A stroke down left and on down right that never stops opens no submenu and
runs the list row it ends on."""

import os
import sys
from importlib import import_module

import bmesh
import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, px, run, setup, step, tap  # noqa: E402

C = {}
# (what, x, y up, the submenu that opens)
RESTS = [("down left", -80, -80, "Edge Ring Utilities"), ("down left, far", -120, -120, "Edge Ring Utilities"),
         ("up right", 80, 80, "Grow Selection"), ("up left", -80, 80, "Shrink Selection"),
         ("down right", 80, -80, None), ("down right, far", 120, -120, None),
         ("right of down right", 88, -72, "Edge Loop Utilities")]


def draw():
    return import_module(MODULE + ".marking.draw")


def session():
    return draw().ACTIVE.get("session")


def selected_verts():
    bm = bmesh.from_edit_mesh(bpy.context.edit_object.data)
    return sum(1 for v in bm.verts if v.select)


@step
def s_setup():
    C["x"], C["y"] = setup()
    cube = bpy.data.objects["Cube"]
    for o in bpy.context.view_layer.objects:
        o.select_set(o == cube)
    bpy.context.view_layer.objects.active = cube
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.context.tool_settings.mesh_select_mode = (True, False, False)
    bm = bmesh.from_edit_mesh(cube.data)
    for v in bm.verts:
        v.select = False
    bm.verts.ensure_lookup_table()
    bm.verts[0].select = True
    bm.select_flush(True)
    bmesh.update_edit_mesh(cube.data)
    ev('MOUSEMOVE', 'NOTHING', x=C["x"], y=C["y"])


def rest_steps(what, dx, dy, want):
    dx, dy = round(px(dx)), round(px(dy))

    def press():
        ev('MOUSEMOVE', 'NOTHING', x=C["x"], y=C["y"])
        ev('RIGHTMOUSE', 'PRESS', x=C["x"], y=C["y"], ctrl=True)

    def go():
        for k in range(1, 7):
            ev('MOUSEMOVE', 'NOTHING', x=C["x"] + round(dx * k / 6), y=C["y"] + round(dy * k / 6), ctrl=True)

    def rested():
        s = session()
        got = s.via[-1].label if s is not None and len(s.stack) > 1 else None
        check(f"a rest {what} ({dx}, {dy}): {got}", s is not None and got == want)
        if got is not None:
            at = (s.center[0] - s.press[0], s.center[1] - s.press[1])
            check(f"its centre is under the pointer {at}", at == (dx, dy))
        tap('ESC')
        tap('ESC')
        ev('RIGHTMOUSE', 'RELEASE', ctrl=True)

    def closed():
        check("the menu is closed, the selection is as before", not draw().ACTIVE and selected_verts() == 1)
    return press, go, rested, closed


for row in RESTS:
    for fn in rest_steps(*row):
        step(fn)


@step
def s_press():
    ev('MOUSEMOVE', 'NOTHING', x=C["x"], y=C["y"])
    ev('RIGHTMOUSE', 'PRESS', x=C["x"], y=C["y"], ctrl=True)


@step
def s_stroke():
    s = session()
    check("the menu is open", s is not None)
    if s is None:
        return
    row = next(it for it in s.stack[0][0].items if it.label == "To Shell")
    depth = -(row.rect[1] + row.rect[3]) / 2       # how far below the press the row lies
    n = 12
    for k in range(1, n + 1):       # down left, then down right to the row straight below the press
        down = depth * k / n
        side = min(down, depth - down)
        C["end"] = (C["x"] - round(side), C["y"] - round(down))
        ev('MOUSEMOVE', 'NOTHING', x=C["end"][0], y=C["end"][1], ctrl=True)
    ev('RIGHTMOUSE', 'RELEASE', x=C["end"][0], y=C["end"][1], ctrl=True)


@step
def s_ran():
    n = selected_verts()
    check(f"the stroke ran To Shell where it ended ({n} vertices)", n == 8 and not draw().ACTIVE)


run()
