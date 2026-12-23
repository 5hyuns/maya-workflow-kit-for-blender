"""Name wildcards of the script commands ls and select, like Maya (one rule: cmds_misc.match_nodes decides which nodes
a pattern names and their order, cmds_misc.expand_names turns select's arguments into those nodes):
- Order: plain byte order of the short name (capitals before lowercase: pCube1, pCubeShape1, pSphere1, pSphereShape1,
  polyCube1, polySphere1), DAG and non-DAG nodes mixed by name (ffd1 before ffd1Lattice), whatever order the nodes
  were made in; ls -long keeps that order. select "<pattern>" gives the list ls "<pattern>" gives.
- Case-sensitive: "PCUBE*" / "pcube*" match nothing. ls then returns [] with no message; select fails with
  "No object matches name: <pattern>" and the selection stays (with -add too, and when other names match).
- Several names: in the order given, name order only within one pattern (select "pS*" "pC*" = pSphere1,
  pSphereShape1, pCube1, pCubeShape1; select -r joint2 joint1 = joint2, joint1).
- select "joint*" picks the joints (joint1 and its child joint2); "joint1*" only joint1.
The entries: cmds.ls, cmds.select and the same lines run from the Command Line (runner.run)."""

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


def _scene(sphere_first=True):
    """pCube1 and pSphere1 from the script commands (creation nodes polyCube1, polySphere1)."""
    ro._clean()
    makers = (cmds.polySphere, cmds.polyCube) if sphere_first else (cmds.polyCube, cmds.polySphere)
    for make in makers:
        make()
    cmds.select(cl=True)


def _joints():
    """joint1 at the origin and its child joint2, nothing selected."""
    cmds.select(cl=True)
    assert cmds.joint(p=(0, 0, 0)) == "joint1"
    assert cmds.joint(p=(0, 2, 0)) == "joint2"
    cmds.select(cl=True)


def _run(line):
    return runner.run(line, remember=False)


def _ls_entries(pattern):
    """What each ls entry returns for ``pattern``."""
    line = _run(f"cmds.ls({pattern!r})")
    assert not line.error, line
    return {"cmds.ls": cmds.ls(pattern), "Command Line ls": ast.literal_eval(line.text[len("# Result: "):-2])}


def _select_entries(*names, **flags):
    """ls -sl after each select entry (from an empty selection)."""
    out = {}
    cmds.select(cl=True)
    cmds.select(*names, **flags)
    out["cmds.select"] = cmds.ls(sl=True)
    cmds.select(cl=True)
    args = ", ".join([repr(n) for n in names] + [f"{k}={v!r}" for k, v in flags.items()])
    line = _run(f"cmds.select({args})")
    assert not line.error, line
    out["Command Line select"] = cmds.ls(sl=True)
    return out


def _same(results, want):
    for how, got in results.items():
        assert got == want, (how, got, want)


P_NAMES = ["pCube1", "pCubeShape1", "pSphere1", "pSphereShape1", "polyCube1", "polySphere1"]


def test_name_order():
    with _win():
        for sphere_first in (True, False):
            _scene(sphere_first)
            _same(_ls_entries("p*"), P_NAMES)
            _same(_select_entries("p*"), P_NAMES)
            assert cmds.ls("p*", long=True) == ["|pCube1", "|pCube1|pCubeShape1", "|pSphere1",
                                                "|pSphere1|pSphereShape1", "polyCube1", "polySphere1"]
            _same(_ls_entries("*1"), sorted(cmds.ls("*1")))
            assert "time1" in cmds.ls("*1") and "polyCube1" in cmds.ls("*1")
            listed = cmds.ls("*")
            assert listed == sorted(listed) and len(listed) > len(P_NAMES), listed
            _same(_ls_entries("*Shape*"), ["pCubeShape1", "pSphereShape1"])


def test_mixed_dag_and_nodes():
    """A non-DAG node sits among the DAG nodes by name: the deformer ffd1 comes before the lattice ffd1Lattice."""
    with _win():
        ro._lattice_cube()
        listed = cmds.ls("ffd*")
        assert listed[0] == "ffd1" and "ffd1Lattice" in listed and listed == sorted(listed), listed
        _same(_ls_entries("ffd*"), listed)
        _same(_select_entries("ffd*"), listed)


def test_case():
    with _win():
        _scene()
        cmds.select("pCube1")
        for pattern in ("PCUBE*", "pcube*", "PCube*", "pCUBE1"):
            _same(_ls_entries(pattern), [])
        for pattern in ("PCUBE*", "pcube*", "PCUBE1"):
            _no_match(pattern)


def _no_match(*names, **flags):
    """select with a name that matches nothing: the error, the selection kept, from every entry."""
    before = cmds.ls(sl=True)
    bad = next(n for n in names if not cmds.ls(n))
    try:
        cmds.select(*names, **flags)
    except (ValueError, RuntimeError) as ex:
        assert str(ex) == f"No object matches name: {bad}", ex
    else:
        raise AssertionError(f"select {names} {flags}: no error")
    assert cmds.ls(sl=True) == before, (names, cmds.ls(sl=True), before)
    args = ", ".join([repr(n) for n in names] + [f"{k}={v!r}" for k, v in flags.items()])
    line = _run(f"cmds.select({args})")
    assert line.error and f"No object matches name: {bad}" in line.text, line
    assert cmds.ls(sl=True) == before, (names, cmds.ls(sl=True), before)


def test_no_match():
    with _win():
        _scene()
        cmds.select("pCube1")
        _no_match("nonexistent*")
        _no_match("nonexistent*", add=True)
        _no_match("nonexistent1")
        cmds.select("pSphere1")
        _no_match("nonexistent*", "pCube1")
        _no_match("pCube1", "nonexistent*")
        _same(_ls_entries("nonexistent*"), [])
        assert cmds.ls(sl=True) == ["pSphere1"]


def test_argument_order():
    with _win():
        _scene()
        _same(_select_entries("pS*", "pC*"), ["pSphere1", "pSphereShape1", "pCube1", "pCubeShape1"])
        _same(_select_entries("pC*", "pS*"), ["pCube1", "pCubeShape1", "pSphere1", "pSphereShape1"])
        _same(_select_entries("pSphere1", "pC*"), ["pSphere1", "pCube1", "pCubeShape1"])
        _same(_select_entries("pSphereShape1", "pCube1", "pSphere1", r=True),
              ["pSphereShape1", "pCube1", "pSphere1"])
        cmds.select("pSphere1")
        cmds.select("pC*", add=True)
        assert cmds.ls(sl=True) == ["pSphere1", "pCube1", "pCubeShape1"], cmds.ls(sl=True)
        cmds.select("pSphere1")
        cmds.select("p*Shape1", tgl=True)
        assert cmds.ls(sl=True) == ["pSphere1", "pCubeShape1", "pSphereShape1"], cmds.ls(sl=True)
        cmds.select("pSphere1")
        cmds.select("pS*", d=True)
        assert cmds.ls(sl=True) == [], cmds.ls(sl=True)


def test_joints():
    with _win():
        _scene()
        _joints()
        _same(_ls_entries("joint*"), ["joint1", "joint2"])
        _same(_select_entries("joint*"), ["joint1", "joint2"])
        _same(_select_entries("joint1*"), ["joint1"])
        _same(_select_entries("joint2*"), ["joint2"])
        _same(_select_entries("joint2", "joint1", r=True), ["joint2", "joint1"])
        assert cmds.ls("joint*", type="joint") == ["joint1", "joint2"], cmds.ls("joint*", type="joint")
        assert cmds.ls("*1")[0] == "joint1" and "joint2" not in cmds.ls("*1"), cmds.ls("*1")
