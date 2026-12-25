"""Owner rows (see tests/test_owner_routes.py) for the Rotate manipulator drags and the Move step:

- the mouse on the manipulator's sphere (operators.manip_rotate.sphere_point): the ring drag and the trackball drag;
- a middle drag with an active ring (operators.manip_rotate.middle_turn);
- a stepped Move (operators.manip_move.step_offset): the Move / pivot drag and the extrude manipulator's move.
The results: tests/test_rotate_ring_parity_one_rule.py, tests/test_move_step_parity_one_rule.py."""
from importlib import import_module

import kit
import test_owner_routes as orr

mm = import_module(kit.MODULE + ".operators.manip_move")
mr = import_module(kit.MODULE + ".operators.manip_rotate")
em = import_module(kit.MODULE + ".ui.extrude_manipulator")


def test_rotate_step_rows():
    orr.run_rows([
        ("Rotate drag: the mouse on the manipulator's sphere", "operators.manip_rotate.sphere_point", lambda: None,
         {"ring / trackball drag (static)": orr.Static(mr.ALLSET_OT_manip_rotate._sphere_at)}),
        ("Rotate middle drag with an active ring", "operators.manip_rotate.middle_turn", lambda: None,
         {"ring drag, middle button (static)": orr.Static(mr.ALLSET_OT_manip_rotate._follow)}),
        ("Move step (J, Step Snap)", "operators.manip_move.step_offset", lambda: None,
         {"Move / pivot drag (static)": orr.Static(mm.DragOffset._offset),
          "extrude manipulator move (static)": orr.Static(em.ALLSET_OT_extrude_drag._snap)}),
    ])
