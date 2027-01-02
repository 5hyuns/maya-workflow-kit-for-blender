"""With no key selected in the Graph Editor or the Dope Sheet, Delete, Cut, Copy and Bake Channel, the middle mouse drag
and the move and scale keys say "No keys selected"; with a key selected they do not. A left drag selects the key it
starts on and says nothing."""
import types
from importlib import import_module

import bpy

import kit
import test_key_selection_one_rule as ks
import test_paste_back_one_rule as pb

driven = import_module(kit.MODULE + ".operators.graph_driven_keys")
keys = import_module(kit.MODULE + ".operators.graph_keys")
menu = import_module(kit.MODULE + ".operators.graph_key_menu")
move = import_module(kit.MODULE + ".operators.graph_move")
SAID = ["No keys selected"]


def _said(cls, name, event=None, **props):
    """What the Help Line says of the operator's ``name`` (its keys are left as they are). It shows no report of an
    operator that passes the event on."""
    out = []
    op = types.SimpleNamespace(report=lambda _kind, text: out.append(text), execute=lambda _context: {'FINISHED'},
                               **props)
    got = getattr(cls, name)(op, bpy.context, *([] if event is None else [event]))
    return [] if 'PASS_THROUGH' in got else out


def _entries(ui_type):
    drag = types.SimpleNamespace(type='MIDDLEMOUSE')
    out = {action: lambda action=action: _said(keys.ALLSET_OT_key_edit, "execute", action=action)
           for action in ("DELETE", "CUT", "COPY")}
    out["the Delete key"] = lambda: _said(driven.ALLSET_OT_graph_driven_delete, "invoke", drag)
    out["Ctrl+C"] = lambda: _said(driven.ALLSET_OT_graph_driven_copy, "invoke", drag)
    out["Bake Channel"] = lambda: _said(menu.ALLSET_OT_bake_channel, "execute")
    out["middle drag, W"] = lambda: _said(move.ALLSET_OT_graph_move_snap, "invoke", drag, scale=False)
    if ui_type == 'DOPESHEET':
        out["R"] = lambda: _said(move.ALLSET_OT_graph_move_snap, "invoke", drag, scale=True)
    return out


def test_it_says_that_no_key_is_selected():
    bad = {}
    for ui_type in pb.EDITORS.values():
        for name in _entries(ui_type):
            for clicked, want in (("", SAID), ("tx", [])):
                ks._scene(None, clicked)
                before = pb._all_keys()
                with pb.kr.Editor(ui_type):
                    said = _entries(ui_type)[name]()
                if said != want:
                    bad[ui_type, name, clicked] = said
                if not clicked and pb._all_keys() != before:
                    bad[ui_type, name, "keys"] = "changed"
    assert not bad, bad


def test_a_left_drag_says_nothing():
    ks._scene(None, "")
    with pb.kr.Editor('DOPESHEET'):
        left = types.SimpleNamespace(type='LEFTMOUSE')
        assert _said(move.ALLSET_OT_graph_move_snap, "invoke", left, scale=False) == []


def test_other_editors_go_by_the_frame():
    """Outside the key editors Delete Keys goes by the current frame: nothing is said of selected keys."""
    ks._scene(None, "")
    bpy.context.scene.frame_set(10)
    assert "No keys selected" not in _said(keys.ALLSET_OT_key_edit, "execute", action="COPY")


def _only_a_handle():
    fc = pb.compat.id_fcurves(bpy.data.objects[ks.B])[0]
    fc.keyframe_points[0].select_right_handle = True


def _locked():
    fc = pb.compat.id_fcurves(bpy.data.objects[ks.B])[0]
    fc.keyframe_points[0].select_control_point = fc.lock = True


def test_what_blender_still_handles_is_passed_on():
    """A tangent handle alone, a key on a locked curve, mask frames and the Graph Editor's Drivers mode: nothing is
    said, Blender's own command decides."""
    bad = {}
    for case, ui_type, make, mode in (
            ("a handle", 'FCURVES', _only_a_handle, None), ("a handle", 'DOPESHEET', _only_a_handle, None),
            ("a locked curve", 'FCURVES', _locked, None), ("a locked curve", 'DOPESHEET', _locked, None),
            ("mask frames", 'DOPESHEET', None, 'MASK'), ("Grease Pencil frames", 'DOPESHEET', None, 'GPENCIL'),
            ("drivers", 'FCURVES', None, 'DRIVERS')):
        for name in _entries(ui_type):
            if name == "Bake Channel":                   # it needs keys
                continue
            ks._scene(None, "")
            if make:
                make()
            with pb.kr.Editor(ui_type):
                space = bpy.context.space_data
                old = space.mode
                space.mode = mode or old
                said = _entries(ui_type)[name]()
                space.mode = old
            if "No keys selected" in said:
                bad[case, ui_type, name] = said
    assert not bad, bad
