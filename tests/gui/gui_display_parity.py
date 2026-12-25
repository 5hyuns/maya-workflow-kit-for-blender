"""Display results like Maya in a real UI (Maya layout): Frame Selection / Frame All in All Views (Shift+F / Shift+A)
frame every panel of the four view exactly like F / A in that panel; a Template or Reference display layer member
can't be picked by a click or a marquee but the script command select picks it; Windows > UV Editor and Windows >
Rendering Editors > Hypershade asked for twice keep one window (the Hypershade at the same place and size, showing the
same material)."""
import math
import os
import sys
from importlib import import_module

import bmesh
import bpy
from bpy_extras import view3d_utils
from mathutils import Euler, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, load_maya_layout, run, setup, step, view3d, win  # noqa: E402

C = {}


def mod(name):
    return import_module(MODULE + "." + name)


def fv():
    return mod("ui.four_view")


def redraw():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            a.tag_redraw()


def wait(n=4):
    for _i in range(n):
        step(redraw)


def region_of(area):
    return next(r for r in area.regions if r.type == 'WINDOW')


def persp():
    roles = fv().roles(win().screen)
    return roles["persp"] if roles else view3d()[0]


def cube(name, loc, scale=(1, 1, 1)):
    u = C["u"]
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0 * u)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.location = Vector(loc) * u
    ob.scale = scale
    bpy.context.scene.collection.objects.link(ob)
    return ob


def select(*names):
    for o in bpy.context.scene.objects:
        o.select_set(o.name in names)
    bpy.context.view_layer.objects.active = bpy.data.objects[names[-1]] if names else None


def selected():
    return sorted(o.name for o in bpy.context.scene.objects if o.select_get())


def space_tap():
    def move():
        r = region_of(persp())
        C["xy"] = (r.x + r.width // 2, r.y + int(r.height * 0.9))
        ev('MOUSEMOVE', 'NOTHING', x=C["xy"][0], y=C["xy"][1])

    def tap():
        x, y = C["xy"]
        ev('MOUSEMOVE', 'NOTHING', x=x + 1, y=y)
        ev('SPACE', 'PRESS', x=x, y=y)
        ev('SPACE', 'RELEASE', x=x, y=y)
    step(move)
    step(tap)
    wait(2)


@step
def s_setup():
    setup()
    load_maya_layout()


wait(4)


@step
def s_scene():
    C["u"] = mod("operators.units").maya_unit(bpy.context.scene)
    for ob in list(bpy.data.objects):
        if ob.type == 'MESH':
            bpy.data.objects.remove(ob)
    cube("pCube1", (5, -3, 2), (2, 1, 1))
    cube("pCube2", (-6, 4, 0))
    select("pCube1")


space_tap()


# --- Frame in All Views ------------------------------------------------------------------------------------------

def views():
    return [(a, region_of(a)) for a in fv().panes(win().screen)]


def _camera(area):
    v3d = area.spaces.active
    return v3d.camera if v3d.use_local_camera and v3d.camera else bpy.context.scene.camera


def view_state(area, region):
    """What F moves in the panel: the view, or the camera a camera view looks through."""
    r = region.data
    if r.view_perspective == 'CAMERA':
        cam = _camera(area)
        return ("camera", tuple(round(v, 4) for v in cam.matrix_world.translation),
                round(cam.data.ortho_scale, 4) if cam.data.type == 'ORTHO' else None)
    return (r.view_perspective, tuple(round(v, 4) for v in r.view_location), round(r.view_distance, 4))


def save_views():
    C["start"] = {r.as_pointer(): (r.data.view_location.copy(), r.data.view_distance) for _a, r in views()}
    C["cams"] = {}
    for a, r in views():
        cam = _camera(a) if r.data.view_perspective == 'CAMERA' else None
        if cam is not None:
            C["cams"][cam.name] = (cam.matrix_world.copy(), cam.data.ortho_scale)


def reset_views():
    for _a, r in views():
        loc, dist = C["start"][r.as_pointer()]
        r.data.view_location, r.data.view_distance = loc, dist
    for name, (mw, scale) in C["cams"].items():
        cam = bpy.data.objects[name]
        cam.matrix_world, cam.data.ortho_scale = mw, scale


def frame_case(selected_only):
    label = "Frame Selection" if selected_only else "Frame All"

    @step
    def s_all():
        check(f"the four view ({len(views())} panels)", fv().is_four(win().screen) and len(views()) == 4)
        select("pCube1") if selected_only else select()
        save_views()
        a, r = views()[0]
        with bpy.context.temp_override(window=win(), area=a, region=r):
            bpy.ops.allset.frame_all_views(selected=selected_only)
        C["together"] = [view_state(a, r) for a, r in views()]
        C["alone"] = []
        C["i"] = 0

    for i in range(4):
        @step
        def s_reset():
            reset_views()       # drawn once before F, like a view the user looks at
            redraw()

        step(redraw)

        @step
        def s_one(i=i):
            a, r = views()[i]
            with bpy.context.temp_override(window=win(), area=a, region=r):
                bpy.ops.allset.frame(selected=selected_only)
            C["alone"].append(view_state(a, r))

    @step
    def s_cmp():
        check(f"{label} in All Views = {('F' if selected_only else 'A')} in each panel "
              f"({C['together']} / {C['alone']})", C["together"] == C["alone"])


frame_case(True)
frame_case(False)
space_tap()


# --- Template / Reference display layers ---------------------------------------------------------------------------

def screen_xy(co):
    area = persp()
    region = region_of(area)
    p = view3d_utils.location_3d_to_region_2d(region, area.spaces.active.region_3d, Vector(co) * C["u"])
    return region.x + int(round(p.x)), region.y + int(round(p.y))


def click(xy):
    ev('MOUSEMOVE', 'NOTHING', x=xy[0], y=xy[1])
    ev('LEFTMOUSE', 'PRESS', x=xy[0], y=xy[1])
    ev('LEFTMOUSE', 'RELEASE', x=xy[0], y=xy[1])


def drag(a, b):
    ev('MOUSEMOVE', 'NOTHING', x=a[0], y=a[1])
    ev('LEFTMOUSE', 'PRESS', x=a[0], y=a[1])
    for i in range(1, 9):
        ev('MOUSEMOVE', 'NOTHING', x=a[0] + (b[0] - a[0]) * i // 8, y=a[1] + (b[1] - a[1]) * i // 8)
    ev('LEFTMOUSE', 'RELEASE', x=b[0], y=b[1])


def layer_case(kind):
    @step
    def s_layer():
        check(f"one panel again ({len(fv().panes(win().screen))})", len(fv().panes(win().screen)) == 1)
        for ob in list(bpy.data.objects):
            if ob.type == 'MESH':
                bpy.data.objects.remove(ob)
        lay = mod("ui.display_layers")
        for c in list(lay.layers(bpy.context.scene)):
            lay.delete_layer(bpy.context.scene, c)
        t = cube("pTemplated", (0, 0, 0))
        cube("pNormal", (4, 0, 0))
        coll = lay.new_layer(bpy.context.scene, objects=[t])
        coll.allset_layer.display_type = kind
        rv3d = persp().spaces.active.region_3d
        rv3d.view_perspective = 'PERSP'
        rv3d.view_rotation = Euler((math.radians(65), 0, math.radians(15))).to_quaternion()
        rv3d.view_location = Vector((2, 0, 0)) * C["u"]
        rv3d.view_distance = 18.0 * C["u"]
        select()
        redraw()

    wait(2)

    @step
    def s_click():
        click(screen_xy((0, 0, 1)))

    wait(1)

    @step
    def s_clicked():
        check(f"{kind} layer: a click on its member picks nothing ({selected()})", selected() == [])
        r = region_of(persp())
        drag((r.x + 4, r.y + r.height - 4), (r.x + r.width - 4, r.y + 4))

    wait(1)

    @step
    def s_marqueed():
        check(f"{kind} layer: a marquee over everything picks the normal cube only ({selected()})",
              selected() == ["pNormal"])
        cmds = mod("command_line.cmds_shim")
        cmds.select("pTemplated")
        check(f"{kind} layer: the script command select picks its member ({cmds.ls(sl=True)})",
              cmds.ls(sl=True) == ["pTemplated"])


layer_case("TEMPLATE")
layer_case("REFERENCE")


# --- editor windows asked for twice ---------------------------------------------------------------------------------

def main_context():
    area, region = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=region)


def uv_windows():
    return [w for w in bpy.context.window_manager.windows
            if w != win() and any(a.ui_type == 'UV' for a in w.screen.areas)]


def again(name, run_it, find, extra=None, same_place=True):
    @step
    def s_first():
        with main_context():
            run_it()

    wait(12)

    @step
    def s_second():
        got = find()
        C[name] = [(w.x, w.y, w.width, w.height) for w in got]
        if extra:
            extra(got)
        with main_context():
            run_it()

    wait(12)

    @step
    def s_check():
        got = find()
        rects = [(w.x, w.y, w.width, w.height) for w in got]
        check(f"{name}: one window after asking twice ({C[name]} then {rects})", len(C[name]) == 1 and len(got) == 1)
        if same_place:
            check(f"{name}: at the same place and size ({C[name]} then {rects})", C[name] == rects)


@step
def s_uv_scene():
    select()
    cube("pUV", (0, 0, 0))
    select("pUV")


# a one-editor window comes to the front as a copy of its area, a border's width inside the old window: the place is
# not checked here
again("UV Editor", lambda: bpy.ops.allset.open_editor(ui_type='UV'), uv_windows, same_place=False)


def hs_windows():
    return mod("ui.hypershade").hypershade_windows()


def hs_material(_got):
    mat = bpy.data.materials.new("blinn7")
    mat.use_nodes = True
    C["mat"] = mat.name
    bpy.context.window_manager.allset_hs_material = mat.name


again("Hypershade", lambda: bpy.ops.allset.hypershade(), hs_windows, hs_material)


@step
def s_hs_material():
    got = hs_windows()
    graph = mod("ui.hypershade_window").graph_area(got[0].screen) if got else None
    tree = graph.spaces.active.node_tree if graph is not None else None
    check(f"Hypershade: the reopened window shows the same material ({tree and tree.name})",
          tree is not None and tree == bpy.data.materials[C["mat"]].node_tree)


@step
def s_close():
    wm = bpy.context.window_manager
    while len(wm.windows) > 1:
        w = wm.windows[-1]
        with bpy.context.temp_override(window=w):
            bpy.ops.wm.window_close()


run()
