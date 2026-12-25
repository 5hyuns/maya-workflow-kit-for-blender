"""Object Mode clicks where two meshes overlap on screen pick like Maya.

Two cubes of size 1 seen from the front (camera 10 in front of the origin): "front" at the origin, "back" 3 behind it
and 0.5 to the side. Like Maya: a click where both are under the mouse picks the front one, a second click there keeps
the front one (no going through to the one behind), a click on the part of the back one that shows picks it, and with
the back one selected a click in the overlap picks the front one."""
import os
import sys

import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import check, ev, run, setup, step, view3d, win  # noqa: E402

C = {}
EYE = Vector((0.0, -10.0, 0.0))
OVERLAP = Vector((0.3, -0.5, 0.0))       # on the front cube's face, the back cube right behind it
BACK_ONLY = Vector((0.9, 2.5, 0.0))      # on the back cube's face, beside the front cube


def override():
    area, region = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=region, space_data=area.spaces.active)


def selected():
    return sorted(o.name for o in bpy.context.view_layer.objects if o.select_get())


def point(p):
    _area, region = view3d()
    q = location_3d_to_region_2d(region, region.data, p)
    return int(region.x + q.x), int(region.y + q.y)


@step
def s_setup():
    setup()
    with override():
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob)
        for name, at in (("front", (0.0, 0.0, 0.0)), ("back", (0.5, 3.0, 0.0))):
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=at)
            bpy.context.object.name = name
        for ob in bpy.context.view_layer.objects:
            ob.select_set(False)
        bpy.ops.wm.tool_set_by_id(name='builtin.select_box')
        rv3d = view3d()[1].data
        rv3d.view_perspective = 'PERSP'
        rv3d.view_location = (0, 0, 0)
        rv3d.view_rotation = (-EYE).to_track_quat('-Z', 'Z')
        rv3d.view_distance = EYE.length
        view3d()[0].spaces.active.shading.show_xray = False
    bpy.ops.allset.keymap_activate()


def click(name, where, before=None):
    def press():
        if before is not None:
            before()
        x, y = C[name] = point(where)
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
        ev('MOUSEMOVE', 'NOTHING', x=x + 1, y=y)
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
        ev('LEFTMOUSE', 'PRESS', x=x, y=y)

    def release():
        x, y = C[name]
        ev('LEFTMOUSE', 'RELEASE', x=x, y=y)

    def settle():
        C[name + "_sel"] = selected()

    for f in (press, release, settle):
        f.__name__ = f"s_{name}_{f.__name__}"
        step(f)


def clear():
    for ob in bpy.context.view_layer.objects:
        ob.select_set(False)


def pick_back():
    clear()
    back = bpy.data.objects["back"]
    back.select_set(True)
    bpy.context.view_layer.objects.active = back


click("overlap", OVERLAP, before=clear)
click("overlap_again", OVERLAP)
click("back_only", BACK_ONLY, before=clear)
click("overlap_back_picked", OVERLAP, before=pick_back)


@step
def s_check():
    check(f"a click in the overlap picks the front cube ({C['overlap_sel']})", C["overlap_sel"] == ["front"])
    check(f"a second click there keeps the front cube ({C['overlap_again_sel']})",
          C["overlap_again_sel"] == ["front"])
    check(f"a click on the back cube where it shows picks it ({C['back_only_sel']})", C["back_only_sel"] == ["back"])
    check(f"with the back cube selected, a click in the overlap picks the front cube ({C['overlap_back_picked_sel']})",
          C["overlap_back_picked_sel"] == ["front"])


run()
