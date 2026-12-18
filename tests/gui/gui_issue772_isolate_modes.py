"""Ctrl+1 (Isolate Select) in a real UI in every 3D View mode: Object Mode with and without a selection, component
(Edit) mode of a mesh, curve, armature and lattice, Pose Mode and the paint modes (Sculpt Mode keeps Blender's Ctrl+1). Each time Ctrl+1 enters
Isolate Select and Ctrl+1 again leaves it; with nothing selected the isolated view shows nothing, like Maya. ALLSET_772_LAYOUT=maya runs the same in the Maya layout."""

import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import check, ev, load_maya_layout, run, screenshot, setup, step, view3d, win  # noqa: E402

MAYA_LAYOUT = os.environ.get("ALLSET_772_LAYOUT", "") == "maya"
C = {}


def ctrl_one():
    area, region = view3d()
    x, y = region.x + region.width // 2, region.y + region.height // 2
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
    ev('LEFT_CTRL', 'PRESS')
    ev('ONE', 'PRESS', ctrl=True)
    ev('ONE', 'RELEASE', ctrl=True)
    ev('LEFT_CTRL', 'RELEASE')


def space():
    return view3d()[0].spaces.active


def override():
    area, region = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=region)


@step
def s_setup():
    setup()
    if MAYA_LAYOUT:
        load_maya_layout()


step(lambda: None)


@step
def s_scene():
    with override():
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    scene = bpy.context.scene
    me = bpy.data.meshes.new("cube")
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    bm.to_mesh(me)
    bm.free()
    cube = bpy.data.objects.new("pCube1", me)
    cube.location = (-3, 0, 0)
    other = bpy.data.objects.new("pCube2", me)
    other.location = (3, 0, 0)
    cu = bpy.data.curves.new("curve", 'CURVE')
    sp = cu.splines.new('BEZIER')
    sp.bezier_points.add(1)
    sp.bezier_points[1].co = (1, 1, 0)
    curve = bpy.data.objects.new("curve1", cu)
    arm = bpy.data.objects.new("joint1", bpy.data.armatures.new("arm"))
    lat = bpy.data.objects.new("ffd1Lattice", bpy.data.lattices.new("lat"))
    for ob in (cube, other, curve, arm, lat):
        scene.collection.objects.link(ob)
    with override():
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode='EDIT')
        b = arm.data.edit_bones.new("j")
        b.tail = (0, 0, 1)
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in scene.objects:
        ob.select_set(False)


CASES = (
    ("Object Mode, pCube1 selected", "pCube1", 'OBJECT', True),
    ("Object Mode, nothing selected", "pCube1", 'OBJECT', False),
    ("mesh component mode", "pCube1", 'EDIT', True),
    ("curve component mode", "curve1", 'EDIT', True),
    ("joint component mode", "joint1", 'EDIT', True),
    ("lattice component mode", "ffd1Lattice", 'EDIT', True),
    ("Pose Mode", "joint1", 'POSE', True),
    ("Weight Paint", "pCube1", 'WEIGHT_PAINT', True),
    ("Vertex Paint", "pCube1", 'VERTEX_PAINT', True),
    ("Texture Paint", "pCube1", 'TEXTURE_PAINT', True),
)


def add_case(label, name, mode, sel):
    def enter():
        with override():
            if bpy.context.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            for ob in bpy.context.scene.objects:
                ob.select_set(False)
            ob = bpy.data.objects[name]
            bpy.context.view_layer.objects.active = ob
            ob.select_set(True)
            if mode != 'OBJECT':
                bpy.ops.object.mode_set(mode=mode)
            elif not sel:
                ob.select_set(False)
        C["mode"] = bpy.context.mode

    def press():
        ctrl_one()

    def isolated():
        on = space().local_view is not None
        check(f"{label}: Ctrl+1 = Isolate Select ({C['mode']}, {on})", on)
        if on and not sel:
            shown = sorted(o.name for o in bpy.context.scene.objects if o.local_view_get(space()))
            check(f"{label}: ... the view shows nothing ({shown})", shown == [])
            if os.environ.get("ALLSET_GUI_SHOTS"):
                screenshot(os.path.join(os.environ["ALLSET_GUI_SHOTS"], "gui_issue772_isolate_nothing.png"))
            check(f"{label}: ... no helper object is left ({len(bpy.data.objects)})",
                  len(bpy.data.objects) == 5 and all(o.name != "allset_isolate_nothing" for o in bpy.data.objects))
        if on:
            ctrl_one()

    def left():
        if not C.get("was_on"):
            return
        off = space().local_view is None
        check(f"{label}: Ctrl+1 again leaves Isolate Select ({off})", off)
        if not off:
            with override():
                bpy.ops.view3d.localview(frame_selected=False)

    for fn in (enter, lambda: None, press, lambda: None, lambda: C.update(was_on=space().local_view is not None),
               isolated, lambda: None, left):
        step(fn)


for case in CASES:
    add_case(*case)

run()
