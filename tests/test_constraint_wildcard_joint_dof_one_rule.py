"""Constraint nodes in name wildcards and a joint's degrees of freedom, like Maya.

Constraint nodes (one rule: cmds_misc.match_nodes lists them by the name the Channel Box INPUTS and ls -type
constraint give, cb_inputs.constraint_node_name):
- A constraint node is named after the constrained object: parentConstraint pCube1 pCube2 makes
  pCube2_parentConstraint1. ls "*Constraint*", ls "pCube2_*" and select "*parentConstraint*" find it, in name order,
  case-sensitive (ls "*constraint*" = []); ls "pCube1_*" finds nothing (the name is the constrained object's).
- pointConstraint after parentConstraint on the same object fails with "Object is already connected." and makes
  nothing.

Joint degrees of freedom (one rule: joint_frames.joint_dof reads them, joint_frames.set_joint_dof writes them):
- joint -e -dof "xz" leaves Y out (jointType xz, jointTypeY off), -dof "" leaves every axis out, -q -dof reads them
  ('xyz' for a new joint). Blender keeps them as the bone's IK locks (Maya X = bone Y, Y = bone Z, Z = bone X).
- joint has no -tgl / -d flag: both are an "Invalid flag" error and change nothing.
The entries: the script commands, the same lines run from the Command Line (runner.run) and getAttr."""

import ast
from importlib import import_module

import bpy

import kit
import test_owner_routes as ro

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
runner = import_module(kit.MODULE + ".command_line.runner")


def _win():
    win = bpy.context.window_manager.windows[0]
    return bpy.context.temp_override(window=win, screen=win.screen)


def _run(line):
    return runner.run(line, remember=False)


def _result(line):
    got = _run(line)
    assert not got.error, (line, got)
    return ast.literal_eval(got.text[len("# Result: "):-2])


def _cubes(n=3):
    ro._clean()
    for _ in range(n):
        cmds.polyCube()
    cmds.select(cl=True)


def _two_nodes():
    """parentConstraint pCube1 -> pCube2, pointConstraint pCube1 -> pCube3."""
    _cubes()
    assert cmds.parentConstraint("pCube1", "pCube2") == ["pCube2_parentConstraint1"]
    assert cmds.pointConstraint("pCube1", "pCube3") == ["pCube3_pointConstraint1"]
    cmds.select(cl=True)


def _ls_entries(pattern):
    return {"cmds.ls": cmds.ls(pattern), "Command Line ls": _result(f"cmds.ls({pattern!r})")}


def _select_entries(pattern):
    out = {}
    cmds.select(cl=True)
    cmds.select(pattern)
    out["cmds.select"] = cmds.ls(sl=True)
    cmds.select(cl=True)
    got = _run(f"cmds.select({pattern!r})")
    assert not got.error, got
    out["Command Line select"] = cmds.ls(sl=True)
    cmds.select(cl=True)
    return out


def _same(results, want):
    for how, got in results.items():
        assert got == want, (how, got, want)


BOTH = ["pCube2_parentConstraint1", "pCube3_pointConstraint1"]


def test_constraint_wildcards():
    with _win():
        _two_nodes()
        _same(_ls_entries("*Constraint*"), BOTH)
        _same(_ls_entries("*Constraint1"), BOTH)
        _same(_ls_entries("*parentConstraint*"), BOTH[:1])
        _same(_ls_entries("pCube2_*"), BOTH[:1])
        _same(_ls_entries("pCube1_*"), [])
        _same(_ls_entries("*constraint*"), [])           # case-sensitive
        assert cmds.ls(type="constraint") == BOTH
        assert cmds.ls("*Constraint*", type="constraint") == BOTH
        _same(_select_entries("*parentConstraint*"), BOTH[:1])
        _same(_select_entries("*Constraint*"), BOTH)
        _same(_select_entries("pCube3_*"), BOTH[1:])
        assert "pCube2_parentConstraint1" in cmds.ls("pCube*")
    ro._clean()


def test_point_after_parent_fails():
    with _win():
        _cubes(2)
        assert cmds.parentConstraint("pCube1", "pCube2") == ["pCube2_parentConstraint1"]
        try:
            cmds.pointConstraint("pCube1", "pCube2")
        except RuntimeError as e:
            assert "Object is already connected." in str(e), e
        else:
            raise AssertionError("pointConstraint after parentConstraint made a node")
        _same(_ls_entries("*Constraint*"), ["pCube2_parentConstraint1"])
        _same(_ls_entries("pCube2_*"), ["pCube2_parentConstraint1"])
    ro._clean()


# --- joint degrees of freedom ----------------------------------------------------------------------------------------

def _joints():
    ro._clean()
    cmds.select(cl=True)
    assert cmds.joint(p=(0, 0, 0)) == "joint1"
    assert cmds.joint(p=(0, 2, 0)) == "joint2"


def _locks(name="joint1"):
    pb = bpy.data.objects[_arm_of(name)].pose.bones[name]
    return tuple(bool(getattr(pb, "lock_ik_" + a)) for a in "xyz")


def _arm_of(name):
    return next(o.name for o in bpy.data.objects if o.type == 'ARMATURE' and name in o.data.bones)


def _reads(name="joint1"):
    """The degrees of freedom each reading gives."""
    return {
        "joint -q -dof": cmds.joint(name, q=True, dof=True),
        "Command Line joint -q -dof": _result(f"cmds.joint({name!r}, q=True, dof=True)"),
        "getAttr jointType": cmds.getAttr(f"{name}.jointType"),
        "getAttr jointTypeX/Y/Z": "".join(a for a in "xyz" if cmds.getAttr(f"{name}.jointType{a.upper()}")),
    }


def test_joint_dof():
    with _win():
        _joints()
        _same(_reads(), "xyz")
        assert _locks() == (False, False, False)
        cmds.joint("joint1", e=True, dof="xz")
        _same(_reads(), "xz")
        assert cmds.getAttr("joint1.jointTypeY") is False
        assert _locks() == (False, False, True)           # Maya Y = the bone's Z
        _same(_reads("joint2"), "xyz")                     # the other joint keeps its own
        got = _run('cmds.joint("joint1", e=True, dof="")')
        assert not got.error, got
        _same(_reads(), "")
        assert _locks() == (True, True, True)
        cmds.joint("joint1", e=True, dof="xyz")
        _same(_reads(), "xyz")
        cmds.joint("joint1", e=True, dof="y")
        assert _locks() == (True, True, False)
        _same(_reads(), "y")
        cmds.select(cl=True)
        made = cmds.joint(p=(0, 0, 4), dof="z")             # -dof when the joint is made
        _same(_reads(made), "z")
    ro._clean()


def test_joint_invalid_flags():
    with _win():
        _joints()
        cmds.joint("joint1", e=True, dof="xz")
        for flags in ({"e": True, "tgl": True}, {"e": True, "d": True}, {"e": True, "d": "xy"}, {"q": True, "d": True}):
            try:
                cmds.joint("joint1", **flags)
            except TypeError as e:
                assert "Invalid flag" in str(e), e
            else:
                raise AssertionError(f"joint {flags} raised no error")
            args = ", ".join(f"{k}={v!r}" for k, v in flags.items())
            got = _run(f'cmds.joint("joint1", {args})')
            assert got.error and "Invalid flag" in got.text, (flags, got)
            _same(_reads(), "xz")                          # nothing changed
    ro._clean()
