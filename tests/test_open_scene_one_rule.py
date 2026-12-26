"""Opening a scene, one rule for every entry, like Maya: File > Open Scene (Ctrl+O and the Status Line icon run the
same operator) and the script command file -open both go through ``project.open_scene_file``, so the file's window
layout comes with its scene and playback range; file -open with executeScriptNodes False keeps the windows.

The Maya layout's Status Line row and Shelf row are the same two areas after every way to open a file without its
window layout (Open Scene with Load UI off, the Preferences setting, the script command, Blender's own Open / Open
Recent, a new scene from a script), for a file made in plain Blender and one saved from the Maya layout."""
from importlib import import_module
import os
import tempfile

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
project = import_module(kit.MODULE + ".operators.project")
first_start = import_module(kit.MODULE + ".first_start")
shelf_strip = import_module(kit.MODULE + ".ui.shelf_strip")
switch = import_module(kit.MODULE + ".switch")
switch_layout = import_module(kit.MODULE + ".switch_layout")


def _layout():
    return [a.type for a in bpy.context.window_manager.windows[0].screen.areas]


def _saved_scene():
    """A scene whose layout differs from the startup one (its first area is a Text Editor), playback 5 - 50."""
    bpy.ops.wm.read_homefile(app_template="", load_ui=True)
    start = _layout()
    bpy.context.window_manager.windows[0].screen.areas[0].type = 'TEXT_EDITOR'
    saved = _layout()
    assert saved != start, saved
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 5, 50
    path = os.path.join(tempfile.mkdtemp(), "open_scene_one_rule.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.read_homefile(app_template="", load_ui=True)
    assert _layout() == start and bpy.context.scene.frame_end != 50
    return path, start, saved


def _playback():
    scene = bpy.context.scene
    return scene.frame_start, scene.frame_end


def test_menu_and_script_share_the_owner():
    calls = []
    real = project.open_scene_file
    project.open_scene_file = lambda *a, **k: calls.append((a, k)) or {'CANCELLED'}
    try:
        bpy.ops.allset.open_scene('INVOKE_DEFAULT')        # File > Open Scene, Ctrl+O, the Status Line icon
        km = [k for k in kit.maya_kc().keymaps["Window"].keymap_items if k.type == 'O' and k.ctrl
              and not (k.shift or k.alt)]
        assert km and km[0].idname == "allset.open_scene", [k.idname for k in km]
    finally:
        project.open_scene_file = real
    assert len(calls) == 1 and calls[0][0] == () and "load_ui" not in calls[0][1], calls
    path, _start, _saved = _saved_scene()
    calls.clear()
    project.open_scene_file = lambda *a, **k: calls.append((a, k)) or real(*a, **k)
    try:
        cmds.file(path, o=True, f=True)
    finally:
        project.open_scene_file = real
    assert len(calls) == 1 and calls[0][0] == (path.replace("\\", "/"),), calls


def test_open_brings_the_file_layout_and_playback():
    path, _start, saved = _saved_scene()
    cmds.file(path, o=True, f=True)
    assert _layout() == saved, ("script file -open", _layout())
    assert _playback() == (5, 50), _playback()
    _saved_scene()
    project.open_scene_file(path)                            # what File > Open Scene runs for the picked file
    assert _layout() == saved, ("menu", _layout())
    assert _playback() == (5, 50), _playback()


def test_without_script_nodes_the_windows_stay():
    path, start, _saved = _saved_scene()
    cmds.file(path, o=True, f=True, executeScriptNodes=False)
    assert _layout() == start, _layout()


def test_load_ui_preference_decides_for_every_entry():
    prefs = bpy.context.preferences.filepaths
    path, start, _saved = _saved_scene()
    prefs.use_load_ui = False
    try:
        cmds.file(path, o=True, f=True)
        assert _layout() == start, ("script", _layout())
        _saved_scene()
        project.open_scene_file(path)
        assert _layout() == start, ("menu", _layout())
    finally:
        prefs.use_load_ui = True


# --- the Status Line row and the Shelf row after an open -----------------------------------------------------

def _window():
    return bpy.context.window_manager.windows[0]


def _rows():
    """(index of the Status Line row's area, index of the Shelf row's area) on the window's screen, by the kit's own
    test of which area is which row; None for a row that isn't there."""
    screen = _window().screen
    areas = [a.as_pointer() for a in screen.areas]
    strip, shelf = shelf_strip.strip_area(screen), shelf_strip.shelf_row_area(screen)
    return (areas.index(strip.as_pointer()) if strip is not None else None,
            areas.index(shelf.as_pointer()) if shelf is not None else None)


def _marked():
    """Every Status Line / Shelf row of the file: sorted (screen name, area index, mark name)."""
    out = []
    for screen in bpy.data.screens:
        for i, area in enumerate(screen.areas):
            for space in area.spaces:
                mask = getattr(space, "mask", None) if space.type == 'IMAGE_EDITOR' else None
                if mask is not None:
                    out.append((screen.name, i, mask.name))
    return sorted(out)


def _no_notes():
    left = [s.name for s in bpy.data.screens if switch_layout.ROWS_KEY in s]
    assert not left, f"screens still carry the load note: {left}"


def _add_empty(name):
    bpy.data.scenes[0].collection.objects.link(bpy.data.objects.new(name, None))


def _files():
    """A file saved in plain Blender (object plainCone) and one saved from the Maya layout (object kitTorus)."""
    folder = tempfile.mkdtemp()
    plain, kit_file = os.path.join(folder, "plain_blender.blend"), os.path.join(folder, "maya_layout.blend")
    bpy.ops.wm.read_homefile(app_template="", load_ui=True)
    _add_empty("plainCone")
    assert not [m.name for m in bpy.data.masks]
    bpy.ops.wm.save_as_mainfile(filepath=plain)
    _maya_scene()
    _add_empty("kitTorus")
    bpy.ops.wm.save_as_mainfile(filepath=kit_file)
    return plain, kit_file


def _maya_scene():
    """A new scene in the Maya layout: the Status Line row is area 2 and the Shelf row area 1 of its screen."""
    first_start.new_maya_scene()
    assert switch.is_maya_workspace(_window().workspace)
    assert _rows() == (2, 1), _rows()
    assert sorted(m.name for m in bpy.data.masks) == [".AllsetShelf", ".AllsetStrip"]


def _with_preference_off(open_):
    def run(path):
        prefs = bpy.context.preferences.filepaths       # the test run's own preferences
        prefs.use_load_ui = False
        try:
            open_(path)
        finally:
            prefs.use_load_ui = True
    return run


# every way to open a file that keeps the windows: (name, what it runs for the file)
SCENE_ONLY = (
    ("Open Scene, Load UI off", lambda path: project.open_scene_file(path, load_ui=False)),
    ("Open Scene, Load UI off in Preferences", _with_preference_off(lambda path: project.open_scene_file(path))),
    ("script file -open, Load UI off in Preferences",
     _with_preference_off(lambda path: cmds.file(path, o=True, f=True))),
    ("script file -open without script nodes",
     lambda path: cmds.file(path, o=True, f=True, executeScriptNodes=False)),
    ("Blender's Open / Open Recent, Load UI off", lambda path: bpy.ops.wm.open_mainfile(filepath=path, load_ui=False)),
)


def test_rows_stay_after_an_open_that_keeps_the_windows():
    plain, kit_file = _files()
    for name, open_ in SCENE_ONLY:
        for path, marker in ((plain, "plainCone"), (kit_file, "kitTorus")):
            _maya_scene()
            layout, marked = _layout(), _marked()
            assert len(marked) >= 2, marked
            open_(path)
            label = (name, os.path.basename(path))
            assert marker in bpy.data.objects, (label, [o.name for o in bpy.data.objects])
            assert _layout() == layout, (label, _layout())
            assert _rows() == (2, 1), (label, _rows())
            assert _marked() == marked, (label, _marked(), marked)
            assert sorted(m.name for m in bpy.data.masks) == [".AllsetShelf", ".AllsetStrip"], (
                label, [m.name for m in bpy.data.masks])
            assert switch.is_maya_workspace(_window().workspace), label
            _no_notes()


def test_rows_stay_after_a_second_open_and_a_script_new_scene():
    plain, kit_file = _files()
    _maya_scene()
    marked = _marked()
    project.open_scene_file(plain, load_ui=False)
    project.open_scene_file(kit_file, load_ui=False)
    project.open_scene_file(plain, load_ui=False)
    assert _rows() == (2, 1) and _marked() == marked, (_rows(), _marked())
    cmds.file(new=True, f=True)                       # a new scene from a script keeps the windows too
    assert "plainCone" not in bpy.data.objects
    assert _rows() == (2, 1) and _marked() == marked, (_rows(), _marked())
    _no_notes()


def test_open_with_the_file_layout_brings_the_files_own_rows():
    plain, kit_file = _files()
    _maya_scene()
    project.open_scene_file(kit_file, load_ui=True)     # saved from the Maya layout: its rows come with it
    assert "kitTorus" in bpy.data.objects
    assert _rows() == (2, 1), _rows()
    _no_notes()
    project.open_scene_file(plain, load_ui=True)        # saved in plain Blender: its screens get no row and no mark
    assert "plainCone" in bpy.data.objects
    plain_rows = [m for m in _marked() if m[2].startswith(".Allset")]
    ours = {s.name for ws in bpy.data.workspaces if switch.is_maya_workspace(ws) for s in ws.screens}
    assert all(screen in ours for screen, _i, _name in plain_rows), (plain_rows, ours)
    _no_notes()


def test_a_failed_open_leaves_the_rows_and_no_note():
    _maya_scene()
    marked = _marked()
    bad = os.path.join(tempfile.mkdtemp(), "not_a_scene.blend")
    with open(bad, "w", encoding="utf-8") as fh:
        fh.write("this is not a scene file")
    try:
        bpy.ops.wm.open_mainfile(filepath=bad, load_ui=False)
    except RuntimeError:
        pass
    assert _rows() == (2, 1) and _marked() == marked, (_rows(), _marked())
    _no_notes()


def test_marks_put_back_go_with_the_appended_layout_on_the_way_back_to_blender():
    plain, _kit_file = _files()
    bpy.ops.wm.open_mainfile(filepath=plain, load_ui=True)
    assert not [m.name for m in bpy.data.masks]
    ws = switch.enter_layout(_window())                   # the Maya layout appended to the user's file
    assert ws is not None and switch_layout.PREV_KEY in ws
    screen = ws.screens[0].name
    rows = [m for m in _marked() if m[0] == screen]
    assert [(i, name) for _s, i, name in rows] == [(1, ".AllsetShelf"), (2, ".AllsetStrip")], rows
    del ws[switch_layout.MASK_KEY]          # as when the file already had the marks: the switch added none
    project.open_scene_file(plain, load_ui=False)
    ws = next(w for w in bpy.data.workspaces if switch_layout.PREV_KEY in w)
    assert [m for m in _marked() if m[0] == screen] == rows, _marked()
    # the marks made for the kept rows are the appended workspace's: leaving the Maya layout removes them with it
    assert sorted(ws[switch_layout.MASK_KEY]) == [".AllsetShelf", ".AllsetStrip"], list(ws[switch_layout.MASK_KEY])
    _no_notes()


def test_every_load_goes_through_the_one_owner():
    calls = []
    real_note, real_restore = switch_layout.note_rows, switch_layout.restore_rows
    switch_layout.note_rows = lambda: calls.append("note") or real_note()
    switch_layout.restore_rows = lambda: calls.append("restore") or real_restore()
    plain, kit_file = _files()
    try:
        for name, open_ in SCENE_ONLY:
            calls.clear()
            open_(plain)
            assert calls == ["note", "restore"], (name, calls)
        calls.clear()
        cmds.file(new=True, f=True)
        assert calls == ["note", "restore"], ("script file -new", calls)
        calls.clear()
        bpy.ops.wm.open_mainfile(filepath=kit_file)
        assert calls == ["note", "restore"], ("Blender's Open", calls)
    finally:
        switch_layout.note_rows, switch_layout.restore_rows = real_note, real_restore
