"""Owner rows (see tests/test_owner_routes.py) for an RP IK handle on four joints or more: every way of moving the
handle (its Translate, the Channel Box, the Attribute Editor, setAttr, move, xform, keys on playback) poses the
chain through ik_rp.solve_chain."""
import test_owner_routes as orr
import test_ik_rp_chain_parity_one_rule as ikc


def _scene():
    return ikc._chain()[1]


def _entry(name):
    return lambda handle: ikc.ENTRIES[name](handle, ikc.NEAR)


def test_ik_chain_rows():
    orr.run_rows([
        ("IK handle (RP) on four joints or more", "operators.ik_rp.solve_chain", _scene,
         {name: _entry(name) for name in ikc.ENTRIES}),
    ])
