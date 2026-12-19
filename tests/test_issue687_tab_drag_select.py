"""Edit Mode: Tab held + LMB drag = drag selection of the components under the stroke (#687); a Tab tap keeps the
Tab key's own action. The drag itself runs in a real view (tests/gui/gui_issue687_tab_drag_select.py)."""

from importlib import import_module

import kit

taphold = import_module(kit.MODULE + ".operators.taphold")
drag_select = import_module(kit.MODULE + ".operators.drag_select")


def _tab_items(km_name):
    km = kit.maya_kc().keymaps[km_name]
    return [k for k in km.keymap_items if k.type == 'TAB' and k.value == 'PRESS' and not (k.ctrl or k.shift or k.alt)
            and k.active]


def test_tab_in_mesh_edit_mode_is_the_drag_select_key():
    tab = _tab_items("Mesh")
    assert [k.idname for k in tab] == ["allset.tap_hold"], [(k.idname, k.properties.items()) for k in tab]
    assert tab[0].properties.binding == "drag_select"
    assert "drag_select" in taphold.binding_names()


def test_shift_and_ctrl_tab_keep_their_items():
    km = kit.maya_kc().keymaps["Mesh"]
    assert not [k for k in km.keymap_items if k.type == 'TAB' and (k.shift or k.ctrl)
                and k.idname == "allset.tap_hold"]


def test_modifiers_at_the_click():
    assert drag_select.mode_from_mods(False, False) == 'TOGGLE'
    assert drag_select.mode_from_mods(True, False) == 'TOGGLE'
    assert drag_select.mode_from_mods(False, True) == 'SUB'
    assert drag_select.mode_from_mods(True, True) == 'ADD'


def test_a_stroke_goes_on_from_the_selection():
    """#797: untouched components keep their state; touched ones flip once, or are added / removed."""
    for mode in ('TOGGLE', 'ADD', 'SUB'):
        assert drag_select.wanted(mode, True, False) and not drag_select.wanted(mode, False, False)
    assert drag_select.wanted('TOGGLE', False, True) and not drag_select.wanted('TOGGLE', True, True)
    assert drag_select.wanted('ADD', False, True) and drag_select.wanted('ADD', True, True)
    assert not drag_select.wanted('SUB', False, True) and not drag_select.wanted('SUB', True, True)


def test_alt_goes_to_the_camera_while_tab_is_held():
    assert taphold.get_binding("drag_select").pass_alt
    assert not taphold.get_binding("soft_select").pass_alt


def test_segment_distance():
    assert drag_select.segment_distance((5, 3), (0, 0), (10, 0)) == 3
    assert drag_select.segment_distance((13, 4), (0, 0), (10, 0)) == 5
    assert drag_select.segment_distance((3, 4), (0, 0), (0, 0)) == 5


def test_stroke_points_leave_no_gaps():
    pts = drag_select.stroke_points((0, 0), (30, 40))
    assert pts[-1] == (30, 40)
    prev = (0, 0)
    for p in pts:
        assert ((p[0] - prev[0]) ** 2 + (p[1] - prev[1]) ** 2) ** 0.5 <= drag_select.STEP_PX + 1e-6
        prev = p
    assert drag_select.stroke_points((5, 5), (5, 5)) == [(5.0, 5.0)]
