"""Maya's global hotkeys with the mouse over every part of the Maya layout, and over the other editors (#1048).

One letter per key and place: "O" the command ran, "-" nothing happened, "x" something else happened. ``PLACES`` are
the parts of the window without hotkeys of their own in Maya, ``EDITORS`` the editors that have some. The keys are
pressed as they are, then with keys the user gave them in the Hotkey Editor: Object/Component on A (a key that the
Outliner, the Channel Box, the Time Slider and the graph editors use too), Duplicate and Toggle Visibility on keys
nothing uses, then Vertex on A."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim  # noqa: E402
from sim import MODULE, check, ev, load_maya_layout, run, scale, setup, step, view3d, win  # noqa: E402

# key: (event type, modifiers, what a run of the command changes)
KEYS = (("F8", 'F8', (), "component"), ("F7", 'F7', (), "multi"), ("F9", 'F9', (), "vertex"),
        ("F10", 'F10', (), "edge"), ("F11", 'F11', (), "face"), ("Ctrl+D", 'D', ("ctrl",), "copied"),
        ("H", 'H', (), "hidden"), ("Ctrl+H", 'H', ("ctrl",), "hidden"), ("Alt+H", 'H', ("alt",), "rest hidden"),
        ("Shift+H", 'H', ("shift",), "shown"), ("Ctrl+Shift+H", 'H', ("ctrl", "shift"), "shown"),
        ("S", 'S', (), "keyed"), ("Ctrl+G", 'G', ("ctrl",), "grouped"), ("F3", 'F3', (), "menu set"),
        ("W", 'W', (), "move tool"), ("F", 'F', (), "framed"), ("6", 'SIX', (), "textured"),
        ("Delete", 'DEL', (), "deleted"), ("E", 'E', (), "rotate tool"), ("3", 'THREE', (), "smoothed"))
GIVEN = (("A = F8", 'A', (), "component"), ("F17 = Ctrl+D", 'F17', (), "copied"), ("F18 = H", 'F18', (), "hidden"))
GIVEN_2 = (("A = F9", 'A', (), "vertex"),)
EDITOR_KEYS = tuple(k for k in KEYS if k[0] in ("F8", "F9", "Ctrl+D", "H"))

# place -> the letters of KEYS, GIVEN, GIVEN_2
PLACES = {
    "3D View": "OOOOOOOOOOOOOOOOOOOOOOOO",
    "3D View menu bar": "OOOOOOOOOOOOOOO-OOOOOOOO",
    "3D View icon row": "OOOOOOOOOOOOOOO-OOOOOOOO",
    "Shelf": "OOOOOOOOOOOOOOO-OOOOOOOO",
    "Status Line": "OOOOOOOOOOOOOOO-OOOOOOOO",
    "Time Slider": "OOOOOOOOOOOOOOO-OOOOOOOO",
    "Range Slider": "OOOOOOOOOOOOOOO-OOOOOOOO",
    "Tool Box": "OOOOOOOOOOOOOOO-OOOOOOOO",
    "Tool Box tools": "OOOOOOOOOOOOOOO-OOOOOOOO",
    "Outliner": "OOOOOOOOOOOOOOO--OOOOOOO",
    "Channel Box": "OOOOOOOOOOOOOOO-OOOOOOOO",
    "Channel Box field": "OOOOOOOOOOOOOOO-OOOOOOOO",
    "Layer Editor": "OOOOOOOOOOOOOOO-OOOOOOOO",
    "Menu bar": "OOOOOOOOOOOOOOO-OOOOOOOO",
    "Help Line": "OOOOOOOOOOOOOOO-OOOOOOOO",
}
# editor -> the letters of EDITOR_KEYS, GIVEN, GIVEN_2
EDITORS = {
    "FCURVES": "OOO-OOOO",
    "DOPESHEET": "OO--OOOO",
    "UV": "OOOOOOOO",
    "IMAGE_EDITOR": "OOOO-OO-",
    "ShaderNodeTree": "OOOO-OO-",
    "NLA_EDITOR": "OO-O-OO-",
    "SEQUENCE_EDITOR": "OOOOOOOO",
    "CLIP_EDITOR": "OOOOOOOO",
    "TEXT_EDITOR": "--------",
}

C, AT, GOT = {}, {}, {}
GUI_TIMEOUT = 900


def mod(name):
    return import_module(MODULE + "." + name)


def in_view():
    area, region = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=region)


def scene(what):
    """Two cubes, box1 picked; hidden with H first for the Show keys."""
    with in_view():
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob)
        for act in list(bpy.data.actions):
            bpy.data.actions.remove(act)
        for name, x in (("box2", 0.05), ("box1", 0.0)):
            bpy.ops.mesh.primitive_cube_add(size=0.02, location=(x, 0, 0))
            bpy.context.object.name = name
        bpy.context.tool_settings.mesh_select_mode = (False, False, True) if what in ("vertex", "edge") \
            else (True, False, False)
        bpy.ops.wm.tool_set_by_id(name="builtin.select_box")
        space = view3d()[0].spaces.active
        space.shading.type = 'SOLID'
        space.shading.color_type = 'MATERIAL'
        space.region_3d.view_distance = 5.0
        mod("preferences").get(bpy.context).menu_set = 'modelingMenuSet'
        if what == "shown":
            bpy.ops.allset.visibility(action='TOGGLE')


def state():
    space = view3d()[0].spaces.active
    objs = bpy.data.objects
    one, two = objs.get("box1"), objs.get("box2")
    tool = bpy.context.workspace.tools.from_space_view3d_mode(bpy.context.mode)
    return {"mode": bpy.context.mode, "select": tuple(bpy.context.tool_settings.mesh_select_mode), "count": len(objs),
            "box1": None if one is None else one.hide_viewport, "box2": None if two is None else two.hide_viewport,
            "mods": len(one.modifiers) if one else 0, "parent": bool(one and one.parent), "keys": bool(one and one.animation_data and one.animation_data.action),
            "tool": tool.idname if tool else "", "shading": (space.shading.type, space.shading.color_type),
            "distance": round(space.region_3d.view_distance, 3),
            "menu": mod("preferences").get(bpy.context).menu_set,
            "picked": sum(ob.select_get() for ob in objs)}


DONE = {
    "component": lambda b, a: a["mode"] == 'EDIT_MESH',
    "multi": lambda b, a: a["mode"] == 'EDIT_MESH' and a["select"] == (True, True, True),
    "vertex": lambda b, a: a["mode"] == 'EDIT_MESH' and a["select"] == (True, False, False),
    "edge": lambda b, a: a["mode"] == 'EDIT_MESH' and a["select"] == (False, True, False),
    "face": lambda b, a: a["mode"] == 'EDIT_MESH' and a["select"] == (False, False, True),
    "copied": lambda b, a: a["count"] == 3,
    "hidden": lambda b, a: a["box1"] is True and a["box2"] is False,
    "rest hidden": lambda b, a: a["box1"] is False and a["box2"] is True,
    "shown": lambda b, a: b["box1"] is True and a["box1"] is False,
    "keyed": lambda b, a: a["keys"],
    "grouped": lambda b, a: a["parent"],
    "menu set": lambda b, a: a["menu"] == 'riggingMenuSet',
    "move tool": lambda b, a: a["tool"] == "builtin.move",
    "rotate tool": lambda b, a: a["tool"] == "builtin.rotate",
    "smoothed": lambda b, a: a["mods"] > b["mods"],
    "framed": lambda b, a: a["distance"] != b["distance"],
    "textured": lambda b, a: a["shading"] != b["shading"],
    "deleted": lambda b, a: a["count"] == 1,
}


def press(place, keys):
    """Steps that press each of ``keys`` at ``place`` and add its letter to ``GOT[place]``."""
    out = []
    for _label, kind, mods, what in keys:
        def ready(what=what):
            scene(what)
            x, y = AT[place]
            ev('MOUSEMOVE', 'NOTHING', x=x - 2, y=y)
            ev('MOUSEMOVE', 'NOTHING', x=x, y=y)

        def hit(kind=kind, mods=mods):
            C["before"] = state()
            held = {m: True for m in mods}
            ev(kind, 'PRESS', **held)
            ev(kind, 'RELEASE', **held)

        def look(what=what):
            before, after = C["before"], state()
            GOT[place] = GOT.get(place, "") + ("O" if DONE[what](before, after) else "-" if after == before else "x")
            ev('ESC', 'PRESS')
            ev('ESC', 'RELEASE')
        out += [ready, hit, look]
    return out


def then(steps):
    sim._steps[:0] = steps


def mid(region):
    return region.x + region.width // 2, region.y + region.height // 2


def region_of(area, kind='WINDOW'):
    return next(r for r in area.regions if r.type == kind)


def find_places():
    big, reg = view3d()
    AT["3D View"] = (reg.x + reg.width // 3, reg.y + reg.height // 3)
    for r in big.regions:
        if r.type in ('HEADER', 'TOOL_HEADER') and r.height > 5:
            AT["3D View menu bar" if r.type == 'HEADER' else "3D View icon row"] = (r.x + r.width - 30,
                                                                                    r.y + r.height // 2)
    for a in win().screen.areas:
        r = region_of(a)
        if a == big:
            continue
        if a.type == 'PROPERTIES' and a.width > 100 and a.height > 100:
            AT["Channel Box"] = mid(r)
            AT["Channel Box field"] = (r.x + int(r.width * .7), r.y + r.height - int(80 * scale()))
            AT["Layer Editor"] = (r.x + r.width // 2, r.y + 60)
        elif a.type == 'VIEW_3D':
            AT["Tool Box"] = (r.x + r.width // 2, r.y + 40)
            tools = region_of(a, 'TOOLS')
            AT["Tool Box tools"] = (tools.x + tools.width // 2, tools.y + 40)
        elif a.type == 'OUTLINER':
            C["swap"] = a.as_pointer()
            AT["Outliner"] = (r.x + int(r.width * .93), r.y + 60)
        elif a.type == 'DOPESHEET_EDITOR':
            AT["Time Slider"] = (r.x + int(r.width * .93), r.y + r.height // 2)
            h = region_of(a, 'HEADER')
            AT["Range Slider"] = (h.x + int(h.width * .76), h.y + h.height // 2)
        elif a.type == 'IMAGE_EDITOR' and r.height < 10:
            h = region_of(a, 'HEADER')
            AT["Status Line"] = (h.x + int(h.width * .8), h.y + h.height // 2)
        elif a.type == 'IMAGE_EDITOR':
            AT["Shelf"] = (r.x + int(r.width * .93), r.y + r.height // 2)
    AT["Menu bar"] = (int(win().width * .75), win().height - 8)
    AT["Help Line"] = (win().width // 2, 6)


def swap(editor):
    """The Outliner's area as ``editor``."""
    def change():
        area = next(a for a in win().screen.areas if a.as_pointer() == C["swap"])
        area.ui_type = editor

    def find():
        area = next(a for a in win().screen.areas if a.as_pointer() == C["swap"])
        AT[editor] = mid(region_of(area))
    return [change, find]


ALL_EDITORS = ('FCURVES', 'DOPESHEET', 'UV', 'IMAGE_EDITOR', 'ShaderNodeTree', 'NLA_EDITOR', 'SEQUENCE_EDITOR',
               'CLIP_EDITOR', 'TEXT_EDITOR')


def parts():
    """The parts of the window (``find_places``), without the editors shown in the Outliner's place."""
    return [p for p in AT if p not in ALL_EDITORS and p != 'OUTLINER']


def give(command, kind):
    he = mod("ui.hotkey_editor")
    row = next(r for r in he.rows() if r["command"] == command and r["editable"])
    check(f"the Hotkey Editor gives {command} the key {kind}", he.assign(bpy.context, row, {"type": kind})[0])


def all_places(keys, editor_keys):
    out = []
    for place in parts():
        out += press(place, keys)
    for editor in ALL_EDITORS:
        out += swap(editor) + press(editor, editor_keys)
    return out + swap('OUTLINER')


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_wait():
    pass


@step
def s_keys():
    find_places()
    then(all_places(KEYS, EDITOR_KEYS))


@step
def s_given():
    give("SelectToggleMode", 'A')
    give("Duplicate", 'F17')
    give("ToggleVisibilityAndKeepSelection", 'F18')
    then(all_places(GIVEN, GIVEN))


@step
def s_given_2():
    mod("ui.hotkey_editor").restore_all(bpy.context)
    give("SelectVertexMask", 'A')
    then(all_places(GIVEN_2, GIVEN_2))


@step
def s_compare():
    mod("ui.hotkey_editor").restore_all(bpy.context)
    for names, table in ((parts(), PLACES), (ALL_EDITORS, EDITORS)):
        for name in names:
            print(f'    "{name}": "{GOT[name]}",')
            check(f"{name}: {GOT[name]} (expected {table.get(name)})", GOT[name] == table.get(name))


run(interval=0.08)
