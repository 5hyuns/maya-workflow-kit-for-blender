"""Owner rows (see tests/test_owner_routes.py) for the key selection: every command that makes keys says what is
selected after it in key_scope (kept, the new keys, none), and every paste of a key editor asks key_scope which curves
the user chose."""
import bpy

import kit  # noqa: F401
import test_key_selection_one_rule as ks
import test_owner_routes as orr
import test_paste_back_one_rule as pb


def _clicked():
    ks._scene(None, "tx")


def _copied():
    ks._scene(ks._copied_from_a(lambda: pb.run_key_edit("COPY", 'FCURVES')), "tx")
    bpy.context.scene.frame_set(20)


def _entry(rows, name):
    needs, command = rows[name][:2]
    assert needs is None, name
    return lambda _state: command()


def test_key_selection_rows():
    kept = ("S", "Shift+W", "Auto Key", "setKeyframe", "Set Breakdown Key", "Key Selected",
            "Key All Keyable", "Breakdown All")
    orr.run_rows([
        ("Keep the key selection over a command that makes keys", "operators.key_scope.selection_kept", _clicked,
         {name: _entry(ks.KEEP, name) for name in kept}),
        ("Select the keys a tool made", "operators.key_scope.new_keys_selected", _clicked,
         {name: _entry(ks.NEW, name) for name in ("Insert Key tool", "Add Key tool")}),
        ("Leave no key selected", "operators.key_scope.selection_emptied", _clicked,
         {name: _entry(ks.EMPTIED, name) for name in ("Graph Editor Bake Channel", "Dope Sheet Bake Channel")}),
        ("Which curves a paste in a key editor goes onto", "operators.key_scope.chosen_curves", _copied,
         {name: lambda _state, ui_type=ui_type: pb.run_key_edit("PASTE", ui_type)
          for name, ui_type in pb.EDITORS.items()}),
    ])
