"""In a real Graph Editor a joint's Rotate curves are its Rotate values, like Maya: the Stats field shows the Rotate a
picked key has, a value typed there, a key moved up on the curve, Tangents > Flat / Linear and Curves > Euler Filter
change that Rotate as Maya's Graph Editor does (a Joint Tool chain along X and a script chain up the world Z)."""

import json
import math
import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, run, setup, step, view3d, win  # noqa: E402

C = {}
AXES = "XYZ"
KEYS = ((1, (10.0, 20.0, 30.0)), (10, (-40.0, 50.0, 70.0)), (20, (0.0, 170.0, 0.0)), (30, (0.0, -170.0, 0.0)))
CHAINS = {"Joint Tool chain": ("tool", ((0, 0, 0), (2, 0, 0), (4, 0, 0))),
          "script chain": ("script", ((0, 0, 0), (0, 0, 2), (0, 0, 4)))}


def mod(name):
    return import_module(f"{MODULE}.{name}")


def cmds():
    return mod("command_line.cmds_shim")


def area():
    return next(a for a in win().screen.areas if a.as_pointer() == C["area"])


def in_editor(fn):
    a = area()
    region = next(r for r in a.regions if r.type == 'WINDOW')
    with bpy.context.temp_override(window=win(), area=a, region=region):
        return fn()


def rotate(frame):
    return tuple(cmds().getAttr(f"joint2.rotate{a}", time=frame) for a in AXES)


def curve(axis):
    """joint2's curve the Graph Editor names Rotate ``axis``."""
    gc = mod("ui.graph_channels")
    arm = bpy.data.objects[C["arm"]]
    pb = arm.pose.bones["joint2"]
    return next(fc for fc in mod("ui.channel_box")._fcurves(pb)
                if fc.data_path.endswith('"].rotation_euler') and '"joint2"' in fc.data_path
                and gc.attr_label(fc) == "Rotate " + AXES[axis])


def pick(axis, frame):
    arm = bpy.data.objects[C["arm"]]
    for fc in mod("ui.channel_box")._fcurves(arm.pose.bones["joint2"]):
        fc.select = False
        for kp in fc.keyframe_points:
            kp.select_control_point = kp.select_left_handle = kp.select_right_handle = False
    fc = curve(axis)
    fc.select = True
    for kp in fc.keyframe_points:
        on = abs(kp.co.x - frame) < 1e-6
        kp.select_control_point = kp.select_left_handle = kp.select_right_handle = on
    area().tag_redraw()


def close(a, b, tol=1e-3):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


@step
def s_setup():
    setup()
    a = view3d()[0]
    C["area"] = a.as_pointer()


def make(how, points):
    def fn():
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob)
        for act in list(bpy.data.actions):
            bpy.data.actions.remove(act)
        area().ui_type = 'VIEW_3D'
        bpy.context.scene.frame_set(1)
        if how == "tool":
            k = mod("operators.units").maya_unit(bpy.context.scene)
            with bpy.context.temp_override(window=win()):
                bpy.ops.allset.joint_tool(points=json.dumps([[c * k for c in p] for p in points]))
        else:
            cmds().select(clear=True)
            for p in points:
                cmds().joint(p=p)
        arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
        C["arm"] = arm.name
        for o in bpy.context.view_layer.objects:
            o.select_set(o == arm)
        bpy.context.view_layer.objects.active = arm
        if bpy.context.mode != 'POSE':
            bpy.ops.object.mode_set(mode='POSE')
        for b in arm.pose.bones:
            b.select = b.name == "joint2"
        arm.data.bones.active = arm.data.bones["joint2"]
        for t, values in KEYS:
            for a, v in zip(AXES, values):
                cmds().setKeyframe("joint2", at="rotate" + a, t=t, v=v)
        area().ui_type = 'FCURVES'
    return fn


def cases(name):
    how, points = CHAINS[name]
    step(make(how, points))
    step(lambda: in_editor(bpy.ops.graph.view_all))

    def stats():
        pick(0, 10)
        text = in_editor(lambda: bpy.context.scene.allset_key_value)
        check(f"{name}: Stats shows the picked key's Rotate X ({text!r})", text.strip() in ("-40", "-40.0", "-40.00"))
        in_editor(lambda: setattr(bpy.context.scene, "allset_key_value", "-25"))
        got = rotate(10)
        check(f"{name}: a value typed in Stats is Rotate X ({got})", close(got, (-25.0, 50.0, 70.0)))
    step(stats)

    def move():
        pick(1, 10)
        in_editor(lambda: bpy.ops.transform.translate(value=(0.0, 5.0, 0.0)))
        got = rotate(10)
        check(f"{name}: a key moved up 5 on the Rotate Y curve is Rotate Y + 5 ({got})",
              close(got, (-25.0, 55.0, 70.0), 0.05))
    step(move)

    def flat():
        pick(2, 10)
        in_editor(lambda: bpy.ops.allset.set_tangent(kind="FLAT", side="BOTH"))
        kp = next(k for k in curve(2).keyframe_points if abs(k.co.x - 10) < 1e-6)
        check(f"{name}: Tangents > Flat levels the Rotate Z key ({kp.handle_left.y - kp.co.y:.6f})",
              abs(kp.handle_left.y - kp.co.y) < 1e-6 and abs(kp.handle_right.y - kp.co.y) < 1e-6)
        got = rotate(10)
        check(f"{name}: ... and keeps its value ({got})", close(got, (-25.0, 55.0, 70.0), 0.05))
    step(flat)

    def euler():
        fc = curve(1)
        for f in (curve(0), fc, curve(2)):
            f.select = True
            for kp in f.keyframe_points:
                kp.select_control_point = True
        res = in_editor(bpy.ops.graph.euler_filter)
        got = [rotate(f)[1] for f in (20, 30)]
        check(f"{name}: Curves > Euler Filter takes the Rotate Y flip from 170 to -170 out ({res}, {got})",
              res == {'FINISHED'} and abs(got[0] - 170.0) < 0.05 and abs(got[1] - 190.0) < 0.05)
    step(euler)


for _name in CHAINS:
    cases(_name)

run()
