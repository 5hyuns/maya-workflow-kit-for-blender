"""A creation node attribute (polyCube1 Width) takes a new value the same way from every entry, like Maya: the typed
Channel Box INPUTS row, the script command setAttr, the Channel Box virtual slider and row drag, the Attribute Editor
field drag and its node attribute apply, and the In-View Editor row (typed and dragged). Each rebuilds the cube to the
same points, runs the Channel Box write hooks, and with Auto Key on keys an attribute that already has keys at the
current frame; an attribute with no keys gets none, and with Auto Key off nothing is keyed (the same rule as the
transform channels).
"""

from importlib import import_module
from types import SimpleNamespace

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
cb_drag = import_module(kit.MODULE + ".ui.cb_drag")
cb_slider = import_module(kit.MODULE + ".ui.cb_slider")
fields = import_module(kit.MODULE + ".ui.attribute_fields")
node_attributes = import_module(kit.MODULE + ".ui.node_attributes")
in_view = import_module(kit.MODULE + ".ui.in_view")
in_view_target = import_module(kit.MODULE + ".ui.in_view_target")
attribute_edit = import_module(kit.MODULE + ".ui.attribute_edit")
compat = import_module(kit.MODULE + ".compat")
creation_keys = import_module(kit.MODULE + ".operators.creation_keys")
dag = import_module(kit.MODULE + ".operators.dag")
prim_history = import_module(kit.MODULE + ".operators.prim_history")
units = import_module(kit.MODULE + ".operators.units")

KEY = "ph:width"


def _clean():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.scene.allset_auto_key = False
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for me in list(bpy.data.meshes):
        bpy.data.meshes.remove(me)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    bpy.context.scene.frame_set(1)
    cb.set_selected_channels([])
    cb.reset_open()


def _cube(keyed, auto):
    """pCube1 / polyCube1 opened in the Channel Box INPUTS; Width keyed at frame 1 (value 1) when ``keyed``; current
    time 10, Auto Key ``auto``."""
    _clean()
    ob = bpy.data.objects[cmds.polyCube()[0]]
    dag.set_picked(bpy.context, [ob])
    bpy.context.view_layer.objects.active = ob
    bpy.context.view_layer.update()
    assert bpy.ops.allset.cb_node_toggle(node="node:polyCube1") == {'FINISHED'}
    if keyed:
        cmds.setKeyframe("polyCube1.width", t=1)
    bpy.context.scene.frame_set(10)
    bpy.context.scene.allset_auto_key = auto
    return ob


def _entry_value(ob, value):
    """Width ``value`` (Maya units) as the Channel Box value the drags read and write."""
    return prim_history.to_entry(prim_history.node_of(ob)[1], "width", value)


# --- the entries: each sets polyCube1 Width to 3 -------------------------------------------------------------------

def _typed(ob):
    assert cb.apply_entry(KEY, "3", bpy.context) >= 1


def _set_attr(ob):
    cmds.setAttr("polyCube1.width", 3)


def _cb_slider(ob):
    start = cb.get_value(ob, KEY)
    for step in (2.0, 3.0):         # mouse moves: the shape follows, no key, no undo step
        cb.set_value(ob, KEY, _entry_value(ob, step))
    op = SimpleNamespace(_finished=False, _held={}, _nodes={}, _node_starts={}, _starts={(ob, KEY): start},
                         _header=lambda *_a: None, _window=bpy.context.window)
    cb_slider.ALLSET_OT_cb_virtual_slider._finish(op, bpy.context)


def _cb_row_drag(ob):
    start = cb.get_value(ob, KEY)
    for step in (2.0, 3.0):
        cb.set_value(ob, KEY, _entry_value(ob, step))
    op = SimpleNamespace(_held={}, _scene=bpy.context.scene, _frame=bpy.context.scene.frame_current,
                         _starts={(ob, KEY): (start, 'LENGTH')}, _restore=lambda: None)
    assert cb_drag.ALLSET_OT_cb_field_drag._confirm(op, bpy.context) == {'FINISHED'}


def _ae_drag(ob):
    field = fields.NodeField(bpy.context, "width")
    start = field.read()
    for step in (2.0, 3.0):
        field.write(_entry_value(ob, step))
    op = SimpleNamespace(_window=bpy.context.window.as_pointer(), _field=field, _start=start, _finished=False)
    assert attribute_edit.claim(bpy.context, op)
    assert fields.ALLSET_OT_attribute_field_drag._finish(op, bpy.context) == {'FINISHED'}


def _ae_apply(ob):
    node = node_attributes.target(bpy.context, ob)
    assert type(node) is node_attributes.PrimitiveNode
    assert node_attributes.apply(bpy.context, node, dict(node.params, width=3.0)) == {'FINISHED'}


def _in_view_typed(ob):
    rec = in_view_target.CreationNode(ob, *prim_history.node_of(ob))
    assert in_view.commit(bpy.context, rec, {"width": 3.0}) == {'FINISHED'}


def _in_view_drag(ob):
    rec = in_view_target.CreationNode(ob, *prim_history.node_of(ob))
    unit = units.maya_unit(bpy.context.scene)
    for step in (2.0, 3.0):
        in_view.preview(bpy.context, ob, rec, dict(rec.params, width=step), unit)
    assert in_view.commit(bpy.context, rec, {"width": 3.0}) == {'FINISHED'}


ENTRIES = {
    "Channel Box typed row": _typed,
    "script setAttr": _set_attr,
    "Channel Box virtual slider": _cb_slider,
    "Channel Box row drag": _cb_row_drag,
    "Attribute Editor field drag": _ae_drag,
    "Attribute Editor apply": _ae_apply,
    "In-View Editor typed row": _in_view_typed,
    "In-View Editor row drag": _in_view_drag,
}


def _result(ob):
    """(Width, rounded point positions, Width key times, Width value at frame 10 from its curve)."""
    width = prim_history.shown_attrs(prim_history.owner_of(ob))["width"]
    points = sorted(tuple(round(c, 4) for c in v.co) for v in ob.data.vertices)
    curve = next((fc for fc in compat.id_fcurves(ob.data)
                  if fc.data_path == creation_keys.PATH_HEAD + 'width"]'), None)
    if curve is None:
        return width, points, None, None
    times = sorted(round(kp.co.x) for kp in curve.keyframe_points)
    return width, points, times, round(curve.evaluate(10), 4)


def _run(name, keyed, auto):
    ob = _cube(keyed, auto)
    hooks = []
    hook = lambda node, key: hooks.append((node.name, key))  # noqa: E731
    cb.WRITE_HOOKS.append(hook)
    try:
        ENTRIES[name](ob)
    finally:
        cb.WRITE_HOOKS.remove(hook)
        attribute_edit.clear()
    assert ("pCube1", KEY) in hooks, (name, hooks)
    return _result(ob)


def test_every_entry_writes_like_the_typed_row():
    unit = units.maya_unit(bpy.context.scene)
    for keyed in (False, True):
        for auto in (False, True):
            want = _run("Channel Box typed row", keyed, auto)
            width, points, times, at_ten = want
            assert abs(width - 3.0) < 1e-6, want
            assert {round(p[0], 4) for p in points} == {round(-1.5 * unit, 4), round(1.5 * unit, 4)}, points
            if not keyed:
                assert times is None, want              # no keys: Auto Key adds none
            elif auto:
                assert times == [1, 10] and abs(at_ten - 3.0) < 1e-4, want     # keyed: a key at the current frame
            else:
                assert times == [1], want
            for name in ENTRIES:
                got = _run(name, keyed, auto)
                assert got == want, (name, keyed, auto, got, want)
    _clean()
