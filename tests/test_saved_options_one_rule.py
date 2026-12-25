"""A command with options of its own (an option box that opens its own option window) keeps one set of saved option
values, like Maya: the window's Apply, its command button, Save Settings and the option box dialog's button store
them; Reset Settings brings back the factory values; a plain click of the menu item (and its marking menu entry)
runs with what is stored. The command's ``execute`` is wrapped so each run reports the values it ran with."""

import contextlib
import json
from importlib import import_module

import bpy

import kit


def _mod(name):
    return import_module(kit.MODULE + "." + name)


ow = _mod("operators.option_windows")
oow = _mod("operators.op_option_windows")
editor = _mod("ui.option_editor")
modal = _mod("marking.modal")
menus = _mod("marking.menus")

# operator, its menu item, an option and a value other than its factory one
COMMANDS = [
    ("allset.orient_joint", "Skeleton/Orient Joint", "world", "X+"),
    ("allset.mirror_joints", "Skeleton/Mirror Joints", "plane", "YZ"),
    ("allset.connect_joint", "Skeleton/Connect Joint", "mode", "PARENT"),
    ("allset.prune_small_weights", "Skin/Prune Small Weights", "below", 0.25),
    ("allset.shape_add_inbetween", "Shape Editor/Create/Add In-Between Target", "weight", 0.25),
    ("allset.shape_add_combination", "Shape Editor/Create/Add Combination Target", "method", "LOWEST"),
    ("allset.mirror", "Mesh/Mirror", "axis", "Y"),
    ("allset.pose_interpolator_create", "Deform/Pose Space Deformation/Create Pose Interpolator", "twist_axis", "Z"),
    ("allset.soften_harden", "Mesh Display/Soften/Harden Edges", "angle", 60.0),
    ("allset.transfer_attributes", "Mesh/Transfer Attributes", "positions", "ON"),
]

_runs = []


def _cls(op_id):
    mod, name = op_id.split(".")
    return getattr(bpy.types, f"{mod.upper()}_OT_{name}")


@contextlib.contextmanager
def _recording(op_id):
    """Every run of ``op_id`` appends the option values it ran with (in place of the command's own ``execute``: the
    scene is empty)."""
    cls = _cls(op_id)
    real_exec, real_poll = cls.execute, cls.__dict__.get("poll")
    names = [f.name for f in oow.window_for(op_id).fields]

    def execute(self, context):
        _runs.append({n: getattr(self, n) for n in names})
        return {'FINISHED'}
    cls.execute = execute
    cls.poll = classmethod(lambda c, context: True)
    try:
        yield
    finally:
        cls.execute = real_exec
        if real_poll is not None:
            cls.poll = real_poll
        else:
            del cls.poll


def _view3d():
    win = bpy.context.window_manager.windows[0]
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return win, area, region


@contextlib.contextmanager
def _window(op_id):
    """The command's option window, open over the 3D View (the session the floating window has)."""
    spec = oow.window_for(op_id)
    win, area, region = _view3d()
    editor.prepare(spec.key)
    editor._sessions[win.as_pointer()] = dict(key=spec.key, window=win.as_pointer(), area=area.as_pointer(),
                                              area_type=area.type)
    try:
        with bpy.context.temp_override(window=win, area=area, region=region):
            yield editor.owner(bpy.context.window_manager, spec.key)
    finally:
        editor._sessions.pop(win.as_pointer(), None)


def _action(name):
    win, area, region = _view3d()
    with bpy.context.temp_override(window=win, area=area, region=region):
        assert bpy.ops.allset.option_editor_action(action=name) == {'FINISHED'}, name


def _click(path):
    """The plain menu item click: the value its command ran with."""
    _runs.clear()
    win, area, region = _view3d()
    with bpy.context.temp_override(window=win, area=area, region=region):
        bpy.ops.allset.menu_item(item=path)
    assert len(_runs) == 1, (path, _runs)
    return _runs[0]


def _factory(op_id, name):
    return next(f.default for f in oow.window_for(op_id).fields if f.name == name)


def _clear():
    _mod("preferences").get().option_settings = ""


def _same(a, b):
    return abs(a - b) < 1e-6 if isinstance(a, float) else a == b


def test_every_command_has_its_window():
    for op_id, path, name, value in COMMANDS:
        spec = oow.window_for(op_id)
        assert spec is not None, op_id
        assert name in {f.name for f in spec.fields}, (op_id, name)
        assert not _same(_factory(op_id, name), value), (op_id, name)
        assert path in _mod("ui.menu_map").MAP, path


def test_save_settings_then_plain_click():
    bad = []
    for op_id, path, name, value in COMMANDS:
        _clear()
        with _recording(op_id):
            with _window(op_id) as holder:
                setattr(holder, name, value)
                _action('SAVE')
            got = _click(path)[name]
            if not _same(got, value):
                bad.append((op_id, "Save Settings", got, value))
    assert not bad, bad


def test_apply_then_plain_click():
    bad = []
    for op_id, path, name, value in COMMANDS:
        _clear()
        with _recording(op_id):
            with _window(op_id) as holder:
                setattr(holder, name, value)
                _runs.clear()
                _action('APPLY')
                assert _runs and _same(_runs[-1][name], value), (op_id, _runs)
            got = _click(path)[name]
            if not _same(got, value):
                bad.append((op_id, "Apply", got, value))
    assert not bad, bad


def test_command_button_then_plain_click():
    bad = []
    for op_id, path, name, value in COMMANDS:
        _clear()
        with _recording(op_id):
            with _window(op_id) as holder:
                setattr(holder, name, value)
                _action('RUN')
            got = _click(path)[name]
            if not _same(got, value):
                bad.append((op_id, "command button", got, value))
    assert not bad, bad


def test_option_box_dialog_then_plain_click():
    """Where no floating window opens: the option box dialog's button runs the command with option_box on (the
    command's own execute: it keeps the values even where it has nothing to work on)."""
    bad = []
    for op_id, path, name, value in COMMANDS:
        _clear()
        mod, op = op_id.split(".")
        cls = _cls(op_id)
        real_poll = cls.__dict__.get("poll")
        cls.poll = classmethod(lambda c, context: True)
        try:
            getattr(getattr(bpy.ops, mod), op)('EXEC_DEFAULT', option_box=True, **{name: value})
        except RuntimeError:
            pass
        finally:
            if real_poll is not None:
                cls.poll = real_poll
            else:
                del cls.poll
        with _recording(op_id):
            got = _click(path)[name]
            if not _same(got, value):
                bad.append((op_id, "dialog", got, value))
    assert not bad, bad


def test_reset_settings_then_plain_click():
    bad = []
    for op_id, path, name, value in COMMANDS:
        _clear()
        with _recording(op_id):
            with _window(op_id) as holder:
                setattr(holder, name, value)
                _action('SAVE')
                _action('RESET')
                assert _same(getattr(holder, name), _factory(op_id, name)), op_id
            got = _click(path)[name]
            if not _same(got, _factory(op_id, name)):
                bad.append((op_id, "Reset Settings", got))
    assert not bad, bad


def test_plain_click_with_nothing_saved_uses_factory_values():
    for op_id, path, name, value in COMMANDS:
        _clear()
        with _recording(op_id):
            got = _click(path)
        for f in oow.window_for(op_id).fields:
            if f.default is not None:
                assert _same(got[f.name], f.default), (op_id, f.name, got[f.name], f.default)


def test_menu_item_arguments_win_over_saved_values():
    """Soften Edge / Harden Edge give their angle: a saved Soften/Harden Edges angle doesn't change them."""
    _clear()
    with _recording("allset.soften_harden"):
        with _window("allset.soften_harden") as holder:
            holder.angle = 60.0
            _action('SAVE')
        assert _same(_click("Mesh Display/Soften Edge")["angle"], 180.0)
        assert _same(_click("Mesh Display/Harden Edge")["angle"], 0.0)
        assert _same(_click("Mesh Display/Soften/Harden Edges")["angle"], 60.0)
        # the marking menu entry (whole mesh) takes the saved angle too
        _runs.clear()
        action = next(entry[1] for menu in vars(menus).values() if isinstance(menu, menus.MarkingMenu)
                      for entry in menu.radial.values()
                      if isinstance(entry[1], tuple) and entry[1][0] == "allset.soften_harden")
        win, area, region = _view3d()
        with bpy.context.temp_override(window=win, area=area, region=region):
            modal.run_action(bpy.context, action)
        assert _runs and _same(_runs[-1]["angle"], 60.0), _runs


def test_values_kept_under_the_older_name_still_apply():
    """Options stored by an earlier kit version (Orient Joint, Mirror Joints, Connect Joint, Prune Small Weights)
    are taken by the plain click, then kept under the command's one name and the older one (an earlier version
    still finds them); Reset Settings removes both."""
    old = {"allset.orient_joint": ("op_orient_joint", {"world": "X+", "children": False}),
           "allset.mirror_joints": ("op_mirror_joints", {"plane": "YZ", "function": "ORIENTATION"}),
           "allset.connect_joint": ("op_connect_joint", {"mode": "PARENT"}),
           "allset.prune_small_weights": ("op_prune_small_weights", {"below": 0.25})}
    for op_id, path, name, value in COMMANDS:
        if op_id not in old:
            continue
        _clear()
        key, values = old[op_id]
        prefs = _mod("preferences").get()
        prefs.option_settings = json.dumps({key: values, ow.AXES_KEY: _mod("operators.scene_axes").VERSION})
        with _recording(op_id):
            got = _click(path)
        for k, v in values.items():
            assert _same(got[k], v), (op_id, k, got[k], v)
        data = json.loads(prefs.option_settings)
        new_key = oow.window_for(op_id).key
        assert new_key in data and data.get(key) == data[new_key], (op_id, data)
        for k, v in values.items():
            assert _same(data[key][k], v), (op_id, k, data[key])
        with _recording(op_id):
            with _window(op_id) as holder:
                _action('RESET')
            assert _same(_click(path)[name], _factory(op_id, name)), op_id
        data = json.loads(prefs.option_settings)
        assert key not in data and new_key not in data, (op_id, data)


def test_window_values_start_from_a_value_for_every_option():
    """The window opens from its factory values with only the saved ones over them: an option without a default of
    its own (a text field) starts empty, so the window can be filled."""
    for op_id in [c[0] for c in COMMANDS] + ["allset.playblast"]:
        spec = oow.window_for(op_id)
        if spec is None:
            continue
        missing = [k for k, v in spec.defaults().items() if v is None]
        assert not missing, (op_id, missing)
