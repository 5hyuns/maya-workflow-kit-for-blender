"""Maya's global hotkeys outside a view while something else goes on (#1048): a tool that runs, playback, a maximised
editor, sculpt and paint modes, a second main window with a 3D View of its own, a window without one; a quick tap of D;
and a modifier panel of Blender's Properties editor, which keeps its Ctrl+D."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim  # noqa: E402
from sim import MODULE, check, ev, load_maya_layout, modal_names, run, setup, step, tap, view3d  # noqa: E402

GUI_TIMEOUT = 600
MAIN = sim.win
C = {"target": None}
sim.win = lambda: C["target"] or MAIN()


def mod(name):
    return import_module(MODULE + "." + name)


def override():
    area, region = view3d()
    return bpy.context.temp_override(window=sim.win(), area=area, region=region)


def go(x, y):
    ev('MOUSEMOVE', 'NOTHING', x=int(x) - 2, y=int(y))
    ev('MOUSEMOVE', 'NOTHING', x=int(x), y=int(y))


def shelf():
    area = next(a for a in MAIN().screen.areas if a.type == 'IMAGE_EDITOR' and a.height > 40)
    r = next(r for r in area.regions if r.type == 'WINDOW')
    return r.x + int(r.width * .93), r.y + r.height // 2


def view_point():
    r = view3d()[1]
    return r.x + r.width // 3, r.y + r.height // 3


def redraw():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            a.tag_redraw()


def wait(n=3):
    for _i in range(n):
        step(redraw)


def scene():
    C["target"] = None
    with override():
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob)
        bpy.ops.mesh.primitive_cube_add(size=.02)
        bpy.context.object.name = "box1"
        bpy.ops.wm.tool_set_by_id(name="builtin.move")
        bpy.ops.ed.undo_push(message="scene")


def box():
    return bpy.data.objects["box1"]


def pivot():
    return bpy.context.scene.tool_settings.use_transform_data_origin


def running():
    return {o.bl_idname for w in bpy.context.window_manager.windows for o in w.modal_operators if o}


# the kit's watchers: always there over their editor, they may start a moment after the layout changed
WATCHERS = {'ALLSET_OT_joint_outliner_select', 'ALLSET_OT_pose_empty_click', 'ALLSET_OT_cb_wheel'}


def drawn():
    return "hotbox" in mod("marking.draw").ACTIVE


@step
def s_setup():
    setup()
    load_maya_layout()


wait()


# --- a tool that runs -------------------------------------------------------------------------------------------------

def busy(name, start, stop='ESC'):
    @step
    def s_start():
        scene()
        go(*view_point())
        start()
    wait(2)

    @step
    def s_over():
        C["modal"] = modal_names()
        check(f"{name} runs: {C['modal']}", bool(C["modal"]))
        C["mode"] = bpy.context.mode
        go(*shelf())
        for kind, ctrl in (('H', False), ('D', True), ('F8', False)):
            ev(kind, 'PRESS', ctrl=ctrl)
            ev(kind, 'RELEASE', ctrl=ctrl)
    wait(2)

    @step
    def s_look():
        got = (len(bpy.data.objects), box().hide_viewport, bpy.context.mode == C["mode"], C["modal"] <= modal_names())
        check(f"{name}: H, Ctrl+D, F8 over the Shelf leave the running tool and the scene alone: {got}",
              got == (1, False, True, True))
        tap(stop)
        if stop == 'ESC':
            tap(stop)
    wait(2)


def start_move():
    with override():
        bpy.ops.transform.translate('INVOKE_DEFAULT')


def start_extrude():
    with override():
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.mesh.extrude_region_move('INVOKE_DEFAULT')


busy("Move", start_move)
busy("Extrude", start_extrude)


# --- Multi-Cut is a tool that waits: its own keys come first, a hotkey over the Shelf runs --------------------------------

@step
def s_cut():
    scene()
    with override():
        bpy.ops.object.mode_set(mode='EDIT')
    go(*view_point())
    ev('X', 'PRESS', ctrl=True, shift=True)
    ev('X', 'RELEASE', ctrl=True, shift=True)


wait(2)


@step
def s_cut_key():
    go(*shelf())
    tap('F8')


wait(2)


@step
def s_cut_look():
    check(f"F8 over the Shelf with Multi-Cut: {bpy.context.mode}, {modal_names()}", bpy.context.mode == 'OBJECT')


# --- playback ---------------------------------------------------------------------------------------------------------

@step
def s_play():
    scene()
    with override():
        bpy.ops.screen.animation_play()
    go(*shelf())


wait(2)


@step
def s_play_key():
    tap('H')


wait(2)


@step
def s_play_look():
    check(f"H over the Shelf while playing: hidden {box().hide_viewport}, playing {MAIN().screen.is_animation_playing}",
          box().hide_viewport and MAIN().screen.is_animation_playing)
    with override():
        bpy.ops.screen.animation_cancel()


# --- a render ----------------------------------------------------------------------------------------------------------

@step
def s_render():
    scene()
    with override():
        bpy.ops.object.camera_add(location=(0, 0, .1))
        s = bpy.context.scene
        s.camera = bpy.context.object
        s.render.engine = 'CYCLES'
        s.cycles.samples, s.cycles.use_adaptive_sampling, s.cycles.time_limit = 100000, False, 3
        bpy.context.view_layer.objects.active = box()
        box().select_set(True)
        bpy.context.preferences.view.render_display_type = 'NONE'
        bpy.ops.render.render('INVOKE_DEFAULT')
    go(*shelf())


wait(4)


@step
def s_render_keys():
    C["render"] = bpy.app.is_job_running('RENDER')
    tap('F8')


wait(4)


@step
def s_render_look():
    check(f"F8 over the Shelf while a render runs {C['render']}: {bpy.context.mode}, the render goes on "
          f"{bpy.app.is_job_running('RENDER')}",
          C["render"] and bpy.app.is_job_running('RENDER') and bpy.context.mode == 'EDIT_MESH')


wait(80)


@step
def s_render_done():
    check("the render is done", not bpy.app.is_job_running('RENDER'))


# --- sculpt and paint modes ----------------------------------------------------------------------------------------------

def painting(mode):
    @step
    def s_mode():
        scene()
        with override():
            bpy.ops.object.mode_set(mode=mode)
        go(*shelf())
        C["mode"] = bpy.context.mode
    wait(2)

    @step
    def s_keys():
        ev('D', 'PRESS', ctrl=True)
        ev('D', 'RELEASE', ctrl=True)
        tap('DEL')
        ev('X', 'PRESS')
    wait(1)

    @step
    def s_keys_up():
        ev('X', 'RELEASE')
        tap('D')
    wait(2)

    @step
    def s_mode_look():
        got = len(bpy.data.objects), len(box().data.polygons), bpy.context.mode == C["mode"], pivot()
        check(f"{mode}: Ctrl+D, Delete, X and D over the Shelf leave the mesh and the mode: {got}",
              got[1:3] == (6, True))
        check(f"{mode}: the object is not deleted and not doubled: {got[0]}", got[0] == 1)


for _mode in ('SCULPT', 'VERTEX_PAINT', 'WEIGHT_PAINT', 'TEXTURE_PAINT'):
    painting(_mode)


# --- a quick tap of D ---------------------------------------------------------------------------------------------------

for _place, _where in (("3D View", view_point), ("Shelf", shelf)):
    for _want in (True, False):
        @step
        def s_tap_ready(where=_where, want=_want):
            if want:
                scene()
            go(*where())

        @step
        def s_tap():
            tap('D')
        wait(2)

        @step
        def s_tap_look(place=_place, want=_want):
            check(f"a quick tap of D over the {place}: pivot edit {pivot()} (expected {want})", pivot() == want)


# --- a maximised editor ---------------------------------------------------------------------------------------------------

def maximise(area):
    """Maximise ``area`` of the main window; None = put the layout back."""
    area = area or MAIN().screen.areas[0]
    with bpy.context.temp_override(window=MAIN(), area=area, region=next(r for r in area.regions if r.type == 'WINDOW')):
        bpy.ops.screen.screen_full_area()


@step
def s_max():
    scene()
    maximise(next(a for a in MAIN().screen.areas if a.type == 'OUTLINER'))


wait(3)


@step
def s_max_keys():
    C["modal"] = modal_names()
    C["areas"] = [a.type for a in MAIN().screen.areas]
    go(MAIN().width // 2, MAIN().height // 3)
    tap('F8')
    tap('W')
    ev('SPACE', 'PRESS')


wait(2)


@step
def s_max_up():
    ev('SPACE', 'RELEASE')


wait(6)


@step
def s_max_look():
    check(f"F8, W and Space over a maximised Outliner {C['areas']}: no hotbox left, no tool left {modal_names()}",
          C["areas"] == ['OUTLINER'] and not drawn() and not set(modal_names()) - set(C["modal"]) - WATCHERS)
    if len(MAIN().screen.areas) == 1:       # a tap of Space over a maximised editor puts the layout back
        maximise(None)


wait(4)


@step
def s_max_back():
    check(f"the layout is back: {len(MAIN().screen.areas)} areas", len(MAIN().screen.areas) > 3)


# --- another window ------------------------------------------------------------------------------------------------------

def open_window(kind):
    @step
    def s_open():
        scene()
        known = {w.as_pointer() for w in bpy.context.window_manager.windows}
        with bpy.context.temp_override(window=MAIN()):
            if kind == 'MAIN':
                bpy.ops.wm.window_new_main()
            else:
                bpy.ops.wm.window_new()
        w = C["window"] = next(w for w in bpy.context.window_manager.windows if w.as_pointer() not in known)
        if kind != 'MAIN':
            w.screen.areas[0].ui_type = kind
    wait(4)


def close():
    @step
    def s_close():
        C["target"] = None
        with bpy.context.temp_override(window=C["window"]):
            bpy.ops.wm.window_close()
    wait(2)


for _kind in ('PROPERTIES', 'OUTLINER'):
    open_window(_kind)

    @step
    def s_running():
        C["modal"] = running()

    @step
    def s_other(kind=_kind):
        C["target"] = w = C["window"]
        go(w.width // 2, 40)

    @step
    def s_other_f8():
        tap('F8')
    wait(2)

    @step
    def s_other_look(kind=_kind):
        check(f"F8 in a window with {kind} only: {box().mode}", box().mode == 'EDIT')
        tap('F8')
    wait(2)

    for _key in ('X', 'C', 'V', 'D', 'SPACE'):
        @step
        def s_hold(key=_key):
            ev(key, 'PRESS')
        wait(2)

        @step
        def s_held(kind=_kind, key=_key):
            # the Outliner has its own Space
            check(f"{key} held in a window with {kind} only: hotbox {drawn()}",
                  drawn() == (key == 'SPACE' and kind == 'OUTLINER'))
            ev(key, 'RELEASE')
        wait(2)

        @step
        def s_let_go(kind=_kind, key=_key):
            ts = bpy.context.scene.tool_settings
            left = running() - C["modal"]
            check(f"{key} let go in a window with {kind} only: nothing stays on {ts.use_snap, pivot(), left}",
                  not ts.use_snap and not pivot() and not left & {'ALLSET_OT_hold', 'ALLSET_OT_hotbox'} and not drawn())
    close()


open_window('MAIN')


@step
def s_second():
    C["target"] = w = C["window"]
    types = sorted({a.type for a in w.screen.areas})
    check(f"a second main window has its own 3D View {types}", 'VIEW_3D' in types)
    outliner = next((a for a in w.screen.areas if a.type == 'OUTLINER'), None)
    r = next(r for r in outliner.regions if r.type == 'WINDOW')
    go(r.x + int(r.width * .93), r.y + 60)


@step
def s_second_x():
    ev('X', 'PRESS')


wait(2)


@step
def s_second_held():
    check("X held over the second window's Outliner: grid snap", bpy.context.scene.tool_settings.use_snap)
    ev('X', 'RELEASE')


wait(2)


@step
def s_second_f8():
    check("X let go: no snap", not bpy.context.scene.tool_settings.use_snap)
    tap('F8')


wait(2)


@step
def s_second_look():
    check(f"F8 over the second window's Outliner: {box().mode}", box().mode == 'EDIT')
    tap('F8')


wait(2)
close()


# a key in that window while the 3D View of the main window is maximised
open_window('PROPERTIES')


@step
def s_big_view():
    maximise(view3d()[0])


wait(4)


@step
def s_big_view_key():
    C["target"] = w = C["window"]
    go(w.width // 2, 40)
    tap('F8')


wait(2)


@step
def s_big_view_look():
    check(f"F8 in the window while the main 3D View is maximised: {box().mode}", box().mode == 'EDIT')
    tap('F8')


wait(2)


@step
def s_big_view_back():
    C["target"] = None
    maximise(None)


wait(4)
close()


# --- Blender's modifier panel ---------------------------------------------------------------------------------------------

@step
def s_properties():
    scene()
    box().modifiers.new("Bevel", 'BEVEL')


open_window('PROPERTIES')


@step
def s_panel():
    C["target"] = w = C["window"]
    box().modifiers.new("Bevel", 'BEVEL')
    area = w.screen.areas[0]
    area.spaces.active.context = 'MODIFIER'
    area.tag_redraw()


wait(3)


@step
def s_panel_over():
    w, area = C["window"], C["window"].screen.areas[0]
    r = next(r for r in area.regions if r.type == 'WINDOW')
    scale = bpy.context.preferences.system.ui_scale
    # the first modifier's panel, under the Add Modifier button
    go(r.x + r.width // 2, r.y + r.height - int(95 * scale))


wait(2)


@step
def s_panel_key():
    ev('D', 'PRESS', ctrl=True)
    ev('D', 'RELEASE', ctrl=True)


wait(2)


@step
def s_panel_look():
    got = len(bpy.data.objects), len(box().modifiers)
    check(f"Ctrl+D over a modifier's panel copies the modifier: objects, modifiers {got}", got == (1, 2))


run(interval=0.1)
