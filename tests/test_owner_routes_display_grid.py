"""Owner rows (see tests/test_owner_routes.py) for the viewport grid: Display > Grid (the menu item, the operator)
reaches ui/maya_grid.toggle_all, which hides or shows the grid of every view; a view's own Show > Grid (the panel
menu item, the panel toolbar's Grid icon) reaches ui/maya_grid.toggle."""
import bpy

import test_display_parity_one_rule as dp
import test_owner_routes as orr


def _scene():
    win, views = dp._two_views()
    return win, views[0]


def _in_view(fn):
    def run(state):
        win, (area, region) = state
        with bpy.context.temp_override(window=win, area=area, region=region, space_data=area.spaces.active):
            fn()
    return run


def test_display_grid_rows():
    orr.run_rows([
        ("Display > Grid", "ui.maya_grid.toggle_all", _scene, {
            "menu item": lambda s: dp._display_grid(s[0], *s[1]),
            "operator": _in_view(lambda: bpy.ops.allset.toggle_grid()),
        }),
        ("Panel Show > Grid", "ui.maya_grid.toggle", _scene, {
            "panel menu item": lambda s: dp._panel_grid(s[0], *s[1]),
            "panel toolbar icon": _in_view(lambda: bpy.ops.allset.panel_set(key='GRID', toggle=True)),
        }),
    ])
