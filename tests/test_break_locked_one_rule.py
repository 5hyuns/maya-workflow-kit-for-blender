"""Break Connections on a locked channel, one rule for every entry: the Channel Box skips the channel with the
warning "Skipping 'B.translateX'. Connections to a locked attribute cannot be broken." (keys and connection stay),
the Connection Editor and the script command disconnectAttr fail with "The attribute 'B.translateX' is locked and
cannot be disconnected."; an unlocked channel next to it is broken (its curve goes)."""
from importlib import import_module

import bpy

import kit
from test_break_connections_one_rule import ENTRIES, _connected, _keyed, _state

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
cb_menus = import_module(kit.MODULE + ".ui.cb_menus")
ce = import_module(kit.MODULE + ".ui.connection_editor")

SKIP = "Skipping 'B.translateX'. Connections to a locked attribute cannot be broken."
LOCKED = "The attribute 'B.translateX' is locked and cannot be disconnected."
CHANNEL_BOX = ("Channel Box Channels > Break Connections", "Channel Box right-click Break Connections")


def _lock(b):
    cmds.setAttr("B.translateX", lock=True)
    assert cb.is_locked(b, "tx")


def test_channel_box_skips_a_locked_keyed_channel():
    for name in CHANNEL_BOX:
        b = _keyed()
        cmds.setKeyframe("B", at="ty", t=1, v=0.0)
        cmds.setKeyframe("B", at="ty", t=11, v=4.0)
        _lock(b)
        cb.set_selected_channels(["tx", "ty"])
        ENTRIES[name](b)
        assert cb.channel_fcurves(b, "tx"), (name, "the locked channel lost its keys")
        assert not cb.channel_fcurves(b, "ty"), (name, "the unlocked channel kept its keys")


def test_channel_box_skips_a_locked_connected_channel():
    for name in CHANNEL_BOX:
        b = _connected()
        _lock(b)
        ENTRIES[name](b)
        assert _state(b)[1], (name, "the locked channel lost its connection")


def test_channel_box_warning_names_the_plug():
    class Op:
        def __init__(self):
            self.reports = []

        def report(self, kind, text):
            self.reports.append((kind, text))

    b = _keyed()
    _lock(b)
    op = Op()
    assert cb_menus._act_break(op, bpy.context, b, "tx") is False
    assert op.reports == [({'WARNING'}, SKIP)], op.reports


def test_disconnect_fails_on_a_locked_channel():
    for name, run in (("script disconnectAttr", lambda b: cmds.disconnectAttr("A.translateX", "B.translateX")),
                      ("Connection Editor Break", lambda b: ce.disconnect(b, "translateX"))):
        b = _connected()
        _lock(b)
        try:
            run(b)
        except (RuntimeError, ValueError) as ex:
            assert str(ex) == LOCKED, (name, str(ex))
        else:
            raise AssertionError(f"{name}: no error")
        assert _state(b)[1], (name, "the locked channel lost its connection")


def test_unlocked_channel_breaks_and_its_curve_goes():
    for name in CHANNEL_BOX:
        b = _keyed()
        ENTRIES[name](b)
        assert not cb.channel_fcurves(b, "tx"), name
