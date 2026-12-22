"""A new attribute's default outside its Minimum / Maximum, one owner (rig_tools.add_attribute) with Maya's two
rules: the Add Attribute window sets the default to the limit it passed and warns; the script command addAttr
ignores the default with a warning (as if none was given: 0 inside the limits, so the minimum when the minimum is
above 0). The window makes a keyable attribute, the script command (without -k) not."""
import contextlib
import io
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
rig_tools = import_module(kit.MODULE + ".operators.rig_tools")


def _cube():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.active_object
    ob.name = "pCube1"
    cmds.select("pCube1")
    return ob


def _script(**kw):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        cmds.addAttr(ln="foo", **kw)
    return out.getvalue()


def _window(**kw):
    return bpy.ops.allset.add_attribute(long_name="foo", use_min=True, use_max=True, **kw)


def test_script_command_ignores_an_out_of_range_default():
    for kw, want in (({"at": "double", "min": 0, "max": 10, "dv": 20}, 0.0),
                     ({"at": "double", "min": 0, "max": 10, "dv": -5}, 0.0),
                     ({"at": "long", "min": 0, "max": 10, "dv": 20}, 0),
                     ({"at": "double", "min": 5, "max": 10, "dv": 20}, 5.0),
                     ({"at": "double", "min": 5, "max": 10}, 5.0)):
        ob = _cube()
        printed = _script(**kw)
        assert ob["foo"] == want and type(ob["foo"]) is type(want), (kw, ob["foo"])
        assert cmds.getAttr("pCube1.foo") == want, kw
        if "dv" in kw:
            text = (f"# Warning: Specified default value '{kw['dv']}' is out of the range of minValue and maxValue; "
                    "defaultValue ignored. #")
            assert text in printed, (kw, printed)
        else:
            assert "Warning" not in printed, printed
        assert not cb.is_keyable(ob, cb.CUSTOM_PREFIX + "foo"), kw


def test_window_clamps_and_warns():
    for kw, want, text in (
            ({"minimum": 0, "maximum": 10, "default": 20}, 10.0,
             "Default value requested 20 is larger than maximum value 10; default value has been set to maximum value"),
            ({"minimum": 0, "maximum": 10, "default": -5}, 0.0,
             "Default value requested -5 is less than minimum value 0; default value has been set to minimum value")):
        ob = _cube()
        assert _window(**kw) == {'FINISHED'}
        assert ob["foo"] == want, (kw, ob["foo"])
        assert cb.is_keyable(ob, cb.CUSTOM_PREFIX + "foo")
        assert rig_tools.attribute_default('FLOAT', True, kw["minimum"], True, kw["maximum"], kw["default"])[1] == text


def test_in_range_default_is_kept_by_both():
    ob = _cube()
    printed = _script(at="double", min=0, max=10, dv=4)
    assert ob["foo"] == 4.0 and "Warning" not in printed
    ob = _cube()
    _window(minimum=0, maximum=10, default=4)
    assert ob["foo"] == 4.0
