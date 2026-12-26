"""One rule for "a hidden parent hides what is below it" (Maya), and where it stops:
- a parent hidden in the kit hides its children through every entry (the Hide menu item, the h key's operator, the
  Channel Box Visibility, the Outliner's eye, the script command setAttr), the children's own Visibility
  stays on, and showing the parent shows them again;
- a scene made in Blender whose parent is hidden already (a helper above lights and meshes) keeps its children
  visible when Maya mode is turned on, when the file is opened and when it is appended; the file's objects carry no
  kit mark then. Hiding that parent in the kit hides the children from then on;
- a file saved with a parent hidden in the kit still hides the children when it is opened again, also a file saved by
  an earlier version (its children carry the parent mark).
"""

import os
from importlib import import_module
from types import SimpleNamespace

import bpy

import kit

dag = import_module(kit.MODULE + ".operators.dag")
switch = import_module(kit.MODULE + ".switch")
cb_values = import_module(kit.MODULE + ".ui.cb_values")
tree_edit = import_module(kit.MODULE + ".ui.outliner_tree_edit")
cmds = import_module(kit.MODULE + ".command_line.cmds_shim")

TMP = os.path.join(os.environ.get("ALLSET_TEST_TMP", bpy.app.tempdir), "hidden_parent")
CHILDREN = ("keyLight", "pCube1", "pCube2")


def _fresh():
    if bpy.context.object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for coll in (bpy.data.meshes, bpy.data.lights):
        for d in list(coll):
            coll.remove(d)


def _build(hidden):
    """rig (an Empty) > keyLight (a light), pCube1 > pCube2; ``hidden`` = the rig's Visibility is off from the
    start."""
    _fresh()
    link = bpy.context.scene.collection.objects.link
    rig = bpy.data.objects.new("rig", None)
    light = bpy.data.objects.new("keyLight", bpy.data.lights.new("keyLightShape", 'POINT'))
    c1 = bpy.data.objects.new("pCube1", bpy.data.meshes.new("pCubeShape1"))
    c2 = bpy.data.objects.new("pCube2", bpy.data.meshes.new("pCubeShape2"))
    for ob in (rig, light, c1, c2):
        link(ob)
    light.parent = c1.parent = rig
    c2.parent = c1
    rig.hide_viewport = hidden
    bpy.context.view_layer.update()
    return rig


def _upd():
    bpy.context.view_layer.update()
    dag.sync()


def _shown():
    """Names of the rig's children the view shows."""
    return tuple(n for n in CHILDREN if bpy.data.objects[n].visible_get())


def _marks():
    return sorted((o.name, k) for o in bpy.data.objects for k in o.keys() if k.startswith("allset_"))


def _own_visibility_on():
    return all(not bpy.data.objects[n].hide_viewport for n in CHILDREN)


def _pick(ob):
    for o in bpy.context.scene.objects:
        try:
            o.select_set(o == ob)
        except RuntimeError:
            pass
    bpy.context.view_layer.objects.active = ob


def _menu_hide(rig):
    _pick(rig)
    assert bpy.ops.allset.menu_item(item="Display/Hide/Hide Selection") == {'FINISHED'}


def _key_hide(rig):
    _pick(rig)
    assert bpy.ops.allset.visibility(action='TOGGLE') == {'FINISHED'}


def _row(rig):
    return SimpleNamespace(kind='OBJECT', ob=rig.name, sub="", label=rig.name)


HIDE = {
    "menu Display > Hide > Hide Selection": _menu_hide,
    "h (Toggle Visibility)": _key_hide,
    "Channel Box Visibility off": lambda rig: cb_values.set_value(rig, "v", False),
    "Outliner eye": lambda rig: tree_edit.set_column(bpy.context, _row(rig), 'EYE', False),
    "script setAttr visibility 0": lambda rig: cmds.setAttr(rig.name + ".visibility", 0),
}
SHOW = {
    "Channel Box Visibility on": lambda rig: cb_values.set_value(rig, "v", True),
    "Outliner eye": lambda rig: tree_edit.set_column(bpy.context, _row(rig), 'EYE', True),
    "script setAttr visibility 1": lambda rig: cmds.setAttr(rig.name + ".visibility", 1),
}


def test_a_parent_hidden_in_the_kit_hides_its_children_by_every_entry():
    got = {}
    for name, hide in HIDE.items():
        rig = _build(False)
        _upd()
        assert _shown() == CHILDREN, (name, _shown())
        hide(rig)
        _upd()
        got[name] = (rig.hide_viewport, _shown(), _own_visibility_on())
    assert all(v == (True, (), True) for v in got.values()), got
    for name, show in SHOW.items():
        rig = _build(False)
        _upd()
        cb_values.set_value(rig, "v", False)
        _upd()
        assert _shown() == (), name
        show(rig)
        _upd()
        assert (rig.hide_viewport, _shown()) == (False, CHILDREN), (name, rig.hide_viewport, _shown())
        assert _marks() == [] or all(k not in (dag.MARK, dag.VIS_OFF) for _n, k in _marks()), (name, _marks())


def _blender_file(name):
    """A file saved with Maya mode off: the rig hidden in Blender, its children shown."""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    switch.set_mode(False, layout=False)
    try:
        _build(True)
        assert _shown() == CHILDREN and _marks() == [], (_shown(), _marks())
        bpy.ops.wm.save_as_mainfile(filepath=path, check_existing=False, copy=True)
    finally:
        pass
    return path


def test_a_scene_made_in_blender_keeps_its_children_shown():
    path = _blender_file("blender_made.blend")
    try:
        # Maya mode turned on over the open scene
        switch.set_mode(True, layout=False)
        _upd()
        assert _shown() == CHILDREN and _marks() == [], ("mode on", _shown(), _marks())
        # the file opened with Maya mode on
        bpy.ops.wm.open_mainfile(filepath=path, load_ui=False)
        _upd()
        rig = bpy.data.objects["rig"]
        assert rig.hide_viewport and _shown() == CHILDREN and _marks() == [], ("open", _shown(), _marks())
        # an edit somewhere else (a new object, a move) changes nothing
        other = bpy.data.objects.new("pCube3", bpy.data.meshes.new("pCubeShape3"))
        bpy.context.scene.collection.objects.link(other)
        bpy.data.objects["pCube1"].location.x = 2.0
        _upd()
        assert _shown() == CHILDREN and _marks() == [], ("edit", _shown(), _marks())
        # an undo and a redo
        bpy.ops.ed.undo_push(message="before")
        bpy.data.objects["pCube1"].location.x = 5.0
        bpy.ops.ed.undo_push(message="move")
        bpy.ops.ed.undo()
        _upd()
        assert bpy.data.objects["rig"].hide_viewport and _shown() == CHILDREN and _marks() == [], (
            "undo", _shown(), _marks())
        bpy.ops.ed.redo()
        _upd()
        assert _shown() == CHILDREN and _marks() == [], ("redo", _shown(), _marks())
        # Maya mode off and on again
        switch.set_mode(False, layout=False)
        switch.set_mode(True, layout=False)
        _upd()
        assert _shown() == CHILDREN and _marks() == [], ("off / on", _shown(), _marks())
        # shown and hidden again in the kit: now the kit's rule applies
        rig = bpy.data.objects["rig"]
        cb_values.set_value(rig, "v", True)
        _upd()
        assert _shown() == CHILDREN
        _pick(rig)
        assert bpy.ops.allset.visibility(action='HIDE') == {'FINISHED'}
        _upd()
        assert rig.hide_viewport and _shown() == (), _shown()
        assert bpy.ops.allset.visibility(action='SHOW_LAST') == {'FINISHED'}
        _upd()
        assert _shown() == CHILDREN, _shown()
    finally:
        switch.set_mode(True, layout=False)
        _fresh()


def test_hide_on_a_parent_hidden_in_blender_applies_the_rule():
    path = _blender_file("blender_made_hide.blend")
    try:
        switch.set_mode(True, layout=False)
        bpy.ops.wm.open_mainfile(filepath=path, load_ui=False)
        _upd()
        rig = bpy.data.objects["rig"]
        assert _shown() == CHILDREN
        cmds.setAttr("rig.visibility", 0)        # already off: the write makes it the kit's
        _upd()
        assert rig.hide_viewport and _shown() == (), _shown()
        cmds.setAttr("rig.visibility", 1)
        _upd()
        assert _shown() == CHILDREN, _shown()
    finally:
        switch.set_mode(True, layout=False)
        _fresh()


def test_appended_objects_hidden_in_their_file_keep_their_children_shown():
    path = _blender_file("blender_made_append.blend")
    try:
        switch.set_mode(True, layout=False)
        _fresh()
        _upd()
        with bpy.data.libraries.load(path, link=False) as (src, dst):
            dst.objects = list(src.objects)
        for ob in dst.objects:
            bpy.context.scene.collection.objects.link(ob)
        dag.note_found(dst.objects)              # what the append handler does with the objects that arrived
        _upd()
        assert bpy.data.objects["rig"].hide_viewport and _shown() == CHILDREN and _marks() == [], (_shown(), _marks())
        _fresh()
        # File > Append (Blender shows the appended rig itself)
        assert dag._on_import in bpy.app.handlers.blend_import_post
        bpy.ops.wm.append(directory=os.path.join(path, "Object") + os.sep,
                          files=[{"name": n} for n in ("rig",) + CHILDREN], link=False)
        _upd()
        assert _shown() == CHILDREN and _marks() == [], (_shown(), _marks())
    finally:
        _fresh()


def test_a_file_saved_with_a_parent_hidden_in_the_kit_still_hides_the_children():
    os.makedirs(TMP, exist_ok=True)
    try:
        # this version: the parent carries the kit's mark
        rig = _build(False)
        _upd()
        cb_values.set_value(rig, "v", False)
        _upd()
        assert _shown() == () and rig.get(dag.VIS_OFF) == 1
        path = os.path.join(TMP, "kit_made.blend")
        bpy.ops.wm.save_as_mainfile(filepath=path, check_existing=False, copy=True)
        bpy.ops.wm.open_mainfile(filepath=path, load_ui=False)
        _upd()
        rig = bpy.data.objects["rig"]
        assert rig.hide_viewport and _shown() == () and _own_visibility_on(), _shown()
        cb_values.set_value(rig, "v", True)
        _upd()
        assert _shown() == CHILDREN and dag.VIS_OFF not in rig, (_shown(), _marks())
        # an earlier version: only the children carry the parent mark
        cb_values.set_value(rig, "v", False)
        _upd()
        del rig[dag.VIS_OFF]
        assert all(bpy.data.objects[n].get(dag.MARK) == dag.BY_PARENT for n in CHILDREN), _marks()
        path = os.path.join(TMP, "kit_made_earlier.blend")
        bpy.ops.wm.save_as_mainfile(filepath=path, check_existing=False, copy=True)
        bpy.ops.wm.open_mainfile(filepath=path, load_ui=False)
        _upd()
        rig = bpy.data.objects["rig"]
        assert rig.hide_viewport and _shown() == () and rig.get(dag.VIS_OFF) == 1, (_shown(), _marks())
    finally:
        _fresh()
