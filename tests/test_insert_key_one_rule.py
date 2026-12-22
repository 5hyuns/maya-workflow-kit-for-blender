"""Insert Key keeps the curve's shape from every entry, like Maya: Key > Insert Key, the Dope Sheet's Edit >
Transformation Tools > Insert Keys, the Graph Editor's right-click Insert Key and its Insert Key tool all add the
same key with the same tangents, and the curve passes through the same values as before."""

from importlib import import_module

import bpy

import kit
import test_keys_one_rule as kr
import test_owner_routes as routes

graph_keys = import_module(kit.MODULE + ".operators.graph_keys")
time_keys = import_module(kit.MODULE + ".operators.time_keys")

FRAME = 12
cmds = import_module(kit.MODULE + ".command_line.cmds_shim")


def _scene():
    """pCube1 picked, Translate X keyed 0 / 10 / 2 at 1 / 4 / 20 with linear tangents, the current time 12: the
    inserted key sits on a straight segment."""
    ob = routes._three_keys()
    cmds.cutKey("pCube1", at="tx", clear=True)
    for f, v in ((1, 0.0), (4, 10.0), (20, 2.0)):
        cmds.setKeyframe("pCube1", at="tx", t=f, v=v)
    time_keys.set_tangent(bpy.context, 1, 20, "LINEAR")
    for fc in kit.fcurves(ob):
        fc.select = True
    bpy.context.scene.frame_set(FRAME)
    return ob


def _editor(ui_type, run):
    def entry():
        with kr.Editor(ui_type):
            run()
    return entry


def _ok(res):
    assert res == {'FINISHED'}, res


ENTRIES = {
    "Key > Insert Key": lambda: _ok(bpy.ops.allset.menu_item(item="Key/Insert Key")),
    "Dope Sheet Insert Keys": _editor('DOPESHEET', lambda: _ok(bpy.ops.allset.menu_item(
        item="Dope Sheet/Edit/Transformation Tools/Insert Keys"))),
    "Graph Editor right-click Insert Key": _editor('FCURVES', lambda: _ok(
        bpy.ops.allset.graph_insert_key_at(frame=FRAME))),
    "Graph Editor Insert Key tool": _editor('FCURVES', lambda: _tool_insert()),
}


def _tool_insert():
    """What one MMB click of the Insert Key tool does (``ALLSET_OT_insert_key_tool._insert``)."""
    graph_keys.insert_on(graph_keys.insert_curves(list(bpy.context.visible_fcurves)), FRAME)
    bpy.ops.ed.undo_push(message="Insert Key")


def _samples(fc):
    return [round(fc.evaluate(1 + i * 0.5), 4) for i in range(39)]


def _key(fc):
    """Every key of the curve: value, handles, interpolation."""
    return tuple((round(kp.co.y, 4), tuple(round(v, 3) for v in kp.handle_left),
                  tuple(round(v, 3) for v in kp.handle_right), kp.interpolation) for kp in fc.keyframe_points)


def test_every_insert_key_entry_keeps_the_curve_and_adds_the_same_key():
    got = {}
    for name, run in ENTRIES.items():
        ob = _scene()
        fc = kr._fc(ob)
        before = _samples(fc)
        run()
        fc = kr._fc(ob)
        assert [round(kp.co.x) for kp in fc.keyframe_points] == [1, 4, FRAME, 20], (name, kr._keys(ob))
        after = _samples(fc)
        assert max(abs(a - b) for a, b in zip(before, after)) < 1e-3, (name, "the curve changed shape", before, after)
        got[name] = _key(fc)
    assert len(set(got.values())) == 1, got
