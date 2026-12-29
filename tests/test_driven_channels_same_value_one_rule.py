"""Two Maya rules every entry follows (one owner each):

- A constraint on channels something other than a constraint already sets (a Set Driven Key curve, a driver /
  expression, a connection, plain keys) never fails, from the Constrain menu items, their option boxes and the script
  commands (``operators.constraint_nodes.constrain``). The constraint wins at weight 1, the curve or driver stays on
  the object untouched: with the plain command (or the menu's Point) the object sits on the driver whatever the curve
  says; the menu's Parent (Maintain offset on) keeps the object where it is when made and holds it there at every
  frame.
- Auto Key keys a channel only when its new value differs from what its curve gives at the current frame
  (``operators.auto_key.key_changed``): setting the same value keys nothing, for transforms and creation node
  attributes (polyCube1 Width) alike, from every entry.

Scene for the constraints (Maya Y-up): pCube1 (the driver) at translate (2, 3, 4); pCube2 (driven) at the origin with
only its Translate Z set by one of the four; pCube1 then pCube2 selected.
"""

from importlib import import_module
from types import SimpleNamespace

import bpy

import kit
import test_auto_key_one_rule as ak
import test_constraint_menu_command_one_rule as cm
import test_creation_node_writer_one_rule as cw

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cn = import_module(kit.MODULE + ".operators.constraint_nodes")
compat = import_module(kit.MODULE + ".compat")
units = import_module(kit.MODULE + ".operators.units")

TOL = 1e-4


# --- constraints over channels a key or a driver sets --------------------------------------------------------------

def _sdk(driver, driven):
    sdk = import_module(kit.MODULE + ".operators.driven_key_drivers")
    for ty, tz in ((0.0, 0.0), (3.0, 6.0)):
        cmds.setAttr("pCube1.ty", ty)
        driven.location[2] = tz * units.maya_unit(bpy.context.scene)     # posed like in the Set Driven Key window
        sdk.set_key(driven, "tz", driver, "ty")
    cmds.setAttr("pCube1.ty", 3)


def _expression(_driver, driven):
    fc = driven.driver_add("location", 2)
    fc.driver.type = 'SCRIPTED'
    fc.driver.expression = "frame / 24"


def _connection(_driver, _driven):
    cmds.connectAttr("pCube1.tx", "pCube2.tz")


def _keys(_driver, _driven):
    bpy.context.scene.frame_set(1)
    cmds.setKeyframe("pCube2.tz", t=1, v=0)
    cmds.setKeyframe("pCube2.tz", t=10, v=5)


DRIVEN_BY = {"Set Driven Key": _sdk, "expression": _expression, "connection": _connection, "keys": _keys}


def _scene(how):
    driver, driven = cm._scene()
    for attr in ("rx", "ry", "rz"):
        cmds.setAttr("pCube1." + attr, 0)
    bpy.context.scene.frame_set(1)
    DRIVEN_BY[how](driver, driven)
    bpy.context.scene.frame_set(1)
    bpy.context.view_layer.update()
    cm._pick(driver, driven)
    return driver, driven


def _anim(ob):
    """The F-curves and drivers on ``ob``'s own channels as (data path, index, keys, driver expression)."""
    ad = ob.animation_data
    curves = [(fc.data_path, fc.array_index, tuple(tuple(round(c, 6) for c in kp.co) for kp in fc.keyframe_points),
               "") for fc in compat.id_fcurves(ob)]
    drivers = [(fc.data_path, fc.array_index, tuple(tuple(round(c, 6) for c in kp.co) for kp in fc.keyframe_points),
                fc.driver.expression) for fc in (ad.drivers if ad is not None else ())]
    return sorted(c for c in curves + drivers if not c[0].startswith("constraints"))     # not the node's weight


def test_constraint_over_a_key_or_driver_never_fails():
    for how in DRIVEN_BY:
        for entry in cm.ENTRIES:
            for kind in ("Point", "Parent"):
                driver, driven = _scene(how)
                before = _anim(driven)
                held = driven.matrix_world.translation.copy()
                what = f"{how}, {entry} {kind}"
                assert cm.ENTRIES[entry](kind)() is None, what
                assert cm._names(driven) == [f"pCube2_{cm.TYPE[kind]}1"], (what, cm._names(driven))
                assert _anim(driven) == before, (what, "the curve or driver is left as it was")
                # the menu's Parent keeps the object where it was when made; the others snap it to the driver
                keep = kind == "Parent" and entry != "script"
                for frame in (1, 10):
                    bpy.context.scene.frame_set(frame)
                    bpy.context.view_layer.update()
                    want = held if keep else driver.matrix_world.translation
                    got = driven.matrix_world.translation
                    assert (got - want).length < TOL, (what, frame, tuple(got), tuple(want))
    cm._clean()


# --- Auto Key with the value the curve already gives ----------------------------------------------------------------

def _same(entry):
    """``entry`` setting the value the channel already has: a Channel Box drag that ends where it began is
    cancelled (nothing to confirm), which keys nothing as well."""
    def run(ob, key, value):
        try:
            entry(ob, key, value)
        except AssertionError:
            if entry not in (ak._cb_drag,):
                raise
    run.__name__ = entry.__name__
    return run


def test_auto_key_same_value_keys_nothing_transform():
    for entry in map(_same, ak.TRANSLATE_ENTRIES):
        ob = ak._cube()                     # tx keyed 0 at frame 1, current time 10
        entry(ob, "tx", 0.0)
        got = ak._key_times(ob)
        assert got == {("location", 0): [1], ("rotation_euler", 1): [1]}, (entry.__name__, got)
    for entry in map(_same, ak.ENTRIES + (ak._rotate,)):
        ob = ak._cube()
        entry(ob, "ry", 0.0)
        got = ak._key_times(ob)
        assert got == {("location", 0): [1], ("rotation_euler", 1): [1]}, (entry.__name__, got)
    # a different value keys (the same entries)
    for entry in ak.TRANSLATE_ENTRIES:
        ob = ak._cube()
        entry(ob, "tx", 5.0)
        assert ak._key_times(ob)[("location", 0)] == [1, 10], entry.__name__
    ak._clear()


def _width_key_times():
    return cw._result(bpy.data.objects["pCube1"])[2]


def test_auto_key_same_value_keys_nothing_creation_node():
    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        for name, entry in SAME_WIDTH.items():
            ob = cw._cube(keyed=True, auto=True)     # Width keyed 1 at frame 1, current time 10
            try:
                entry(ob)
            finally:
                cw.attribute_edit.clear()
            assert _width_key_times() == [1], (name, _width_key_times())
        for name, entry in cw.ENTRIES.items():       # Width 3: keyed at frame 10 (the same entries)
            ob = cw._cube(keyed=True, auto=True)
            try:
                entry(ob)
            finally:
                cw.attribute_edit.clear()
            assert _width_key_times() == [1, 10], (name, _width_key_times())
    cw._clean()


# the creation node entries, each setting Width to 1 (the value its curve gives at frame 10)

def _same_typed(ob):
    cw.cb.apply_entry(cw.KEY, "1", bpy.context)


def _same_set_attr(ob):
    cmds.setAttr("polyCube1.width", 1)


def _same_ae_apply(ob):
    node = cw.node_attributes.target(bpy.context, ob)
    cw.node_attributes.apply(bpy.context, node, dict(node.params, width=1.0))


def _same_in_view_typed(ob):
    rec = cw.in_view_target.CreationNode(ob, *cw.prim_history.node_of(ob))
    cw.in_view.commit(bpy.context, rec, {"width": 1.0})


def _same_in_view_drag(ob):
    rec = cw.in_view_target.CreationNode(ob, *cw.prim_history.node_of(ob))
    unit = units.maya_unit(bpy.context.scene)
    for step in (2.0, 1.0):                         # dragged away and back
        cw.in_view.preview(bpy.context, ob, rec, dict(rec.params, width=step), unit)
    cw.in_view.commit(bpy.context, rec, {"width": 1.0})


def _same_cb_slider(ob):
    start = cw.cb.get_value(ob, cw.KEY)
    for step in (2.0, 1.0):
        cw.cb.set_value(ob, cw.KEY, cw._entry_value(ob, step))
    op = SimpleNamespace(_finished=False, _held={}, _nodes={}, _node_starts={}, _starts={(ob, cw.KEY): start},
                         _header=lambda *_a: None, _window=bpy.context.window)
    cw.cb_slider.ALLSET_OT_cb_virtual_slider._finish(op, bpy.context)


def _same_cb_row_drag(ob):
    start = cw.cb.get_value(ob, cw.KEY)
    for step in (2.0, 1.0):
        cw.cb.set_value(ob, cw.KEY, cw._entry_value(ob, step))
    op = SimpleNamespace(_held={}, _scene=bpy.context.scene, _frame=bpy.context.scene.frame_current,
                         _starts={(ob, cw.KEY): (start, 'LENGTH')}, _restore=lambda: None)
    cw.cb_drag.ALLSET_OT_cb_field_drag._confirm(op, bpy.context)       # back where it began: nothing to confirm


def _same_ae_drag(ob):
    field = cw.fields.NodeField(bpy.context, "width")
    start = field.read()
    for step in (2.0, 1.0):
        field.write(cw._entry_value(ob, step))
    op = SimpleNamespace(_window=bpy.context.window.as_pointer(), _field=field, _start=start, _finished=False)
    assert cw.attribute_edit.claim(bpy.context, op)
    cw.fields.ALLSET_OT_attribute_field_drag._finish(op, bpy.context)


SAME_WIDTH = {
    "Channel Box virtual slider": _same_cb_slider,
    "Channel Box row drag": _same_cb_row_drag,
    "Attribute Editor field drag": _same_ae_drag,
    "Channel Box typed row": _same_typed,
    "script setAttr": _same_set_attr,
    "Attribute Editor apply": _same_ae_apply,
    "In-View Editor typed row": _same_in_view_typed,
    "In-View Editor row drag": _same_in_view_drag,
}
