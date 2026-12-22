"""The script command cutKey deletes keys by the same rule as the Time Slider and Key > Delete, like Maya: a
channel's keys go from every curve behind it (a quaternion rotation's four), a curve that lost its last key goes, the
keys next to the removed ones take their tangents again right away."""
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
time_keys = import_module(kit.MODULE + ".operators.time_keys")
key_scope = import_module(kit.MODULE + ".operators.key_scope")
key_nodes = import_module(kit.MODULE + ".operators.key_nodes")


def _clean():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    bpy.context.scene.allset_auto_key = False
    bpy.context.scene.frame_set(1)


def _cube(quaternion=False):
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.object
    ob.name = "pCube1"
    if quaternion:
        ob.rotation_mode = 'QUATERNION'
    for o in bpy.context.view_layer.objects:
        o.select_set(o == ob)
    bpy.context.view_layer.objects.active = ob
    return ob


def _state(ob):
    """Every curve's keys: time, value, handle types and handles."""
    curves = sorted(key_nodes.node_fcurves(ob), key=lambda fc: (fc.data_path, fc.array_index))
    return {(fc.data_path, fc.array_index): [
        (round(kp.co.x, 3), round(kp.co.y, 4), kp.handle_left_type, kp.handle_right_type,
         tuple(round(c, 4) for c in kp.handle_left), tuple(round(c, 4) for c in kp.handle_right))
        for kp in fc.keyframe_points] for fc in curves}


def _key_menu(_ob):
    key_scope.delete_scope(bpy.context, key_scope.KeyScope(time_range="Start/End", start=10, end=10))


def _quaternion_keys():
    """A quaternion-rotation cube keyed with S at frames 1 / 10 / 20 (three different turns)."""
    _clean()
    ob = _cube(quaternion=True)
    for f, q in ((1, (1, 0, 0, 0)), (10, (0.7071, 0.7071, 0, 0)), (20, (0.7071, 0, 0.7071, 0))):
        bpy.context.scene.frame_set(f)
        ob.rotation_quaternion = q
        time_keys.set_key(bpy.context)
    bpy.context.scene.frame_set(1)
    return ob


def test_cut_key_removes_the_keys_of_every_curve_behind_a_channel():
    got = {}
    for name, run in (("time slider", lambda: time_keys.delete_keys(bpy.context, 10, 10)),
                      ("key menu", lambda: _key_menu(None)),
                      ("cutKey", lambda: cmds.cutKey("pCube1", t=(10, 10))),
                      ("cutKey rotate", lambda: cmds.cutKey("pCube1", t=(10, 10), at=["rx", "ry", "rz"]))):
        ob = _quaternion_keys()
        run()
        st = _state(ob)
        rot = {k: v for k, v in st.items() if k[0] == "rotation_quaternion"}
        assert len(rot) == 4, (name, list(st))
        for k, keys in rot.items():
            assert [x[0] for x in keys] == [1, 20], (name, k, keys)
        got[name] = rot
    assert got["cutKey"] == got["time slider"] == got["key menu"] == got["cutKey rotate"], got


def test_cut_key_of_every_key_removes_the_curves_like_the_time_slider():
    for name, run in (("time slider", lambda: time_keys.delete_keys(bpy.context, 1, 20)),
                      ("cutKey", lambda: cmds.cutKey("pCube1")),
                      ("cutKey rotate", lambda: cmds.cutKey("pCube1", at=["rx", "ry", "rz"]))):
        ob = _quaternion_keys()
        run()
        left = [k for k in _state(ob) if k[0] == "rotation_quaternion"]
        assert not left, (name, left)
