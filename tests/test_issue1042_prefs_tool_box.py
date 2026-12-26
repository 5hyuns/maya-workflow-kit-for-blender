"""#1042: on the Preferences window's UI Elements page the Tool Box row is a check box with its label beside it, like
the rows around it (it was a button with a centred label), and the page lists the Tool Settings Tab preference."""

import bpy

import kit

MOD = kit.MODULE


def _mod(name):
    from importlib import import_module
    return import_module(MOD + name)


def _page_rows(key):
    data = _mod(".ui.maya_prefs_data")
    return [row for _section, items in data.BY_KEY[key][4] for row in items]


def _draw(row):
    log = []

    class _Lay:
        def __getattr__(self, name):
            def call(*a, **k):
                log.append((name, a, k))
                return self
            return call

    _mod(".ui.maya_prefs")._draw_row(_Lay(), bpy.context, row)
    return log


def test_tool_box_row_is_a_check_box_like_its_neighbours():
    kit.maya_mode_on()
    wm = bpy.context.window_manager
    rows = _page_rows("UI_ELEMENTS")
    tool_box = next(row for row in rows if row[-1] == "Tool Box")
    assert _draw(tool_box) == [("prop", (wm, "allset_prefs_toolbox"), {"text": "Tool Box"})]
    help_line = next(row for row in rows if row[-1] == "Help Line")
    prefs = _mod(".preferences").get()
    assert _draw(help_line) == [("prop", (prefs, "show_help_line"), {"text": "Help Line"})]


def test_every_toggle_row_has_its_check_box():
    kit.maya_mode_on()
    maya_prefs = _mod(".ui.maya_prefs")
    wm = bpy.context.window_manager
    ops = [row for _k, _s, row in _mod(".ui.maya_prefs_data").rows("op")]
    assert ops, "the Tool Box row"
    for _kind, idname, _label in ops:
        name = maya_prefs.OP_PROPS[idname]
        assert type(wm).bl_rna.properties[name].type == 'BOOLEAN', name
        assert getattr(wm, name) == bool(maya_prefs.OP_STATES[idname](bpy.context)), name
        setattr(wm, name, getattr(wm, name))        # writing the state it has runs nothing


def test_ui_elements_page_lists_the_tool_settings_tab_preference():
    kit.maya_mode_on()
    rows = _page_rows("UI_ELEMENTS")
    assert ("pref", "tool_settings_tab", "Tool Settings Tab") in rows, rows
    prefs = _mod(".preferences").get()
    assert prefs.tool_settings_tab is False
    assert _draw(("pref", "tool_settings_tab", "Tool Settings Tab")) == [
        ("prop", (prefs, "tool_settings_tab"), {"text": "Tool Settings Tab"})]
    assert ("pref", "tool_settings_tab") in {(r[0], r[1]) for r in _mod(".ui.maya_prefs").editable_rows()}
