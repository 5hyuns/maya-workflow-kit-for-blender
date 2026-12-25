"""Owner rows (see tests/test_owner_routes.py) for object / joint Show Last Hidden, Hide > All / Show > All and
Create > Locator: every entry reaches the one owner whose results tests/test_display_scene_parity_one_rule.py checks."""
import test_display_scene_parity_one_rule as ds
import test_owner_routes as orr

cmds = orr.cmds


def _hidden_cube():
    ds._clear()
    cube, sphere = ds._add("pCube1"), ds._add("pSphere1", 3.0)
    ds._select(cube)
    ds._vis('HIDE')
    ds._select(sphere)
    return cube


def _hidden_joint():
    arm, n = ds._chain()
    ds._pick(arm, [n[1]])
    ds._vis('HIDE')
    return arm


def _empty_scene():
    ds._clear()


def test_display_scene_rows():
    show_last = {
        "Display > Show > Show Last Hidden": orr._menu("Display/Show/Show Last Hidden"),
        "Ctrl+Shift+H": orr._key("Object Mode", 'H', ctrl=True, shift=True),
    }
    all_entries = {
        "Display > Hide > All": orr._menu("Display/Hide/All"),
        "Display > Show > All": orr._menu("Display/Show/All"),
    }
    orr.run_rows([
        ("Show Last Hidden (objects)", "operators.visibility.apply", _hidden_cube, show_last),
        ("Show Last Hidden (joints)", "operators.visibility.apply", _hidden_joint, {
            "Display > Show > Show Last Hidden": orr._menu("Display/Show/Show Last Hidden"),
            "Ctrl+Shift+H": orr._key("Pose", 'H', ctrl=True, shift=True),
        }),
        ("Hide > All / Show > All", "operators.visibility.apply", _hidden_cube, all_entries),
        ("Create a locator", "operators.create.create", _empty_scene, {
            "Create > Locator": orr._menu("Create/Locator"),
            "script spaceLocator": lambda _s: cmds.spaceLocator(),
        }),
    ])
    ds._clear()
