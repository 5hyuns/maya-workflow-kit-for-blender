"""#786: the Hotkey Editor lists Maya's Select Tool, Lasso Tool and Paint Selection Tool under Other items > Tools,
ready to bind; each picks that tool, in the 3D View and in the UV Editor alike."""

from importlib import import_module

import kit

kit_cmds = import_module(kit.MODULE + ".keymap.hotkey_kit")
rows_mod = import_module(kit.MODULE + ".keymap.hotkey_rows")

TOOLS = {"SelectTool": "builtin.select_box", "LassoTool": "builtin.select_lasso",
         "ArtPaintSelectTool": "builtin.select_circle"}


def test_select_tools_are_bindable_commands():
    for command, tool in TOOLS.items():
        entry = kit_cmds.BY_COMMAND[command]
        assert entry[2] == "Other items.Tools", entry
        if command == "ArtPaintSelectTool":         # the Modeling Toolkit's Drag style is the same tool
            assert entry[3:5] == ("allset.drag_tool", {"style": "PAINT"}), entry
        else:
            assert entry[3:5] == ("wm.tool_set_by_id", {"name": tool}), entry
    rows = {r["command"]: r for r in rows_mod.command_rows(0)}
    for command in TOOLS:
        row = rows[command]
        assert row["editable"] and row["category"] == "Other items > Tools", row
        assert row["check"] == (rows_mod.COMMAND_KEYMAP, "allset.hotkey_command", {"item": command}), row


def test_the_commands_name_tools_blender_has():
    from bl_ui.space_toolsystem_common import ToolSelectPanelHelper
    for space, mode in (('VIEW_3D', 'EDIT_MESH'), ('IMAGE_EDITOR', 'UV')):
        cls = ToolSelectPanelHelper._tool_class_from_space_type(space)
        ids = {getattr(t, "idname", None) for group in cls.tools_from_context(None, mode=mode)
               for t in (group if isinstance(group, tuple) else (group,)) if t is not None}
        for tool in TOOLS.values():
            assert tool in ids, (space, tool)
