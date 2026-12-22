"""Translate / Rotate / Scale values follow one rule in every entry, like Maya: the Channel Box, the Attribute
Editor fields and the script commands setAttr, move, rotate, scale and xform write each channel through the Channel
Box's value owner (cb_values.write_channel). A locked channel keeps its value (move / rotate / xform skip it with no
message, setAttr raises), Rotate Y = 30 gives the same three numbers in every entry and every rotate order, a
quaternion node turns by its Rotate X / Y / Z, and the Attribute Editor changes only the node it shows."""
from importlib import import_module
import math

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
ae_rows = import_module(kit.MODULE + ".ui.ae_rows")
dag = import_module(kit.MODULE + ".operators.dag")


def _clean():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    cb.set_selected_channels([])


def _cube(name="pCube1"):
    me = bpy.data.meshes.new(name.replace("pCube", "pCubeShape"))
    me.from_pydata([(-.5, -.5, -.5), (.5, .5, .5)], [], [])
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _pick(*obs):
    dag.set_picked(bpy.context, list(obs))
    bpy.context.view_layer.objects.active = obs[-1]
    bpy.context.view_layer.update()


class _Layout:
    """Records the fields an Attribute Editor body draws: (owner, property)."""

    def __init__(self, out):
        self.out = out
        self.enabled = self.alert = True

    def column(self, **_k):
        return self

    def row(self, **_k):
        return self

    def split(self, **_k):
        return self

    def label(self, **_k):
        pass

    def prop(self, owner, name, **_k):
        self.out.append((owner, name))


def _ae_field(ob, key):
    """The Attribute Editor's Translate / Rotate / Scale field of ``key`` drawn for ``ob``: (owner, property)."""
    out = []
    ae_rows.draw_transform_channels(_Layout(out), bpy.context, ob)
    keys = [k for k, *_r in cb.MAIN[:9]]
    assert len(out) == 9, out
    return out[keys.index(key)]


def _type_ae(ob, key, text):
    owner, name = _ae_field(ob, key)
    setattr(owner, name, text)


def _maya(ob, attr):
    return [round(v, 4) for v in cmds.getAttr(f"{ob.name}.{attr}")[0]]


# --- the entries: each sets one Maya value on one channel --------------------------------------------------------

_ATTR = {"tx": "translateX", "ty": "translateY", "tz": "translateZ", "rx": "rotateX", "ry": "rotateY",
         "rz": "rotateZ", "sx": "scaleX", "sy": "scaleY", "sz": "scaleZ"}


def _by_channel_box(ob, key, value):
    _pick(ob)
    cb.apply_entry(key, f"{value:g}")


def _by_ae(ob, key, value):
    _pick(ob)
    _type_ae(ob, key, f"{value:g}")


def _by_set_attr(ob, key, value):
    cmds.setAttr(f"{ob.name}.{_ATTR[key]}", value)


def _by_command(ob, key, value):
    """move / rotate / scale -a with the node's other two channels as they are."""
    group = key[0]
    attr = {"t": "translate", "r": "rotate", "s": "scale"}[group]
    now = list(cmds.getAttr(f"{ob.name}.{attr}")[0])
    now["xyz".index(key[1])] = value
    {"t": cmds.move, "r": cmds.rotate, "s": cmds.scale}[group](*now, ob.name, a=True)


def _by_xform(ob, key, value):
    group = key[0]
    attr = {"t": "translate", "r": "rotate", "s": "scale"}[group]
    now = list(cmds.getAttr(f"{ob.name}.{attr}")[0])
    now["xyz".index(key[1])] = value
    cmds.xform(ob.name, **{{"t": "t", "r": "ro", "s": "s"}[group]: now})


ENTRIES = {"Channel Box": _by_channel_box, "Attribute Editor": _by_ae, "setAttr": _by_set_attr,
           "move / rotate / scale": _by_command, "xform": _by_xform}


def _blender_values(ob):
    q = ob.rotation_quaternion
    return tuple(round(v, 6) for v in (*ob.location, *ob.rotation_euler, *q, *ob.scale))


# --- tests ---------------------------------------------------------------------------------------------------------

def test_every_entry_writes_the_same_blender_values():
    for key, value in (("tx", 2.5), ("tz", -1.25), ("ry", 30.0), ("rx", -15.0), ("sx", 2.0), ("sz", 0.5)):
        got = {}
        for name, entry in ENTRIES.items():
            _clean()
            ob = _cube()
            ob.location = (0.1, 0.2, 0.3)
            ob.rotation_euler = (math.radians(20), 0.0, math.radians(10))
            entry(ob, key, value)
            got[name] = _blender_values(ob)
            assert abs(cmds.getAttr(f"pCube1.{_ATTR[key]}") - value) < 1e-4, (key, name, cmds.getAttr(
                f"pCube1.{_ATTR[key]}"))
        assert len(set(got.values())) == 1, (key, got)


def test_locked_translate_x():
    """Maya: move -a / -r and xform -t skip a locked translateX with no message; setAttr raises."""
    for name, run, want in (
            ("move -a", lambda: cmds.move(5, 0, 0, "pCube1", a=True), [0, 0, 0]),
            ("move -r", lambda: cmds.move(1, 1, 1, "pCube1", r=True), [0, 1, 1]),
            ("xform -t", lambda: cmds.xform("pCube1", t=(5, 0, 0)), [0, 0, 0]),
            ("Channel Box", lambda: _by_channel_box(bpy.data.objects["pCube1"], "tx", 5), [0, 0, 0]),
            ("Attribute Editor", lambda: _by_ae(bpy.data.objects["pCube1"], "tx", 5), [0, 0, 0])):
        _clean()
        ob = _cube()
        cmds.setAttr("pCube1.tx", lock=True)
        assert ob.lock_location[0]
        run()
        assert _maya(ob, "translate") == want, (name, _maya(ob, "translate"))
    try:
        cmds.setAttr("pCube1.tx", 5)
    except RuntimeError as error:
        assert "locked or connected" in str(error), error
    else:
        raise AssertionError("setAttr on a locked channel must raise")
    assert _maya(bpy.data.objects["pCube1"], "translate") == [0, 0, 0]


def test_locked_rotate_y():
    """Maya: rotate -a / -r and xform -ro skip a locked rotateY with no message."""
    for name, run, want in (
            ("rotate -a", lambda: cmds.rotate(0, 45, 0, "pCube1", a=True), [0, 0, 0]),
            ("rotate -r y", lambda: cmds.rotate(0, 10, 0, "pCube1", r=True), [0, 0, 0]),
            ("rotate -r", lambda: cmds.rotate(10, 10, 10, "pCube1", r=True), [10, 0, 10]),
            ("xform -ro", lambda: cmds.xform("pCube1", ro=(0, 45, 0)), [0, 0, 0])):
        for mode in ('XYZ', 'QUATERNION'):
            _clean()
            ob = _cube()
            ob.rotation_mode = mode
            cmds.setAttr("pCube1.ry", lock=True)
            run()
            assert _maya(ob, "rotate") == want, (name, mode, _maya(ob, "rotate"))


def test_rotate_y_30_in_every_rotate_order():
    """Maya: from (20, 0, 10), Rotate Y = 30 in the Channel Box, the AE, setAttr or xform -ro gives (20, 30, 10)
    in rotate order xyz and zxy alike; rotate 0 30 0 -a sets all three channels: (0, 30, 0)."""
    for order in ('XYZ', 'ZXY', 'QUATERNION'):
        for name, entry in ENTRIES.items():
            _clean()
            ob = _cube()
            ob.rotation_mode = order
            cmds.setAttr("pCube1.rotate", 20, 0, 10)
            if name == "move / rotate / scale":
                cmds.rotate(0, 30, 0, "pCube1", a=True)
                want = [0, 30, 0]
            else:
                entry(ob, "ry", 30.0)
                want = [20, 30, 10]
            assert _maya(ob, "rotate") == want, (order, name, _maya(ob, "rotate"))


def test_quaternion_node_turns_like_the_channel_box():
    """A quaternion node: rotate / xform / setAttr turn it the way the Channel Box does (not the unused Euler)."""
    quats = {}
    for name, entry in ENTRIES.items():
        _clean()
        ob = _cube()
        ob.rotation_mode = 'QUATERNION'
        entry(ob, "ry", 30.0)
        assert tuple(ob.rotation_euler) == (0.0, 0.0, 0.0), name
        quats[name] = tuple(round(v, 6) for v in ob.rotation_quaternion)
    assert len(set(quats.values())) == 1 and quats["setAttr"] != (1.0, 0.0, 0.0, 0.0), quats
    _clean()
    ob = _cube()
    ob.rotation_mode = 'QUATERNION'
    cmds.rotate(0, 10, 0, "pCube1", r=True)
    cmds.rotate(0, 20, 0, "pCube1", r=True)
    assert tuple(round(v, 6) for v in ob.rotation_quaternion) == quats["setAttr"]


def test_attribute_editor_changes_only_its_node():
    """Maya: pCube1 and pCube2 picked, the AE showing pCube2: Translate X = 3 in the AE changes pCube2 only; the
    Channel Box changes both."""
    _clean()
    a, b = _cube(), _cube("pCube2")
    _pick(a, b)
    for shown in (b, a):           # the lead, and a node that is not the lead
        for ob in (a, b):
            ob.location.x = 0.0
        _type_ae(shown, "tx", "3")
        other = a if shown is b else b
        assert cmds.getAttr(f"{shown.name}.tx") == 3.0 and cmds.getAttr(f"{other.name}.tx") == 0.0, shown.name
    for ob in (a, b):
        ob.location.x = 0.0
    cb.apply_entry("tx", "3")
    assert cmds.getAttr("pCube1.tx") == 3.0 and cmds.getAttr("pCube2.tx") == 3.0


def test_attribute_editor_field_is_one_channel():
    """The AE field of a node changes only its own channel, also when the Channel Box has several channels
    selected."""
    _clean()
    a, b = _cube(), _cube("pCube2")
    _pick(a, b)
    cb.set_selected_channels(["tx", "ty"])
    _type_ae(a, "tx", "3")
    assert _maya(a, "translate") == [3, 0, 0], _maya(a, "translate")
    cb.set_selected_channels([])


def test_attribute_editor_rows_of_a_quaternion_node_are_rotate_x_y_z():
    _clean()
    ob = _cube()
    ob.rotation_mode = 'QUATERNION'
    _pick(ob)
    out = []
    ae_rows.draw_transform_channels(_Layout(out), bpy.context, ob)
    assert [n for _o, n in out] == [ae_rows.NODE_FIELD.format(k) for k, *_r in cb.MAIN[:9]], out
    cmds.setAttr("pCube1.ry", 30)
    owner, name = _ae_field(ob, "ry")
    assert float(getattr(owner, name)) == 30.0, getattr(owner, name)
