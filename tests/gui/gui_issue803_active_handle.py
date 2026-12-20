"""#803, #804 in a real UI: the active handle of the manipulators.

UV Editor: the Move centre is a circle, the Scale centre a box and the Rotate tool a ring with a blue dot in it. The
active handle is yellow: the centre (Rotate: the ring) at first, then the U / V handle used last. A middle drag
beside the manipulator goes along the active handle, a click on a handle is enough to make it active, and another UV
selection makes the centre active again.

3D View: the active handle stays when something else is selected; with the preference Remember Active Handle After
Reselection off the centre is active again."""

import os
import sys
from importlib import import_module

import bmesh
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, load_maya_layout, run, screenshot, setup, step, view3d, win, window_pixels  # noqa: E402

GUI_TIMEOUT = 600
SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")
C = {}


def mod(name):
    return import_module(MODULE + name)


def um():
    return mod(".ui.uv_manipulator")


def uv_window():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            if a.type == 'IMAGE_EDITOR' and a.ui_type == 'UV':
                return w, a, next(r for r in a.regions if r.type == 'WINDOW')
    return None, None, None


def in_uv(fn):
    w, a, r = uv_window()
    with bpy.context.temp_override(window=w, area=a, region=r):
        return fn()


def frame():
    """(x, y, handle length) of the UV manipulator in window pixels."""
    def get():
        b = um().selected_uv_bounds(bpy.context)
        return (*um().center_px(bpy.context, b), um().length_px(bpy.context))
    x, y, length = in_uv(get)
    r = uv_window()[2]
    return r.x + x, r.y + y, length


def uvs():
    b = bmesh.from_edit_mesh(bpy.context.edit_object.data)
    lay = b.loops.layers.uv.active
    return [tuple(lp[lay].uv) for f in b.faces for lp in f.loops]


def pick(face):
    b = bmesh.from_edit_mesh(bpy.context.edit_object.data)
    for f in b.faces:
        f.select_set(f.index == face)
    b.select_flush_mode()
    bmesh.update_edit_mesh(bpy.context.edit_object.data)


def add(fn):
    step(fn)


def click_uv(name, u, v):
    """Click in the UV Editor at (u, v): another face's UVs are selected (UV Sync keeps a UV selection of its own, so
    it is changed the way a user does it)."""
    box = {}

    def at():
        r = uv_window()[2]
        x, y = r.view2d.view_to_region(u, v, clip=False)
        return int(r.x + x), int(r.y + y)

    pause()
    add(lambda: (box.update(key=in_uv(lambda: um().selected_uv_key(bpy.context))),
                 ev('MOUSEMOVE', 'NOTHING', x=at()[0], y=at()[1])))
    pause(1)
    add(lambda: ev('LEFTMOUSE', 'PRESS', x=at()[0], y=at()[1]))
    add(lambda: ev('LEFTMOUSE', 'RELEASE', x=at()[0], y=at()[1]))
    pause(2)
    add(lambda: check(f"{name}: the click selects other UVs",
                      in_uv(lambda: um().selected_uv_key(bpy.context)) not in (None, box["key"])))


def pause(n=3):
    for _ in range(n):
        add(lambda: None)


def park():
    """The mouse beside the manipulator, so that no handle is highlighted."""
    x, y, length = frame()
    ev('MOUSEMOVE', 'NOTHING', x=int(x - 1.6 * length), y=int(y - 1.2 * length))


def drag(button, at, vec, done, n=8):
    """Press ``button`` at ``at()`` (window px), move by ``vec`` in ``n`` ticks, release, then ``done(du, dv)`` with
    the largest UV change along each axis."""
    box = {}

    def aim():
        box["p"] = tuple(int(v) for v in at())
        ev('MOUSEMOVE', 'NOTHING', x=box["p"][0], y=box["p"][1])

    def press():
        box["uvs"] = uvs()
        ev(button, 'PRESS', x=box["p"][0], y=box["p"][1])

    def move(i):
        ev('MOUSEMOVE', 'NOTHING', x=box["p"][0] + vec[0] * i // n, y=box["p"][1] + vec[1] * i // n)

    def end():
        now = uvs()
        done(*(max(abs(a[k] - b[k]) for a, b in zip(now, box["uvs"])) for k in (0, 1)))

    pause()
    add(aim)
    pause(1)
    add(press)
    for i in range(1, n + 1):
        add(lambda i=i: move(i))
    add(lambda: ev(button, 'RELEASE', x=box["p"][0] + vec[0], y=box["p"][1] + vec[1]))
    pause(2)
    add(end)


def on_handle(du, dv):
    """A point of the manipulator, in handle lengths from its centre."""
    def at():
        x, y, length = frame()
        return x + du * length, y + dv * length
    return at


beside = on_handle(1.5, -0.9)


def middle(name, axis):
    """A middle drag beside the manipulator changes the UVs along ``axis`` ('U' / 'V') or both ('UV')."""
    def done(du, dv):
        on_u, on_v = du > 1e-3, dv > 1e-3
        check(f"{name}: a middle drag beside the manipulator goes along {axis} ({du:.4f}, {dv:.4f})",
              (on_u, on_v) == ('U' in axis, 'V' in axis) and ('U' in axis or du < 1e-6) and ('V' in axis or dv < 1e-6))
    drag('MIDDLEMOUSE', beside, (45, 40), done)


def colour_near(a, x, y, test, reach=3):
    x, y = round(x), round(y)
    return any(test(*a[yy, xx]) for yy in range(y - reach, y + reach + 1) for xx in range(x - reach, x + reach + 1))


def yellow(r, g, b):
    return r > 180 and g > 180 and b < 110


def blue(r, g, b):
    return b > 150 and b > r + 60


def looks(name, want):
    """``want`` = {label: (du, dv, yellow or not)}: which handles are drawn in yellow, read from the window."""
    pause(1)
    add(park)
    pause(2)

    def fn():
        a = window_pixels(rgb=True)
        x, y, length = frame()
        got = {k: colour_near(a, x + du * length, y + dv * length, yellow) for k, (du, dv, _w) in want.items()}
        check(f"{name}: yellow = {[k for k, w in want.items() if w[2]]} ({got})",
              got == {k: w[2] for k, w in want.items()})
        if SHOTS:
            screenshot(os.path.join(SHOTS, "gui_issue803_" + name.replace(" ", "_") + ".png"))
    add(fn)


def handles(active):
    c = um().CENTER
    return {'U': (0.5, 0.0, active == 'U'), 'V': (0.0, 0.5, active == 'V'), 'UV': (c, 0.0, active == 'UV')}


def tool(idname):
    pause(1)
    add(lambda: in_uv(lambda: bpy.ops.wm.tool_set_by_id(name=idname, space_type='IMAGE_EDITOR')))
    pause(2)


# --- UV Editor ----------------------------------------------------------------------------------------------------

@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_grid():
    area, r = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=r):
        bpy.ops.mesh.primitive_grid_add(x_subdivisions=4, y_subdivisions=4, size=2.0)
        C["grid"] = bpy.context.active_object.name
        bpy.ops.object.mode_set(mode='EDIT')
    C["ws"] = mod(".switch").append_workspace(win(), "UV Editing")


pause(2)


@step
def s_frame():
    w, _a, _r = uv_window()
    check("a UV Editor", w is not None)
    in_uv(lambda: bpy.ops.image.view_all(fit_view=True))
    ts = bpy.context.scene.tool_settings
    ts.use_uv_select_sync = True
    ts.mesh_select_mode = (False, False, True)
    ts.use_snap_uv = False
    pick(5)
    mod(".operators.uv_manip_drag").ACTIVE.clear()


tool("builtin.move")
drag('LEFTMOUSE', on_handle(0.0, 0.0), (20, 15), lambda du, dv: None)      # the first drag of a session is cut short
looks("move start", handles('UV'))
middle("move start", 'UV')
drag('LEFTMOUSE', on_handle(0.6, 0.0), (40, 0), lambda du, dv: check(
    f"the U arrow moves along U ({du:.4f}, {dv:.4f})", du > 1e-3 and dv < 1e-6))
looks("move U", handles('U'))
middle("move U", 'U')
middle("move U again", 'U')
drag('LEFTMOUSE', on_handle(0.0, 0.6), (0, 0), lambda du, dv: check(
    f"a click on the V arrow moves nothing ({du:.4f}, {dv:.4f})", du < 1e-6 and dv < 1e-6), n=1)
looks("move V clicked", handles('V'))
middle("move V clicked", 'V')
click_uv("move reselected", 0.06, 0.94)
looks("move reselected", handles('UV'))
middle("move reselected", 'UV')

tool("builtin.scale")
looks("scale start", handles('UV'))
middle("scale start", 'UV')
drag('LEFTMOUSE', on_handle(0.0, 0.6), (0, 30), lambda du, dv: check(
    f"the V handle scales along V ({du:.4f}, {dv:.4f})", dv > 1e-3 and du < 1e-6))
looks("scale V", handles('V'))
middle("scale V", 'V')
tool("builtin.move")
looks("move after scale", handles('UV'))
tool("builtin.scale")
click_uv("scale reselected", 0.06, 0.4)
looks("scale reselected", handles('UV'))
middle("scale reselected", 'UV')

tool("builtin.rotate")
looks("rotate", {'ring': (0.0, 1.0, True), 'dot': (0.0, 0.0, False)})


@step
def s_dot():
    x, y, _length = frame()
    check("rotate: a blue dot at the centre", colour_near(window_pixels(rgb=True), x, y, blue, reach=1))


# --- 3D View ------------------------------------------------------------------------------------------------------

def prefs():
    return mod(".preferences").get()


def in_view(fn):
    area, r = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=r):
        return fn()


def select(name):
    for o in bpy.context.view_layer.objects:
        o.select_set(o.name == name)
    bpy.context.view_layer.objects.active = bpy.data.objects[name]


def active():
    return mod(".operators.manip").HANDLES.get('TRANSLATE')


@step
def s_objects():
    bpy.ops.object.mode_set(mode='OBJECT')
    win().workspace = next(w for w in bpy.data.workspaces if w != C["ws"] and any(
        a.type == 'VIEW_3D' for s in w.screens for a in s.areas))


pause(3)


@step
def s_cubes():
    def make():
        for n, x in (("a", 0.0), ("b", 3.0)):
            bpy.ops.mesh.primitive_cube_add(location=(x, 0.0, 0.0))
            bpy.context.active_object.name = n
        bpy.data.objects[C["grid"]].hide_set(True)
        select("a")
        bpy.ops.view3d.view_selected()
        bpy.ops.wm.tool_set_by_id(name="builtin.move")
    in_view(make)
    mod(".operators.manip").HANDLES.clear()


pause(4)


def x_drag():
    """Drag the X arrow of the selected cube's Move manipulator."""
    box = {}

    def aim():
        _area, r = view3d()
        o = bpy.context.active_object.matrix_world.translation
        p0, p1 = (location_3d_to_region_2d(r, r.data, v) for v in (o, o + Vector((0.1, 0.0, 0.0))))
        pr = bpy.context.preferences
        box["d"] = d = (p1 - p0).normalized()
        p = p0 + d * pr.view.gizmo_size * pr.system.ui_scale * 0.75
        box["p"] = int(r.x + p.x), int(r.y + p.y)
        ev('MOUSEMOVE', 'NOTHING', x=box["p"][0], y=box["p"][1])
        ev('MOUSEMOVE', 'NOTHING', x=box["p"][0] + 1, y=box["p"][1])

    def move(i):
        ev('MOUSEMOVE', 'NOTHING', x=box["p"][0] + int(box["d"].x * 8 * i), y=box["p"][1] + int(box["d"].y * 8 * i))

    pause(2)
    add(aim)
    pause(1)
    add(lambda: ev('LEFTMOUSE', 'PRESS', x=box["p"][0], y=box["p"][1]))
    for i in range(1, 6):
        add(lambda i=i: move(i))
    add(lambda: ev('LEFTMOUSE', 'RELEASE'))
    pause(2)
    add(lambda: check(f"3D: the X arrow is the active handle ({active()})",
                      bool(active()) and tuple(active()["constraint_axis"]) == (True, False, False)))


def view_middle(name, along_x):
    box = {}

    def press():
        _area, r = view3d()
        box["p"] = r.x + r.width // 4, r.y + r.height // 3
        box["loc"] = bpy.context.active_object.location.copy()
        ev('MOUSEMOVE', 'NOTHING', x=box["p"][0], y=box["p"][1])
        ev('MIDDLEMOUSE', 'PRESS', x=box["p"][0], y=box["p"][1])

    def done():
        d = bpy.context.active_object.location - box["loc"]
        off = max(abs(d.y), abs(d.z))
        check(f"{name} ({tuple(round(v, 3) for v in d)})",
              d.length > 0.02 and (off < 1e-5 if along_x else off > 1e-3))

    pause(2)
    add(press)
    for i in range(1, 9):
        add(lambda i=i: ev('MOUSEMOVE', 'NOTHING', x=box["p"][0] + 10 * i, y=box["p"][1] + 8 * i))
    add(lambda: ev('MIDDLEMOUSE', 'RELEASE'))
    pause(2)
    add(done)


add(lambda: check("3D: Remember Active Handle After Reselection is on at first", prefs().manip_remember_handle))
x_drag()
add(lambda: select("b"))
view_middle("3D, remembered: another object selected, the middle drag still goes along X", True)
add(lambda: setattr(prefs(), "manip_remember_handle", False))
x_drag()
view_middle("3D, not remembered: the same selection, the middle drag goes along X", True)
add(lambda: select("a"))
pause(2)
add(lambda: check(f"3D, not remembered: another object selected, the centre is active ({active()})", not active()))
view_middle("3D, not remembered: the middle drag moves freely", False)


def vertex_mode():
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.context.scene.tool_settings.mesh_select_mode = (True, False, False)
    pick_vert(0)


def pick_vert(i):
    b = bmesh.from_edit_mesh(bpy.context.edit_object.data)
    for v in b.verts:
        v.select_set(v.index == i)
    b.select_flush_mode()
    bmesh.update_edit_mesh(bpy.context.edit_object.data)


add(lambda: in_view(vertex_mode))
pause(2)
add(lambda: mod(".operators.manip").HANDLES.update(
    TRANSLATE={"constraint_axis": (True, False, False), "orient_type": 'GLOBAL'}))
add(lambda: view3d()[0].tag_redraw())
pause(2)
add(lambda: check("3D, not remembered: the same vertex keeps the handle", bool(active())))
add(lambda: pick_vert(3))
pause(2)
add(lambda: check(f"3D, not remembered: another vertex, the centre is active ({active()})", not active()))
add(lambda: setattr(prefs(), "manip_remember_handle", True))

run()
