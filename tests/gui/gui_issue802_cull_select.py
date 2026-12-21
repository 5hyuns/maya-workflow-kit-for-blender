"""#802 in a real UI: Backface Culling hides back faces but they stay selectable, like Maya. An open box (the sides that
face the camera removed) seen in perspective: with culling on, a marquee picks every face, edge and vertex and a click
picks the back face, edge or vertex under the mouse, as with culling off; Shift and Ctrl work on them too. So do a
marquee that doesn't select through, and clicks and marquees in object mode on a plane seen from behind. In a box turned
inside out a click takes the nearest wall, also when the culling hides it. The view is never drawn without its culling,
and the flag is on again after every pick."""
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
    check(f"the open box keeps 4 faces, 1 facing the camera ({C['faces']})",
          C['faces'] == 4 and sum(facing(f) for f in bm().faces) == 1)
    set_mode('FACE')
    C['drawn'] = []
    C['handle'] = bpy.types.SpaceView3D.draw_handler_add(
        lambda: C['drawn'].append(shading().show_backface_culling), (), 'WINDOW', 'POST_PIXEL')


def culling_kept(what):
    check(f"{what}: Backface Culling is on again and every redraw had it ({len(C['drawn'])} redraws)",
          shading().show_backface_culling and all(C['drawn']))
    check(f"{what}: no X-ray was left on", not shading().show_xray)


def point(p):
    _area, region = view3d()
    q = location_3d_to_region_2d(region, region.data, Vector(p))
    return int(region.x + q.x), int(region.y + q.y)


def click(prefix, where, before=None, **mods):
    """A click at the world point ``where()``."""
    key = {'shift': 'LEFT_SHIFT', 'ctrl': 'LEFT_CTRL'}

    def press():
        if before is not None:
            before()
        x, y = C[prefix] = point(where())
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
        for m in mods:
            ev(key[m], 'PRESS', **mods)
        ev('LEFTMOUSE', 'PRESS', x=x, y=y, **mods)

    def release():
        x, y = C[prefix]
        ev('LEFTMOUSE', 'RELEASE', x=x, y=y, **mods)
        for m in mods:
            ev(key[m], 'RELEASE')

    for f in (press, release):
        f.__name__ = f"s_{prefix}_{f.__name__}"
        step(f)


def checks(fn):
    fn.__name__ = f"s_check_{len(C)}_{id(fn)}"
    step(fn)


@step
def s_cull_on():
    shading().show_backface_culling = True


def redraw_on():
    C['drawn'].clear()


step(redraw_on)

for _dom in ('FACE', 'EDGE', 'VERT'):
    drag(f'on_{_dom}', before=(lambda d=_dom: set_mode(d)))

    def _all(d=_dom):
        got = selected(d)
        check(f"culling on, {d}: the marquee picks everything ({len(got)} of {len(everything(d))})",
              got == everything(d))
        culling_kept(f"marquee {d}")
    checks(_all)


def back_face(k=0):
    """Centre of the k-th face seen from its back, moved off the spots where two faces overlap on screen."""
    return [f for f in bm().faces if not facing(f)][k]


# --- clicks on back faces
for _k in range(3):
    click(f'face{_k}', lambda k=_k: back_face(k).calc_center_median(), before=lambda: set_mode('FACE'))

    def _face(k=_k):
        got, want = selected('FACE'), {back_face(k).index}
        check(f"a click picks the back face under the mouse ({sorted(got)} = {sorted(want)})", got == want)
        culling_kept("click on a face")
    checks(_face)

click('shift', lambda: back_face(0).calc_center_median(), shift=True)


@step
def s_check_shift():
    want = {back_face(0).index, back_face(2).index}
    check(f"Shift+click adds a back face ({sorted(selected('FACE'))})", selected('FACE') == want)


click('ctrl', lambda: back_face(2).calc_center_median(), ctrl=True)


@step
def s_check_ctrl():
    check(f"Ctrl+click takes a back face out ({sorted(selected('FACE'))})", selected('FACE') == {back_face(0).index})
    culling_kept("Shift / Ctrl clicks")


def low(dom):
    """The lowest element of the far corner: all its faces are seen from their back."""
    return min((el for el in seq(dom) if el.link_faces and not any(facing(f) for f in el.link_faces)),
               key=lambda el: sum(((v.co - EYE).length for v in ([el] if dom == 'VERT' else el.verts))) * -1)


def spot(dom):
    el = low(dom)
    return el.co if dom == 'VERT' else (el.verts[0].co + el.verts[1].co) / 2


def culled(dom, on):
    shading().show_backface_culling = on
    set_mode(dom)


for _dom in ('EDGE', 'VERT'):
    click(f'off_click_{_dom}', lambda d=_dom: spot(d), before=(lambda d=_dom: culled(d, False)))
    click(f'click_{_dom}', lambda d=_dom: spot(d),
          before=(lambda d=_dom: (C.__setitem__('off', selected(d)), culled(d, True))))

    def _one(d=_dom):
        check(f"a click at a {d} whose faces are all culled picks as with the culling off "
              f"({sorted(selected(d))} = {sorted(C['off'])})", selected(d) == C['off'] and len(C['off']) == 1)
        C['drawn'].clear()
    checks(_one)


# --- a marquee that doesn't select through: everything of the open box shows, also with the culling
def _not_through():
    prefs().select_through = False
    set_mode('FACE')


drag('blender_face', before=_not_through)


@step
def s_check_blender_face():
    C['blender'] = selected('FACE')
    culling_kept("marquee that doesn't select through")
    shading().show_backface_culling = False


drag('blender_off', before=lambda: set_mode('FACE'))


@step
def s_check_blender_off():
    got = selected('FACE')
    check(f"without selecting through: the same faces as with the culling off ({sorted(C['blender'])} = {sorted(got)})",
          C['blender'] == got and len(got) > 1)
    prefs().select_through = True
    shading().show_backface_culling = True
    C['drawn'].clear()


# --- a room: every wall faces inwards, the near ones are culled
@step
def s_room():
    with override():
        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.delete()
        bpy.ops.mesh.primitive_cube_add(size=2)
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.mesh.flip_normals()
    set_mode('FACE')


NEAR = Vector((1.0, 0.0, 0.0))
click('room', lambda: NEAR)


@step
def s_check_room():
    got = [tuple(round(x) for x in f.calc_center_median()) for f in bm().faces if f.select]
    check(f"a click in the room takes the nearest wall, though it is culled ({got})", got == [(1, 0, 0)])


# --- a double-click: two separate faces over each other, the near one seen from its back
FRONT = Vector((0.0, 0.0, 1.0))


@step
def s_two_faces():
    with override():
        b = bm()
        bmesh.ops.delete(b, geom=list(b.verts), context='VERTS')
        for z, size, flip in ((0.0, 4, False), (1.0, 1, True)):
            quad = [b.verts.new((x * size, y * size, z)) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            b.faces.new(quad[::-1] if flip else quad)
        b.normal_update()
        bmesh.update_edit_mesh(bpy.context.edit_object.data)
    set_mode('FACE')
    x, y = point(FRONT)
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)


@step
def s_double_click():
    with override():
        got = bpy.ops.allset.loop_pick('INVOKE_DEFAULT')     # the double-click's operator, at the mouse
    heights = [round(f.calc_center_median().z) for f in bm().faces if f.select]
    check(f"a double-click takes the near face's shell, though it is culled ({got}, heights {heights})", heights == [1])
    culling_kept("double-click")


# --- object mode: a plane seen from behind
@step
def s_plane():
    with override():
        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.delete()
        bpy.ops.mesh.primitive_plane_add(size=2, rotation=(3.14159265, 0, 0))
        bpy.ops.object.select_all(action='DESELECT')
    bpy.context.view_layer.objects.active = None


click('object', lambda: (0.3, 0.2, 0.0))


@step
def s_check_object():
    check("object mode: a click picks the plane seen from behind", len(bpy.context.selected_objects) == 1)
    with override():
        bpy.ops.object.select_all(action='DESELECT')


@step
def s_object_marquee():
    x, y = C['obj'] = point((0.3, 0.2, 0.0))
    ev('MOUSEMOVE', 'NOTHING', x=x - 15, y=y - 15)
    ev('LEFTMOUSE', 'PRESS', x=x - 15, y=y - 15)


@step
def s_object_marquee_move():
    x, y = C['obj']
    for k in (-10, 0, 10, 15):
        ev('MOUSEMOVE', 'NOTHING', x=x + k, y=y + k)


@step
def s_object_marquee_release():
    x, y = C['obj']
    ev('LEFTMOUSE', 'RELEASE', x=x + 15, y=y + 15)


@step
def s_check_object_marquee():
    check("object mode: a marquee inside the plane seen from behind picks it", len(bpy.context.selected_objects) == 1)
    culling_kept("object mode")
    bpy.types.SpaceView3D.draw_handler_remove(C['handle'], 'WINDOW')


run()
