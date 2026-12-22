"""A modeling command does the same whichever way it is started (menu, marking menu, shelf, key, Modeling Toolkit), and
takes the values saved in its option window from every one of them, like Maya."""

import os
from importlib import import_module

import bmesh
import bpy

import kit


def mod(name):
    return import_module(kit.MODULE + "." + name)


menu_map = mod("ui.menu_map")
shelf_map = mod("ui.shelf_map")
hotkey_data = mod("keymap.hotkey_data")
menus = mod("marking.menus")
modal = mod("marking.modal")
ow = mod("operators.option_windows")
ex = mod("operators.extrude")
so = mod("operators.saved_options")
mtk = mod("ui.modeling_toolkit")

# Shelf buttons that do something else than the menu item on purpose.
SHELF_DIFFERS = {"ShowShadingGroupAttributeEditor", "fluidDeleteCache"}

# Marking menu entry -> the menu item with the same Maya command.
MARKING = {
    "SHIFT_OBJECT": {"Sculpt Tool": "Mesh Tools/Sculpting Tools/Sculpt Tool", "Smooth": "Mesh/Smooth",
                     "Mirror": "Mesh/Mirror", "Reduce": "Mesh/Reduce", "Separate": "Mesh/Separate",
                     "Combine": "Mesh/Combine"},
    "SHIFT_VERTEX": {"Extrude Vertex": "Edit Mesh/Extrude", "Average Normals": "Mesh Display/Average",
                     "Set Normals to Face": "Mesh Display/Set to Face", "Detach Components": "Edit Mesh/Detach",
                     "Merge Vertices To Center": "Edit Mesh/Merge to Center"},
    "SHIFT_EDGE": {"Extrude Edge": "Edit Mesh/Extrude", "Merge Border Edges": "Edit Mesh/Merge",
                   "Merge Edges To Center": "Edit Mesh/Merge to Center", "Detach Components": "Edit Mesh/Detach",
                   "Add Divisions To Edge": "Edit Mesh/Add Divisions",
                   "Flip Triangle Edge": "Edit Mesh/Flip Triangle Edge",
                   "Spin Forward": "Edit Mesh/Spin Edge Forward",
                   "Spin Backward": "Edit Mesh/Spin Edge Backward"},
    "SHIFT_FACE": {"Extrude Face": "Edit Mesh/Extrude", "Smooth Faces": "Mesh/Smooth", "Poke Face": "Edit Mesh/Poke",
                   "Merge Faces To Center": "Edit Mesh/Merge to Center", "Conform Normals": "Mesh Display/Conform",
                   "Add Divisions To Faces": "Edit Mesh/Add Divisions"},
}


def resolved(action):
    """The kit action an entry ends in: a menu item's own action for an entry that runs the item."""
    spec = menu_map.normalize(action)
    if spec is not None and spec[1] in ("allset.menu_item", "allset.mm_object_item"):
        return menu_map.spec(spec[2]["item"])
    return spec


def clear():
    if bpy.context.active_object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)


def cube():
    clear()
    bpy.ops.mesh.primitive_cube_add()
    return bpy.context.object


def pick(ob, kind, index=0):
    """Component mode with one component of ``ob`` picked."""
    if bpy.context.mode != 'EDIT_MESH':
        bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type=kind)
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = bmesh.from_edit_mesh(ob.data)
    seq = {'VERT': bm.verts, 'EDGE': bm.edges, 'FACE': bm.faces}[kind]
    seq.ensure_lookup_table()
    seq[index].select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data)


def params():
    """The values of the node the last mesh command made."""
    _ob, rec = ex.active(bpy.context)
    assert rec is not None, "no node"
    return rec.params


class saved_values:
    """The option window ``key`` with ``values`` saved over its defaults."""

    def __init__(self, key, **values):
        self.key, self.values = key, values

    def __enter__(self):
        window = next(w for w in ow.WINDOWS if w.key == self.key)
        ow.store(self.key, {**window.defaults(), **self.values})

    def __exit__(self, *exc):
        ow.store(self.key, None)


PATHS = {"extrude": "Edit Mesh/Extrude", "bevel": "Edit Mesh/Bevel", "group": "Edit/Group", "parent": "Edit/Parent",
         "duplicate_special": "Edit/Duplicate Special", "set_key": "Key/Set Key", "save_scene": "File/Save Scene"}


def key(name, **kw):
    """The command as its key runs it. Without a window Blender calls ``execute`` in place of ``invoke``, so the
    choice ``saved_options.invoke`` makes is made here; tests/gui/gui_saved_option_keys.py presses the real keys."""
    plain = not set(kw) - so._NOT_ARGUMENTS
    use = plain and so.window_for(bpy.context, path=PATHS[name]) is not None
    return getattr(bpy.ops.allset, name)('EXEC_DEFAULT', use_saved=use, **kw)


# --- the tables ------------------------------------------------------------------------------------------------------

def test_shelf_buttons_run_the_menu_command():
    paths = {row[0]: row[3] for row in hotkey_data.COMMANDS if row[3] in menu_map.MAP}
    checked, wrong = 0, []
    for command, (action, _icon) in shelf_map.BY_COMMAND.items():
        if command not in paths or command in SHELF_DIFFERS:
            continue
        checked += 1
        if resolved(action) != resolved(menu_map.MAP[paths[command]]):
            wrong.append((command, paths[command], resolved(action)))
    assert not wrong, wrong
    assert checked > 50, checked
    for command in ("PolyExtrude", "PolygonCollapse", "SetMeshSculptTool", "CreateLattice", "DuplicateFace"):
        assert shelf_map.BY_COMMAND[command][0][0] == "item", command


def test_marking_entries_run_the_menu_command():
    for name, entries in MARKING.items():
        found = {}
        for path, label, action in menus.label_walk(getattr(menus, name), name):
            found.setdefault(path.rsplit("/", 1)[-1], []).append(action)
        for label, item in entries.items():
            assert label in found, (name, label, sorted(found))
            assert item in menu_map.MAP, item
            assert all(a == ("item", item) for a in found[label]), (name, label, found[label])


def test_hotbox_zones_run_the_kit_commands():
    actions = {path: action for menu in menus.MENUS.items() if menu[0].startswith("HB_")
               for path, _label, action in menus.label_walk(menu[1], menu[0])}
    assert actions["HB_NORTH/Single Perspective"] == ("allset.quick_layout", {"layout": 'SINGLE'})
    assert actions["HB_NORTH/Toggle Outliner"] == "allset.toggle_outliner"
    four_view = mod("ui.four_view")
    for label in ("Hypershade/Render/Persp", "Hypershade/Outliner/Persp", "Hypershade/Persp", "Persp/Graph/Outliner",
                  "Persp/Graph", "Persp/Relationship Editor"):
        assert actions["HB_NORTH/" + label] == ("allset.saved_layout", {"name": label}), label
        assert label in four_view.SAVED or label in four_view.WINDOWS, label
    assert "allset.toggle_sel_mode" in actions.values() and "object.editmode_toggle" not in actions.values()


def test_along_loop_keys_run_the_menu_command():
    km = kit.maya_kc().keymaps["Mesh"]
    for key, item in (("PERIOD", "Select/Grow Along Loop"), ("COMMA", "Select/Shrink Along Loop")):
        _kind, idname, props = menu_map.spec(item)
        got = [k for k in km.keymap_items if k.type == key and k.ctrl and k.shift and not k.alt and k.active]
        assert [k.idname for k in got] == [idname], (key, [k.idname for k in got])
        assert {k: getattr(got[0].properties, k) for k in props} == props and got[0].repeat, key


def test_toolkit_extrude_is_the_menu_item():
    assert dict((label, path) for label, path, _icon in mtk.COMPONENTS)["Extrude"] == "Edit Mesh/Extrude"


# --- the saved option values -----------------------------------------------------------------------------------------

def test_extrude_values_from_every_entry():
    entries = {"key": lambda: key("extrude"),
               "menu": lambda: bpy.ops.allset.menu_item(item="Edit Mesh/Extrude", hotkey=True),
               "marking menu": lambda: modal.run_action(bpy.context, menus.SHIFT_FACE.radial["S"][1]),
               "shelf": lambda: modal.run_action(bpy.context, shelf_map.BY_COMMAND["PolyExtrude"][0])}
    for name, run in entries.items():
        for values, want in (({}, 1), ({"divisions": 3, "thickness": 0.5}, 3)):
            ob = cube()
            pick(ob, 'FACE')
            if values:
                with saved_values("extrude", **values):
                    run()
            else:
                run()
            assert params()["divisions"] == want, (name, values, params())
            assert len(bmesh.from_edit_mesh(ob.data).faces) == 6 + 4 * want, (name, values)


def test_extrude_arguments_and_exec_ignore_saved_values():
    with saved_values("extrude", divisions=3):
        pick(cube(), 'FACE')
        assert key("extrude", thickness=0.25) == {'FINISHED'}
        assert params()["divisions"] == 1 and abs(params()["thickness"] - 0.25) < 1e-6, params()
        pick(cube(), 'FACE')
        assert bpy.ops.allset.extrude() == {'FINISHED'}
        assert params()["divisions"] == 1, params()


def test_bevel_values_and_vertex_mode():
    pick(cube(), 'EDGE')
    key("bevel")
    assert params()["segments"] == 1
    counts = []
    for values in (None, {"segments": 3}):      # vertex mode chamfers the vertex, saved values or not
        for run in (lambda: key("bevel"),
                    lambda: bpy.ops.allset.menu_item(item="Edit Mesh/Bevel", hotkey=True)):
            ob = cube()
            pick(ob, 'VERT')
            if values is None:
                run()
            else:
                with saved_values("bevel", **values):
                    run()
            assert tuple(bpy.context.scene.tool_settings.mesh_select_mode) == (True, False, False)
            counts.append(len(bmesh.from_edit_mesh(ob.data).verts))
    assert counts == [10] * 4, counts
    with saved_values("bevel", segments=3):
        pick(cube(), 'EDGE')
        key("bevel")
        assert params()["segments"] == 3, params()
        pick(cube(), 'EDGE')
        key("bevel", segments=2)
        assert params()["segments"] == 2, params()
        pick(cube(), 'EDGE')
        bpy.ops.allset.bevel()
        assert params()["segments"] == 1, params()


def group_two():
    clear()
    bpy.ops.object.empty_add()
    parent = bpy.context.object
    bpy.ops.object.empty_add(location=(4, 0, 0))
    child = bpy.context.object
    child.parent = parent
    return parent, child


def test_group_values():
    for call, saved, want_world in ((True, False, False), (True, True, True), (False, True, False)):
        parent, child = group_two()
        if saved:
            with saved_values("group", group_under="World"):
                res = key("group") if call else bpy.ops.allset.group()
        else:
            res = key("group") if call else bpy.ops.allset.group()
        assert res == {'FINISHED'} and child.parent not in (None, parent), (call, saved)
        assert (child.parent.parent is None) == want_world, (call, saved, child.parent.parent)


def test_duplicate_special_values():
    def copies(call=None, **kw):
        clear()
        bpy.ops.object.empty_add()
        assert (key("duplicate_special", **kw) if call else bpy.ops.allset.duplicate_special(**kw)) == {'FINISHED'}
        return len(bpy.data.objects) - 1
    assert copies('KEY') == 1
    with saved_values("duplicate_special_maya", copies=3):
        assert copies('KEY') == 3
        assert copies('KEY', copies=2) == 2
        assert copies(copies=1) == 1


def test_parent_values():
    """P: Preserve position off keeps the local values."""

    def x(call=None, **kw):
        clear()
        bpy.ops.object.empty_add(location=(1, 0, 0))
        child = bpy.context.object
        bpy.ops.object.empty_add(location=(5, 0, 0))
        parent = bpy.context.object
        child.select_set(True)
        res = key("parent", **kw) if call else bpy.ops.allset.parent(**kw)
        assert res == {'FINISHED'} and child.parent == parent
        bpy.context.view_layer.update()
        return round(child.matrix_world.translation.x, 4)
    kept = x('KEY')
    assert kept == 1.0, kept
    with saved_values("parent", preserve=False):
        assert x('KEY') == 6.0
        assert x('KEY', preserve_position=True) == 1.0
        assert x() == 1.0


def keyed(call=None, **kw):
    """(the parent has keys, the child has keys) after Set Key on the parent."""
    parent, child = group_two()
    child.select_set(False)
    parent.select_set(True)
    bpy.context.view_layer.objects.active = parent
    key("set_key", **kw) if call else bpy.ops.allset.set_key(**kw)
    return tuple(bool(o.animation_data and o.animation_data.action) for o in (parent, child))


def test_set_key_values():
    assert keyed('KEY', global_key=True) == (True, False)
    with saved_values("set_key", hierarchy="Below"):
        assert keyed('KEY', global_key=True) == (True, True)
        assert keyed('KEY', channels='TRANSLATE') == (True, False)
        assert keyed() == (True, False)


def test_set_key_values_leave_the_channel_items_alone():
    """Set Key on Translate / Rotate / Scale and Set Breakdown Key are commands of their own."""
    context = bpy.context
    with saved_values("set_key", hierarchy="Below"):
        assert so.window_for(context, path="Key/Set Key") is not None
        for item in ("Key/Set Key on Translate", "Key/Set Key on Rotate", "Key/Set Key on Scale",
                     "Key/Set Breakdown Key"):
            assert so.window_for(context, menu_map.MAP[item], item) is None, item
        for command in ("SetKeyTranslate", "SetKeyRotate", "SetKeyScale"):
            assert so.window_for(context, shelf_map.BY_COMMAND[command][0]) is None, command
        assert so.window_for(context, shelf_map.BY_COMMAND["SetKey"][0]) is not None
    with saved_values("uv_planar", project_from="Z axis"):
        assert so.window_for(context, menu_map.MAP["UV/Planar"], "UV/Planar") is not None
        item = "UV Editor/Create/Planar"
        assert so.window_for(context, menu_map.MAP[item], item) is not None
        assert so.window_for(context, ("allset.uv_planar", {"axis": 'Y'})) is None


def test_save_scene_values():
    folder = os.path.join(bpy.app.tempdir, "one_rule_save")
    os.makedirs(folder, exist_ok=True)
    clear()
    path = os.path.join(folder, "scene.blend")
    calls = []
    window = next(w for w in ow.WINDOWS if w.key == "save_scene")
    run = window.run
    window.run = lambda context, values: calls.append(values["incremental"]) or run(context, values)
    try:
        bpy.ops.wm.save_as_mainfile(filepath=path)
        os.utime(path, (1, 1))          # a small scene saves within one tick of the file clock
        stamp = os.stat(path).st_mtime_ns
        assert key("save_scene") == {'FINISHED'}
        assert not calls and os.stat(path).st_mtime_ns > stamp and bpy.data.filepath == path
        with saved_values("save_scene", compressed=True):
            bpy.ops.allset.save_scene()
            assert not calls, "a direct run keeps the plain save"
            assert key("save_scene") == {'FINISHED'}
            assert calls == [False], calls
            with open(path, "rb") as f:
                assert f.read(7) != b"BLENDER", "compressed"
    finally:
        window.run = run


def test_repeat_runs_the_saved_values():
    """Repeat Last runs ``execute`` with the operator's own properties: a run with the saved values repeats them."""
    with saved_values("extrude", divisions=3):
        pick(cube(), 'FACE')
        assert bpy.ops.allset.extrude('EXEC_DEFAULT', use_saved=True) == {'FINISHED'}
        assert params()["divisions"] == 3, params()


# --- commands on a whole object -------------------------------------------------------------------------------------

def test_whole_object_items():
    ob = cube()
    assert bpy.ops.allset.menu_whole_mesh(item="Edit Mesh/Chamfer Vertices") == {'FINISHED'}
    assert bpy.context.mode == 'OBJECT' and len(ob.data.vertices) == 24, len(ob.data.vertices)
    for threshold, merged in ((None, False), (1.0, True)):
        ob = cube()
        for v in ob.data.vertices:
            v.co *= 0.25
        if threshold is None:
            bpy.ops.allset.menu_whole_mesh(item="Edit Mesh/Merge")
        else:
            with saved_values("merge", threshold=threshold):
                bpy.ops.allset.menu_whole_mesh(item="Edit Mesh/Merge")
        assert bpy.context.mode == 'OBJECT'
        assert (len(ob.data.vertices) < 8) == merged, (threshold, len(ob.data.vertices))


def test_extrude_on_an_object():
    """The shelf and the Modeling Toolkit extrude a selected object too, like the menu; it ends in
    face mode."""
    counts = set()
    for action in (("item", "Edit Mesh/Extrude"), shelf_map.BY_COMMAND["PolyExtrude"][0]):
        ob = cube()
        modal.run_action(bpy.context, action)
        assert bpy.context.mode == 'EDIT_MESH', action
        bpy.ops.object.mode_set(mode='OBJECT')
        counts.add((len(ob.data.vertices), len(ob.data.polygons)))
    assert len(counts) == 1, counts
