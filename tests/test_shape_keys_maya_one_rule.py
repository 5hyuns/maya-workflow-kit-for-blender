"""Keys on a shape's attributes follow one rule, like Maya. With a transform selected, the script command setKeyframe
(no attribute named; also with -time, or with the transform named) keys the transform's channels and the keyable
attributes of its shape: a camera's Horizontal / Vertical Film Aperture, Focal Length, Lens Squeeze Ratio, F Stop,
Focus Distance, Shutter Angle and Center Of Interest; a light's Color R / G / B, Intensity, Use Ray Trace Shadows,
Shad Color R / G / B, Use Depth Map Shadows and Dmap Bias, a spot light's Cone Angle, Penumbra Angle and Dropoff too.
A locator and a polygon cube: the transform only. Channel Box Key All Keyable keys the same. The S key and Key > Set
Key key with -shape 0: the transform's channels only. With the shape named (setKeyframe cameraShape1): its
attributes only. The script commands reach a shape's attributes by their names on the transform or on the shape
(camera1.focalLength, cameraShape1.focalLength, pointLight1.color, spotLight1.coneAngle)."""

import math
from importlib import import_module

import bpy

import kit
import test_owner_routes as routes

cb = import_module(kit.MODULE + ".ui.channel_box")
cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
time_keys = import_module(kit.MODULE + ".operators.time_keys")
cb_entry = import_module(kit.MODULE + ".ui.cb_entry")

TRANSFORM = ["translateX", "translateY", "translateZ", "rotateX", "rotateY", "rotateZ",
             "scaleX", "scaleY", "scaleZ", "visibility"]
_MAIN_NAMES = dict(zip(("tx", "ty", "tz", "rx", "ry", "rz", "sx", "sy", "sz", "v"), TRANSFORM))
LIGHT = ["colorR", "colorG", "colorB", "intensity", "useRayTraceShadows", "shadColorR", "shadColorG", "shadColorB",
         "useDepthMapShadows", "dmapBias"]
# Maya's keyable shape attributes of each new node (Create menu)
SHAPE = {
    'CAMERA': ["horizontalFilmAperture", "verticalFilmAperture", "focalLength", "lensSqueezeRatio", "fStop",
               "focusDistance", "shutterAngle", "centerOfInterest"],
    'POINT_LIGHT': LIGHT,
    'SPOT_LIGHT': LIGHT + ["coneAngle", "penumbraAngle", "dropoff"],
    'LOCATOR': [],
    'CUBE': [],
}


def _scene(kind):
    """A new ``kind`` alone in the scene, selected, at frame 1, no channels picked."""
    routes._clean()
    for coll in (bpy.data.lights, bpy.data.cameras, bpy.data.meshes):
        for d in list(coll):
            if not d.users:
                coll.remove(d)
    assert bpy.ops.allset.create(kind=kind) == {'FINISHED'}
    ob = bpy.context.active_object
    routes._pick(ob)
    cb.set_selected_channels([])
    return ob


def _keyed(ob):
    """Maya names of the channels and shape attributes that have a curve."""
    out = [_MAIN_NAMES[k] for k in _MAIN_NAMES if cb.channel_fcurves(ob, k)]
    for k in cb.shape_keys(ob):
        if cb.channel_fcurves(ob, k):
            out.append(cb.shape_maya_name(ob, k[len(cb.SHAPE_PREFIX):]))
    return out


def _key_times(ob):
    """Every key time on the object and its data."""
    times = set()
    for owner in (ob, ob.data):
        for fc in (kit.fcurves(owner) or ()) if owner is not None else ():
            times.update(round(kp.co.x, 3) for kp in fc.keyframe_points)
    return sorted(times)


def _run(kind, entry):
    ob = _scene(kind)
    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        count = entry(ob)
    return ob, count


def test_set_keyframe_keys_the_shape():
    """setKeyframe with a transform selected, with -t 10 and with the transform named: transform + shape."""
    for kind, shape in SHAPE.items():
        want = TRANSFORM + shape
        for label, entry, frame in (("setKeyframe", lambda ob: cmds.setKeyframe(), 1.0),
                                    ("setKeyframe -t 10", lambda ob: cmds.setKeyframe(t=10), 10.0),
                                    ("setKeyframe camera1", lambda ob: cmds.setKeyframe(ob.name), 1.0)):
            ob, count = _run(kind, entry)
            got = _keyed(ob)
            assert got == want, (kind, label, got, want)
            assert count == len(want), (kind, label, count, len(want))
            assert _key_times(ob) == [frame], (kind, label, _key_times(ob))


def test_key_all_keyable_keys_what_set_keyframe_keys():
    """Channel Box Key All Keyable (no channel picked) = setKeyframe: transform + shape."""
    for kind, shape in SHAPE.items():
        ob, _n = _run(kind, lambda ob: routes._ok(bpy.ops.allset.cb_key_all()))
        by_cb = _keyed(ob)
        ob, _n = _run(kind, lambda ob: cmds.setKeyframe())
        assert by_cb == _keyed(ob) == TRANSFORM + shape, (kind, by_cb, _keyed(ob))


def test_s_and_set_key_key_the_transform_only():
    """S, Key > Set Key and setKeyframe -shape 0: the transform's ten channels, no shape attribute."""
    entries = {
        "S": routes._key("Object Mode", 'S'),
        "Key > Set Key": routes._menu("Key/Set Key"),
        "setKeyframe -shape 0": lambda _ob: cmds.setKeyframe(shape=False),
    }
    for kind in SHAPE:
        for label, entry in entries.items():
            ob, _n = _run(kind, entry)
            got = _keyed(ob)
            assert got == TRANSFORM, (kind, label, got)


def test_set_keyframe_on_the_shape_keys_its_attributes_only():
    """setKeyframe cameraShape1 (and -t 10): the shape's keyable attributes, nothing on the transform."""
    for kind, shape in SHAPE.items():
        for t in (None, 10):
            def entry(ob, t=t):
                name = cmds.shape_of(ob)
                return cmds.setKeyframe(name) if t is None else cmds.setKeyframe(name, t=t)
            ob, count = _run(kind, entry)
            got = _keyed(ob)
            assert got == shape, (kind, t, got, shape)
            assert count == len(shape), (kind, t, count)


def test_shape_attribute_names():
    """getAttr / setAttr / setKeyframe on a shape's attributes by their Maya names, on the transform or the shape:
    the same SHAPES rows the Channel Box shows, in its units."""
    scene = bpy.context.scene
    ob = _scene('CAMERA')
    shape = cmds.shape_of(ob)
    cmds.setAttr(f"{ob.name}.focalLength", 50)
    assert abs(ob.data.lens - 50) < 1e-6, ob.data.lens
    assert abs(cmds.getAttr(f"{shape}.focalLength") - 50) < 1e-6
    cmds.setAttr(f"{shape}.focusDistance", 7)
    shown = cb_entry.to_display(cb.get_value(ob, "sh:maya:focusDistance"), "LENGTH", scene)
    assert abs(shown - 7) < 1e-6 and abs(cmds.getAttr(f"{ob.name}.focusDistance") - 7) < 1e-6, shown
    for attr, value in (("horizontalFilmAperture", 1.5), ("lensSqueezeRatio", 2.0), ("fStop", 8.0),
                        ("shutterAngle", 90.0), ("centerOfInterest", 12.0)):
        cmds.setAttr(f"{ob.name}.{attr}", value)
        assert abs(cmds.getAttr(f"{shape}.{attr}") - value) < 1e-4, (attr, cmds.getAttr(f"{shape}.{attr}"))
    assert cmds.objExists(f"{ob.name}.focalLength") and cmds.objExists(f"{shape}.fStop")
    assert cmds.setKeyframe(f"{ob.name}.focalLength", t=10, v=35) == 1
    assert _keyed(ob) == ["focalLength"], _keyed(ob)
    assert abs(cmds.getAttr(f"{ob.name}.focalLength", t=10) - 35) < 1e-4

    ob = _scene('POINT_LIGHT')
    shape = cmds.shape_of(ob)
    cmds.setAttr(f"{ob.name}.color", 1, 0.5, 0)
    assert [round(c, 4) for c in ob.data.color] == [1.0, 0.5, 0.0], tuple(ob.data.color)
    assert [tuple(round(c, 4) for c in cmds.getAttr(f"{shape}.color")[0])] == [(1.0, 0.5, 0.0)]
    assert abs(cmds.getAttr(f"{ob.name}.colorG") - 0.5) < 1e-4
    cmds.setAttr(f"{shape}.intensity", 4)
    assert abs(cmds.getAttr(f"{ob.name}.in") - 4) < 1e-6
    cmds.setAttr(f"{ob.name}.shadColor", 0.2, 0.3, 0.4)
    assert abs(cmds.getAttr(f"{shape}.shadColorB") - 0.4) < 1e-4
    cmds.setAttr(f"{ob.name}.useDepthMapShadows", True)
    assert cmds.getAttr(f"{shape}.useDepthMapShadows") is True
    assert cmds.setKeyframe(f"{ob.name}.color") == 3
    assert _keyed(ob) == ["colorR", "colorG", "colorB"], _keyed(ob)

    ob = _scene('SPOT_LIGHT')
    shape = cmds.shape_of(ob)
    cmds.setAttr(f"{shape}.coneAngle", 30)
    assert abs(cmds.getAttr(f"{ob.name}.coneAngle") - 30) < 1e-3, cmds.getAttr(f"{ob.name}.coneAngle")
    cmds.setAttr(f"{ob.name}.dropoff", 2)
    assert abs(cmds.getAttr(f"{shape}.dropoff") - 2) < 1e-6
    assert cmds.setKeyframe(ob.name, at="dropoff") == 1
    assert "dropoff" in _keyed(ob), _keyed(ob)

    ob = _scene('POINT_LIGHT')
    for attr in ("coneAngle", "dropoff", "focalLength"):
        try:
            cmds.getAttr(f"{ob.name}.{attr}")
        except ValueError:
            continue
        raise AssertionError(f"a point light has no {attr}")
    assert not math.isnan(cmds.getAttr(f"{ob.name}.dmapBias"))
