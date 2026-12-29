"""Real group Move, Rotate and Scale handle drags with Show > Locators off. One drag leaves nothing behind for the
next (#1045): every handle gives its own result after every other kind of handle, with Locators off and on and on a
group made by Ctrl+D."""
import math
import os
import sys
from importlib import import_module

import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Euler, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, load_maya_layout, run, setup, step, tap, view3d, win

GUI_TIMEOUT = 420
C = {}


def root():
    return bpy.data.objects[C.get('root', 'fix')]


def mp():
    return import_module(MODULE + '.ui.manipulator')


def tool(name):
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.wm.tool_set_by_id(name=name)
    area.tag_redraw()


def screen():
    _, region = view3d()
    p = location_3d_to_region_2d(region, region.data, root().matrix_world.translation)
    return p + Vector((region.x, region.y))


def length():
    return mp().ARROW_PX * bpy.context.preferences.view.gizmo_size / 75 * bpy.context.preferences.system.ui_scale


def drag(points, cancel=False):
    @step
    def hover():
        C['points'] = points()
        p = C['points'][0]
        ev('MOUSEMOVE', 'NOTHING', x=round(p.x), y=round(p.y))

    @step
    def press():
        p = C['points'][0]
        ev('LEFTMOUSE', 'PRESS', x=round(p.x), y=round(p.y))

    @step
    def start():
        p = C['points'][0].lerp(C['points'][1], .15)
        ev('MOUSEMOVE', 'NOTHING', x=round(p.x), y=round(p.y))

    @step
    def move():
        a, b = C['points']
        for i in range(2, 11):
            p = a.lerp(b, i / 10)
            ev('MOUSEMOVE', 'NOTHING', x=round(p.x), y=round(p.y))

    @step
    def release():
        p = C['points'][1]
        if cancel:
            ev('ESC', 'PRESS', x=round(p.x), y=round(p.y))
            ev('ESC', 'RELEASE', x=round(p.x), y=round(p.y))
        ev('LEFTMOUSE', 'RELEASE', x=round(p.x), y=round(p.y))


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_group():
    bpy.ops.allset.keymap_activate()
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.mesh.primitive_cube_add(size=.02)
        bpy.context.active_object.name = 'body'
        bpy.ops.allset.group()
        bpy.context.active_object.name = 'fix'
        bpy.ops.view3d.view_axis(type='FRONT')
        region.data.view_location = (0, 0, 0)
        region.data.view_distance = .15
        area.spaces.active.show_object_viewport_empty = False
        bpy.ops.ed.undo_push(message='Group fixture')
    tool('builtin.move')


@step
def s_poll():
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        check('Move handles exist at the hidden group pivot', mp().ALLSET_GGT_xform.poll(bpy.context)
              and mp().pivot_frame(bpy.context, 'TRANSLATE')[0].length < 1e-6)
        check('only group selected, locator axes hidden', bpy.context.selected_objects == []
              and list(bpy.context.view_layer.objects.selected) == [root()])


# --- one handle after another (#1045) ---------------------------------------------------------------------------
# In a slanted view, so that an axis, a plane or an orientation left over from another handle shows in the result.

TOOL = {'axis': 'builtin.move', 'plane': 'builtin.move', 'centre': 'builtin.move',
        'ring': 'builtin.rotate', 'view ring': 'builtin.rotate', 'free rotate': 'builtin.rotate'}


def spot(local):
    """Window point of ``local`` (arrow lengths from the pivot along the world axes)."""
    _, region = view3d()
    centre = root().matrix_world.translation
    a = location_3d_to_region_2d(region, region.data, centre)
    right = region.data.view_rotation @ Vector((1, 0, 0))
    px = (location_3d_to_region_2d(region, region.data, centre + right * .01) - a).length / .01
    p = location_3d_to_region_2d(region, region.data, centre + Vector(local) * (length() / px))
    return p + Vector((region.x, region.y))


def handle_points(handle):
    r = mp().ROTATE_RING_R
    if handle == 'axis':            # the X arrow
        return spot((.6, 0, 0)), spot((1.2, 0, 0))
    if handle == 'plane':           # the XZ square
        verts = [Vector(v).to_3d() for v in mp().shapes('PLANE')[1][1]]
        p = spot(mp().PLANES['XZ'][2] @ (sum(verts, Vector()) / len(verts)))
        return p, p + Vector((40, 30))
    if handle == 'centre':
        return screen(), screen() + Vector((40, 30))
    if handle == 'ring':            # the X ring, where it is nearest to the eye
        out = Vector((0, -.75, .5)).normalized() * r
        p = spot(out)
        return p, p + (spot(out + Vector((0, .5, .75))) - p).normalized() * 60
    if handle == 'view ring':
        return rotate_points()
    p = spot(Vector((1, -1, 1)).normalized() * r)       # between the rings
    return p, p + Vector((40, 0))


def result_ok(handle):
    """(as expected, what came out) of a drag of ``handle`` on the group that stood unturned at the origin."""
    _, region = view3d()
    view = region.data.view_rotation
    loc, turn = root().location.copy(), root().rotation_euler.to_quaternion()
    if handle in ('axis', 'plane', 'centre'):
        a = location_3d_to_region_2d(region, region.data, (0, 0, 0))
        on_screen = location_3d_to_region_2d(region, region.data, loc) - a
        text = f'location {tuple(round(v, 5) for v in loc)}, on screen {tuple(round(v, 1) for v in on_screen)}'
        if turn.angle > 1e-4:
            return False, text + ' turned'
        if handle == 'axis':
            return loc.x > .002 and abs(loc.y) < 1e-6 and abs(loc.z) < 1e-6, text
        # with Locators off Blender's Move starts where the drag is noticed (drag()'s first step, .15 of the way)
        shown = view3d()[0].spaces.active.show_object_viewport_empty
        follows = (on_screen - Vector((40, 30) if shown else (34, 25.5))).length < 2
        if handle == 'plane':
            return follows and abs(loc.y) < 1e-6, text
        return follows and abs((view.inverted() @ loc).z) < 1e-6, text
    axis = turn.axis
    text = f'angle {turn.angle:.4f} about {tuple(round(v, 3) for v in axis)}'
    if turn.angle < .1 or loc.length > 1e-6:
        return False, text
    if handle == 'ring':
        return abs(axis.x) > .9999, text
    seen = view.inverted() @ axis
    if handle == 'view ring':
        return abs(seen.z) > .9999, text
    return abs(seen.z) < .35 and abs(seen.y) > .9, text        # a sideways drag turns about the view's up axis


def chain(name, handles):
    for before, handle in zip([None] + handles, handles):
        @step
        def ready(handle=handle):
            root().location = (0, 0, 0)
            root().rotation_euler = (0, 0, 0)
            tool(TOOL[handle])

        drag(lambda handle=handle: handle_points(handle))

        @step
        def result(before=before, handle=handle):
            ok, text = result_ok(handle)
            check(f"{name}: {handle}{' after ' + before if before else ''} ({text})", ok)
            if not ok:
                tap('ESC')          # an error message left open would stop every drag after it


def rotate_points():
    radius = length() * mp().ROTATE_RING_R * mp().VIEW_RING
    return tuple(screen() + radius * Vector((math.cos(a), math.sin(a))) for a in (.6, 1.6))


def slanted_view():
    @step
    def slant():
        _, region = view3d()
        region.data.view_perspective = 'ORTHO'
        region.data.view_rotation = Euler((math.radians(60), 0, math.radians(30))).to_quaternion()
        region.data.view_location = (0, 0, 0)
        root().scale = (1, 1, 1)


slanted_view()
# before any rotation: Blender's Move takes every setting left over from another Move handle, so only the result tells
chain('Move only', ['axis', 'centre', 'plane', 'centre'])


@step
def s_front_view():
    area, region = view3d()
    root().location = (0, 0, 0)
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.view3d.view_axis(type='FRONT')
        bpy.ops.ed.undo_push(message='Group fixture')
    tool('builtin.move')


drag(lambda: (screen() + Vector((length() * .6, 0)), screen() + Vector((length() * .6 + 60, 0))))


@step
def s_move_check():
    child = bpy.data.objects['body']
    check(f'Move arrow transforms group and child once ({root().location.x:.5f})', root().location.x > .001
          and abs(root().location.y) < 1e-6 and abs(root().location.z) < 1e-6
          and (child.matrix_world.translation - root().matrix_world.translation).length < 1e-6)
    C['moved'] = root().location.copy()
    ev('Z', 'PRESS', ctrl=True)
    ev('Z', 'RELEASE', ctrl=True)


@step
def s_undo_check():
    check('one Undo restores the group move', root().location.length < 1e-6)
    ev('Z', 'PRESS', ctrl=True, shift=True)
    ev('Z', 'RELEASE', ctrl=True, shift=True)


@step
def s_redo_check():
    check('one Redo reapplies the group move', (root().location - C['moved']).length < 1e-6)
    tool('builtin.rotate')


drag(rotate_points)


@step
def s_rotate_check():
    check('Rotate ring transforms the group', root().rotation_euler.to_quaternion().angle > .1)
    tool('builtin.scale')


drag(lambda: (screen(), screen() + Vector((45, 0))), cancel=True)


@step
def s_cancel_check():
    check('Escape restores group scale after a drag', (root().scale - Vector((1, 1, 1))).length < 1e-6)


drag(lambda: (screen(), screen() + Vector((45, 0))))


@step
def s_scale_check():
    check(f'Scale centre changes group uniformly ({tuple(root().scale)})', min(root().scale) > 1.1
          and max(root().scale) - min(root().scale) < 1e-5)
    check('children remain unselected and axes stay hidden', not bpy.data.objects['body'].select_get()
          and not view3d()[0].spaces.active.show_object_viewport_empty)
    tool('builtin.select_box')


@step
def s_select_check():
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        check('Select tool does not show the transform manipulator', not mp().ALLSET_GGT_xform.poll(bpy.context))


slanted_view()


EVERY = ['ring', 'axis', 'centre', 'ring', 'plane', 'centre', 'ring', 'centre', 'view ring', 'centre', 'axis',
         'view ring', 'ring', 'view ring', 'free rotate', 'ring', 'free rotate', 'axis', 'free rotate', 'centre', 'ring']
chain('Locators off', EVERY)


@step
def s_duplicate():
    root().location = (0, 0, 0)
    root().rotation_euler = (0, 0, 0)
    C['points'] = [screen()]
    ev('MOUSEMOVE', 'NOTHING', x=round(C['points'][0].x), y=round(C['points'][0].y) + 40)
    ev('LEFT_CTRL', 'PRESS', ctrl=True)
    ev('D', 'PRESS', ctrl=True)
    ev('D', 'RELEASE', ctrl=True)
    ev('LEFT_CTRL', 'RELEASE')          # without it the next drags start as if Ctrl were held: snapped


@step
def s_duplicated():
    picked = list(bpy.context.view_layer.objects.selected)
    check(f'Ctrl+D makes a second group and picks it ({[o.name for o in picked]})',
          len(picked) == 1 and picked[0].type == 'EMPTY' and picked[0].name != 'fix')
    C['root'] = picked[0].name


chain('Ctrl+D', ['ring', 'axis', 'ring', 'centre', 'view ring', 'free rotate', 'ring'])


@step
def s_locators_on():
    view3d()[0].spaces.active.show_object_viewport_empty = True


chain('Locators on', EVERY)


run()
