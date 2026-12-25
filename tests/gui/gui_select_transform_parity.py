"""Selection, Move manipulator and view navigation results like Maya, with real mouse / key events in the Maya layout.

- Clicks (object mode): an empty click clears the selection, a click replaces it; Shift toggles, Ctrl removes,
  Ctrl+Shift adds (and makes the clicked object the lead); a modified click on empty space keeps the selection.
- Clicks (component mode): an empty click clears the components and stays in component mode; Shift toggles a face,
  Ctrl removes it, Ctrl+Shift adds it.
- Object marquee: a box over part of an object (its left half, a thin strip, a patch inside one face) picks it.
- Move manipulator: an axis handle drag keeps the point of the axis under the mouse (the point of the axis line
  nearest the view ray), also for a drag across the axis; the centre handle moves in the view plane through the
  pivot; a locked Translate X stays where it is on an X handle drag and on a centre drag, the other axes move.
- D held + an X handle drag moves the pivot by the same amount, the mesh stays.
- A middle drag away from the manipulator with the X handle active moves along X by the mouse offset along X as
  the view shows it, at the size of the view plane through the pivot.
- Alt+MMB track: the point at the camera's centre of interest follows the mouse.
- Undo: a click selection is one undo step; Ctrl+D then a Move drag are two (the move, then the copy).
"""
GUI_TIMEOUT = 400

import math
import os
import sys
from importlib import import_module

import bmesh
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d, region_2d_to_location_3d, region_2d_to_origin_3d, \
    region_2d_to_vector_3d
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, load_maya_layout, run, scale, setup, step, view3d, win  # noqa: E402

C = {}
STEPS = 8


def mod(name):
    return import_module(f"{MODULE}.{name}")


def k():
    return mod("operators.units").maya_unit()


def redraw():
    for a in win().screen.areas:
        a.tag_redraw()


def in_3d(fn):
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region, space_data=area.spaces.active):
        return fn()


def screen(world):
    _area, region = view3d()
    p = location_3d_to_region_2d(region, region.data, world)
    return Vector((region.x + p.x, region.y + p.y))


def px_world(at):
    _area, region = view3d()
    p = location_3d_to_region_2d(region, region.data, at)
    w = region_2d_to_location_3d(region, region.data, p + Vector((1, 0)), at)
    return (w - at).length


def handle_point(c, direction, frac):
    length = mod("ui.manipulator").ARROW_PX * bpy.context.preferences.view.gizmo_size / 75.0 * scale()
    return screen(c + Vector(direction) * length * frac * px_world(c))


def axis_param(win_xy, center, axis):
    """Parameter along ``axis`` of the axis line's point nearest the view ray under window point ``win_xy``
    (an independent model of the Maya axis handle)."""
    _area, region = view3d()
    p = (win_xy[0] - region.x, win_xy[1] - region.y)
    o = region_2d_to_origin_3d(region, region.data, p)
    d = region_2d_to_vector_3d(region, region.data, p).normalized()
    w = center - o
    b = axis.dot(d)
    return (b * d.dot(w) - axis.dot(w)) / (1.0 - b * b)


def plane_point(win_xy, center):
    _area, region = view3d()
    return region_2d_to_location_3d(region, region.data, (win_xy[0] - region.x, win_xy[1] - region.y), center)


def objs():
    return bpy.data.objects


def selected():
    return sorted(o.name for o in bpy.context.view_layer.objects if o.select_get())


def object_mode():
    if bpy.context.object and bpy.context.object.mode != 'OBJECT':
        in_3d(lambda: bpy.ops.object.mode_set(mode='OBJECT'))


def select_only(*names):
    object_mode()
    for o in bpy.context.view_layer.objects:
        o.select_set(o.name in names)
    bpy.context.view_layer.objects.active = objs()[names[-1]] if names else None
    bpy.context.view_layer.update()
    redraw()


def look(eye):
    """The main view looking from ``eye`` (Maya units) at the origin, perspective."""
    _area, region = view3d()
    rv = region.data
    rv.view_perspective = 'PERSP'
    e = Vector(eye) * k()
    rv.view_location = (0, 0, 0)
    rv.view_rotation = (-e).to_track_quat('-Z', 'Y')
    rv.view_distance = e.length
    redraw()


def tool(idname):
    in_3d(lambda: bpy.ops.wm.tool_set_by_id(name=idname))


MODS = {"": (), "shift": ("shift",), "ctrl": ("ctrl",), "ctrl+shift": ("ctrl", "shift")}
MOD_KEYS = {"shift": 'LEFT_SHIFT', "ctrl": 'LEFT_CTRL'}


def click_steps(where, mods=""):
    """A click at window point ``where()`` with modifier keys held (each its own tick)."""
    held = MODS[mods]
    kw = {m: True for m in held}

    def aim():
        x, y = C["click"] = tuple(int(v) for v in where())
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)

    def press():
        x, y = C["click"]
        for m in held:
            ev(MOD_KEYS[m], 'PRESS', x=x, y=y, **kw)
        ev('LEFTMOUSE', 'PRESS', x=x, y=y, **kw)

    def release():
        x, y = C["click"]
        ev('LEFTMOUSE', 'RELEASE', x=x, y=y, **kw)
        for m in held:
            ev(MOD_KEYS[m], 'RELEASE', x=x, y=y)
    for fn in (aim, press, release):
        step(fn)


def drag_steps(a_of, b_of, button='LEFTMOUSE', alt=False, keys=()):
    """A drag from window point ``a_of()`` to ``b_of()`` in STEPS moves; ``keys`` held around it."""
    kw = {"alt": True} if alt else {}

    def aim():
        C["a"] = Vector(a_of())
        C["b"] = Vector(b_of())
        x, y = int(C["a"].x), int(C["a"].y)
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
        ev('MOUSEMOVE', 'NOTHING', x=x + 1, y=y)
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)

    def press():
        x, y = int(C["a"].x), int(C["a"].y)
        for key in keys:
            ev(key, 'PRESS', x=x, y=y)
        if alt:
            ev('LEFT_ALT', 'PRESS', x=x, y=y, alt=True)
        ev(button, 'PRESS', x=x, y=y, **kw)

    def mover(i):
        def move():
            q = C["a"] + (C["b"] - C["a"]) * (i / STEPS)
            ev('MOUSEMOVE', 'NOTHING', x=int(q.x), y=int(q.y), **kw)
        return move

    def release():
        x, y = int(C["b"].x), int(C["b"].y)
        ev(button, 'RELEASE', x=x, y=y, **kw)
        if alt:
            ev('LEFT_ALT', 'RELEASE', x=x, y=y)
        for key in keys:
            ev(key, 'RELEASE', x=x, y=y)
    for fn in (aim, press, *[mover(i) for i in range(1, STEPS + 1)], release):
        step(fn)


# --- scene ---------------------------------------------------------------------------------------------------------

@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_scene():
    bpy.ops.allset.keymap_activate()
    for _ in range(2):
        in_3d(lambda: bpy.ops.allset.create(kind='CUBE'))
    objs()["pCube1"].location = (-2 * k(), 0, 0)
    objs()["pCube2"].location = (2 * k(), 0, 0)
    look((0, -12, 6))
    tool("builtin.select_box")
    select_only()


def top(name):
    def at():
        ob = objs()[name]
        return screen(ob.matrix_world.translation + Vector((0, 0, ob.dimensions.z / 2)))
    return at


def empty():
    return screen(Vector((0, -3.5 * k(), -0.2 * k())))


# --- object clicks ---------------------------------------------------------------------------------------------------

CLICKS = [
    # (label, selection before, click target, mods, selection after, lead after)
    ("empty click clears", ("pCube1",), "empty", "", [], None),
    ("plain click replaces", ("pCube1",), "pCube2", "", ["pCube2"], "pCube2"),
    ("Shift adds an unselected object", ("pCube1",), "pCube2", "shift", ["pCube1", "pCube2"], "pCube2"),
    ("Shift removes a selected one", ("pCube1", "pCube2"), "pCube1", "shift", ["pCube2"], None),
    ("Shift on the only selected object leaves nothing", ("pCube1",), "pCube1", "shift", [], None),
    ("Ctrl removes", ("pCube1", "pCube2"), "pCube1", "ctrl", ["pCube2"], None),
    ("Ctrl on an unselected object changes nothing", ("pCube1",), "pCube2", "ctrl", ["pCube1"], None),
    ("Ctrl+Shift on a selected object keeps it and makes it the lead", ("pCube2", "pCube1"), "pCube2", "ctrl+shift", ["pCube1", "pCube2"], "pCube2"),
    ("Ctrl+Shift adds", ("pCube1",), "pCube2", "ctrl+shift", ["pCube1", "pCube2"], "pCube2"),
    ("Shift on empty space keeps the selection", ("pCube1",), "empty", "shift", ["pCube1"], None),
    ("Ctrl on empty space keeps the selection", ("pCube1",), "empty", "ctrl", ["pCube1"], None),
    ("Ctrl+Shift on empty space keeps the selection", ("pCube1",), "empty", "ctrl+shift", ["pCube1"], None),
]


def add_click(label, before, target, mods, after, lead):
    step(lambda: select_only(*before))
    click_steps(empty if target == "empty" else top(target), mods)

    def verify():
        active = bpy.context.view_layer.objects.active
        ok = selected() == after and (lead is None or (active is not None and active.name == lead))
        check(f"click: {label} ({selected()}, lead {active.name if active else None})", ok)
    step(verify)


for _c in CLICKS:
    add_click(*_c)


# --- component clicks ------------------------------------------------------------------------------------------------

def faces():
    ob = bpy.context.edit_object
    return sorted(f.index for f in bmesh.from_edit_mesh(ob.data).faces if f.select) if ob else None


def face_index(normal):
    ob = objs()["pCube1"]
    return max(range(len(ob.data.polygons)), key=lambda i: ob.data.polygons[i].normal.dot(Vector(normal)))


def face_mode(*normals):
    def prep():
        select_only("pCube1")
        C["f_top"], C["f_front"] = face_index((0, 0, 1)), face_index((0, -1, 0))
        in_3d(lambda: bpy.ops.object.mode_set(mode='EDIT'))
        bpy.context.scene.tool_settings.mesh_select_mode = (False, False, True)
        bm = bmesh.from_edit_mesh(bpy.context.edit_object.data)
        want = {face_index(n) for n in normals}
        for f in bm.faces:
            f.select_set(f.index in want)
        bmesh.update_edit_mesh(bpy.context.edit_object.data)
        redraw()
    return prep


def front_of(name):
    def at():
        ob = objs()[name]
        return screen(ob.matrix_world.translation + Vector((0, -ob.dimensions.y / 2, 0)))
    return at


COMP = [
    ("empty click clears the faces, still in component mode", ((0, 0, 1),), "empty", "", lambda: []),
    ("Shift adds an unselected face", ((0, 0, 1),), "front", "shift", lambda: sorted((C["f_top"], C["f_front"]))),
    ("Shift removes a selected face", ((0, 0, 1), (0, -1, 0)), "top", "shift", lambda: [C["f_front"]]),
    ("Ctrl removes a selected face", ((0, 0, 1), (0, -1, 0)), "top", "ctrl", lambda: [C["f_front"]]),
    ("Ctrl+Shift keeps a selected face", ((0, 0, 1), (0, -1, 0)), "top", "ctrl+shift",
     lambda: sorted((C["f_top"], C["f_front"]))),
    ("Shift on empty space keeps the faces", ((0, 0, 1),), "empty", "shift", lambda: [C["f_top"]]),
]


def add_comp(label, normals, target, mods, want):
    step(face_mode(*normals))
    where = {"empty": empty, "front": front_of("pCube1"), "top": top("pCube1")}[target]
    click_steps(where, mods)

    def verify():
        got = faces()
        mode = bpy.context.object.mode if bpy.context.object else None
        check(f"component click: {label} ({got}, mode {mode})", mode == 'EDIT' and got == want())
    step(verify)


for _c in COMP:
    add_comp(*_c)

step(object_mode)


# --- object marquee ---------------------------------------------------------------------------------------------------

def cube_box(name):
    ob = objs()[name]
    pts = [screen(ob.matrix_world @ Vector(c)) for c in ob.bound_box]
    return min(p.x for p in pts), min(p.y for p in pts), max(p.x for p in pts), max(p.y for p in pts)


MARQUEES = [
    ("left half", lambda b: ((b[0] - 25, b[1] - 25), ((b[0] + b[2]) / 2, b[3] + 25))),
    ("thin strip on the left side", lambda b: ((b[0] - 25, b[1] - 25), (b[0] + 8, b[3] + 25))),
]


def add_marquee(label, rect):
    step(lambda: select_only())
    drag_steps(lambda: rect(cube_box("pCube1"))[0], lambda: rect(cube_box("pCube1"))[1])

    def verify():
        check(f"object marquee over the {label} of pCube1 picks it ({selected()})", selected() == ["pCube1"])
    step(verify)


for _m in MARQUEES:
    add_marquee(*_m)


def patch_in_face():
    c = front_of("pCube1")()
    return (c.x - 6, c.y - 6), (c.x + 6, c.y + 6)


step(lambda: select_only())
drag_steps(lambda: patch_in_face()[0], lambda: patch_in_face()[1])
step(lambda: check(f"object marquee inside one face of pCube1 picks it ({selected()})", selected() == ["pCube1"]))


# --- Move manipulator -------------------------------------------------------------------------------------------------

def move_scene(lock=False):
    def prep():
        objs()["pCube2"].location = (40 * k(), 0, 0)          # out of the way
        ob = objs()["pCube1"]
        ob.location = (0, 0, 0)
        ob.delta_location = (0, 0, 0)            # the pivot back on the origin after the D drag
        ob.lock_location = (lock, False, False)
        select_only("pCube1")
        look((4, -6, 5))
        tool("builtin.move")
    return prep


X = Vector((1, 0, 0))


def x_dir():
    c = screen(Vector())
    return (screen(X * k()) - c).normalized()


def x_press():
    return handle_point(Vector(), (1, 0, 0), 0.6)


def axis_case(label, offset, lock=False):
    step(move_scene(lock))

    def to():
        p = x_press()
        d = x_dir()
        return p + offset(d)
    drag_steps(x_press, to)

    def verify():
        a, b = (int(C["a"].x), int(C["a"].y)), (int(C["b"].x), int(C["b"].y))
        want = 0.0 if lock else axis_param(b, Vector(), X) - axis_param(a, Vector(), X)
        got = objs()["pCube1"].location
        check(f"Move X handle, {label}: x {got.x / k():.4f} = the axis point under the mouse {want / k():.4f} "
              f"(y {got.y / k():.4f}, z {got.z / k():.4f})",
              abs(got.x - want) < 0.002 * k() and abs(got.y) < 1e-6 and abs(got.z) < 1e-6)
    step(verify)


axis_case("drag along it 100 px", lambda d: d * 100)
axis_case("drag along it 300 px", lambda d: d * 300)
axis_case("drag back 100 px", lambda d: d * -100)
axis_case("drag across it", lambda d: Vector((-d.y, d.x)) * 100)
axis_case("diagonal drag", lambda d: Vector((100, -60)))
axis_case("Translate X locked", lambda d: d * 100, lock=True)


def centre_case(label, lock=False):
    step(move_scene(lock))
    drag_steps(lambda: screen(Vector()), lambda: screen(Vector()) + Vector((100, -50)))

    def verify():
        want = plane_point(C["b"], Vector()) - plane_point(C["a"], Vector())
        if lock:
            want.x = 0.0
        got = objs()["pCube1"].location
        check(f"Move centre handle, {label}: {tuple(round(v / k(), 4) for v in got)} = the view plane through the "
              f"pivot {tuple(round(v / k(), 4) for v in want)}", (got - want).length < 0.002 * k())
    step(verify)


centre_case("free")
centre_case("Translate X locked")
step(lambda: setattr(objs()["pCube1"], "lock_location", (False, False, False)))


# D held: the X handle moves the pivot by the same amount
step(move_scene())


def mesh_world():
    ob = objs()["pCube1"]
    return [ob.matrix_world @ v.co for v in ob.data.vertices]


step(lambda: C.__setitem__("mesh0", mesh_world()))
drag_steps(x_press, lambda: x_press() + x_dir() * 80, keys=('D',))


@step
def s_pivot_check():
    a, b = (int(C["a"].x), int(C["a"].y)), (int(C["b"].x), int(C["b"].y))
    want = axis_param(b, Vector(), X) - axis_param(a, Vector(), X)
    ob = objs()["pCube1"]
    piv = ob.matrix_world.translation
    moved = max((p - q).length for p, q in zip(mesh_world(), C["mesh0"]))
    check(f"D + X handle drag: the pivot x {piv.x / k():.4f} = the axis point under the mouse {want / k():.4f}, the "
          f"mesh stays (moved {moved / k():.5f})", abs(piv.x - want) < 0.002 * k() and moved < 1e-5 * k())


# middle drag away from the manipulator, the X handle active: along X by the mouse offset along the X axis as the
# view shows it, at the view plane's size at the pivot

def active_x():
    move_scene()()
    mod("operators.manip").HANDLES['TRANSLATE'] = {"constraint_axis": (True, False, False), "orient_type": 'GLOBAL'}
    redraw()


def away():
    return screen(Vector()) + Vector((-250, -150))


def mmb_case(label, offset):
    step(active_x)
    drag_steps(away, lambda: away() + offset(x_dir()), button='MIDDLEMOUSE')

    def verify():
        c = screen(Vector())
        shown = (plane_point(c + x_dir(), Vector()) - plane_point(c, Vector())).normalized()
        want = (plane_point(C["b"], Vector()) - plane_point(C["a"], Vector())).dot(shown)
        got = objs()["pCube1"].location
        check(f"middle drag, X handle active, {label}: x {got.x / k():.4f} = the mouse offset along X at the pivot "
              f"{want / k():.4f} (y {got.y / k():.4f}, z {got.z / k():.4f}",
              abs(got.x - want) < 0.003 * k() and abs(got.y) < 1e-6 and abs(got.z) < 1e-6)
    step(verify)


mmb_case("along X 100 px", lambda d: d * 100)
mmb_case("diagonal", lambda d: Vector((100, 60)))
mmb_case("across X", lambda d: Vector((-d.y, d.x)) * 100)


# --- Alt+MMB track ----------------------------------------------------------------------------------------------------

@step
def s_track_prep():
    move_scene()()
    tool("builtin.select_box")
    _area, region = view3d()
    C["loc0"] = region.data.view_location.copy()
    C["per_px"] = px_world(region.data.view_location)


def _mid():
    _area, region = view3d()
    return Vector((region.x + region.width * 0.3, region.y + region.height * 0.4))


drag_steps(_mid, lambda: _mid() + Vector((100, 0)), button='MIDDLEMOUSE', alt=True)


@step
def s_track_check():
    _area, region = view3d()
    moved = (region.data.view_location - C["loc0"]).length
    want = (C["b"] - C["a"]).length * C["per_px"]
    check(f"Alt+MMB track 100 px: the view moves {moved / k():.4f}, the centre of interest follows the mouse "
          f"({want / k():.4f})", abs(moved - want) < 0.01 * want)


# --- undo -------------------------------------------------------------------------------------------------------------

@step
def s_undo_prep():
    objs()["pCube1"].location = (-2 * k(), 0, 0)
    objs()["pCube2"].location = (2 * k(), 0, 0)
    look((0, -12, 6))
    tool("builtin.select_box")
    select_only()
    in_3d(lambda: bpy.ops.ed.undo_push(message="Test Setup"))


click_steps(top("pCube1"))
click_steps(top("pCube2"))
click_steps(empty)


def ctrl_z():
    def press():
        ev('LEFT_CTRL', 'PRESS', ctrl=True)
        ev('Z', 'PRESS', ctrl=True)
        ev('Z', 'RELEASE', ctrl=True)
        ev('LEFT_CTRL', 'RELEASE')
    step(press)
    step(redraw)


ctrl_z()
step(lambda: C.__setitem__("u1", selected()))
ctrl_z()
step(lambda: C.__setitem__("u2", selected()))
step(lambda: check(f"click selections are undo steps: Ctrl+Z gives {C['u1']} then {C['u2']}",
                   C["u1"] == ["pCube2"] and C["u2"] == ["pCube1"]))


# Ctrl+D then a Move drag: two undo steps (the move, then the copy)
@step
def s_dup_prep():
    move_scene()()
    objs()["pCube1"].location = (0, 0, 0)
    in_3d(lambda: bpy.ops.ed.undo_push(message="Test Setup"))
    C["names0"] = sorted(o.name for o in objs())


@step
def s_dup_key():
    c = screen(Vector())
    ev('MOUSEMOVE', 'NOTHING', x=int(c.x) + 200, y=int(c.y) + 120)
    ev('LEFT_CTRL', 'PRESS', ctrl=True)
    ev('D', 'PRESS', ctrl=True)
    ev('D', 'RELEASE', ctrl=True)
    ev('LEFT_CTRL', 'RELEASE')


@step
def s_dup_check():
    C["copy"] = bpy.context.view_layer.objects.active.name if bpy.context.view_layer.objects.active else None
    check(f"Ctrl+D makes a copy ({C['copy']}, {sorted(o.name for o in objs())})", len(objs()) == len(C["names0"]) + 1)


drag_steps(lambda: screen(Vector()), lambda: screen(Vector()) + Vector((100, -40)))
step(lambda: C.__setitem__("moved", objs()[C["copy"]].location.copy() if C.get("copy") in objs() else None))
ctrl_z()
step(lambda: C.__setitem__("after1", (sorted(o.name for o in objs()),
                                       objs()[C["copy"]].location.copy() if C.get("copy") in objs() else None)))
ctrl_z()


@step
def s_dup_undo_check():
    names1, loc1 = C["after1"]
    moved = C.get("moved")
    check(f"one Ctrl+Z takes the move back, the copy stays ({names1}, {tuple(loc1) if loc1 else None}; moved to "
          f"{tuple(moved) if moved else None})",
          moved is not None and moved.length > 0.1 * k() and loc1 is not None and loc1.length < 1e-6)
    names2 = sorted(o.name for o in objs())
    check(f"a second Ctrl+Z takes the copy back ({names2})", names2 == C["names0"])


run()
