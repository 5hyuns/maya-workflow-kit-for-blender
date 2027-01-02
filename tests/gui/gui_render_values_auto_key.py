"""Keyed channels changed by hand and not keyed yet, on objects with kit deformers (test_deformers_render_one_rule.py),
in the window: with Auto Key on, an export from a script, a still render, an animation render and one with motion blur
make no key, a value changed while it renders does; a key, a curve or an Action changed while the render runs counts,
not the value from before it; each value goes back to its own object when names were swapped meanwhile."""
import os
import sys
import time

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import sim
import test_deformers_render_one_rule as rows
from sim import check, run, setup, step, view3d, win


class Engine(bpy.types.RenderEngine):
    """Goes through the frames of a motion blur when that is on, then takes its time."""
    bl_idname = "ALLSET_TEST_BLUR"
    bl_label = "Blur"
    at = None

    def render(self, depsgraph):
        frame = depsgraph.scene.frame_current
        if depsgraph.scene.render.use_motion_blur:
            for whole, part in ((frame - 1, 0.75), (frame, 0.25), (frame, 0.0)):
                self.frame_set(whole, part)
        Engine.at = frame
        time.sleep(0.4)


AUTO = ["nothing", "alembic", "usd", "still", "blur", "animation", "layer still", "layer alembic", "edit still",
        "edit blur"]
MEANWHILE = ["animation", "blur", "still"]
C = {"until": 0.0}


def _scene(layer=False):
    scene = bpy.context.scene
    scene.tool_settings.use_keyframe_insert_auto = False
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        rows.build(6)
        if layer:
            rows.UNTOUCHED["layer"]()
            scene.frame_set(6)
    scene.render.engine = Engine.bl_idname


def _render(kind):
    scene = bpy.context.scene
    scene.render.use_motion_blur = kind == "blur"
    Engine.at = None
    C["until"] = time.time() + 60.0
    with bpy.context.temp_override(window=win()):
        bpy.ops.render.render('INVOKE_DEFAULT', animation=kind == "animation")


def _keys():
    return {a.name: [(fc.data_path, fc.array_index, len(fc.keyframe_points)) for fc in rows.compat.action_fcurves(a)]
            for a in bpy.data.actions}


def _pause(seconds):
    """Wait that long (Auto Key keys a little later), then the steps after this one."""
    end = time.time() + seconds

    def wait():
        if time.time() < end:
            sim._steps.insert(0, wait)
    return wait


@step
def s_setup():
    setup()
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.utils.register_class(Engine)
    bpy.context.preferences.view.render_display_type = 'NONE'


@step
def s_auto():
    _scene(AUTO[0].startswith("layer"))
    sim._steps[:0] = [_by_hand, _pause(0.3), s_auto_on, _pause(0.5), s_auto_run, s_auto_wait, _pause(0.7), s_auto_check]


def _by_hand():
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        rows.by_hand()


def s_auto_on():
    for name, (_path, value) in rows.BY_HAND.items():       # once more: the new objects had their keys read
        rows._set(name, value)
    bpy.context.view_layer.update()
    bpy.context.scene.tool_settings.use_keyframe_insert_auto = True


def s_auto_run():
    kind = AUTO[0].split()[-1]
    check(f'{AUTO[0]}: set by hand {rows.lost()}', not rows.lost())
    C["keys"], C["done"] = _keys(), False
    if kind in rows.EXPORTS:
        rows.EXPORTS[kind][0]()
    elif kind != "nothing":
        _render(kind)


def s_auto_wait():
    if bpy.app.is_job_running('RENDER') and time.time() < C["until"]:
        bpy.data.objects["clusterCurve"].update_tag()       # the view evaluates during the render
        if AUTO[0].startswith("edit") and Engine.at == 6 and not C["done"]:
            C["done"] = True
            bpy.context.view_layer.update()
            bpy.data.objects["ffdMesh"].location.x = 3.0    # by hand: Auto Key keys this one
        view3d()[0].tag_redraw()
        sim._steps.insert(0, s_auto_wait)


def s_auto_check():
    what = AUTO.pop(0)
    lost = {n: v for n, v in rows.lost().items() if n not in ("rig", "ffdInfluence", "wireCurve")}
    now = _keys()
    if what.startswith("edit"):
        value = lost.pop("ffdMesh", None)
        check(f'Auto Key, {what}: the value set while it rendered {value}', abs((value or 0.0) - 3.0) < 1e-5)
        keys = now.pop("ffdMeshAction")
        check(f'Auto Key, {what}: its key {keys}', ("location", 0, 3) in keys)
    check(f'Auto Key, {what}: the values {lost}', not lost)
    new = {n: [c for c in k if c not in C["keys"].get(n, ())] for n, k in now.items() if k != C["keys"].get(n)}
    check(f'Auto Key, {what}: no key made {new}', not new)
    if AUTO:
        sim._steps.insert(0, s_auto)


def _curve(ob):
    return next(fc for fc in rows.compat.id_fcurves(ob) if fc.data_path == "location" and fc.array_index == 0)


@step
def s_meanwhile():
    _scene()
    sim._steps[:0] = [_pause(0.3), s_meanwhile_run]


def s_meanwhile_run():
    _by_hand()
    C["obs"] = [bpy.data.objects[n] for n in ("ffdMesh", "ffdCVs", "clusterCurve", "ffdSurface", "squashSurface")]
    for ob, value in zip(C["obs"], (5.0, 5.0, 5.0, 6.0, 7.0), strict=True):
        ob.location.x = value
    bpy.context.view_layer.update()
    C["done"] = False
    _render(MEANWHILE[0])
    sim._steps[:0] = [s_change, _pause(0.5), s_meanwhile_check]


def s_change():
    kind = MEANWHILE[0]
    if not bpy.app.is_job_running('RENDER') or time.time() > C["until"]:
        return
    if not C["done"] and Engine.at == (11 if kind == "animation" else 6):
        C["done"] = True
        bpy.context.view_layer.update()
        key, curve, action, one, two = C["obs"]
        key.location.x = 3.0
        key.keyframe_insert("location", index=0, frame=6)
        _curve(curve).keyframe_points.insert(6, 8.0)
        other = bpy.data.objects.new("other", None)
        for frame in (1, 11):
            other.location.x = -2.0
            other.keyframe_insert("location", index=0, frame=frame)
        ad = other.animation_data
        action.animation_data.action = ad.action
        action.animation_data.action_slot = ad.action_slot
        bpy.data.objects.remove(other)
        a, b = one.name, two.name
        one.name = "swap"
        two.name = a
        one.name = b
    sim._steps.insert(0, s_change)


def s_meanwhile_check():
    kind = MEANWHILE.pop(0)
    check(f'{kind}: changed while it rendered', C["done"])
    bpy.context.view_layer.update()
    want = (("a value and its key", 3.0), ("the curve", 8.0), ("another Action", -2.0), ("a swapped name", 6.0),
            ("the other name", 7.0))
    for ob, (what, value) in zip(C["obs"], want, strict=True):
        check(f'{kind}: {what} {ob.location.x}', abs(ob.location.x - value) < 1e-4)
    if MEANWHILE:
        sim._steps.insert(0, s_meanwhile)


@step
def s_end():
    bpy.context.scene.tool_settings.use_keyframe_insert_auto = False
    bpy.context.scene.render.engine = 'BLENDER_WORKBENCH'
    bpy.utils.unregister_class(Engine)


run(interval=0.1)
