"""Joint Tool > Symmetry (#792) with real clicks: every click places a pair, a drag moves both joints, z / Shift+Z take
the pair back and place it again, Enter finishes with the first joint selected; a click on a joint branches both ways."""

import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, run, screenshot, setup, step, tap, win  # noqa: E402
from importlib import import_module  # noqa: E402
from mathutils import Vector  # noqa: E402

C = {}
SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")


def shot(name):
    if SHOTS:
        screenshot(os.path.join(SHOTS, f"gui_joint_tool_symmetry_{name}.png"))


def main_view():
    toolbox = import_module(MODULE + ".ui.toolbox")
    areas = [a for a in win().screen.areas if a.type == 'VIEW_3D' and not toolbox.is_toolbox(a.spaces.active)]
    area = max(areas, key=lambda a: a.width * a.height)
    return area, next(r for r in area.regions if r.type == 'WINDOW')


def at(f, g):
    _a, r = main_view()
    return r.x + int(r.width * f), r.y + int(r.height * g)


def skeleton():
    return next((o for o in bpy.data.objects if o.type == 'ARMATURE'), None)


def heads():
    ob = skeleton()
    if ob is None:
        return {}
    if ob.mode == 'EDIT':
        return {b.name: ob.matrix_world @ b.head for b in ob.data.edit_bones}
    return {b.name: ob.matrix_world @ b.head_local for b in ob.data.bones}


def pairs_mirror(h, names, cx=0.0):
    return all((Vector((2 * cx - h[a].x, h[a].y, h[a].z)) - h[b]).length < 1e-3 for a, b in names)


def start():
    area, region = main_view()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.allset.joint_tool('INVOKE_DEFAULT', symmetry='X')


def press(f, g):
    x, y = at(f, g)
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
    ev('LEFTMOUSE', 'PRESS', x=x, y=y)


def release(f, g):
    x, y = at(f, g)
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
    ev('LEFTMOUSE', 'RELEASE', x=x, y=y)


setup()


@step
def s_front():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    area, region = main_view()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.view3d.view_axis(type='FRONT')
    rv3d = region.data
    rv3d.view_location = (0.0, 0.0, 0.0)


@step
def s_start():
    start()
    press(0.60, 0.70)
    release(0.60, 0.70)


@step
def s_second():
    check(f"one click places two joints ({sorted(heads())})", sorted(heads()) == ["joint1", "joint2"])
    press(0.65, 0.50)


@step
def s_drag():
    C["before"] = heads()
    release(0.75, 0.45)


@step
def s_dragged():
    h = heads()
    check(f"two pairs ({sorted(h)})", len(h) == 4)
    check("the drag moved the second pair", (h["joint3"] - C["before"]["joint3"]).length > 1e-3)
    check("both sides mirror each other", pairs_mirror(h, (("joint1", "joint2"), ("joint3", "joint4"))))
    shot("01_pairs")
    tap('Z')


@step
def s_undone():
    check(f"z takes back the pair ({sorted(heads())})", sorted(heads()) == ["joint1", "joint2"])
    ev('LEFT_SHIFT', 'PRESS', shift=True)
    ev('Z', 'PRESS', shift=True)
    ev('Z', 'RELEASE', shift=True)
    ev('LEFT_SHIFT', 'RELEASE')


@step
def s_redone():
    h = heads()
    check(f"Shift+Z places the pair again ({sorted(h)})", len(h) == 4)
    check("the pair mirrors", pairs_mirror(h, (("joint1", "joint2"), ("joint3", "joint4"))))
    tap('RET')


@step
def s_finished():
    ob = skeleton()
    cb = import_module(MODULE + ".operators.joints")
    check("finished in Pose mode", ob is not None and ob.mode == 'POSE')
    check(f"the first joint is selected ({cb.selected_joint_names(ob)})", cb.selected_joint_names(ob) == ["joint1"])
    shot("02_finished")
    C["j1"] = heads()["joint1"]
    start()
    from bpy_extras import view3d_utils
    _a, r = main_view()
    p = view3d_utils.location_3d_to_region_2d(r, r.data, C["j1"])
    x, y = r.x + int(round(p.x)), r.y + int(round(p.y))
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
    ev('LEFTMOUSE', 'PRESS', x=x, y=y)
    ev('LEFTMOUSE', 'RELEASE', x=x, y=y)


@step
def s_branch():
    check("a click on a joint places nothing", len(heads()) == 4)
    press(0.68, 0.85)
    release(0.68, 0.85)


@step
def s_branched():
    h = heads()
    check(f"the branch is a pair ({sorted(h)})", len(h) == 6)
    if len(h) == 6:
        ebs = skeleton().data.edit_bones
        check("both under the joint it branches from", all(ebs[n].parent and ebs[n].parent.name == "joint1"
                                                           for n in ("joint5", "joint6")))
        check("mirrored through that joint", pairs_mirror(h, (("joint5", "joint6"),), C["j1"].x))
    shot("03_branch")
    tap('RET')


@step
def s_end():
    cb = import_module(MODULE + ".operators.joints")
    check("the branch joint is selected", cb.selected_joint_names(skeleton()) == ["joint1"])


run()
