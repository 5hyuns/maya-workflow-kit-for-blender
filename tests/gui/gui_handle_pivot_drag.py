"""D + MMB drag on cluster1Handle (plain, and with V on a vertex) moves only its pivot: the clustered points stay
during the drag and after it, and the handle's Translate keeps its values."""
import os
import sys

import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import check, ev, run, setup, step, tap, view3d, win

C = {}


def override():
    area, region = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=region)


def screen(point):
    area, region = view3d()
    xy = location_3d_to_region_2d(region, area.spaces.active.region_3d, point)
    return region.x+round(xy.x), region.y+round(xy.y)


def move(point):
    ev('MOUSEMOVE', 'NOTHING', x=point[0], y=point[1])


def points():
    ob = bpy.data.objects['Cube'].evaluated_get(bpy.context.evaluated_depsgraph_get())
    return [ob.matrix_world @ v.co for v in ob.data.vertices]


def stay():
    return max((a-b).length for a, b in zip(points(), C['points'], strict=True)) < 1e-4


@step
def s_setup():
    setup()
    for ob in list(bpy.data.objects):
        if ob.name != 'Cube':
            bpy.data.objects.remove(ob)
    cube = bpy.data.objects['Cube']
    cube.select_set(True)
    bpy.context.view_layer.objects.active = cube
    with override():
        bpy.ops.allset.cluster()
        bpy.ops.wm.tool_set_by_id(name='builtin.move')
    C['handle'] = bpy.data.objects['cluster1Handle']
    bpy.context.tool_settings.use_snap = False
    area, _region = view3d()
    rv = area.spaces.active.region_3d
    rv.view_perspective, rv.view_distance = 'ORTHO', 14
    rv.view_rotation = Matrix.Rotation(.6, 3, 'X').to_quaternion()
    rv.view_location = (0, 0, 0)
    bpy.context.view_layer.update()
    C['points'] = points()
    C['vertex'] = cube.matrix_world @ cube.data.vertices[0].co
    C['location'] = C['handle'].location.copy()


@step
def s_pivot_mode():
    check('the handle is the active object', bpy.context.view_layer.objects.active is C['handle'])
    tap('D')


@step
def s_press():
    check('D turns on pivot editing', bpy.context.tool_settings.use_transform_data_origin)
    C['start'] = screen(C['handle'].matrix_world.translation + Vector((0, -.5, 0)))
    move(C['start'])
    ev('MIDDLEMOUSE', 'PRESS')


@step
def s_drag():
    for i in range(1, 9):
        move((C['start'][0]+10*i, C['start'][1]+4*i))


@step
def s_middle():
    check('the pivot follows the drag', C['handle'].matrix_world.translation.length > .1)
    check('the points stay during the drag', stay())
    ev('MIDDLEMOUSE', 'RELEASE')


@step
def s_after():
    check('the points stay after the drag', stay())
    check('Translate keeps its values', (C['handle'].location - C['location']).length < 1e-6)
    C['start'] = screen(C['handle'].matrix_world.translation + Vector((0, -.5, 0)))
    move(C['start'])
    ev('V', 'PRESS')


@step
def s_snap_press():
    ev('MIDDLEMOUSE', 'PRESS')


@step
def s_snap_drag():
    end = screen(C['vertex'])
    for i in range(1, 11):
        move((C['start'][0]+round((end[0]-C['start'][0])*i/10), C['start'][1]+round((end[1]-C['start'][1])*i/10)))


@step
def s_hover_end():
    move(screen(C['vertex']))


@step
def s_snap_middle():
    check('the points stay during the snap', stay())
    ev('MIDDLEMOUSE', 'RELEASE')


@step
def s_v_release():
    ev('V', 'RELEASE')


@step
def s_check():
    at = C['handle'].matrix_world.translation
    check('the pivot snaps onto the vertex', (at - C['vertex']).length < 1e-4)
    check('the points stay after the snap', stay())
    check('Translate still keeps its values', (C['handle'].location - C['location']).length < 1e-6)
    C['handle'].rotation_euler.z = 1.0
    bpy.context.view_layer.update()
    check('a turn goes about the new pivot: that vertex stays', (points()[0] - C['vertex']).length < 1e-4)
    check('and the other points turn', not stay())


run()
