"""A kit menu row or a panel button that runs a menu command's operator itself (a Channel Box or Attribute Editor
menu row, a toolkit button) is what G (Edit > Repeat) repeats next, like the command's menu item and like Maya; the
command's hotkey leaves what G repeats as it was. The row says what it is: its operator takes the ``as_row`` mark
(``after_steps.RowEntry``) and the drawing code sets it (``after_steps.mark_row``). The Time Slider's step, key and
play buttons, the Status Line's buttons, the Graph Editor's tangent buttons, the Script Editor's Clear icons and
the Tool Settings' pivot Reset button leave what G repeats as it was (``after_steps.leave_repeat``); the menu items
of the same commands are repeated. ``LEFT_BY_THE_RULE`` names these buttons. The Tool Settings'
Bake button is a row: G repeats it, as released.

``ROW_OPERATORS`` lists the operators drawn as rows; the list may only get shorter (a row that becomes an
``allset.menu_item`` row leaves it). ``ROWS_BY_THE_RULE`` names the rows that G repeats like Maya, ``ROWS_KIT_RULE``
the ones that follow the kit's own rule."""

import os
import re
import tempfile
import types
from importlib import import_module
from unittest import mock

import bpy

import kit

after_steps = import_module(kit.MODULE + ".after_steps")
repeat_maya = import_module(kit.MODULE + ".operators.repeat_maya")

SPHERE = "Create/Polygon Primitives/Sphere"

ROW_OPERATORS = (
    "add_attribute", "bake_pivot", "bookmark_create", "bookmark_delete", "bookmark_edit", "bookmark_frame",
    "bookmark_go", "bookmark_manager", "ce_load", "character_create", "character_edit", "component_mode",
    "create_quick_select_set", "create_reference", "create_set", "cut_sew_tool_set", "delete", "delete_attribute",
    "delete_history", "dock_show", "edit_attribute", "freeze_transform", "hs_node",
    "material_attributes", "new_maya_scene",
    "open_editor", "playback_range_anim", "pose_interpolator_create", "reference_cmd",
    "reference_offline", "render", "script_editor",
    "script_run", "script_tab", "sdk_window", "shape_add_target", "shape_create", "shape_key",
    "shape_pick", "shelf_editor_open", "switch_mode", "time_keys", "time_set_range", "trax_clip_edit",
    "trax_create_clip", "trax_delete_source", "uv_align_to", "uv_component", "uv_cut", "uv_distribute", "uv_flip",
    "uv_layout_along", "uv_measure_pixel_distance", "uv_normalize", "uv_pin_selection", "uv_sew",
    "uv_snap_together", "uv_stitch_together", "uv_straighten_uvs", "uv_unpin_all",
)

# The buttons that leave what G repeats as it was: operator -> where it is drawn.
LEFT_BUTTONS = {
    "frame_step": "ui/time_slider_header.py", "key_jump": "ui/time_slider_header.py",
    "play": "ui/time_slider_header.py", "range_jump": "ui/time_slider_header.py",
    "reset_pivot": "ui/manipulator_tools.py",
    "set_tangent": "ui/graph_editor.py",
}
# Buttons that leave G and are drawn through a helper or a table (no operator name at the call): file -> operators.
# Render is also the Render View's own button and New Scene also the add-on preferences' button, which are repeated.
ALSO_ROWS = {"render", "new_maya_scene"}
LEFT_BY_HELPER = {
    "ui/status_line.py": ("new_maya_scene", "open_scene", "save_scene", "make_live", "render", "ipr_toggle", "render_settings", "hypershade", "light_editor",
                          "editor_toggle"),
    "ui/script_editor.py": ("script_clear",),
}

# Every button that leaves G: name -> (where it is drawn, operator, what tells it from the operator's other buttons:
# its icon in the Time Slider, its tangent kind, what it clears).
LEFT = {
    "Time Slider, go to the range start": ("ui/time_slider_header.py", "range_jump", "REW"),
    "Time Slider, step back one frame": ("ui/time_slider_header.py", "frame_step", "TRIA_LEFT_BAR"),
    "Time Slider, previous key": ("ui/time_slider_header.py", "key_jump", "PREV_KEYFRAME"),
    "Time Slider, pause": ("ui/time_slider_header.py", "play", "PAUSE"),
    "Time Slider, play backward": ("ui/time_slider_header.py", "play", "PLAY_REVERSE"),
    "Time Slider, play forward": ("ui/time_slider_header.py", "play", "PLAY"),
    "Time Slider, next key": ("ui/time_slider_header.py", "key_jump", "NEXT_KEYFRAME"),
    "Time Slider, step forward one frame": ("ui/time_slider_header.py", "frame_step", "TRIA_RIGHT_BAR"),
    "Time Slider, go to the range end": ("ui/time_slider_header.py", "range_jump", "FF"),
    "Tool Settings, pivot Reset": ("ui/manipulator_tools.py", "reset_pivot", ""),
    "Status Line, New Scene": ("ui/status_line.py", "new_maya_scene", ""),
    "Status Line, Open Scene": ("ui/status_line.py", "open_scene", ""),
    "Status Line, Save Scene": ("ui/status_line.py", "save_scene", ""),
    "Status Line, Make Live": ("ui/status_line.py", "make_live", ""),
    "Status Line, Render the current frame": ("ui/status_line.py", "render", ""),
    "Status Line, IPR": ("ui/status_line.py", "ipr_toggle", ""),
    "Status Line, Render Settings": ("ui/status_line.py", "render_settings", ""),
    "Status Line, Hypershade": ("ui/status_line.py", "hypershade", ""),
    "Status Line, Light Editor": ("ui/status_line.py", "light_editor", ""),
    "Status Line, the four panel toggles at the right end": ("ui/status_line.py", "editor_toggle", ""),
    "Graph Editor, Auto tangents": ("ui/graph_editor.py", "set_tangent", "AUTO"),
    "Graph Editor, Spline tangents": ("ui/graph_editor.py", "set_tangent", "SPLINE"),
    "Graph Editor, Clamped tangents": ("ui/graph_editor.py", "set_tangent", "CLAMPED"),
    "Graph Editor, Linear tangents": ("ui/graph_editor.py", "set_tangent", "LINEAR"),
    "Graph Editor, Flat tangents": ("ui/graph_editor.py", "set_tangent", "FLAT"),
    "Graph Editor, Stepped tangents": ("ui/graph_editor.py", "set_tangent", "STEPPED"),
    "Graph Editor, Plateau tangents": ("ui/graph_editor.py", "set_tangent", "PLATEAU"),
    "Graph Editor, Break tangents": ("ui/graph_editor.py", "set_tangent", "BREAK"),
    "Graph Editor, Unify tangents": ("ui/graph_editor.py", "set_tangent", "UNIFY"),
    "Script Editor, Clear History": ("ui/script_editor.py", "script_clear", "HISTORY"),
    "Script Editor, Clear Input": ("ui/script_editor.py", "script_clear", "INPUT"),
    "Script Editor, Clear All": ("ui/script_editor.py", "script_clear", "ALL"),
}
# The buttons that leave G, like Maya:
LEFT_BY_THE_RULE = (
    "Time Slider, go to the range start", "Time Slider, step back one frame", "Time Slider, previous key",
    "Time Slider, pause", "Time Slider, play backward", "Time Slider, play forward", "Time Slider, next key",
    "Time Slider, step forward one frame", "Time Slider, go to the range end",
    "Tool Settings, pivot Reset",
    "Status Line, New Scene", "Status Line, Open Scene", "Status Line, Save Scene",
    "Status Line, Make Live", "Status Line, Render the current frame", "Status Line, IPR",
    "Status Line, Render Settings", "Status Line, Hypershade", "Status Line, Light Editor",
    "Status Line, the four panel toggles at the right end",
    "Graph Editor, Auto tangents", "Graph Editor, Spline tangents", "Graph Editor, Clamped tangents",
    "Graph Editor, Linear tangents", "Graph Editor, Flat tangents", "Graph Editor, Stepped tangents",
    "Graph Editor, Plateau tangents", "Graph Editor, Break tangents", "Graph Editor, Unify tangents",
    "Script Editor, Clear History", "Script Editor, Clear Input", "Script Editor, Clear All",
)

# The row operators whose row or button G repeats, like Maya: the Channel Box's Channels > Freeze rows and Edit >
# Delete Attributes, the Attribute Editor's Attributes menu rows, the Time Slider menu's Delete, Cut, Copy and Set
# Range to > Start/End, the Outliner's Sets > Create Set, the UV Toolkit's Flip, Normalize and Cut buttons.
# A mark is for the operator: the other rows of ``time_keys`` and ``time_set_range`` follow the ones named here by the
# kit's own rule.
ROWS_BY_THE_RULE = ("add_attribute", "create_set", "delete_attribute", "edit_attribute", "freeze_transform",
                    "time_keys", "time_set_range", "uv_cut", "uv_flip", "uv_normalize")
# The other row operators, by the kit's own rule: the reason -> the operators.
ROWS_KIT_RULE = {
    "the Script Editor's Execute icons, tabs and Execute button: G repeats them, as released":
        ("script_run", "script_tab"),
    "the Tool Settings' Bake button, the kit's own: G repeats it, as released":
        ("bake_pivot",),
    "a row of a kit menu or a button of a kit panel: G repeats it like the rows and toolkit buttons above":
        ("bookmark_create", "bookmark_delete", "bookmark_edit", "bookmark_frame", "bookmark_go", "bookmark_manager",
         "ce_load", "character_create", "character_edit", "component_mode", "create_quick_select_set",
         "create_reference", "cut_sew_tool_set", "delete", "delete_history", "dock_show", "hs_node",
         "material_attributes", "new_maya_scene", "open_editor", "playback_range_anim", "pose_interpolator_create", "reference_cmd",
         "reference_offline", "render", "script_editor", "sdk_window", "shape_add_target", "shape_create",
         "shape_key", "shape_pick", "shelf_editor_open", "switch_mode", "trax_clip_edit", "trax_create_clip",
         "trax_delete_source", "uv_align_to", "uv_component", "uv_distribute", "uv_layout_along",
         "uv_measure_pixel_distance", "uv_pin_selection", "uv_sew", "uv_snap_together", "uv_stitch_together",
         "uv_straighten_uvs", "uv_unpin_all"),
}

# Drawing code that names its operator by a variable: the files and what they draw.
TABLE_DRAWN = {
    "ui/script_editor.py": "the Script Editor's icon row",
    "ui/reference_editor.py": "the Reference Editor's icon row",
    "ui/uv_toolkit.py": "the UV Toolkit's 3 x 3 button grids",
    "ui/time_slider_bookmarks.py": "the bookmark rows of the Time Slider menu",
    "ui/bookmark_manager.py": "the Bookmark Manager's buttons",
    "ui/menu_item_draw.py": "a menu row that runs an operator itself",
}


def _menu_commands():
    """The kit operators that a menu item runs (``allset.<name>`` -> name)."""
    return {idname.split(".", 1)[1] for idname in after_steps._table() if idname.startswith("allset.")} - {"menu_item"}


def _takes_mark(name):
    try:
        return "as_row" in getattr(bpy.ops.allset, name).get_rna_type().properties
    except (AttributeError, KeyError):
        return False


def _sources():
    root = os.path.dirname(after_steps.__file__)
    for folder, _dirs, files in os.walk(root):
        for name in files:
            if name.endswith(".py"):
                path = os.path.join(folder, name)
                with open(path, encoding="utf-8") as f:
                    yield os.path.relpath(path, root).replace(os.sep, "/"), f.read()


def test_the_listed_operators_take_the_mark():
    assert len(ROW_OPERATORS) == len(set(ROW_OPERATORS)) == 60
    missing = [name for name in ROW_OPERATORS if not _takes_mark(name)]
    assert not missing, missing
    commands = _menu_commands()
    extra = sorted(name for name in commands if _takes_mark(name) and name not in ROW_OPERATORS)
    assert not extra, f"operators that take the row mark and are not in the list: {extra}"
    assert not [name for name in ROW_OPERATORS if name not in commands], "a listed operator no menu item runs"
    left = set(LEFT_BUTTONS) | {name for names in LEFT_BY_HELPER.values() for name in names} - ALSO_ROWS
    assert not sorted(name for name in left if _takes_mark(name)), "a button that leaves G takes no row mark"
    assert not sorted(name for name in left if name not in commands), "a listed button no menu item runs"


def test_every_drawn_menu_command_is_marked():
    """No drawing code runs a menu command's operator without the mark: such a button would count as a hotkey."""
    commands = _menu_commands()
    classes = {}
    for _rel, text in _sources():
        for m in re.finditer(r'^class (ALLSET_OT_\w+)\(.*\):\n(?:.*\n){0,10}?\s+bl_idname = ["\']allset\.(\w+)["\']',
                             text, re.M):
            classes[m.group(1)] = m.group(2)
    drawn = re.compile(r'\.operator\(\s*(?:["\']allset\.(\w+)["\']|(?:\w+\.)*(ALLSET_OT_\w+)\.bl_idname)')
    unmarked, seen = [], set()
    for rel, text in _sources():
        for n, line in enumerate(text.splitlines(), 1):
            for m in drawn.finditer(line):
                name = m.group(1) or classes.get(m.group(2))
                if name not in commands:
                    continue
                if name in LEFT_BUTTONS:
                    if rel != LEFT_BUTTONS[name] or "leave_repeat(" not in line[:m.start()]:
                        unmarked.append(f"{rel}:{n} {name} (a button that leaves G)")
                    continue
                seen.add(name)
                if "mark_row(" not in line[:m.start()]:
                    unmarked.append(f"{rel}:{n} {name}")
    assert not unmarked, unmarked
    assert not sorted(seen - set(ROW_OPERATORS)), sorted(seen - set(ROW_OPERATORS))
    for rel in TABLE_DRAWN:
        text = next(t for r, t in _sources() if r == rel)
        assert "after_steps.mark_row(" in text, rel
    for rel in LEFT_BY_HELPER:
        text = next(t for r, t in _sources() if r == rel)
        assert "after_steps.leave_repeat" in text, rel
    assert "mark_row(" not in next(t for r, t in _sources() if r == "ui/status_line.py")


def test_the_mark_is_only_set_where_the_operator_takes_it():
    class Props:
        bl_rna = bpy.ops.allset.delete.get_rna_type()
        as_row = False
    props = Props()
    assert after_steps.mark_row(props) is props and props.as_row is True

    class Plain:
        bl_rna = bpy.ops.mesh.select_all.get_rna_type()
    plain = Plain()
    assert after_steps.mark_row(plain) is plain and not hasattr(plain, "as_row")
    assert after_steps.mark_row(None) is None


# --- what G names after a row's run ---------------------------------------------------------------------------

# operator, the menu item whose values the row sets, component mode?, Edit > Repeat after the row's run.
# 'Repeat "Sphere"' = the row is no command for G (a component mode switch, a pick): G stays on the Sphere made before.
ROWS = (
    ("bake_pivot", "Modify/Bake Pivot", False, 'Repeat "Bake Pivot"'),
    ("bookmark_create", "Visualize/Time Slider Bookmarks/Create", False, 'Repeat "Create"'),
    ("ce_load", "Component Editor/Layout/Load Selected Components", False, 'Repeat "Load Components"'),
    ("character_create", "Control/Create Character Set", False, 'Repeat "Create Character Set"'),
    ("component_mode", "Select/Components/Multi-Component", False, 'Repeat "Sphere"'),
    ("create_quick_select_set", "Create/Sets/Quick Select Set...", False, 'Repeat "Quick Select Set..."'),
    ("create_set", "Create/Sets/Set", False, 'Repeat "Set"'),
    ("cut_sew_tool_set", "UV/3D Cut and Sew UV Tool", False, 'Repeat "3D Cut and Sew UV Tool"'),
    ("delete", "Edit/Delete", False, 'Repeat "Delete"'),
    ("delete_history", "Edit/Delete by Type/History", False, 'Repeat "History"'),
    ("dock_show", "Windows/General Editors/Attribute Editor", False, 'Repeat "Attribute Editor"'),
    ("freeze_transform", "Modify/Freeze Transformations", False, 'Repeat "Freeze Transformations"'),
    ("hs_node", "Hypershade/Create/2D Textures/Checker", False, 'Repeat "Create Node"'),
    ("material_attributes", "Windows/Rendering Editors/Shading Group Attributes", False,
     'Repeat "Shading Group Attributes"'),
    ("playback_range_anim", "Visualize/Time Slider Bookmarks/Unframe", False, 'Repeat "Unframe"'),
    ("sdk_window", "Key/Set Driven Key/Set...", False, 'Repeat "Set..."'),
    ("shape_create", "Shape Editor/Create/Blend Shape Deformer", False, 'Repeat "Create Blend Shape"'),
    ("shape_pick", "Shape Editor/Edit/Deselect All", False, 'Repeat "Sphere"'),
    ("time_keys", "Edit/Keys/Delete Keys", False, 'Repeat "Delete Keys"'),
    ("time_set_range", "Playback/Set Range to/Start/End", False, 'Repeat "Start/End"'),
    ("trax_delete_source", "Edit/Delete All by Type/Clips", False, 'Repeat "Clips"'),
    ("uv_align_to", "UV Editor/Modify/Align", True, 'Repeat "Align UVs"'),
    ("uv_component", "Select/Components/UV", False, 'Repeat "Sphere"'),
    ("uv_cut", "UV/Cut UV Edges", True, 'Repeat "Cut UV Edges"'),
    ("uv_distribute", "UV Editor/Modify/Distribute Shells", True, 'Repeat "Distribute Shells"'),
    ("uv_flip", "UV Editor/Modify/Flip", True, 'Repeat "Flip"'),
    ("uv_layout_along", "UV Editor/Modify/Layout Along", True, 'Repeat "Layout Along"'),
    ("uv_measure_pixel_distance", "UV Editor/Image/Measure Pixel Distance", True, 'Repeat "Pixel Distance"'),
    ("uv_normalize", "UV Editor/Modify/Normalize", True, 'Repeat "Normalize"'),
    ("uv_pin_selection", "UV Editor/Edit/Pin Selection", True, 'Repeat "Pin Selection"'),
    ("uv_sew", "UV/Sew UV Edges", True, 'Repeat "Sew UV Edges"'),
    ("uv_stitch_together", "UV Editor/Cut/Sew/Stitch Together", True, 'Repeat "Stitch Together"'),
    ("uv_straighten_uvs", "UV Editor/Modify/Straighten UVs", True, 'Repeat "Straighten UVs"'),
    ("uv_unpin_all", "UV Editor/Edit/Unpin All", True, 'Repeat "Unpin All"'),
)

# The listed operators with no row above, and why their row is not run here (they take the mark all the same).
NOT_RUN = {
    "opens a window": ("bookmark_manager", "open_editor", "script_editor", "shelf_editor_open"),
    "works on files, the session or a render": ("create_reference", "new_maya_scene", "reference_cmd",
                                                "reference_offline", "render", "script_run", "switch_mode"),
    "asks for values first": ("add_attribute", "edit_attribute"),
    "needs a picked Channel Box row (its own test below)": ("delete_attribute",),
    "needs a bookmark, a key, a clip, a shape or a character set that the scene here has not":
        ("bookmark_delete", "bookmark_edit", "bookmark_frame", "bookmark_go", "character_edit",
         "pose_interpolator_create", "script_tab", "shape_add_target", "shape_key", "trax_clip_edit",
         "trax_create_clip", "uv_snap_together"),
}


def _scene(component):
    """The start scene with its cube picked (in component mode: every face), after the menu's Sphere."""
    bpy.ops.wm.read_factory_settings(use_empty=False)
    kit.enable()
    repeat_maya.HISTORY.clear()
    assert bpy.ops.allset.menu_item(item=SPHERE, hotkey=True) == {'FINISHED'}
    cube = bpy.data.objects["Cube"]
    for ob in bpy.context.selected_objects:
        ob.select_set(False)
    cube.select_set(True)
    bpy.context.view_layer.objects.active = cube
    if component:
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
    assert repeat_maya.label(bpy.context) == 'Repeat "Sphere"'


def _values(name, path):
    """The operator values that menu item ``path`` sets: what the row sets too."""
    return dict(next(props for item, props in after_steps._table()["allset." + name] if item == path))


def _run(name, path, row):
    """The operator as an entry of its own: ``row`` = from a row or a button (the mark set), else from its key."""
    op = getattr(bpy.ops.allset, name)
    values = _values(name, path)
    if row:
        values["as_row"] = True
    with after_steps.as_key():
        return op('INVOKE_DEFAULT', True, **values)


def test_every_listed_operator_has_a_row_or_a_reason():
    rows = [row[0] for row in ROWS]
    rest = [name for names in NOT_RUN.values() for name in names]
    assert len(rows) == len(set(rows)) == 34 and len(rest) == len(set(rest)) == 26
    assert sorted(rows + rest) == sorted(ROW_OPERATORS)


def test_g_after_a_row_names_the_row():
    wrong = []
    for name, path, component, want in ROWS:
        _scene(component)
        res = _run(name, path, row=True)
        got = repeat_maya.label(bpy.context)
        if res != {'FINISHED'} or got != want:
            wrong.append((name, sorted(res), got, want))
    assert not wrong, wrong


def test_g_after_the_same_operator_from_a_key_stays():
    """The same operators run without the row's mark are a hotkey's run: G stays on the Sphere."""
    wrong = []
    for name, path, component, _want in ROWS:
        _scene(component)
        res = _run(name, path, row=False)
        got = repeat_maya.label(bpy.context)
        if res != {'FINISHED'} or got != 'Repeat "Sphere"':
            wrong.append((name, sorted(res), got))
    assert not wrong, wrong


def test_g_after_a_button_that_leaves_it_stays():
    """The Time Slider's step and range buttons, the Tool Settings' pivot Reset button, the Status Line's Make Live,
    Render Settings and panel toggle buttons, a Graph Editor tangent button and the Script Editor's Clear History
    icon run their operators as they are drawn (no row mark): G stays on the Sphere, like Maya."""
    wrong = []
    ran = {"frame_step": "Time Slider, step forward one frame", "range_jump": "Time Slider, go to the range start",
           "reset_pivot": "Tool Settings, pivot Reset", "make_live": "Status Line, Make Live",
           "render_settings": "Status Line, Render Settings",
           "editor_toggle": "Status Line, the four panel toggles at the right end",
           "set_tangent": "Graph Editor, Auto tangents", "script_clear": "Script Editor, Clear History"}
    assert all(LEFT[button][1] == name for name, button in ran.items())
    for name, path in (("frame_step", "Playback/Next Frame"), ("range_jump", "Playback/Play Range Start"),
                       ("reset_pivot", "Modify/Zero Pivot"), ("make_live", "Modify/Make Live"),
                       ("render_settings", "Windows/Rendering Editors/Render Settings"),
                       ("editor_toggle", "Windows/General Editors/Tool Settings"),
                       ("set_tangent", "Graph Editor/Tangents/Auto/Auto Span"),
                       ("script_clear", "Script Editor/Edit/Clear History")):
        _scene(False)
        res = _run(name, path, row=False)
        got = repeat_maya.label(bpy.context)
        if res != {'FINISHED'} or got != 'Repeat "Sphere"':
            wrong.append((name, sorted(res), got))
    assert not wrong, wrong


def _spheres():
    return sum(ob.name.startswith("pSphere") for ob in bpy.context.scene.objects)


class _Drawn(Exception):
    pass


def _file_button(name):
    """The values the Status Line's File group gives its button of operator ``name`` when it is drawn."""
    status_line = import_module(kit.MODULE + ".ui.status_line")
    layout, drawn = mock.MagicMock(), {}

    def op(_layout, idname, **_kwargs):
        rna = getattr(bpy.ops.allset, idname.split(".")[1]).get_rna_type() if idname.startswith("allset.") else None
        drawn[idname] = types.SimpleNamespace(bl_rna=rna)
        return drawn[idname]

    def group_end(_layout, group):
        raise _Drawn(group)

    with (mock.patch.object(status_line.draw_safe, "op", op), mock.patch.object(status_line, "_group_end", group_end),
          mock.patch.object(status_line, "_group", lambda _layout, group: group == "FILE"),
          mock.patch.object(status_line.status_icons, "icon", lambda _name: 0)):
        try:
            status_line.draw_status_line(layout, bpy.context)
        except _Drawn:
            pass
    return {key: value for key, value in vars(drawn["allset." + name]).items() if key != "bl_rna"}


def test_g_after_the_save_button_does_not_save_again():
    """Like Maya: Sphere from the menu, the Status Line's Save button on a scene that has a file, then G: a second
    sphere, and the file is not written again."""
    _scene(False)
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "saved.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    os.utime(path, (1, 1))
    bpy.data.objects["Cube"].location.x = 3.0
    with after_steps.as_key():
        res = bpy.ops.allset.save_scene('INVOKE_DEFAULT', True, **_file_button("save_scene"))
    assert res == {'FINISHED'} and os.path.getmtime(path) > 1, res
    assert repeat_maya.label(bpy.context) == 'Repeat "Sphere"', repeat_maya.label(bpy.context)
    os.utime(path, (1, 1))
    assert _spheres() == 1 and bpy.ops.allset.repeat_last() == {'FINISHED'}
    assert _spheres() == 2 and os.path.getmtime(path) == 1, (_spheres(), os.path.getmtime(path))


def _new_scene(entry):
    """File > New Scene from the Status Line's button, its key, the menu item or a script. The timer that makes the
    new scene does not run in the background: its tick is run here."""
    first_start = import_module(kit.MODULE + ".first_start")
    if entry == "script":
        import_module(kit.MODULE + ".command_line.cmds_shim").file(new=True, f=True)
        return
    if entry == "menu":
        bpy.ops.allset.menu_item('INVOKE_DEFAULT', True, item="File/New Scene", clicked=True)
    else:                                   # the button (with the values it is drawn with) and the key: the same operator
        drawn = _file_button("new_maya_scene") if entry == "button" else {}
        with after_steps.as_key():
            bpy.ops.allset.new_maya_scene('INVOKE_DEFAULT', True, **drawn)
    bpy.app.timers.unregister(first_start._open_layout)
    first_start._open_layout()


def _open_file(entry):
    """Another file (no sphere, its cube saved as selected) opened by ``entry``. The file window that the key and the
    menu item open is not there in the background: ``open_scene_file`` with the file's path is what it runs in the end."""
    project = import_module(kit.MODULE + ".operators.project")
    cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
    path = os.path.join(tempfile.mkdtemp(), "other.blend")
    for ob in list(bpy.data.objects):
        if ob.name.startswith("pSphere"):
            bpy.data.objects.remove(ob)
    bpy.ops.wm.save_as_mainfile(filepath=path, copy=entry == "recover")
    if entry == "script":
        cmds.file(path, open=True, f=True)
    elif entry == "Revert":
        bpy.ops.wm.revert_mainfile()
    elif entry == "recover":
        bpy.ops.wm.recover_auto_save(filepath=path)
    else:
        if entry == "menu":                 # the item is recorded when its file window opens
            repeat_maya.record("Open Scene...", ("item", OPEN), OPEN)
        project.open_scene_file(path)
    return path


OPEN = "File/Open Scene..."
# What G names after a file read, Sphere being the menu command before it.
AFTER_READ_BY_THE_RULE = {
    ("New Scene", "button"): 'Repeat "Sphere"',
    ("Open", "button"): 'Repeat "Sphere"',
    ("Open", "script"): 'Repeat "Sphere"',
}
AFTER_READ_KIT_RULE = {
    # the key and the script leave the command before, like the button
    ("New Scene", "key"): 'Repeat "Sphere"',
    ("New Scene", "script"): 'Repeat "Sphere"',
    ("Open", "key"): 'Repeat "Sphere"',
    ("Open", "Revert"): 'Repeat "Sphere"',
    ("Open", "recover"): 'Repeat "Sphere"',
    # the menu item is a File menu command itself: nothing to repeat
    ("New Scene", "menu"): "Repeat",
}
# A known limit, held as the kit has it: nothing is left to repeat.
AFTER_READ_OPEN = {("Open", "menu"): "Repeat"}


def test_g_after_a_file_read_runs_the_command_in_the_new_scene():
    want = {**AFTER_READ_BY_THE_RULE, **AFTER_READ_KIT_RULE, **AFTER_READ_OPEN}
    assert len(want) == len(AFTER_READ_BY_THE_RULE) + len(AFTER_READ_KIT_RULE) + len(AFTER_READ_OPEN) == 10
    got = {}
    for read, entry in want:
        _scene(False)
        (_new_scene if read == "New Scene" else _open_file)(entry)
        assert _spheres() == 0 and ("persp" in bpy.context.scene.objects) == (read == "New Scene"), (read, entry)
        got[read, entry] = repeat_maya.label(bpy.context)
        with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):     # none in the background
            res = bpy.ops.allset.repeat_last()                                            # after a file read
        made = 0 if entry == "menu" else 1
        assert (res, _spheres()) == ({'FINISHED'} if made else {'CANCELLED'}, made), (read, entry, got, _spheres())
    assert got == want, {k: v for k, v in got.items() if v != want[k]}
    # G on an operator of Blender's own list, which does not outlive the new scene: nothing to repeat, not the Sphere
    _scene(False)
    bpy.ops.object.shade_flat('EXEC_DEFAULT', True)
    assert repeat_maya.label(bpy.context) == 'Repeat "Shade Flat"', repeat_maya.label(bpy.context)
    _new_scene("button")
    assert repeat_maya.label(bpy.context) == "Repeat", repeat_maya.label(bpy.context)


def test_g_after_an_opened_file_deletes_and_writes_nothing():
    """Edit > Delete, Edit > Cut, Duplicate, Freeze Transformations, Save Scene and Increment and Save from the menu, then
    another file: G has nothing to repeat, the cube saved as selected stays as it is, the file is not written, and Recent
    Commands lists none of them."""
    for item in ("Edit/Delete", "Edit/Cut", "Edit/Duplicate", "Modify/Freeze Transformations", "File/Save Scene",
                 "File/Increment and Save"):
        _scene(False)
        first = os.path.join(tempfile.mkdtemp(), "first.blend")
        other = os.path.join(os.path.dirname(first), "other.blend")
        bpy.ops.wm.save_as_mainfile(filepath=other, copy=True)
        bpy.ops.wm.save_as_mainfile(filepath=first)
        with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
            assert bpy.ops.allset.menu_item(item=item, clicked=True) == {'FINISHED'}, item
        assert repeat_maya.label(bpy.context) != 'Repeat "Sphere"', (item, repeat_maya.label(bpy.context))
        import_module(kit.MODULE + ".operators.project").open_scene_file(other)
        os.utime(other, (1, 1))
        files = sorted(os.listdir(os.path.dirname(first)))
        assert bpy.data.objects["Cube"].select_get(), item
        with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
            res = bpy.ops.allset.repeat_last()
            rows = [label for _kind, _key, label in repeat_maya.recent(bpy.context)]
        assert res == {'CANCELLED'} and "Cube" in bpy.data.objects, (item, res)
        assert os.path.getmtime(other) == 1 and sorted(os.listdir(os.path.dirname(first))) == files, item
        assert repeat_maya.label(bpy.context) == "Repeat" and rows == [], (item, rows)


def test_recent_commands_after_an_opened_file():
    """Delete, then Sphere, then another file: G makes a sphere, and Delete is not in Recent Commands any more."""
    _scene(False)
    assert bpy.ops.allset.menu_item(item="Edit/Delete", clicked=True) == {'FINISHED'}
    assert bpy.ops.allset.menu_item(item=SPHERE, clicked=True) == {'FINISHED'}
    _open_file("button")
    with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
        rows = [label for _kind, _key, label in repeat_maya.recent(bpy.context)]
    assert rows == ["Sphere", "Sphere"] and repeat_maya.label(bpy.context) == 'Repeat "Sphere"', rows


def test_every_button_that_leaves_g_is_listed():
    """``LEFT`` holds every button drawn to leave G (the Time Slider's by its icon, a tangent button by its kind, a
    Clear icon by what it clears, the Status Line's by its operator), and each one is in ``LEFT_BY_THE_RULE``."""
    assert sorted(LEFT_BY_THE_RULE) == sorted(LEFT) and len(LEFT) == 32
    sources = dict(_sources())
    drawn = set(re.findall(r'leave_repeat\(row\.operator\("allset\.(\w+)", text="", icon=\'(\w+)\'\)\)',
                           sources["ui/time_slider_header.py"]))
    assert drawn == {(op, mark) for rel, op, mark in LEFT.values() if rel == "ui/time_slider_header.py"}, drawn
    assert sources["ui/time_slider_header.py"].count("leave_repeat(") == 9
    graph_editor = import_module(kit.MODULE + ".ui.graph_editor")
    kinds = {kind for kind, _icon in graph_editor.TANGENT_BUTTONS + graph_editor.HANDLE_BUTTONS}
    assert kinds == {mark for _rel, op, mark in LEFT.values() if op == "set_tangent"}, kinds
    icon_data = import_module(kit.MODULE + ".ui.editor_icon_data")
    row_kinds = {it[2][1]["kind"] for it in icon_data.GRAPH_ICONS
                 if isinstance(it, tuple) and isinstance(it[2], tuple) and it[2][0] == "allset.set_tangent"}
    assert row_kinds == kinds, row_kinds ^ kinds
    script_editor = import_module(kit.MODULE + ".ui.script_editor")
    cleared = {it[2]["what"] for it in script_editor.ICONS if it != "|" and it[1] == "allset.script_clear"}
    assert cleared == {mark for _rel, op, mark in LEFT.values() if op == "script_clear"}, cleared
    for rel, names in LEFT_BY_HELPER.items():
        assert set(names) == {op for r, op, _mark in LEFT.values() if r == rel}, rel
    assert {op for _rel, op, _mark in LEFT.values()} == set(LEFT_BUTTONS) | {
        name for names in LEFT_BY_HELPER.values() for name in names}


def test_every_row_operator_is_named_once():
    """Each operator of ``ROW_OPERATORS`` is in ``ROWS_BY_THE_RULE`` or, under its reason, in
    ``ROWS_KIT_RULE``."""
    ruled = [name for names in ROWS_KIT_RULE.values() for name in names]
    assert len(ROWS_BY_THE_RULE) == 10 and len(ruled) == len(set(ruled)) == 50
    assert sorted(list(ROWS_BY_THE_RULE) + ruled) == sorted(ROW_OPERATORS)


def test_g_after_a_graph_editor_icon_row_tangent_button_stays():
    """The Graph Editor's icon row: a tangent button leaves G on the Sphere; the Tangents menu item of the same
    command is what G repeats next, like Maya."""
    _scene(False)
    with after_steps.as_key():
        res = bpy.ops.allset.editor_icon('INVOKE_DEFAULT', True, key="Graph Editor|tan_flat")
    assert res == {'FINISHED'} and repeat_maya.label(bpy.context) == 'Repeat "Sphere"', (
        res, repeat_maya.label(bpy.context))
    _scene(False)
    res = bpy.ops.allset.menu_item('INVOKE_DEFAULT', True, item="Graph Editor/Tangents/Flat", clicked=True)
    assert res == {'FINISHED'} and repeat_maya.label(bpy.context) == 'Repeat "Flat"', (
        res, repeat_maya.label(bpy.context))


def test_g_deletes_the_picked_attribute_after_the_delete_attributes_row():
    """Channel Box Edit > Delete Attributes with the row of foo picked deletes foo; with the row of bar picked then,
    G deletes bar (the row picked when G is pressed), and makes no second sphere."""
    _scene(False)
    cube = bpy.data.objects["Cube"]
    cube["foo"], cube["bar"] = 1.0, 2.0
    channel_box = import_module(kit.MODULE + ".ui.channel_box")
    channel_box.set_selected_channels(["cp:foo"], bpy.context)
    with after_steps.as_key():
        res = bpy.ops.allset.delete_attribute('INVOKE_DEFAULT', True, as_row=True)
    assert res == {'FINISHED'} and sorted(cube.keys()) == ["bar"], (res, sorted(cube.keys()))
    assert repeat_maya.label(bpy.context) == 'Repeat "Delete Attribute..."', repeat_maya.label(bpy.context)
    channel_box.set_selected_channels(["cp:bar"], bpy.context)
    assert bpy.ops.allset.repeat_last() == {'FINISHED'}
    spheres = sum(ob.name.startswith("pSphere") for ob in bpy.context.scene.objects)
    assert sorted(cube.keys()) == [] and spheres == 1, (sorted(cube.keys()), spheres)


def test_g_after_an_outliner_sets_row_repeats_the_row():
    """Outliner Sets > Create Set makes set1, G makes set2; Add Selection to Set > set1 puts the picked sphere in
    set1, and with the sphere taken out again G puts it back."""
    _scene(False)
    with after_steps.as_key():
        res = bpy.ops.allset.create_set('INVOKE_DEFAULT', True, as_row=True)
    assert res == {'FINISHED'} and repeat_maya.label(bpy.context) == 'Repeat "Set"', repeat_maya.label(bpy.context)
    assert bpy.ops.allset.repeat_last() == {'FINISHED'}
    assert sorted(c.name for c in bpy.data.collections if c.name.startswith("set")) == ["set1", "set2"]
    sphere = next(ob for ob in bpy.context.scene.objects if ob.name.startswith("pSphere"))
    for ob in bpy.context.selected_objects:
        ob.select_set(False)
    sphere.select_set(True)
    bpy.context.view_layer.objects.active = sphere
    members = bpy.data.collections["set1"].objects
    with after_steps.as_key():
        res = bpy.ops.allset.set_edit('INVOKE_DEFAULT', True, name="set1", action='ADD')
    assert res == {'FINISHED'} and sphere.name in members, (res, [ob.name for ob in members])
    members.unlink(sphere)
    assert sphere.name not in members
    assert bpy.ops.allset.repeat_last() == {'FINISHED'}
    assert sphere.name in members and repeat_maya.label(bpy.context) == 'Repeat "Edit Set"', (
        [ob.name for ob in members], repeat_maya.label(bpy.context))


def _freeze_row(**axes):
    """A row of the Channel Box's Channels > Freeze menu, as the menu draws it."""
    with after_steps.as_key():
        return bpy.ops.allset.freeze_transform('INVOKE_DEFAULT', True, as_row=True, **axes)


def test_g_freezes_again_after_the_channel_box_freeze_rows():
    """Channel Box Channels > Freeze > Translate and All on a cube at Translate X 3: X is 0; with X back at 3, G
    freezes it again (one sphere in the scene: G did not make a second one)."""
    wrong = []
    for row, axes in (("Translate", {"translate": True, "rotate": False, "scale": False}),
                      ("All", {"translate": True, "rotate": True, "scale": True})):
        _scene(False)
        cube = bpy.data.objects["Cube"]
        cube.location.x = 3.0
        res = _freeze_row(**axes)
        first = round(cube.location.x, 4)
        cube.location.x = 3.0
        again = bpy.ops.allset.repeat_last()
        spheres = sum(ob.name.startswith("pSphere") for ob in bpy.context.scene.objects)
        got = (sorted(res), first, sorted(again), round(cube.location.x, 4), spheres)
        print(row, got, repeat_maya.label(bpy.context), flush=True)
        if got != (['FINISHED'], 0.0, ['FINISHED'], 0.0, 1):
            wrong.append((row, got))
    assert not wrong, wrong
