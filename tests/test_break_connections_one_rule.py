"""Break Connections on a channel is one rule, like Maya (Break Connections = disconnectAttr on that plug): the
Channel Box menu and right-click menu, the Connection Editor and the script command disconnectAttr each remove what
feeds the channel and leave the value it shows."""
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
ce = import_module(kit.MODULE + ".ui.connection_editor")
dag = import_module(kit.MODULE + ".operators.dag")


def _clean():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    bpy.context.scene.frame_set(1)


def _connected():
    """locator A (tx 3) drives B.tx through a Connection Editor connection; B picked, its tx selected."""
    _clean()
    a = bpy.data.objects.new("A", None)
    b = bpy.data.objects.new("B", None)
    for o in (a, b):
        bpy.context.scene.collection.objects.link(o)
    a.location.x = 3.0
    ce.connect(bpy.context.scene, a, "translateX", b, "translateX")
    bpy.context.view_layer.update()
    dag.set_picked(bpy.context, [b])
    cb.set_selected_channels(["tx"])
    return b


def _keyed():
    """B keyed tx 0 / 10 at frames 1 / 11, the time at 6 (tx 5 on the curve); B picked, its tx selected."""
    _clean()
    b = bpy.data.objects.new("B", None)
    bpy.context.scene.collection.objects.link(b)
    dag.set_picked(bpy.context, [b])
    cmds.setKeyframe("B", at="tx", t=1, v=0.0)
    cmds.setKeyframe("B", at="tx", t=11, v=10.0)
    bpy.context.scene.frame_set(6)
    cb.set_selected_channels(["tx"])
    return b


def _rmb_break(_b):
    idname, _text, props = next(i for i in cb.RMB_ITEMS if i[0] == "allset.cb_break_connections")
    assert bpy.ops.allset.cb_break_connections(**props) == {'FINISHED'}


ENTRIES = {
    "Channel Box Channels > Break Connections": lambda _b: bpy.ops.allset.cb_break_connections(),
    "Channel Box right-click Break Connections": _rmb_break,
    "Connection Editor Break": lambda b: ce.disconnect(b, "translateX"),
    "script disconnectAttr": lambda _b: cmds.disconnectAttr("A.translateX", "B.translateX"),
}


def _state(b):
    ad = b.animation_data
    return (round(b.location.x, 4), bool(ad and ad.drivers.find("location", index=0)),
            bool(cb.channel_fcurves(b, "tx")))


def test_a_connection_breaks_the_same_way_everywhere():
    got = {}
    for name, entry in ENTRIES.items():
        b = _connected()
        assert _state(b)[1], "no connection made"
        entry(b)
        bpy.context.view_layer.update()
        got[name] = _state(b)
    assert set(got.values()) == {(3.0, False, False)}, got


def test_a_keyed_channel_keeps_its_value():
    for name in ("Channel Box Channels > Break Connections", "Channel Box right-click Break Connections"):
        b = _keyed()
        assert round(b.location.x, 4) == 5.0
        ENTRIES[name](b)
        bpy.context.scene.frame_set(1)
        assert _state(b) == (5.0, False, False), (name, _state(b))
