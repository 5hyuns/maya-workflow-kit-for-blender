"""#787 in a real UI: an open box (the sides that face the camera removed) seen in perspective. With Backface
Culling off a marquee over the whole box picks every face, edge and vertex (the marquee selects through). With it on
the marquee leaves out what the culling hides, like Maya: faces that face away from the camera, and edges and vertices
all of whose faces do. Ctrl removes only what is not culled. The kit's face and edge marquees and its own drag for
vertices (and for Whole face without selecting through) all follow it; no X-ray is left on."""
import os
import sys
from importlib import import_module

import bmesh
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import check, ev, run, setup, step, view3d, win, MODULE  # noqa: E402

C = {}
EYE = Vector((5.0, -7.0, 4.0))


def prefs():
    return import_module(MODULE + ".preferences").get()


def override():
    area, region = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=region, space_data=area.spaces.active)


def shading():
    return view3d()[0].spaces.active.shading


def bm():
    return bmesh.from_edit_mesh(bpy.context.edit_object.data)


def seq(dom):
    b = bm()
    return b.verts if dom == 'VERT' else (b.edges if dom == 'EDGE' else b.faces)


def selected(dom):
    return {el.index for el in seq(dom) if el.select}


def facing(f):
    return f.normal.dot(EYE - f.calc_center_median()) > 0


def shown(dom):
    """What Backface Culling leaves pickable."""
    if dom == 'FACE':
        return {f.index for f in bm().faces if facing(f)}
    return {el.index for el in seq(dom) if any(facing(f) for f in el.link_faces)}


def everything(dom):
    return {el.index for el in seq(dom)}


def whole_box():
    _area, region = view3d()
    pts = [location_3d_to_region_2d(region, region.data, v.co) for v in bm().verts]
    x0, y0 = min(p.x for p in pts) - 30, min(p.y for p in pts) - 30
    x1, y1 = max(p.x for p in pts) + 30, max(p.y for p in pts) + 30
    return int(region.x + x0), int(region.y + y0), int(region.x + x1), int(region.y + y1)


def set_mode(dom):
    with override():
        bpy.ops.mesh.select_mode(type=dom)
        bpy.ops.mesh.select_all(action='DESELECT')


def drag(prefix, ctrl=False, before=None):
    def start():
        if before is not None:
            before()
        x0, y0, x1, y1 = C[prefix] = whole_box()
        ev('MOUSEMOVE', 'NOTHING', x=x0, y=y0)
        if ctrl:
            ev('LEFT_CTRL', 'PRESS', ctrl=True)
        ev('LEFTMOUSE', 'PRESS', x=x0, y=y0, ctrl=ctrl)

    def move():
        x0, y0, x1, y1 = C[prefix]
        for k in range(1, 6):
            ev('MOUSEMOVE', 'NOTHING', x=x0 + (x1 - x0) * k // 5, y=y0 + (y1 - y0) * k // 5, ctrl=ctrl)

    def release():
        x0, y0, x1, y1 = C[prefix]
        ev('LEFTMOUSE', 'RELEASE', x=x1, y=y1, ctrl=ctrl)
        if ctrl:
            ev('LEFT_CTRL', 'RELEASE')

    for f in (start, move, release):
        f.__name__ = f"s_{prefix}_{f.__name__}"
        step(f)


@step
def s_setup():
    C['mouse'] = setup()
    with override():
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob)
        bpy.ops.mesh.primitive_cube_add(size=2)
        bpy.ops.object.mode_set(mode='EDIT')
        b = bm()
        gone = [f for f in b.faces if f.normal.z < 0.5 and facing(f)]
        bmesh.ops.delete(b, geom=gone, context='FACES')
        bmesh.update_edit_mesh(bpy.context.edit_object.data)
        bpy.ops.wm.tool_set_by_id(name='builtin.select_box')
        region = view3d()[1]
        rv3d = region.data
        rv3d.view_perspective = 'PERSP'
        rv3d.view_location = (0, 0, 0)
        rv3d.view_rotation = EYE.to_track_quat('Z', 'Y')
        rv3d.view_distance = EYE.length
        shading().type = 'SOLID'
        shading().show_xray = False
        shading().show_backface_culling = False
    prefs().select_through = True
    C['faces'] = len(bm().faces)
    check(f"the open box keeps 4 faces, 1 facing the camera ({C['faces']}, {len(shown('FACE'))})",
          C['faces'] == 4 and len(shown('FACE')) == 1)
    set_mode('FACE')


for _dom in ('FACE', 'EDGE', 'VERT'):
    drag(f'off_{_dom}', before=(lambda d=_dom: set_mode(d)))

    @step
    def _check_off(d=_dom):
        got = selected(d)
        check(f"culling off, {d}: the marquee picks everything ({len(got)} of {len(everything(d))})",
              got == everything(d))
    _check_off.__name__ = f"s_check_off_{_dom}"


@step
def s_cull_on():
    shading().show_backface_culling = True


for _dom in ('FACE', 'EDGE', 'VERT'):
    drag(f'on_{_dom}', before=(lambda d=_dom: set_mode(d)))

    @step
    def _check_on(d=_dom):
        got = selected(d)
        check(f"culling on, {d}: only what the culling shows ({sorted(got)} = {sorted(shown(d))})",
              got == shown(d) and len(got) < len(everything(d)))
        check("no X-ray was left on", not shading().show_xray)
    _check_on.__name__ = f"s_check_on_{_dom}"


def _select_all():
    with override():
        bpy.ops.mesh.select_mode(type='VERT')
        bpy.ops.mesh.select_all(action='SELECT')


drag('ctrl_vert', ctrl=True, before=_select_all)


@step
def s_check_ctrl():
    got = selected('VERT')
    check(f"Ctrl removes only the vertices the culling shows ({sorted(got)})",
          got == everything('VERT') - shown('VERT'))


def _not_through():
    prefs().select_through = False
    set_mode('FACE')


drag('blender_face', before=_not_through)


@step
def s_check_blender_face():
    got = selected('FACE')
    check(f"Whole face without selecting through: only the face that faces the camera ({sorted(got)})",
          got == shown('FACE'))
    prefs().select_through = True


run()
