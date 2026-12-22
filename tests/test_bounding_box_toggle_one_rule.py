"""Bounding Box, like Maya: Display > Object Display > Bounding Box only turns it on (a second click keeps it on);
the right-click Actions > Bounding Box toggles it (on, then back to the object's own display). Both write through one
owner, ``display_layers.set_bounding_box``."""

import bpy

import test_display_sets_one_rule as ds

MENU = ds.BBOX_ON["Display > Object Display > Bounding Box"]
ACTIONS = ds.BBOX_ON["right-click Actions > Bounding Box"]


def _states(*steps):
    ob = ds._cube()
    ob.display_type = 'SOLID'
    out = []
    for step in steps:
        step()
        out.append(ob.display_type)
    return out


def test_menu_only_turns_it_on():
    assert _states(MENU, MENU) == ['BOUNDS', 'BOUNDS']


def test_actions_toggles():
    assert _states(ACTIONS, ACTIONS, ACTIONS) == ['BOUNDS', 'SOLID', 'BOUNDS']


def test_mixed_order():
    assert _states(ACTIONS, MENU) == ['BOUNDS', 'BOUNDS']
    assert _states(MENU, ACTIONS) == ['BOUNDS', 'SOLID']
