"""Owner rows (see tests/test_owner_routes.py) for setAttr past a limit: the script command on a custom attribute and
on a deformer attribute both ask cmds_node_attrs.refuse_past_limits (Maya's error, the value kept)."""
import test_owner_routes as orr
import test_cmds_deformer_maya_rules_one_rule as dm
import test_rig_cb_parity_one_rule as rp


def _both():
    dm._scene("bend")
    cube = rp.cmds.polyCube()[0]
    rp.cmds.addAttr(cube, ln="foo", at="double", min=0, max=10, k=1)
    return cube


def _refused(run):
    try:
        run()
    except RuntimeError:
        return
    raise AssertionError("no error")


def test_set_attr_limit_rows():
    entries = {
        "setAttr custom attribute": lambda cube: _refused(lambda: rp.cmds.setAttr(cube + ".foo", 15)),
        "setAttr deformer attribute": lambda _c: _refused(lambda: rp.cmds.setAttr("bend1.envelope", 3)),
    }
    orr.run_rows([
        ("setAttr past an attribute's limit", "command_line.cmds_node_attrs.refuse_past_limits", _both, entries),
    ])
