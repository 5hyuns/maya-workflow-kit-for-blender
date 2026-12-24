"""A key that runs a command with options of its own (like a button in an editor: Blender's invoke) takes the option
window's values, like the plain menu item: after a run with other values, and with nothing saved, it runs with the
factory values, not with the ones Blender kept from the last run; with saved values it runs with those."""
import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, run, setup, step, view3d, win  # noqa: E402

# operator, its menu item, an option, a value other than its factory one
COMMANDS = [
    ("allset.pose_interpolator_create", "Deform/Pose Space Deformation/Create Pose Interpolator", "twist_axis", "Z"),
    ("allset.prune_small_weights", "Skin/Prune Small Weights", "below", 0.25),
]
C = {"runs": [], "kmis": []}


def mod(name):
    return import_module(MODULE + '.' + name)


def main_context():
    area, region = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=region)


def _cls(op_id):
    a, b = op_id.split(".")
    return getattr(bpy.types, f"{a.upper()}_OT_{b}")


def _record(op_id, name):
    cls = _cls(op_id)

    def execute(self, context):
        C["runs"].append(getattr(self, name))
        return {'FINISHED'}
    C.setdefault("real", []).append((cls, cls.execute, cls.__dict__.get("poll")))
    cls.execute = execute
    cls.poll = classmethod(lambda c, context: True)


def _press(key):
    ev('LEFT_CTRL', 'PRESS')
    ev('LEFT_SHIFT', 'PRESS')
    ev('LEFT_ALT', 'PRESS')
    ev(key, 'PRESS', ctrl=True, shift=True, alt=True)
    ev(key, 'RELEASE', ctrl=True, shift=True, alt=True)
    ev('LEFT_ALT', 'RELEASE')
    ev('LEFT_SHIFT', 'RELEASE')
    ev('LEFT_CTRL', 'RELEASE')


def _last():
    return C["runs"][-1] if C["runs"] else None


def _same(a, b):
    return abs(a - b) < 1e-6 if isinstance(a, float) and isinstance(b, float) else a == b


def _factory(op_id, name):
    return mod('operators.op_option_windows').window_for(op_id).defaults()[name]


def _clear():
    mod('preferences').get().option_settings = ""


@step
def s_setup():
    setup()
    _clear()
    km = bpy.context.window_manager.keyconfigs.addon.keymaps.new("3D View", space_type='VIEW_3D')
    for op_id, _path, name, value in COMMANDS:
        _record(op_id, name)
    area, region = view3d()
    ev('MOUSEMOVE', 'NOTHING', x=region.x + region.width // 2, y=region.y + region.height // 2)
    C["km"] = km


def _bind(op_id, name, value):
    """F11 = the command with ``name`` given, F12 = the command alone (a plain key)."""
    km = C["km"]
    for kmi in C["kmis"]:
        km.keymap_items.remove(kmi)
    given = km.keymap_items.new(op_id, 'F11', 'PRESS', ctrl=True, shift=True, alt=True)
    setattr(given.properties, name, value)
    plain = km.keymap_items.new(op_id, 'F12', 'PRESS', ctrl=True, shift=True, alt=True)
    C["kmis"] = [given, plain]


for _op_id, _path, _name, _value in COMMANDS:
    def s_given(op_id=_op_id, name=_name, value=_value):
        _clear()
        _bind(op_id, name, value)
        C["runs"].clear()
        _press('F11')

    def s_plain_after(op_id=_op_id, name=_name, value=_value):
        check(f"{op_id}: the key that gives {name} runs with it ({_last()})", _same(_last(), value))
        _press('F12')

    def s_menu(op_id=_op_id, name=_name, path=_path):
        C["plain"] = _last()
        check(f"{op_id}: with nothing saved the plain key runs with the factory {name} ({C['plain']}), not the "
              f"last run's", _same(C["plain"], _factory(op_id, name)))
        with main_context():
            bpy.ops.allset.menu_item(item=path)
        check(f"{op_id}: like the menu item ({_last()})", _same(_last(), C["plain"]))
        spec = mod('operators.op_option_windows').window_for(op_id)
        mod('operators.option_windows').store(spec.key, {**spec.defaults(), name: _value_of(op_id)})
        _press('F12')

    def s_saved(op_id=_op_id, name=_name):
        check(f"{op_id}: with saved values the plain key runs with them ({_last()})",
              _same(_last(), _value_of(op_id)))
        _clear()

    step(s_given)
    step(s_plain_after)
    step(s_menu)
    step(s_saved)


def _value_of(op_id):
    return next(v for o, _p, _n, v in COMMANDS if o == op_id)


@step
def s_restore():
    for kmi in C["kmis"]:
        C["km"].keymap_items.remove(kmi)
    for cls, execute, poll in C["real"]:
        cls.execute = execute
        if poll is not None:
            cls.poll = poll
        else:
            del cls.poll
    _clear()


run()
