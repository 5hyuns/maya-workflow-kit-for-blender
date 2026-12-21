"""Edit Pivot (D) snaps like a Move drag: V / X pressed during a drag of the pivot's axis handle put the pivot
on the nearest vertex / a grid line, in the kit's own drag (no Blender move with its snap circle and axis lines)."""
import math
import os
import sys
from importlib import import_module

import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, run, setup, step, tap, view3d, win

C = {}


def mod(name):
    return import_module(MODULE+'.'+name)


def override():
    area, region = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=region)


def screen(point):
    area, region = view3d()
    xy = location_3d_to_region_2d(region, area.spaces.active.region_3d, point)
    return region.x+round(xy.x), region.y+round(xy.y)


def move(point):
    ev('MOUSEMOVE', 'NOTHING', x=point[0], y=point[1])


def world():
    ob = bpy.data.objects['Cube']
    return [ob.matrix_world @ v.co for v in ob.data.vertices]


def pivot_point():
    return bpy.data.objects['Cube'].matrix_world.translation.copy()


def preserved():
    ob = bpy.data.objects['Cube']
    return ob.location.length < 1e-6 and Vector(ob.rotation_euler).length < 1e-6 and all((p-q).length < 1e-5 for p, q in zip(C['world'], world()))


@step
def s_setup():
    setup()
    ob = bpy.data.objects['Cube']
    for other in bpy.context.view_layer.objects:
        other.select_set(other == ob)
        if other != ob:
            other.hide_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.context.tool_settings.use_snap = False
    bpy.context.tool_settings.snap_elements = {'VERTEX'}
    C['snap'] = mod('operators.hold').GROUPS['snap'].capture(bpy.context.tool_settings)
    C['world'] = world()
    man = mod('ui.manipulator')
    original = man.ALLSET_GGT_xform.draw_prepare
    def spy(self, context):
        original(self, context)
        C['group'] = self
    man.ALLSET_GGT_xform.draw_prepare = spy
    with override():
        bpy.ops.wm.tool_set_by_id(name='builtin.move')
    area, _region = view3d()
    rv = area.spaces.active.region_3d
    rv.view_perspective, rv.view_distance = 'ORTHO', 8
    with override():
        C['grid'] = mod('operators.manip_move').grid_step(bpy.context)
    tap('D')


@step
def s_wait_gizmo():
    check('D enables pivot editing before the J tests', bpy.context.tool_settings.use_transform_data_origin)
    view3d()[0].tag_redraw()


@step
def s_translate_hover():
    gz = next(gz for gz, role, axis in C['group'].handles if role == 'AXIS' and axis == 'X')
    C['start'] = screen(gz.matrix_world @ Vector((0, 0, .65)))
    C['delta'] = (75, 23)
    move(C['start'])


@step
def s_translate_press():
    ev('LEFTMOUSE', 'PRESS')


@step
def s_translate_drag():
    for i in range(1, 9):
        move((C['start'][0]+round(C['delta'][0]*i/8), C['start'][1]+round(C['delta'][1]*i/8)))


@step
def s_translate_free():
    C['free_point'] = pivot_point()
    check(f"the pivot drag follows the mouse freely ({C['free_point'].x:.4f})",
          abs(abs(C['free_point'].x)-1) > .05 and C['free_point'].x > .1)
    ev('V', 'PRESS')


@step
def s_v_snapped():
    point = pivot_point()
    ops = [op.bl_idname for op in win().modal_operators]
    check(f'V during the drag puts the pivot on the vertex nearest the mouse ({point.x:.4f})',
          abs(abs(point.x)-1) < 1e-4 and abs(point.y) < 1e-4 and abs(point.z) < 1e-4)
    check(f"the kit's drag goes on, not Blender's move ({ops})", 'TRANSFORM_OT_translate' not in ops)
    check('the V drag keeps mesh and channels fixed', preserved())
    ev('V', 'RELEASE')


@step
def s_v_released():
    check('letting go of V moves freely again', (pivot_point()-C['free_point']).length < 1e-5)
    ev('X', 'PRESS')


@step
def s_x_snapped():
    point = pivot_point()
    check(f"X during the drag puts the pivot on a grid line ({point.x:.4f}, step {C['grid']})",
          point.x > .1 and abs(point.x/C['grid']-round(point.x/C['grid'])) < 1e-4)
    ev('X', 'RELEASE')
    ev('LEFTMOUSE', 'RELEASE')


@step
def s_done():
    check('the snap keys leave the snap settings as they were',
          mod('operators.hold').GROUPS['snap'].capture(bpy.context.tool_settings) == C['snap'])
    check('the pivot stays where the drag ended', pivot_point().x > .1 and preserved())
    tap('D')


run()
