"""#783: Mesh Display > Soften/Harden Edges ❒ shows Maya's Method (Angle / Texture Borders) above the Angle field; the
Angle field is greyed out with Texture Borders. Screenshots with ALLSET_GUI_SHOTS (or --shots)."""

import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import check, load_maya_layout, run, screenshot, setup, step, tap, view3d, win  # noqa: E402

SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")


def shot(name):
    if SHOTS:
        screenshot(os.path.join(SHOTS, name))


def v3d_ctx():
    area, region = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=region, space_data=area.spaces.active)


@step
def prepare():
    setup()
    load_maya_layout()


@step
def open_dialog():
    with v3d_ctx():
        bpy.ops.mesh.primitive_cube_add()
        res = bpy.ops.allset.soften_harden('INVOKE_DEFAULT', option_box=True, method='ANGLE')
    check("the option box opens (%s)" % res, res == {'RUNNING_MODAL'})


@step
def angle_shot():
    shot("issue783_options_angle.png")


@step
def close_angle():
    tap('ESC')


@step
def open_borders():
    with v3d_ctx():
        res = bpy.ops.allset.soften_harden('INVOKE_DEFAULT', option_box=True, method='TEXTURE_BORDERS')
    check("the option box opens with Texture Borders (%s)" % res, res == {'RUNNING_MODAL'})


@step
def borders_shot():
    shot("issue783_options_borders.png")


@step
def close_borders():
    tap('ESC')
    ob = bpy.context.view_layer.objects.active
    check("closing the option box with Esc changes nothing", ob is not None and not any(e.use_edge_sharp for e in ob.data.edges))


run()
