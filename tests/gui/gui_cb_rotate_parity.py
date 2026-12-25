"""Channel Box middle drag on a Rotate channel in a front orthographic view, like Maya's Rotate manipulator dragged
with the middle button: 0.36 degrees per px along the drag's first direction (moves across it don't count, back to
the press point = no change); plus when the drag goes the way the press point turns for a plus change (an axis
facing the view), for an axis lying in the view the way the ring's point nearest the viewer turns (a drag square to
it counts as turned a little clockwise); a press on the node's centre doesn't turn an axis facing the view. Every
selected node turns the same way as the lead."""

import math
import os
import sys
from importlib import import_module

import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Euler, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, run, setup, step, view3d  # noqa: E402

C = {}
GUI_TIMEOUT = 300


def cb():
    return import_module(MODULE + ".ui.channel_box")


def redraw():
    for a in bpy.context.window_manager.windows[0].screen.areas:
        a.tag_redraw()


@step
def s_setup():
    setup()
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for name, z in (("rot_a", 0.0), ("rot_b", -6.0)):      # rot_b well below the press points
        ob = bpy.data.objects.new(name, bpy.data.meshes.new(name))
        bpy.context.scene.collection.objects.link(ob)
        ob.location.z = z
    area, region = view3d()
    rv3d = region.data
    rv3d.view_perspective = 'ORTHO'
    rv3d.view_rotation = Euler((math.pi / 2, 0.0, 0.0)).to_quaternion()     # front: looking along +Y
    rv3d.view_location = (0.0, 0.0, 0.0)
    rv3d.view_distance = 10.0
    redraw()


def centre():
    area, region = view3d()
    p = location_3d_to_region_2d(region, region.data, Vector((0.0, 0.0, 0.0)))
    return region.x + round(p.x), region.y + round(p.y)


def pick(objects, key, rot=(0.0, 0.0, 0.0)):
    def fn():
        for ob in bpy.data.objects:
            ob.rotation_euler = (0.0, 0.0, 0.0)
            ob.select_set(ob.name in objects)
        bpy.data.objects[objects[0]].rotation_euler = rot
        bpy.context.view_layer.objects.active = bpy.data.objects[objects[0]]
        bpy.context.view_layer.update()
        cb().set_selected_channels([key])
        redraw()
    fn.__name__ = f"s_pick_{key}"
    return fn


def drag(tag, start, path, moves=12):
    """middle drag from the centre + ``start`` through the points ``path`` (offsets from the press point, y up)"""
    def hover():
        x, y = centre()
        C["press"] = (x + start[0], y + start[1])
        ev('MOUSEMOVE', 'NOTHING', x=C["press"][0], y=C["press"][1])
    hover.__name__ = f"s_{tag}_hover"
    step(hover)

    def press():
        ev('MIDDLEMOUSE', 'PRESS', x=C["press"][0], y=C["press"][1])
    press.__name__ = f"s_{tag}_press"
    step(press)
    cur = (0, 0)
    for n, p in enumerate(path):
        for i in range(1, moves + 1):
            def move(i=i, a=cur, b=p):
                x0, y0 = C["press"]
                ev('MOUSEMOVE', 'NOTHING', x=x0 + round(a[0] + (b[0] - a[0]) * i / moves),
                   y=y0 + round(a[1] + (b[1] - a[1]) * i / moves))
            move.__name__ = f"s_{tag}_move{n}_{i}"
            step(move)
        cur = p

    def release():
        ev('MIDDLEMOUSE', 'RELEASE')
    release.__name__ = f"s_{tag}_release"
    step(release)


def expect(tag, name, index, degrees, others=()):
    def fn():
        got = math.degrees(bpy.data.objects[name].rotation_euler[index])
        check(f"{tag}: {name} rotation[{index}] {got:.2f} (expected {degrees:.2f})", abs(got - degrees) < 0.6)
        for other in others:
            o = math.degrees(bpy.data.objects[other].rotation_euler[index])
            check(f"{tag}: {other} turns the same way as the lead ({o:.2f})", abs(o - degrees) < 0.6)
    fn.__name__ = f"s_{tag}_check"
    return fn


DIAG = math.hypot(120, 60) * 0.36
CASES = (
    # Y faces away from the view: a plus turn moves the point right of and below the centre left and down
    ("face_right", ["rot_a"], "ry", 1, (150, -100), [(120, 0)], -43.2),
    ("face_down", ["rot_a"], "ry", 1, (150, -100), [(0, -120)], 43.2),
    ("face_diagonal", ["rot_a"], "ry", 1, (150, -100), [(120, -60)], -DIAG),
    ("face_other_side", ["rot_a"], "ry", 1, (-150, 100), [(120, 0)], 43.2),
    ("face_then_across", ["rot_a"], "ry", 1, (150, -100), [(60, 0), (60, -60)], -21.6),
    ("face_out_and_back", ["rot_a"], "ry", 1, (150, -100), [(0, 100), (0, 0)], 0.0),
    ("face_at_centre", ["rot_a"], "ry", 1, (0, 0), [(120, 0)], 0.0),
    # X and Z lie in the view: the ring's point nearest the viewer moves down (X) / right (Z) for a plus turn
    ("edge_x_right", ["rot_a"], "rx", 0, (150, -100), [(120, 0)], -43.2),
    ("edge_x_down", ["rot_a"], "rx", 0, (150, -100), [(0, -120)], 43.2),
    ("edge_x_up", ["rot_a"], "rx", 0, (-150, 100), [(0, 120)], -43.2),
    ("edge_z_right", ["rot_a"], "rz", 2, (150, -100), [(120, 0)], 43.2),
    ("edge_z_up", ["rot_a"], "rz", 2, (150, -100), [(0, 120)], -43.2),
    # two nodes: the second one (below the press point, where its own turn would go the other way) turns like the lead
    ("two_nodes", ["rot_a", "rot_b"], "ry", 1, (150, -100), [(120, 0)], -43.2),
)

for tag, objects, key, index, start, path, degrees in CASES:
    step(pick(objects, key))
    drag(tag, start, path)
    step(expect(tag, objects[0], index, degrees, objects[1:]))

# a node turned 90 degrees about Z: its Rotate X axis is the world Y axis, facing away from the view
step(pick(["rot_a"], "rx", rot=(0.0, 0.0, math.pi / 2)))
drag("turned_x", (150, -100), [(120, 0)])


@step
def s_turned_check():
    got = math.degrees(bpy.data.objects["rot_a"].rotation_euler[0])
    check(f"Rotate X of a node turned 90 about Z follows its own axis ({got:.2f}, expected -43.20)",
          abs(got + 43.2) < 0.6)


run()
