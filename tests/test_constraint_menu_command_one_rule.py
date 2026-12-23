"""Constrain > Parent / Point / Orient (menu item, option box) and the script commands parentConstraint /
pointConstraint / orientConstraint follow one rule for a second constraint on the same object
(operators/constraint_nodes.constrain), like Maya:
- a point or orient after a parent fails with "Object is already connected." and makes nothing (the menu reports
  the Error, the command raises);
- the same type again gives back the node that is there, nothing new, no error;
- a parent after a point or an orient keeps both nodes, and the parent wins: the object is posed exactly as with the
  parent constraint alone (also after the driver moves).
Start values: the menu's Parent keeps the object where it is (Maintain offset on), its Point and Orient don't (off);
the plain command without -mo snaps.

Scene (Maya Y-up): pCube1 (the driver) at translate (2, 3, 4), rotate (10, 20, 30); pCube2 (driven) at the origin;
pCube1 then pCube2 selected.
"""

from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cn = import_module(kit.MODULE + ".operators.constraint_nodes")
multi = import_module(kit.MODULE + ".operators.constrain_multi")
dag = import_module(kit.MODULE + ".operators.dag")
ow = import_module(kit.MODULE + ".operators.option_windows")
maya_errors = import_module(kit.MODULE + ".operators.maya_errors")

TOL = 1e-4
TYPE = {"Parent": "parentConstraint", "Point": "pointConstraint", "Orient": "orientConstraint"}


def _clean():
    if bpy.context.active_object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    coll = bpy.data.collections.get(multi.HELPERS)
    if coll is not None:
        for ob in list(coll.objects):
            bpy.data.objects.remove(ob)


def _pick(*obs):
    dag.set_picked(bpy.context, list(obs))
    bpy.context.view_layer.objects.active = obs[-1]
    bpy.context.view_layer.update()


def _scene():
    _clean()
    obs = []
    for name in ("pCube1", "pCube2"):
        ob = bpy.data.objects.new(name, None)
        bpy.context.scene.collection.objects.link(ob)
        obs.append(ob)
    for attr, v in zip(("tx", "ty", "tz", "rx", "ry", "rz"), (2, 3, 4, 10, 20, 30)):
        cmds.setAttr("pCube1." + attr, v)
    _pick(*obs)
    return obs


# --- entries: (kind) -> run; returns None, or the Error text ---------------------------------------------------------

def _menu(kind):
    def run():
        try:
            res = bpy.ops.allset.menu_item(item="Constrain/" + kind)
        except RuntimeError as ex:          # the menu's Error report (a GUI click shows it, nothing raised)
            return str(ex)
        assert res == {'FINISHED'}, res
    return run


def _box(kind):
    def run():
        res = ow.run(ow.find_path("Constrain/" + kind), bpy.context, {})
        if isinstance(res, str):
            return res
        assert res == {'FINISHED'}, res
    return run


def _command(kind):
    def run():
        try:
            out = getattr(cmds, TYPE[kind])()
        except RuntimeError as ex:
            return str(ex)
        assert out == [f"pCube2_{TYPE[kind]}1"], out
    return run


ENTRIES = {"menu": _menu, "option box": _box, "script": _command}


def _names(ob):
    return sorted(n.name for n in cn.nodes(ob))


def _close(m1, m2, what):
    d = max(abs(m1[i][j] - m2[i][j]) for i in range(4) for j in range(4))
    assert d < TOL, f"{what}: matrices differ by {d:.6f}"


def _move_driver(driver):
    for attr, v in zip(("tx", "ty", "tz", "rx", "ry", "rz"), (-1, 5, 2, 40, -15, 70)):
        cmds.setAttr("pCube1." + attr, v)
    bpy.context.view_layer.update()


def test_point_or_orient_after_parent_fails():
    for first in ENTRIES:
        for second in ENTRIES:
            for kind in ("Point", "Orient"):
                driver, driven = _scene()
                assert ENTRIES[first]("Parent")() is None
                before = driven.matrix_world.copy()
                err = ENTRIES[second](kind)()
                assert err is not None and maya_errors.ALREADY_CONNECTED in err, (first, second, kind, err)
                assert _names(driven) == ["pCube2_parentConstraint1"], (first, second, kind, _names(driven))
                bpy.context.view_layer.update()
                _close(driven.matrix_world, before, f"{first} Parent, {second} {kind}: pose")


def test_same_type_again_gives_the_node_back():
    for first in ENTRIES:
        for second in ENTRIES:
            for kind in ("Parent", "Point", "Orient"):
                driver, driven = _scene()
                assert ENTRIES[first](kind)() is None
                cons = len(driven.constraints)
                assert ENTRIES[second](kind)() is None, (first, second, kind)
                assert _names(driven) == [f"pCube2_{TYPE[kind]}1"], (first, second, kind, _names(driven))
                assert len(driven.constraints) == cons, (first, second, kind)
    driver, driven = _scene()
    cmds.pointConstraint()
    assert cmds.pointConstraint("pCube1", "pCube2") == ["pCube2_pointConstraint1"]


def test_parent_after_point_or_orient_wins():
    for first_kind in ("Point", "Orient"):
        for first in ENTRIES:
            for second in ENTRIES:
                driver, driven = _scene()
                assert ENTRIES[first](first_kind)() is None
                bpy.context.view_layer.update()
                w0 = driven.matrix_world.copy()           # posed by the point / orient node
                d0 = driver.matrix_world.copy()
                assert ENTRIES[second]("Parent")() is None, (first_kind, first, second)
                assert _names(driven) == sorted(["pCube2_parentConstraint1", f"pCube2_{TYPE[first_kind]}1"])
                mo = second != "script"                   # the menu's Parent keeps the offset, the command doesn't
                bpy.context.view_layer.update()
                what = f"{first} {first_kind}, then {second} Parent"
                _close(driven.matrix_world, w0 if mo else d0, what + ": pose when made")
                _move_driver(driver)
                d1 = driver.matrix_world
                _close(driven.matrix_world, d1 @ d0.inverted() @ w0 if mo else d1, what + ": after the driver moves")


def test_parent_after_point_and_orient_fails():
    # translate and rotate both driven: the parent has nothing to blend with and fails like a point after a parent
    for entry in ENTRIES:
        driver, driven = _scene()
        assert ENTRIES["script"]("Point")() is None
        assert ENTRIES["script"]("Orient")() is None
        err = ENTRIES[entry]("Parent")()
        assert err is not None and maya_errors.ALREADY_CONNECTED in err, (entry, err)
        assert _names(driven) == ["pCube2_orientConstraint1", "pCube2_pointConstraint1"], (entry, _names(driven))

def test_start_values():
    for name in ("parent_constraint", "point_constraint", "orient_constraint"):
        w = next(w for w in ow.WINDOWS if w.key == name)
        assert w.defaults()["maintain_offset"] == (name == "parent_constraint"), name
    for entry in ENTRIES:
        for kind in ("Parent", "Point", "Orient"):
            driver, driven = _scene()
            w0 = driven.matrix_world.copy()
            assert ENTRIES[entry](kind)() is None
            bpy.context.view_layer.update()
            got, d = driven.matrix_world, driver.matrix_world
            if kind == "Parent":
                _close(got, w0 if entry != "script" else d, f"{entry} Parent")
            elif kind == "Point":
                assert (got.translation - d.translation).length < TOL, (entry, kind)
            else:
                assert got.to_quaternion().rotation_difference(d.to_quaternion()).angle < TOL, (entry, kind)
    driver, driven = _scene()
    w0 = driven.matrix_world.copy()
    cmds.parentConstraint(mo=True)
    bpy.context.view_layer.update()
    _close(driven.matrix_world, w0, "parentConstraint -mo")
    _clean()
