"""#775 in a real UI, object mode: moving a view that looks through a camera (Alt+LMB tumble, Alt+MMB track, F, the
mouse wheel) is no undo step, like Maya's camera moves. Ctrl+Z after it takes back the edit made
before (a cube moved) and leaves the camera where the view put it; Shift+Z brings the edit back, the camera still
stays. An edit of the camera itself (moved like any object) is still taken back by Ctrl+Z, to where the view had put
it. Maya's Auto Key keys a keyed camera the view moves."""

import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import check, ev, run, setup, step, view3d, win  # noqa: E402

C = {}


def rv3d():
    return view3d()[0].spaces.active.region_3d


def cam():
    return bpy.data.objects[C["cam"]]


def cube():
    return bpy.data.objects[C["cube"]]


def note(key):
    C[key] = cam().matrix_world.copy()


def off(key):
    m = cam().matrix_world
    return (m.translation - C[key].translation).length + \
        (m.to_quaternion().rotation_difference(C[key].to_quaternion()).angle)


def nav(button, dx, dy=0):
    x, y = C["x"], C["y"]
    ev(button, 'PRESS', x=x, y=y, alt=True)
    for k in range(1, 5):
        ev('MOUSEMOVE', 'NOTHING', x=x + dx * k // 4, y=y + dy * k // 4, alt=True)
    ev(button, 'RELEASE', x=x + dx, y=y + dy, alt=True)
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)


def tap(key, **mods):
    ev(key, 'PRESS', x=C["x"], y=C["y"], **mods)
    ev(key, 'RELEASE', x=C["x"], y=C["y"], **mods)


def move_cube(x):
    cube().location.x = x
    bpy.ops.ed.undo_push(message="move cube")


@step
def s_setup():
    C["x"], C["y"] = setup()
    sc = bpy.context.scene
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    me = bpy.data.meshes.new("cube775")
    import bmesh
    b = bmesh.new()
    bmesh.ops.create_cube(b, size=2.0)
    b.to_mesh(me)
    b.free()
    ob = bpy.data.objects.new("cube775", me)
    sc.collection.objects.link(ob)
    C["cube"] = ob.name
    c = bpy.data.objects.new("cam775", bpy.data.cameras.new("cam775"))
    sc.collection.objects.link(c)
    c.location = (0.0, -12.0, 3.0)
    c.rotation_euler = (1.35, 0.0, 0.0)
    C["cam"] = c.name
    for o in sc.objects:
        o.select_set(o == c)
    bpy.context.view_layer.objects.active = c
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.allset.panel_look_through()
    bpy.ops.ed.undo_push(message="scene")


@step
def s_tumble():
    check(f"the view looks through the camera ({rv3d().view_perspective})", rv3d().view_perspective == 'CAMERA')
    move_cube(1.0)
    note("t0")
    nav('LEFTMOUSE', 80, 30)


@step
def s_tumble_undo():
    check(f"Alt+LMB tumble moved the camera ({off('t0'):.3f})", off('t0') > 0.01)
    check(f"the view still looks through the camera ({rv3d().view_perspective})",
          rv3d().view_perspective == 'CAMERA')
    note("t1")
    tap('Z', ctrl=True)


@step
def s_tumble_undone():
    check(f"Ctrl+Z after the tumble takes back the cube move ({cube().location.x:.2f})",
          abs(cube().location.x) < 1e-4)
    check(f"... and leaves the camera where the tumble put it ({off('t1'):.5f} off)", off('t1') < 1e-4)
    tap('Z', shift=True)


@step
def s_tumble_redone():
    check(f"Shift+Z brings the cube move back ({cube().location.x:.2f})", abs(cube().location.x - 1.0) < 1e-4)
    check(f"... the camera still stays ({off('t1'):.5f} off)", off('t1') < 1e-4)
    move_cube(2.0)
    note("m0")
    nav('MIDDLEMOUSE', 60, -40)


@step
def s_track_undo():
    check(f"Alt+MMB track moved the camera ({off('m0'):.3f})", off('m0') > 0.01)
    note("m1")
    tap('Z', ctrl=True)


@step
def s_track_undone():
    check(f"Ctrl+Z after the track takes back the cube move ({cube().location.x:.2f})",
          abs(cube().location.x - 1.0) < 1e-4)
    check(f"... and leaves the camera where the track put it ({off('m1'):.5f} off)", off('m1') < 1e-4)
    move_cube(3.0)
    for o in bpy.context.scene.objects:
        o.select_set(o == cube())
    bpy.context.view_layer.objects.active = cube()
    note("f0")
    tap('F')


@step
def s_frame_undo():
    check(f"F framed the cube with the camera ({off('f0'):.3f})", off('f0') > 0.01)
    note("f1")
    tap('Z', ctrl=True)


@step
def s_frame_undone():
    # the track's Ctrl+Z took the cube back to 1.0 and the move to 3.0 replaced the step it undid
    check(f"Ctrl+Z after F takes back the cube move ({cube().location.x:.2f})", abs(cube().location.x - 1.0) < 1e-4)
    check(f"... and leaves the camera where F put it ({off('f1'):.5f} off)", off('f1') < 1e-4)
    note("e0")
    cam().location.z += 2.0
    bpy.ops.ed.undo_push(message="move camera")
    tap('Z', ctrl=True)


@step
def s_edit_undone():
    check(f"an edit of the camera itself is still taken back by Ctrl+Z, to where F had put it ({off('e0'):.5f} off)",
          off('e0') < 1e-4)
    move_cube(4.0)
    note("w0")
    for _k in range(3):
        ev('WHEELUPMOUSE', 'PRESS', x=C["x"], y=C["y"])


@step
def s_wheel_undo():
    check(f"the mouse wheel moves the camera ({off('w0'):.3f})", off('w0') > 0.01)
    check(f"the view still looks through the camera ({rv3d().view_perspective})",
          rv3d().view_perspective == 'CAMERA')
    note("w1")
    tap('Z', ctrl=True)


@step
def s_wheel_undone():
    check(f"Ctrl+Z after the wheel takes back the cube move ({cube().location.x:.2f})",
          abs(cube().location.x - 1.0) < 1e-4)
    check(f"... and leaves the camera where the wheel put it ({off('w1'):.5f} off)", off('w1') < 1e-4)
    sc = bpy.context.scene
    sc.frame_set(1)
    cam().keyframe_insert("location")
    sc.frame_set(5)
    sc.allset_auto_key = True
    note("k0")
    nav('LEFTMOUSE', -60, 0)


@step
def s_autokey():
    if wait_once("autokey"):
        return
    from importlib import import_module
    from sim import MODULE
    compat = import_module(MODULE + ".compat")
    frames = sorted({k.co.x for fc in compat.id_fcurves(cam()) if fc.data_path == "location"
                     for k in fc.keyframe_points})
    check(f"Auto Key keys the keyed camera the tumble moved, at the current frame ({frames}, moved {off('k0'):.3f})",
          5.0 in frames and off('k0') > 0.01)
    bpy.context.scene.allset_auto_key = False


def wait_once(key):
    if C.get(key):
        return False
    C[key] = True
    from sim import _steps
    _steps.insert(0, s_autokey)
    return True


run()
