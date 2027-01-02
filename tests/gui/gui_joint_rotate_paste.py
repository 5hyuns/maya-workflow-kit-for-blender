"""Ctrl+C and Ctrl+V in a real Graph Editor go by channel, like Maya: Rotate and Translate keys 10 20 30 of a joint
whose axes lie off its bone, or whose X runs down its bone, paste onto a cube as 10 20 30; the cube's keys paste onto the
joint the same way; a pose goes back onto its joints with a joint without keys picked along; one Ctrl+Z takes the
paste back."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, run, setup, step, view3d, win  # noqa: E402

GUI_TIMEOUT = 300
C = {}
KEYS = ((1, (10.0, 20.0, 30.0)), (10, (-40.0, 50.0, 70.0)))
OLD = ((1, (1.0, 2.0, 3.0)), (10, (4.0, 5.0, 6.0)))
CHAINS = {"off axis": ((0, 0, 0), (2, 1, 0.5), (4, 1, 2)), "along X": ((0, 0, 0), (2, 0, 0), (4, 0, 0))}


def mod(name):
    return import_module(f"{MODULE}.{name}")


def cmds():
    return mod("command_line.cmds_shim")


def area():
    return next(a for a in win().screen.areas if a.as_pointer() == C["area"])


def ctrl(key):
    r = next(r for r in area().regions if r.type == 'WINDOW')
    ev('MOUSEMOVE', 'NOTHING', x=r.x + r.width // 2, y=r.y + r.height // 2)
    ev('LEFT_CTRL', 'PRESS', ctrl=True)
    ev(key, 'PRESS', ctrl=True)
    ev(key, 'RELEASE', ctrl=True)
    ev('LEFT_CTRL', 'RELEASE')


def shown(name):
    """Rotate and Translate X Y Z at the two key times."""
    return [tuple(round(cmds().getAttr(f"{name}.{attr}{a}", time=t), 2) for a in "XYZ")
            for attr in ("rotate", "translate") for t, _v in KEYS]


def close(got, rows):
    return all(abs(x - y) < 0.02 for g, (_t, v) in zip(got, tuple(rows) * 2) for x, y in zip(g, v))


def key(name, rows):
    for t, values in rows:
        for a, v in zip("XYZ", values):
            for attr in ("rotate", "translate"):
                cmds().setKeyframe(name, at=attr + a, t=t, v=v)


def pick(name):
    """Select the cube or the joint alone and its keys."""
    arm, cube = bpy.data.objects[C["arm"]], bpy.data.objects["cube"]
    joint = name != "cube"
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for o in bpy.context.view_layer.objects:
        o.select_set(o == (arm if joint else cube))
    bpy.context.view_layer.objects.active = arm if joint else cube
    if joint:
        bpy.ops.object.mode_set(mode='POSE')
        for b in arm.pose.bones:
            b.select = b.name == name
        arm.data.bones.active = arm.data.bones[name]
    for fc in mod("ui.channel_box")._fcurves(arm if joint else cube) or ():
        for kp in fc.keyframe_points:
            kp.select_control_point = kp.select_left_handle = kp.select_right_handle = True
    bpy.context.scene.frame_set(1)
    area().tag_redraw()


@step
def s_setup():
    setup()
    C["area"] = view3d()[0].as_pointer()


def make(points, joint_rows, cube_rows):
    def fn():
        area().ui_type = 'VIEW_3D'
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob)
        for act in list(bpy.data.actions):
            bpy.data.actions.remove(act)
        with bpy.context.temp_override(window=win()):
            bpy.ops.mesh.primitive_cube_add()
        bpy.context.view_layer.objects.active.name = "cube"
        cmds().select(clear=True)
        for p in points:
            cmds().joint(p=p)
        C["arm"] = next(o for o in bpy.data.objects if o.type == 'ARMATURE').name
        key("joint2", joint_rows)
        key("cube", cube_rows)
        area().ui_type = 'FCURVES'
        bpy.ops.ed.undo_push(message="scene")
    return fn


def cases(kind, points):
    for source, target in (("joint2", "cube"), ("cube", "joint2")):
        tag = f"{kind}, {source} onto {target}"
        step(make(points, KEYS if source == "joint2" else OLD, KEYS if source == "cube" else OLD))
        step(lambda source=source: pick(source))
        step(lambda: ctrl('C'))
        step(lambda target=target: pick(target))
        step(lambda: bpy.ops.ed.undo_push(message="picked"))
        step(lambda: ctrl('V'))
        step(lambda tag=tag, target=target: check(f"{tag}: Ctrl+C / Ctrl+V give 10 20 30 ({shown(target)})",
                                                  close(shown(target), KEYS)))
        step(lambda: ctrl('Z'))
        step(lambda tag=tag, target=target: check(f"{tag}: one Ctrl+Z takes the paste back ({shown(target)})",
                                                  close(shown(target), OLD)))


for _kind, _points in CHAINS.items():
    cases(_kind, _points)


def pick_rig(active):
    """All three joints picked, ``active`` (0, 1, 2) last, and every key; the current time is 1."""
    arm = bpy.data.objects[C["arm"]]
    pick("joint1")
    for b in arm.pose.bones:
        b.select = True
    arm.data.bones.active = arm.pose.bones[active].bone
    bpy.context.scene.frame_set(1)
    area().tag_redraw()


def rig_keys():
    """{joint: the times and values of its Rotate X} (None: no keys)."""
    out = {}
    for name in ("joint1", "joint2", "joint3"):
        times = cmds().keyframe(f"{name}.rotateX", query=True, timeChange=True) or ()
        out[name] = [(int(t), round(cmds().getAttr(f"{name}.rotateX", time=t), 1)) for t in times] or None
    return out


# a pose copied and pasted back later with a joint without keys picked along
for _active in (0, 1, 2):
    step(make(((0, 0, 0), (2, 1, 0.5), (4, 1, 2)), (), ()))
    step(lambda: [cmds().setKeyframe(name, at="rotateX", t=t, v=v + add) for name, add in (("joint1", 0), ("joint3", 40))
                  for t, v in ((1, 10.0), (10, 20.0))])
    step(lambda active=_active: pick_rig(active))
    step(lambda: ctrl('C'))
    step(lambda: (bpy.context.scene.frame_set(21), bpy.ops.ed.undo_push(message="picked")))
    step(lambda: ctrl('V'))
    step(lambda active=_active: check(
        f"rig, joint {active + 1} active: each joint takes its own keys ({rig_keys()})",
        rig_keys() == {"joint1": [(1, 10.0), (10, 20.0), (21, 10.0), (30, 20.0)], "joint2": None,
                       "joint3": [(1, 50.0), (10, 60.0), (21, 50.0), (30, 60.0)]}))
    step(lambda: ctrl('Z'))
    step(lambda active=_active: check(
        f"rig, joint {active + 1} active: one Ctrl+Z takes the paste back ({rig_keys()})",
        rig_keys() == {"joint1": [(1, 10.0), (10, 20.0)], "joint2": None, "joint3": [(1, 50.0), (10, 60.0)]}))

run()
