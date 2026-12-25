"""The Maya tumble: Alt+LMB turns the view 0.4 degrees per pixel sideways and 0.6 degrees per pixel up / down (per
UI-scaled pixel, at Blender's default turntable sensitivity), around the center of interest, whatever the entry:
Alt+LMB, Shift held during it (one axis), Alt+Shift+LMB, the Tumble Tool, a view that looks through a camera (the
camera turns). Esc puts the view back; a top view does not tumble; Orbit Around Selection turns around the selection.
Each check prints the degrees per 100 px it saw."""

import math
import os
import sys
from importlib import import_module

import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Euler, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, load_maya_layout, run, setup, step, win  # noqa: E402

C = {}
DRAG = 100           # px of each drag, in 10 moves
SIDE, UP = 0.4, 0.6  # degrees per pixel of the tumble at Blender's default turntable sensitivity


def view():
    return import_module(MODULE + ".ui.status_line").main_view3d(win().screen)


def rv3d():
    return view()[1].data


def centre():
    _a, r = view()
    return r.x + r.width // 2, r.y + r.height // 2


def scale():
    return bpy.context.preferences.system.ui_scale or 1.0


def per100(rate_deg):
    """Degrees a 100 px drag should turn, at this UI scale."""
    return rate_deg * DRAG / scale()


def running(idname):
    return any(o.bl_idname == idname for o in win().modal_operators)


def nothing_running():
    return not any(o.bl_idname.startswith(("ALLSET_OT_tumble", "ALLSET_OT_view_axis_lock", "VIEW3D_OT_rotate"))
                   for o in win().modal_operators)


def aim(q):
    """(elevation, heading) in radians of the direction a view / camera rotation ``q`` looks along."""
    d = q @ Vector((0.0, 0.0, -1.0))
    return Vector((math.asin(max(-1.0, min(1.0, d.z))), 0.0, math.atan2(d.y, d.x)))


def euler():
    """.x = elevation, .z = heading of the view (a tilt changes .x only, a turn .z only)."""
    return aim(rv3d().view_rotation)


def keep(name):
    C[name] = (euler(), rv3d().view_location.copy(), rv3d().view_rotation.copy())


def start_view(persp='PERSP'):
    r = rv3d()
    r.view_perspective = persp
    r.view_rotation = Euler((1.1, 0.0, 0.8)).to_quaternion()
    r.view_location = Vector((0.0, 0.0, 0.0))
    r.view_distance = 15.0


def drag(button='LEFTMOUSE', dx=1, dy=0, alt=True, shift=False, press=True, release=True, n=10):
    """Steps: (Alt) press the button at the centre of the view, move DRAG px in n moves from the press (or on from
    where the last drag's moves left the mouse), (release). Positions are taken when the steps run."""
    def at(i):
        x0, y0 = C["press"]
        return x0 + dx * DRAG * i // n, y0 + dy * DRAG * i // n
    fns = []
    if press:
        def down():
            C["press"] = centre()
            x, y = C["press"]
            ev('MOUSEMOVE', 'NOTHING', x=x, y=y, alt=alt, shift=shift)
            if alt:
                ev('LEFT_ALT', 'PRESS', x=x, y=y, alt=True, shift=shift)
        fns.append(down)
        fns.append(lambda: ev(button, 'PRESS', x=C["press"][0], y=C["press"][1], alt=alt, shift=shift))
    else:
        fns.append(lambda: C.__setitem__("press", tuple(C["mouse"])))
    for i in range(1, n + 1):
        def move(i=i):
            C["mouse"] = at(i)
            ev('MOUSEMOVE', 'NOTHING', x=C["mouse"][0], y=C["mouse"][1], alt=alt, shift=shift)
        fns.append(move)
    if release:
        fns.append(lambda: let_go(button, alt))
    for fn in fns:
        step(fn)


def let_go(button='LEFTMOUSE', alt=True):
    x, y = C["mouse"]
    ev(button, 'RELEASE', x=x, y=y, alt=alt)
    if alt:
        ev('LEFT_ALT', 'RELEASE', x=x, y=y, alt=False)


def deg(a):
    return math.degrees(abs(a))


def near(got, want, tol=0.01):
    return abs(got - want) <= tol * want


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_prefs():
    bpy.ops.allset.keymap_activate()
    prefs = import_module(MODULE + ".preferences").get()
    check("Snap Tumble to Axis Views is off", prefs.tumble_snap is False)
    check("Blender's turntable sensitivity is its default 0.4 degrees",
          abs(math.degrees(bpy.context.preferences.inputs.view_rotate_sensitivity_turntable) - 0.4) < 1e-4)
    print("GUI ui_scale", scale(), flush=True)
    start_view()
    keep("a")


# --- A: Alt+LMB sideways / up -------------------------------------------------------------------------------------
drag(dx=1, dy=0, release=False)


@step
def s_a_running():
    check("Alt+LMB runs the kit's tumble", running('ALLSET_OT_tumble_drag'))


step(lambda: let_go())
step(lambda: None)


@step
def s_a_side():
    a, b = C["a"][0], euler()
    got = deg(b.z - a.z)
    check(f"Alt+LMB 100 px sideways turns the view {got:.2f} degrees (want {per100(SIDE):.2f})",
          near(got, per100(SIDE)))
    check(f"and does not tilt it ({deg(b.x - a.x):.4f})", deg(b.x - a.x) < 1e-3)
    check("around the center of interest (the view centre stays)", (rv3d().view_location - C["a"][1]).length < 1e-6)
    check("nothing left running", nothing_running())
    start_view()
    keep("b")


drag(dx=0, dy=1)


@step
def s_b_up():
    a, b = C["b"][0], euler()
    got = deg(b.x - a.x)
    check(f"Alt+LMB 100 px up tilts the view {got:.2f} degrees (want {per100(UP):.2f})", near(got, per100(UP)))
    check(f"and does not turn it around ({deg(b.z - a.z):.4f})", deg(b.z - a.z) < 1e-3)
    C["up_sign"] = 1.0 if b.x > a.x else -1.0
    print("GUI up drag tilts the view", "up" if b.x > a.x else "down", flush=True)
    start_view()
    keep("c")


# --- C: Shift in the middle of the drag: one axis, at the same rates --------------------------------------------
drag(dx=1, dy=0, release=False, n=2)


@step
def s_c_shift():
    x, y = C["mouse"]
    ev('LEFT_SHIFT', 'PRESS', x=x, y=y, alt=True, shift=True)


@step
def s_c_keep():
    check("Shift during the tumble: the tumble goes on (one axis)", running('ALLSET_OT_tumble_drag'))
    keep("c2")


drag(dx=0, dy=1, shift=True, press=False, release=False)


@step
def s_c_axis():
    a, b = C["c2"][0], euler()
    got = deg(b.x - a.x)
    check(f"after Shift, 100 px up tilts the view {got:.2f} degrees (want {per100(UP):.2f})", near(got, per100(UP)))
    check(f"and does not turn it around ({deg(b.z - a.z):.5f})", deg(b.z - a.z) < 1e-4)
    keep("c3")
    x, y = C["mouse"]
    ev('LEFT_SHIFT', 'RELEASE', x=x, y=y, alt=True)


drag(dx=1, dy=0, press=False)


@step
def s_c_free():
    a, b = C["c3"][0], euler()
    got = deg(b.z - a.z)
    check(f"Shift let go: 100 px sideways turns the view freely {got:.2f} degrees (want {per100(SIDE):.2f})",
          near(got, per100(SIDE)))
    check("nothing left running", nothing_running())
    start_view()
    keep("d")


# --- D: Alt+Shift+LMB: one axis from the press ------------------------------------------------------------------
drag(dx=0, dy=1, shift=True, release=False)


@step
def s_d_axis():
    a, b = C["d"][0], euler()
    got = deg(b.x - a.x)
    check("Alt+Shift+LMB runs the kit's tumble", running('ALLSET_OT_tumble_drag'))
    check(f"Alt+Shift+LMB 100 px up tilts the view {got:.2f} degrees (want {per100(UP):.2f})", near(got, per100(UP)))
    check(f"and does not turn it around ({deg(b.z - a.z):.5f})", deg(b.z - a.z) < 1e-4)
    x, y = C["mouse"]
    ev('LEFTMOUSE', 'RELEASE', x=x, y=y, alt=True, shift=True)
    ev('LEFT_SHIFT', 'RELEASE', x=x, y=y, alt=True)
    ev('LEFT_ALT', 'RELEASE', x=x, y=y, alt=False)


@step
def s_d_done():
    check("nothing left running", nothing_running())
    start_view()
    keep("e")


# --- E: Esc puts the view back --------------------------------------------------------------------------------
drag(dx=1, dy=1, release=False)


@step
def s_e_esc():
    x, y = C["mouse"]
    ev('ESC', 'PRESS', x=x, y=y, alt=True)


@step
def s_e_back():
    x, y = C["mouse"]
    ev('ESC', 'RELEASE', x=x, y=y, alt=True)
    ev('LEFTMOUSE', 'RELEASE', x=x, y=y, alt=True)
    ev('LEFT_ALT', 'RELEASE', x=x, y=y, alt=False)
    a, b = C["e"][2], rv3d().view_rotation
    check("Esc puts the view back where the drag began", a.rotation_difference(b).angle < 1e-5)


@step
def s_e_done():
    check("nothing left running", nothing_running())
    r = rv3d()
    r.view_perspective = 'ORTHO'
    with bpy.context.temp_override(window=win(), area=view()[0], region=view()[1]):
        bpy.ops.view3d.view_axis(type='TOP')
    keep("f")


# --- F: a top view does not tumble (ortho lock) ----------------------------------------------------------------
drag(dx=1, dy=1)


@step
def s_f_top():
    check("Alt+LMB in the top view does not tumble it",
          C["f"][2].rotation_difference(rv3d().view_rotation).angle < 1e-6)
    start_view()
    # G: Orbit Around Selection (Blender's preference, read): the selection keeps its place on screen
    bpy.ops.object.select_all(action='DESELECT')
    ob = bpy.data.objects.get("pCube1")
    if ob is None:
        bpy.ops.mesh.primitive_cube_add(location=(3.0, 1.0, 0.5))
        ob = bpy.context.active_object
        ob.name = "pCube1"
    ob.location = (3.0, 1.0, 0.5)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.context.preferences.inputs.use_rotate_around_active = True


@step
def s_g_ref():          # the view matrix is new after a redraw
    C["g"] = location_3d_to_region_2d(view()[1], rv3d(), bpy.data.objects["pCube1"].matrix_world.translation)


drag(dx=1, dy=1)


@step
def s_g_redrawn():
    pass


@step
def s_g_orbit():
    ob = bpy.data.objects["pCube1"]
    now = location_3d_to_region_2d(view()[1], rv3d(), ob.matrix_world.translation)
    check(f"Orbit Around Selection: the selected cube stays where it was on screen ({C['g']} -> {now})",
          C["g"] is not None and now is not None and (now - C["g"]).length < 1.0)
    bpy.context.preferences.inputs.use_rotate_around_active = False
    # H: through a camera the camera turns, at the same rates
    cam_data = bpy.data.cameras.new("tumbleCam")
    cam = bpy.data.objects.new("tumbleCam", cam_data)
    bpy.context.scene.collection.objects.link(cam)
    cam.location = (10.0, -10.0, 6.0)
    cam.rotation_euler = (1.1, 0.0, 0.8)
    bpy.context.view_layer.update()
    space = view()[0].spaces.active
    space.use_local_camera = False
    bpy.context.scene.camera = cam
    rv3d().view_perspective = 'CAMERA'
    rv3d().view_location = cam.location + cam.matrix_world.to_quaternion() @ Vector((0, 0, -10.0))
    rv3d().view_distance = 10.0
    C["h"] = aim(cam.matrix_world.to_quaternion())


drag(dx=0, dy=1)


@step
def s_h_cam_up():
    cam = bpy.data.objects["tumbleCam"]
    a, b = C["h"], aim(cam.matrix_world.to_quaternion())
    got = deg(b.x - a.x)
    check("the camera tilts the same way as the view", (b.x - a.x) * C["up_sign"] > 0)
    check(f"through a camera, 100 px up tilts the camera {got:.2f} degrees (want {per100(UP):.2f})",
          near(got, per100(UP)))
    check(f"and does not turn it around ({deg(b.z - a.z):.4f})", deg(b.z - a.z) < 1e-3)
    check("the view still looks through the camera", rv3d().view_perspective == 'CAMERA')
    C["h2"] = b


drag(dx=1, dy=0)


@step
def s_h_cam_side():
    cam = bpy.data.objects["tumbleCam"]
    a, b = C["h2"], aim(cam.matrix_world.to_quaternion())
    got = deg(b.z - a.z)
    check(f"through a camera, 100 px sideways turns the camera {got:.2f} degrees (want {per100(SIDE):.2f})",
          near(got, per100(SIDE)))
    rv3d().view_perspective = 'PERSP'
    start_view()
    keep("i")
    # I: the Tumble Tool (LMB drag without Alt)
    area, region = view()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.wm.tool_set_by_id(name="allset.tumble_tool")


drag(dx=0, dy=1, alt=False)


@step
def s_i_tool():
    a, b = C["i"][0], euler()
    got = deg(b.x - a.x)
    check(f"the Tumble Tool: 100 px up tilts the view {got:.2f} degrees (want {per100(UP):.2f})",
          near(got, per100(UP)))
    area, region = view()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.wm.tool_set_by_id(name="builtin.select_box")
    check("nothing left running", nothing_running())


run()
