"""Create Joints (Discussion #768): a press in the Tool Box ends the tool with its chain done and picks that tool; a
mesh made or a skeleton deleted while the tool runs gives no error and the next click goes on. The IK Handle and EP
Curve tools end on the Tool Box too."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, find_button, load_maya_layout, run, setup, step, tap, win  # noqa: E402

GUI_TIMEOUT = 240
C = {"move": None}


def toolbox():
    tb = import_module(MODULE + ".ui.toolbox")
    area = next(a for a in win().screen.areas if tb.is_toolbox(a.spaces.active))
    return area, next(r for r in area.regions if r.type == 'TOOLS')


def view():
    tb = import_module(MODULE + ".ui.toolbox")
    area = max((a for a in win().screen.areas if a.type == 'VIEW_3D' and not tb.is_toolbox(a.spaces.active)),
               key=lambda a: a.width * a.height)
    return area, next(r for r in area.regions if r.type == 'WINDOW')


def running(name):
    return any(op.bl_idname == name for op in win().modal_operators)


def skeletons():
    return [o for o in bpy.context.view_layer.objects if o.type == 'ARMATURE']


def count(ob):
    return len(ob.data.edit_bones if ob.mode == 'EDIT' else ob.data.bones)


def in_view(fn, *args, **kw):
    area, region = view()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        return fn(*args, **kw)


def click(f, g):
    _a, r = view()
    press(r.x + int(r.width * f), r.y + int(r.height * g))


def press(x, y):
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
    ev('LEFTMOUSE', 'PRESS', x=x, y=y)
    ev('LEFTMOUSE', 'RELEASE', x=x, y=y)


def tool_id():
    return bpy.context.workspace.tools.from_space_view3d_mode(bpy.context.mode, create=False).idname


def end_state():
    """(tool, mode, selected joints) after the tool ended."""
    ob = skeletons()[0]
    if ob.mode == 'EDIT':
        picked = [b.name for b in ob.data.edit_bones if b.select_head or b.select]
    else:
        picked = [b.name for b in ob.pose.bones if b.select]
    return tool_id(), ob.mode, sorted(picked)


def clean():
    if bpy.context.mode != 'OBJECT':
        in_view(bpy.ops.object.mode_set, mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)


setup()


@step
def s_layout():
    load_maya_layout()


step(find_button(toolbox, lambda path, command: "builtin.move" in command, C, "move", step_px=6, x_frac=0.5))


@step
def s_start():
    check(f"the Tool Box has the Move tool ({C['move']})", C["move"] is not None)
    clean()
    in_view(bpy.ops.allset.joint_tool, 'INVOKE_DEFAULT')
    click(0.30, 0.40)


@step
def s_second():
    click(0.45, 0.50)


@step
def s_to_tool_box():
    check("two joints, the tool runs", count(skeletons()[0]) == 2 and running("ALLSET_OT_joint_tool"))
    press(*C["move"])


@step
def s_left():
    check("a press in the Tool Box ends the Joint Tool", not running("ALLSET_OT_joint_tool"))
    check(f"the chain is kept ({count(skeletons()[0])})", count(skeletons()[0]) == 2)


@step
def s_tool():
    C["by_button"] = end_state()
    check(f"the Move tool is chosen ({tool_id()})", tool_id() == "builtin.move")
    click(0.6, 0.6)


@step
def s_no_more():
    check("a click places no more joints", len(skeletons()) == 1 and count(skeletons()[0]) == 2)
    clean()
    in_view(bpy.ops.wm.tool_set_by_id, name="builtin.select_box")
    in_view(bpy.ops.allset.joint_tool, 'INVOKE_DEFAULT')
    click(0.30, 0.40)


@step
def s_key_second():
    click(0.45, 0.50)
    tap('W')


@step
def s_key_wait():
    pass


@step
def s_key_same():
    check(f"the button leaves what W leaves ({C['by_button']}, {end_state()})", C["by_button"] == end_state())
    clean()
    in_view(bpy.ops.allset.joint_tool, 'INVOKE_DEFAULT')
    click(0.30, 0.40)


@step
def s_cube():
    def make():
        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.mesh.primitive_cube_add()
    in_view(make)
    check("a mesh is active", bpy.context.active_object.type == 'MESH')
    click(0.45, 0.50)


@step
def s_goes_on():
    cube = next(o for o in bpy.data.objects if o.type == 'MESH')
    check("the tool still runs", running("ALLSET_OT_joint_tool"))
    check(f"the click goes on with the chain ({count(skeletons()[0])})", count(skeletons()[0]) == 2)
    check(f"the mesh stays in Object Mode ({cube.mode})", cube.mode == 'OBJECT')

    def again():
        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.context.view_layer.objects.active = cube
    in_view(again)
    _a, r = view()
    ev('MOUSEMOVE', 'NOTHING', x=r.x + r.width // 2, y=r.y + r.height // 5)
    tap('RET')


@step
def s_enter():
    ob = skeletons()[0]
    check(f"Enter ends the tool with the skeleton in Pose mode ({ob.mode})",
          not running("ALLSET_OT_joint_tool") and ob.mode == 'POSE')
    clean()
    in_view(bpy.ops.allset.joint_tool, 'INVOKE_DEFAULT')
    click(0.30, 0.40)


@step
def s_delete():
    def delete():
        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.delete()
    in_view(delete)
    check("the skeleton is deleted", not skeletons())
    click(0.45, 0.50)


@step
def s_new():
    check(f"the next click starts a new skeleton ({[count(o) for o in skeletons()]})",
          [count(o) for o in skeletons()] == [1])
    press(*C["move"])


@step
def s_ik():
    clean()
    in_view(bpy.ops.allset.ik_handle, 'INVOKE_DEFAULT')


@step
def s_ik_runs():
    check("the IK Handle Tool runs", running("ALLSET_OT_ik_handle"))
    press(*C["move"])


@step
def s_ik_left():
    check("a press in the Tool Box ends the IK Handle Tool", not running("ALLSET_OT_ik_handle"))
    in_view(bpy.ops.allset.ik_handle, 'INVOKE_DEFAULT')


@step
def s_ik_key():
    _a, r = view()
    ev('MOUSEMOVE', 'NOTHING', x=r.x + r.width // 2, y=r.y + r.height // 2)
    tap('E')


@step
def s_ik_key_left():
    check(f"E ends it and picks Rotate ({tool_id()})",
          not running("ALLSET_OT_ik_handle") and tool_id() == "builtin.rotate")


run()
