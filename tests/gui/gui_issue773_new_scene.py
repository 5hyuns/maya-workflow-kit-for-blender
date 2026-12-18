# SPDX-License-Identifier: GPL-3.0-or-later
"""#773: File > New Scene keeps the workspace shown (one of the kit's or a saved one) with the menu set chosen, like
Maya; in a metre new scene a new cube is in front of the persp camera, in a centimetre one after it too."""

import os
import sys
from importlib import import_module

import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, load_maya_layout, run, screenshot, setup, step, win  # noqa: E402

GUI_TIMEOUT = 240
C = {}
SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")


def m(name):
    return import_module(MODULE + "." + name)


def view():
    area, region = m("ui.status_line").main_view3d(win().screen)
    return area, region


def idle():
    step(lambda: None)
    step(lambda: None)


def new(**options):
    ow = m("operators.option_windows")
    m("first_start").new_maya_scene({**ow.new_scene_values()[0], **options} if options else None)


setup()


@step
def s_layout():
    load_maya_layout()


idle()


@step
def s_animation():
    m("ui.workspaces").activate(bpy.context, win(), "Animation")


idle()


@step
def s_new():
    check("the Animation workspace is shown", m("switch").template_of(win().workspace) == "Animation")
    m("preferences").get().menu_set = "modelingMenuSet"
    C["areas"] = sorted(a.type for a in win().screen.areas)
    new()


idle()


@step
def s_kept():
    ws = win().workspace
    check(f"New Scene keeps it ({ws.name})", m("switch").template_of(ws) == "Animation" and ws.name == "Animation")
    check("with its editors", sorted(a.type for a in win().screen.areas) == C["areas"])
    check("the menu set stays", m("preferences").get().menu_set == "modelingMenuSet")
    check("a new scene", not bpy.data.filepath and "persp" in bpy.data.objects)
    m("ui.user_workspaces").save(bpy.context, ws, "Mine773")
    new()


idle()


@step
def s_saved():
    users = m("ui.user_workspaces")
    ws = win().workspace
    check(f"a saved workspace stays too ({ws.name})", users.user_name(ws) == "Mine773")
    users.delete(bpy.context, win(), ws)


idle()


@step
def s_classic():
    ws = m("switch").template_of(win().workspace)
    check(f"Maya Classic after Delete Current Workspace ({ws})", ws == m("switch").TEMPLATE_WORKSPACE)
    new(linear="meter")


idle()


def cube(label):
    @step
    def make():
        area, region = view()
        with bpy.context.temp_override(window=win(), area=area, region=region):
            bpy.ops.allset.create(kind='CUBE')

    @step
    def look():
        area, region = view()
        rv = region.data
        ob = bpy.context.view_layer.objects.active
        size = max(ob.dimensions)
        eye = rv.view_matrix.inverted().translation
        away = (eye - ob.matrix_world.translation).length
        pts = [location_3d_to_region_2d(region, rv, ob.matrix_world @ v.co) for v in ob.data.vertices]
        inside = all(p is not None and 0 < p.x < region.width and 0 < p.y < region.height for p in pts)
        check(f"{label}: the new cube ({size:g}) is in front of the camera ({away:g} away) and in the view",
              away > 10 * size and inside)
        if SHOTS:
            screenshot(os.path.join(SHOTS, f"issue773_{label}.png"))


cube("metre")


@step
def s_unit():
    check("a metre scene", bpy.context.scene.unit_settings.length_unit == 'METERS')
    new()


idle()
cube("centimetre")

run()
