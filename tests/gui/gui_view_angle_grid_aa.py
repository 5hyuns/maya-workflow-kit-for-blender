# SPDX-License-Identifier: GPL-3.0-or-later
"""Angle of View (#722): the view camera's popover and the camera's Attribute Editor tab have it, tied to the focal
length. Multisample Anti-aliasing (#726) smooths the grid's lines in that view, and off brings them back."""

import math
import os
import sys
from importlib import import_module

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, load_maya_layout, run, setup, step, win, window_pixels  # noqa: E402

C = {}


def view():
    tb = import_module(MODULE + ".ui.toolbox")
    area = max((a for a in win().screen.areas if a.type == 'VIEW_3D' and not tb.is_toolbox(a.spaces.active)),
               key=lambda a: a.width * a.height)
    return area, next(r for r in area.regions if r.type == 'WINDOW')


def override():
    area, region = view()
    return bpy.context.temp_override(window=win(), area=area, region=region)


def shades():
    """How many grey levels the middle of the view has (smooth lines have many in-between ones)."""
    _a, r = view()
    a = window_pixels()
    part = a[r.y + r.height // 4:r.y + r.height * 3 // 4, r.x + r.width // 4:r.x + r.width * 3 // 4]
    return part.copy()


setup()


@step
def s_layout():
    load_maya_layout()


@step
def s_angle():
    wm = bpy.context.window_manager
    with override():
        space = bpy.context.space_data
        wm.allset_persp_focal = 35.0
        angle = math.degrees(wm.allset_persp_angle)
        check(f"35 mm = 54.43 degrees ({angle:.3f})", abs(angle - 54.43) < .01)
        wm.allset_persp_angle = math.radians(90.0)
        check(f"90 degrees = 18 mm ({wm.allset_persp_focal:.3f})", abs(wm.allset_persp_focal - 18.0) < .01)
        lens = space.lens
        wm.allset_persp_focal = 35.0
        check("the view's lens follows the angle", lens < space.lens)
    layout = import_module(MODULE + ".ui.ae_layout")
    rows = next(sec for sec in layout.CAMERA if sec.name == "Camera Attributes").rows
    check("the camera's Attribute Editor starts with Angle of View", rows[0][1:4] == ("data", "angle_x", "Angle of View"))
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)


@step
def s_grid():
    with override():
        bpy.context.area.tag_redraw()


@step
def s_hard():
    C["hard"] = shades()
    with override():
        import_module(MODULE + ".ui.selection_wire_show").toggle_antialiasing(bpy.context)
        bpy.context.area.tag_redraw()


@step
def s_smooth():
    C["smooth"] = shades()
    n = [len(np.unique(C[k].round())) for k in ("hard", "smooth")]
    check(f"Multisample Anti-aliasing smooths the grid lines (grey levels {n[0]} -> {n[1]})", n[1] > n[0] * 1.5)
    with override():
        import_module(MODULE + ".ui.selection_wire_show").toggle_antialiasing(bpy.context)
        bpy.context.area.tag_redraw()


@step
def s_back():
    diff = float(np.abs(shades() - C["hard"]).max())
    check(f"off draws the grid as before (largest change {diff:.1f})", diff < 2.0)


run()
