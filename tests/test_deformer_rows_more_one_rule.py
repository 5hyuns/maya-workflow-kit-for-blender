"""shrinkWrap1 Envelope and softMod1 Falloff Center X / Y / Z are one attribute each, like Maya, whichever way they are
reached: the Channel Box INPUTS row, the Attribute Editor field and the script commands setAttr / getAttr (long or
short name: en, fcx / fcy / fcz) give the same value and move the same points, and Channel Box Key Selected and the
script command setKeyframe key the same curve.

- Envelope (-2..2, Maya's geometryFilter rule): each point goes from where it was toward the place the shrinkWrap
  takes it by Envelope times its weight (0: stays, 0.5: half way, 2: twice as far, -1: the other way). setAttr past
  -2..2 is Maya's error and the value stays; listAttr -k lists envelope first.
- Falloff Center (world space): the place the soft falloff starts from. A point there follows the handle all
  the way; a point farther than Falloff Radius from it doesn't move."""

from importlib import import_module

import bpy
from mathutils import Vector

import kit
import test_deformer_attrs_one_rule as da

ae_rows = import_module(kit.MODULE + ".ui.ae_rows")
cb = import_module(kit.MODULE + ".ui.channel_box")
cb_entry = import_module(kit.MODULE + ".ui.cb_entry")
cb_inputs = import_module(kit.MODULE + ".ui.cb_inputs")
cb_keys = import_module(kit.MODULE + ".ui.cb_keys")
cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
compat = import_module(kit.MODULE + ".compat")
deformers = import_module(kit.MODULE + ".operators.deformers")


def _points(ob):
    """The deformed points of ``ob`` in world space."""
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        return [ob.matrix_world @ v.co for v in me.vertices]
    finally:
        ev.to_mesh_clear()


def _far(a, b):
    return max((p - q).length for p, q in zip(a, b))


def _display(metres):
    return cb_entry.to_display(metres, "LENGTH", bpy.context.scene)


def _row_index(ob, key):
    return next(i for i, (_k, a) in enumerate(ae_rows.tab_inputs(ob)) if a.key == key)


def _entries(node, key, short):
    """{entry name: function(ob, md, value)} that set attribute ``key`` of ``node`` to a number."""
    def cb_row(ob, md, v):
        a = deformers.attr(md, deformers.PREFIX + key)
        da._type_cb(ob, md, a, repr(float(v)))

    def ae_field(ob, md, v):
        da._show(ob, md)
        a = deformers.attr(md, deformers.PREFIX + key)
        da._type_ae(ob, _row_index(ob, key), a, repr(float(v)))

    return {
        "Channel Box INPUTS row": cb_row,
        "Attribute Editor field": ae_field,
        "setAttr long name": lambda ob, md, v: cmds.setAttr(f"{node}.{key}", v),
        "setAttr short name": lambda ob, md, v: cmds.setAttr(f"{node}.{short}", v),
    }


def _raises(run, text):
    try:
        run()
    except RuntimeError as e:
        assert str(e) == text, (str(e), text)
    else:
        raise AssertionError(f"no error: {text}")


def _curve(ob, md, prop, index=-1):
    """(data path, index, [(frame, value)]) of the curve on ``md``'s ``prop`` on ``ob``, or None."""
    fcs = compat.id_fcurve_collection(ob)
    if fcs is None:
        return None
    path = md.path_from_id() + (prop if prop.startswith("[") else "." + prop)
    for fc in fcs:
        if fc.data_path == path and (index < 0 or fc.array_index == index):
            return fc.data_path, fc.array_index, [(round(k.co.x, 4), round(k.co.y, 5)) for k in fc.keyframe_points]
    return None


def _key_both_ways(make, node, key, short, value, prop, index=-1):
    """The curve Channel Box Key Selected sets on the row, and the ones setKeyframe node.attr / -at short set."""
    got = {}
    for how in ("Channel Box Key Selected", "setKeyframe node.attr", "setKeyframe -at short"):
        for a in list(bpy.data.actions):
            bpy.data.actions.remove(a)
        ob, md = make()
        bpy.context.scene.frame_set(4)
        cmds.setAttr(f"{node}.{key}", value)
        if how == "Channel Box Key Selected":
            ch = cb_keys.input_key(md.type, cb_inputs._nth_of_type(ob, md), deformers.PREFIX + key)
            cb.set_open(ob, cb.mod_node(md))
            assert cb.has_channel(ob, ch), ch
            cb.set_selected_channels([ch])
            res = bpy.ops.allset.cb_key_selected()
            assert res & {'FINISHED'}, res
        elif how == "setKeyframe node.attr":
            assert cmds.setKeyframe(f"{node}.{key}") == 1
        else:
            assert cmds.setKeyframe(node, at=short) == 1
        got[how] = _curve(ob, md, prop, index)
        assert got[how] is not None and got[how][2] == [(4.0, round(got[how][2][0][1], 5))], (how, got[how])
    first = next(iter(got.values()))
    assert all(g == first for g in got.values()), got
    return first


# --- shrinkWrap1 Envelope ------------------------------------------------------------------------------------------

def _shrink_wrap():
    ob, md = da._scene("shrinkWrap")
    cmds.setAttr("shrinkWrap1.projection", 4)          # Closest: every point moves onto the sphere
    return ob, md


def test_shrink_wrap_envelope_rows():
    ob, md = _shrink_wrap()
    rows = [a.key for a in deformers.attrs(md)]
    assert rows[0] == "envelope", rows
    assert cmds.listAttr("shrinkWrap1", k=True)[0] == "envelope", cmds.listAttr("shrinkWrap1", k=True)
    assert abs(cmds.getAttr("shrinkWrap1.envelope") - 1.0) < 1e-6
    assert abs(cmds.getAttr("shrinkWrap1.en") - 1.0) < 1e-6
    da._show(ob, md)
    assert ae_rows.tab_inputs(ob)[0][1].label == "Envelope"


def test_shrink_wrap_envelope_moves_the_points_like_maya():
    ob, md = _shrink_wrap()
    full = _points(ob)
    cmds.setAttr("shrinkWrap1.envelope", 0)
    rest = _points(ob)
    assert _far(full, rest) > 0.1, _far(full, rest)
    for v in (0.5, 2.0, -1.0, 0.0, 1.0):
        want = [r + (f - r) * v for r, f in zip(rest, full)]
        for how, entry in _entries("shrinkWrap1", "envelope", "en").items():
            ob, md = _shrink_wrap()
            entry(ob, md, v)
            assert abs(cmds.getAttr("shrinkWrap1.envelope") - v) < 1e-6, (how, v)
            assert abs(deformers.attr(md, deformers.PREFIX + "envelope").get(md) - v) < 1e-6, (how, v)
            assert _far(_points(ob), want) < 1e-4, (how, v, _far(_points(ob), want))
    # past Maya's hard limits: the error, the value stays
    ob, md = _shrink_wrap()
    cmds.setAttr("shrinkWrap1.envelope", 0.5)
    _raises(lambda: cmds.setAttr("shrinkWrap1.envelope", 2.5),
            "setAttr: Cannot set the attribute 'shrinkWrap1.envelope' past its maximum value of 2.")
    _raises(lambda: cmds.setAttr("shrinkWrap1.en", -3),
            "setAttr: Cannot set the attribute 'shrinkWrap1.envelope' below its minimum value of -2.")
    assert abs(cmds.getAttr("shrinkWrap1.envelope") - 0.5) < 1e-6


def test_shrink_wrap_envelope_keys():
    swn = import_module(kit.MODULE + ".operators.shrink_wrap_nodes")
    _shrink_wrap()
    prop = swn.path("Envelope")
    got = _key_both_ways(_shrink_wrap, "shrinkWrap1", "envelope", "en", 0.25, prop)
    assert got[2] == [(4.0, 0.25)], got


# --- softMod1 Falloff Center X / Y / Z -----------------------------------------------------------------------------

def _soft_mod():
    ob, md = da._scene("softMod")
    cmds.setAttr("softMod1.falloffRadius", _display(1.0))     # 1 m: reaches no other corner of the 2 m cube
    return ob, md


def test_soft_mod_falloff_center_rows():
    ob, md = _soft_mod()
    keys = [a.key for a in deformers.attrs(md)]
    assert keys == ["envelope", "falloffRadius", "falloffCenterX", "falloffCenterY", "falloffCenterZ"], keys
    assert cmds.listAttr("softMod1", k=True) == keys, cmds.listAttr("softMod1", k=True)
    assert cmds.listAttr("softMod1", k=True, sn=True) == ["en", "fr", "fcx", "fcy", "fcz"]
    # made at the middle of the points: the handle's place
    handle = bpy.data.objects["softMod1Handle"]
    for i, axis in enumerate("XYZ"):
        want = _display(handle.matrix_world.translation[i])
        assert abs(cmds.getAttr(f"softMod1.falloffCenter{axis}") - want) < 1e-4, axis


def test_soft_mod_falloff_center_moves_the_points_like_maya():
    corner = Vector((1.0, 1.0, 1.0))
    for how_x, entry in _entries("softMod1", "falloffCenterX", "fcx").items():
        ob, md = _soft_mod()
        rest = _points(ob)
        # every axis through the same entry kind (X by the entry under test, Y / Z by the same kind)
        entry(ob, md, _display(corner.x))
        _entries("softMod1", "falloffCenterY", "fcy")[how_x](ob, md, _display(corner.y))
        _entries("softMod1", "falloffCenterZ", "fcz")[how_x](ob, md, _display(corner.z))
        for axis, c in zip("XYZ", corner):
            assert abs(cmds.getAttr(f"softMod1.falloffCenter{axis}") - _display(c)) < 1e-4, (how_x, axis)
        assert (ob.matrix_world @ md.center - corner).length < 1e-5, (how_x, md.center)
        handle = bpy.data.objects["softMod1Handle"]
        handle.location += Vector((0.0, 0.0, 0.5))
        got = _points(ob)
        for r, g in zip(rest, got):
            if (r - corner).length < 1e-5:
                assert (g - r - Vector((0.0, 0.0, 0.5))).length < 1e-5, (how_x, r, g)   # all the way
            else:
                assert (g - r).length < 1e-6, (how_x, r, g)       # farther than the radius: stays


def test_soft_mod_falloff_center_keys():
    got = _key_both_ways(_soft_mod, "softMod1", "falloffCenterY", "fcy", _display(0.75), "center", 1)
    assert got[1] == 1, got

