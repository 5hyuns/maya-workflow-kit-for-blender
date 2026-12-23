"""A deformer node is one node whichever editor shows it, like Maya: the Attribute Editor tab of ffd1, deltaMush1,
wrap1, proximityWrap1, shrinkWrap1, cluster1, softMod1, textureDeformer1 and wire1 shows the attributes the Channel
Box INPUTS shows (same names, same values) and a value typed in either lands the same way. A lattice shows the ffd1
it drives as a tab of its own (ffd1Lattice | ffd1LatticeShape | ffd1). The script command listHistory lists the same
deformer nodes as the INPUTS: listHistory pCube1 = pCubeShape1 ffd1 polyCube1 ffd1LatticeShape, -pdo = ffd1 polyCube1,
listHistory ffd1Lattice = ffd1LatticeShape."""

import types
from importlib import import_module

import bpy

import kit

ae_nodes = import_module(kit.MODULE + ".ui.ae_nodes")
ae_rows = import_module(kit.MODULE + ".ui.ae_rows")
cb = import_module(kit.MODULE + ".ui.channel_box")
cb_entry = import_module(kit.MODULE + ".ui.cb_entry")
cb_inputs = import_module(kit.MODULE + ".ui.cb_inputs")
cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
dag = import_module(kit.MODULE + ".operators.dag")
deformers = import_module(kit.MODULE + ".operators.deformers")


def _clean():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.scene.allset_auto_key = False
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for data in (bpy.data.curves, bpy.data.meshes, bpy.data.lattices):
        for d in list(data):
            data.remove(d)
    wm = bpy.context.window_manager
    wm.allset_ae_tab, wm.allset_ae_kind = "", ""
    bpy.context.view_layer.update()


def _pick(*obs):
    dag.set_picked(bpy.context, list(obs))
    bpy.context.view_layer.objects.active = obs[-1]
    bpy.context.view_layer.update()


def _cube(name="pCube1", x=0.0):
    bpy.ops.mesh.primitive_cube_add(location=(x, 0, 0))
    ob = bpy.context.active_object
    ob.name = name
    return ob


def _ok(res):
    assert res == {'FINISHED'}, res


def _with_driver(kind, driver):
    def make(ob):
        drv = driver()
        _pick(ob, drv)
        _ok(bpy.ops.allset.deformer(kind=kind))
    return make


def _sphere():
    bpy.ops.mesh.primitive_uv_sphere_add(radius=3.0)
    return bpy.context.active_object


def _curve():
    data = bpy.data.curves.new("curve1", 'CURVE')
    data.dimensions = '3D'
    sp = data.splines.new('NURBS')
    sp.points.add(3)
    for i, p in enumerate(sp.points):
        p.co = (-1.5 + i, 0.0, 1.0, 1.0)
    ob = bpy.data.objects.new("curve1", data)
    bpy.context.collection.objects.link(ob)
    return ob


def _plain(kind):
    def make(ob):
        _pick(ob)
        _ok(bpy.ops.allset.deformer(kind=kind))
    return make


def _op(name):
    def make(ob):
        if name == "soft_mod":
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='SELECT')
        _pick(ob)
        _ok(getattr(bpy.ops.allset, name)())
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
    return make


# Maya node base -> how the kit makes it on pCube1
MAKE = {
    "ffd": _plain('LATTICE'), "deltaMush": _plain('DELTA_MUSH'), "wrap": _with_driver('WRAP', _sphere),
    "proximityWrap": _with_driver('PROXIMITY_WRAP', _sphere), "shrinkWrap": _with_driver('SHRINK_WRAP', _sphere),
    "cluster": _op("cluster"), "softMod": _op("soft_mod"), "textureDeformer": _plain('TEXTURE'),
    "wire": _with_driver('WIRE', _curve),
}

# a value typed for each attribute kind (the Channel Box's units: lengths in display units)
TYPED = {"NONE": "0.25", "LENGTH": "0.5", "INT": "3", "ROTATION": "30", "BOOL": "on", "ENUM": "2"}


def _scene(base):
    _clean()
    ob = _cube()
    MAKE[base](ob)
    md = next(m for m in ob.modifiers if deformers.base_of(m) == base)
    _pick(ob)
    return ob, md


def _show(ob, md):
    """The AE shows ``md``'s tab of ``ob``."""
    wm = bpy.context.window_manager
    wm.allset_ae_tab = ae_nodes.modifier_tab_key(ob, md)
    wm.allset_ae_kind = wm.allset_ae_tab.split(":", 1)[0]
    assert ae_nodes.current_tab(bpy.context, ob) == wm.allset_ae_tab, (wm.allset_ae_tab, ae_nodes.tabs(ob))


def _cb_rows(md):
    """(label, kind, text) of the Channel Box INPUTS rows of ``md``."""
    scene = bpy.context.scene
    out = []
    for name in cb_inputs._modifier_props(md):
        kind = cb_inputs._row_kind(md, "INPUT", name)
        out.append((cb_inputs.input_label(md, name), kind,
                    cb_entry.format_value(cb_inputs._row_read(md, "INPUT", name), kind, scene,
                                          cb_inputs.row_choices(md, name))))
    return out


def _ae_rows(ob):
    out = []
    for i, (_key, a) in enumerate(ae_rows.tab_inputs(ob)):
        if a.kind == "BOOL":
            text = "on" if getattr(ob, ae_rows.INPUT_ON.format(i)) else "off"
        else:
            text = getattr(ob, ae_rows.INPUT_TEXT.format(i))
        out.append((a.label, a.kind, text))
    return out


class _Layout:
    def __init__(self, log):
        self.log = log

    def split(self, **_k):
        return self

    def label(self, text="", **_k):
        self.log.append(("label", text))

    def prop(self, data, attr, text=None, **_k):
        self.log.append(("prop", attr, text))


def _type_ae(ob, i, a, text):
    if a.kind == "BOOL":
        setattr(ob, ae_rows.INPUT_ON.format(i), text == "on")
    else:
        setattr(ob, ae_rows.INPUT_TEXT.format(i), text)


def _type_cb(ob, md, a, text):
    row = types.SimpleNamespace(kind="INPUT", name=deformers.PREFIX + a.key, mod_type=md.type,
                                nth=cb_inputs._nth_of_type(ob, md))
    assert cb.apply_row_entry(row, text) == 1, (md.name, a.key)


def test_ae_shows_the_channel_box_attributes():
    for base in MAKE:
        ob, md = _scene(base)
        _show(ob, md)
        cb_rows, ae_shown = _cb_rows(md), _ae_rows(ob)
        assert cb_rows and ae_shown == cb_rows, (base, ae_shown, cb_rows)
        log = []
        assert ae_rows.draw_inputs(_Layout(log), ob), base
        labels = [e[1] for e in log if e[0] == "label"] + [e[2] for e in log if e[0] == "prop" and e[2]]
        assert sorted(labels) == sorted(r[0] for r in cb_rows), (base, log)
        print(base, ae_shown)


def test_a_value_typed_in_either_lands_the_same():
    for base in MAKE:
        ob, md = _scene(base)
        rows = ae_rows.tab_inputs(ob)
        for i, (_key, a) in enumerate(rows):
            text = TYPED[a.kind]
            ob, md = _scene(base)
            _show(ob, md)
            _type_ae(ob, i, a, text)
            by_ae = a.get(md)
            ob, md = _scene(base)
            _show(ob, md)
            _type_cb(ob, md, a, text)
            by_cb = a.get(md)
            assert abs(float(by_ae) - float(by_cb)) < 1e-6, (base, a.key, by_ae, by_cb)
            assert _ae_rows(ob) == _cb_rows(md), (base, a.key, _ae_rows(ob), _cb_rows(md))


def _lattice_on_poly_cube():
    _clean()
    cmds.polyCube()
    ob = bpy.data.objects["pCube1"]
    _pick(ob)
    _ok(bpy.ops.allset.deformer(kind='LATTICE'))
    return ob, bpy.data.objects["ffd1Lattice"]


def test_lattice_shows_the_ffd_it_drives():
    cube, lat = _lattice_on_poly_cube()
    md = cube.modifiers["ffd1"]
    got = [(label, t) for _k, label, t in ae_nodes.tabs(lat)]
    assert got == [("ffd1Lattice", "transform"), ("ffd1LatticeShape", "lattice"), ("ffd1", "ffd")], got
    key = ae_nodes.tabs(lat)[2][0]
    assert ae_nodes.tab_target(lat, key) == md
    _pick(lat)
    _show(lat, md)
    assert _ae_rows(lat) == _cb_rows(md), (_ae_rows(lat), _cb_rows(md))
    setattr(lat, ae_rows.INPUT_TEXT.format(0), "0.4")
    assert abs(md.strength - 0.4) < 1e-6, md.strength
    # its Delete button deletes ffd1 off the cube it deforms
    _ok(bpy.ops.allset.ae_modifier(modifier=key, action='REMOVE'))
    assert "ffd1" not in cube.modifiers, [m.name for m in cube.modifiers]


def test_list_history_is_the_inputs_nodes():
    cube, lat = _lattice_on_poly_cube()
    inputs = [ae_nodes.modifier_node(cube, m)[0] for m in cb_inputs.shown_inputs(cube) if m.id_data == cube]
    assert inputs == ["ffd1"], inputs
    got = cmds.listHistory("pCube1")
    assert got == ["pCubeShape1", "ffd1", "polyCube1", "ffd1LatticeShape"], got
    got = cmds.listHistory("pCube1", pdo=True)
    assert got == ["ffd1", "polyCube1"], got
    got = cmds.listHistory("ffd1Lattice")
    assert got == ["ffd1LatticeShape"], got
    assert cmds.listHistory("ffd1Lattice", pdo=True) is None
