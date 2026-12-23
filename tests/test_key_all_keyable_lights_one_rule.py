"""Key All Keyable, a light's keyable shape attributes, Locator Scale and the light's SHAPES rows, like Maya.

- Channel Box Channels > Key All Keyable keys every keyable attribute of the node (the transform's channels and its
  shape's keyable attributes, the same as the script command setKeyframe), whatever channels are picked: with only
  Translate X picked on a camera it still keys all eighteen. Key Selected keys only the picked channel.
- A light's keyable shape attributes, keyed with the node: Color R / G / B, Intensity, Use Ray Trace Shadows, Shad
  Color R / G / B, Use Depth Map Shadows and Dmap Bias on a point, directional (Blender's sun) and area light; a spot
  light adds Cone Angle, Penumbra Angle and Dropoff.
- A camera's Locator Scale is shown in the Channel Box but not keyable: setKeyframe and Key All Keyable leave it out,
  Key Selected with its row picked keys it.
- A point or spot light's Light Radius (Blender's Radius) is shown in the Channel Box but not keyable, like Maya's
  lightRadius: setKeyframe and Key All Keyable leave it out, Key Selected with its row picked keys it."""

from importlib import import_module

import bpy

import kit
import test_owner_routes as routes
import test_shape_keys_maya_one_rule as sk

cb = import_module(kit.MODULE + ".ui.channel_box")
cmds = import_module(kit.MODULE + ".command_line.cmds_shim")

LIGHTS = {
    'POINT_LIGHT': sk.LIGHT,
    'DIRECTIONAL_LIGHT': sk.LIGHT,
    'AREA_LIGHT': sk.LIGHT,
    'SPOT_LIGHT': sk.LIGHT + ["coneAngle", "penumbraAngle", "dropoff"],
}


def _key_all(_ob):
    return routes._ok(bpy.ops.allset.cb_key_all())


def _key_selected(_ob):
    return routes._ok(bpy.ops.allset.cb_key_selected())


def _picked(kind, names):
    """``kind`` alone and selected, the channels behind Maya names ``names`` picked in the Channel Box."""
    ob = sk._scene(kind)
    keys = []
    for n in names:
        if n in sk.TRANSFORM:
            keys.append(next(k for k, v in sk._MAIN_NAMES.items() if v == n))
        else:
            keys.append(next(k for k in cb.shape_keys(ob) if cb.shape_maya_name(ob, k[len(cb.SHAPE_PREFIX):]) == n))
    cb.set_selected_channels(keys)
    return ob


def _run(ob, entry):
    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        entry(ob)
    return sk._keyed(ob)


def test_key_all_keyable_ignores_picked_channels():
    """Translate X picked: Key All Keyable keys every keyable attribute, Key Selected only Translate X."""
    for kind, shape in sk.SHAPE.items():
        got = _run(_picked(kind, ["translateX"]), _key_all)
        assert got == sk.TRANSFORM + shape, (kind, got)
        got = _run(_picked(kind, ["translateX"]), _key_selected)
        assert got == ["translateX"], (kind, got)
    # a shape row picked: the same
    got = _run(_picked('CAMERA', ["focalLength"]), _key_all)
    assert got == sk.TRANSFORM + sk.SHAPE['CAMERA'], got
    assert cb.selected_channels(bpy.context), "the pick stays"


def test_light_keyable_shape_attributes():
    """Each light type: setKeyframe, Key All Keyable (nothing picked or one channel picked) key the transform and
    the same shape attributes, in the Channel Box's order; setKeyframe on the shape keys its attributes only."""
    for kind, shape in LIGHTS.items():
        want = sk.TRANSFORM + shape
        for label, entry in (("setKeyframe", lambda _ob: cmds.setKeyframe()),
                             ("Key All Keyable", _key_all)):
            got = _run(sk._scene(kind), entry)
            assert got == want, (kind, label, got)
        got = _run(_picked(kind, ["intensity"]), _key_all)
        assert got == want, (kind, "Key All Keyable, Intensity picked", got)
        got = _run(sk._scene(kind), lambda ob: cmds.setKeyframe(cmds.shape_of(ob)))
        assert got == shape, (kind, "setKeyframe shape", got)


def test_locator_scale_keyed_only_when_picked():
    """Locator Scale: shown, not keyed by setKeyframe or Key All Keyable; Key Selected with its row picked keys it."""
    ob = sk._scene('CAMERA')
    assert any(cb.shape_maya_name(ob, k[len(cb.SHAPE_PREFIX):]) == "locatorScale" for k in cb.shape_keys(ob))
    for label, entry in (("setKeyframe", lambda _ob: cmds.setKeyframe()), ("Key All Keyable", _key_all)):
        got = _run(sk._scene('CAMERA'), entry)
        assert "locatorScale" not in got, (label, got)
    got = _run(_picked('CAMERA', ["locatorScale"]), _key_all)
    assert "locatorScale" not in got, ("Key All Keyable, Locator Scale picked", got)
    got = _run(_picked('CAMERA', ["locatorScale"]), _key_selected)
    assert got == ["locatorScale"], ("Key Selected", got)
    fcs = [f for f in kit.fcurves(bpy.context.active_object.data) or ()]
    assert [f.data_path for f in fcs] == ["display_size"], [f.data_path for f in fcs]


def test_light_radius_keyed_only_when_picked():
    """Light Radius (point and spot): shown, not keyable like Maya's lightRadius. setKeyframe and Key All Keyable
    leave it out (nothing picked or its row picked); Key Selected with its row picked keys it; getAttr reads it."""
    for kind in ('POINT_LIGHT', 'SPOT_LIGHT'):
        ob = sk._scene(kind)
        names = [cb.shape_maya_name(ob, k[len(cb.SHAPE_PREFIX):]) for k in cb.shape_keys(ob)]
        assert "lightRadius" in names, (kind, names)
        assert abs(cmds.getAttr(f"{ob.name}.lightRadius") - cmds.getAttr(f"{cmds.shape_of(ob)}.lightRadius")) < 1e-6
        for label, entry in (("setKeyframe", lambda _ob: cmds.setKeyframe()), ("Key All Keyable", _key_all)):
            got = _run(sk._scene(kind), entry)
            assert "lightRadius" not in got and got == sk.TRANSFORM + LIGHTS[kind], (kind, label, got)
        got = _run(_picked(kind, ["lightRadius"]), _key_all)
        assert got == sk.TRANSFORM + LIGHTS[kind], (kind, "Key All Keyable, Light Radius picked", got)
        got = _run(_picked(kind, ["lightRadius"]), _key_selected)
        assert got == ["lightRadius"], (kind, "Key Selected", got)
        fcs = kit.fcurves(bpy.context.active_object.data) or ()
        assert [f.data_path for f in fcs] == ["shadow_soft_size"], (kind, [f.data_path for f in fcs])
    for kind in ('DIRECTIONAL_LIGHT', 'AREA_LIGHT'):
        ob = sk._scene(kind)
        names = [cb.shape_maya_name(ob, k[len(cb.SHAPE_PREFIX):]) for k in cb.shape_keys(ob)]
        assert names == LIGHTS[kind], (kind, names)
