"""Set Key on Translate / Rotate / Scale by their real keys, Key > Cut Keys clicked and the Time Slider's Delete,
on channels with flags.

Real key events over the viewport: Shift+W with Translate Y nonkeyable (shown grey in the Channel Box) and Translate
Z hidden keys Translate X, Y and Z, like Maya; Shift+E and Shift+R do the same for their group; Shift+W with
Translate Y locked keys Translate X and Z, and nothing with all three locked. Then Key > Cut Keys, run like a click
on its row: the keyable Translate X loses its keys, the grey Translate Y and the hidden Translate Z keep theirs.
The Time Slider's Delete at time 10 does the same with the keys at 10."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, load_maya_layout, run, setup, step, view3d, win  # noqa: E402

cmds = import_module(MODULE + ".command_line.cmds_shim")
compat = import_module(MODULE + ".compat")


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


def cube(name):
    """A new cube ``name``, the only selected object."""
    with override():
        for ob in bpy.context.scene.objects:
            ob.select_set(False)
        bpy.ops.mesh.primitive_cube_add()
        bpy.context.object.name = name
        bpy.context.scene.frame_set(1)
    return bpy.data.objects[name]


def grey_y_hidden_z(name, prefix):
    cmds.setAttr(f"{name}.{prefix}y", k=False)
    cmds.setAttr(f"{name}.{prefix}y", cb=True)
    cmds.setAttr(f"{name}.{prefix}z", k=False)
    cmds.setAttr(f"{name}.{prefix}z", cb=False)


def keyed(name):
    """{curve: its key times} of object ``name``."""
    return {f"{fc.data_path}[{fc.array_index}]": [round(k.co.x) for k in fc.keyframe_points]
            for fc in compat.id_fcurves(bpy.data.objects[name])}


def three(path, times=(1,)):
    return {f"{path}[{i}]": list(times) for i in range(3)}


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_translate():
    bpy.ops.allset.keymap_activate()
    cube("pCube1")
    grey_y_hidden_z("pCube1", "t")
    centre()
    key('W', shift=True)


@step
def s_rotate():
    got = keyed("pCube1")
    check(f"Shift+W with Translate Y nonkeyable and Translate Z hidden keys X, Y and Z ({got})",
          got == three("location"))
    cube("pCube2")
    grey_y_hidden_z("pCube2", "r")
    centre()
    key('E', shift=True)


@step
def s_scale():
    got = keyed("pCube2")
    check(f"Shift+E with Rotate Y nonkeyable and Rotate Z hidden keys X, Y and Z ({got})",
          got == three("rotation_euler"))
    cube("pCube3")
    grey_y_hidden_z("pCube3", "s")
    centre()
    key('R', shift=True)


@step
def s_locked():
    got = keyed("pCube3")
    check(f"Shift+R with Scale Y nonkeyable and Scale Z hidden keys X, Y and Z ({got})", got == three("scale"))
    cube("pCube4")
    cmds.setAttr("pCube4.ty", lock=True)
    centre()
    key('W', shift=True)


@step
def s_all_locked():
    got = keyed("pCube4")
    check(f"Shift+W with Translate Y locked keys X and Z ({got})", got == {"location[0]": [1], "location[2]": [1]})
    cube("pCube5")
    for axis in "xyz":
        cmds.setAttr(f"pCube5.t{axis}", lock=True)
    centre()
    key('W', shift=True)


@step
def s_cut():
    got = keyed("pCube5")
    check(f"Shift+W with Translate X, Y and Z locked keys nothing ({got})", got == {})
    cube("pCube6")
    for axis in "xyz":
        for frame, value in ((1, 1.0), (10, 2.0)):
            cmds.setKeyframe("pCube6", at="t" + axis, t=frame, v=value)
    grey_y_hidden_z("pCube6", "t")
    with override():
        bpy.ops.allset.menu_item(item="Key/Cut Keys", clicked=True)     # a click on the menu row
    got = keyed("pCube6")
    check(f"Key > Cut Keys leaves the nonkeyable Translate Y and the hidden Translate Z their keys ({got})",
          got == {"location[1]": [1, 10], "location[2]": [1, 10]})
    cube("pCube7")
    for axis in "xyz":
        for frame, value in ((1, 1.0), (10, 2.0)):
            cmds.setKeyframe("pCube7", at="t" + axis, t=frame, v=value)
    grey_y_hidden_z("pCube7", "t")
    with override():
        bpy.context.scene.frame_set(10)
        bpy.ops.allset.time_keys('INVOKE_DEFAULT', action="DELETE")     # the row of the Time Slider's menu


@step
def s_slider_delete():
    got = keyed("pCube7")
    check(f"the Time Slider's Delete at 10 takes the keyable Translate X's key alone ({got})",
          got == {"location[0]": [1], "location[1]": [1, 10], "location[2]": [1, 10]})


run()
