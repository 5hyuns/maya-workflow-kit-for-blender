"""Key commands with Maya's results: Set Key on Translate on a locked channel, Set Breakdown Key (every keyable
channel, the shape's too), Set Key on Animated (the shape's animated attributes too), Nudge Keys (a key landing on
another key's time stays just beside it), Tangents > Stepped, Default In / Out Tangent on new keys (Visibility stays
stepped), Convert to Key / Breakdown (a channel locked in the Channel Box keeps its key types) and Bake Simulation
(Visibility and keyable attributes baked, a locked channel left alone) and the Graph Editor's F with keys
selected."""
import math
from importlib import import_module

import bpy

import kit
from test_keys_one_rule import Editor

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
key_nodes = import_module(kit.MODULE + ".operators.key_nodes")
time_keys = import_module(kit.MODULE + ".operators.time_keys")
cb = import_module(kit.MODULE + ".ui.channel_box")
mouse = import_module(kit.MODULE + ".ui.time_slider_mouse")

FRAMES = (1, 5, 9, 10, 10.5, 11, 15, 19, 19.5, 20, 25)


def _clean():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    sc = bpy.context.scene
    sc.allset_auto_key = False
    sc.use_preview_range = False
    sc.frame_start, sc.frame_end = 1, 30
    sc.frame_set(1)
    bpy.context.window_manager.allset_time_range_on = False


def _cube(name="pCube1"):
    cmds.polyCube(n=name)
    cmds.select(name)
    return bpy.data.objects[name]


def _menu(path):
    assert bpy.ops.allset.menu_item(item=path) == {'FINISHED'}, path


def _curves(ob):
    return {(fc.data_path, fc.array_index): fc for fc in key_nodes.node_fcurves(ob)}


def _tx(ob):
    return _curves(ob)[("location", 0)]


def _keys(fc):
    return [(round(kp.co.x, 3), round(kp.co.y, 4), kp.type) for kp in fc.keyframe_points]


def _values(ob, path="location", index=0):
    sc = bpy.context.scene
    out = []
    for f in FRAMES:
        sc.frame_set(int(f), subframe=f - int(f))
        out.append(getattr(ob, path)[index])
    return out


def _close(got, want, tol=2e-4):
    assert len(got) == len(want) and all(abs(g - w) < tol for g, w in zip(got, want)), (got, want)


def _pick(ob, times):
    for kp in _tx(ob).keyframe_points:
        kp.select_control_point = kp.select_left_handle = kp.select_right_handle = any(
            abs(kp.co.x - t) < 1e-4 for t in times)


def _keyed_cube(times=(1, 10, 20), values=(0, 10, 4)):
    _clean()
    ob = _cube()
    for t, v in zip(times, values):
        cmds.setKeyframe("pCube1", at="tx", t=t, v=v)
    return ob


# --- Set Key on Translate, Set Breakdown Key, Set Key on Animated --------------------------------------------------

def test_set_key_on_translate_menu_skips_a_locked_channel():
    _clean()
    ob = _cube()
    cmds.setAttr("pCube1.tx", lock=True)
    bpy.context.scene.frame_set(5)
    _menu("Key/Set Key on Translate")
    assert sorted(_curves(ob)) == [("location", 1), ("location", 2)], sorted(_curves(ob))


def test_set_breakdown_key_keys_every_keyable_channel():
    _clean()
    ob = _cube()
    bpy.context.scene.frame_set(5)
    cmds.setAttr("pCube1.tx", 1)
    _menu("Key/Set Breakdown Key")
    got = _curves(ob)
    # Maya: the 10 channels, each one breakdown at 5; Visibility stepped
    assert len(got) == 10 and ("hide_viewport", 0) in got, sorted(got)
    assert all(_keys(fc)[0][0] == 5 and _keys(fc)[0][2] == 'BREAKDOWN' for fc in got.values()), got
    assert got[("hide_viewport", 0)].keyframe_points[0].interpolation == 'CONSTANT'
    # between two keys: the value there (auto tangents), the keys around stay keys
    ob = _keyed_cube((1, 10), (0, 10))
    bpy.context.scene.frame_set(5)
    _menu("Key/Set Breakdown Key")
    assert _keys(_tx(ob)) == [(1, 0, 'KEYFRAME'), (5, 4.1701, 'BREAKDOWN'), (10, 10, 'KEYFRAME')], _keys(_tx(ob))
    # a locked channel gets none
    _clean()
    ob = _cube()
    cmds.setAttr("pCube1.tx", lock=True)
    _menu("Key/Set Breakdown Key")
    assert len(_curves(ob)) == 9 and ("location", 0) not in _curves(ob), sorted(_curves(ob))


def test_set_breakdown_key_keys_a_camera_shape_too():
    """Maya: Set Breakdown Key keys with -shape 1: a camera's 10 channels and its shape's keyable attributes, unlike S."""
    _clean()
    cam = cmds.camera()[0]
    cmds.select(cam)
    ob = bpy.data.objects[cam]
    shape = time_keys.keyable_shape_channels(ob)
    assert shape, "a camera has keyable shape attributes"
    bpy.context.scene.frame_set(5)
    _menu("Key/Set Breakdown Key")
    for key in shape:
        fcs = cb.channel_fcurves(ob, key)
        assert fcs and all(kp.type == 'BREAKDOWN' for fc in fcs for kp in fc.keyframe_points), key
    assert len(_curves(ob)) == 10, sorted(_curves(ob))


def _animated_cube(lock=False):
    ob = _keyed_cube((1, 10), (0, 5))
    for t, v in ((1, 0), (10, 90)):
        cmds.setKeyframe("pCube1", at="ry", t=t, v=v)
    if lock:
        cmds.setAttr("pCube1.tx", lock=True)
    bpy.context.scene.frame_set(5)
    return ob


def test_set_key_on_animated_keys_the_animated_channels():
    for lock in (False, True):
        ob = _animated_cube(lock)
        _menu("Key/Set Key on Animated")
        got = _curves(ob)
        assert sorted(got) == [("location", 0), ("rotation_euler", 1)], sorted(got)
        # the values at 5 keyed (auto tangents); a locked tx gets no key
        tx = [(round(kp.co.x, 3), round(kp.co.y, 3)) for kp in got[("location", 0)].keyframe_points]
        assert tx == ([(1, 0), (10, 5)] if lock else [(1, 0), (5, 2.085), (10, 5)]), (lock, tx)
        ry = [(round(kp.co.x, 3), round(math.degrees(kp.co.y), 3)) for kp in got[("rotation_euler", 1)].keyframe_points]
        assert ry == [(1, 0), (5, 37.531), (10, 90)], ry
    _clean()
    ob = _cube()
    bpy.ops.allset.menu_item(item="Key/Set Key on Animated")
    assert not _curves(ob)          # nothing animated: no key


def test_set_key_on_animated_keys_an_animated_camera_shape_attribute():
    _clean()
    cam = cmds.camera()[0]
    shp = cmds.listRelatives(cam, s=True)[0]
    for t, v in ((1, 35), (10, 50)):
        cmds.setKeyframe(shp, at="focalLength", t=t, v=v)
    for t, v in ((1, 0), (10, 4)):
        cmds.setKeyframe(cam, at="tx", t=t, v=v)
    bpy.context.scene.frame_set(5)
    cmds.select(cam)
    _menu("Key/Set Key on Animated")
    ob = bpy.data.objects[cam]
    lens = [round(kp.co.x, 3) for fc in kit.fcurves(ob.data) or () if fc.data_path == "lens" for kp in fc.keyframe_points]
    assert lens == [1, 5, 10], lens
    assert [round(kp.co.x, 3) for kp in _tx(ob).keyframe_points] == [1, 5, 10]
    assert sorted(_curves(ob)) == [("location", 0)], sorted(_curves(ob))


# --- Nudge Keys -----------------------------------------------------------------------------------------------------

def _nudge(ob, pick, delta):
    _pick(ob, (pick,))
    with Editor('FCURVES'):
        return bpy.ops.allset.nudge_keys(delta=delta)


def test_nudge_moves_the_picked_key_one_frame():
    for pick, delta, want in ((10, 1, 11), (10, -1, 9), (10.5, 1, 11.5)):
        ob = _keyed_cube((1, pick, 20), (0, 10, 4))
        assert _nudge(ob, pick, delta) == {'FINISHED'}
        assert [k[0] for k in _keys(_tx(ob))] == [1, want, 20], (pick, delta, _keys(_tx(ob)))
        assert all(kp.handle_left_type == kp.handle_right_type == 'AUTO_CLAMPED' for kp in _tx(ob).keyframe_points)


def test_nudge_onto_a_key_keeps_both():
    """Maya keyframe -option over: the nudged key stays just before the key at 11, both kept."""
    ob = _keyed_cube((1, 10, 11, 20), (0, 10, 4, 0))
    assert _nudge(ob, 10, 1) == {'FINISHED'}
    got = _keys(_tx(ob))
    assert len(got) == 4 and got[0] == (1, 0, 'KEYFRAME') and got[2] == (11, 4, 'KEYFRAME'), got
    assert 10.95 < got[1][0] < 11 and got[1][1] == 10, got
    # and from the Time Slider (the current frame's keys)
    ob = _keyed_cube((1, 10, 11, 20), (0, 10, 4, 0))
    bpy.context.scene.frame_set(10)
    assert bpy.ops.allset.nudge_keys(delta=1) == {'FINISHED'}
    assert len(_keys(_tx(ob))) == 4, _keys(_tx(ob))


# --- tangents -------------------------------------------------------------------------------------------------------

def test_stepped_holds_the_key_until_the_next():
    """Maya Tangents > Stepped on the key at 10 of 0 / 10 / 4: the curve before it keeps its shape."""
    ob = _keyed_cube()
    _pick(ob, (10,))
    with Editor('FCURVES'):
        _menu("Graph Editor/Tangents/Stepped")
    _close(_values(ob), [0.0, 4.1701, 9.6571, 10.0, 10.0, 10.0, 10.0, 10.0, 10.0, 4.0, 4.0])


def _prefs():
    return bpy.context.preferences.addons[kit.MODULE].preferences


def test_default_tangents_shape_the_new_key_only():
    """Maya: Default In / Out Tangent set, S at 10 between keys 1 / 20: the new key takes them, the keys around stay
    auto, a Visibility key stays stepped."""
    cases = ((("LINEAR", "LINEAR"), [0.0, 3.0727, 8.7791, 10.0, 9.6858, 9.346, 6.25, 4.114, 4.0293, 4.0, 4.0]),
             (("LINEAR", "STEPPED"), [0.0, 3.0727, 8.7791, 10.0, 10.0, 10.0, 10.0, 10.0, 10.0, 4.0, 4.0]),
             (("FLAT", "LINEAR"), [0.0, 4.1701, 9.6571, 10.0, 9.6858, 9.346, 6.25, 4.114, 4.0293, 4.0, 4.0]))
    p = _prefs()
    try:
        for (tin, tout), want in cases:
            p.default_in_tangent = p.default_out_tangent = "AUTO"       # the keys around: auto
            ob = _keyed_cube((1, 20), (0, 4))
            p.default_in_tangent, p.default_out_tangent = tin, tout
            bpy.context.scene.frame_set(10)
            cmds.setAttr("pCube1.tx", 10)
            assert bpy.ops.allset.set_key() == {'FINISHED'}
            _close(_values(ob), want)
            pts = _tx(ob).keyframe_points
            assert all(kp.handle_left_type == kp.handle_right_type == 'AUTO_CLAMPED' for kp in (pts[0], pts[2]))
            vis = _curves(ob)[("hide_viewport", 0)].keyframe_points[0]
            assert vis.interpolation == 'CONSTANT', (tin, tout, vis.interpolation)
    finally:
        p.default_in_tangent = p.default_out_tangent = "AUTO"


# --- Convert to Key / Breakdown --------------------------------------------------------------------------------------

def _convert_entries(kind):
    action = 'TO_BREAKDOWN' if kind == "Breakdown" else 'TO_KEY'

    def graph():
        with Editor('FCURVES'):
            _menu(f"Graph Editor/Keys/Convert to {kind}")

    def slider():
        mouse.set_range(bpy.context.window_manager, 10, 10)
        assert bpy.ops.allset.time_keys(action=action) == {'FINISHED'}
    return {"Graph Editor": graph, "Time Slider": slider}


def test_convert_leaves_a_channel_locked_in_the_channel_box():
    for kind, start, want in (("Breakdown", 'KEYFRAME', 'BREAKDOWN'), ("Key", 'BREAKDOWN', 'KEYFRAME')):
        for lock in (False, True):
            for name, run in _convert_entries(kind).items():
                ob = _keyed_cube()
                _tx(ob).keyframe_points[1].type = start
                if lock:
                    cmds.setAttr("pCube1.tx", lock=True)
                _pick(ob, (10,))
                before = _values(ob)
                run()
                got = _tx(ob).keyframe_points[1].type
                assert got == (start if lock else want), (kind, lock, name, got)
                _close(_values(ob), before, 1e-6)        # the curve keeps its shape


# --- Bake Simulation ---------------------------------------------------------------------------------------------

def _follower(constraint="pointConstraint"):
    _clean()
    bpy.context.scene.frame_end = 10
    _cube("target")
    _cube("follower")
    for t, v in ((1, 0), (10, 10)):
        cmds.setKeyframe("target", at="tx", t=t, v=v)
    getattr(cmds, constraint)("target", "follower")
    return bpy.data.objects["follower"]


def test_bake_simulation_bakes_visibility_and_keyable_attributes():
    ob = _follower()
    cmds.select("follower")
    _menu("Key/Bake Simulation")
    got = _curves(ob)
    # Maya: the 10 keyable channels, Visibility too (stepped, one key per frame)
    assert len(got) == 10 and ("hide_viewport", 0) in got, sorted(got)
    vis = got[("hide_viewport", 0)]
    assert [round(kp.co.x) for kp in vis.keyframe_points] == list(range(1, 11))
    assert all(kp.interpolation == 'CONSTANT' and kp.co.y == 0.0 for kp in vis.keyframe_points)
    _close([kp.co.y for kp in got[("location", 0)].keyframe_points][:5], [0.0, 0.3429, 1.262, 2.5926, 4.1701])


def test_bake_simulation_leaves_a_locked_channel():
    ob = _follower("parentConstraint")
    cmds.addAttr("follower", ln="kd", at="double", k=True)
    cmds.setAttr("follower.sy", lock=True)
    cmds.select("follower")
    _menu("Key/Bake Simulation")
    got = _curves(ob)
    # Maya: kd baked, the locked Scale Y not
    assert ('["kd"]', 0) in got and ("scale", 1) not in got, sorted(got)
    assert len(got) == 10, sorted(got)


# --- Graph Editor F with keys selected --------------------------------------------------------------------------

FRAME_CASES = [     # (curve keys (time, value), selected key times, the frame Maya's F shows: t0, t1, v0, v1)
    ([(1, 0), (10, 10), (20, 4), (30, 8)], [10], (-0.9, 21.9, -2.5, 12.5)),
    ([(1, 0), (10, 10), (20, 4), (30, 8)], [10, 20], (-1.9, 32.9, -2.5, 12.5)),
    ([(1, 0), (10, 10), (20, 4), (30, 8)], [1], (0.1, 10.9, -2.5, 12.5)),
    ([(1, 0), (10, 10), (20, 4), (30, 8)], [30], (19.0, 31.0, 3.0, 9.0)),
    ([(1, 0), (10, 10), (20, 4), (30, 8)], [20], (8.0, 32.0, 2.5, 11.5)),
    ([(1, 5), (10, 5), (20, 5)], [10], (-0.9, 21.9, 1.25, 8.75)),
    ([(1, 0), (10, 100), (20, 0)], [10], (-0.9, 21.9, -25.0, 125.0)),
    ([(1, -10), (30, 40)], [30], (-1.9, 32.9, -22.5, 52.5)),
    ([(1, 0), (10, 50), (20, 4), (60, 8)], [20], (5.0, 65.0, -7.5, 61.5)),
]


def test_graph_editor_f_frames_the_selected_keys_and_their_segments():
    """F with keys selected frames each selected key with both curve segments touching it, with the margins of
    ``graph_frame.maya_rect`` (the same as A); the cases are Maya's frames."""
    gf = import_module(kit.MODULE + ".operators.graph_frame")
    for keys, sel, want in FRAME_CASES:
        data = [(t, v, v, v, False) for t, v in keys]
        got = gf.maya_rect(gf.selected_box([(data, [i for i, k in enumerate(keys) if k[0] in sel])]))
        assert all(abs(g - w) < 1e-6 for g, w in zip(got, want)), (keys, sel, got, want)
