"""A joint's jointOrient reads the same in the Attribute Editor and the script command getAttr, like Maya: a Joint
Tool chain bent at the elbow shows the turn on the bent joint in both, a script chain reads 0 0 0 in both, and
after Orient Joint both read the new value."""
import json
import math
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
ae_rows = import_module(kit.MODULE + ".ui.ae_rows")


def _clean():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    cmds.select(cl=True)


def _tool_chain():
    _clean()
    k = import_module(kit.MODULE + ".operators.units").maya_unit(bpy.context.scene)
    pts = [[c * k for c in p] for p in ((0.0, 0.0, 0.0), (0.0, 0.0, 4.0), (0.0, 2.0, 4.0))]
    assert bpy.ops.allset.joint_tool(points=json.dumps(pts)) == {'FINISHED'}
    return bpy.context.object


def _script_chain():
    _clean()
    for p in ((0, 0, 0), (0, 4, 0), (2, 4, 0)):
        cmds.joint(p=p)
    return bpy.context.object


def _readings(arm):
    out = {}
    for pb in arm.pose.bones:
        ae = [round(math.degrees(v), 3) for v in ae_rows.joint_orient(pb)]
        script = [round(v, 3) for v in cmds.getAttr(pb.name + ".jointOrient")[0]]
        single = [round(cmds.getAttr(f"{pb.name}.jointOrient{a}"), 3) for a in "XYZ"]
        out[pb.name] = (ae, script, single)
    return out


def _agree(readings):
    for name, (ae, script, single) in readings.items():
        assert ae == script == single, (name, ae, script, single)


def test_attribute_editor_and_getattr_agree():
    tool = _readings(_tool_chain())
    _agree(tool)
    assert any(abs(v) > 1.0 for v in tool["joint2"][0]), tool          # the bent joint carries a turn
    script = _readings(_script_chain())
    _agree(script)
    assert all(r[1] == [0.0, 0.0, 0.0] for r in script.values()), script


def test_after_orient_joint_both_read_the_new_value():
    arm = _script_chain()
    before = _readings(arm)
    bpy.ops.object.mode_set(mode='POSE')
    for pb in arm.pose.bones:
        pb.select = pb.name == "joint1"
    assert bpy.ops.allset.menu_item(item="Skeleton/Orient Joint") == {'FINISHED'}
    after = _readings(arm)
    _agree(after)
    assert after != before, (before, after)
