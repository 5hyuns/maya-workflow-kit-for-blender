"""#774: selection handles in a real view: a click on a joint's handle selects the joint with a mesh in front, a
marquee with a handle in it takes handles only (the top one of a skeleton), an object's handle works too, the Status
Line switch, an off Display Handle and a hidden joint keep it from being picked, Ctrl+Z, and the drawn cross."""

import os
import sys
from importlib import import_module

import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Quaternion, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, load_maya_layout, run, screenshot, setup, step, view3d, win  # noqa: E402

SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")
C = {}


def mod(name):
    return import_module(MODULE + name)


def rig():
    return bpy.data.objects[C["arm"]]


def picked():
    """(selected joints, other selected objects)"""
    a, cb = rig(), mod(".ui.channel_box")
    joints = [pb.name for pb in a.pose.bones if cb.bone_selected(pb)] if a.mode == 'POSE' else []
    if a.mode == 'EDIT':
        # (the joints below a picked one are selected with it, to move along)
        joints = [getattr(b, "name", b) for b in mod(".operators.joint_selection")._edit_picked(a)]
    return [C["names"].index(n) + 1 for n in joints], sorted(
        o.name for o in bpy.context.view_layer.objects.selected if o != a)


def to_window(world):
    area, region = view3d()
    p = location_3d_to_region_2d(region, area.spaces.active.region_3d, world)
    return Vector((p.x + region.x, p.y + region.y))


def handle(n=None):
    """Window position of joint ``n``'s handle (None: the cube's)."""
    area, region = view3d()
    name = C["names"][n - 1] if n else None
    with bpy.context.temp_override(window=win(), area=area, region=region):
        rows = mod(".ui.selection_handles").points(bpy.context)
    return to_window(next(p for _o, j, p, _s in rows if j == name))


def click(p, **mods):
    at = dict(x=round(p.x), y=round(p.y), **mods)
    ev('MOUSEMOVE', 'NOTHING', **at)
    ev('LEFTMOUSE', 'PRESS', **at)
    ev('LEFTMOUSE', 'RELEASE', **at)


def deselect():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in bpy.context.scene.objects:
        ob.select_set(False)
    cb = mod(".ui.channel_box")
    for pb in rig().pose.bones:
        cb.set_bone_selected(pb, False)
    bpy.ops.ed.undo_push(message="nothing selected")


def case(name, do, want, before=None, after=None):
    def ready():
        deselect()
        if before is not None:
            before()

    def check_it():
        got = picked()
        check(f"{name} ({got})", got == want)
        if after is not None:
            after()
    step(ready)
    step(lambda: None)
    step(do)
    step(lambda: None)
    step(check_it)


def box(a, b, **mods):
    """A marquee between two window points, one event per step."""
    def at(p):
        return dict(x=round(p.x), y=round(p.y), **mods)

    key = "LEFT_SHIFT" if mods.get("shift") else "LEFT_CTRL" if mods.get("ctrl") else None

    def press():
        C["a"], C["b"] = a(), b()
        if key:                 # the box reads the modifiers of the last key event
            ev(key, 'PRESS', **mods)
        ev('MOUSEMOVE', 'NOTHING', **at(C["a"]))
        ev('LEFTMOUSE', 'PRESS', **at(C["a"]))

    def release():
        ev('LEFTMOUSE', 'RELEASE', **at(C["b"]))
        if key:
            ev(key, 'RELEASE')
    return press, lambda: ev('MOUSEMOVE', 'NOTHING', **at((C["a"] + C["b"]) / 2)), \
        lambda: ev('MOUSEMOVE', 'NOTHING', **at(C["b"])), release


def box_case(name, a, b, want, before=None, after=None, **mods):
    def ready():
        deselect()
        if before is not None:
            before()

    def check_it():
        got = picked()
        check(f"{name} ({got})", got == want)
        if after is not None:
            after()
    step(ready)
    step(lambda: None)
    for part in box(a, b, **mods):
        step(part)
    step(lambda: None)
    step(lambda: None)
    step(check_it)


def show(*joints, cube=False):
    for i, n in enumerate(C["names"]):
        rig().pose.bones[n].allset_display_handle = i + 1 in joints
    bpy.data.objects["cover"].allset_display_handle = cube


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_scene():
    bpy.ops.allset.keymap_activate()
    joints = mod(".operators.joints")
    k = C["k"] = mod(".operators.units").maya_unit()
    a = joints.new_skeleton(bpy.context)
    names, parent = [], None
    for x in (-8.0, 0.0, 8.0):
        parent = joints.add_joint(a, Vector((x, 0.0, 0.0)) * k, parent, length=1.0 * k)
        names.append(parent)
    joints.finish(bpy.context, a, names)
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    C["arm"], C["names"] = a.name, names
    bpy.ops.mesh.primitive_cube_add(size=8.0 * k, location=(0, -10.0 * k, 5.0 * k))      # in front of the handle
    cube = bpy.context.object
    cube.name = "cover"
    cube.allset_select_handle = (0, 0, -9.0 * k)
    bpy.context.view_layer.update()
    js = mod(".ui.maya_joints").skeleton(a, bpy.context.scene)
    for n in names:            # five units up in the world, whatever the joint's own axes are
        a.pose.bones[n].allset_select_handle = js[n].frame.transposed() @ Vector((0, 0, 5.0 * k))
    space = view3d()[0].spaces.active
    space.shading.type = 'SOLID'
    rv3d = space.region_3d
    rv3d.view_rotation = Quaternion((0.7071068, 0.7071068, 0, 0))     # front
    rv3d.view_perspective = 'ORTHO'
    rv3d.view_location = (0, 0, 2.0 * k)
    rv3d.view_distance = 45.0 * k
    show(2)


case("a click on the handle behind a mesh selects its joint", lambda: click(handle(2)), ([2], []))
case("a click beside it selects the mesh", lambda: click(handle(2) + Vector((14, 0))), ([], ["cover"]))
case("4 px off still hits it", lambda: click(handle(2) + Vector((4, -4))), ([2], []))


def toggled_off():
    with bpy.context.temp_override(window=win(), area=view3d()[0], region=view3d()[1]):
        bpy.ops.allset.selection_handles()
    check("Selection Handles switches the selected joint's off",
          not rig().pose.bones[C["names"][1]].allset_display_handle)


case("with it off the mesh is picked", lambda: click(to_window(Vector((0, 0, 5.0 * C["k"])))), ([], ["cover"]),
     before=lambda: show())
case("the joint is picked, then its handle switched off", lambda: click(handle(2)), ([2], []),
     before=lambda: show(2), after=toggled_off)
case("Shift+click adds a joint", lambda: (click(handle(1)), click(handle(3), shift=True)), ([1, 3], []),
     before=lambda: show(1, 2, 3))
case("the cube's handle selects the cube", lambda: click(handle()), ([], ["cover"]), before=lambda: show(cube=True))


def mask(on):
    return lambda: (show(2), mod(".ui.status_line_buttons").set_mask("HANDLES", on))


case("Select by handle object type off", lambda: click(handle(2)), ([], ["cover"]), before=mask(False),
     after=mask(True))


def corner(x, z):
    return lambda: to_window(Vector((x, 0, z)) * C["k"])


box_case("a marquee with all handles takes the top joint", corner(-12, -8), corner(12, 12), ([1], []),
         before=lambda: show(1, 2, 3))
box_case("only a lower joint has a handle: that joint, no mesh", corner(-12, -8), corner(12, 12), ([3], []),
         before=lambda: show(3))
box_case("a joint's and an object's handle", corner(-12, -8), corner(12, 12), ([2], ["cover"]),
         before=lambda: show(2, cube=True))
box_case("an object's handle alone: no joints", corner(-12, -8), corner(12, 12), ([], ["cover"]),
         before=lambda: show(cube=True))
box_case("no handle in it: joints as before", corner(-12, -2), corner(12, 1), ([1], []), before=lambda: show(1, 2, 3))


def first(*joints):
    """Handles on all joints, with ``joints`` picked."""
    def ready():
        show(1, 2, 3)
        with bpy.context.temp_override(window=win(), area=view3d()[0], region=view3d()[1]):
            for n in joints:
                mod(".operators.joint_selection").select(bpy.context, rig(), C["names"][n - 1], True, True)
        check(f"{joints} picked first ({picked()})", picked() == (list(joints), []))
    return ready


box_case("a Shift marquee adds the handle's joint", corner(4, 3), corner(12, 8), ([1, 3], []), before=first(1),
         shift=True)
box_case("a Shift marquee takes a picked one off", corner(4, 3), corner(12, 8), ([1], []), before=first(1, 3),
         shift=True)
box_case("a Ctrl marquee takes it off", corner(4, 3), corner(12, 8), ([1], []), before=first(1, 3), ctrl=True)


def tool(idname):
    with bpy.context.temp_override(window=win(), area=view3d()[0], region=view3d()[1]):
        bpy.ops.wm.tool_set_by_id(name=idname)


def in_edit():
    check(f"the Move tool edits the joint ({rig().mode})", rig().mode == 'EDIT')


case("with the Move tool a click on the handle picks the joint", lambda: click(handle(2)), ([2], []),
     before=lambda: (show(1, 2, 3), tool("builtin.move")), after=in_edit)
step(lambda: click(handle(3)))
step(lambda: None)
step(lambda: check(f"another handle, from joint Edit Mode ({picked()}, {rig().mode})", picked() == ([3], [])))
step(lambda: click(handle(1), shift=True))
step(lambda: None)
step(lambda: check(f"Shift+click there adds the joint above, which takes the ones below along ({picked()})",
                   picked() == ([1], []) and all(eb.select for eb in rig().data.edit_bones)))
step(lambda: (deselect(), tool("builtin.select_box")))


@step
def s_undo_ready():
    deselect()
    show(2)
    bpy.ops.ed.undo_push(message="handle on")


@step
def s_undo_click():
    click(handle(2))


@step
def s_undo():
    check(f"picked ({picked()})", picked() == ([2], []))
    ev('Z', 'PRESS', ctrl=True)
    ev('Z', 'RELEASE', ctrl=True)


@step
def s_undone():
    check(f"one Ctrl+Z takes the pick back and keeps the handle ({picked()})", picked() == ([], [])
          and rig().pose.bones[C["names"][1]].allset_display_handle)


@step
def s_draw():
    deselect()
    show(2, cube=True)
    for a in win().screen.areas:
        a.tag_redraw()


step(lambda: None)


@step
def s_shot():
    sh, (area, region) = mod(".ui.selection_handles"), view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        rows = sh.points(bpy.context)
        check(f"black crosses while nothing is selected ({sh._colours(bpy.context, rows)})",
              sh._colours(bpy.context, rows) == [sh.BLACK] * 2)
    if SHOTS:
        screenshot(os.path.join(SHOTS, "gui_issue774_handles.png"))
    click(handle(2))


step(lambda: None)


@step
def s_lead():
    sh, (area, region) = mod(".ui.selection_handles"), view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        rows = [r for r in sh.points(bpy.context) if r[1]]
        check("the lead's colour once selected", sh._colours(bpy.context, rows) == [mod(".ui.maya_joints").LEAD])
    if SHOTS:
        screenshot(os.path.join(SHOTS, "gui_issue774_selected.png"))


run()
