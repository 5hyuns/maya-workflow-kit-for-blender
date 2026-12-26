"""Set Key in skeleton Edit mode keys the picked joint, like Maya: the real S key and Shift+W over the viewport with
joint2 picked there key joint2's channels, the same ones S keys in Pose mode; the skeleton object and the other
joints get no key, and the undo step is named like the Pose-mode one.

Z takes the Shift+W keys away again on Blender 5.3. Open on Blender 5.2: Z in skeleton Edit mode leaves the keys (an
undo step of that mode holds the joints only there); the last step holds that as it is, a change fails there."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, load_maya_layout, run, setup, step, view3d, win  # noqa: E402

undo_text = import_module(MODULE + ".command_line.undo_text")
cmds = import_module(MODULE + ".command_line.cmds_shim")
joint_selection = import_module(MODULE + ".operators.joint_selection")
compat = import_module(MODULE + ".compat")

JOINT2 = 'pose.bones["joint2"].'
TEN = sorted([JOINT2 + f"{path}[{i}]" for path in ("location", "rotation_euler", "scale") for i in range(3)]
             + [JOINT2 + "hide[0]"])


def key(type, **mods):
    names = {"ctrl": "LEFT_CTRL", "shift": "LEFT_SHIFT", "alt": "LEFT_ALT"}
    for m in mods:
        ev(names[m], 'PRESS')
    ev(type, 'PRESS', **mods)
    ev(type, 'RELEASE', **mods)
    for m in mods:
        ev(names[m], 'RELEASE')


def centre():
    _a, region = view3d()
    ev('MOUSEMOVE', 'NOTHING', x=region.x + region.width // 2, y=region.y + region.height // 2)


def override():
    area, region = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=region)


def skeleton():
    return bpy.data.objects["skeleton1"]


def curves():
    """{"path[index]": [key times]} of every curve of the skeleton."""
    return {f"{fc.data_path}[{fc.array_index}]": sorted(round(k.co.x) for k in fc.keyframe_points)
            for fc in compat.id_fcurves(skeleton())}


def step_name():
    undo_text._scan()
    return undo_text._stack[-1] if undo_text._stack else None


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_scene():
    bpy.ops.allset.keymap_activate()
    with override():
        cmds.select(clear=True)
        for p in ((0, 0, 0), (0, 3, 0), (0, 6, 0)):
            cmds.joint(p=p)
        arm = bpy.context.object
        arm.name = "skeleton1"
        if arm.mode != 'EDIT':
            bpy.ops.object.mode_set(mode='EDIT')
        joint_selection.select_edit(bpy.context, arm, "joint2")
        bpy.context.scene.frame_set(1)
        bpy.ops.ed.undo_push(message="start")
    check(f"skeleton Edit mode, joint2 picked ({bpy.context.mode}, {joint_selection.edit_picks(skeleton())})",
          bpy.context.mode == 'EDIT_ARMATURE' and joint_selection.edit_picks(skeleton()) == ["joint2"])
    centre()
    key('S')


@step
def s_after_s():
    got = curves()
    check(f"S keyed joint2's ten channels at 1 and nothing else ({sorted(got)})",
          sorted(got) == TEN and all(times == [1] for times in got.values()))
    check(f"S left skeleton Edit mode on ({bpy.context.mode})", bpy.context.mode == 'EDIT_ARMATURE')
    check(f"S: undo step 'Set Key' ({step_name()})", step_name() == "Set Key")
    bpy.context.scene.frame_set(5)
    centre()
    key('W', shift=True)


@step
def s_after_shift_w():
    got = curves()
    moved = sorted(k for k, times in got.items() if times == [1, 5])
    check(f"Shift+W keyed joint2's Translate at 5 ({moved})",
          moved == [JOINT2 + f"location[{i}]" for i in range(3)] and sorted(got) == TEN)
    check(f"Shift+W: undo step 'Set Key on Translate' ({step_name()})", step_name() == "Set Key on Translate")
    centre()
    key('Z')


@step
def s_after_undo():
    got = curves()
    moved = sorted(k for k, times in got.items() if times == [1, 5])
    if bpy.app.version >= (5, 3, 0):
        check(f"Z took the Shift+W keys away, the S keys stay ({got})",
              sorted(got) == TEN and all(times == [1] for times in got.values()))
    else:
        check(f"open (Blender 5.2): Z in skeleton Edit mode leaves the Shift+W keys ({moved})",
              moved == [JOINT2 + f"location[{i}]" for i in range(3)] and sorted(got) == TEN)
    check(f"Z left skeleton Edit mode on with joint2 picked ({bpy.context.mode})",
          bpy.context.mode == 'EDIT_ARMATURE' and joint_selection.edit_picks(skeleton()) == ["joint2"])


run()
