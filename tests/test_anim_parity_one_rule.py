"""Animation hands and results like Maya, one owner per action: Set Key on Translate / Rotate / Scale (Shift+W / E /
R and the Key menu), Next / Previous Key (. / , the Playback menu, the playback buttons), Next / Previous Frame
(Alt+. / Alt+, the Playback menu, the playback buttons) and the keys a Time Slider range deletes."""
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
time_keys = import_module(kit.MODULE + ".operators.time_keys")
key_nodes = import_module(kit.MODULE + ".operators.key_nodes")
menu_map = import_module(kit.MODULE + ".ui.menu_map")
mapping = import_module(kit.MODULE + ".keymap.mapping")


def _clean():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    sc = bpy.context.scene
    sc.use_preview_range = False
    sc.frame_start, sc.frame_end = 1, 24
    sc.frame_set(1)
    bpy.context.window_manager.allset_time_range_on = False


def _cube(name):
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.object
    ob.name = name
    return ob


def _select(*obs):
    for o in bpy.context.view_layer.objects:
        o.select_set(o in obs)
    bpy.context.view_layer.objects.active = obs[0] if obs else None


def _curves(ob):
    return sorted((fc.data_path, fc.array_index) for fc in key_nodes.node_fcurves(ob))


def _shape(ob):
    """(path, index) -> [(frame, interpolation, left handle type, right handle type)]"""
    return {(fc.data_path, fc.array_index): [(kp.co.x, kp.interpolation, kp.handle_left_type, kp.handle_right_type)
                                             for kp in fc.keyframe_points] for fc in key_nodes.node_fcurves(ob)}


def _run(entry):
    """an entry = (operator id, properties)"""
    op, props = entry
    mod, name = op.split(".")
    assert getattr(getattr(bpy.ops, mod), name)(**props) == {'FINISHED'}, entry


def _key_entry(rc):
    """the operator and properties of a Maya hotkey row"""
    _km, op, props = mapping.ENTRIES[rc]["check"]
    return op, props


def _menu_entry(path):
    got = menu_map.MAP[path]
    return (got, {}) if isinstance(got, str) else (got[0], got[1])


# --- Set Key on Translate / Rotate / Scale ---------------------------------------------------------------------------

AXES = {"TRANSLATE": "location", "ROTATE": "rotation_euler", "SCALE": "scale"}


def test_set_key_on_translate_rotate_scale_keys_three_channels():
    for rc, menu, kind in (("SetKeyTranslate", "Key/Set Key on Translate", "TRANSLATE"),
                           ("SetKeyRotate", "Key/Set Key on Rotate", "ROTATE"),
                           ("SetKeyScale", "Key/Set Key on Scale", "SCALE")):
        results = []
        for entry in (_key_entry(rc), _menu_entry(menu)):
            _clean()
            ob = _cube("pCube1")
            ob.location.x = 2.0
            _select(ob)
            _run(entry)
            # Maya: only X / Y / Z of that attribute, one key at the current frame, the default (auto) tangents
            assert _curves(ob) == [(AXES[kind], i) for i in range(3)], (rc, entry, _curves(ob))
            results.append(_shape(ob))
        assert results[0] == results[1], (rc, results)
        # the same tangents as S gives a new key
        _clean()
        ob = _cube("pCube1")
        _select(ob)
        time_keys.set_key(bpy.context)
        s_keys = _shape(ob)
        for path_index, keys in results[0].items():
            assert keys == s_keys[path_index], (rc, keys, s_keys[path_index])


def test_set_key_on_translate_skips_a_locked_channel_and_keys_every_node():
    _clean()
    ob = _cube("pCube1")
    _select(ob)
    cmds.setAttr("pCube1.tx", lock=True)
    _run(_key_entry("SetKeyTranslate"))
    assert _curves(ob) == [("location", 1), ("location", 2)], _curves(ob)
    _clean()
    a, b = _cube("pCube1"), _cube("pSphere1")
    _select(a, b)
    _run(_key_entry("SetKeyTranslate"))
    for ob in (a, b):
        assert _curves(ob) == [("location", i) for i in range(3)], (ob.name, _curves(ob))


# --- Next / Previous Key ---------------------------------------------------------------------------------------------

def test_next_previous_key_rule():
    jf = time_keys.jump_frame
    span = (1, 24)
    # keys 10 and 30, playback 1 - 24: only the key the Time Slider shows counts
    assert [jf((10, 30), 1, True, span), jf((10, 30), 10, True, span)] == [10, 10]
    assert [jf((10, 30), 1, False, span), jf((10, 30), 10, False, span)] == [10, 10]
    # keys 15.5 and 20 (and one at -5 outside the range): the key between frames is gone to as it is
    seq, t = [], 1
    for _ in range(4):
        t = jf((-5, 15.5, 20), t, True, span)
        seq.append(t)
    assert seq == [15.5, 20, 15.5, 20], seq
    seq, t = [], 17
    for _ in range(3):
        t = jf((-5, 15.5, 20), t, False, span)
        seq.append(t)
    assert seq == [15.5, 20, 15.5], seq
    # two nodes: every key of both
    seq, t = [], 1
    for _ in range(6):
        t = jf((10, 30, 15.5, 20), t, True, span)
        seq.append(t)
    assert seq == [10, 15.5, 20, 10, 15.5, 20], seq
    # from a time between keys / without keys
    assert jf((10, 30), 12.5, True, span) == 10 and jf((), 1, True, span) is None


def _keys(ob, frames, path="location", index=0):
    for f in frames:
        ob.keyframe_insert(path, index=index, frame=f)


def test_next_previous_key_entries():
    entries = [_key_entry("NextKey"), _menu_entry("Playback/Next Key")]
    back = [_key_entry("PreviousKey"), _menu_entry("Playback/Prev Key")]
    for nxt, prev in zip(entries, back):
        _clean()
        a, b = _cube("A"), _cube("B")
        _keys(a, (10, 30))
        _keys(b, (15.5, 20))
        _keys(b, (-5,), "rotation_euler", 1)
        sc = bpy.context.scene
        _select(a)
        sc.frame_set(1)
        got = []
        for _ in range(2):
            _run(nxt)
            got.append(sc.frame_float)
        assert got == [10, 10], (nxt, got)
        _select(a, b)
        sc.frame_set(1)
        got = []
        for _ in range(4):
            _run(nxt)
            got.append(round(sc.frame_float, 3))
        assert got == [10, 15.5, 20, 10], (nxt, got)
        got = []
        for _ in range(3):
            _run(prev)
            got.append(round(sc.frame_float, 3))
        assert got == [20, 15.5, 10], (prev, got)
        _select()
        sc.frame_set(1)
        assert bpy.ops.allset.key_jump(next=True) == {'CANCELLED'} and sc.frame_current == 1


# --- Next / Previous Frame -------------------------------------------------------------------------------------------

def test_next_previous_frame_rule():
    st = time_keys.step_frame
    span = (1, 24)

    def seq(t, forward, n):
        out = []
        for _ in range(n):
            t = st(t, forward, span)
            out.append(t)
        return out
    # Maya: round to the other end of the playback range, by the range's length
    assert seq(22, True, 4) == [23, 24, 1, 2]
    assert seq(2, False, 3) == [1, 24, 23]
    assert seq(10.5, True, 2) == [11.5, 12.5] and seq(10.5, False, 2) == [9.5, 8.5]
    assert seq(23.5, True, 2) == [0.5, 1] and seq(1.5, False, 2) == [24.5, 24]
    # from outside the range: its start (next) or its end (previous)
    assert seq(30, True, 2) == [1, 2] and seq(-5, True, 2) == [1, 2] and seq(0, True, 1) == [1]
    assert seq(24.5, True, 1) == [1] and seq(0, False, 2) == [24, 23] and seq(30, False, 2) == [24, 23]


def test_next_previous_frame_entries():
    """Alt+. / Alt+, the Playback menu and the playback buttons run one operator"""
    sc = bpy.context.scene
    for nxt, prev in ((_key_entry("NextFrame"), _key_entry("PreviousFrame")),
                      (_menu_entry("Playback/Next Frame"), _menu_entry("Playback/Prev Frame"))):
        assert nxt == ("allset.frame_step", {"next": True}) and prev == ("allset.frame_step", {"next": False})
        _clean()
        sc.frame_set(24)
        _run(nxt)
        assert sc.frame_current == 1, sc.frame_current
        _run(prev)
        assert sc.frame_current == 24, sc.frame_current
        import_module(kit.MODULE + ".ui.range_bar").set_playback(sc, 5, 10)
        assert import_module(kit.MODULE + ".ui.time_slider_view").playback_range(sc) == (5, 10)
        sc.frame_set(30)
        _run(nxt)
        assert sc.frame_current == 5, sc.frame_current
        sc.frame_set(1)
        _run(prev)
        assert sc.frame_current == 10, sc.frame_current
    src = open(import_module(kit.MODULE + ".ui.time_slider_header").__file__, encoding="utf-8").read()
    assert "screen.frame_offset" not in src and src.count('"allset.frame_step"') == 2


# --- Time Slider range keys ------------------------------------------------------------------------------------------

KS = (1, 4, 4.4, 4.6, 5, 10, 14.6, 15, 15.4, 15.7, 16, 20)


def _range_scene(frames=KS):
    _clean()
    ob = _cube("pCube1")
    for f in frames:
        ob.location.x = f
        ob.keyframe_insert("location", index=0, frame=f)
    _select(ob)
    return ob


def _left(ob):
    return [round(kp.co.x, 3) for fc in key_nodes.node_fcurves(ob) for kp in fc.keyframe_points]


def test_time_slider_range_keys_are_its_frame_cells():
    wm = bpy.context.window_manager
    # Shift range 5..15 = Maya's 5 up to 16: a key between frames belongs to the frame before it
    ob = _range_scene()
    wm.allset_time_range, wm.allset_time_range_on = (5, 15), True
    assert bpy.ops.allset.time_keys(action='DELETE') == {'FINISHED'}
    assert _left(ob) == [1, 4, 4.4, 4.6, 16, 20], _left(ob)
    assert not wm.allset_time_range_on, "Maya: the highlight goes after Delete"
    # no range: the current frame's cell (10 up to 11)
    ob = _range_scene((9.4, 9.6, 10, 10.4, 10.7, 11))
    bpy.context.scene.frame_set(10)
    assert bpy.ops.allset.time_keys(action='DELETE') == {'FINISHED'}
    assert _left(ob) == [9.4, 9.6, 11], _left(ob)
    # Copy takes the same keys as Delete
    ob = _range_scene()
    wm.allset_time_range, wm.allset_time_range_on = (5, 15), True
    assert time_keys.copy_keys(bpy.context, 5, 15) == 6
