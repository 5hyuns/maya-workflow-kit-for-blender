"""Owner rows (see tests/test_owner_routes.py) for shelf clicks and the Set Driven Key window: every shelf click
(factory, user menu, user script buttons) decides run-now / run-later / double-click through
ui.shelf_run.double_click_kind, and every way of opening the Set Driven Key window (the Key menu item, the Rigging
shelf button, the Channel Box menu) and the Load Driven button load the driven nodes through
operators.driven_key.load_driven."""

from importlib import import_module

import bpy

import kit
import test_owner_routes as orr
import test_shelf_double_click_parity_one_rule as dc

shelf = import_module(kit.MODULE + ".ui.shelf")


def _two_cubes():
    orr._clean()
    a, b = orr._cube("dvn"), orr._cube("dvn2", 3.0)
    orr._pick(a, b)
    bpy.context.window_manager.allset_sdk.open = False
    return a, b


def _sdk_close(fn):
    def run(state):
        try:
            fn(state)
        finally:
            bpy.ops.allset.sdk_close()
    return run


def _user_shelf():
    dc._fresh()
    data = shelf.user_data()
    data["shelves"] = [s for s in data["shelves"] if s["name"] != "ROUTES"]
    data["shelves"].append({"name": "ROUTES", "buttons": [
        {"label": "Script", "script": "pass"},
        {"label": "Menu", "menu": "Create/Locator"}]})
    return "USER:ROUTES"


def _click(where):
    def run(sid):
        if where == "factory":
            dc._click("Polygons", dc._index("Polygons", "Polygon Cube"))
        else:
            dc._click(sid, shelf.button_index(sid, where))
        shelf.cancel_pending()
    return run


def test_shelf_click_and_sdk_open_rows():
    orr.run_rows([
        ("Shelf click: when the command runs, what a double-click opens", "ui.shelf_run.double_click_kind",
         _user_shelf, {
             "factory button": _click("factory"),
             "user menu button": _click("Menu"),
             "user script button": _click("Script")}),
        ("Load the selection as Set Driven Key driven", "operators.driven_key.load_driven", _two_cubes, {
            "Key > Set Driven Key > Set...": _sdk_close(orr._menu("Key/Set Driven Key/Set...")),
            "Rigging shelf Set Driven Key": _sdk_close(orr._shelf("Set Driven Key")),
            "Channel Box Set Driven Key...": _sdk_close(lambda _s: orr._ok(bpy.ops.allset.sdk_window())),
            "Load Driven": _sdk_close(lambda _s: orr._ok(bpy.ops.allset.sdk_load(which='DRIVEN')))}),
    ])
    data = shelf.user_data()
    data["shelves"] = [s for s in data["shelves"] if s["name"] != "ROUTES"]
