"""A command run by its key leaves the undo step's name (the "Undo: <name>" text) and the echoed command (Echo All
Commands) of its menu item, and, like Maya, leaves what G repeats (Edit > Repeat's label) as it was: only Extrude's
key is repeated by G. Every keymap item that runs a mapped menu command is run the way the keymap runs it (invoked at
undo depth 0) and through its menu item, in the same scene: the name and the echo are compared, and G is checked
after the key."""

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
# What G repeats after the key: nothing new (the record before the key stays), but for these paths.
KEY_G = {"Edit Mesh/Extrude": 'Repeat "Extrude"'}
# Keys that work only in the UV Editor follow the same rule (the kit's own choice there).
G_KIT_RULE = ("UV/Cut UV Edges", "UV/Sew UV Edges")
# After-steps that still differ: the undo name or the echo between the key and the menu item, G from the rule above.
# path -> (what differs, why it is left). The test fails when a row is no longer different (take it out) or a new
# one differs.
_NO_STEP = ("the key's operator makes no undo step (it changes no scene data that Blender's undo holds); the menu "
            "item pushes one named after the item")
OPEN = {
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
            if routes._runs(kmi, path, s):         # a key bound to the item itself too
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
        what = {name for name, a, b in ((("undo", key[1], menu[1]), ("echo", key[3], menu[3]))) if a != b}
        if key[2] != KEY_G.get(r["path"]):
            what.add("G")
        if what:
            differ[r["path"]] = what
            print("DIFFERS", r["key"], r["path"], sorted(what), key[1:], menu[1:])
    assert differ == {path: what for path, (what, _why) in OPEN.items()}, differ
    assert all(path in {r["path"] for r in table} for path in tuple(KEY_G) + G_KIT_RULE)


def _shift_w():
    with owner.as_key():
        return bpy.ops.allset.set_key('INVOKE_DEFAULT', True, channels='TRANSLATE')


def test_set_key_on_translate_by_its_key():
    res, name, g, echo = after_steps(scene_objects, _shift_w)
    assert res == ['FINISHED'], res
    assert name == "Set Key on Translate", name
    assert g is None, g                                # the key is not what G repeats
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


def _translate_keys(frame):
    return {name: sorted((fc.data_path, fc.array_index) for fc in kit.fcurves(bpy.data.objects[name])
                         if any(abs(k.co.x - frame) < 1e-6 for k in fc.keyframe_points))
            for name in ("pCube1", "pCube2")}


def test_g_after_the_key_repeats_the_menu_command_before_it():
    """Create > Polygon Primitives > Sphere from the menu, Shift+W at frame 5, then G at frame 7: a second sphere,
    and no key at 7 (the key was not what G repeats)."""
    scene_objects()
    repeat_maya.HISTORY.clear()
    assert bpy.ops.allset.menu_item(item="Create/Polygon Primitives/Sphere", hotkey=True) == {'FINISHED'}
    for ob in bpy.context.scene.objects:
        ob.select_set(ob.name in ("pCube1", "pCube2"))
    bpy.context.view_layer.objects.active = bpy.data.objects["pCube2"]
    assert _shift_w() == {'FINISHED'}
    assert _translate_keys(5.0)["pCube1"] == [("location", 0), ("location", 1), ("location", 2)]
    bpy.context.scene.frame_set(7)
    assert repeat_maya.label(bpy.context) == 'Repeat "Sphere"', repeat_maya.label(bpy.context)
    assert 'FINISHED' in repeat_maya.repeat(bpy.context)
    spheres = [ob.name for ob in bpy.context.scene.objects if ob.name.startswith("pSphere")]
    assert len(spheres) == 2, spheres
    assert _translate_keys(7.0) == {"pCube1": [], "pCube2": []}, _translate_keys(7.0)


def test_g_after_ctrl_e_extrudes_again():
    """Sphere from the menu, then Ctrl+E on one face of a cube (6 faces -> 10), then G: 14 faces and one sphere."""
    _clear()
    repeat_maya.HISTORY.clear()
    assert bpy.ops.allset.menu_item(item="Create/Polygon Primitives/Sphere", hotkey=True) == {'FINISHED'}
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    sphere = bpy.context.object.name
    bpy.ops.mesh.primitive_cube_add(location=(5.0, 0.0, 0.0))
    cube = bpy.context.object
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='FACE')
    bpy.ops.mesh.select_all(action='DESELECT')
    bpy.ops.object.mode_set(mode='OBJECT')
    cube.data.polygons[0].select = True
    bpy.ops.object.mode_set(mode='EDIT')
    with owner.as_key():
        assert bpy.ops.allset.extrude('INVOKE_DEFAULT', True) == {'FINISHED'}
    bpy.ops.object.mode_set(mode='OBJECT')
    assert len(cube.data.polygons) == 10, len(cube.data.polygons)
    bpy.ops.object.mode_set(mode='EDIT')
    assert repeat_maya.label(bpy.context) == 'Repeat "Extrude"', repeat_maya.label(bpy.context)
    assert 'FINISHED' in repeat_maya.repeat(bpy.context)
    bpy.ops.object.mode_set(mode='OBJECT')
    assert len(cube.data.polygons) == 14, len(cube.data.polygons)
    spheres = [ob.name for ob in bpy.context.scene.objects if ob.name.startswith("pSphere")]
    assert spheres == [sphere], spheres


def _item_key(path):
    """A key bound to the menu item itself (Spin Edge, Copy, Play Range Start)."""
    def run():
        with owner.as_key():
            return bpy.ops.allset.menu_item('INVOKE_DEFAULT', True, item=path, hotkey=True)
    return run


def test_keys_bound_to_their_menu_item():
    """Ctrl+Alt+Right, Alt+Shift+V and Ctrl+C run their menu items: the item's step name and echo, nothing new for
    G; Play Range Start is one step that Z takes back (frame 5 -> 1 -> 5), Copy makes no step by the key or the
    menu."""
    res, name, g, echo = after_steps(scene_edge, _item_key("Edit Mesh/Spin Edge Forward"))
    assert (res, name, g) == (['FINISHED'], "Spin Edge Forward", None), (res, name, g)
    assert echo == ["bpy.ops.mesh.edge_rotate(use_ccw=True)"], echo
    def scene_range_from_1():
        scene_objects()
        bpy.context.scene.frame_start = bpy.context.scene.frame_preview_start = 1      # the playback range

    res, name, g, echo = after_steps(scene_range_from_1, _item_key("Playback/Play Range Start"))
    assert (res, name, g) == (['FINISHED'], "Play Range Start", None), (res, name, g)
    assert echo == ["bpy.ops.allset.range_jump(end=False)"], echo
    assert bpy.context.scene.frame_current == 1, bpy.context.scene.frame_current
    bpy.ops.ed.undo()
    assert bpy.context.scene.frame_current == 5, bpy.context.scene.frame_current
    for run in (_item_key("Edit/Copy"), by_menu("Edit/Copy")):
        res, name, _g, echo = after_steps(scene_objects, run)
        assert (res, name) == (['FINISHED'], None), (res, name)
        assert echo == ["bpy.ops.view3d.copybuffer()"], echo
    assert after_steps(scene_objects, _item_key("Edit/Copy"))[2] is None


def test_a_script_call_is_not_an_entry():
    """``bpy.ops.allset.set_key(channels='TRANSLATE')`` from a script: its own step name, no record, no echo."""
    res, name, g, echo = after_steps(
        scene_objects, lambda: bpy.ops.allset.set_key('EXEC_DEFAULT', True, channels='TRANSLATE'))
    assert res == ['FINISHED'] and name == "Set Key" and echo == [], (res, name, echo)
    assert g is None, g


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
