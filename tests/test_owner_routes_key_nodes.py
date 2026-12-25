"""Owner row (see tests/test_owner_routes.py) for which nodes the key commands key, show and edit: S, Key > Set Key,
the script command setKeyframe(), the Time Slider's ticks and its Delete all ask key_nodes.nodes (objects and joints
picked together are both)."""
import bpy

import test_owner_routes as orr
import test_key_parity_one_rule as kp


def _mixed():
    kp._rig()
    kp._pick_objects_then(["pCube1", "pSphere1", "joint1"])()


def test_key_nodes_rows():
    entries = {name: (lambda _s, run=run: run()) for name, run in kp.ENTRIES.items()}
    entries["Time Slider ticks"] = lambda _s: kp.time_slider.tick_nodes(bpy.context)
    entries["Time Slider Delete"] = lambda _s: kp.time_keys.delete_keys(bpy.context, 1, 1)
    orr.run_rows([
        ("Nodes the key commands key and show", "operators.key_nodes.nodes", _mixed, entries),
    ])
    kp._clean()
