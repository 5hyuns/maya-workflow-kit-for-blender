"""Freeze Transformations with only some channels (its option window, ``makeIdentity -apply`` with t / r / s), like
Maya: the chosen channels go to 0 / 0 / 1, the others keep their values, and neither the points nor the pivot move
in the world."""
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")


def _cube():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    o = cmds.polyCube(n="cube")[0]
    cmds.setAttr(o + ".t", 1, 2, 3)
    cmds.setAttr(o + ".r", 10, 20, 30)
    cmds.setAttr(o + ".s", 2, 1, 0.5)
    bpy.context.view_layer.update()
    return o


def _state(o):
    ob = bpy.data.objects[o]
    return ({k: tuple(round(v, 4) for v in cmds.getAttr(o + "." + k)[0]) for k in ("t", "r", "s")},
            [tuple(ob.matrix_world @ v.co) for v in ob.data.vertices],
            tuple(cmds.xform(o, q=True, ws=True, rp=True)))


def _check(before, after, frozen):
    ch0, pts0, piv0 = before
    ch1, pts1, piv1 = after
    rest = {"t": (0.0, 0.0, 0.0), "r": (0.0, 0.0, 0.0), "s": (1.0, 1.0, 1.0)}
    for k in ("t", "r", "s"):
        want = rest[k] if k in frozen else ch0[k]
        assert all(abs(a - b) < 1e-4 for a, b in zip(ch1[k], want)), (frozen, k, ch1[k], want)
    assert max(abs(a - b) for p, q in zip(pts0, pts1) for a, b in zip(p, q)) < 1e-4, frozen
    assert max(abs(a - b) for a, b in zip(piv0, piv1)) < 1e-4, (frozen, piv0, piv1)


def test_make_identity_channels():
    for kw, frozen in ((dict(t=1, r=0, s=0), "t"), (dict(t=0, r=1, s=0), "r"), (dict(t=0, r=0, s=1), "s"),
                       (dict(t=0, r=1, s=1), "rs"), (dict(t=1, r=1, s=1), "trs")):
        o = _cube()
        before = _state(o)
        cmds.makeIdentity(o, apply=True, n=0, pn=1, **kw)
        bpy.context.view_layer.update()
        _check(before, _state(o), frozen)


def test_freeze_operator_channels():
    for flags, frozen in (((True, False, False), "t"), ((False, True, False), "r"), ((False, False, True), "s")):
        o = _cube()
        before = _state(o)
        ob = bpy.data.objects[o]
        for x in bpy.context.view_layer.objects:
            x.select_set(x is ob)
        bpy.context.view_layer.objects.active = ob
        assert bpy.ops.allset.freeze_transform(translate=flags[0], rotate=flags[1], scale=flags[2]) == {'FINISHED'}
        bpy.context.view_layer.update()
        _check(before, _state(o), frozen)
