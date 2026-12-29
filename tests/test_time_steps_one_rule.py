"""Time moves that follow each other are one undo entry from every entry: the key (Alt+. Alt+, . ,
Alt+Shift+V), the menu item (Playback > Next Frame, Play Range Start ...), the Time Slider's buttons, a marking menu /
shelf entry, a frame typed in the Time Slider's current time field and ``currentTime`` in a script or the Command
Line, mixed as well. One Undo goes back to the time before
the run, an edit in between ends the run, and the entry has the name of the run's first command. A bookmark step
joins a run but does not start one. While playback runs (``PLAYBACK_ROWS``), a key's run goes back to the time at the
press and a run that a click or a drag in the Time Slider starts goes back to the time the playback started from, like
Maya.

The lines of this rule: ``STEPS_BY_THE_RULE`` and ``OTHER_BY_THE_RULE`` for the runs outside a playback,
``PLAYBACK_ROWS`` for the ones inside. The other lines follow the kit's own rule and have their names in
``STEPS_KIT_RULE``, ``OTHER_KIT_RULE`` and ``KIT_RULE``; the lists may only get shorter. The known limits are in
``OPEN``, held as the kit has them.

Scene: a cube with Translate keys at 1, 9 and 20, the time at 5, playback range 1 - 30, bookmarks at 12 and 15, and an
empty moved to X 1 as the step before every run. The hard scenes of the other one-rule tests (hidden nodes, parents,
constraints, joints, units, layers) do not change what a time step's undo entry is; the rows here are the runs."""

from importlib import import_module

import bpy

import kit

undo_text = import_module(kit.MODULE + ".command_line.undo_text")
undo_steps = import_module(kit.MODULE + ".undo_steps")
command_line = import_module(kit.MODULE + ".command_line")
cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
after_steps = import_module(kit.MODULE + ".after_steps")
modal = import_module(kit.MODULE + ".marking.modal")
time_slider = import_module(kit.MODULE + ".ui.time_slider")
repeat_maya = import_module(kit.MODULE + ".operators.repeat_maya")
compat = import_module(kit.MODULE + ".compat")
time_undo = import_module(kit.MODULE + ".operators.time_undo")
SCRUB = import_module(kit.MODULE + ".ui.time_slider_mouse").ALLSET_OT_time_scrub

# command -> (menu item, operator, properties): the key and the Time Slider button run the operator, invoked
COMMANDS = {
    "NF": ("Playback/Next Frame", "allset.frame_step", {"next": True}),
    "PF": ("Playback/Prev Frame", "allset.frame_step", {"next": False}),
    "NK": ("Playback/Next Key", "allset.key_jump", {"next": True}),
    "PK": ("Playback/Prev Key", "allset.key_jump", {"next": False}),
    "NB": ("Visualize/Time Slider Bookmarks/Next Bookmark", "allset.bookmark_go", {}),
    "PB": ("Visualize/Time Slider Bookmarks/Previous Bookmark", "allset.bookmark_go", {"previous": True}),
    "RS": ("Playback/Play Range Start", "allset.range_jump", {"end": False}),
    "RE": ("Playback/Play Range End", "allset.range_jump", {"end": True}),
}
SET_KEY = "Key/Set Key on Translate"


def _operator(idname, props):
    mod, name = idname.split(".")
    with after_steps.as_key():        # the keymap's and a button's way: invoked, its own undo step
        return getattr(getattr(bpy.ops, mod), name)('INVOKE_DEFAULT', True, **props)


def by_key(command):
    _path, idname, props = COMMANDS[command]
    return _operator(idname, props)


def by_button(command):
    """The Time Slider's transport buttons draw these operators with these values (the bookmark strip's menu draws
    Next / Previous Bookmark)."""
    _path, idname, props = COMMANDS[command]
    return _operator(idname, props)


def by_menu(command):
    return bpy.ops.allset.menu_item('EXEC_DEFAULT', True, item=COMMANDS[command][0])      # a click on the menu row


def by_marking(command):
    _path, idname, props = COMMANDS[command]
    return modal.run_action(bpy.context, (idname, props))       # a marking menu, hotbox or shelf entry of the command


ENTRIES = {"key": by_key, "menu": by_menu, "button": by_button, "marking": by_marking}
ENTRY_LINES = ("key", "menu", "button", "marking", "mixed")


def by_script(time):
    cmds.currentTime(time)                       # a script's call
    return {'FINISHED'}


def by_command_line(time):
    bpy.context.window_manager.allset_cmd = "cmds.currentTime(%d)" % time      # typed in the Command Line
    return {'FINISHED'}


TYPED = {"script": by_script, "line": by_command_line}


def by_field(time):
    """A frame typed in the Time Slider's current time field (the field's property; real typing is in the GUI
    test)."""
    bpy.context.window_manager.allset_current_time = time
    assert bpy.context.window_manager.allset_current_time == bpy.context.scene.frame_current == time
    return {'FINISHED'}


ESC_ITEM = ("allset.play", {"stop": True})          # what the Esc key runs (test_esc_...)


def playing():
    return bool(bpy.context.screen.is_animation_playing)


def by_mouse(frames):
    """What the Time Slider's mouse operator does on the release of a click at ``frames[0]`` or of a drag over
    ``frames`` (no window events in the background; the real mouse is in the GUI test)."""
    sc = bpy.context.scene
    start = sc.frame_float
    for frame in frames:
        sc.frame_current = frame
    with after_steps.as_key():
        time_undo.mouse_moved(SCRUB, sc, start)
    return {'FINISHED'}


def scene():
    if playing():
        bpy.ops.screen.animation_cancel(restore_frame=False)
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    sc = bpy.context.scene
    for m in list(sc.timeline_markers):
        sc.timeline_markers.remove(m)
    sc.frame_start, sc.frame_end = 1, 30
    sc.use_preview_range = False
    bpy.ops.object.empty_add()
    mark = bpy.context.object
    mark.name = "mark"
    bpy.ops.mesh.primitive_cube_add()
    cube = bpy.context.object
    cube.name = "pCube1"
    for frame in (1, 9, 20):
        cube.location.x = float(frame)
        cube.keyframe_insert("location", frame=frame)
    for name, frame in (("b1", 12), ("b2", 15)):
        sc.timeline_markers.new(name, frame=frame)
    for ob in sc.objects:
        ob.select_set(ob is cube)
    bpy.context.view_layer.objects.active = cube
    sc.frame_set(5)
    bpy.ops.ed.undo_push(message="scene")
    undo_text.reset()
    mark.location.x = 0.0
    undo_steps.push("base")
    mark.location.x = 1.0
    undo_steps.push("mark")


def undo(redo=False):
    """Ctrl+Z (Shift+Z), and what the Time Slider does about the time right after it (a timer in the GUI)."""
    (bpy.ops.ed.redo if redo else bpy.ops.ed.undo)()
    if bpy.app.timers.is_registered(time_slider.restore_frame):
        bpy.app.timers.unregister(time_slider.restore_frame)
    time_slider.restore_frame()


def cube_keys():
    return sorted({round(k.co.x) for fc in kit.fcurves(bpy.data.objects["pCube1"]) if fc.data_path == "location"
                   for k in fc.keyframe_points})


def run(presses):
    """``presses``: (entry, command), ("script" / "line", time), ("field", frame) or "edit" (Key > Set Key on
    Translate); for a
    playback "play" (Alt+V: Play, or Stop while it plays), "play backward", "Interactive Playback", "esc",
    ("plays", frame) (the running playback reaches the frame),
    ("click", frame) / ("drag", frame, frame) in the Time Slider and "undo" (Z while it plays). Returns (time after
    each press, the kit's names of the new undo entries, (time, undo text, cube keys) after each Undo until the empty
    is back)."""
    scene()
    sc = bpy.context.scene
    times = []
    for press in presses:
        if press == "edit":
            res = bpy.ops.allset.menu_item('EXEC_DEFAULT', True, item=SET_KEY)
        elif press == "play":
            res = _operator("allset.play", {})
        elif press == "play backward":
            res = _operator("allset.play", {"reverse": True})
        elif press == "Interactive Playback":    # the menu item that runs Blender's own play
            res = bpy.ops.allset.menu_item('EXEC_DEFAULT', True, item="Fields/Solvers/Interactive Playback")
        elif press == "esc":                     # Esc while it plays
            assert _operator(*ESC_ITEM) == {'PASS_THROUGH'}      # the editor's own Esc still gets the key
            assert not playing()
            res = {'FINISHED'}
        elif press == "undo":
            undo()
            sc = bpy.context.scene
            res = {'FINISHED'}
        elif press[0] == "plays":
            assert playing() and sc.frame_current != press[1], press
            sc.frame_set(press[1])
            res = {'FINISHED'}
        elif press[0] in ("click", "drag"):
            res = by_mouse(press[1:])
        elif press[0] in TYPED:
            res = TYPED[press[0]](press[1])
        elif press[0] == "field":
            res = by_field(press[1])
        else:
            res = ENTRIES[press[0]](press[1])
        assert 'FINISHED' in res, (press, res)
        times.append(round(sc.frame_float, 3))
    undo_text._scan()
    names = list(undo_text._stack[2:])
    undone = []
    for _i in range(12):
        undo()
        if bpy.data.objects["mark"].location.x < 0.5:
            break
        undone.append((round(bpy.context.scene.frame_float, 3), command_line._result["text"], cube_keys()))
    assert command_line._result["text"] == "Undo: mark", command_line._result["text"]
    return times, names, undone


# --- the lists of lines ------------------------------------------------------------------------------------------------
# A line is a run of commands from one entry: "key", "menu", "button", "marking" (a marking menu, hotbox or shelf
# entry), or "mixed" (more than one of the key, the menu item and the button within the run; the mixes that hold a
# marking entry go with "marking"). A run of one command has no mixed line, and neither have the runs that the
# tests below run entry by entry only (``NOT_MIXED``).
# STEPS_BY_THE_RULE: run -> the entries whose line follows the rule at the top (for the name of a button's run see
# ``OPEN``).
STEPS_BY_THE_RULE = {
    "NF NF NF": ("key", "menu", "button", "mixed"),
    "NF NK NF": ("key", "menu"),
    "NF NF NF PF": ("key",),
    "NK NK": ("key", "menu", "button"),
    "NF NF NF NF NF NF": ("key",),
    "NF": ("key",),
    "NF NF edit NF NF": ("key", "button"),
    "NF NF NF undo redo": ("key", "button"),
    "NB NB": ("key",),
    "NB NB NB": ("key",),
    "NB edit NB": ("key",),
    "NF NB": ("key", "mixed"),
    "NF NB NB": ("key",),
    "NF NB NF": ("key",),
    "NK NB": ("key",),
    "NB NF NF": ("key", "mixed"),
    "NB NK": ("key",),
    "RS": ("key",),
    "RE": ("menu", "button"),
    "NF NF RS": ("key",),
    "NF NF RS NF NF": ("key", "mixed"),
    "NF NF RE": ("mixed",),
    "RS NF NF": ("key", "mixed"),
    "RS RE": ("menu", "button"),
    "RE PF PF": ("mixed",),
    "NF NF RS undo redo": ("key",),
    "NF NF script NF NF": ("key",),
    "NF NF line NF NF": ("key",),
    "line NF": ("key",),
    "NF line": ("key",),
    "NF NF field NF NF": ("key",),
}
_ENTRY = "the kit gives this entry the values of the run's other entries"
_RUN = "one entry, named after the first command, one Undo back to the start: the rule of the other runs"
# run -> (the entries whose line follows the kit's own rule, the reason)
STEPS_KIT_RULE = {
    "NF NF NF": (("marking",), _ENTRY),
    "NF NK NF": (("button", "marking", "mixed"), _ENTRY),
    "NF NF NF PF": (("menu", "button", "marking", "mixed"), _ENTRY),
    "NK NK": (("marking", "mixed"), _ENTRY),
    "NF NF NF NF NF NF": (("menu", "button", "marking", "mixed"), _ENTRY),
    "NF": (("menu", "button", "marking"), _ENTRY),
    "PF": (("key", "menu", "button", "marking"), _RUN),
    "PK": (("key", "menu", "button", "marking"), _RUN),
    "PF NK NF": (("key", "menu", "button", "marking", "mixed"), _RUN),
    "PK NF": (("key", "menu", "button", "marking", "mixed"), _RUN),
    "NF NF edit NF NF": (("menu", "marking", "mixed"), _ENTRY),
    "NF NF NF undo redo": (("menu", "marking"), _ENTRY),
    "NF NF NF undo NF NF": (("key", "menu", "button", "marking"),
                            "steps after an Undo of a run are a new run from the time the Undo went back to"),
    "NF NF NF edit undo undo": (("key", "menu", "button", "marking"),
                                "the Undo of an edit leaves the time, and the run's Undo goes to where the run "
                                "started"),
    "NB NB": (("menu", "button", "marking", "mixed"), _ENTRY),
    "NB NB NB": (("menu", "button", "marking"), _ENTRY),
    "NB edit NB": (("menu", "button", "marking"), _ENTRY),
    "NF NB": (("menu", "button", "marking"), _ENTRY),
    "NF NB NB": (("menu", "button", "marking", "mixed"), _ENTRY),
    "NF NB NF": (("menu", "button", "marking", "mixed"), _ENTRY),
    "NK NB": (("menu", "button", "marking", "mixed"), _ENTRY),
    "NB NF NF": (("menu", "button", "marking"), _ENTRY),
    "NB NK": (("menu", "button", "marking", "mixed"), _ENTRY),
    "RS": (("menu", "button", "marking"), _ENTRY),
    "RE": (("key", "marking"), _ENTRY),
    "NF NF RS": (("menu", "button", "marking", "mixed"), _ENTRY),
    "NF NF RS NF NF": (("menu", "button", "marking"), _ENTRY),
    "NF NF RE": (("key", "menu", "button", "marking"), _ENTRY),
    "RS NF NF": (("menu", "button", "marking"), _ENTRY),
    "RS RE": (("key", "marking", "mixed"), _ENTRY),
    "RE PF PF": (("key", "menu", "button", "marking"), _ENTRY),
    "NF NF RS undo redo": (("menu", "button", "marking"), _ENTRY),
    "NF NF script NF NF": (("menu", "button", "marking"), _ENTRY),
    "NF NF line NF NF": (("menu", "button", "marking"), _ENTRY),
    "line NF": (("menu", "button", "marking"), _ENTRY),
    "NF line": (("menu", "button", "marking"), _ENTRY),
    "NF NF field NF NF": (("menu", "button", "marking"), _ENTRY),
}
# the runs with more than one command that are run entry by entry only
NOT_MIXED = ("NF NF NF undo redo", "NF NF NF undo NF NF", "NF NF NF edit undo undo", "NB NB NB", "NB edit NB",
             "NF NF RS undo redo", "NF NF script NF NF", "NF NF line NF NF", "line NF", "NF line",
             "NF NF field NF NF")

# The lines that are not a run from an entry, by the rule at the top:
OTHER_BY_THE_RULE = (
    "currentTime in a script, once",
    "currentTime in a script, twice",
    "currentTime in a script, an edit, currentTime again",
    "currentTime in the Command Line, once",
    "currentTime in the Command Line, twice",
    # the current time field (the name of its entry: ``OPEN``)
    "a frame typed in the current time field, once",
    "a frame typed in the current time field, twice",
    "the frame it shows typed in the current time field",
    "a frame typed in the current time field, Next Frame twice",
    "a frame typed in the current time field, a click in the Time Slider",
    "a click in the Time Slider, a frame typed in the current time field",
    "a frame typed in the current time field, Next Key",
    "a frame typed in the current time field, an edit, Next Frame",
    "G after the menu item Next Frame",
)
# ... and by the kit's own rule:
OTHER_KIT_RULE = {
    "currentTime in the Command Line, an edit, currentTime again":
        "three entries, as from a script",
    "two commands on one line of the Command Line":
        "a plain step whose Undo leaves the time, as released",
    "a script calls the menu item Next Frame three times":
        "an entry for each call, as released",
    "a script calls the step operator":
        "no undo entry, as released",
}


def _lines(run):
    return ENTRY_LINES if " " in run and run not in NOT_MIXED else ENTRY_LINES[:4]


_RAN = set()        # the runs and the other lines that the tests above the lists ran


def _split(run):
    known = set(STEPS_BY_THE_RULE.get(run, ()))
    ruled = set(STEPS_KIT_RULE.get(run, ((), ""))[0])
    assert known | ruled == set(_lines(run)) and not known & ruled, (run, sorted(known), sorted(ruled))


def _named(run):
    """Every line of ``run`` is in STEPS_BY_THE_RULE or in STEPS_KIT_RULE, and in one of them only."""
    _split(run)
    _RAN.add(run)


def _named_other(line):
    _RAN.add(line)
    assert (line in OTHER_BY_THE_RULE) != (line in OTHER_KIT_RULE), line


def _same_entry(commands):
    return [[(entry, c) for c in commands] for entry in ENTRIES]


def _mixed(commands):
    order = ("key", "menu", "button", "marking")
    return [[(order[(i + shift) % 4], c) for i, c in enumerate(commands)] for shift in range(4)]


def _check(commands, times, name):
    """Every entry alone and the entries mixed: the times, one entry named ``name``, one Undo back to 5."""
    _named(" ".join(commands))
    for presses in _same_entry(commands) + _mixed(commands):
        got = run(presses)
        assert got[0] == times, (presses, got)
        assert got[1] == [name], (presses, got)
        assert [(t, text) for t, text, _keys in got[2]] == [(5, "Undo: " + name)], (presses, got)


def test_next_frame_three_times_is_one_entry():
    _check(["NF", "NF", "NF"], [6, 7, 8], "Next Frame")


def test_next_frame_next_key_next_frame_is_one_entry():
    _check(["NF", "NK", "NF"], [6, 9, 10], "Next Frame")


def test_next_frame_three_times_then_prev_frame_is_one_entry():
    _check(["NF", "NF", "NF", "PF"], [6, 7, 8, 7], "Next Frame")


def test_next_key_twice_is_one_entry_named_next_key():
    _check(["NK", "NK"], [9, 20], "Next Key")


def test_next_frame_six_times_is_one_entry():
    _check(["NF"] * 6, [6, 7, 8, 9, 10, 11], "Next Frame")


def test_one_step_is_one_entry():
    _check(["NF"], [6], "Next Frame")
    _check(["PF"], [4], "Prev Frame")
    _check(["PK"], [1], "Prev Key")


def test_the_entry_has_the_name_of_the_first_command():
    _check(["PF", "NK", "NF"], [4, 9, 10], "Prev Frame")
    _check(["PK", "NF"], [1, 2], "Prev Key")


def test_an_edit_between_two_runs_ends_the_run():
    """Two steps, Set Key on Translate, two steps: Undo gives 7, then takes the key at 7 back, then gives 5."""
    _named("NF NF edit NF NF")
    for presses in _same_entry(["NF", "NF"]) + _mixed(["NF", "NF"]):
        presses = presses + ["edit"] + presses
        times, names, undone = run(presses)
        assert times == [6, 7, 7, 8, 9], (presses, times)
        assert names == ["Next Frame", "Set Key on Translate", "Next Frame"], (presses, names)
        assert undone == [(7, "Undo: Next Frame", [1, 7, 9, 20]),
                          (7, "Undo: Set Key on Translate", [1, 9, 20]),
                          (5, "Undo: Next Frame", [1, 9, 20])], (presses, undone)


def test_redo_brings_the_whole_run_back():
    _named("NF NF NF undo redo")
    for entry in ENTRIES:
        scene()
        for _i in range(3):
            ENTRIES[entry]("NF")
        undo()
        assert bpy.context.scene.frame_current == 5, entry
        undo(redo=True)
        assert bpy.context.scene.frame_current == 8, (entry, bpy.context.scene.frame_current)
        assert command_line._result["text"] == "Redo: Next Frame", (entry, command_line._result["text"])


def test_a_step_after_an_undo_starts_from_the_step_it_went_back_to():
    """Three steps, Undo (5), then two steps: one entry again, and Undo gives 5."""
    _named("NF NF NF undo NF NF")
    for entry in ENTRIES:
        scene()
        for _i in range(3):
            ENTRIES[entry]("NF")
        undo()
        for _i in range(2):
            ENTRIES[entry]("NF")
        undo_text._scan()
        assert bpy.context.scene.frame_current == 7 and undo_text._stack[2:] == ["Next Frame"], (entry, undo_text._stack)
        undo()
        assert bpy.context.scene.frame_current == 5, entry
        undo()
        assert bpy.data.objects["mark"].location.x == 0.0 and bpy.context.scene.frame_current == 5, entry


def test_an_undo_of_an_edit_leaves_the_time():
    """The time written to 14 by a script (no undo entry), three steps to 17, Set Key on Translate, the time written
    to 3: Undo takes the key back and the time stays 3; the next Undo takes the run back to 14, where it started."""
    _named("NF NF NF edit undo undo")
    for entry in ENTRIES:
        scene()
        bpy.context.scene.frame_current = 14
        for _i in range(3):
            ENTRIES[entry]("NF")
        assert bpy.context.scene.frame_current == 17, entry
        bpy.ops.allset.menu_item('EXEC_DEFAULT', True, item=SET_KEY)
        bpy.context.scene.frame_current = 3
        undo()
        assert (bpy.context.scene.frame_current, cube_keys()) == (3, [1, 9, 20]), (entry, cube_keys())
        undo()
        assert bpy.context.scene.frame_current == 14, (entry, bpy.context.scene.frame_current)
        assert bpy.data.objects["mark"].location.x == 1.0, entry


def test_the_step_operators_are_not_what_g_repeats():
    """After the menu item, G repeats Next Frame (the item), not the operator that carries its undo step."""
    _named_other("G after the menu item Next Frame")
    scene()
    by_menu("NF")
    assert repeat_maya.label(bpy.context) == 'Repeat "Next Frame"', repeat_maya.label(bpy.context)
    assert 'FINISHED' in repeat_maya.repeat(bpy.context)
    assert bpy.context.scene.frame_current == 7, bpy.context.scene.frame_current


# --- bookmark steps: they join a run, they do not start one --------------------------------------------------------

def _rows(commands, times, names, undone):
    """Every entry alone and the entries mixed: the times, the entries' names, the time after each Undo."""
    _named(" ".join(commands))
    for presses in _same_entry(commands) + _mixed(commands):
        got = run(presses)
        assert got[0] == times, (presses, got)
        assert got[1] == names, (presses, got)
        assert [t for t, _text, _k in got[2]] == undone, (presses, got)


def test_bookmark_steps_alone_are_an_entry_each():
    _rows(["NB", "NB"], [12, 15], ["Next Bookmark", "Next Bookmark"], [12, 5])
    _named("NB NB NB")
    for presses in _same_entry(["NB", "NB", "NB"]):
        got = run(presses)
        assert got[1] == ["Next Bookmark"] * 3, (presses, got)
        assert [t for t, _text, _k in got[2]] == [15, 12, 5], (presses, got)
    for presses in _same_entry(["NB", "NB"]):
        got = run(presses)
        assert [text for _t, text, _k in got[2]] == ["Undo: Next Bookmark"] * 2, (presses, got)


def test_an_edit_between_two_bookmark_steps_is_three_entries():
    _named("NB edit NB")
    for entry in ENTRIES:
        got = run([(entry, "NB"), "edit", (entry, "NB")])
        assert got[0] == [12, 12, 15], (entry, got)
        assert got[1] == ["Next Bookmark", "Set Key on Translate", "Next Bookmark"], (entry, got)
        assert [t for t, _text, _k in got[2]] == [12, 12, 5], (entry, got)


def test_a_bookmark_step_joins_a_run_of_frame_or_key_steps():
    _rows(["NF", "NB"], [6, 12], ["Next Frame"], [5])
    _rows(["NF", "NB", "NB"], [6, 12, 15], ["Next Frame"], [5])
    _rows(["NF", "NB", "NF"], [6, 12, 13], ["Next Frame"], [5])
    _rows(["NK", "NB"], [9, 12], ["Next Key"], [5])


def test_a_bookmark_step_does_not_start_a_run():
    _rows(["NB", "NF", "NF"], [12, 13, 14], ["Next Bookmark", "Next Frame"], [12, 5])
    _rows(["NB", "NK"], [12, 20], ["Next Bookmark", "Next Key"], [12, 5])


# --- Play Range Start / End: they join a run and start one ---------------------------------------------------------

def test_play_range_start_or_end_once_is_one_entry():
    _rows(["RS"], [1], ["Play Range Start"], [5])
    _rows(["RE"], [30], ["Play Range End"], [5])


def test_play_range_start_and_end_join_a_run():
    _rows(["NF", "NF", "RS"], [6, 7, 1], ["Next Frame"], [5])
    _rows(["NF", "NF", "RS", "NF", "NF"], [6, 7, 1, 2, 3], ["Next Frame"], [5])
    _rows(["NF", "NF", "RE"], [6, 7, 30], ["Next Frame"], [5])


def test_play_range_start_and_end_start_a_run():
    _rows(["RS", "NF", "NF"], [1, 2, 3], ["Play Range Start"], [5])
    _rows(["RS", "RE"], [1, 30], ["Play Range Start"], [5])
    _rows(["RE", "PF", "PF"], [30, 29, 28], ["Play Range End"], [5])


def test_redo_of_a_run_that_ends_at_the_range_start():
    _named("NF NF RS undo redo")
    for entry in ENTRIES:
        scene()
        for command in ("NF", "NF", "RS"):
            ENTRIES[entry](command)
        undo()
        assert bpy.context.scene.frame_current == 5, entry
        undo(redo=True)
        assert bpy.context.scene.frame_current == 1, (entry, bpy.context.scene.frame_current)


# --- currentTime: a script and the Command Line ---------------------------------------------------------------------

def test_current_time_once_is_one_entry():
    _named_other("currentTime in a script, once")
    _named_other("currentTime in the Command Line, once")
    for typed, name in (("script", "currentTime"), ("line", "cmds.currentTime(7)")):
        got = run([(typed, 7)])
        assert got[0] == [7] and got[1] == [name], (typed, got)
        assert [(t, text) for t, text, _k in got[2]] == [(5, "Undo: " + name)], (typed, got)


def test_current_time_twice_is_one_entry():
    _named_other("currentTime in a script, twice")
    _named_other("currentTime in the Command Line, twice")
    for typed in TYPED:
        scene()
        TYPED[typed](7)
        TYPED[typed](9)
        undo_text._scan()
        assert len(undo_text._stack[2:]) == 1, (typed, undo_text._stack)
        undo()
        assert bpy.context.scene.frame_current == 5, (typed, bpy.context.scene.frame_current)
        undo(redo=True)
        assert bpy.context.scene.frame_current == 9, (typed, bpy.context.scene.frame_current)


def test_current_time_joins_a_run():
    _named("NF NF script NF NF")
    _named("NF NF line NF NF")
    for typed in TYPED:
        for entry in ENTRIES:
            got = run([(entry, "NF"), (entry, "NF"), (typed, 14), (entry, "NF"), (entry, "NF")])
            assert got[0] == [6, 7, 14, 15, 16], (typed, entry, got)
            assert got[1] == ["Next Frame"], (typed, entry, got)
            assert [t for t, _text, _k in got[2]] == [5], (typed, entry, got)


def test_a_typed_current_time_starts_a_run_and_joins_one():
    _named("line NF")
    _named("NF line")
    for entry in ENTRIES:
        got = run([("line", 7), (entry, "NF")])
        assert got[0] == [7, 8] and got[1] == ["cmds.currentTime(7)"], (entry, got)
        assert [t for t, _text, _k in got[2]] == [5], (entry, got)
        got = run([(entry, "NF"), ("line", 7)])
        assert got[0] == [6, 7] and got[1] == ["Next Frame"], (entry, got)
        assert [t for t, _text, _k in got[2]] == [5], (entry, got)


def test_an_edit_between_two_current_times_is_three_entries():
    _named_other("currentTime in a script, an edit, currentTime again")
    _named_other("currentTime in the Command Line, an edit, currentTime again")
    for typed in TYPED:
        got = run([(typed, 7), "edit", (typed, 9)])
        assert got[0] == [7, 7, 9] and len(got[1]) == 3 and got[1][1] == "Set Key on Translate", (typed, got)
        assert [(t, keys) for t, _text, keys in got[2]] == [(7, [1, 7, 9, 20]), (7, [1, 9, 20]), (5, [1, 9, 20])], \
            (typed, got)


# --- the Time Slider's current time field -------------------------------------------------------------------------

def test_a_frame_typed_in_the_current_time_field_is_one_entry():
    """Like Maya, a frame typed in the current time field is one undo entry, and its Undo goes back to the time before
    it. The kit names the entry currentTime."""
    _named_other("a frame typed in the current time field, once")
    got = run([("field", 14)])
    assert got[0] == [14] and got[1] == ["currentTime"], got
    assert [(t, text) for t, text, _k in got[2]] == [(5, "Undo: currentTime")], got


def test_a_frame_typed_in_the_current_time_field_joins_a_run():
    """Like Maya, a frame typed in the field joins the run around it: Next Frame twice, 14 typed in the field, Next
    Frame twice is one entry named Next Frame, and one Undo goes back to 5."""
    _named("NF NF field NF NF")
    for entry in ENTRIES:
        got = run([(entry, "NF"), (entry, "NF"), ("field", 14), (entry, "NF"), (entry, "NF")])
        assert got[0] == [6, 7, 14, 15, 16], (entry, got)
        assert got[1] == ["Next Frame"], (entry, got)
        assert [t for t, _text, _k in got[2]] == [5], (entry, got)


def test_the_current_time_field_twice_and_on_the_frame_it_shows():
    """Like Maya, two frames typed one after the other are one entry, and the frame the field shows typed again is no
    entry. Here Undo gives 5 and Redo 9."""
    _named_other("a frame typed in the current time field, twice")
    scene()
    by_field(7)
    by_field(9)
    undo_text._scan()
    assert undo_text._stack[2:] == ["currentTime"], undo_text._stack
    undo()
    assert bpy.context.scene.frame_current == 5, bpy.context.scene.frame_current
    undo(redo=True)
    assert bpy.context.scene.frame_current == 9, bpy.context.scene.frame_current
    _named_other("the frame it shows typed in the current time field")
    got = run([("field", 5)])
    assert got == ([5], [], []), got


def test_the_current_time_field_with_other_time_moves():
    """A frame typed in the field followed by Next Frame twice, a click or Next Key, or a click followed by a frame
    typed in the field, is one entry whose Undo goes back to the time before it, like Maya; a frame typed, an edit
    and Next Frame are three entries."""
    lines = {
        "a frame typed in the current time field, Next Frame twice":
            ([("field", 14), ("key", "NF"), ("key", "NF")], [14, 15, 16], [CT], [5]),
        "a frame typed in the current time field, a click in the Time Slider":
            ([("field", 14), ("click", 20)], [14, 20], [CT], [5]),
        "a click in the Time Slider, a frame typed in the current time field":
            ([("click", 20), ("field", 14)], [20, 14], [CT], [5]),
        "a frame typed in the current time field, Next Key":
            ([("field", 14), ("key", "NK")], [14, 20], [CT], [5]),
        "a frame typed in the current time field, an edit, Next Frame":
            ([("field", 14), "edit", ("key", "NF")], [14, 14, 15], [CT, SK, "Next Frame"], [14, 14, 5]),
    }
    for line, (presses, times, names, undone) in lines.items():
        _named_other(line)
        got = run(presses)
        assert (got[0], got[1], [t for t, _text, _k in got[2]]) == (times, names, undone), (line, got)


def test_a_typed_command_that_does_more_than_move_the_time_is_a_plain_step():
    """Kept as the kit has it: its Undo leaves the time."""
    _named_other("two commands on one line of the Command Line")
    scene()
    bpy.context.window_manager.allset_cmd = "cmds.currentTime(7); cmds.currentTime(9)"
    undo_text._scan()
    assert undo_text._stack[2:] == ["cmds.currentTime(7); cmds.currentTime(9)"], undo_text._stack
    undo()
    assert bpy.context.scene.frame_current == 9, bpy.context.scene.frame_current
    assert bpy.data.objects["mark"].location.x == 1.0


def test_a_script_that_calls_the_menu_item_makes_a_step_per_call():
    """A script's ``bpy.ops`` call of the menu item runs inside its own operator call: one step per call."""
    _named_other("a script calls the menu item Next Frame three times")
    scene()
    for _i in range(3):
        bpy.ops.allset.menu_item(item="Playback/Next Frame")
    undo_text._scan()
    assert bpy.context.scene.frame_current == 8
    assert undo_text._stack[2:] == ["Next Frame"] * 3, undo_text._stack
    for want in (7, 6, 5):
        undo()
        assert bpy.context.scene.frame_current == want, (want, bpy.context.scene.frame_current)


def test_a_script_call_of_the_operator_is_no_entry():
    _named_other("a script calls the step operator")
    scene()
    bpy.ops.allset.frame_step(next=True)
    undo_text._scan()
    assert bpy.context.scene.frame_current == 6 and undo_text._stack[2:] == [], undo_text._stack


# --- time moves while playback runs ---------------------------------------------------------------------------------

PLAY, NF2 = "play", [("key", "NF"), ("key", "NF")]
CT, PRS, SK = "currentTime", "Play Range Start", "Set Key on Translate"

# line -> (presses, the time after each press, the names of the new undo entries, (time, text) after each Undo).
# Play Range Start while it plays: the playback goes on from the range start with its next frame.
PLAYBACK_ROWS = {
    # one entry for the playback, the moves inside and the Stop; a key's run goes back to the time at the press
    "play, stop": ([PLAY, ("plays", 12), PLAY], [5, 12, 12], ["Play"], [(5, "Undo: Play")]),
    "key Play Range Start": ([PLAY, ("plays", 11), ("key", "RS"), ("plays", 17), PLAY],
                             [5, 11, 11, 17, 17], [PRS], [(11, "Undo: Play Range Start")]),
    "key Next Frame twice": ([PLAY, ("plays", 11)] + NF2 + [("plays", 27), PLAY],
                             [5, 11, 12, 13, 27, 27], ["Next Frame"], [(11, "Undo: Next Frame")]),
    # a click's run goes back to the time the playback started from
    "click 14": ([PLAY, ("plays", 11), ("click", 14), ("plays", 29), PLAY],
                 [5, 11, 14, 29, 29], [CT], [(5, "Undo: currentTime")]),
    "click 5, where the playback started": ([PLAY, ("plays", 11), ("click", 5), ("plays", 20), PLAY],
                                            [5, 11, 5, 20, 20], [CT], [(5, "Undo: currentTime")]),
    "click 14, click 20": ([PLAY, ("plays", 11), ("click", 14), ("plays", 16), ("click", 20), ("plays", 25), PLAY],
                           [5, 11, 14, 16, 20, 25, 25], [CT], [(5, "Undo: currentTime")]),
    # ... and so does a drag's
    "drag 10 to 14": ([PLAY, ("plays", 8), ("drag", 10, 12, 14), ("plays", 17), PLAY],
                      [5, 8, 14, 17, 17], [CT], [(5, "Undo: currentTime")]),
    "drag 14 to 15": ([PLAY, ("plays", 11), ("drag", 14, 15), ("plays", 20), PLAY],
                      [5, 11, 15, 20, 20], [CT], [(5, "Undo: currentTime")]),
    # Esc stops on the frame the playback is on, like Alt+V, and is an entry like it
    "play, Esc": ([PLAY, ("plays", 15), "esc"], [5, 15, 15], ["Play"], [(5, "Undo: Play")]),
    "click 14, Esc": ([PLAY, ("plays", 11), ("click", 14), ("plays", 20), "esc"],
                      [5, 11, 14, 20, 20], [CT], [(5, "Undo: currentTime")]),
    "click 14, Esc, Next Frame twice": ([PLAY, ("plays", 11), ("click", 14), ("plays", 20), "esc"] + NF2,
                                        [5, 11, 14, 20, 20, 21, 22], [CT], [(5, "Undo: currentTime")]),
    # the first move of the playback decides
    "key Play Range Start, click 14": ([PLAY, ("plays", 11), ("key", "RS"), ("plays", 3), ("click", 14),
                                        ("plays", 20), PLAY],
                                       [5, 11, 11, 3, 14, 20, 20], [PRS], [(11, "Undo: Play Range Start")]),
    "click 14, key Play Range Start": ([PLAY, ("plays", 11), ("click", 14), ("plays", 16), ("key", "RS"),
                                        ("plays", 4), PLAY],
                                       [5, 11, 14, 16, 16, 4, 4], [CT], [(5, "Undo: currentTime")]),
    # a run that is open when the playback starts takes the playback and its moves in
    "Next Frame twice, play, click 14, stop, Next Frame twice": (
        NF2 + [PLAY, ("plays", 13), ("click", 14), ("plays", 29), PLAY] + NF2,
        [6, 7, 7, 13, 14, 29, 29, 30, 1], ["Next Frame"], [(5, "Undo: Next Frame")]),
    # after an edit the click's run starts where that playback started
    "Next Frame twice, edit, play, click 14": (
        NF2 + ["edit", PLAY, ("plays", 12), ("click", 14), ("plays", 20), PLAY],
        [6, 7, 7, 7, 12, 14, 20, 20], ["Next Frame", SK, CT],
        [(7, "Undo: currentTime"), (7, "Undo: Set Key on Translate"), (5, "Undo: Next Frame")]),
    "Next Frame twice, edit, play, key Play Range Start": (
        NF2 + ["edit", PLAY, ("plays", 17), ("key", "RS"), ("plays", 4), PLAY],
        [6, 7, 7, 7, 17, 17, 4, 4], ["Next Frame", SK, PRS],
        [(17, "Undo: Play Range Start"), (17, "Undo: Set Key on Translate"), (5, "Undo: Next Frame")]),
    "play, stop, edit, play, click 14": (
        [PLAY, ("plays", 15), PLAY, "edit", PLAY, ("plays", 20), ("click", 14), ("plays", 22), PLAY],
        [5, 15, 15, 15, 15, 20, 14, 22, 22], ["Play", SK, CT],
        [(15, "Undo: currentTime"), (15, "Undo: Set Key on Translate"), (5, "Undo: Play")]),
    # the other entries of the moves above
    "button Play Range Start": ([PLAY, ("plays", 11), ("button", "RS"), ("plays", 17), PLAY],
                                [5, 11, 11, 17, 17], [PRS], [(11, "Undo: Play Range Start")]),
    "menu Play Range Start": ([PLAY, ("plays", 11), ("menu", "RS"), ("plays", 17), PLAY],
                              [5, 11, 11, 17, 17], [PRS], [(11, "Undo: Play Range Start")]),
    "button Next Frame twice": ([PLAY, ("plays", 11), ("button", "NF"), ("button", "NF"), ("plays", 27), PLAY],
                                [5, 11, 12, 13, 27, 27], ["Next Frame"], [(11, "Undo: Next Frame")]),
    "menu Next Frame twice": ([PLAY, ("plays", 11), ("menu", "NF"), ("menu", "NF"), ("plays", 27), PLAY],
                              [5, 11, 12, 13, 27, 27], ["Next Frame"], [(11, "Undo: Next Frame")]),
    "key Next Key": ([PLAY, ("plays", 6), ("key", "NK"), ("plays", 17), PLAY],
                     [5, 6, 9, 17, 17], ["Next Key"], [(6, "Undo: Next Key")]),
    "key Next Bookmark": ([PLAY, ("plays", 8), ("key", "NB"), ("plays", 17), PLAY],
                          [5, 8, 12, 17, 17], ["Next Bookmark", "Play"],
                          [(5, "Undo: Play"), (8, "Undo: Next Bookmark")]),
    "script currentTime": ([PLAY, ("plays", 8), ("script", 14), ("plays", 17), PLAY],
                           [5, 8, 14, 17, 17], [CT], [(8, "Undo: currentTime")]),
    "click on the frame the playback is on": ([PLAY, ("plays", 11), ("click", 11), ("plays", 20), PLAY],
                                              [5, 11, 11, 20, 20], ["Play"], [(5, "Undo: Play")]),
    "key Play Range Start, stop, Next Frame twice": (
        [PLAY, ("plays", 11), ("key", "RS"), ("plays", 4), PLAY] + NF2,
        [5, 11, 11, 4, 4, 5, 6], [PRS], [(11, "Undo: Play Range Start")]),
    "play backward, click 14": (["play backward", ("plays", 26), ("click", 14), ("plays", 10), PLAY],
                                [5, 26, 14, 10, 10], [CT], [(5, "Undo: currentTime")]),
    "click 20, drag 10 to 14": ([PLAY, ("plays", 11), ("click", 20), ("plays", 22), ("drag", 10, 12, 14),
                                 ("plays", 17), PLAY],
                                [5, 11, 20, 22, 14, 17, 17], [CT], [(5, "Undo: currentTime")]),
}
# Lines the kit has by its own rule: the reason for each. They are in ``KIT_ROWS``, with the same four values.
_KEY_RULE = "follows the key rule"
_ESC_RULE = "Esc stops on the frame the playback is on and is one entry with the run"
_NO_START = ("a playback that the kit's Play did not start: the click's run goes back to the time at the press, "
             "as before")
KIT_RULE = {
    "marking Play Range Start": _KEY_RULE,
    "key Play Range Start, Esc": _ESC_RULE,
    "Next Frame twice, play, Esc, Next Frame twice": _ESC_RULE,
    "Interactive Playback, click 14": _NO_START,
    "Interactive Playback, click 14, after an Undo stopped a playback": _NO_START,
    "field 14": "the kit's field takes a frame while playback runs and " + _KEY_RULE,
}
# Known limits, held as the kit has them: in ``KIT_ROWS`` for the playback lines, by the check of ``OPEN_CHECKS`` for
# the others.
OPEN = {
    "key Play Range Start, Undo while it plays": "the Undo stops the playback and the time goes to the time at the "
                                                 "press",
    "click 14, Undo while it plays": "the Undo stops the playback and the time goes to the time the playback "
                                     "started from",
    "Command Line currentTime": "the Undo goes back to the time at the press",
    "the name of a run that a Time Slider button starts":
        "the kit names the entry after the command (Next Frame, Play Range Start, Play Range End, Play), the same "
        "as for the key and the menu item",
    "the name of the entry a frame typed in the current time field makes":
        "the kit names it currentTime, as a click in the Time Slider",
    "the name of the entry an Esc that stops a playback makes":
        "the kit names it Play, as a playback that Alt+V stops",
}
# In the GUI test only (it needs the playback to turn by itself): a click after the turn of an Oscillate loop.
GUI_ONLY = {"Oscillate, click 14 after the turn": _NO_START}
KIT_ROWS = {
    "marking Play Range Start": ([PLAY, ("plays", 11), ("marking", "RS"), ("plays", 17), PLAY],
                                 [5, 11, 11, 17, 17], [PRS], [(11, "Undo: Play Range Start")]),
    "Command Line currentTime": ([PLAY, ("plays", 8), ("line", 14), ("plays", 17), PLAY],
                                 [5, 8, 14, 17, 17], ["cmds.currentTime(14)"], [(8, "Undo: cmds.currentTime(14)")]),
    "field 14": ([PLAY, ("plays", 8), ("field", 14), ("plays", 17), PLAY],
                 [5, 8, 14, 17, 17], [CT], [(8, "Undo: currentTime")]),
    "key Play Range Start, Undo while it plays": ([PLAY, ("plays", 11), ("key", "RS"), ("plays", 17), "undo"],
                                                  [5, 11, 11, 17, 11], [PRS], []),
    "click 14, Undo while it plays": ([PLAY, ("plays", 11), ("click", 14), ("plays", 17), "undo"],
                                      [5, 11, 14, 17, 5], [CT], []),
    "key Play Range Start, Esc": ([PLAY, ("plays", 11), ("key", "RS"), ("plays", 17), "esc"],
                                  [5, 11, 11, 17, 17], [PRS], [(11, "Undo: Play Range Start")]),
    "Next Frame twice, play, Esc, Next Frame twice": (NF2 + [PLAY, ("plays", 20), "esc"] + NF2,
                                                      [6, 7, 7, 20, 20, 21, 22], ["Next Frame"],
                                                      [(5, "Undo: Next Frame")]),
    "Interactive Playback, click 14": (["Interactive Playback", ("plays", 11), ("click", 14), ("plays", 20), PLAY],
                                       [5, 11, 14, 20, 20], ["Interactive Playback", CT],
                                       [(11, "Undo: currentTime"), (11, "Undo: Interactive Playback")]),
    "Interactive Playback, click 14, after an Undo stopped a playback": (
        [PLAY, ("plays", 9), ("click", 14), ("plays", 17), "undo", "Interactive Playback", ("plays", 11),
         ("click", 14), ("plays", 20), PLAY],
        [5, 9, 14, 17, 5, 5, 11, 14, 20, 20], ["Interactive Playback", CT],
        [(11, "Undo: currentTime"), (11, "Undo: Interactive Playback")]),
}


def _playback_rows(rows):
    wrong = []
    for line, (presses, times, names, undone) in rows.items():
        try:
            got = run(presses)
        except AssertionError as e:
            wrong.append((line, str(e)))
            continue
        if got[0] != times or got[1] != names or [(t, text) for t, text, _k in got[2]] != undone:
            wrong.append((line, got[0], got[1], [(t, text) for t, text, _k in got[2]]))
        elif "undo" in presses and presses[-1] == "undo" and playing():
            wrong.append((line, "the Undo did not stop the playback"))
    return wrong


def test_a_time_move_while_playback_runs():
    assert len(PLAYBACK_ROWS) == 28
    wrong = _playback_rows(PLAYBACK_ROWS)
    assert not wrong, wrong


def test_esc_runs_the_stop_and_nothing_when_nothing_plays():
    """The Esc item of the "Frames" keymap (every editor that shows an animation) is the kit's stop, and Blender's Esc,
    which puts the time back, is not in the Maya keymap. With nothing playing it starts nothing, makes no entry and
    passes the key on; the editors' own Esc items are all there. A playback that the kit's Play did not start stops
    where it is too, without an entry, as Alt+V stops it (the kit's own handling)."""
    esc = {km.name: [(k.idname, bool(getattr(k.properties, "stop", False))) for k in km.keymap_items
                     if k.active and k.type == 'ESC']
           for km in kit.maya_kc().keymaps if not km.is_modal}
    assert esc["Frames"] == [("allset.play", True)], esc["Frames"]
    others = {name: [idname for idname, _stop in items] for name, items in esc.items()
              if items and name != "Frames" and not name.startswith("3D View Tool: ")}      # the kit tools' own Esc
    assert others == {"Screen": ["file.cancel", "render.view_cancel"], "Screen Editing": ["render.view_cancel"],
                      "Property Editor": ["allset.option_editor_key", "buttons.clear_filter"], "Node Editor": ["node.group_edit"],
                      "NLA Generic": ["nla.tweakmode_exit"]}, others
    scene()
    assert _operator(*ESC_ITEM) == {'PASS_THROUGH'} and not playing()
    undo_text._scan()
    assert bpy.context.scene.frame_current == 5 and undo_text._stack[2:] == [], undo_text._stack
    for stop in (ESC_ITEM, ("allset.play", {})):
        scene()
        bpy.ops.allset.menu_item('EXEC_DEFAULT', True, item="Fields/Solvers/Interactive Playback")
        assert playing()
        bpy.context.scene.frame_set(11)
        _operator(*stop)
        undo_text._scan()
        assert not playing() and bpy.context.scene.frame_current == 11, stop
        assert undo_text._stack[2:] == ["Interactive Playback"], (stop, undo_text._stack)


def test_playback_lines_by_the_kits_own_rule():
    """``KIT_ROWS`` holds the playback lines of ``KIT_RULE`` and of ``OPEN``, each as the kit has it."""
    assert sorted(list(KIT_RULE) + [line for line in OPEN if line in KIT_ROWS]) == sorted(KIT_ROWS)
    assert len(KIT_ROWS) == 9 and len(KIT_RULE) == 6 and not set(KIT_RULE) & set(PLAYBACK_ROWS)
    wrong = _playback_rows(KIT_ROWS)
    assert not wrong, wrong


# --- the lists ------------------------------------------------------------------------------------------------------

def test_every_line_has_its_name_in_one_list():
    """Each run's lines are split between ``STEPS_BY_THE_RULE`` and ``STEPS_KIT_RULE`` with none in both and none
    left out, every line of the kit's own rule has its reason, and the other lines are in one of their two lists. The
    lines in the lists are the lines the tests above ran: a line whose test is gone fails here."""
    for run_name in sorted(set(STEPS_BY_THE_RULE) | set(STEPS_KIT_RULE)):
        _split(run_name)
    listed = set(STEPS_BY_THE_RULE) | set(STEPS_KIT_RULE) | set(OTHER_BY_THE_RULE) | set(OTHER_KIT_RULE)
    assert _RAN == listed, (sorted(listed - _RAN), sorted(_RAN - listed))
    assert all(reason for _entries, reason in STEPS_KIT_RULE.values())
    assert not set(OTHER_BY_THE_RULE) & set(OTHER_KIT_RULE) and all(OTHER_KIT_RULE.values())
    assert all(name in STEPS_BY_THE_RULE or name in STEPS_KIT_RULE for name in NOT_MIXED)
    assert len(STEPS_BY_THE_RULE) == 31 and len(STEPS_KIT_RULE) == 37
    assert sum(len(entries) for entries in STEPS_BY_THE_RULE.values()) == 45
    assert sum(len(entries) for entries, _reason in STEPS_KIT_RULE.values()) == 124


def _open_button_names():
    out = []
    for presses, names in (([("button", "NF")] * 3, ["Next Frame"]), ([("button", "RS")], ["Play Range Start"]),
                           ([("button", "RE")], ["Play Range End"])):
        out.append(run(presses)[1] == names)
    out.append(run([PLAY, ("plays", 12), PLAY])[1] == ["Play"])
    return all(out)


def _open_esc_name():
    return run([PLAY, ("plays", 20), "esc"])[1] == ["Play"]


def _open_field_name():
    return run([("field", 14)])[1] == ["currentTime"]


OPEN_CHECKS = {
    "the name of a run that a Time Slider button starts": _open_button_names,
    "the name of the entry a frame typed in the current time field makes": _open_field_name,
    "the name of the entry an Esc that stops a playback makes": _open_esc_name,
}


def test_the_known_limits_are_as_listed():
    """Each line of ``OPEN`` is still as its text says; a change fails here."""
    assert sorted(OPEN) == sorted(list(OPEN_CHECKS) + [line for line in OPEN if line in KIT_ROWS])
    changed = [line for line, check in OPEN_CHECKS.items() if not check()]
    assert not changed, changed
