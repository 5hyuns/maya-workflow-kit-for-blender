"""Owner rows (see tests/test_owner_routes.py) for the Move manipulator drag and the object Shift+click:

- an axis handle drag keeps the axis point under the mouse (operators.manip_move.axis_ray_offset): the Move drag
  and the pivot drag (D / Insert) both take their offset from DragOffset._mouse_offset;
- a middle drag along the active axis (operators.manip_move.middle_axis_offset), the same offset maths;
- every manipulator drag counts from where the button went down (operators.manip_move.drag_press): the Move drag
  and the pivot drag;
- an object-mode Shift+click that no kit pick takes is Blender's pick with Maya's toggle
  (ALLSET_OT_select_priority._toggle_pick), with Selection Priority on and off.
The results: tests/gui/gui_select_transform_parity.py."""
from importlib import import_module

import kit
import test_owner_routes as orr

mm = import_module(kit.MODULE + ".operators.manip_move")
pt = import_module(kit.MODULE + ".operators.pivot_translate")
sp = import_module(kit.MODULE + ".operators.select_priority")


def test_select_transform_rows():
    orr.run_rows([
        ("Axis handle drag: the axis point under the mouse", "operators.manip_move.axis_ray_offset", lambda: None,
         {"Move / pivot drag offset (static)": orr.Static(mm.DragOffset._mouse_offset)}),
        ("Middle drag along the active axis", "operators.manip_move.middle_axis_offset", lambda: None,
         {"Move / pivot drag offset (static)": orr.Static(mm.DragOffset._mouse_offset)}),
        ("Manipulator drag counts from the press", "operators.manip_move.drag_press", lambda: None,
         {"Move manipulator drag (static)": orr.Static(mm.ALLSET_OT_manip_move._invoke),
          "pivot drag, D / Insert (static)": orr.Static(pt.ALLSET_OT_pivot_translate.invoke)}),
        ("Object Shift+click toggle", "operators.select_priority.ALLSET_OT_select_priority._toggle_pick",
         lambda: None,
         {"viewport click (static)": orr.Static(sp.ALLSET_OT_select_priority._click)}),
    ])
