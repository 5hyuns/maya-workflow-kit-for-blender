"""Saved option values, the rest of the entries, like Maya:

- Time Slider right-click > Playblast runs the same playblast as Windows > Playblast, with the saved Playblast
  Options.
- Create > Sets > Set keeps no set name: after the option box named a set, the next plain Create Set (menu, Outliner)
  names set1, set2 ... again.
- Edit Mesh > Duplicate has one set of options, the Duplicate Face Options window; the command itself run plainly
  (a key, a shelf command) takes its saved values like the menu item.
- A key or an editor button that runs a command with an option window takes the window's saved values like the
  menu item (Shift+P Unparent, the Trax Editor's Create Clip button)."""

import contextlib
import types
from importlib import import_module

import bmesh
import bpy

import kit
import test_saved_options_one_rule as so


def _mod(name):
    return import_module(kit.MODULE + "." + name)


ow = _mod("operators.option_windows")
oow = _mod("operators.op_option_windows")
menu_map = _mod("ui.menu_map")


@contextlib.contextmanager
def _stored(key, values):
    old = ow.saved(key)
    ow.store(key, values)
    try:
        yield
    finally:
        ow.store(key, old)


def _in_view3d():
    win, area, region = so._view3d()
    return bpy.context.temp_override(window=win, area=area, region=region)


def _object_mode():
    if bpy.context.active_object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')


def _empty_scene():
    _object_mode()
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)


class _Props:
    def __init__(self, given, rna):
        self._given, self.bl_rna = set(given), rna

    def is_property_set(self, name, ghost=True):
        return name in self._given


class _Invoked:
    """The operator a key or a button invokes (a headless Blender calls no ``invoke`` for ``INVOKE_DEFAULT``):
    ``given`` = the properties the key or button sets, every other one its default."""

    def __init__(self, op_id, given=None):
        group, name = op_id.split(".")
        self._cls = getattr(bpy.types, f"{group.upper()}_OT_{name}")
        self.bl_rna = self._cls.bl_rna
        rna = getattr(getattr(bpy.ops, group), name).get_rna_type()
        self.properties = _Props(given or {}, rna)
        for p in rna.properties:
            if p.identifier != "rna_type":
                default = getattr(p, "default_array", None) if getattr(p, "is_array", False) else None
                setattr(self, p.identifier, default if default is not None else getattr(p, "default", None))
        for k, v in (given or {}).items():
            setattr(self, k, v)

    def report(self, *_args):
        pass

    def execute(self, context):
        return self._cls.execute(self, context)


def invoke(op_id, **given):
    """A key or a plain button on ``op_id``: its ``invoke`` with the properties the key or button gives."""
    op = _Invoked(op_id, given)
    with _in_view3d():
        return op._cls.invoke(op, bpy.context, None)


# --- Time Slider > Playblast -----------------------------------------------------------------------------------------

class _Recorder:
    def __init__(self):
        self.ops = []

    def operator(self, idname, **kw):
        op = types.SimpleNamespace()
        self.ops.append((idname, kw.get("text"), op))
        return op

    def __getattr__(self, name):
        return lambda *a, **k: _Recorder() if name in ("row", "column", "split", "box") else None


def time_slider_playblast_item():
    """The Time Slider menu's Playblast entry: (operator, label, its properties)."""
    rec = _Recorder()
    _mod("ui.time_slider_menu").ALLSET_MT_time_slider.draw(types.SimpleNamespace(layout=rec), bpy.context)
    found = [(idname, text, vars(op)) for idname, text, op in rec.ops if "Playblast" in (text or "")]
    assert len(found) == 1, rec.ops
    return found[0]


def test_time_slider_playblast_is_the_menu_playblast():
    idname, text, props = time_slider_playblast_item()
    assert idname == "allset.menu_item" and text == "Playblast", (idname, text)
    assert menu_map.normalize(menu_map.MAP[props["item"]]) == menu_map.normalize(menu_map.MAP["Windows/Playblast"])


def test_time_slider_playblast_takes_the_saved_options():
    op_id = "allset.playblast"
    _, _, props = time_slider_playblast_item()
    so._clear()
    try:
        with so._recording(op_id):
            with so._window(op_id) as holder:
                holder.view = False
                holder.quality = 40
                so._action('SAVE')
            got, menu = so._click(props["item"]), so._click("Windows/Playblast")
        assert got["view"] is False and got["quality"] == 40, got
        assert got == menu, (got, menu)
    finally:
        so._clear()


# --- Create Set name ---------------------------------------------------------------------------------------------

def _cubes(n):
    _empty_scene()
    obs = []
    for i in range(n):
        bpy.ops.mesh.primitive_cube_add(location=(3 * i, 0, 0))
        bpy.context.active_object.name = f"pCube{i + 1}"
        obs.append(bpy.context.active_object)
    return obs


def _pick(ob):
    for o in bpy.context.view_layer.objects:
        o.select_set(o is ob)
    bpy.context.view_layer.objects.active = ob


def _set_names():
    return sorted(c.name for c in bpy.data.collections if c.name.startswith(("set", "mySet")))


def test_create_set_name_is_not_kept():
    """Create Set Options with Name mySet: Apply makes mySet; the plain menu item then makes set1, then set2 (the
    name field is not kept)."""
    op_id = "allset.create_set"
    so._clear()
    try:
        a, b, c = _cubes(3)
        _pick(a)
        with so._window(op_id) as holder:
            holder.name = "mySet"
            so._action('APPLY')
        assert "name" not in (ow.saved(oow.window_for(op_id).key) or {}), ow.saved(oow.window_for(op_id).key)
        assert _set_names() == ["mySet"], _set_names()
        for ob in (b, c):
            _pick(ob)
            with _in_view3d():
                assert bpy.ops.allset.menu_item(item="Create/Sets/Set") == {'FINISHED'}
        assert _set_names() == ["mySet", "set1", "set2"], _set_names()
        assert oow.plain_values(op_id).get("name") is None
    finally:
        so._clear()
        _empty_scene()


# --- Edit Mesh > Duplicate ----------------------------------------------------------------------------------------

def _face_cube():
    _empty_scene()
    bpy.ops.mesh.primitive_cube_add(size=2.0)
    ob = bpy.context.active_object
    ob.name = "pCube1"
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.context.scene.tool_settings.mesh_select_mode = (False, False, True)
    bm = bmesh.from_edit_mesh(ob.data)
    top = max(bm.faces, key=lambda f: f.calc_center_median().z)
    for f in bm.faces:
        f.select_set(f is top)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data)
    return ob


def _duplicate(entry):
    """(objects, faces of the first mesh) after ``entry`` duplicated the top face of a fresh cube."""
    ob = _face_cube()
    with _in_view3d():
        entry()
    _object_mode()
    return len(bpy.data.objects), len(ob.data.polygons)


def _menu_duplicate():
    assert bpy.ops.allset.menu_item(item="Edit Mesh/Duplicate") == {'FINISHED'}


def _command_duplicate():
    """The command run plainly (a key or a shelf command reaches its ``invoke``)."""
    assert invoke("allset.duplicate_face") == {'FINISHED'}


def test_duplicate_has_one_option_window():
    assert oow.window_for("allset.duplicate_face") is None
    assert ow.find_path("Edit Mesh/Duplicate") is ow.find(("v3d", "allset.duplicate_face", {}))


def test_duplicate_command_takes_the_saved_options():
    try:
        for values in ({"separate": False, "offset": 0.0}, {"separate": True, "offset": 0.0}):
            with _stored("duplicate_face", values):
                menu, command = _duplicate(_menu_duplicate), _duplicate(_command_duplicate)
            assert menu == command, (values, menu, command)
            # Separate off: the copy stays in the mesh; on: the copied face is taken out as a piece of its own
            assert (menu == (1, 7)) if not values["separate"] else (menu[0] > 1 and menu[1] == 6), (values, menu)
    finally:
        _empty_scene()


# --- keys and buttons of commands with an option window -------------------------------------------------------

def _parented():
    _empty_scene()
    bpy.ops.object.empty_add(location=(5, 0, 0))
    parent = bpy.context.active_object
    parent.name = "group1"
    parent.scale = (2, 2, 2)
    bpy.ops.mesh.primitive_cube_add(location=(0, 0, 0))
    child = bpy.context.active_object
    child.name = "pCube1"
    child.parent = parent
    child.matrix_parent_inverse.identity()
    child.location = (1, 0, 0)
    bpy.context.view_layer.update()
    _pick(child)
    return child


def _unparent(entry):
    child = _parented()
    with _in_view3d():
        entry()
    bpy.context.view_layer.update()
    return tuple(round(v, 4) for v in child.matrix_world.translation)


def test_shift_p_takes_the_saved_unparent_options():
    try:
        for preserve in (False, True):
            with _stored("unparent", {"preserve": preserve}):
                menu = _unparent(lambda: bpy.ops.allset.menu_item(item="Edit/Unparent"))
                key = _unparent(lambda: invoke("allset.unparent"))
            assert menu == key, (preserve, menu, key)
            assert menu == ((7.0, 0.0, 0.0) if preserve else (1.0, 0.0, 0.0)), (preserve, menu)
    finally:
        _empty_scene()


@contextlib.contextmanager
def _clips():
    """Records the clip name each Create Clip run asks for (the scene has no keys to make a clip of)."""
    tc = _mod("operators.trax_clips")
    real, names = tc.create_clip, []

    def record(context, name, *args):
        names.append(name)
        raise RuntimeError("no keys")
    tc.create_clip = record
    try:
        yield names
    finally:
        tc.create_clip = real


def test_trax_create_clip_button_takes_the_saved_options():
    values = {**ow.current("create_clip"), "name": "walk"}
    with _stored("create_clip", values), _clips() as names:
        bpy.ops.allset.menu_item(item="Trax Editor/Create/Animation Clip")
        invoke("allset.trax_create_clip")       # the Trax Editor's Create Clip button
    assert names == ["walk", "walk"], names
    with _clips() as names:
        invoke("allset.trax_create_clip", clip_name="run")      # given by the caller: kept
    assert names == ["run"], names


# --- every key on a command with an option window ------------------------------------------------------------

# kit key operators of an option window's command that read the saved values themselves (not through
# operators/saved_options), or that run another command than the window's
OWN = {
    "allset.create_reference": "reads the Reference Options itself before its file browser opens",
    "allset.uv_unfold": "its empty options = the saved Unfold Options",
    "allset.uv_layout": "its empty options = the saved Layout Options",
    "allset.visibility": "its SAVED behaviour = the saved Toggle Show/Hide options",
    "allset.new_maya_scene": "first_start.new_maya_scene reads the saved New Scene Options",
    "allset.delete_history": "the key deletes all history; the window is Non-Deformer History's",
}


def _window_ops():
    """operator id -> option window keys, for every window a plain run takes the saved values of."""
    out = {}
    for w in ow.WINDOWS:
        if not w.click_saved:
            continue
        ops = {w.match[0]} if w.match else set()
        for path in w.paths:
            try:
                spec = menu_map.normalize(menu_map.MAP.get(path))
            except (TypeError, ValueError, IndexError, KeyError):
                continue
            if spec is not None and spec[0] in ("op", "v3d"):
                ops.add(spec[1])
        for op in ops:
            out.setdefault(op, []).append(w.key)
    return out


def test_every_key_takes_the_saved_options():
    ops = _window_ops()
    keyed = {k.idname for km in kit.maya_kc().keymaps for k in km.keymap_items if k.idname in ops}
    assert {"allset.unparent", "allset.group", "allset.parent"} <= keyed, keyed
    bad = []
    for op_id in sorted(keyed - set(OWN)):
        group, name = op_id.split(".")
        cls = getattr(bpy.types, f"{group.upper()}_OT_{name}")
        if "use_saved" not in getattr(cls, "__annotations__", {}):
            bad.append((op_id, ops[op_id]))
    assert not bad, bad
    assert set(OWN) <= keyed, set(OWN) - keyed
