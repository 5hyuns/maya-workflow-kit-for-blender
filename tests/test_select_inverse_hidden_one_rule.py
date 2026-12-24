"""Select > Inverse with hidden objects in the selection gives one result from every way in (the Select menu,
Ctrl+Shift+I, the object marking menu). Like Maya: Inverse swaps only the visible objects and keeps the hidden picks
as they are; when the selection holds no visible object at all (only hidden ones), the selection empties, with no
message; object mode stays.

- pCube1 hidden, pSphere1: [pCube1] -> []; [pSphere1] -> []; [pCube1, pSphere1] -> [pCube1].
- pCube1 hidden, pSphere1, pCone1: [pCube1, pCone1] -> [pCube1, pSphere1], again -> [pCube1, pCone1].

Hide Selection (Display > Hide > Hide Selection, Ctrl+H) hides the visible picks and leaves the selection empty, also
with a hidden pick in it."""

import bpy

import kit
import test_owner_routes as ro
import test_select_all_inverse_one_rule as sa

from importlib import import_module

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")


def _scene(cone=False):
    ro._clean()
    cmds.polyCube()
    cmds.polySphere()
    cmds.move(3, 0, 0, "pSphere1")
    if cone:
        cmds.polyCube(name="pCone1")         # a third visible object
        cmds.move(-3, 0, 0, "pCone1")
    bpy.data.objects["pCube1"].hide_viewport = True       # Maya: pCube1.visibility off
    cmds.select(cl=True)


CASES = (
    # (scene with pCone1, picks, after one Inverse, after a second Inverse or None)
    (False, ["pCube1"], [], None),
    (False, ["pSphere1"], [], None),
    (False, ["pCube1", "pSphere1"], ["pCube1"], None),
    (True, ["pCube1", "pCone1"], ["pCube1", "pSphere1"], ["pCube1", "pCone1"]),
)


def _check(name, got, want, bad, step):
    lead = bpy.context.view_layer.objects.active
    if got != want:
        bad.append((name, step, want, got))
    elif bpy.context.mode != 'OBJECT':
        bad.append((name, step, "mode", bpy.context.mode))
    elif got and (lead is None or lead.name != got[-1]):
        bad.append((name, step, "lead", lead and lead.name, got))


def test_inverse_with_hidden_picks():
    with sa._win():
        bad = []
        for cone, picks, want, again in CASES:
            for name, entry in sa.INVERSE.items():
                _scene(cone)
                cmds.select(picks)
                assert cmds.ls(sl=True) == picks, (picks, cmds.ls(sl=True))
                res = entry()
                if res is not None and 'FINISHED' not in res:
                    bad.append((name, picks, "result", res))
                _check(name, cmds.ls(sl=True), want, bad, picks)
                if again is not None:
                    entry()
                    _check(name, cmds.ls(sl=True), again, bad, (picks, "again"))
                if not bpy.data.objects["pCube1"].hide_viewport:
                    bad.append((name, picks, "pCube1 shown"))
        assert not bad, bad
    ro._clean()


HIDE = {
    "menu Display > Hide > Hide Selection": sa._menu("Display/Hide/Hide Selection"),
    "Ctrl+H": sa._key("Object Mode", 'H', ctrl=True),
}


def test_hide_selection_leaves_nothing_selected():
    with sa._win():
        bad = []
        for picks in (["pSphere1"], ["pCube1", "pSphere1"]):
            for name, entry in HIDE.items():
                _scene()
                cmds.select(picks)
                entry()
                got = cmds.ls(sl=True)
                if got != [] or not bpy.data.objects["pSphere1"].hide_viewport:
                    bad.append((name, picks, got))
        assert not bad, bad
    ro._clean()
