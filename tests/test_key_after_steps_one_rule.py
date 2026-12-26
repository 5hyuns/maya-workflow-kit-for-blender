"""A command run by its key leaves the same after-steps as its menu item: the undo step's name (the "Undo: <name>"
text), what G repeats (Edit > Repeat's label) and the echoed command (Echo All Commands). Every keymap item that runs
a mapped menu command is run the way the keymap runs it (invoked at undo depth 0) and through its menu item, in the
same scene, and the three are compared."""

import json
import os
from importlib import import_module

import bpy

import kit

menu_map = import_module(kit.MODULE + ".ui.menu_map")
menu_hotkeys = import_module(kit.MODULE + ".ui.menu_hotkeys")
modal = import_module(kit.MODULE + ".marking.modal")
undo_text = import_module(kit.MODULE + ".command_line.undo_text")
runner = import_module(kit.MODULE + ".command_line.runner")
repeat_maya = import_module(kit.MODULE + ".operators.repeat_maya")
owner = import_module(kit.MODULE + ".after_steps")
preferences = import_module(kit.MODULE + ".preferences")

menu_tree = import_module(kit.MODULE + ".ui.menu_tree")
undo_steps = import_module(kit.MODULE + ".undo_steps")

import test_entry_routes as routes

# not run here: path -> reason (a tool, a modal, a dialog or a file command is not a one-shot command of this scene)
NOT_ONE_SHOT = {
    "File/Open Scene...": "opens the file dialog",
    "File/Save Scene": "writes a file (asks for a name in an unsaved scene)",
    "File/Save Scene As...": "opens the file dialog",
    "File/Increment and Save": "writes a file",
    "File/New Scene": "replaces the scene",
    "File/Create Reference...": "opens the file dialog",
    "Mesh Tools/Quad Draw": "starts a tool",
    "Playback/Play": "starts playback, which runs until stopped",
    "Edit/Repeat": "G runs another command: the step and the record are that command's",
    "Lighting/Shading/Assign New Material/New Material...": "opens the Assign New Material window",
    "File/Exit": "quits",
    "Edit/Undo": "takes a step back: it leaves none",
    "Edit/Redo": "puts a step back: it leaves none",
    "Help/Search": "opens the search field",
}
# not run in this file: path -> reason (the list may only get shorter)
NOT_RUN_HERE = {
    "Mesh/Smooth Proxy/Toggle Proxy Display": "needs a smooth proxy pair",
    "Mesh/Smooth Proxy/Both Proxy and Subdiv Display": "needs a smooth proxy pair",
    "Visualize/Time Slider Bookmarks/Frame Bookmark": "needs a bookmark at the current time",
    "Skin/Paste Vertex Weights": "needs copied weights and a skinned mesh",
}
# After-steps that still differ between the key and the menu item: path -> (what differs, why it is left).
# The test fails when a row is no longer different (take it out) or a new one differs.
_BLENDER_OP = "the key is bound to Blender's own operator, which the kit cannot name or record"
_NO_STEP = ("the key's operator makes no undo step (it changes no scene data that Blender's undo holds); the menu "
            "item pushes one named after the item")
_MENU_ONLY = "like Maya: this key leaves what G repeats as it was, the menu item is repeated"
OPEN = {
    "Edit Mesh/Spin Edge Backward": ({"undo", "G", "echo"}, _BLENDER_OP),
    "Edit Mesh/Spin Edge Forward": ({"undo", "G", "echo"}, _BLENDER_OP),
    "Edit/Copy": ({"undo", "G", "echo"}, _BLENDER_OP),
    "Playback/Play Range Start": ({"undo", "echo"}, _BLENDER_OP),
    "Display/Frame All in All Views": ({"undo"}, _NO_STEP),
    "Display/Frame Selection in All Views": ({"undo"}, _NO_STEP),
    "Display/Frame Selection with Children in All Views": ({"undo"}, _NO_STEP),
    "Playback/Next Frame": ({"undo"}, _NO_STEP),
    "Playback/Prev Frame": ({"undo"}, _NO_STEP),
    "Playback/Next Key": ({"undo"}, _NO_STEP),
    "Playback/Prev Key": ({"undo"}, _NO_STEP),
    "Visualize/Time Slider Bookmarks/Next Bookmark": ({"undo"}, _NO_STEP),
    "Visualize/Time Slider Bookmarks/Previous Bookmark": ({"undo"}, _NO_STEP),
    "Edit/Duplicate": ({"G"}, _MENU_ONLY),
    "Edit/Group": ({"G"}, _MENU_ONLY),
    "Select/Grow": ({"G"}, _MENU_ONLY),
    "Select/Shrink": ({"G"}, _MENU_ONLY),
    "Skin/Copy Vertex Weights": ({"undo"}, _NO_STEP),
}


def rows():
    """(menu path, key text, operator idname, key properties) for every key that runs a menu item's operator: the
    keys shown beside menu items, and every other key item whose operator and properties are a menu item's."""
    items = routes._key_items()
    out, seen = [], set()
    for path, text, idname, props in _shown_keys(items):
        out.append((path, text, idname, props))
        seen.add((idname, json.dumps(props, sort_keys=True, default=str)))
    for ev, cands in sorted(items.items()):
        for _km, kmi in cands:
            if not kmi.idname.startswith("allset."):
                continue
            props = routes._props(kmi)
            key = (kmi.idname, json.dumps(props, sort_keys=True, default=str))
            path = modal.menu_item_of((kmi.idname, props))
            if key in seen or path is None:
                continue
            seen.add(key)
            mods = "".join(m + "+" for m, on in zip(("Ctrl", "Shift", "Alt"), ev[1:]) if on)
            out.append((path, mods + ev[0], kmi.idname, props))
    return out


def _shown_keys(items):
    out = []
    for path, text in sorted(menu_hotkeys.HOTKEYS.items()):
        s = menu_map.spec(path)
        if s is None or s[0] not in ("op", "v3d") or path in routes.ALLOW_KEYS:
            continue
        ev = routes._event(text)
        for _km, kmi in items.get(ev, []) if ev else ():
            if kmi.idname != "allset.menu_item" and routes._runs(kmi, path, s):
                out.append((path, text, kmi.idname, routes._props(kmi)))
                break
    return out


# --- scenes ---------------------------------------------------------------------------------------------------

def _clear():
    if bpy.context.object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.context.scene.frame_set(1)


def _cube(name, x):
    bpy.ops.mesh.primitive_cube_add(location=(x, 0.0, 0.0))
    ob = bpy.context.object
    ob.name = name
    return ob


def scene_objects():
    """Two cubes with Translate, Rotate and Scale keys at 1 and 10, both picked (pCube2 last)."""
    _clear()
    a, b = _cube("pCube1", 0.0), _cube("pCube2", 3.0)
    for ob in (a, b):
        for frame, x in ((1, ob.location.x), (10, ob.location.x + 1.0)):
            ob.location.x = x
            for channel in ("location", "rotation_euler", "scale"):
                ob.keyframe_insert(channel, frame=frame)
        ob.select_set(True)
    bpy.context.view_layer.objects.active = b
    bpy.context.scene.frame_set(5)


def scene_hidden():
    """Like ``scene_objects`` with a third cube hidden by H before (for Show Last Hidden / Show Selection)."""
    scene_objects()
    c = _cube("pCube3", 6.0)
    for ob in bpy.context.scene.objects:
        ob.select_set(ob is c)
    bpy.ops.allset.visibility(action='HIDE')
    for ob in bpy.context.scene.objects:
        ob.select_set(ob.name in ("pCube1", "pCube2", "pCube3"))
    bpy.context.view_layer.objects.active = bpy.data.objects["pCube2"]


def _edit(select_mode, pick):
    _clear()
    ob = _cube("pCube1", 0.0)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type=select_mode)
    bpy.ops.mesh.select_all(action='DESELECT')
    bpy.ops.object.mode_set(mode='OBJECT')
    pick(ob.data)
    bpy.ops.object.mode_set(mode='EDIT')


def scene_face():
    _edit('FACE', lambda me: setattr(me.polygons[0], "select", True))


def scene_edge():
    _edit('EDGE', lambda me: setattr(me.edges[0], "select", True))


def scene_vertex():
    _edit('VERT', lambda me: setattr(me.vertices[0], "select", True))


def scene_none_picked():
    scene_objects()
    for ob in bpy.context.scene.objects:
        ob.select_set(False)


SCENES = (scene_objects, scene_hidden, scene_none_picked, scene_face, scene_edge, scene_vertex)
# commands whose menu item works on the whole mesh in object mode: compared on picked components
SCENE_OF = {"Edit Mesh/Extrude": (scene_face,), "Edit Mesh/Bevel": (scene_face,)}


# --- one run and what it left ------------------------------------------------------------------------------------

class _Echo:
    def __init__(self):
        self.lines = []

    def __enter__(self):
        self.prefs = preferences.get()
        self.was, self.fn = self.prefs.se_echo_all, runner.echo_command
        self.prefs.se_echo_all = True
        runner.echo_command = lambda text: self.lines.append(text) or True
        return self

    def __exit__(self, *_exc):
        runner.echo_command = self.fn
        self.prefs.se_echo_all = self.was


def _seed():
    """A known record for G, newer than every operator Blender lists: a run that leaves it there recorded nothing."""
    repeat_maya.HISTORY.clear()
    repeat_maya.HISTORY.append({"label": "seed", "action": "allset.group", "path": None,
                                "mark": repeat_maya._mark(bpy.context)})


def after_steps(scene, run):
    """(result, undo step name or None, G label or None, echoed lines) of ``run()`` in ``scene()``."""
    scene()
    bpy.ops.ed.undo_push(message="start")
    undo_text._scan()
    _seed()
    serial = undo_text._serial[0]
    with _Echo() as echo:
        try:
            res = run()
        except RuntimeError as ex:
            res = {"ERROR: " + str(ex).strip().splitlines()[-1]}
        undo_text._scan()
        name = undo_text._stack[-1] if undo_text._serial[0] != serial else None
        if undo_text._serial[0] - serial > 1:
            name = "%d steps: %s" % (undo_text._serial[0] - serial, name)
        g = repeat_maya.label(bpy.context)
        g = None if g == 'Repeat "seed"' else g
    return sorted(res), name, g, list(echo.lines)


def by_key(idname, props):
    mod, name = idname.split(".")

    def run():
        # the keymap's way: invoked, at undo depth 0 (its own undo step, registered)
        with owner.as_key():
            return getattr(getattr(bpy.ops, mod), name)('INVOKE_DEFAULT', True, **props)
    return run


def by_menu(path):
    return lambda: bpy.ops.allset.menu_item(item=path, hotkey=True)


def measure(path, idname, props):
    """The first scene in which the key and the menu item both finish: (scene name, key steps, menu steps)."""
    tried = []
    for scene in SCENE_OF.get(path, SCENES):
        key = after_steps(scene, by_key(idname, props))
        menu = after_steps(scene, by_menu(path))
        if key[0] == ['FINISHED'] and menu[0] == ['FINISHED']:
            return scene.__name__, key, menu
        tried.append((scene.__name__, key[0], menu[0]))
    return None, tried, None


def _table():
    out = []
    for path, text, idname, props in rows():
        if path in NOT_ONE_SHOT:
            continue
        print("RUN", path, text, idname, props, flush=True)
        scene, key, menu = measure(path, idname, props)
        out.append({"path": path, "key": text, "op": idname, "props": props, "scene": scene,
                    "key_steps": key, "menu_steps": menu})
    dump = os.environ.get("ALLSET_AFTER_STEPS_JSON")
    if dump:
        with open(dump, "w", encoding="utf-8") as f:
            json.dump(out, f, indent=1, default=str)
    return out


def test_every_menu_key_leaves_its_menu_items_after_steps():
    table = _table()
    assert len(table) >= 60, len(table)
    not_run = {r["path"]: r["key_steps"] for r in table if r["scene"] is None}
    assert set(not_run) == set(NOT_RUN_HERE), not_run
    differ = {}
    for r in table:
        if r["scene"] is None:
            continue
        key, menu = r["key_steps"], r["menu_steps"]
        what = {name for name, a, b in zip(("undo", "G", "echo"), key[1:], menu[1:]) if a != b}
        if what:
            differ[r["path"]] = what
            print("DIFFERS", r["key"], r["path"], sorted(what), key[1:], menu[1:])
    assert differ == {path: what for path, (what, _why) in OPEN.items()}, differ


def _shift_w():
    with owner.as_key():
        return bpy.ops.allset.set_key('INVOKE_DEFAULT', True, channels='TRANSLATE')


def test_set_key_on_translate_by_its_key():
    res, name, g, echo = after_steps(scene_objects, _shift_w)
    assert res == ['FINISHED'], res
    assert name == "Set Key on Translate", name
    assert g == 'Repeat "Set Key on Translate"', g
    assert echo == ["bpy.ops.allset.set_key(channels='TRANSLATE')"], echo
    bpy.ops.ed.undo()
    assert import_module(kit.MODULE + ".command_line")._result["text"] == "Undo: Set Key on Translate"


def test_names_of_keys_whose_operator_has_another_name():
    for idname, props, name in (
            ("allset.visibility", {"action": 'TOGGLE'}, "Toggle Show/Hide"),
            ("allset.visibility", {"action": 'HIDE'}, "Hide Selection"),
            ("allset.insert_key", {"channels": 'ROTATE'}, "Insert Key on Rotate"),
            ("allset.delete_history", {}, "History"),
            ("allset.toggle_sel_mode", {}, "Object/Component")):
        got = after_steps(scene_objects, by_key(idname, props))
        assert got[0] == ['FINISHED'] and got[1] == name, (idname, props, got)


def test_g_after_the_key_runs_the_command_again():
    """Shift+W at frame 5, then G at frame 7: a Translate key at 7 on both cubes and no other channel keyed there."""
    after_steps(scene_objects, _shift_w)
    bpy.context.scene.frame_set(7)
    assert repeat_maya.last(bpy.context)[0] == "kit"
    assert 'FINISHED' in repeat_maya.repeat(bpy.context)
    for name in ("pCube1", "pCube2"):
        keyed = sorted((fc.data_path, fc.array_index) for fc in kit.fcurves(bpy.data.objects[name])
                       if any(abs(k.co.x - 7.0) < 1e-6 for k in fc.keyframe_points))
        assert keyed == [("location", 0), ("location", 1), ("location", 2)], (name, keyed)


def test_a_script_call_is_not_an_entry():
    """``bpy.ops.allset.set_key(channels='TRANSLATE')`` from a script: its own step name, no record, no echo."""
    res, name, g, echo = after_steps(
        scene_objects, lambda: bpy.ops.allset.set_key('EXEC_DEFAULT', True, channels='TRANSLATE'))
    assert res == ['FINISHED'] and name == "Set Key" and echo == [], (res, name, echo)
    assert g == 'Repeat "Set Key"', g                  # Blender's registered operator, by its own name


def test_a_command_inside_a_menu_command_leaves_one_set():
    """The menu item runs the same operator: one undo step, one record, one echo (not the operator's as well)."""
    res, name, g, echo = after_steps(scene_objects, by_menu("Key/Set Key on Translate"))
    assert (res, name, g) == (['FINISHED'], "Set Key on Translate", 'Repeat "Set Key on Translate"'), (res, name, g)
    assert echo == ["bpy.ops.allset.set_key(channels='TRANSLATE')"], echo


def test_unroute_takes_the_wrappers_back():
    cls = bpy.types.ALLSET_OT_set_key
    assert hasattr(cls.execute, "_after_steps")
    owner.unroute()
    try:
        assert not hasattr(cls.execute, "_after_steps") and not owner._ROUTED
        res, name, g, echo = after_steps(scene_objects, _shift_w)
        assert (name, echo) == ("Set Key", []), (name, echo)
    finally:
        owner.route()
    assert hasattr(cls.execute, "_after_steps")
