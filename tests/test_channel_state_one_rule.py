"""Channel flags (lock, keyable, channelBox), one rule: the Channel Box Channels menu, its right-click menu and the
script commands setAttr / getAttr -lock / -keyable / -channelBox write and read the same three flags, like Maya.
Hide Selected = keyable 0 channelBox 0, Lock and Hide Selected = also lock 1, Make Selected Nonkeyable = keyable 0
channelBox 1 (shown grey), Make Selected Keyable = keyable 1, Lock / Unlock Selected = lock 1 / 0."""

from importlib import import_module

import bpy

import kit

cb = import_module(kit.MODULE + ".ui.channel_box")
cmds = import_module(kit.MODULE + ".command_line.cmds_shim")

KEYABLE = (False, True, False)
GREY = (False, False, True)
HIDDEN = (False, False, False)


def _fresh(*names):
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    obs = []
    for name in names:
        ob = bpy.data.objects.new(name, bpy.data.meshes.new(name))
        bpy.context.scene.collection.objects.link(ob)
        obs.append(ob)
    bpy.context.view_layer.update()
    return obs


def _pick(ob, channels):
    for o in bpy.context.view_layer.objects:
        o.select_set(o == ob)
    bpy.context.view_layer.objects.active = ob
    cb.set_selected_channels(list(channels))


def _getattr(ob, attr):
    plug = f"{ob.name}.{attr}"
    return (cmds.getAttr(plug, lock=True), cmds.getAttr(plug, keyable=True), cmds.getAttr(plug, channelBox=True))


def _state(ob, key):
    """The flags, checked to agree three ways: the owner, getAttr and what the Channel Box lists."""
    got = cb.channel_flags(ob, key)
    assert _getattr(ob, key) == got, (key, _getattr(ob, key), got)
    assert (key in cb._visible_channels(ob)) == (got[1] or got[2]), (key, got)
    return got


# (menu text, operator, properties, script flags for the same result, expected (locked, keyable, channelBox))
ENTRIES = (
    ("Lock Selected", "cb_lock", {"lock": True}, {"lock": True}, (True, True, False)),
    ("Hide Selected", "cb_hide", {"lock": False}, {"keyable": False, "channelBox": False}, HIDDEN),
    ("Lock and Hide Selected", "cb_hide", {"lock": True}, {"lock": True, "keyable": False, "channelBox": False},
     (True, False, False)),
    ("Make Selected Nonkeyable", "cb_keyable", {"keyable": False}, {"keyable": False, "channelBox": True}, GREY),
)


def test_each_menu_item_equals_its_script_flags():
    for text, op, props, flags, want in ENTRIES:
        menu, script = _fresh("menuCube", "scriptCube")
        _pick(menu, ["tx"])
        assert getattr(bpy.ops.allset, op)(**props) == {'FINISHED'}, text
        cmds.setAttr("scriptCube.tx", **flags)
        assert _state(menu, "tx") == want, (text, _state(menu, "tx"))
        assert _state(script, "tx") == want, (text, _state(script, "tx"))
        assert _state(menu, "ty") == KEYABLE, text


def test_right_click_items_are_the_menu_items():
    for text, idname, props in cb.RMB_ITEMS:
        if idname not in ("allset.cb_lock", "allset.cb_hide", "allset.cb_keyable"):
            continue
        row = [e for e in ENTRIES if e[0] == text]
        menu, = _fresh("rmbCube")
        _pick(menu, ["rx"])
        cmds.setAttr("rmbCube.rx", lock=True) if text == "Unlock Selected" else None
        assert getattr(bpy.ops.allset, idname.split(".")[1])(**props) == {'FINISHED'}, text
        want = row[0][4] if row else KEYABLE
        assert _state(menu, "rx") == want, (text, _state(menu, "rx"))


def test_unlock_and_make_keyable():
    ob, = _fresh("cube")
    cmds.setAttr("cube.sx", lock=True, keyable=False, channelBox=False)
    _pick(ob, ["sx"])
    bpy.ops.allset.cb_lock(lock=False)
    assert _state(ob, "sx") == HIDDEN
    bpy.ops.allset.cb_keyable(keyable=True)
    assert _state(ob, "sx") == KEYABLE
    cmds.setAttr("cube.sy", keyable=False, channelBox=True)
    _pick(ob, ["sy"])
    bpy.ops.allset.cb_keyable(keyable=True)
    assert _state(ob, "sy") == KEYABLE and "allset_cb_nonkeyable" not in ob.keys()


def test_show_all_gives_one_state_whoever_hid_the_channel():
    """Hidden from the Channel Box or by setAttr -keyable 0: Show All brings both back the same way."""
    a, b = _fresh("cbHidden", "scriptHidden")
    _pick(a, ["tx"])
    bpy.ops.allset.cb_hide(lock=False)
    cmds.setAttr("scriptHidden.tx", keyable=False)
    assert _state(a, "tx") == _state(b, "tx") == HIDDEN
    for ob in (a, b):
        _pick(ob, [])
        assert bpy.ops.allset.cb_show_all() == {'FINISHED'}
    assert _state(a, "tx") == _state(b, "tx"), (_state(a, "tx"), _state(b, "tx"))
    assert _state(a, "tx")[1] or _state(a, "tx")[2], "shown again"


def test_script_flags_like_maya():
    ob, = _fresh("cube")
    # a keyable channel is always shown: channelBox only matters for a nonkeyable one
    cmds.setAttr("cube.tx", channelBox=True)
    assert _state(ob, "tx") == KEYABLE
    cmds.setAttr("cube.tx", channelBox=False)
    assert _state(ob, "tx") == KEYABLE
    # keyable 0 keeps the channelBox flag: a grey channel stays shown, a keyable one is hidden
    cmds.setAttr("cube.ty", keyable=False, channelBox=True)
    cmds.setAttr("cube.ty", keyable=False)
    assert _state(ob, "ty") == GREY
    cmds.setAttr("cube.tz", keyable=False)
    assert _state(ob, "tz") == HIDDEN
    cmds.setAttr("cube.tz", channelBox=True)
    assert _state(ob, "tz") == GREY
    cmds.setAttr("cube.tz", keyable=True)
    assert _state(ob, "tz") == KEYABLE
    # a whole compound attribute writes each channel
    cmds.setAttr("cube.rotate", lock=True)
    assert all(_state(ob, k)[0] for k in ("rx", "ry", "rz"))


def test_hidden_channel_is_not_keyed():
    """Like Maya, a hidden channel is not keyable: Key Selected and setKeyframe leave it."""
    ob, = _fresh("cube")
    _pick(ob, ["tx", "ty"])
    bpy.ops.allset.cb_hide(lock=False)
    assert not cb.is_keyable(ob, "tx")
    _pick(ob, ["tx", "ty", "tz"])
    bpy.ops.allset.cb_key_selected()
    assert cb.fcurve(ob, "tx") is None and cb.fcurve(ob, "tz") is not None
