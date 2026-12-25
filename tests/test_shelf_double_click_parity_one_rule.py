"""Shelf button clicks like Maya: a button with a double-click command runs its command RUN_DELAY_S after
the click; a second click before then drops that run and opens only the option box, a second click after it opens
the option box beside the run. A button without a double-click command runs at once and a double-click runs it
twice. Set Driven Key's double-click runs the command itself. One owner: ``shelf_run.ALLSET_OT_shelf_button.invoke``
(every shelf entry: the shelf row, the tool header strip, the shelf button menu)."""

from importlib import import_module
from types import SimpleNamespace

import bpy

import kit

shelf = import_module(kit.MODULE + ".ui.shelf")
shelf_run = import_module(kit.MODULE + ".ui.shelf_run")
shelf_map = import_module(kit.MODULE + ".ui.shelf_map")
shelf_data = import_module(kit.MODULE + ".ui.shelf_data")
shelf_store = import_module(kit.MODULE + ".ui.shelf_store")
menu_sets = import_module(kit.MODULE + ".ui.menu_sets")


def _fresh():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    shelf._last_click.clear()
    shelf.cancel_pending()


def _index(shelf_id, label):
    return next(i for i, lab, _a, _ic in shelf.all_buttons(shelf_id) if lab == label)


class _Ops:
    """Stands in for ``bpy`` inside ui/shelf_run.py: records option boxes and undo, passes the rest through."""

    def __init__(self, log):
        outer = self
        self.log = log

        class Allset:
            def __getattr__(self, name):
                if name == "menu_option_box":
                    return lambda *a, **k: outer.log.append(("option_box", k.get("item"))) or {'FINISHED'}
                return getattr(bpy.ops.allset, name)

        class Ed:
            def undo(self):
                outer.log.append(("undo",))
                return {'FINISHED'}

        self.ops = SimpleNamespace(allset=Allset(), ed=Ed())

    def __getattr__(self, name):
        return getattr(bpy, name)


def _click(shelf_id, index, value='PRESS', ctrl=False):
    """ALLSET_OT_shelf_button.invoke as a click on the button calls it (background ops run execute, not invoke)."""
    op = SimpleNamespace(shelf=shelf_id, index=index, option=False, double=False)
    op.report = lambda *a: None
    op.execute = lambda ctx: shelf.ALLSET_OT_shelf_button.execute(op, ctx)
    op._run_menu = lambda ctx, b: shelf.ALLSET_OT_shelf_button._run_menu(op, ctx, b)
    op._run_user_action = lambda ctx, b: shelf.ALLSET_OT_shelf_button._run_user_action(op, ctx, b)
    ev = SimpleNamespace(value=value, ctrl=ctrl, type='LEFTMOUSE')
    return shelf.ALLSET_OT_shelf_button.invoke(op, bpy.context, ev)


def _after_delay(shelf_id, index):
    """The timer firing RUN_DELAY_S after the click (headless Blender runs no timers)."""
    key = (shelf_id, index)
    assert key in shelf._pending, "the click's run waits"
    shelf._pending[key]()
    assert key not in shelf._pending


def _logged(fn):
    log = []
    saved = shelf_run.bpy
    shelf_run.bpy = _Ops(log)
    try:
        fn()
    finally:
        shelf_run.bpy = saved
    return log


def _meshes():
    return [o for o in bpy.data.objects if o.type == 'MESH']


def test_the_run_delay():
    assert shelf.RUN_DELAY_S == 0.25


def test_single_click_runs_after_the_delay():
    _fresh()
    i = _index("Polygons", "Polygon Cube")
    assert _click("Polygons", i) == {'FINISHED'}
    assert not _meshes(), "nothing at the click"
    _after_delay("Polygons", i)
    assert len(_meshes()) == 1


def test_quick_double_click_opens_the_box_only():
    _fresh()
    i = _index("Polygons", "Polygon Cube")
    log = _logged(lambda: (_click("Polygons", i), _click("Polygons", i)))
    assert not shelf._pending
    assert not _meshes(), [o.name for o in _meshes()]
    assert log == [("option_box", "Create/Polygon Primitives/Cube")], log


def test_quick_double_click_on_a_redo_box_takes_nothing_back():
    """A run + Adjust Last Operation box: the first click never ran, so nothing is undone."""
    _fresh()
    bpy.ops.mesh.primitive_cube_add()
    sid, i = next((t[0], i) for t in shelf_data.SHELVES for i, label, action, _ic in shelf.all_buttons(t[0])
                  if action is not None and shelf.double_click_kind(t[0], i) == "options"
                  and menu_sets.option_kind(shelf.menu_path_of(t[0], label, action) or "") == "redo")
    log = _logged(lambda: (_click(sid, i), _click(sid, i)))
    assert not shelf._pending
    assert ("undo",) not in log, log
    assert [e[0] for e in log] == ["option_box"], log


def test_double_click_after_the_run_keeps_it_and_opens_the_box():
    _fresh()
    i = _index("Polygons", "Polygon Cube")

    def clicks():
        _click("Polygons", i)
        _after_delay("Polygons", i)
        _click("Polygons", i)           # still within the double-click time
    log = _logged(clicks)
    assert len(_meshes()) == 1
    assert log == [("option_box", "Create/Polygon Primitives/Cube")], log    # the window kind: no undo


def test_button_without_a_double_click_command_runs_at_once_and_twice():
    _fresh()
    i = _index("Rigging", "Create Locator")
    assert shelf.double_click_kind("Rigging", i) is None
    _click("Rigging", i)
    assert not shelf._pending
    assert len([o for o in bpy.data.objects if o.type == 'EMPTY']) == 1
    _click("Rigging", i)                # a double-click: the command again, no option box
    assert len([o for o in bpy.data.objects if o.type == 'EMPTY']) == 2


def test_ctrl_click_opens_the_box_at_once():
    _fresh()
    i = _index("Polygons", "Polygon Cube")
    log = _logged(lambda: _click("Polygons", i, ctrl=True))
    assert not shelf._pending and not _meshes()
    assert log == [("option_box", "Create/Polygon Primitives/Cube")], log


def test_set_driven_key_double_click_runs_the_command():
    _fresh()
    i = _index("Rigging", "Set Driven Key")
    assert shelf.double_click_kind("Rigging", i) == "run"
    st = bpy.context.window_manager.allset_sdk
    st.open = False
    log = _logged(lambda: (_click("Rigging", i), _click("Rigging", i)))
    assert not shelf._pending
    assert log == [] and st.open, log
    bpy.ops.allset.sdk_close()


def test_python_buttons_have_no_double_click_command():
    _fresh()
    data = shelf.user_data()
    code = "import bpy\nbpy.data.objects.new('scripted', None)\nbpy.context.scene.collection.objects.link(" \
           "bpy.data.objects[-1])"
    data["shelves"].append({"name": "DC", "buttons": [
        {"label": "Script", "script": code},
        {"label": "Typed", "type": "action", "action": {"type": "python", "code": code}},
        {"label": "Cube", "type": "action", "action": {"type": "operator", "id": "mesh.primitive_cube_add",
                                                       "properties": {}}}]})
    try:
        sid = "USER:DC"
        for label in ("Script", "Typed"):
            for ob in list(bpy.data.objects):
                bpy.data.objects.remove(ob)
            idx = shelf_store.button_index(sid, label)
            assert shelf.double_click_kind(sid, idx) is None, label
            _click(sid, idx)
            assert len(bpy.data.objects) == 1, (label, "runs at once")
            _click(sid, idx)
            assert len(bpy.data.objects) == 2, (label, "a double-click runs it twice")
            shelf._last_click.clear()
        assert shelf.double_click_kind(sid, shelf_store.button_index(sid, "Cube")) == "options"
    finally:
        data["shelves"].pop()


def test_no_double_click_table_names_real_buttons():
    tabs = {t[0]: [b[0] for b in t[2]] for t in shelf_data.SHELVES}
    for sid, labels in shelf_map.NO_DOUBLE_CLICK.items():
        for label in labels:
            assert label in tabs[sid], (sid, label)
    for sid, index in shelf_map.NO_DOUBLE_CLICK_AT:
        assert tabs[sid][index] == "Delete Cache", (sid, index)
    assert tabs["FXCaching"].count("Delete Cache") == 2
    first = tabs["FXCaching"].index("Delete Cache")
    assert shelf_map.double_click("FXCaching", first, "Delete Cache") == "options"


def test_tooltip_names_the_double_click_only_where_there_is_one():
    tip = shelf.button_tooltip("Polygons", "Polygon Cube", True)
    assert "Double-click" in tip, tip
    tip = shelf.button_tooltip("Polygons", "Center Pivot", True)
    assert "Double-click" not in tip and "Ctrl+click" in tip, tip
