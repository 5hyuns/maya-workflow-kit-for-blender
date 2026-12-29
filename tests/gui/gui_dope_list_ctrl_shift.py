"""The Dope Sheet's channel list in a real UI: Ctrl + Shift + click on a row picks what Shift + click picks there,
as in Maya's lists, where the two are the same. pCube1 has six keyed channels (Translate and Rotate X / Y / Z), rows
a - f below; the rows are found by clicking down the list.

A Shift click in this list is Blender's: it picks the rows from the row clicked last to the clicked row, in place of
the rows picked before. The orders in ``OPEN`` are known limits, held as the kit has them."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, run, setup, step, win, load_maya_layout  # noqa: E402

GUI_TIMEOUT = 300
NAMES = "abcdef"
C = {"scan": [], "rows": {}, "got": {}}
# the same clicks with Shift and with Ctrl + Shift on the last row
PAIRS = (("a S+c", "a CS+c"), ("a C+f S+d", "a C+f CS+d"), ("a C+c S+e", "a C+c CS+e"))
# clicks -> what the kit picks
BY_THE_RULE = {"a S+c": "a b c", "a CS+c": "a b c"}
# known limits, held as the kit has them: the range starts at the row clicked last, and a does not stay picked
OPEN = {"a C+f CS+d": "d e f", "a C+c S+e": "c d e", "a C+c CS+e": "c d e"}
# the kit's own rule: Blender's range from the row clicked last, f
KIT_RULE = {"a C+f S+d": "d e f"}


def editor():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            if a.ui_type == 'DOPESHEET':
                return w, a, next(r for r in a.regions if r.type == 'CHANNELS')
    return None, None, None


def redraw():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            a.tag_redraw()


def wev(window, type, value, x, y, **kw):
    window.event_simulate(type=type, value=value, x=x, y=y, **kw)


def click_y(y, **mods):
    w, _a, ch = editor()
    x, y = ch.x + ch.width // 2, ch.y + y
    wev(w, 'MOUSEMOVE', 'NOTHING', x, y)
    for key in ("shift", "ctrl"):
        if mods.get(key):
            wev(w, 'LEFT_' + key.upper(), 'PRESS', x, y, **mods)
    wev(w, 'LEFTMOUSE', 'PRESS', x, y, **mods)
    wev(w, 'LEFTMOUSE', 'RELEASE', x, y, **mods)
    for key in ("shift", "ctrl"):
        if mods.get(key):
            wev(w, 'LEFT_' + key.upper(), 'RELEASE', x, y)


def curves():
    return list(import_module(MODULE + ".ui.editor_chrome").object_curves(bpy.data.objects[C["ob"]]))


def picked():
    return " ".join(NAMES[i] for i, fc in enumerate(curves()) if fc.select)


def clear():
    for fc in curves():
        fc.select = False


@step
def s_setup():
    setup()
    bpy.ops.allset.make_maya(open_layout=False)
    load_maya_layout()


@step
def s_scene():
    bpy.ops.allset.keymap_activate()
    area = max((a for a in win().screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.allset.create(kind='CUBE')
        ob = bpy.context.active_object
        ob.rotation_mode = 'XYZ'
        for path in ("location", "rotation_euler"):
            for i in range(3):
                ob.keyframe_insert(path, index=i, frame=1)
                ob.keyframe_insert(path, index=i, frame=24)
        C["ob"] = ob.name
        C["open"] = bpy.ops.allset.menu_item(item="Windows/Animation Editors/Dope Sheet")


@step
def s_open():
    _w, a, _ch = editor()
    check(f"Dope Sheet window opened ({C['open']})", a is not None)
    check(f"the cube has six curves ({len(curves())})", len(curves()) == 6)
    redraw()


def expand():
    w, a, ch = editor()
    with bpy.context.temp_override(window=w, area=a, region=ch):
        bpy.ops.anim.channels_expand(all=True)
    redraw()


for _i in range(4):         # one level of rows opens per call
    step(expand)


def scan(y):
    def press():
        clear()
        _w, _a, ch = editor()
        if 4 < ch.height - y < ch.height - 4:
            click_y(ch.height - y)

    def read():
        C["scan"].append((y, picked()))
    step(press)
    step(read)


for _y in range(40, 260, 6):        # pixels below the top of the list
    scan(_y)


@step
def s_rows():
    _w, _a, ch = editor()
    hits = {}
    for y, got in C["scan"]:
        if len(got) == 1:
            hits.setdefault(got, []).append(ch.height - y)
    C["rows"] = {n: sorted(v)[len(v) // 2] for n, v in hits.items()}
    check(f"a click on each of the six channel rows picks that channel ({sorted(C['rows'])})",
          sorted(C["rows"]) == list(NAMES))
    ys = [C["rows"].get(n, 0) for n in NAMES]
    check(f"the rows lie in list order ({ys})", ys == sorted(ys, reverse=True))


def sequence(clicks):
    def start():
        clear()
    step(start)
    for token in clicks.split():
        mods, _plus, name = token.rpartition("+")
        kw = {key: True for key, letter in (("ctrl", "C"), ("shift", "S")) if letter in mods}

        def press(name=name, kw=kw):
            click_y(C["rows"][name], **kw)
        step(press)
        step(redraw)

    def read():
        C["got"][clicks] = picked()
    step(read)


for _shift, _ctrl_shift in PAIRS:
    sequence(_shift)
    sequence(_ctrl_shift)


@step
def s_judge():
    got = C["got"]
    check(f"a, Shift + click c -> a b c ({got['a S+c']})", got["a S+c"] == "a b c")
    check(f"a, Ctrl + Shift + click c -> a b c ({got['a CS+c']})", got["a CS+c"] == "a b c")
    for shift, ctrl_shift in PAIRS:
        check(f"{ctrl_shift} picks what {shift} picks ({got[ctrl_shift]} / {got[shift]})",
              got[ctrl_shift] == got[shift] and len(got[shift]) > 1)
    lines = sorted(list(BY_THE_RULE) + list(OPEN) + list(KIT_RULE))
    check(f"every order is listed exactly once ({lines})", lines == sorted(got) and len(lines) == 6)
    for clicks, want in BY_THE_RULE.items():
        check(f"{clicks} -> {want}, by the rule ({got[clicks]})", got[clicks] == want)
    for clicks, want in OPEN.items():
        check(f"known limit, as listed: {clicks} -> {want} ({got[clicks]})", got[clicks] == want)
    for clicks, want in KIT_RULE.items():
        check(f"the kit's own: {clicks} -> {want} ({got[clicks]})", got[clicks] == want)
    wm = bpy.context.window_manager
    while len(wm.windows) > 1:
        with bpy.context.temp_override(window=wm.windows[-1]):
            bpy.ops.wm.window_close()


run(interval=0.2)
