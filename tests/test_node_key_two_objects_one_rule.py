"""A deformer node on two objects has one animation per attribute, like Maya: Deform > Lattice on pCube1 and pCube2
makes one ffd1, and a key set on ffd1 Envelope (Channel Box Key Selected / Breakdown Selected / Key All Keyable, the S
key with the node open, Key > Set Key on Animated, Auto Key after a value typed in the Channel Box or the Attribute
Editor or a Ctrl+drag on the Attribute Editor field) keys it on both cubes at the same time with the same value and
tangents. Delete Selected, Mute Selected and Break Connections on the attribute act on both too."""

import types
from importlib import import_module

import bpy

import kit
import test_ae_deformer_drag_one_rule as dd
import test_lattice_two_objects_one_rule as lt

ae_nodes = import_module(kit.MODULE + ".ui.ae_nodes")
compat = import_module(kit.MODULE + ".compat")
ae_rows = import_module(kit.MODULE + ".ui.ae_rows")
cb = import_module(kit.MODULE + ".ui.channel_box")
cb_inputs = import_module(kit.MODULE + ".ui.cb_inputs")
cb_keys = import_module(kit.MODULE + ".ui.cb_keys")

NAME = "maya:envelope"
PATH = 'modifiers["ffd1"].strength'


def _scene():
    """pCube1 and pCube2 deformed by one ffd1 (Deform > Lattice), only pCube1 picked, ffd1 Envelope picked in its
    Channel Box and ffd1 open there; the current time 1."""
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    cubes, lat = lt._made("Deform > Lattice")
    bpy.context.scene.allset_auto_key = False
    bpy.context.scene.frame_set(1)
    lt._pick(cubes[0])
    md = cubes[0].modifiers["ffd1"]
    cb.set_open(cubes[0], cb.mod_node(md))
    key = cb_keys.input_key(md.type, cb_inputs._nth_of_type(cubes[0], md), NAME)
    assert cb.has_channel(cubes[0], key), key
    cb.set_selected_channels([key])
    return cubes, lat, key


def _curves(cubes):
    """ffd1 Envelope's F-curve on each cube (None: none)."""
    out = []
    for ob in cubes:
        fcs = compat.id_fcurve_collection(ob)
        out.append(None if fcs is None else fcs.find(PATH))
    return out


def _shape(fc):
    if fc is None:
        return None
    return [(round(kp.co.x, 4), round(kp.co.y, 5), kp.interpolation, kp.handle_left_type, kp.handle_right_type,
             round(kp.handle_left.x, 4), round(kp.handle_left.y, 5), round(kp.handle_right.x, 4),
             round(kp.handle_right.y, 5), kp.type) for kp in fc.keyframe_points]


def _same_on_both(cubes, what):
    a, b = (_shape(fc) for fc in _curves(cubes))
    assert a is not None and a == b, (what, a, b)
    return a


def _ok(res):
    assert res & {'FINISHED', 'RUNNING_MODAL'}, res


def _type_cb(cubes, text):
    md = cubes[0].modifiers["ffd1"]
    row = types.SimpleNamespace(kind="INPUT", name=NAME, mod_type=md.type, nth=cb_inputs._nth_of_type(cubes[0], md))
    assert cb.apply_row_entry(row, text) >= 1


def _ae_tab(ob):
    tab = next(k for k, label, _t in ae_nodes.tabs(ob) if label == "ffd1")
    wm = bpy.context.window_manager
    wm.allset_ae_tab, wm.allset_ae_kind = tab, tab.split(":", 1)[0]
    assert ae_nodes.current_tab(bpy.context, ob) == tab, tab


def _type_ae(cubes, text):
    _ae_tab(cubes[0])
    setattr(cubes[0], ae_rows.INPUT_TEXT.format(0), text)


def _drag_ae(cubes, _text):
    _ae_tab(cubes[0])
    with dd._view3d():
        assert dd._drag(dd._field(cubes[0], 0), dd.PIXELS)[0] == {'FINISHED'}


def _s_key(_cubes):
    with dd._view3d():
        _ok(bpy.ops.allset.set_key())


# Entries that set a key on the picked attribute at the current time
KEY_ENTRIES = {
    "Channel Box Key Selected": lambda _c: _ok(bpy.ops.allset.cb_key_selected()),
    "Channel Box Breakdown Selected": lambda _c: _ok(bpy.ops.allset.cb_breakdown_selected()),
    "Channel Box Key All Keyable": lambda _c: _ok(bpy.ops.allset.cb_key_all()),
    "S with ffd1 open": _s_key,
}

# Auto Key entries: a value written with Auto Key on (the attribute already keyed)
AUTO_KEY_ENTRIES = {
    "Channel Box typed value": lambda c: _type_cb(c, "0.4"),
    "Attribute Editor typed value": lambda c: _type_ae(c, "0.4"),
    "Attribute Editor Ctrl+drag": lambda c: _drag_ae(c, None),
}


def test_a_key_lands_on_both_objects():
    shapes = {}
    for name, entry in KEY_ENTRIES.items():
        cubes, _lat, _key = _scene()
        for c in cubes:
            c.modifiers["ffd1"].strength = 0.7
        entry(cubes)
        bpy.context.scene.frame_set(10)
        for c in cubes:
            c.modifiers["ffd1"].strength = 0.2
        entry(cubes)
        shapes[name] = _same_on_both(cubes, name)
        assert [k[:2] for k in shapes[name]] == [(1.0, 0.7), (10.0, 0.2)], (name, shapes[name])
    plain = shapes["Channel Box Key Selected"]
    for name in ("S with ffd1 open", "Channel Box Key All Keyable"):
        assert shapes[name] == plain, (name, shapes[name], plain)


def test_set_key_on_animated_keys_both():
    cubes, _lat, _key = _scene()
    _ok(bpy.ops.allset.cb_key_selected())
    bpy.context.scene.frame_set(10)
    for c in cubes:
        c.modifiers["ffd1"].strength = 0.3
    with dd._view3d():
        _ok(bpy.ops.allset.menu_item(item="Key/Set Key on Animated"))
    got = _same_on_both(cubes, "Set Key on Animated")
    assert [k[:2] for k in got] == [(1.0, 1.0), (10.0, 0.3)], got


def test_auto_key_keys_both():
    shapes = {}
    for name, entry in AUTO_KEY_ENTRIES.items():
        cubes, _lat, _key = _scene()
        _ok(bpy.ops.allset.cb_key_selected())          # keyed at 1 on both: Auto Key keys a keyed attribute
        bpy.context.scene.frame_set(10)
        bpy.context.scene.allset_auto_key = True
        try:
            entry(cubes)
        finally:
            bpy.context.scene.allset_auto_key = False
        value = round(cubes[0].modifiers["ffd1"].strength, 5)
        assert value != 1.0 and round(cubes[1].modifiers["ffd1"].strength, 5) == value, (name, value)
        shapes[name] = _same_on_both(cubes, name)
        assert [k[:2] for k in shapes[name]] == [(1.0, 1.0), (10.0, value)], (name, shapes[name])


def _keyed_both():
    cubes, lat, key = _scene()
    _ok(bpy.ops.allset.cb_key_selected())
    bpy.context.scene.frame_set(10)
    for c in cubes:
        c.modifiers["ffd1"].strength = 0.2
    _ok(bpy.ops.allset.cb_key_selected())
    _same_on_both(cubes, "keyed")
    return cubes, lat, key


def test_delete_mute_and_break_act_on_both():
    cubes, _lat, _key = _keyed_both()
    _ok(bpy.ops.allset.cb_mute(mute=True))
    assert [fc.mute for fc in _curves(cubes)] == [True, True]
    _ok(bpy.ops.allset.cb_mute(mute=False))
    assert [fc.mute for fc in _curves(cubes)] == [False, False]
    _ok(bpy.ops.allset.cb_delete_keys())
    assert _curves(cubes) == [None, None], _curves(cubes)

    cubes, _lat, _key = _keyed_both()
    bpy.context.scene.frame_set(1)
    _ok(bpy.ops.allset.cb_break_connections())
    assert _curves(cubes) == [None, None], _curves(cubes)
    # the attribute keeps the value it showed
    assert [round(c.modifiers["ffd1"].strength, 5) for c in cubes] == [1.0, 1.0]


def test_the_lattice_keys_the_node_too():
    """With ffd1Lattice the lead, Key Selected on ffd1 Envelope keys both cubes."""
    cubes, lat, _key = _scene()
    lt._pick(lat)
    md = cb_inputs.shown_inputs(lat)[0]
    key = cb_keys.input_key(md.type, cb_inputs._nth_of_type(lat, md), NAME)
    cb.set_selected_channels([key])
    _ok(bpy.ops.allset.cb_key_selected())
    got = _same_on_both(cubes, "lattice lead")
    assert [k[:2] for k in got] == [(1.0, 1.0)], got
