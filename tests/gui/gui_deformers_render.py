"""An animation render started from the window, the view redrawing meanwhile, from the first, a middle and the last
frame, several times over and once stopped halfway: every frame has the shapes the view shows at it, and the view has
the shapes of its own frame when the render is over (the deformers of test_deformers_render_one_rule.py). An undo while
the last frame is rendered changes nothing of that; after a render or an export beside the
view the keyed channels changed by hand have their values again."""
import os
import sys
import time

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import sim
import test_deformers_render_one_rule as rows
from sim import check, run, setup, step, view3d, win

Engine = rows.ReadEngine
RUNS = [(6, None), (6, None), (6, None), (6, 6), (6, None), (6, 1), (1, None), (11, None), (6, None), (6, None)]
C = {"until": 0.0, "updates": 0, "want": None, "undo": False}


@step
def s_setup():
    setup()
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        rows.build(6)
        C["want"] = rows.view_frames()
    bpy.utils.register_class(Engine)
    Engine.pause = 0.15
    bpy.context.scene.render.engine = Engine.bl_idname
    bpy.context.preferences.view.render_display_type = 'NONE'


def s_render():
    start, stop = RUNS[0]
    bpy.context.scene.frame_set(start)
    Engine.got, Engine.stop_at = {}, stop
    C["updates"], C["until"] = 0, time.time() + 60.0
    with bpy.context.temp_override(window=win()):
        bpy.ops.render.render('INVOKE_DEFAULT', animation=True)


def s_wait():
    if bpy.app.is_job_running('RENDER') and time.time() < C["until"]:
        for name in ("clusterCurve", "twistSurface"):
            bpy.data.objects[name].update_tag()        # the view evaluates again during the render
        view3d()[0].tag_redraw()
        C["updates"] += 1
        if C["undo"] and Engine.at == 11:
            C["undo"] = False
            sim.ev('Z', 'PRESS', ctrl=True)
            sim.ev('Z', 'RELEASE', ctrl=True)
        sim._steps.insert(0, s_wait)


def s_check():
    start, stop = RUNS.pop(0)
    what = f"{len(RUNS)} left, from frame {start}, stopped at {stop}"
    check(f'{what}: the render ended', not bpy.app.is_job_running('RENDER'))
    check(f'{what}: the view was updated during the render', C["updates"] > 0)
    for frame in rows.FRAMES:
        if stop is None or frame <= stop:
            off = rows.differ(Engine.got.get(frame, {}), C["want"][frame])
            check(f'{what}: frame {frame} {off}', not off)
    off = rows.differ(rows.view(), C["want"][start])
    check(f'{what}: the view at its frame {off}', bpy.context.scene.frame_current == start and not off)
    if RUNS and _undone not in bpy.app.handlers.undo_post:
        sim._steps[:0] = [s_render, s_wait, s_pause, s_check]


def s_pause():
    pass


def _undone(*_args):
    C["came"].append(Engine.at)


@step
def s_undo():
    for text in ("one", "two"):
        bpy.ops.ed.undo_push(message=text)
    bpy.app.handlers.undo_post.append(_undone)
    C["undo"], C["came"], Engine.pause = True, [], 0.4
    area, region = view3d()
    sim.ev('MOUSEMOVE', 'NOTHING', x=region.x + region.width // 2, y=region.y + region.height // 2)
    RUNS.insert(0, (6, None))
    sim._steps[:0] = [s_render, s_wait, s_pause, s_check]


@step
def s_first():
    check(f'the undo came while the last frame was rendered {C["came"]}', C["came"] == [11])
    bpy.app.handlers.undo_post.remove(_undone)
    Engine.pause = 0.15
    sim._steps[:0] = [s_render, s_wait, s_pause, s_check]


# (what runs beside the view, motion blur, engine): the values set by hand are there when it is over
BESIDE = [("still", False, None), ("still", True, 'BLENDER_EEVEE'), ("still", True, 'CYCLES'), ("animation", False, None),
          ("alembic", False, None), ("usd", False, None), ("edit", False, None), ("layer", False, None),
          ("frame", False, None)]


@step
def s_by_hand():
    kind, blur, engine = BESIDE[0]
    scene = bpy.context.scene
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        rows.build(6)
        if kind == "layer":
            rows.UNTOUCHED["layer"]()
            scene.frame_set(6)
        C["want"] = rows.view_frames()
        rows.by_hand()
    C["shown"] = rows.view()
    check(f'{kind}: set by hand {rows.lost()}', not rows.lost())
    scene.render.engine = engine or Engine.bl_idname
    scene.render.use_motion_blur = blur
    scene.eevee.taa_render_samples = 4
    if engine == 'CYCLES':
        scene.cycles.samples = 1
    Engine.got, Engine.at, C["did"], Engine.pause = {}, None, False, 0.5
    C["until"] = time.time() + 60.0
    path = scene.render.filepath
    with bpy.context.temp_override(window=win()):
        if kind == "alembic":
            C["file"] = path + "b.abc"
            bpy.ops.wm.alembic_export(filepath=C["file"], start=1, end=11, curves_as_mesh=True, as_background_job=True)
        elif kind == "usd":
            C["file"] = path + "b.usdc"
            bpy.ops.wm.usd_export('INVOKE_DEFAULT', filepath=C["file"], export_animation=True)
            sim._steps[:0] = [s_pause] * 10 + [s_file]
        else:
            bpy.ops.render.render('INVOKE_DEFAULT', animation=kind == "animation")
    sim._steps.insert(11 if kind == "usd" else 0, s_beside)


def s_file():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'FILE_BROWSER':
                region = next(r for r in area.regions if r.type == 'WINDOW')
                with bpy.context.temp_override(window=window, area=area, region=region):
                    bpy.ops.file.execute()
                return


def _runs():
    return bpy.app.is_job_running('RENDER') or bpy.context.window_manager.is_interface_locked


def s_beside():
    kind = BESIDE[0][0]
    if _runs() and time.time() < C["until"]:
        if kind in ("edit", "frame") and Engine.at == 6 and not C["did"]:
            C["did"] = True
            bpy.context.view_layer.update()
            if kind == "edit":
                bpy.data.objects["ffdMesh"].location.x = 3.0        # by hand while it renders
            else:
                win().scene.frame_set(11)                           # the user goes to another frame
        elif kind in ("still", "layer"):
            bpy.data.objects["ffdMesh"].update_tag()                # the view evaluates during the render
        view3d()[0].tag_redraw()
        sim._steps.insert(0, s_beside)
        return
    sim._steps[:0] = [s_pause, s_pause, s_by_hand_check]


def s_by_hand_check():
    kind, blur, engine = BESIDE.pop(0)
    what = f'{kind} {"motion blur " if blur else ""}{engine or ""}'
    ob = bpy.data.objects["ffdMesh"]
    drawn = ob.evaluated_get(bpy.context.view_layer.depsgraph).matrix_world.translation.x     # nothing asks for it here
    lost = rows.lost()
    if kind == "edit":
        check(f'{what}: the value set while it rendered {ob.location.x}', abs(ob.location.x - 3.0) < 1e-5)
        lost.pop("ffdMesh")
        C["shown"]["ffdMesh"] = [p.__class__((p.x - 2.0, p.y, p.z)) for p in C["shown"]["ffdMesh"]]
    check(f'{what}: the view shows the value at once {drawn}', abs(drawn - ob.location.x) < 1e-5)
    if blur or kind in ("animation", "alembic", "usd"):    # Blender itself reads the keys of every object
        for name in ("wireCurve", "ffdInfluence", "rig"):
            lost.pop(name, None)
    if kind in ("edit", "frame"):
        check(f'{what}: done while it rendered', C["did"])
    if kind == "frame":
        check(f'{what}: at frame {win().scene.frame_current}', win().scene.frame_current == 11)
        C["shown"] = C["want"][11]
    elif kind in ("alembic", "usd"):
        # an export from its window: at its end Blender itself reads every key again, before or after the values set by
        # hand are given back. Those of the deformed objects all stay or all are at their keys, also in the view
        if lost:
            C["shown"] = C["want"][6]
            stayed = [name for name in rows.BY_HAND if name not in (*lost, "wireCurve", "ffdInfluence", "rig")]
            check(f'{what}: every value is at its key, these are not {stayed}', not stayed)
    else:
        check(f'{what}: the values set by hand {lost}', not lost)
    off = rows.differ(rows.view(), C["shown"])
    check(f'{what}: the view {off}', not off)
    if kind in ("alembic", "usd"):
        _write, read, but = rows.EXPORTS[kind]
        got = read(C["file"])
        for frame in rows.FRAMES:
            try:
                rows._same(got[frame], C["want"][frame], [n for n in rows.MAKE if not n.endswith(but)], frame)
                off = None
            except AssertionError as ex:
                off = ex
            check(f'{what}: frame {frame} in the file {off}', off is None)
    elif not engine:
        for frame, got in Engine.got.items():
            off = rows.differ(got, C["want"][frame])
            check(f'{what}: frame {frame} {off}', not off)
        check(f'{what}: rendered {sorted(Engine.got)}', bool(Engine.got))
    if BESIDE:
        sim._steps.insert(0, s_by_hand)


@step
def s_two_windows():
    """Another window shows the same objects in another scene, at another frame; a script exports."""
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        rows.build(6)
    other = bpy.data.scenes.new("other")
    for ob in bpy.context.scene.objects:
        other.collection.objects.link(ob)
    other.frame_set(3)
    with bpy.context.temp_override(window=win()):
        bpy.ops.wm.window_new()
    C["window"] = next(w for w in bpy.context.window_manager.windows if w != win())
    C["window"].scene = other


@step
def s_two_windows_export():
    scene = win().scene
    scene.frame_set(6)
    with bpy.context.temp_override(window=win(), scene=scene):
        rows.by_hand()
        check(f'two windows: set by hand {rows.lost()}', not rows.lost())
        for write, _read, _but in rows.EXPORTS.values():
            write()
            check(f'two windows: right after the export {rows.lost()}', not rows.lost())


@step
def s_two_windows_later():
    check(f'two windows: later {rows.lost()}', not rows.lost())
    scene = C["window"].scene
    with bpy.context.temp_override(window=C["window"]):
        bpy.ops.wm.window_close()
    bpy.data.scenes.remove(scene)


@step
def s_end():
    bpy.context.scene.render.engine = 'BLENDER_WORKBENCH'
    bpy.utils.unregister_class(Engine)


run(interval=0.1)
