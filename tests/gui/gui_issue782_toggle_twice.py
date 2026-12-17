"""#782 in a real UI: Object/Component bound to A in the Hotkey Editor switches the mode on every single press over
the 3D View: on a new sphere, after picking component types, after selecting and after work in the UV Editor."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, run, setup, step, view3d, win  # noqa: E402

C = {"log": []}


def mod(name):
    return import_module(MODULE + "." + name)


def mid(area_type):
    if area_type == 'VIEW_3D':
        _a, r = view3d()
    else:
        r = next(r for r in C["uv_area"].regions if r.type == 'WINDOW')
    return r.x + r.width // 2, r.y + r.height // 2


def press(name, kind, where='VIEW_3D', **mods):
    def go():
        x, y = mid(where)
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
        ev(kind, 'PRESS', x=x, y=y, **mods)
        ev(kind, 'RELEASE', x=x, y=y, **mods)
    go.__name__ = f"s_{name}"
    step(go)


def toggle(label, want):
    press(label + "_a", 'A')

    def look():
        C["log"].append((label, bpy.context.mode))
        print("ISSUE782", label, bpy.context.mode, flush=True)
        check(f"{label}: one press of A gives {want} ({bpy.context.mode})", bpy.context.mode == want)
    look.__name__ = f"s_{label}_look"
    step(look)


@step
def s_setup():
    setup()
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob)
    he = mod("ui.hotkey_editor")
    row = next(r for r in he.rows() if r["command"] == "SelectToggleMode")
    ok = he.assign(bpy.context, row, {"type": "A"})[0]
    check(f"the Hotkey Editor gives Object/Component the key A ({ok})", ok)
    C["row"] = row
    big = max((a for a in win().screen.areas if a.type == 'PROPERTIES'), key=lambda a: a.height)
    big.type = 'IMAGE_EDITOR'
    big.ui_type = 'UV'
    C["uv_area"] = big


@step
def s_sphere():
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.allset.create(kind='SPHERE')
    check(f"a new sphere ({bpy.context.active_object and bpy.context.active_object.name})",
          bpy.context.active_object is not None)


toggle("new_sphere_in", 'EDIT_MESH')
toggle("new_sphere_out", 'OBJECT')
toggle("again_in", 'EDIT_MESH')
press("face_mode", 'F11')
press("click_face", 'LEFTMOUSE')
toggle("after_face_pick_out", 'OBJECT')
toggle("after_face_pick_in", 'EDIT_MESH')
press("vertex_mode", 'F9')
press("uv_select_all", 'A', where='UV', ctrl=True)
press("uv_click", 'LEFTMOUSE', where='UV')
toggle("after_uv_work_out", 'OBJECT')
toggle("after_uv_work_in", 'EDIT_MESH')
press("rmb_vertex", 'F9')
toggle("after_f9_out", 'OBJECT')


@step
def s_restore():
    print("ISSUE782 log", C["log"], flush=True)
    mod("ui.hotkey_editor").restore(bpy.context, C["row"])


run()
