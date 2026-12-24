"""The script command ``lattice -ldv`` is ffd1's Local Influence S / T / U, like Maya, both ways: ``lattice -e -ldv
3 3 3 ffd1`` sets localInfluenceS / T / U to 3 / 3 / 3 and ``lattice -q -ldv ffd1`` reads [3, 3, 3]; after
``setAttr ffd1.localInfluenceT 4`` it reads [3, 4, 3], after lis 5 and liu 6 [5, 4, 6]. ``lattice -ldv 4 3 2`` when
making the lattice reads back [4, 3, 2]. Below 2 (``lattice -e -ldv 1 1 1``) is Maya's error "Number of divisions
cannot be less than 2." and the values stay. The points ``-e -ldv`` gives are the points the same values set with
setAttr, the Channel Box or the Attribute Editor give."""

from importlib import import_module

import bpy

import kit
import test_deformer_rows_more_one_rule as more
import test_ffd_local_influence_one_rule as fl

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
ffd_local = import_module(kit.MODULE + ".operators.ffd_local")


def _q():
    return cmds.lattice("ffd1", q=True, ldv=True)


def test_edit_and_query_are_local_influence():
    fl._scene()
    assert _q() == [2, 2, 2], _q()
    assert cmds.lattice("ffd1", e=True, ldv=(3, 3, 3)) is None
    assert [cmds.getAttr(f"ffd1.{long}") for long, _short in fl.ATTRS] == [3, 3, 3]
    assert _q() == [3, 3, 3], _q()
    cmds.setAttr("ffd1.localInfluenceT", 4)
    assert _q() == [3, 4, 3], _q()
    cmds.setAttr("ffd1.lis", 5)
    cmds.setAttr("ffd1.liu", 6)
    assert _q() == [5, 4, 6], _q()
    assert cmds.lattice("ffd1", query=True, ldivisions=True) == [5, 4, 6]


def test_made_with_local_divisions_reads_back():
    fl._cube()
    cmds.lattice("pCube1", ldv=(4, 3, 2), dv=(2, 5, 2), oc=True)
    assert _q() == [4, 3, 2], _q()


def test_below_two_is_refused_and_nothing_changes():
    ob, _md = fl._scene()
    cmds.lattice("ffd1", e=True, ldv=(3, 4, 5))
    before = fl._maya_points(ob)
    for bad in ((1, 1, 1), (3, 1.9, 3), (0, 5, 5)):
        more._raises(lambda bad=bad: cmds.lattice("ffd1", e=True, ldv=bad),
                     "Number of divisions cannot be less than 2.")
        assert _q() == [3, 4, 5], (bad, _q())
    assert fl._far(fl._maya_points(ob), before) < 1e-6
    more._raises(lambda: cmds.lattice("nothing1", e=True, ldv=(3, 3, 3)), "No object matches name: nothing1")
    more._raises(lambda: cmds.lattice("pCube1", q=True, ldv=True), "No object matches name: pCube1")


def test_edit_gives_the_points_of_every_other_entry():
    ob, _md = fl._scene()
    cmds.lattice("ffd1", e=True, ldv=(2, 3, 2))
    by_command = fl._maya_points(ob)
    assert fl._far(by_command, fl._like_maya_influence_2(fl._rest(ob))) > 1e-3
    for how, entry in more._entries("ffd1", "localInfluenceT", "lit").items():
        ob, md = fl._scene()
        entry(ob, md, 3)
        assert _q() == [2, 3, 2], (how, _q())
        assert fl._far(fl._maya_points(ob), by_command) < 1e-6, how
    # back to 2 2 2: the three points of the middle row only, like Maya
    cmds.lattice("ffd1", e=True, ldv=(2, 2, 2))
    assert fl._far(fl._maya_points(ob), fl._like_maya_influence_2(fl._rest(ob))) < 1e-5
