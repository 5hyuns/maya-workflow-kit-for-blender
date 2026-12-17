"""#786 in a real UI: Select / Lasso / Paint Select are one tool for the 3D View and the UV Editor, like Maya's Tool
Box: picking one in either editor picks it in the other; Move stays the 3D View's own."""

import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import check, run, setup, step, uv_edit_mode, view3d, win  # noqa: E402

C = {}


def pick(area, name):
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.wm.tool_set_by_id(name=name)


def tools():
    t = win().workspace.tools
    return t.from_space_view3d_mode('EDIT_MESH').idname, t.from_space_image_mode('UV').idname


@step
def s_setup():
    setup()
    uv_edit_mode()


@step
def s_uv_editor():
    area = min((a for a in win().screen.areas if a.type != 'VIEW_3D'), key=lambda a: -a.width * a.height)
    area.ui_type = 'UV'
    C["uv"] = area


@step
def s_lasso_in_3d():
    pick(view3d()[0], "builtin.select_lasso")


@step
def s_circle_in_uv():
    check(f"Lasso picked in the 3D View is the UV Editor's tool too {tools()}",
          tools() == ("builtin.select_lasso", "builtin.select_lasso"))
    pick(C["uv"], "builtin.select_circle")


@step
def s_box_in_3d():
    check(f"Paint Select picked in the UV Editor is the 3D View's tool too {tools()}",
          tools() == ("builtin.select_circle", "builtin.select_circle"))
    pick(view3d()[0], "builtin.select_box")


@step
def s_move_in_3d():
    check(f"Select picked in the 3D View is the UV Editor's tool too {tools()}",
          tools() == ("builtin.select_box", "builtin.select_box"))
    pick(view3d()[0], "builtin.move")


@step
def s_check_move():
    check(f"Move picked in the 3D View leaves the UV Editor's tool {tools()}",
          tools() == ("builtin.move", "builtin.select_box"))


run()
