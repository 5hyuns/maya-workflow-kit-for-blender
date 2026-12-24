"""#979 in the Maya Workflow Kit layout: joint2 of a chain made by the script command joint (it sits on its parent's
end), Pose mode, a click on its Translate Y in the Channel Box and a middle drag in the viewport: Translate Y changes
and joint2 moves with it (its subtree too), like Maya, where a child joint's Translate is a plain channel. Ctrl+Z once
puts joint2 back where it was, with its Translate Y."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import (MODULE, check, dock_area, dock_region, ev, find_button, load_maya_layout, run, setup,  # noqa: E402
                 step, tap, view3d, win)

C = {}
GUI_TIMEOUT = 240


def cb():
    return import_module(MODULE + ".ui.channel_box")


def cmds():
    return import_module(MODULE + ".command_line.cmds_shim")


def arm():
    return bpy.data.objects[C["arm"]]


def head(name="joint2"):
    a = arm()
    return (a.matrix_world @ a.pose.bones[name].head).copy()


def dock():
    return dock_area(), dock_region()


def redraw():
    for a in win().screen.areas:
        a.tag_redraw()


def view_point(fx=0.3, fy=0.3):
    _area, region = view3d()
    return region.x + int(region.width * fx), region.y + int(region.height * fy)


def wait(tag, n=3):
    for i in range(n):
        def w():
            redraw()
        w.__name__ = f"s_{tag}_wait{i}"
        step(w)


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_scene():
    bpy.ops.allset.keymap_activate()
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        cmds().select(clear=True)
        for p in [(0, 0, 0), (2, 0, 0), (4, 0, 0)]:
            cmds().joint(p=p)
        a = bpy.context.view_layer.objects.active
        C["arm"] = a.name
        bpy.ops.view3d.view_all()
        if a.mode != 'POSE':
            bpy.ops.object.mode_set(mode='POSE')
    pb = a.pose.bones["joint2"]
    for b in a.pose.bones:
        cb().set_bone_selected(b, b == pb)
    a.data.bones.active = pb.bone
    cb().set_selected_channels([])
    dock_area('CHANNEL_BOX')
    redraw()


wait("scene", 3)


@step
def s_tool():
    x, y = view_point(0.5, 0.5)
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
    tap('Q')


wait("tool", 2)
step(find_button(dock, lambda p, _c: p.endswith("allset_cb.ty_text"), C, "ty_field", x_frac=0.7, step_px=4))
step(find_button(dock, lambda p, _c: p.endswith("allset_cb.ty_sel"), C, "ty_name", y_from="ty_field", step_px=8))


@step
def s_found():
    check(f"Pose mode on joint2 ({arm().mode})", arm().mode == 'POSE')
    check(f"joint2 sits on its parent's end (connected: {arm().data.bones['joint2'].use_connect})",
          arm().data.bones["joint2"].use_connect)
    check(f"Translate Y name cell found ({C.get('ty_name')})", C.get("ty_name"))
    if not C.get("ty_name"):
        raise RuntimeError("name cell not found")


@step
def s_pick_hover():
    x, y = C["ty_name"]
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)


@step
def s_pick():
    x, y = C["ty_name"]
    ev('LEFTMOUSE', 'PRESS', x=x, y=y)
    ev('LEFTMOUSE', 'RELEASE', x=x, y=y)


wait("picked", 12)


@step
def s_picked():
    check(f"a click on Translate Y selects it ({cb().selected_channels()})", cb().selected_channels() == ["ty"])
    pb = arm().pose.bones["joint2"]
    C["ty0"] = cb().get_value(pb, "ty")
    C["h2"], C["h3"] = head(), head("joint3")
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.ed.undo_push(message="joint chain")      # the scene so far is one undo step (made by script here)
    x, y = view_point()
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)


@step
def s_press():
    x, y = view_point()
    ev('MIDDLEMOUSE', 'PRESS', x=x, y=y)


for _i in range(1, 7):
    def _move(i=_i):
        x, y = view_point()
        ev('MOUSEMOVE', 'NOTHING', x=x + 20 * i, y=y)
    _move.__name__ = f"s_move{_i}"
    step(_move)


@step
def s_release():
    print(f"DURING DRAG joint2 moved {(head() - C['h2']).length:.4f}", flush=True)
    ev('MIDDLEMOUSE', 'RELEASE')


wait("dragged", 4)


@step
def s_dragged():
    pb = arm().pose.bones["joint2"]
    ty = cb().get_value(pb, "ty")
    C["ty1"] = ty
    d2, d3 = head() - C["h2"], head("joint3") - C["h3"]
    check(f"the middle drag changes Translate Y ({C['ty0']:.4f} -> {ty:.4f})", abs(ty - C["ty0"]) > 1e-3)
    moved = d2.length
    check(f"joint2 moves with its Translate Y ({moved:.4f} for {abs(ty - C['ty0']):.4f})",
          abs(moved - abs(ty - C["ty0"])) < 1e-3 and moved > 1e-3)
    check(f"joint3 comes along ({tuple(round(v, 4) for v in d3)})", (d3 - d2).length < 1e-4)
    check("joint1 stays", head("joint1").length < 1e-4)
    x, y = view_point(0.5, 0.5)
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)


@step
def s_undo():
    x, y = view_point(0.5, 0.5)
    ev('Z', 'PRESS', x=x, y=y, ctrl=True)
    ev('Z', 'RELEASE', x=x, y=y, ctrl=True)


wait("undone", 4)


@step
def s_undone():
    pb = arm().pose.bones["joint2"]
    ty = cb().get_value(pb, "ty")
    back = (head() - C["h2"]).length
    check(f"Ctrl+Z once puts joint2 back ({back:.5f}) with its Translate Y ({ty:.4f}, was {C['ty0']:.4f})",
          back < 1e-4 and abs(ty - C["ty0"]) < 1e-4)
    check(f"... and joint3 ({(head('joint3') - C['h3']).length:.5f})", (head("joint3") - C["h3"]).length < 1e-4)
    check(f"... and its parent's end again ({arm().data.bones['joint2'].use_connect})",
          arm().data.bones["joint2"].use_connect)


run()
