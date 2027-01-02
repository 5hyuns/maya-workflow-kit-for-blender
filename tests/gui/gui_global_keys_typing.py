"""Letters, digits and the text editing keys never run a hotkey where text is written (#1048): with the mouse anywhere in
the Script Editor, in a window with a Text Editor, a Python Console or a File Browser, and in every kind of text field
(Command Line, input line, Channel Box, Attribute Editor, the Hotkey Editor's search, an option window, the Outliner's
rename)."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim  # noqa: E402
from sim import MODULE, check, ev, find_button, load_maya_layout, run, setup, step, tap, view3d  # noqa: E402

GUI_TIMEOUT = 900
MAIN = sim.win
C = {"target": None}
sim.win = lambda: C["target"] or MAIN()          # every helper of sim works on the window under test

LETTERS = tuple((ch.upper(), ch) for ch in "abcdefghijklmnopqrstuvwxyz")
DIGITS = tuple(zip(("ONE", "TWO", "THREE", "FOUR", "FIVE", "SIX", "SEVEN", "EIGHT", "NINE", "ZERO"), "1234567890"))
EDIT_KEYS = ("BACK_SPACE", "DEL")
# modal operators of the kit that always run
WATCHERS = {'ALLSET_OT_joint_outliner_select', 'ALLSET_OT_pose_empty_click', 'ALLSET_OT_cb_wheel'}
OWN = {'FILE_OT_select_box'}          # Q over the files of a File Browser: its own hotkey
CTRL_KEYS = "DCVXG"          # Ctrl+Z is the undo of a text too


def mod(name):
    return import_module(MODULE + "." + name)


def region_of(area, kind='WINDOW'):
    return next(r for r in area.regions if r.type == kind)


def middle(area, kind='WINDOW'):
    r = region_of(area, kind)
    return r.x + r.width // 2, r.y + r.height // 2


def go(x, y):
    ev('MOUSEMOVE', 'NOTHING', x=int(x) - 2, y=int(y))
    ev('MOUSEMOVE', 'NOTHING', x=int(x), y=int(y))


def redraw():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            a.tag_redraw()


def wait(n=3):
    for _i in range(n):
        step(redraw)


def scene():
    C["target"] = None
    area, region = view3d()
    with bpy.context.temp_override(window=MAIN(), area=area, region=region):
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob)
        for name, x in (("box2", .05), ("box1", 0.0)):
            bpy.ops.mesh.primitive_cube_add(size=.02, location=(x, 0, 0))
            bpy.context.object.name = name
        bpy.data.objects["box2"].select_set(True)
        bpy.ops.wm.tool_set_by_id(name="builtin.move")
        bpy.ops.ed.undo_push(message="scene")


def state():
    """What a hotkey would change."""
    big = max((a for a in MAIN().screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    with bpy.context.temp_override(window=MAIN()):
        ts, view = bpy.context.scene.tool_settings, big.spaces.active
        tool = bpy.context.workspace.tools.from_space_view3d_mode('OBJECT')
        return (sorted((o.name, o.hide_viewport, o.select_get(), o.parent and o.parent.name, len(o.modifiers))
                       for o in bpy.data.objects), bpy.context.mode, tool and tool.idname, ts.use_snap,
                ts.use_transform_data_origin, view.shading.type, view.shading.color_type, view.overlay.show_wireframes,
                bpy.context.scene.frame_current, len(bpy.data.actions), len(bpy.context.window_manager.windows),
                sorted((a.type, a.width) for a in MAIN().screen.areas), "hotbox" in mod("marking.draw").ACTIVE)


def key(type_, char=None, ctrl=False):
    more = {"unicode": char} if char else {}
    ev(type_, 'PRESS', ctrl=ctrl, **more)
    ev(type_, 'RELEASE', ctrl=ctrl)


def over(name, place):
    """Every key with the mouse over ``place()`` = (window, x, y): the scene stays as it is."""
    keys = [(c, t, c, False) for t, c in LETTERS + DIGITS]
    keys += [("Space", 'SPACE', " ", False)]
    keys += [(k, k, None, False) for k in EDIT_KEYS] + [("Ctrl+" + k, k, None, True) for k in CTRL_KEYS]
    ran = []

    @step
    def s_ready():
        scene()
        window, x, y = place()
        C["target"] = window
        go(x, y)

    @step
    def s_before():
        C["state"] = state()

    for label, type_, char, ctrl in keys:
        @step
        def s_key(type_=type_, char=char, ctrl=ctrl):
            key(type_, char, ctrl)

        @step
        def s_look(label=label):
            running = {o.bl_idname for o in sim.win().modal_operators if o} - WATCHERS
            if running - OWN:
                ran.append((label, sorted(running)))
            if running:
                tap('ESC')
            if label == "Space" and C.get("text"):
                C["body"] = C["text"].as_string()       # before the keys that cut and undo it
            now = state()
            if now != C["state"]:
                ran.append((label, [b for a, b in zip(C["state"], now) if a != b][:1]))
                C["state"] = now

    @step
    def s_done():
        check(f"no key over {name} runs a command: {ran}", not ran)
        C["target"] = None


def field(name, read, want, seq=LETTERS[:8] + DIGITS, prepare=None):
    """Click the field at C[name] and type every key into it: the scene stays, ``read()`` = want."""
    @step
    def s_hover():
        check(f"{name}: the field is found ({C.get(name)})", C.get(name) is not None)
        if C.get(name):
            go(*C[name])

    @step
    def s_click():
        ev('LEFTMOUSE', 'PRESS')
        ev('LEFTMOUSE', 'RELEASE')
        if prepare == 'DOUBLE':
            ev('LEFTMOUSE', 'PRESS')
            ev('LEFTMOUSE', 'RELEASE')
    wait()

    @step
    def s_type():
        C["state"] = state()
        key('A', ctrl=True)
        for type_, char in seq:
            key(type_, char)
        # the last character goes and comes back, then the text is cut, pasted, and Delete has nothing to take
        key('BACK_SPACE')
        key(*seq[-1])
        for k in "ACXV":
            key(k, ctrl=True)
        key('DEL')
    wait(1)

    @step
    def s_typed():
        check(f"{name}: typing changes nothing in the scene", state() == C["state"])
        tap('RET')
    wait()

    @step
    def s_read():
        got = read()
        check(f"{name}: {got!r} (expected {want!r})", got == want)
        C["target"] = None


TEXT = "".join(c for _t, c in LETTERS[:8] + DIGITS)


@step
def s_setup():
    setup()
    load_maya_layout()


wait()


@step
def s_script_editor():
    scene()
    area, region = view3d()
    with bpy.context.temp_override(window=MAIN(), area=area, region=region):
        bpy.ops.allset.menu_item('INVOKE_DEFAULT', item="Windows/General Editors/Script Editor")


wait(6)


def script_place(kind):
    w = next(w for w in bpy.context.window_manager.windows if any(a.type == 'INFO' for a in w.screen.areas))
    C["script"] = w
    return (w, *middle(next(a for a in w.screen.areas if a.type == kind)))


over("the Script Editor's history", lambda: script_place('INFO'))


@step
def s_clear_text():
    area = next(a for a in C["script"].screen.areas if a.type == 'TEXT_EDITOR')
    C["text"] = area.spaces.active.text
    C["text"].clear()


over("the Script Editor's input", lambda: script_place('TEXT_EDITOR'))


@step
def s_script_typed():
    body = C.pop("body")
    C["text"] = None
    check(f"the script holds what was typed ({body[:44]!r})", "abcdefghijklmnopqrstuvwxyz1234567890" in body)


def text_undo(place, area):
    """Ctrl+Z takes back what was typed into the text of ``area()``."""
    @step
    def s_empty():
        C["target"], a = area()
        a.spaces.active.text = bpy.data.texts.new("undo")
        go(*middle(a))
    wait(2)
    for type_, char in LETTERS[:3]:
        @step
        def s_char(type_=type_, char=char):
            key(type_, char)

    @step
    def s_z():
        body = bpy.data.texts["undo"].as_string()
        check(f"typed into {place}: {body!r}", body == "abc")
        C["state"] = state()
        key('Z', ctrl=True)
    wait(2)

    @step
    def s_undone():
        text = bpy.data.texts.get("undo")
        body = text and text.as_string()
        check(f"Ctrl+Z in {place} takes the last letter back: {body!r}", body == "ab")
        check(f"Ctrl+Z in {place} leaves the scene", state() == C["state"])
        C["target"] = None
        if text:
            bpy.data.texts.remove(text)


def script_input():
    return C["script"], next(a for a in C["script"].screen.areas if a.type == 'TEXT_EDITOR')


text_undo("the Script Editor's input", script_input)


@step
def s_script_close():
    with bpy.context.temp_override(window=C["script"]):
        bpy.ops.wm.window_close()


def text_window(kind, other=None):
    """A new window with editor ``kind`` and, beside it, ``other``."""
    @step
    def s_open():
        scene()
        known = {w.as_pointer() for w in bpy.context.window_manager.windows}
        bpy.ops.wm.window_new()
        w = C["window"] = next(w for w in bpy.context.window_manager.windows if w.as_pointer() not in known)
        area = w.screen.areas[0]
        area.ui_type = kind
        if other:
            with bpy.context.temp_override(window=w, screen=w.screen, area=area):
                bpy.ops.screen.area_split(direction='VERTICAL', factor=.5)
            next(a for a in w.screen.areas if a != area).ui_type = other
    wait(4)

    @step
    def s_folder():
        for a in C["window"].screen.areas:
            if a.type == 'FILE_BROWSER' and a.spaces.active.params is not None:
                a.spaces.active.params.directory = os.fsencode(bpy.app.tempdir)
    wait(2)


def close():
    @step
    def s_close():
        C["target"] = None
        with bpy.context.temp_override(window=C["window"]):
            bpy.ops.wm.window_close()
    wait(2)


def in_window(kind):
    return lambda: (C["window"], *middle(next(a for a in C["window"].screen.areas if a.ui_type == kind)))


for _kind, _other in (("TEXT_EDITOR", "OUTLINER"), ("CONSOLE", "PROPERTIES"), ("FILES", None)):
    text_window(_kind, _other)
    over(f"{_kind} in a window of its own", in_window(_kind))
    if _other:
        over(f"{_other} beside {_kind}", in_window(_other))
    close()


# --- text fields ----------------------------------------------------------------------------------------------------

@step
def s_command_line():
    scene()
    cl = mod("command_line")
    help_units, _command, input_units = cl.row_units(bpy.context)
    unit = 20 * bpy.context.preferences.system.ui_scale
    C["Command Line"] = (int((help_units + cl.LANG_UNITS + input_units / 2) * unit), 8)


field("Command Line", lambda: bpy.context.scene.get("typed"), 12,
      seq=tuple(zip(("C", "PERIOD", "S", "C", "E", "N", "E", "LEFT_BRACKET", "QUOTE", "T", "Y", "P", "E", "D", "QUOTE",
                     "RIGHT_BRACKET", "EQUAL", "ONE", "TWO"), 'C.scene["typed"]=12')))


@step
def s_input_line():
    scene()
    bpy.ops.allset.status_group(group="INPUT")
    bpy.context.scene.allset_input.mode = 'ABS'
    redraw()


wait()


def strip():
    area = mod("ui.shelf").strip_area(MAIN().screen)
    return area, region_of(area, 'HEADER')


step(find_button(strip, lambda p, _c: p.endswith("allset_input.x"), C, "input line"))
NUMBER = (('SEVEN', '7'), ('THREE', '3'), ('ONE', '1'))
field("input line", lambda: round(bpy.data.objects["box1"].location.x, 4), 7.31, seq=NUMBER)


@step
def s_channel_box():
    scene()
    sim.dock_area('CHANNEL_BOX')


wait(4)


def dock():
    return sim.dock_area(), sim.dock_region()


step(find_button(dock, lambda p, _c: p == "allset_cb.tx_text", C, "Channel Box number", x_frac=.75, step_px=6))
field("Channel Box number", lambda: round(max(map(abs, bpy.data.objects["box1"].location)), 4), 7.31,
      seq=NUMBER, prepare='DOUBLE')


@step
def s_attribute_editor():
    scene()
    area, region = view3d()
    with bpy.context.temp_override(window=MAIN(), area=area, region=region):
        bpy.ops.object.camera_add()
    C["camera"] = bpy.context.view_layer.objects.active.name
    sim.dock_area('ATTRIBUTE_EDITOR')
    bpy.ops.allset.ae_tab(key='S')


wait(4)
step(find_button(dock, lambda p, _c: p.endswith("lens"), C, "Attribute Editor", x_frac=.75, step_px=8))
field("Attribute Editor", lambda: round(bpy.data.objects[C["camera"]].data.lens, 3), 731.0, seq=NUMBER,
      prepare='DOUBLE')


@step
def s_hotkey_editor():
    scene()
    area, region = view3d()
    with bpy.context.temp_override(window=MAIN(), area=area, region=region):
        bpy.ops.allset.menu_item(item="Windows/Settings/Preferences/Hotkey Editor")


wait(5)


def kit_window(kind):
    mw = mod("ui.marked_window")

    def where():
        C["target"] = w = mw.find_window(bpy.context, kind)
        area = next(a for a in w.screen.areas if mw.kind_of(a) == kind)
        return area, region_of(area)
    return where


step(find_button(kit_window("HOTKEY_EDITOR"), lambda p, _c: p == "allset_hk_search", C, "Hotkey Editor search",
                 rows=tuple(range(14, 150, 8))))
field("Hotkey Editor search", lambda: bpy.context.window_manager.allset_hk_search, TEXT)


@step
def s_option_window():
    bpy.context.window_manager.allset_hk_search = ""
    with bpy.context.temp_override(window=mod("ui.marked_window").find_window(bpy.context, "HOTKEY_EDITOR")):
        bpy.ops.wm.window_close()
    scene()
    area, region = view3d()
    with bpy.context.temp_override(window=MAIN(), area=area, region=region):
        bpy.ops.allset.menu_option_box(item="Create/Polygon Primitives/Cube")


wait(6)


def option_value():
    return round(bpy.context.window_manager.path_resolve(C["path"]), 4)


def number(path, _command):
    found = path.endswith(".width")
    if found:
        C["path"] = path
    return found


step(find_button(kit_window("COMMAND_OPTIONS"), number, C, "option window", x_frac=.6, step_px=4))


@step
def s_option_path():
    print("option window field", C.get("path"), option_value())


field("option window", option_value, 731.0, seq=NUMBER, prepare='DOUBLE')


@step
def s_outliner():
    w = mod("ui.marked_window").find_window(bpy.context, "COMMAND_OPTIONS")
    if w is not None:
        with bpy.context.temp_override(window=w):
            bpy.ops.wm.window_close()
    scene()


wait(4)


@step
def s_outliner_row():
    tree = mod("ui.outliner_tree")
    area = next(a for a in MAIN().screen.areas if a.type == 'OUTLINER')
    region = region_of(area)
    with bpy.context.temp_override(window=MAIN(), area=area, region=region):
        rows = tree.rows_for(bpy.context, area.spaces.active)
    unit = tree.unit(bpy.context.preferences)
    k = next(i for i, r in enumerate(rows) if r.label == "box1")
    y0, y1 = tree.row_rect(area, region, k, unit, len(rows))
    C["Outliner rename"] = (region.x + int((rows[k].depth + 3) * unit), region.y + int((y0 + y1) / 2))


field("Outliner rename", lambda: sorted(o.name for o in bpy.data.objects), [TEXT, "box2"], prepare='DOUBLE')

run(interval=0.08)
