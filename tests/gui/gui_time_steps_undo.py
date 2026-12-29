"""Time moves that follow each other are one undo entry, like Maya: Next / Previous Frame, Next / Previous Key and
Play Range Start / End by their real keys (Alt+. Alt+, . , Alt+Shift+V), by their menu items and by the Time Slider's
buttons, a click and a drag in the Time Slider, a frame typed in its current time field, Play / Stop and
``currentTime`` in the Command Line, mixed as well;
one Z goes back to the time before the run, an edit or a pick in between ends the run, and the entry has the name of
the run's first command. A bookmark step joins a run but does not start one. While playback runs, a key's run goes
back to the time at the press, and a run that a click or a drag in the Time Slider starts goes back to the time the
playback started from, like Maya; the first move of the playback decides.

Scene: a cube with Translate keys at 1, 9 and 20, the time at 5, playback range 1 - 30, and an empty moved to X 1 as
the step before every run: Z is pressed until the empty is back at 0, and the time is read after every press."""

import json
import os
import sys
from importlib import import_module

import bpy

GUI_TIMEOUT = 900

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, _steps, check, ev, find_button, load_maya_layout, run, setup, step, view3d, win  # noqa: E402

undo_text = import_module(MODULE + ".command_line.undo_text")
undo_steps = import_module(MODULE + ".undo_steps")
command_line = import_module(MODULE + ".command_line")
compat = import_module(MODULE + ".compat")
C = {}
TABLE = []
NF, PF, NK = "Playback/Next Frame", "Playback/Prev Frame", "Playback/Next Key"
NB = "Visualize/Time Slider Bookmarks/Next Bookmark"
RS, RE = "Playback/Play Range Start", "Playback/Play Range End"
RANGE_START, PLAY = ("key", 'V', {"alt": True, "shift": True}), ("key", 'V', {"alt": True})
WAIT = ("wait",)
NEXT_FRAME, PREV_FRAME = ("key", 'PERIOD', {"alt": True}), ("key", 'COMMA', {"alt": True})
NEXT_KEY, NEXT_BOOKMARK, EDIT = ("key", 'PERIOD', {}), ("key", 'QUOTE', {}), ("key", 'W', {"shift": True})
ESC = ("key", 'ESC', {})
TYPE_14 = [("field",), ("type", "14")]
FIELD_PATH = "allset_current_time"


def key(type, **mods):
    names = {"ctrl": "LEFT_CTRL", "shift": "LEFT_SHIFT", "alt": "LEFT_ALT"}
    for m in mods:
        ev(names[m], 'PRESS')
    ev(type, 'PRESS', **mods)
    ev(type, 'RELEASE', **mods)
    for m in mods:
        ev(names[m], 'RELEASE')


def centre():
    _a, region = view3d()
    ev('MOUSEMOVE', 'NOTHING', x=region.x + region.width // 2, y=region.y + region.height // 2)


def override():
    area, region = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=region)


def timeline(kind):
    for area in win().screen.areas:
        if area.type == 'DOPESHEET_EDITOR' and area.spaces.active.mode == 'TIMELINE':
            return area, next(r for r in area.regions if r.type == kind)
    raise LookupError("no Time Slider")


def cube_keys():
    ob = bpy.data.objects["pCube1"]
    return sorted({round(k.co.x) for fc in compat.id_fcurves(ob) if fc.data_path == "location"
                   for k in fc.keyframe_points})


def time():
    return round(bpy.context.scene.frame_float, 3)


def do(action):
    kind = action[0]
    if kind == "key":
        centre()
        key(action[1], **action[2])
    elif kind == "menu":            # a click on the menu row
        with override():
            bpy.ops.allset.menu_item('INVOKE_DEFAULT', True, item=action[1], clicked=True)
    elif kind == "script":          # the menu item called by a script
        with override():
            bpy.ops.allset.menu_item(item=action[1])
    elif kind == "button":          # a real click on a Time Slider button (the step forward button by default)
        x, y = C[action[1] if len(action) > 1 else "button"]
        ev('MOUSEMOVE', 'NOTHING', x=x - 1, y=y)        # the first move leaves the button the mouse was on
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
        ev('LEFTMOUSE', 'PRESS')
        ev('LEFTMOUSE', 'RELEASE')
    elif kind == "click":           # a real click in the Time Slider at a frame
        x, y = slider_point(action[1])
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
        ev('LEFTMOUSE', 'PRESS', x=x, y=y)
        ev('LEFTMOUSE', 'RELEASE', x=x, y=y)
    elif kind == "drag":            # a real drag in the Time Slider from one frame to another
        (x0, y), (x1, _y) = slider_point(action[1]), slider_point(action[2])
        ev('MOUSEMOVE', 'NOTHING', x=x0, y=y)
        ev('LEFTMOUSE', 'PRESS', x=x0, y=y)
        ev('MOUSEMOVE', 'NOTHING', x=(x0 + x1) // 2, y=y)
        ev('MOUSEMOVE', 'NOTHING', x=x1, y=y)
        ev('LEFTMOUSE', 'RELEASE', x=x1, y=y)
    elif kind == "pick":            # a real click on empty space in the viewport: nothing is selected after it
        _a, region = view3d()
        x, y = region.x + region.width // 8, region.y + region.height // 5
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
        ev('LEFTMOUSE', 'PRESS', x=x, y=y)
        ev('LEFTMOUSE', 'RELEASE', x=x, y=y)
    elif kind == "field":           # a real click on the Time Slider's current time field: it opens for typing
        x, y = C["field"]
        ev('MOUSEMOVE', 'NOTHING', x=x - 1, y=y)
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
        ev('LEFTMOUSE', 'PRESS', x=x, y=y)
        ev('LEFTMOUSE', 'RELEASE', x=x, y=y)
    elif kind == "type":            # the whole text of the open field typed over, then Enter
        ev('A', 'PRESS', ctrl=True)
        ev('A', 'RELEASE', ctrl=True)
        for ch in action[1]:
            ev('TEXTINPUT', 'PRESS', unicode=ch)
        ev('RET', 'PRESS')
        ev('RET', 'RELEASE')
    elif kind == "line":            # a command typed in the Command Line
        with override():
            bpy.context.window_manager.allset_cmd = action[1]
    elif kind == "loop":            # Playback Looping
        bpy.context.scene.allset_playback_loop = action[1]


def slider_point(frame):
    """Window position of ``frame`` in the Time Slider's ruler."""
    _area, region = timeline('WINDOW')
    x = region.view2d.view_to_region(float(frame), 0.0, clip=False)[0]
    return region.x + int(round(x)), region.y + region.height // 2


def reset():
    """Time 5, the cube's keys at 1, 9, 20 only, the empty moved from 0 to 1 as one step."""
    scene = bpy.context.scene
    if win().screen.is_animation_playing:
        with override():
            bpy.ops.screen.animation_cancel(restore_frame=False)
    scene.allset_playback_loop = 'CONTINUOUS'
    cube, mark = bpy.data.objects["pCube1"], bpy.data.objects["mark"]
    for fc in compat.id_fcurves(cube):
        for k in [k for k in fc.keyframe_points if round(k.co.x) not in (1, 9, 20)]:
            fc.keyframe_points.remove(k)
    scene.frame_set(5)
    for ob in scene.objects:
        ob.select_set(ob is cube)
    bpy.context.view_layer.objects.active = cube
    with override():
        mark.location.x = 0.0
        undo_steps.push("base")
        mark.location.x = 1.0
        undo_steps.push("mark")


def _is(got, want, row):
    """Is the time ``got`` what ``want`` says: a number; ("press", i): the time read right before press ``i`` (or the
    frame after it: a playback may be one frame on when the press arrives); ("after", i): the time read after press
    ``i``."""
    if not isinstance(want, tuple):
        return got == want
    if want[0] == "after":
        return got == row["times"][want[1]]
    at = row["before"][want[1]]
    return got in (at, 1 if at >= 30 else at + 1)


def case(name, actions, times, entries, undone, first=None, by_the_rule=True, named=None, moved="last", stops=False):
    """Run ``actions`` one per tick; expect the time after each (``times``; None: not compared, a playback stops
    where it stops), ``entries`` new undo entries, the time after each Z (``undone``; see ``_is``) and the name of
    the first entry (``first``) or of every entry (``named``). ``by_the_rule`` False: a known limit or
    the kit's own rule, held as the kit has it. ``moved`` "any": the case may end on frame 5, where it started (see the
    check). ``stops``: the first Z is pressed while it plays and stops the playback."""
    row = {"case": name, "times": [], "before": [], "z": [], "names": None}

    def start():
        reset()
        row["serial"] = len(undo_text._stack)
        row["pos"] = undo_text._pos[0]

    step(start)
    for action in actions:
        def act(action=action):
            row["before"].append(time())
            do(action)
        step(act)

        def read():
            row["times"].append(time())
        step(read)

    def names():
        undo_text._scan()
        row["names"] = list(undo_text._stack[row["pos"] + 1:])
        centre()
        key('Z')
    step(names)

    def after_z():
        mark = bpy.data.objects["mark"]
        if mark.location.x > 0.5 and len(row["z"]) < 12:
            row["z"].append((time(), command_line._result["text"], cube_keys()))
            centre()
            key('Z')
            _steps.insert(0, after_z)
            return
        row["last"] = command_line._result["text"]
        TABLE.append(row)
        print("GUI INFO time steps", json.dumps(row), flush=True)
        tag = name if by_the_rule else name + " (as now)"
        if times is not None:
            check(f"{tag}: the time after each press {row['times']} (want {times})", row["times"] == times)
        else:
            # the time after the last press is not the start (5), except where the case itself may end there: frame
            # steps after the Stop
            there = row["times"] if moved == "any" else row["times"][-1:]
            check(f"{tag}: the playback moved the time ({row['times']})", any(t != 5 for t in there))
        if stops:
            check(f"{tag}: the Z stopped the playback", not win().screen.is_animation_playing)
        check(f"{tag}: {len(row['z'])} undo entries (want {entries}); the kit's names {row['names']}",
              len(row["z"]) == entries and len(row["names"]) == entries)
        want = [w if not isinstance(w, tuple) else f"{w[0]} {w[1]}: "
                + str(row["before" if w[0] == "press" else "times"][w[1]]) for w in undone]
        check(f"{tag}: the time after each Z {[z[0] for z in row['z']]} (want {want})",
              len(row["z"]) == len(undone) and all(_is(z[0], w, row) for z, w in zip(row["z"], undone)))
        if named:
            check(f"{tag}: the entries' names {row['names']} (want {named})", row["names"] == named)
        if first:
            check(f"{tag}: the entry is named after the run's first command ({row['names'][:1]}, "
                  f"{row['z'][-1][1] if row['z'] else None})",
                  row["names"][:1] == [first] and bool(row["z"]) and row["z"][-1][1] == "Undo: " + first)
        check(f"{tag}: the Z after the run takes the step before it back ({row['last']})",
              row["last"] == "Undo: mark")
    step(after_z)
    return row


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_scene():
    bpy.ops.allset.keymap_activate()
    scene = bpy.context.scene
    with override():
        bpy.ops.object.empty_add()
        bpy.context.object.name = "mark"
        bpy.ops.mesh.primitive_cube_add()
        cube = bpy.context.object
        cube.name = "pCube1"
        for frame in (1, 9, 20):
            cube.location.x = float(frame)
            cube.keyframe_insert("location", frame=frame)
    scene.frame_start, scene.frame_end = 1, 30
    scene.use_preview_range = False
    for name, frame in (("b1", 12), ("b2", 15)):
        scene.timeline_markers.new(name, frame=frame)
    print(f"GUI INFO Blender {bpy.app.version_string}", flush=True)


def _is_step_forward(_path, cmd):
    return "allset.frame_step" in (cmd or "") and "next=True" in cmd


def buttons():
    """The region with the Time Slider's transport buttons: its sidebar row in the Maya layout, else the header."""
    area, ui = timeline('UI')
    panel = import_module(MODULE + ".ui.time_slider_header").has_slider_panel(area.spaces.active, area)
    return (area, ui) if panel else timeline('HEADER')


def _is_range_start(_path, cmd):
    return "allset.range_jump" in (cmd or "") and "end=False" in cmd


def _is_range_end(_path, cmd):
    return "allset.range_jump" in (cmd or "") and "end=True" in cmd


def _is_play_back(_path, cmd):
    return "allset.play" in (cmd or "") and "reverse=True" in cmd


def _is_play(_path, cmd):
    return "allset.play" in (cmd or "") and "reverse=True" not in cmd


def _is_time_field(path, _cmd):
    return (path or "").endswith(FIELD_PATH)


step(find_button(buttons, _is_step_forward, C, "button", step_px=8, rows=(13, 30, 46, 62)))
step(find_button(buttons, _is_range_start, C, "start", step_px=8, rows=(13, 30, 46, 62)))
step(find_button(buttons, _is_range_end, C, "end", step_px=8, rows=(13, 30, 46, 62)))
step(find_button(buttons, _is_play, C, "play", step_px=8, rows=(13, 30, 46, 62)))
step(find_button(buttons, _is_play_back, C, "back", step_px=8, rows=(13, 30, 46, 62)))
step(find_button(buttons, _is_time_field, C, "field", step_px=8, rows=(13, 30, 46, 62)))


@step
def s_button():
    check(f"the Time Slider shows the step forward button ({C['button']})", C["button"] is not None)
    check(f"the Time Slider shows the range start and end buttons ({C['start']}, {C['end']})",
          C["start"] is not None and C["end"] is not None)
    check(f"the Time Slider shows the play and play backward buttons ({C['play']}, {C['back']})",
          C["play"] is not None and C["back"] is not None)
    check(f"the Time Slider shows the current time field ({C['field']})", C["field"] is not None)


case("Alt+. three times", [NEXT_FRAME] * 3, [6, 7, 8], 1, [5], "Next Frame")
case("Alt+. then . then Alt+.", [NEXT_FRAME, NEXT_KEY, NEXT_FRAME], [6, 9, 10], 1, [5], "Next Frame")
case("menu Next Frame three times", [("menu", NF)] * 3, [6, 7, 8], 1, [5], "Next Frame")
case("menu Next Frame, Next Key, Next Frame", [("menu", NF), ("menu", NK), ("menu", NF)], [6, 9, 10], 1, [5],
     "Next Frame")
case("Alt+. three times then Alt+,", [NEXT_FRAME] * 3 + [PREV_FRAME], [6, 7, 8, 7], 1, [5], "Next Frame")
case("Alt+. twice, Shift+W, Alt+. twice", [NEXT_FRAME, NEXT_FRAME, EDIT, NEXT_FRAME, NEXT_FRAME], [6, 7, 7, 8, 9], 3,
     [7, 7, 5], "Next Frame")
case("Alt+. then menu Next Frame then Alt+.", [NEXT_FRAME, ("menu", NF), NEXT_FRAME], [6, 7, 8], 1, [5], "Next Frame")
case(". twice", [NEXT_KEY] * 2, [9, 20], 1, [5], "Next Key")
case("Alt+. once", [NEXT_FRAME], [6], 1, [5], "Next Frame")
case("Alt+. six times", [NEXT_FRAME] * 6, [6, 7, 8, 9, 10, 11], 1, [5], "Next Frame")
case("step forward button three times", [("button",)] * 3, [6, 7, 8], 1, [5], "Next Frame")
case("button, Alt+., menu Next Frame", [("button",), NEXT_FRAME, ("menu", NF)], [6, 7, 8], 1, [5], "Next Frame")
case("menu Prev Frame then Alt+.", [("menu", PF), NEXT_FRAME], [4, 5], 1, [5], "Prev Frame")
# a bookmark step joins a run and does not start one
case("' twice", [NEXT_BOOKMARK] * 2, [12, 15], 2, [12, 5], "Next Bookmark")
case("menu Next Bookmark twice", [("menu", NB)] * 2, [12, 15], 2, [12, 5], "Next Bookmark")
case("Alt+. then '", [NEXT_FRAME, NEXT_BOOKMARK], [6, 12], 1, [5], "Next Frame")
case("Alt+. then ' then Alt+.", [NEXT_FRAME, NEXT_BOOKMARK, NEXT_FRAME], [6, 12, 13], 1, [5], "Next Frame")
case(". then menu Next Bookmark", [NEXT_KEY, ("menu", NB)], [9, 12], 1, [5], "Next Key")
case("' then Alt+. twice", [NEXT_BOOKMARK, NEXT_FRAME, NEXT_FRAME], [12, 13, 14], 2, [12, 5], "Next Bookmark")
# Play Range Start / End: the key, the buttons, the menu items
case("Alt+Shift+V once", [RANGE_START], [1], 1, [5], "Play Range Start")
case("Alt+. twice then Alt+Shift+V", [NEXT_FRAME, NEXT_FRAME, RANGE_START], [6, 7, 1], 1, [5], "Next Frame")
case("Alt+Shift+V then Alt+. twice", [RANGE_START, NEXT_FRAME, NEXT_FRAME], [1, 2, 3], 1, [5], "Play Range Start")
case("range end button once", [("button", "end")], [30], 1, [5], "Play Range End")
case("Alt+. twice then the range end button", [NEXT_FRAME, NEXT_FRAME, ("button", "end")], [6, 7, 30], 1, [5],
     "Next Frame")
case("range start button then range end button", [("button", "start"), ("button", "end")], [1, 30], 1, [5],
     "Play Range Start")
case("range end button then Alt+, twice", [("button", "end"), PREV_FRAME, PREV_FRAME], [30, 29, 28], 1, [5],
     "Play Range End")
case("menu Play Range End once", [("menu", RE)], [30], 1, [5], "Play Range End")
case("menu Play Range Start then Alt+. twice", [("menu", RS), NEXT_FRAME, NEXT_FRAME], [1, 2, 3], 1, [5],
     "Play Range Start")
case("menu Play Range Start then menu Play Range End", [("menu", RS), ("menu", RE)], [1, 30], 1, [5],
     "Play Range Start")
# the mouse in the Time Slider
case("a click in the Time Slider at 14", [("click", 14)], [14], 1, [5])
case("a drag in the Time Slider from 10 to 14", [("drag", 10, 14)], [14], 1, [5])
case("Alt+. twice, a click at 14, Alt+. twice", [NEXT_FRAME, NEXT_FRAME, ("click", 14), NEXT_FRAME, NEXT_FRAME],
     [6, 7, 14, 15, 16], 1, [5], "Next Frame")
case("a click at 14, Shift+W, a click at 20", [("click", 14), EDIT, ("click", 20)], [14, 14, 20], 3, [14, 14, 5])
# a frame typed in the current time field
case("14 typed in the current time field", TYPE_14, [5, 14], 1, [5], "currentTime")
case("Alt+. twice, 14 typed in the field, Alt+. twice", [NEXT_FRAME, NEXT_FRAME] + TYPE_14 + [NEXT_FRAME, NEXT_FRAME],
     [6, 7, 7, 14, 15, 16], 1, [5], "Next Frame")
# currentTime typed in the Command Line
case("currentTime 7 in the Command Line", [("line", "cmds.currentTime(7)")], [7], 1, [5], "cmds.currentTime(7)")
case("currentTime 7 then 9", [("line", "cmds.currentTime(7)"), ("line", "cmds.currentTime(9)")], [7, 9], 1, [5],
     "cmds.currentTime(7)")
case("Alt+. twice, currentTime 14, Alt+. twice",
     [NEXT_FRAME, NEXT_FRAME, ("line", "cmds.currentTime(14)"), NEXT_FRAME, NEXT_FRAME], [6, 7, 14, 15, 16], 1, [5],
     "Next Frame")
# a pick between two runs ends the run
case("Alt+. twice, a click on empty space, Alt+. twice", [NEXT_FRAME, NEXT_FRAME, ("pick",), NEXT_FRAME, NEXT_FRAME],
     [6, 7, 7, 8, 9], 3, [7, 7, 5], "Next Frame")
# Play / Stop
case("Alt+V, a wait, Alt+V", [PLAY, WAIT, WAIT, PLAY], None, 1, [5])
case("play button, a wait, play button", [("button", "play"), WAIT, WAIT, ("button", "play")], None, 1, [5])
case("Alt+. twice, Alt+V, a wait, Alt+V", [NEXT_FRAME, NEXT_FRAME, PLAY, WAIT, PLAY], None, 1, [5],
     "Next Frame")
# Esc stops on the frame the playback is on (``s_esc_cases``) and is an entry like Alt+V
case("Alt+V, a wait, Esc", [PLAY, WAIT, WAIT, ESC], None, 1, [5])
case("Alt+V, a click at 14 while it plays, Esc", [PLAY, WAIT, ("click", 14), WAIT, ESC], None, 1, [5], "currentTime")
# a time move while playback runs: the first one decides where Z goes
STEP = ("button",)
case("Alt+V, a click at 14 while it plays, Alt+V", [PLAY, WAIT, ("click", 14), WAIT, PLAY], None, 1, [5],
     "currentTime")
case("Alt+V, Alt+Shift+V while it plays, Alt+V", [PLAY, WAIT, RANGE_START, WAIT, PLAY], None, 1, [("press", 2)],
     "Play Range Start")
case("Alt+V, Alt+. twice while it plays, Alt+V", [PLAY, WAIT, NEXT_FRAME, NEXT_FRAME, WAIT, WAIT, PLAY], None, 1,
     [("press", 2)], "Next Frame")
case("Alt+. twice, Alt+V, a click at 14 while it plays, Alt+V, Alt+. twice",
     [NEXT_FRAME, NEXT_FRAME, PLAY, WAIT, ("click", 14), WAIT, PLAY, NEXT_FRAME, NEXT_FRAME], None, 1, [5],
     "Next Frame", moved="any")
case("Alt+V, a drag from 10 to 14 while it plays, Alt+V", [PLAY, WAIT, ("drag", 10, 14), WAIT, WAIT, PLAY], None, 1,
     [5], "currentTime")
case("Alt+V, a click at 5 while it plays, Alt+V", [PLAY, WAIT, ("click", 5), WAIT, WAIT, PLAY], None, 1, [5],
     "currentTime")
case("Alt+V, a click at 14 and a click at 20 while it plays, Alt+V", [PLAY, WAIT, ("click", 14), ("click", 20), PLAY],
     None, 1, [5], "currentTime")
case("Alt+V, Alt+Shift+V then a click at 14 while it plays, Alt+V",
     [PLAY, WAIT, RANGE_START, ("click", 14), WAIT, PLAY], None, 1, [("press", 2)], "Play Range Start")
case("Alt+V, a click at 14 then Alt+Shift+V while it plays, Alt+V", [PLAY, WAIT, ("click", 14), RANGE_START, PLAY],
     None, 1, [5], "currentTime")
case("Alt+. twice, Shift+W, Alt+V, a click at 14 while it plays, Alt+V",
     [NEXT_FRAME, NEXT_FRAME, EDIT, PLAY, WAIT, ("click", 14), WAIT, PLAY], None, 3, [7, 7, 5],
     named=["Next Frame", "Set Key on Translate", "currentTime"])
case("Alt+. twice, Shift+W, Alt+V, Alt+Shift+V while it plays, Alt+V",
     [NEXT_FRAME, NEXT_FRAME, EDIT, PLAY, WAIT, RANGE_START, WAIT, PLAY], None, 3, [("press", 5), ("press", 5), 5],
     named=["Next Frame", "Set Key on Translate", "Play Range Start"])
case("Alt+V, Alt+V, Shift+W, Alt+V, a click at 14 while it plays, Alt+V",
     [PLAY, WAIT, PLAY, EDIT, PLAY, WAIT, ("click", 14), WAIT, PLAY], None, 3, [("after", 2), ("after", 2), 5],
     named=["Play", "Set Key on Translate", "currentTime"])
# the other entries while it plays (currentTime in the Command Line goes by the kit's own rule)
case("Alt+V, ' while it plays, Alt+V", [PLAY, WAIT, NEXT_BOOKMARK, WAIT, WAIT, PLAY], None, 2, [5, ("press", 2)],
     named=["Next Bookmark", "Play"])
case("Alt+V, currentTime 14 in the Command Line while it plays, Alt+V",
     [PLAY, WAIT, ("line", "cmds.currentTime(14)"), WAIT, WAIT, PLAY], None, 1, [("press", 2)], "cmds.currentTime(14)",
     by_the_rule=False)
case("Alt+V, menu Next Frame twice while it plays, Alt+V", [PLAY, WAIT, ("menu", NF), ("menu", NF), WAIT, WAIT, PLAY],
     None, 1, [("press", 2)], "Next Frame")
case("Alt+V, step forward button twice while it plays, Alt+V", [PLAY, WAIT, STEP, STEP, WAIT, WAIT, PLAY], None, 1,
     [("press", 2)], "Next Frame")
case("Alt+V, . while it plays, Alt+V", [PLAY, WAIT, NEXT_KEY, WAIT, WAIT, PLAY], None, 1, [("press", 2)], "Next Key")
# a click first: the click rule, also on these lines
case("play backward button, a click at 14 while it plays, Alt+V", [("button", "back"), WAIT, ("click", 14), WAIT, PLAY],
     None, 1, [5], "currentTime")
case("Alt+V, a click at 20 then a drag from 10 to 14 while it plays, Alt+V",
     [PLAY, WAIT, ("click", 20), ("drag", 10, 14), WAIT, PLAY], None, 1, [5], "currentTime")
# Z while it plays stops the playback (a known limit)
case("Alt+V, a click at 14, Z while it plays", [PLAY, WAIT, ("click", 14), WAIT], None, 1, [5], "currentTime",
     by_the_rule=False, stops=True)
case("Alt+V, Alt+Shift+V, Z while it plays", [PLAY, WAIT, RANGE_START, WAIT], None, 1, [("press", 2)],
     "Play Range Start", by_the_rule=False, stops=True)
# a playback the kit's Play did not start: the click's run goes back to the time at the press, as before
case("menu Interactive Playback, a click at 14 while it plays, Alt+V",
     [("menu", "Fields/Solvers/Interactive Playback"), WAIT, ("click", 14), WAIT, PLAY], None, 2,
     [("press", 2), ("press", 2)], by_the_rule=False, named=["Interactive Playback", "currentTime"])
case("Oscillate: Alt+V, a click at 14 after the turn, Alt+V",
     [("loop", 'OSCILLATE'), PLAY, WAIT, WAIT, WAIT, WAIT, ("click", 14), WAIT, PLAY], None, 1, [("press", 6)],
     "currentTime", by_the_rule=False)
# the kit's present result
case("menu Next Frame three times by a script", [("script", NF)] * 3, [6, 7, 8], 3, [7, 6, 5], "Next Frame",
     by_the_rule=False)


@step
def s_esc_cases():
    for row in TABLE:
        if row["case"].endswith("Esc"):
            at, after = row["before"][-1], row["times"][-1]
            check(f"{row['case']}: Esc stops on the frame the playback is on ({at} at the press, {after} after it)",
                  after in (at, 1 if at >= 30 else at + 1))
    reset()


# Esc has another job while a move is dragged: it ends the move, and the playback goes on; the next Esc stops it
@step
def s_esc_modal_start():
    do(PLAY)


@step
def s_esc_modal_move():
    check("the playback runs", win().screen.is_animation_playing)
    centre()
    with override():
        bpy.ops.transform.translate('INVOKE_DEFAULT')


def _moving():
    return [op.bl_idname for op in win().modal_operators if op.bl_idname == "TRANSFORM_OT_translate"]


@step
def s_esc_modal_esc():
    check(f"a move is being dragged ({_moving()})", bool(_moving()))
    key('ESC')


@step
def s_esc_modal_after():
    check(f"Esc ended the move ({_moving()}) and the playback goes on",
          not _moving() and win().screen.is_animation_playing)
    centre()
    key('ESC')


@step
def s_esc_modal_end():
    check(f"the next Esc stops the playback ({time()})", not win().screen.is_animation_playing)
    reset()


@step
def s_edit_case():
    row = next(r for r in TABLE if r["case"].startswith("Alt+. twice, Shift+W"))
    keys = [z[2] for z in row["z"]]
    check(f"the edit between two runs is its own entry: the cube's key at 7 goes with the second Z ({keys})",
          keys == [[1, 7, 9, 20], [1, 9, 20], [1, 9, 20]])


run(interval=0.2)
