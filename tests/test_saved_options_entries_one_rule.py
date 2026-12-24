"""A command with options of its own runs with its option window's values from every entry, like Maya: a key or a
button in an editor (the Pose Editor's Create Pose Interpolator, the Outliner's Create Set) runs the command's
``invoke``, and that takes the saved values (else the factory ones) like the plain menu item, never the values Blender
kept from the command's last run.

Blender's key and button runs fill every option the caller didn't give with the command's last values without marking
them set; a headless Blender can't press a key, so ``_Invoked`` stands in for that operator and the command's own
``invoke`` runs on it (tests/gui/gui_saved_options_entries.py presses a real key)."""

import contextlib
from importlib import import_module
from types import SimpleNamespace

import bpy

import kit
import test_saved_options_one_rule as so


def _mod(name):
    return import_module(kit.MODULE + "." + name)


oow = _mod("operators.op_option_windows")

# the commands of test_saved_options_one_rule plus Playblast, whose ``invoke`` only opened the option box before
# (Create Set's one option, the set name, is never kept: test_outliner_create_set_runs_like_the_menu_item)
COMMANDS = so.COMMANDS + [
    ("allset.playblast", "Windows/Playblast", "view", False),
]


def _fields(op_id):
    return [f.name for f in oow.window_for(op_id).fields]


class _Props:
    def __init__(self, given):
        self._given = set(given)

    def is_property_set(self, name, ghost=True):
        return name in self._given


class _Invoked:
    """The operator a key or a button invokes: ``given`` = the properties the key or button sets, every other option
    holds ``last`` (Blender's value from the last run, not marked set)."""

    def __init__(self, op_id, last, given):
        self._op_id = op_id
        self.bl_rna = so._cls(op_id).bl_rna
        self.properties = _Props(given)
        self.option_box = False
        self.ran = None
        factory = oow.window_for(op_id).defaults()
        for name in _fields(op_id):
            setattr(self, name, given.get(name, last.get(name, factory[name])))

    def execute(self, context):
        self.ran = {n: getattr(self, n) for n in _fields(self._op_id)}
        return {'FINISHED'}


def _invoke(op_id, last=None, given=None):
    """The values the command's ``invoke`` ran with (from a key or a button)."""
    op = _Invoked(op_id, last or {}, given or {})
    win, area, region = so._view3d()
    with bpy.context.temp_override(window=win, area=area, region=region):
        res = so._cls(op_id).invoke(op, bpy.context, None)
    assert res == {'FINISHED'} and op.ran is not None, (op_id, res)
    return op.ran


def _save(op_id, name, value):
    so._clear()
    with so._window(op_id) as holder:
        setattr(holder, name, value)
        so._action('SAVE')


def _menu(op_id, path):
    with so._recording(op_id):
        return so._click(path)


def _differs(a, b):
    return [k for k in a if not so._same(a[k], b[k])]


def test_nothing_saved_a_key_runs_with_the_factory_values():
    """After Reset Settings (or with nothing saved) the key or button runs like the menu item: the factory values,
    not the ones Blender kept from the last run."""
    bad = []
    for op_id, path, name, value in COMMANDS:
        so._clear()
        got = _invoke(op_id, last={name: value})
        menu = _menu(op_id, path)
        if _differs(got, menu) or so._same(got[name], value):
            bad.append((op_id, got, menu))
    assert not bad, bad


def test_saved_values_a_key_runs_with_them():
    bad = []
    for op_id, path, name, value in COMMANDS:
        _save(op_id, name, value)
        got = _invoke(op_id, last={name: so._factory(op_id, name)})
        menu = _menu(op_id, path)
        if not so._same(got[name], value) or _differs(got, menu):
            bad.append((op_id, got, menu))
    so._clear()
    assert not bad, bad


def test_what_the_key_gives_wins():
    """A key or button that sets an option itself keeps it (like a menu item with arguments)."""
    bad = []
    for op_id, path, name, value in COMMANDS:
        so._clear()
        got = _invoke(op_id, given={name: value})
        if not so._same(got[name], value):
            bad.append((op_id, got))
    assert not bad, bad


class _Button(SimpleNamespace):
    pass


class _Layout:
    """Records the operator buttons a draw function makes and the properties it sets on them."""

    def __init__(self, out):
        self._out = out

    def operator(self, idname, **_kw):
        button = _Button()
        self._out.append((idname, button))
        return button

    def __getattr__(self, name):
        return lambda *a, **k: _Layout(self._out)


def _buttons(draw, *args):
    out = []
    draw(_Layout(out), *args)
    return out


def _button(buttons, op_id):
    found = [vars(b) for idname, b in buttons if idname == op_id]
    assert len(found) == 1, (op_id, buttons)
    return found[0]


@contextlib.contextmanager
def _saved(op_id, name, value):
    _save(op_id, name, value)
    try:
        yield
    finally:
        so._clear()


def pose_editor_button(state=None):
    """Pose Editor > Create Pose Interpolator: the values it runs with."""
    given = _button(_buttons(_mod("ui.pose_editor").draw_toolbar, bpy.context), "allset.pose_interpolator_create")
    return _invoke("allset.pose_interpolator_create", last={"twist_axis": "Y"}, given=given)


def outliner_create_set_button(state=None):
    """Outliner > Sets > Create Set: the values it runs with."""
    menu = _mod("ui.outliner_tree_edit").ALLSET_MT_outliner_tree_sets
    given = _button(_buttons(lambda layout: menu.draw(SimpleNamespace(layout=layout), bpy.context)),
                    "allset.create_set")
    return _invoke("allset.create_set", given=given)


def test_pose_editor_button_runs_like_the_menu_item():
    op_id, path = "allset.pose_interpolator_create", "Deform/Pose Space Deformation/Create Pose Interpolator"
    with _saved(op_id, "twist_axis", "Z"):
        got, menu = pose_editor_button(), _menu(op_id, path)
        assert got["twist_axis"] == "Z" and not _differs(got, menu), (got, menu)
    got, menu = pose_editor_button(), _menu(op_id, path)
    assert got["twist_axis"] == "X" and not _differs(got, menu), (got, menu)


def test_outliner_create_set_runs_like_the_menu_item():
    op_id, path = "allset.create_set", "Create/Sets/Set"
    with _saved(op_id, "name", "mySet"):
        # like Maya: a set name typed in the option box is not kept, the next set is named set1, set2 ... again
        got, menu = outliner_create_set_button(), _menu(op_id, path)
        assert got["name"] == "" and not _differs(got, menu), (got, menu)
