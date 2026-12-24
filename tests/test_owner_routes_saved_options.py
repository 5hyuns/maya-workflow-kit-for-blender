"""Owner rows (see tests/test_owner_routes.py) for the saved option values of a command with options of its own: every
way to run it plainly, and its option box, read them through the one owner (operators/op_option_windows.saved_values),
the key its option window writes."""
from importlib import import_module

import test_owner_routes as orr
import test_saved_options_one_rule as so

oow = import_module(orr.kit.MODULE + ".operators.op_option_windows")


def _saved(op_id, name, value):
    def setup():
        so._clear()
        with so._window(op_id) as holder:
            setattr(holder, name, value)
            so._action('SAVE')
    return setup


def _recorded(op_id, entry):
    def run(state):
        with so._recording(op_id):
            entry(state)
        assert so._runs, op_id
    return run


def _marking_soften(_state):
    so._runs.clear()
    action = next(entry[1] for menu in vars(so.menus).values() if isinstance(menu, so.menus.MarkingMenu)
                  for entry in menu.radial.values()
                  if isinstance(entry[1], tuple) and entry[1][0] == "allset.soften_harden")
    win, area, region = so._view3d()
    with so.bpy.context.temp_override(window=win, area=area, region=region):
        so.modal.run_action(so.bpy.context, action)


def test_saved_option_rows():
    orr.run_rows([
        ("A plain run takes the option window's saved values", "operators.op_option_windows.saved_values",
         _saved("allset.soften_harden", "angle", 60.0), {
             "Mesh Display > Soften/Harden Edges": _recorded("allset.soften_harden", orr._menu(
                 "Mesh Display/Soften/Harden Edges")),
             "Soften/Harden Edges marking menu entry": _recorded("allset.soften_harden", _marking_soften),
             "Skeleton > Orient Joint": _recorded("allset.orient_joint", orr._menu("Skeleton/Orient Joint")),
             "Skin > Prune Small Weights": _recorded("allset.prune_small_weights",
                                                     orr._menu("Skin/Prune Small Weights")),
             "key / button (operator invoke)": orr.Static(oow.load),
             "option box window (opens with them)": orr.Static(oow.open_for),
         }),
    ])
    so._clear()
