"""key_scope.selection_kept / new_keys_selected / selection_emptied: what is selected after a command that makes keys, of
nested ones the outermost decides, an error leaves the selection as it was."""
from importlib import import_module

import bpy

import kit
import test_paste_back_one_rule as pb


def _scene():
    """b picked, its Scale X key at 10 selected."""
    pb.channel_scene()
    pb._pick("b")
    pb.select_keys({"b": "sx"}, (10,))


def _selected():
    names = {where: attr for attr, where in pb.CHANNELS.items()}
    return {f"b.{names[fc.data_path, fc.array_index]}": tuple(kp.co.x for kp in fc.keyframe_points
                                                              if kp.select_control_point)
            for fc in pb.compat.id_fcurves(bpy.data.objects["b"])
            if any(kp.select_control_point for kp in fc.keyframe_points)}


def test_a_curve_keeps_the_state_of_each_key():
    """Control point and tangent handles, by the time of the key."""
    scope = import_module(kit.MODULE + ".operators.key_scope")
    _scene()
    fc = next(fc for fc in pb.compat.id_fcurves(bpy.data.objects["b"]) if fc.data_path == "scale")
    first, last = fc.keyframe_points[0], fc.keyframe_points[-1]
    first.select_control_point, first.select_left_handle, first.select_right_handle = False, False, True
    last.select_control_point, last.select_left_handle, last.select_right_handle = True, False, False
    with scope.selection_kept():
        bpy.data.objects["b"].keyframe_insert("scale", index=0, frame=5)
        bpy.data.objects["b"].keyframe_insert("scale", index=0, frame=10)
    got = {kp.co.x: (kp.select_control_point, kp.select_left_handle, kp.select_right_handle)
           for kp in fc.keyframe_points}
    assert got == {1.0: (False, False, True), 5.0: (False, False, False), 10.0: (True, False, False)}, got


def test_the_outermost_command_decides():
    scope = import_module(kit.MODULE + ".operators.key_scope")

    def key():
        bpy.data.objects["b"].keyframe_insert("location", index=0, frame=30)

    class Stop(Exception):
        pass

    rows = (("a kept command in a paste", scope.new_keys_selected, scope.selection_kept, {"b.tx": (30.0,)}),
            ("a paste in a kept command", scope.selection_kept, scope.new_keys_selected, {"b.sx": (10.0,)}),
            ("a kept command in a bake", scope.selection_emptied, scope.selection_kept, {}))
    for name, outer, inner, want in rows:
        _scene()
        with outer():
            with inner():
                key()
            key()
        assert _selected() == want, (name, _selected())
    _scene()
    with scope.new_keys_selected():
        pass
    assert _selected() == {"b.sx": (10.0,)}, ("nothing made", _selected())
    for name, run in (("kept", scope.selection_kept), ("emptied", scope.selection_emptied)):
        _scene()
        try:
            with run():
                key()
                raise Stop
        except Stop:
            pass
        assert _selected() == {"b.sx": (10.0,)}, ("an error", name, _selected())
        with scope.selection_emptied():         # the next command is an outermost one again
            pass
        assert not _selected(), name
