"""A command's warnings are shown whichever entry ran it: a menu item, a key bound to a menu item, a marking menu
entry, a shelf button (at once or a moment after the click), G, a panel menu row, a hotkey of a command without a menu
item, a hotkey over the Hypergraph, a zone menu of the hotbox (a menu name of the hotbox opens the same menu rows as
the menu bar) and the key of a command with saved option values. Each command runs with nothing selected or in a mode
it refuses; the expected texts are written out. A warning of an operator that the command only uses for its own work is
not the command's, and an error is reported by the entry, not as a warning. That the texts reach the Help Line and the
Script Editor's history is in tests/gui/gui_command_warnings.py.

The hard scenes (a hidden object, a moved pivot, a constraint, joints, a locked channel, an animation layer ...) are left
out: they change what a command does, and each command has its own test for that. Here only the way of a finished
warning to the Help Line is looked at, which reads neither the scene nor the selection."""

import ast
import sys
from importlib import import_module
from types import SimpleNamespace

import bpy

import kit


def _mod(name):
    return import_module(kit.MODULE + "." + name)


warnings = _mod("operators.command_warnings")
modal = _mod("marking.modal")
repeat_maya = _mod("operators.repeat_maya")
shelf_store = _mod("ui.shelf_store")
shelf_run = _mod("ui.shelf_run")
menu_map = _mod("ui.menu_map")

# menu path -> (scene, the warnings); "nothing" = a cube that is not selected, "empty" = no object
COMMANDS = {
    "Modify/Reset Transformations": ("nothing", ["Nothing selected"]),
    "Edit/Parent": ("nothing", ["Select the children, then the parent last"]),
    # the whole-mesh rule of the menu item
    "Edit Mesh/Poke": ("nothing", ["Nothing selected."]),
    # a command that calls another one, which warns too: only its own warning
    "Generate/Interactive Grooming Tools/Comb Brush": ("empty", ["Select a hair Curves object or the mesh it grows on."]),
    # an Error, which the entry reports itself
    "Modify/Freeze Transformations": ("nothing", []),
    # nothing to do, nothing said
    "Modify/Center Pivot": ("nothing", []),
    # done without a warning
    "Create/Locator": ("nothing", []),
}


def _scene(kind="nothing"):
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    if kind == "nothing":
        bpy.ops.mesh.primitive_cube_add()
        bpy.context.active_object.select_set(False)


def _heard(fn):
    """The texts shown by each command that ``fn`` ran."""
    shown = []
    keep = warnings.show
    warnings.show = lambda texts, kind='WARNING': shown.append(texts) if kind == 'WARNING' else None
    out = sys.stdout
    try:
        try:
            fn()
        except RuntimeError:
            pass
    finally:
        warnings.show = keep
    assert sys.stdout is out                     # Python's output is given back
    return shown


def _menu(path):
    bpy.ops.allset.menu_item(item=path)


def _item_key(path):
    bpy.ops.allset.menu_item(item=path, hotkey=True)


def _marking(path):
    modal.run_action(bpy.context, menu_map.MAP[path])


def _repeat(path):
    repeat_maya.run_entry(bpy.context, {"action": ("item", path), "path": path})


def _shelf(path, run):
    shelf = shelf_store.shelf_data.DEFAULT
    shelf_store.add_menu_item(bpy.context, path, shelf)
    buttons = shelf_store.editable_buttons(shelf)
    try:
        run(shelf, shelf_store.factory_count(shelf) + len(buttons) - 1)
    finally:
        buttons.pop()
        shelf_store.save_user()


def _hotbox(path):
    """A menu of a hotbox zone, released on the row."""
    held = SimpleNamespace(_cleanup=lambda _context: None, report=lambda _kind, _text: None)
    item = SimpleNamespace(action=("item", path), label="")
    modal.ALLSET_OT_mm_engine._finish(held, bpy.context, ("RUN", item, False))


def _shelf_later(path):
    _shelf(path, lambda shelf, index: shelf_run.run_pending((shelf, index)))


ENTRIES = {"menu": _menu, "key of the menu item": _item_key, "marking menu": _marking, "G": _repeat, "hotbox": _hotbox,
           "shelf, after the double-click time": _shelf_later}


def test_every_entry_shows_the_commands_own_warnings():
    wrong = []
    for path, (kind, texts) in COMMANDS.items():
        for entry, run in ENTRIES.items():
            _scene(kind)
            got = _heard(lambda: run(path))
            if got != ([texts] if texts else []):
                wrong.append((path, entry, got))
    assert not wrong, wrong


def test_a_menu_item_warning_from_its_mode_rule_shows_from_every_entry():
    """Component mode: the item's own warning; a click on the menu row reports it itself or through the rule."""
    path, text = next((p, r[1]) for p, r in menu_map.EDIT_MODE.items() if r[0] == "warn" and p in menu_map.MAP)
    for entry, run in ENTRIES.items():
        _scene()
        bpy.ops.object.mode_set(mode='EDIT')
        assert _heard(lambda: run(path)) == [[text]], (path, entry)
    bpy.ops.object.mode_set(mode='OBJECT')


def test_a_panel_menu_row_shows_its_commands_warning():
    """View > Center View of Selection in an empty scene (a view's panel menu)."""
    _scene("empty")
    window = bpy.context.window_manager.windows[0]
    area = next(a for a in window.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with bpy.context.temp_override(window=window, area=area, region=region):
        got = _heard(lambda: bpy.ops.allset.panel_run(op="allset.center_view_selection"))
    assert got == [["Nothing to center on"]], got


def test_a_hotkey_of_a_command_without_a_menu_item_shows_its_warning():
    """The UV Toolkit's Rotate button on a key, no UV selected."""
    _scene()
    bpy.context.active_object.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='DESELECT')
    got = _heard(lambda: bpy.ops.allset.hotkey_command(item="UVToolkitRotateClockwise"))
    bpy.ops.object.mode_set(mode='OBJECT')
    assert got == [["Select UVs to rotate"]], got


def test_a_hotkey_over_the_hypergraph_shows_its_commands_warning():
    hypergraph = _mod("ui.hypergraph")
    event = SimpleNamespace(type='F20', value='PRESS', shift=False, ctrl=False, alt=False, oskey=False)
    item = SimpleNamespace(idname="allset.reset_transform", properties=None)
    keep, hypergraph.forward_item = hypergraph.forward_item, lambda _context, _event: item
    try:
        _scene()
        got = _heard(lambda: hypergraph.ALLSET_OT_hg_key.invoke(None, bpy.context, event))
    finally:
        hypergraph.forward_item = keep
    assert got == [["Nothing selected"]], got


def test_a_click_on_a_shelf_icon_shows_the_buttons_own_warning():
    """The icon runs the shelf button's operator: a button kept for edit mode warns in object mode."""
    shelf_mod = _mod("ui.shelf")
    _scene()

    def click(shelf, index):
        record = shelf_store.editable_buttons(shelf)[-1]
        record["required_mode"] = "EDIT_MESH"
        keep = shelf_mod.slot_button, shelf_run.double_click_kind
        shelf_mod.slot_button = lambda _context, _slot: (shelf, (index, "", "", ""))
        shelf_run.double_click_kind = lambda *_a: None              # the button runs at once
        try:
            shelf_mod.ALLSET_OT_shelf_slot.invoke(SimpleNamespace(slot=0), bpy.context, None)
        finally:
            shelf_mod.slot_button, shelf_run.double_click_kind = keep
    got = _heard(lambda: _shelf("Modify/Freeze Transformations", click))
    assert len(got) == 1 and len(got[0]) == 1 and "EDIT_MESH" in got[0][0], got


def test_a_key_of_a_command_with_saved_option_values_shows_its_warning():
    """Parent and Duplicate Special after their option box kept values: the key runs them with the values."""
    option_windows = _mod("operators.option_windows")
    for key, op, path, text in (
            ("parent", bpy.ops.allset.parent, "Edit/Parent", "Select the children, then the parent last"),
            ("duplicate_special_maya", bpy.ops.allset.duplicate_special, "Edit/Duplicate Special", "Nothing selected")):
        window = option_windows._BY_KEY[key]
        option_windows.store(key, window.defaults())
        try:
            _scene()
            got = {"key": _heard(lambda: op(use_saved=True)), "menu": _heard(lambda: _menu(path))}
        finally:
            option_windows.store(key, None)
        assert got == {"key": [[text]], "menu": [[text]]}, (key, got)


# Modules that run an operator by its name or hand a nested call's error on, and are not ``RUNNERS``: why their calls
# are not "the command of an entry". A new module of that kind fails the test below until it is one or the other.
OWN_WORK = {
    "operators.create": "the primitive that Create adds",
    "operators.extrude": "the Blender operator behind Extrude",
    "operators.file_io": "Blender's importer behind Import",
    "operators.file_io_export": "Blender's exporter behind Export",
    "operators.fx": "Quick Smoke behind the fluid command",
    "operators.graph_key_edits": "the Dope Sheet's own copy and paste of frames; the kit's command says what came of it",
    "operators.group": "the drag that places a new group",
    "operators.manip": "a drag, which keeps its own reports",
    "operators.uv_manip_drag": "a drag, which keeps its own reports",
    "operators.view_nav": "a drag, which keeps its own reports",
    "operators.poly_remesh": "the check of the selection",
    "operators.repeat_maya": "a kit command goes through marking.modal; the rest is Blender's own repeat",
    "operators.saved_options": "goes through operators.option_windows",
    "ui.editor_icon_row": "goes through marking.modal",
    "ui.in_view_modifiers": "the modifier that the button adds",
    "ui.tool_settings": "goes through the option it sets",
    "ui.toolbox_layouts": "opens windows",
    "ui.window_places": "opens windows",
}
# entries whose command's warnings are not shown yet
OPEN = {
    "operators.graph_key_menu": "Dope Sheet > Curves: the Graph Editor command it runs, from the menu and a key",
    "ui.ae_operators": "a button of the Attribute Editor on another object than the active one",
    "ui.time_slider_menu": "Delete over the Time Slider",
}


def _by_name(node):
    """``getattr(getattr(bpy.ops, module), name)``"""
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "getattr"):
        return False
    return ast.unparse(node.args[0]).startswith("bpy.ops") or _by_name(node.args[0])


def _runs_by_name(source):
    for fn in ast.walk(ast.parse(source)):
        if not isinstance(fn, ast.FunctionDef):
            continue
        nodes = list(ast.walk(fn))
        pairs = [(n.targets[0], n.value) for n in nodes if isinstance(n, ast.Assign)]
        for target, value in list(pairs):           # run, args = getattr(...), ...
            if isinstance(target, ast.Tuple) and isinstance(value, ast.Tuple):
                pairs += zip(target.elts, value.elts)
        names = {target.id for target, value in pairs if isinstance(target, ast.Name) and _by_name(value)}
        for call in (n for n in nodes if isinstance(n, ast.Call)):
            if _by_name(call.func) or isinstance(call.func, ast.Name) and call.func.id in names or \
                    isinstance(call.func, ast.Attribute) and call.func.attr == "report_nested":
                return True
    return False


def test_every_module_that_runs_commands_is_known():
    """A command is run by its name, or its error is handed on (``report_nested``). A module that calls one fixed
    operator and drops its error is not found here."""
    import os
    root = os.path.dirname(import_module(kit.MODULE).__file__)
    found = set()
    for folder, _dirs, files in os.walk(root):
        for name in files:
            if name.endswith(".py"):
                path = os.path.join(folder, name)
                with open(path, encoding="utf-8") as fh:
                    if _runs_by_name(fh.read()):
                        found.add(os.path.relpath(path, root)[:-3].replace(os.sep, "."))
    rest = {m for m in found if not m.startswith(warnings.RUNNERS)}
    assert rest == set(OWN_WORK) | set(OPEN), (rest - set(OWN_WORK) - set(OPEN), (set(OWN_WORK) | set(OPEN)) - rest)


def test_an_error_is_not_shown_as_a_warning():
    """Mesh > Remesh with nothing selected is an Error, which the entry itself reports."""
    _scene()
    assert _heard(lambda: _marking("Mesh/Remesh")) == []


def test_the_translated_report_is_heard():
    """Blender translates the word "Warning" of a report; the command's text comes through as it is."""
    view = bpy.context.preferences.view
    keep = view.language, view.use_translate_reports
    try:
        view.language, view.use_translate_reports = "ja_JP", True
        _scene()
        got = _heard(lambda: _menu("Modify/Reset Transformations"))
    finally:
        view.language, view.use_translate_reports = keep
    assert len(got) == 1 and len(got[0]) == 1 and ":" not in got[0][0], got


def test_other_output_passes_through():
    """What a command prints is still printed, and a printed line that looks like a warning is not a report."""
    import io
    out, keep = io.StringIO(), sys.stdout
    sys.stdout = out
    try:
        def run():
            with warnings.heard():
                print("Warning: printed")
        assert _heard(run) == []
    finally:
        sys.stdout = keep
    assert out.getvalue() == "Warning: printed\n", out.getvalue()
