"""One animation clipboard, like Maya: Copy / Cut from the Channel Box, the Key menu, the Time Slider, the Graph
Editor and the script command cutKey (without -clear) all fill it, and Paste from any of them gives the last copy.
Delete Keys, the Time Slider's Delete and cutKey -clear leave it alone. And one cut rule: Channel Box Delete Selected
/ Cut Selected and cutKey leave a channel locked in the Channel Box with its keys."""

from importlib import import_module

import bpy

import kit
import test_keys_one_rule as kr
import test_owner_routes as routes

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
key_scope = import_module(kit.MODULE + ".operators.key_scope")


def _ok(res):
    assert res & {'FINISHED'}, res


def _scene():
    """pCube1 picked, Translate X keyed 0 / 10 / 0 at 1 / 10 / 20, Translate X selected in the Channel Box; an
    older copy (the key at 20 alone) on the clipboard."""
    ob = routes._three_keys()
    key_scope.copy_scope(bpy.context, key_scope.KeyScope(time_range="Start/End", start=20, end=20))
    return ob


def _all_picked(ob):
    kr._pick(ob, (1, 10, 20))


def _editor(run, ui_type='FCURVES'):
    def entry(ob):
        _all_picked(ob)
        with kr.Editor(ui_type):
            run()
    return entry


# every entry copies the whole Translate X curve (three keys, 9 and 19 frames after the first)
COPIES = {
    "Channel Box Copy Selected": lambda _ob: _ok(bpy.ops.allset.cb_clipboard(action="COPY")),
    "Channel Box Cut Selected": lambda _ob: _ok(bpy.ops.allset.cb_clipboard(action="CUT")),
    "Key > Copy Keys": lambda _ob: _ok(bpy.ops.allset.menu_item(item="Key/Copy Keys")),
    "Key > Cut Keys": lambda _ob: _ok(bpy.ops.allset.menu_item(item="Key/Cut Keys")),
    "Graph Editor Copy": _editor(lambda: _ok(bpy.ops.allset.key_edit(action="COPY"))),
    "Dope Sheet Copy": _editor(lambda: _ok(bpy.ops.allset.key_edit(action="COPY")), 'DOPESHEET'),
    "script cutKey": lambda _ob: cmds.cutKey("pCube1", at="tx"),
}


def _paste_graph():
    with kr.Editor():
        _ok(bpy.ops.allset.key_edit(action="PASTE"))


PASTES = {
    "Channel Box Paste Selected": lambda: _ok(bpy.ops.allset.cb_clipboard(action="PASTE")),
    "Key > Paste Keys": lambda: _ok(bpy.ops.allset.menu_item(item="Key/Paste Keys")),
    "Time Slider Paste": lambda: _ok(bpy.ops.allset.time_keys(action='PASTE')),
    "Graph Editor Paste": _paste_graph,
}


def _after(ob, frame):
    return [round(x - frame, 3) for x, _y in kr._keys(ob) if x >= frame - 1e-3]


def test_every_paste_gives_the_last_copy_of_every_copy_entry():
    bad = []
    for copy_name, copy in COPIES.items():
        for paste_name, paste in PASTES.items():
            ob = _scene()
            copy(ob)
            bpy.context.scene.frame_set(40)
            paste()
            got = _after(ob, 40)
            if got != [0, 9, 19]:
                bad.append((copy_name, paste_name, got))
    assert not bad, bad


def test_delete_without_the_clipboard_leaves_the_last_copy():
    """Time Slider Delete, Channel Box Delete Selected and cutKey -clear: the older copy (one key) is pasted."""
    deletes = {
        "Time Slider Delete": lambda: _ok(bpy.ops.allset.time_keys(action='DELETE')),
        "Channel Box Delete Selected": lambda: _ok(bpy.ops.allset.cb_delete_keys()),
        "script cutKey -clear": lambda: cmds.cutKey("pCube1", at="tx", clear=True),
    }
    bad = []
    for name, delete in deletes.items():
        for paste_name, paste in PASTES.items():
            ob = _scene()
            delete()
            bpy.context.scene.frame_set(40)
            paste()
            got = _after(ob, 40)
            if got != [0]:
                bad.append((name, paste_name, got))
    assert not bad, bad


def test_cut_leaves_a_locked_channel_alone():
    cuts = {
        "Channel Box Delete Selected": lambda: bpy.ops.allset.cb_delete_keys(),
        "Channel Box Cut Selected": lambda: bpy.ops.allset.cb_clipboard(action="CUT"),
        "script cutKey": lambda: cmds.cutKey("pCube1", at="tx"),
        "script cutKey -time": lambda: cmds.cutKey("pCube1", at="tx", t=(10, 10)),
        "script cutKey -clear": lambda: cmds.cutKey("pCube1", at="tx", clear=True),
    }
    locked, free = {}, {}
    for name, cut in cuts.items():
        for lock, out in ((True, locked), (False, free)):
            ob = routes._three_keys()
            cmds.setAttr("pCube1.tx", lock=lock)
            cut()
            out[name] = [x for x, _y in kr._keys(ob)]
    assert all(v == [1, 10, 20] for v in locked.values()), locked
    assert free.pop("script cutKey -time") == [1, 20], free
    assert all(v == [] for v in free.values()), free
