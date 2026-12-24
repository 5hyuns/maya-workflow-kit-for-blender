"""A hidden joint that is selected stays the Channel Box node (like Maya), and a new pick in the view replaces it:
with joint1 hidden by its Visibility while picked, a click on empty space picks nothing, a marquee over another
joint picks that joint alone and a marquee over empty space picks nothing (the hidden joint leaves the selection
list each time)."""

import os
import sys
from importlib import import_module

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, load_maya_layout, run, setup, step, view3d, win  # noqa: E402

C = {}


def mod(name):
    return import_module(MODULE + name)


def to_window(world):
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    area, region = view3d()
    p = location_3d_to_region_2d(region, area.spaces.active.region_3d, world)
    return Vector((p.x + region.x, p.y + region.y))


def redraw():
    for a in win().screen.areas:
        a.tag_redraw()


def arm():
    return bpy.data.objects[C["arm"]]


def point(name):
    """Window position of joint ``name``'s head."""
    a = arm()
    return to_window(a.matrix_world @ a.data.bones[name].head_local)


def picked():
    a = arm()
    return [pb.name for pb in a.pose.bones if pb.select] if a.mode == 'POSE' else []


def lead_name():
    ld = mod(".ui.channel_box").lead()
    return getattr(ld, "name", None)


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_scene():
    bpy.ops.allset.keymap_activate()
    joints = mod(".operators.joints")
    k = mod(".operators.units").maya_unit()
    a = joints.new_skeleton(bpy.context)
    j1 = joints.add_joint(a, Vector((-8.0, 0.0, 4.0)) * k, None, length=1.0 * k)
    j2 = joints.add_joint(a, Vector((-8.0, 0.0, 10.0)) * k, j1, length=1.0 * k)
    j3 = joints.add_joint(a, Vector((8.0, 0.0, 4.0)) * k, None, length=1.0 * k)     # a second chain
    joints.finish(bpy.context, a, [j1, j2, j3])
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for n in (j1, j2, j3):
        a.data.bones[n][joints.RADIUS] = 4.0
    C["arm"], C["names"] = a.name, (j1, j2, j3)
    area, _region = view3d()
    rv3d = area.spaces.active.region_3d
    rv3d.view_perspective = 'PERSP'
    rv3d.view_location = (0.0, 0.0, 6.0 * k)
    rv3d.view_distance = 50.0 * k
    redraw()


def hide_joint1(tag):
    def run_():
        cmds = mod(".command_line.cmds_shim")
        cmds.select(C["names"][0])
        cmds.setAttr(C["names"][0] + ".v", 0)
        redraw()

    def look():
        j1 = C["names"][0]
        check(f"{tag}: the hidden joint1 is the Channel Box node ({lead_name()}, {picked()})",
              lead_name() == j1 and picked() == [j1])
    for i, fn in enumerate((run_, look)):
        f = (lambda fn: lambda: fn())(fn)
        f.__name__ = f"s_{tag}_hide_{i}"
        step(f)


def click(tag, where):
    def move():
        p = where()
        ev('MOUSEMOVE', 'NOTHING', x=int(p.x), y=int(p.y))

    def press_release():
        p = where()
        ev('LEFTMOUSE', 'PRESS', x=int(p.x), y=int(p.y))
        ev('LEFTMOUSE', 'RELEASE', x=int(p.x), y=int(p.y))
    for i, fn in enumerate((move, press_release, lambda: None, lambda: None)):
        f = (lambda fn: lambda: fn())(fn)
        f.__name__ = f"s_{tag}_click_{i}"
        step(f)


def box(tag, center, half):
    def press():
        p = center() - Vector((half, half))
        ev('MOUSEMOVE', 'NOTHING', x=int(p.x), y=int(p.y))
        ev('LEFTMOUSE', 'PRESS', x=int(p.x), y=int(p.y))

    def move1():
        p = center()
        ev('MOUSEMOVE', 'NOTHING', x=int(p.x), y=int(p.y))

    def move2():
        p = center() + Vector((half, half))
        ev('MOUSEMOVE', 'NOTHING', x=int(p.x), y=int(p.y))

    def release():
        p = center() + Vector((half, half))
        ev('LEFTMOUSE', 'RELEASE', x=int(p.x), y=int(p.y))
    for i, fn in enumerate((press, move1, move2, release, lambda: None, lambda: None)):
        f = (lambda fn: lambda: fn())(fn)
        f.__name__ = f"s_{tag}_box_{i}"
        step(f)


def empty_space():
    return (point(C["names"][0]) + point(C["names"][2])) / 2 + Vector((0, -120))


def joint3():
    return point(C["names"][2])


def expect(tag, want):
    def look():
        names = [C["names"][i] for i in want]
        check(f"{tag}: picked {picked()}, Channel Box node {lead_name()} (want {names})",
              picked() == names and (lead_name() == (names[-1] if names else None) or not names))
    look.__name__ = f"s_{tag}_done"
    step(look)


hide_joint1("click_empty")
click("click_empty", empty_space)
expect("a click on empty space", [])

hide_joint1("box_joint")
box("box_joint", joint3, 30)
expect("a marquee over joint3", [2])

hide_joint1("box_empty")
box("box_empty", empty_space, 20)
expect("a marquee over empty space", [])

run()
