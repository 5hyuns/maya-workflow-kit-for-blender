"""An animation render started from the window, the view redrawing meanwhile: a turned cluster on a curve has its own
shape in every frame, and the view has the shape of its frame when the render ends."""
import math
import os
import sys
import time

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import sim
from sim import check, run, setup, step, view3d, win

GOT = {}
C = {"until": 0.0, "updates": 0}


def angle(depsgraph):
    """The line's angle, from the mesh Blender draws it with."""
    pts = [i.matrix_world @ v.co for i in depsgraph.object_instances if i.object.type == 'MESH'
           for v in i.object.data.vertices]
    half = len(pts) // 2
    d = sum(pts[half:], Vector()) - sum(pts[:half], Vector())
    return math.degrees(math.atan2(d.y, d.x))


class ReadEngine(bpy.types.RenderEngine):
    bl_idname = "ALLSET_TEST_READ"
    bl_label = "Read"

    def render(self, depsgraph):
        time.sleep(0.3)                # the view gets its turns
        GOT[depsgraph.scene.frame_current] = angle(depsgraph)


@step
def s_setup():
    setup()
    for ob in list(bpy.data.objects):
        if ob.type != 'CAMERA':
            bpy.data.objects.remove(ob)
    cu = bpy.data.curves.new("line", 'CURVE')
    cu.dimensions, cu.bevel_depth = '3D', 0.05
    sp = cu.splines.new('POLY')
    sp.points.add(1)
    sp.points[0].co, sp.points[1].co = (-1, 0, 0, 1), (1, 0, 0, 1)
    ob = bpy.data.objects.new("line", cu)
    scene = bpy.context.scene
    scene.collection.objects.link(ob)
    for o in bpy.context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.allset.cluster()
    handle = bpy.data.objects["cluster1Handle"]
    handle["allset_envelope"] = 0.5
    for frame, a in ((1, 0.0), (11, 80.0)):
        handle.rotation_euler.z = math.radians(a)
        handle.keyframe_insert("rotation_euler", frame=frame)
    scene.frame_start, scene.frame_end, scene.frame_step = 1, 11, 5
    scene.frame_set(11)
    bpy.utils.register_class(ReadEngine)
    scene.render.engine = ReadEngine.bl_idname
    scene.render.resolution_x = scene.render.resolution_y = 32
    scene.render.filepath = os.path.join(bpy.app.tempdir, "frame_")
    bpy.context.preferences.view.render_display_type = 'NONE'


@step
def s_render():
    check('the view: half of 80 degrees', abs(angle(bpy.context.evaluated_depsgraph_get()) - 40) < .1)
    with bpy.context.temp_override(window=win()):
        bpy.ops.render.render('INVOKE_DEFAULT', animation=True)
    C["until"] = time.time() + 60.0


@step
def s_wait():
    if bpy.app.is_job_running('RENDER') and time.time() < C["until"]:
        bpy.data.objects["line"].update_tag()          # the view evaluates again during the render
        bpy.data.objects["cluster1Handle"].update_tag()
        view3d()[0].tag_redraw()
        C["updates"] += 1
        sim._steps.insert(0, s_wait)


@step
def s_check():
    print("frames", {k: round(v, 2) for k, v in sorted(GOT.items())}, "view updates", C["updates"], flush=True)
    check('the render ended', not bpy.app.is_job_running('RENDER'))
    check('the view was updated during the render', C["updates"] > 0)
    for frame, want in ((1, 0.0), (6, 20.0), (11, 40.0)):
        check(f'frame {frame}: {want:.0f} degrees', abs(GOT.get(frame, 999.0) - want) < .1)
    check('the view still has its frame', bpy.context.scene.frame_current == 11
          and abs(angle(bpy.context.evaluated_depsgraph_get()) - 40) < .1)
    bpy.context.scene.render.engine = 'BLENDER_WORKBENCH'
    bpy.utils.unregister_class(ReadEngine)


run(interval=0.1)
