"""Auto Key and the frames of a render or an export, on objects without a deformer: a value changed by hand and not
keyed yet gets no key from a script export, a still render, one with motion blur or an animation render, and an
animation nobody touched gets none either. In the view a frame change (a script, a click on the Time Slider, playback)
starts anew: a value an object had at the frame before is keyed at the new one."""
import os
import sys
import tempfile
import time

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim
from sim import check, ev, run, setup, step, view3d, win


class Engine(bpy.types.RenderEngine):
    """Goes through the frames of a motion blur when that is on, then takes its time."""
    bl_idname = "ALLSET_TEST_FRAMES"
    bl_label = "Frames"

    def render(self, depsgraph):
        frame = depsgraph.scene.frame_current
        if depsgraph.scene.render.use_motion_blur:
            for whole, part in ((frame - 1, 0.75), (frame, 0.25), (frame, 0.0)):
                self.frame_set(whole, part)
        time.sleep(0.4)


KINDS = ("nothing", "alembic", "usd", "still", "blur", "animation")
RUNS = [(kind, by_hand) for by_hand in (True, False) for kind in KINDS]
MOVES = ["script", "time slider", "playback"]
C = {}


def _pause(seconds):
    """Wait that long (Auto Key keys a little later), then the steps after this one."""
    C["end"] = None

    def wait():
        C["end"] = C["end"] or time.time() + seconds
        if time.time() < C["end"]:
            sim._steps.insert(0, wait)
        else:
            C["end"] = None
    return wait


def _curve(node):
    ad = node.animation_data
    return ad.action.layers[0].strips[0].channelbag(ad.action_slot).fcurves[0]


def _keys():
    return {name: [(round(p.co.x), round(p.co.y, 3)) for p in _curve(node).keyframe_points]
            for name, node in C["nodes"].items()}


def _build():
    """A mesh object's Translate X and a light's power, keyed 0 at frame 1 and 10 at 11."""
    scene = bpy.context.scene
    scene.tool_settings.use_keyframe_insert_auto = False
    scene.allset_auto_key = False
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for action in list(bpy.data.actions):
        bpy.data.actions.remove(action)
    mesh = bpy.data.objects.new("moved", bpy.data.meshes.new("moved"))
    lamp = bpy.data.objects.new("lamp", bpy.data.lights.new("lamp", 'POINT'))
    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    scene.camera = camera
    for ob in (mesh, lamp, camera):
        scene.collection.objects.link(ob)
    C["nodes"] = {"moved": mesh, "lamp": lamp.data}
    for frame, value in ((1, 0.0), (11, 10.0)):
        mesh.location.x = lamp.data.energy = value
        mesh.keyframe_insert("location", index=0, frame=frame)
        lamp.data.keyframe_insert("energy", frame=frame)
    for node in C["nodes"].values():
        for p in _curve(node).keyframe_points:
            p.interpolation = 'LINEAR'
    scene.frame_start, scene.frame_end, scene.frame_step = 1, 11, 5
    scene.render.engine = Engine.bl_idname


@step
def s_setup():
    setup()
    bpy.utils.register_class(Engine)
    bpy.context.preferences.view.render_display_type = 'NONE'
    bpy.context.scene.render.resolution_x = bpy.context.scene.render.resolution_y = 16
    C["dir"] = tempfile.mkdtemp()
    bpy.context.scene.render.filepath = os.path.join(C["dir"], "a_")


@step
def s_run():
    _build()
    scene = bpy.context.scene
    scene.frame_set(6 if RUNS[0][1] else 1)
    sim._steps[:0] = [_pause(0.3), s_hand, _pause(0.3), s_on, _pause(0.3), s_start, s_wait, _pause(0.6), s_check]


def s_hand():
    if RUNS[0][1]:
        C["nodes"]["moved"].location.x = 3.0
        C["nodes"]["lamp"].energy = 30.0
        bpy.context.view_layer.update()


def s_on():
    scene = bpy.context.scene
    scene.allset_auto_key = True
    if not RUNS[0][1]:
        scene.frame_set(6)


def s_start():
    kind = RUNS[0][0]
    C["keys"] = _keys()
    C["until"] = time.time() + 60.0
    scene = bpy.context.scene
    scene.render.use_motion_blur = kind == "blur"
    with bpy.context.temp_override(window=win()):
        if kind == "alembic":
            bpy.ops.wm.alembic_export(filepath=os.path.join(C["dir"], "a.abc"), start=1, end=11)
        elif kind == "usd":
            bpy.ops.wm.usd_export(filepath=os.path.join(C["dir"], "a.usdc"), export_animation=True)
        elif kind != "nothing":
            bpy.ops.render.render('INVOKE_DEFAULT', animation=kind == "animation")


def _update():
    for ob in bpy.data.objects:
        ob.update_tag()
    for node in C["nodes"].values():
        node.update_tag()
    view3d()[0].tag_redraw()


def s_wait():
    if bpy.app.is_job_running('RENDER') and time.time() < C["until"]:
        _update()                       # the view evaluates during the render
        sim._steps.insert(0, s_wait)


def s_check():
    if not C.pop("again", False):       # and once more after it, as a selection change does
        C["again"] = True
        _update()
        sim._steps[:0] = [_pause(0.4), s_check]
        return
    kind, by_hand = RUNS.pop(0)
    what = f'{kind}, {"changed by hand" if by_hand else "not touched"}'
    now = _keys()
    check(f'{what}: no key made {now}', now == {n: [(1, 0.0), (11, 10.0)] for n in C["nodes"]} == C["keys"])
    if by_hand and kind != "animation":     # that one ends with a frame change of the view
        have = C["nodes"]["moved"].location.x, C["nodes"]["lamp"].energy
        check(f'{what}: the values {have}', have == (3.0, 30.0))
    if RUNS:
        sim._steps.insert(0, s_run)


# --- a frame change of the view ------------------------------------------------------------------------------

def _timeline():
    for area in win().screen.areas:
        if area.type == 'DOPESHEET_EDITOR' and area.spaces.active.mode == 'TIMELINE':
            return area, next(r for r in area.regions if r.type == 'WINDOW')
    raise LookupError("no timeline")


@step
def s_move():
    _build()
    scene = bpy.context.scene
    scene.frame_step = 1
    scene.frame_end = 48
    scene.frame_set(1)
    area, region = _timeline()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.anim.scene_range_frame()
    sim._steps[:0] = [_pause(0.3), s_move_on, _pause(0.3), s_move_go, _pause(0.5), s_move_stop, _pause(0.3), s_move_set,
                      _pause(0.5), s_move_check]


def s_move_on():
    bpy.context.scene.allset_auto_key = True        # the values at frame 1 are noted: 0
    if MOVES[0] == "time slider":
        _area, r = _timeline()
        C["at"] = (r.x + int(r.view2d.view_to_region(6, 0, clip=False)[0]), r.y + r.height // 2)
        ev('MOUSEMOVE', 'NOTHING', x=C["at"][0], y=C["at"][1])


def s_move_go():
    if MOVES[0] == "script":
        bpy.context.scene.frame_set(6)
    elif MOVES[0] == "time slider":
        ev('LEFTMOUSE', 'PRESS', x=C["at"][0], y=C["at"][1])
        ev('LEFTMOUSE', 'RELEASE', x=C["at"][0], y=C["at"][1])
    else:
        with bpy.context.temp_override(window=win()):
            bpy.ops.screen.animation_play()


def s_move_stop():
    if MOVES[0] == "playback":
        with bpy.context.temp_override(window=win()):
            bpy.ops.screen.animation_cancel(restore_frame=False)


def s_move_set():
    C["frame"] = bpy.context.scene.frame_current
    C["shown"] = C["nodes"]["moved"].location.x
    C["nodes"]["moved"].location.x = 0.0
    C["nodes"]["lamp"].energy = 0.0
    bpy.context.view_layer.update()


def s_move_check():
    how, frame, now = MOVES.pop(0), C["frame"], _keys()
    check(f'{how}: another frame {frame}, its values {C["shown"]}', frame != 1 and C["shown"] > 0.5)
    check(f'{how}: the value from frame 1 is keyed {now}', all((frame, 0.0) in keys for keys in now.values()))
    if MOVES:
        sim._steps.insert(0, s_move)


@step
def s_end():
    bpy.context.scene.allset_auto_key = False
    bpy.context.scene.render.engine = 'BLENDER_WORKBENCH'
    bpy.utils.unregister_class(Engine)


run(interval=0.1)
