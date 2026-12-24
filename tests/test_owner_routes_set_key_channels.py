"""Owner rows (see tests/test_owner_routes.py) for which channels a key on a node keys: every key with no attribute
named asks time_keys.selection_keys (the node's keyable attributes, its shape's where Maya keys them, the open
INPUTS nodes' rows, the picked nodes'), and every key on a Channel Box row by name asks cb_keys.takes_row_key
(keyable or shown nonkeyable)."""
import bpy

import test_owner_routes as orr
import test_set_key_channels_one_rule as sk


def _blend_open():
    sk._blend(True)()


def _picked_cd():
    sk._user()
    sk.cb.set_selected_channels(["cp:cd"])


def _ok(res):
    assert res == {'FINISHED'}, res


def test_set_key_channel_rows():
    keys = {name: (lambda _s, run=run: run()) for name, run in sk.ENTRIES.items()}
    keys["Key > Set Key on Animated"] = lambda _s: _ok(bpy.ops.allset.menu_item(item="Key/Set Key on Animated"))
    rows = {
        "Channel Box Key Selected": lambda _s: _ok(bpy.ops.allset.cb_key_selected()),
        "Channel Box Breakdown Selected": lambda _s: _ok(bpy.ops.allset.cb_breakdown_selected()),
        "Channel Box Breakdown All": lambda _s: _ok(bpy.ops.allset.cb_breakdown_all()),
    }
    orr.run_rows([
        ("Key every keyable attribute of a node", "operators.time_keys.selection_keys", _blend_open, keys),
        ("Key a Channel Box row by name", "ui.cb_keys.takes_row_key", _picked_cd, rows),
    ])
    sk._reset()
