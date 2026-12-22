"""Tangents give the same key whichever entry sets them: the Graph Editor and Dope Sheet Tangents menu (the selected
keys) and the Time Slider's Tangents menu or the Shift+S marking menu outside the key editors (the keys at the
current time). A curve locked with Lock Channel keeps its tangents from every entry."""

import bpy

import test_keys_one_rule as kr
import test_owner_routes as routes

KINDS = ("FLAT", "LINEAR", "STEPPED", "SPLINE", "CLAMPED", "PLATEAU", "AUTO")


def _editor(ui_type):
    def run(kind):
        with kr.Editor(ui_type):
            return bpy.ops.allset.set_tangent(kind=kind)
    return run


ENTRIES = {
    "Graph Editor Tangents": _editor('FCURVES'),
    "Dope Sheet Tangents": _editor('DOPESHEET'),
    "Time Slider Tangents": lambda kind: bpy.ops.allset.time_keys(action='TANGENT', tangent=kind),
    "Shift+S Tangents outside the key editors": lambda kind: bpy.ops.allset.set_tangent(kind=kind),
}


def _scene():
    ob = routes._three_keys()          # the current time is 10
    kr._pick(ob, (10,))
    return ob


def _curve(ob):
    fc = kr._fc(ob)
    return [(kp.interpolation, kp.handle_left_type, kp.handle_right_type,
             tuple(round(v, 4) for v in kp.handle_left), tuple(round(v, 4) for v in kp.handle_right))
            for kp in fc.keyframe_points]


def test_every_tangent_entry_gives_the_same_curve():
    bad = []
    for kind in KINDS:
        got = {}
        for name, run in ENTRIES.items():
            ob = _scene()
            assert run(kind) == {'FINISHED'}, (name, kind)
            got[name] = _curve(ob)
        if len({repr(v) for v in got.values()}) != 1:
            bad.append((kind, got))
    assert not bad, bad


def test_a_locked_curve_keeps_its_tangents_from_every_entry():
    for name, run in ENTRIES.items():
        ob = _scene()
        before = _curve(ob)
        kr._fc(ob).lock = True
        run("FLAT")
        assert _curve(ob) == before, name
