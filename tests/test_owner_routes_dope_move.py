"""Owner row (see tests/test_owner_routes.py) for Dope Sheet key moves: the W / left / middle drag watcher, the Move
Tool button and menu item (allset.dope_move_keys) and the locked-layer drag all call graph_move.watch_move, which
finishes the move by whole frames. The operators run in a key editor's region, so they are checked by their source;
watch_move itself runs in test_dope_move_parity_one_rule."""
from importlib import import_module

import kit
import test_owner_routes as orr

gm = import_module(kit.MODULE + ".operators.graph_move")


def test_dope_move_rows():
    entries = {
        "W / left / middle drag watcher": orr.Static(gm.ALLSET_OT_graph_move_snap.invoke),
        "Move Tool button, Edit > Transformation Tools > Move Keys Tool": orr.Static(gm.ALLSET_OT_dope_move_keys.invoke),
        "locked-layer drag": orr.Static(gm.ALLSET_OT_locked_key_drag.invoke),
    }
    orr.run_rows([("Move Dope Sheet keys", "operators.graph_move.watch_move", None, entries)])
