"""Dope Sheet key drags give Maya's result from every entry: a key dropped on another key's frame replaces that key;
it can pass another key; keys move by whole frames whether the time snap button is on or off (a key at 10.3 keeps
its fraction: 14.3); the keys left keep flat tangents at the ends. The W / left / middle drags, the Move Tool button,
Edit > Transformation Tools > Move Keys Tool and the locked-layer drag all finish the move with
graph_move.watch_move."""
from importlib import import_module

import bpy

import kit
from test_keys_one_rule import Editor, _fc, _keys, _pick, _scene

graph_move = import_module(kit.MODULE + ".operators.graph_move")
icons = import_module(kit.MODULE + ".ui.editor_icon_data")
menus = import_module(kit.MODULE + ".ui.editor_menu_map")


def _move(dt, snap=True):
    """Blender's time move of the selected keys by ``dt`` frames in a Dope Sheet, the time snap button set to
    ``snap``, watched as the kit's entries do (``watch_move``) and finished as the watcher's timer does once the move
    is confirmed (``whole_frame_steps`` on what it recorded)."""
    ts = bpy.context.scene.tool_settings
    ts.use_snap_anim = snap
    try:
        with Editor('DOPESHEET'):
            assert graph_move.watch_move(bpy.context)
            bpy.ops.transform.transform(mode='TIME_TRANSLATE', value=(dt, 0, 0, 0))
        p = graph_move._PENDING["move"]
        assert p["dope"] is not None
        graph_move.whole_frame_steps(p["curves"], p["dope"])
    finally:
        ts.use_snap_anim = True
        graph_move._PENDING.clear()


def _dope_drag(pick, dt, snap=True):
    """Keys 0 / 5 / 8 at 1 / 10 / 20, the key at ``pick`` moved by ``dt`` frames."""
    ob = _scene()
    _pick(ob, (pick,))
    _move(dt, snap)
    return ob


def test_dope_sheet_drag_replaces_the_key_it_is_dropped_on():
    """The moved key takes the other key's place, it can pass a key, time snap on or off."""
    for snap in (True, False):
        for pick, dt, want in ((10, 10.0, [(1, 0), (20, 5)]), (20, -10.0, [(1, 0), (10, 8)]),
                               (10, 15.0, [(1, 0), (20, 8), (25, 5)]), (10, -9.0, [(1, 5), (20, 8)]),
                               (10, 9.97, [(1, 0), (20, 5)]), (10, 10.4, [(1, 0), (20, 5)])):
            ob = _dope_drag(pick, dt, snap)
            assert _keys(ob) == want, (snap, pick, dt, _keys(ob))
            pts = _fc(ob).keyframe_points
            for kp in (pts[0], pts[-1]):
                # the first and last keys: flat tangents (Maya auto tangents at the ends: angle 0)
                assert abs(kp.handle_left.y - kp.co.y) < 1e-4 and abs(kp.handle_right.y - kp.co.y) < 1e-4, \
                    (snap, pick, dt, tuple(kp.handle_left), tuple(kp.co), tuple(kp.handle_right))


def _fraction_key():
    """Keys at 1 / 10.3 / 20, the one at 10.3 selected."""
    ob = _scene()
    fc = _fc(ob)
    kp = fc.keyframe_points[1]
    kp.co.x += 0.3
    kp.handle_left.x += 0.3
    kp.handle_right.x += 0.3
    fc.update()
    for i, kp in enumerate(fc.keyframe_points):
        kp.select_control_point = kp.select_left_handle = kp.select_right_handle = i == 1
    return ob


def test_dope_sheet_moves_go_by_whole_frames_and_keep_a_fraction():
    """A key off the frame grid (10.3) moves by whole frames (4.2 or 3.6 frames of drag: 14.3), time snap on or off."""
    for snap in (True, False):
        for dt in (4.2, 3.6):
            ob = _fraction_key()
            _move(dt, snap)
            assert [x for x, _y in _keys(ob)] == [1, 14.3, 20], (snap, dt, _keys(ob))


def test_whole_frame_steps():
    ob = _scene()
    fc = _fc(ob)
    _pick(ob, (10,))
    press = {fc.as_pointer(): 10.0}
    for kp in fc.keyframe_points:
        if kp.select_control_point:
            kp.co.x += 9.6
            kp.handle_left.x += 9.6
            kp.handle_right.x += 9.6
    fc.update()
    assert [x for x, _y in _keys(ob)] == [1, 19.6, 20]
    assert graph_move.whole_frame_steps([fc], press) == 1
    assert _keys(ob) == [(1, 0), (20, 5)], _keys(ob)
    assert graph_move.whole_frame_steps([fc], {fc.as_pointer(): 10.0}) == 0, "already whole frames"


def test_every_dope_sheet_move_entry_is_watched():
    """W, the left and middle drags (the watcher goes before Blender's move), the Move Tool button and Edit >
    Transformation Tools > Move Keys Tool (the kit's move)."""
    items = list(kit.maya_kc().keymaps["Dopesheet"].keymap_items)
    for key, value in (("W", 'PRESS'), ("LEFTMOUSE", 'CLICK_DRAG'), ("MIDDLEMOUSE", 'CLICK_DRAG')):
        same = [k for k in items if k.type == key and k.value == value and not (k.shift or k.ctrl or k.alt)
                and k.active]
        names = [k.idname for k in same]
        assert "allset.graph_move_snap" in names and "transform.transform" in names, (key, names)
        assert names.index("allset.graph_move_snap") < names.index("transform.transform"), (key, names)
    row = next(r for r in icons.DOPE_ICONS if isinstance(r, tuple) and r[0] == "key_move_tool")
    assert row[2] == "allset.dope_move_keys", row
    item = menus._edit_menu("Dope Sheet", False)["Dope Sheet/Edit/Transformation Tools/Move Keys Tool"]
    assert item == "allset.dope_move_keys", item
