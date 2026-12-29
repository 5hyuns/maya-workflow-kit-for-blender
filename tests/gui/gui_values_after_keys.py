"""In a real UI: Translate Y, set to 5 with no key, still reads 5 while the view is drawn again after keys of Translate X
were deleted at one frame or in a range, or pasted; a range Paste goes to the start of the range. Once the time changed,
and after Undo and Redo, Translate Y reads its curve. The cases run with Auto Key off and on: it adds no key. All
entries: tests/test_values_after_keys_one_rule.py."""
import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, load_maya_layout, run, setup, step, view3d, win  # noqa: E402

C = {}


def mod(name):
    return import_module(MODULE + "." + name)


def ob():
    return bpy.data.objects["pCube1"]


def cmds():
    return mod("command_line.cmds_shim")


def ty():
    return round(cmds().getAttr("pCube1.ty"), 4)


def times():
    fc = mod("ui.channel_box").channel_fcurves(ob(), "tx")[0]
    return [round(kp.co.x, 3) for kp in fc.keyframe_points]


def y_times():
    fc = mod("ui.channel_box").channel_fcurves(ob(), "ty")[0]
    return [round(kp.co.x, 3) for kp in fc.keyframe_points]


def override():
    area, region = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=region)


def slider(action, span=None):
    wm = bpy.context.window_manager
    with override():
        if span:
            wm.allset_time_range, wm.allset_time_range_on = span, True
        bpy.ops.allset.time_keys('EXEC_DEFAULT', True, action=action)
        wm.allset_time_range_on = False


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_cube():
    with override():
        bpy.ops.allset.create(kind='CUBE')


def case(name, act, want_y, want_times, auto=False):
    name += ", Auto Key on" if auto else ""

    def s_scene():
        scene = bpy.context.scene
        scene.allset_auto_key = False
        with override():
            ob().animation_data_clear()
            for t, v in ((1, 1), (10, 2), (20, 3)):
                cmds().setKeyframe("pCube1", at="tx", t=t, v=v)
            for t, v in ((1, 1), (20, 3)):
                cmds().setKeyframe("pCube1", at="ty", t=t, v=v)
            scene.frame_set(1)
            scene.frame_set(10)
            cb, scope = mod("ui.channel_box"), mod("operators.key_scope")
            fc = cb.channel_fcurves(ob(), "tx")[0]
            scope.copy_picked(bpy.context, [(fc, [fc.keyframe_points[0]])], on=[ob()], start=1, end=5)
            cmds().setAttr("pCube1.ty", 5)
            bpy.context.view_layer.update()
            scene.allset_auto_key = auto
            bpy.ops.ed.undo_push(message="Set")

    def s_act():
        C["before"] = ty()
        act()

    def s_wait():
        for area in win().screen.areas:
            area.tag_redraw()

    def s_check():
        got = (C["before"], ty(), times())
        check(f"{name}: Translate Y 5 reads {want_y} once drawn again, Translate X keyed at {want_times} ({got})",
              got == (5.0, want_y, want_times))
        check(f"{name}: no key on Translate Y ({y_times()})", y_times() == [1.0, 20.0])
        with override():
            if name.startswith("cutKey"):       # the Time Slider's operator pushed its own step
                bpy.ops.ed.undo_push(message="After")
            bpy.context.scene.frame_set(11)
            bpy.context.scene.frame_set(10)
        check(f"{name}: after the time changed Translate Y reads its curve ({ty()})", ty() == 1.9211)

    def s_undo():
        with override():
            bpy.ops.ed.undo()

    def s_undo_check():
        check(f"{name}: undo brings the key at 10 back ({times()})", times() == [1.0, 10.0, 20.0])
        check(f"{name}: Translate Y reads its curve after undo ({ty()})", ty() == 1.9211)
        with override():
            bpy.ops.ed.redo()

    def s_redo_check():
        check(f"{name}: redo takes it again ({times()})", times() == want_times)
        check(f"{name}: Translate Y reads its curve after redo ({ty()}), its keys as before ({y_times()})",
              (ty(), y_times()) == (1.9211, [1.0, 20.0]))
    for f in (s_scene, s_act, s_wait, s_check, s_undo, s_undo_check, s_redo_check):
        step(f)


for _auto in (False, True):
    case("Time Slider Delete", lambda: slider("DELETE"), 5.0, [1.0, 20.0], _auto)
    case("Time Slider Delete, 8 to 12", lambda: slider("DELETE", (8, 12)), 5.0, [1.0, 20.0], _auto)
    case("cutKey -t 10", lambda: cmds().cutKey("pCube1", t=10), 5.0, [1.0, 20.0], _auto)
    case("cutKey -t 8:12", lambda: cmds().cutKey("pCube1", t=(8, 12)), 5.0, [1.0, 20.0], _auto)
    case("Time Slider Paste, 8 to 12", lambda: slider("PASTE", (8, 12)), 5.0, [1.0, 8.0, 20.0], _auto)

run()
