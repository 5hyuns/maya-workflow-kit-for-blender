"""An Error of a Maya command stays an Error, with the command's text, whichever entry ran it and whatever language
Blender translates its reports into: Skin > Bind Skin and Modify > Freeze Transformations with nothing selected from
their own key, the menu, a key of the menu item, a marking menu, G, the shelf, their option box and a panel menu row.
Modify > Center Pivot with nothing selected says nothing from any of them. The texts are written out."""

import contextlib
import io
from importlib import import_module

import bpy

import kit


def _mod(name):
    return import_module(kit.MODULE + "." + name)


maya_errors = _mod("operators.maya_errors")
menu_map = _mod("ui.menu_map")

PATH, TEXT = "Skin/Bind Skin", "Select objects to bind."
# menu path -> (operator, option box, the Error with nothing selected)
COMMANDS = {
    PATH: ("bind_skin", "opt_bind_skin_maya", TEXT),
    "Modify/Freeze Transformations": (
        "freeze_transform", "opt_freeze",
        "This command requires at least 1 argument(s) to be specified or selected;  found 0."),
}
# the word Blender puts before an Error raised in the caller
HEAD = {"en_US": "Error: ", "ja_JP": "エラー: ", "zh_HANS": "错误: ", "ko_KR": "오류: "}


class Said:
    """An operator that notes its reports."""
    def __init__(self):
        self.got = []

    def report(self, kind, text):
        self.got.append((*kind, text))


def _raised(run):
    try:
        run()
    except RuntimeError as ex:
        return str(ex).strip()
    return None


def _op(name, **props):
    return lambda: getattr(bpy.ops.allset, name)(**props)


def _nested(run):
    """An entry that isn't an operator of its own here: its RuntimeError goes to ``report_nested``."""
    def call():
        op = Said()
        try:
            run()
        except RuntimeError as ex:
            maya_errors.report_nested(op, ex)
        assert len(op.got) == 1, op.got
        kind, text = op.got[0]
        if kind == 'ERROR':
            raise RuntimeError(HEAD[bpy.context.preferences.view.language] + text)
    return call


def _marking(path):
    _mod("marking.modal").run_action(bpy.context, menu_map.MAP[path])


def _repeat(path):
    _mod("operators.repeat_maya").run_entry(bpy.context, {"action": ("item", path), "path": path})


def _shelf(path):
    store = _mod("ui.shelf_store")
    shelf = store.shelf_data.DEFAULT
    store.add_menu_item(bpy.context, path, shelf)
    buttons = store.editable_buttons(shelf)
    try:
        bpy.ops.allset.shelf_button(shelf=shelf, index=store.factory_count(shelf) + len(buttons) - 1)
    finally:
        buttons.pop()
        store.save_user()


def _panel_row(op):
    window = bpy.context.window_manager.windows[0]
    area = next(a for a in window.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with bpy.context.temp_override(window=window, area=area, region=region):
        bpy.ops.allset.panel_run(op="allset." + op)


def _entries(path, op, box=None):
    out = {"key": _op(op), "menu": _op("menu_item", item=path),
           "key of the menu item": _op("menu_item", item=path, hotkey=True),
           "marking menu": _nested(lambda: _marking(path)), "G": _nested(lambda: _repeat(path)),
           "shelf": lambda: _shelf(path), "panel menu": lambda: _panel_row(op)}
    if box is not None:
        out["option box"] = _op(box)
    return out


class _Language:
    def __init__(self, name):
        self.name = name

    def __enter__(self):
        view = bpy.context.preferences.view
        self.keep = view.language, view.use_translate_reports
        view.language, view.use_translate_reports = self.name, True

    def __exit__(self, *_ex):
        view = bpy.context.preferences.view
        view.language, view.use_translate_reports = self.keep


def _scene():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.ops.mesh.primitive_cube_add()
    bpy.context.active_object.select_set(False)


def test_every_entry_reports_the_error_as_an_error():
    wrong = []
    for language, head in HEAD.items():
        for path, (op, box, text) in COMMANDS.items():
            for entry, run in _entries(path, op, box).items():
                _scene()
                with _Language(language):
                    got = _raised(run)
                if got != head + text:
                    wrong.append((language, path, entry, got))
    assert not wrong, wrong


def test_center_pivot_with_nothing_selected_says_nothing():
    """Neither a warning nor an Error, in object mode and with no component picked."""
    wrong = []
    for mode in ('OBJECT', 'EDIT'):
        for entry, run in _entries("Modify/Center Pivot", "center_pivot").items():
            _scene()
            if mode == 'EDIT':
                bpy.ops.object.mode_set(mode='EDIT')
                bpy.ops.mesh.select_all(action='DESELECT')
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                error = _raised(run) if entry not in {"marking menu", "G"} else None
                if entry == "marking menu":
                    _marking("Modify/Center Pivot")
                elif entry == "G":
                    _repeat("Modify/Center Pivot")
            if error is not None or out.getvalue():
                wrong.append((mode, entry, error, out.getvalue()))
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    assert not wrong, wrong


def test_the_delayed_shelf_run_shows_the_error():
    """A shelf button that waits for a double click runs from a timer: its Error goes to the Help Line."""
    warnings, store, run = _mod("operators.command_warnings"), _mod("ui.shelf_store"), _mod("ui.shelf_run")
    shelf = store.shelf_data.DEFAULT
    store.add_menu_item(bpy.context, PATH, shelf)
    buttons = store.editable_buttons(shelf)
    shown = []
    keep, warnings.show = warnings.show, lambda texts, kind='WARNING': shown.append((kind, texts))
    try:
        for language in HEAD:
            _scene()
            with _Language(language):
                run.run_pending((shelf, store.factory_count(shelf) + len(buttons) - 1))
    finally:
        warnings.show = keep
        buttons.pop()
        store.save_user()
    assert shown == [('ERROR', [TEXT])] * 4, shown


def test_two_errors_are_two_reports():
    for head in ("Error: ", "エラー: "):
        op = Said()
        with _Language("ja_JP"):
            maya_errors.report_nested(op, RuntimeError(f"{head}one\nmore of one\n{head}two\n"))
        assert op.got == [('ERROR', "one\nmore of one"), ('ERROR', "two")], op.got


def test_what_is_not_an_error_report_is_a_warning():
    for text, said in (("Error in the name", "Error in the name"), ("first\nlast", "last"),
                       ("エラー: Python: Traceback (most recent call last):\n  x\nValueError: v", "ValueError: v")):
        op = Said()
        with _Language("ja_JP"):
            maya_errors.report_nested(op, RuntimeError(text))
        assert op.got == [('WARNING', said)], op.got


def test_every_operator_shows_its_error_without_blenders_box():
    """Each operator of Maya mode has the ``report`` that keeps Blender's "Report: Error" box away when a key or a click
    runs it (tests/gui/gui_error_next_key.py presses the next key after an Error from every entry)."""
    warnings, switch = _mod("operators.command_warnings"), _mod("switch")
    kinds = _mod("safe_reg").own_operators(switch._mode_prefixes())
    rest = [c.__name__ for c in kinds if c.is_registered and c.__getattribute__ is not warnings._with_report]
    assert rest == ["ALLSET_OT_command_warnings"], rest
    assert len(kinds) > 500, len(kinds)


def test_a_hidden_object_is_named_in_every_language():
    """Blender's refusal to edit a hidden object is translated too; the kit's warning names the object."""
    for language in HEAD:
        _scene()
        ob = bpy.context.view_layer.objects.active
        ob.name = "box"
        ob.hide_viewport = True
        op = Said()
        with _Language(language):
            try:
                bpy.ops.object.mode_set(mode='EDIT')
            except RuntimeError as ex:
                maya_errors.report_nested(op, ex)
        assert op.got == [('WARNING', "box is hidden: show it (Display > Show) first")], (language, op.got)


def test_the_script_editor_line_has_no_translated_word():
    """An error of a Python line reads the same in every language: without Blender's word for the kind of report and
    its last line, the place in the kit that ran the script."""
    runner = _mod("command_line.runner")
    for language in HEAD:
        with _Language(language):
            res = runner.run("1 / 0", remember=False)
        assert res.error, language
        assert res.text == "# Error: ZeroDivisionError: file <maya console> line 1: division by zero", (language, res.text)
        trace = "\n".join(runner._last_run["error"][2])        # what "Show stack trace" prints
        assert "Traceback" not in trace and not trace.startswith(HEAD[language]), (language, trace)
        assert trace.splitlines()[-1] == "ZeroDivisionError: division by zero", (language, trace)


def test_an_error_on_the_whole_mesh_is_an_error():
    """Edit Mesh > Poke on a selected object runs on every face; an Error on the way is the menu item's Error."""
    saved_options = _mod("operators.saved_options")

    def refuse(*_args, **_kw):
        raise maya_errors.MayaError("refused")
    keep, saved_options.run = saved_options.run, refuse
    try:
        for language, head in HEAD.items():
            _scene()
            bpy.context.active_object.select_set(True)
            with _Language(language):
                got = _raised(_op("menu_item", item="Edit Mesh/Poke"))
            assert got == head + "refused", (language, got)
            assert bpy.context.mode == 'OBJECT'
    finally:
        saved_options.run = keep
