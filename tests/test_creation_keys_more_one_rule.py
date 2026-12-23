"""Creation node keys and attributes, the same from every entry, like Maya:

- The keyable attributes of the Disc, Platonic, Gear, Soccer Ball (polyPrimitiveMisc) and Super Shape nodes are
  Maya's list per node type, in its order (listAttr -k). S with the node opened in the Channel Box INPUTS, S with the
  node picked alone, Key Selected on a row and the script command setKeyframe key those attributes; Super Shape
  Shape is never keyed. Playback rebuilds each shape from its keys.
- polyCube1 picked alone: setKeyframe -at width (or -at w) keys one curve, polyCube1_width; setKeyframe -at
  translateX keys nothing and returns 0 with no message; pCube1 gets no keys.
- The script command setAttr polyCube1.width 3 rebuilds the cube the way the Channel Box Width row does (all eight
  points at x = +-1.5); Height 2 with Subdivisions Width 2 gives 12 points. getAttr reads the value back (long or
  short name).
"""

from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
compat = import_module(kit.MODULE + ".compat")
creation_keys = import_module(kit.MODULE + ".operators.creation_keys")
dag = import_module(kit.MODULE + ".operators.dag")
prim_history = import_module(kit.MODULE + ".operators.prim_history")
units = import_module(kit.MODULE + ".operators.units")

_SUPER = (["radius", "heightBaseline", "ellipse0", "ellipse1"] + [f"harmonics{i}" for i in range(8)]
          + [f"ultra{i}" for i in range(16)]
          + ["ellipseMirror", "ultraMirror", "horizontalDivisions", "verticalDivisions", "mergeVertices",
             "horizontalRevolutions", "verticalRevolutions", "verticalOffset", "internalRadius", "xOffset",
             "zOffset"])

# Create kind -> (node name, Maya's keyable attributes in order, short names)
NODE_LISTS = {
    'DISC': ("polyDisc1", ["sides", "subdivisionMode", "subdivisions", "radius", "heightBaseline"], None),
    # Maya's polyPlatonic also has Height Baseline (after Radius); the kit's node has no such attribute
    'PLATONIC': ("polyPlatonic1", ["primitive", "subdivisionMode", "subdivisions", "radius", "sphericalInflation"],
                 None),
    'GEAR': ("polyGear1", ["sides", "radius", "internalRadius", "height", "heightDivisions", "heightBaseline",
                           "gearSpacing", "gearOffset", "gearTip", "gearMiddle", "twist", "taper"], None),
    'SOCCER_BALL': ("polyPrimitiveMisc1", ["axisX", "axisY", "axisZ", "heightBaseline", "radius", "sideLength"],
                    ["axx", "axy", "axz", "hbl", "r", "l"]),
    'SUPER_ELLIPSE': ("polySuperShape1", _SUPER, None),
    'SPHERICAL_HARMONICS': ("polySuperShape1", _SUPER, None),
    'ULTRA_SHAPE': ("polySuperShape1", _SUPER, None),
}


def _clean():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.scene.allset_auto_key = False
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for me in list(bpy.data.meshes):
        bpy.data.meshes.remove(me)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    bpy.context.scene.frame_set(1)
    cb.set_selected_channels([])
    cb.reset_open()


def _pick(ob):
    dag.set_picked(bpy.context, [ob])
    bpy.context.view_layer.objects.active = ob
    bpy.context.view_layer.update()


def _make(kind, opened=True):
    _clean()
    assert bpy.ops.allset.create(kind=kind) == {'FINISHED'}
    ob = bpy.context.view_layer.objects.active
    _pick(ob)
    node = prim_history.node_of(ob)[1]["name"]
    if opened:
        assert bpy.ops.allset.cb_node_toggle(node="node:" + node) == {'FINISHED'}
    return ob, node


def _curves(ob):
    """(object channel paths, creation node attributes keyed, in curve order)."""
    obj = sorted(f"{fc.data_path}[{fc.array_index}]" for fc in compat.id_fcurves(ob))
    node = [fc.data_path[len(creation_keys.PATH_HEAD):-2] for fc in compat.id_fcurves(ob.data)
            if fc.data_path.startswith(creation_keys.PATH_HEAD)]
    return obj, node


def _kmi(key):
    km = kit.maya_kc().keymaps["Object Mode"]
    for k in km.keymap_items:
        if k.active and k.type == key and k.value in ('PRESS', 'CLICK') and not (k.ctrl or k.shift or k.alt):
            return k
    raise AssertionError(key)


def _s_key():
    k = _kmi('S')
    props = {p.identifier: getattr(k.properties, p.identifier) for p in k.properties.bl_rna.properties
             if p.identifier != "rna_type" and k.properties.is_property_set(p.identifier)}
    group, name = k.idname.split(".")
    res = getattr(getattr(bpy.ops, group), name)('EXEC_DEFAULT', **props)
    assert res & {'FINISHED', 'RUNNING_MODAL'}, res


def _in_window(fn):
    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        return fn()


def _extent(ob):
    return [round(max(v.co[i] for v in ob.data.vertices) - min(v.co[i] for v in ob.data.vertices), 5)
            for i in range(3)]


def test_keyable_lists():
    for kind, (node, attrs, short) in NODE_LISTS.items():
        ob, name = _make(kind)
        assert name == node, (kind, name)
        ntype = prim_history.node_of(ob)[1]["type"]
        got = creation_keys.keyable_names(ntype)
        print(kind, got)
        assert got == attrs, (kind, got)
        assert cmds.listAttr(node, k=True) == attrs, kind
        assert cmds.listAttr(node, k=True, sn=True) == (short or attrs), kind
        if ntype == "polySuperShape":
            assert not cb.is_keyable(ob, "ph:shape")


def test_keying_entries_agree():
    def run():
        for kind, (node, attrs, _short) in NODE_LISTS.items():
            stored = sorted(creation_keys.stored_name(creation_keys.row_name(a))[0] for a in attrs)
            got = {}
            for entry in ("S opened", "S alone", "script setKeyframe node"):
                ob, _name = _make(kind)
                if entry == "S opened":
                    _s_key()
                elif entry == "S alone":
                    cmds.select(node)
                    _s_key()
                else:
                    assert cmds.setKeyframe(node) == len(attrs), kind
                obj, keyed = _curves(ob)
                got[entry] = sorted(keyed)
                assert sorted(keyed) == stored, (kind, entry, keyed)
                assert len(obj) == (10 if entry == "S opened" else 0), (kind, entry, obj)
            # one attribute: Key Selected and setKeyframe node.radius
            for entry in ("Key Selected", "script setKeyframe node.radius"):
                ob, _name = _make(kind)
                if entry == "Key Selected":
                    cb.set_selected_channels(["ph:radius"])
                    assert bpy.ops.allset.cb_key_selected() == {'FINISHED'}
                else:
                    assert cmds.setKeyframe(node + ".radius") == 1
                assert _curves(ob) == ([], ["radius"]), (kind, entry, _curves(ob))
    _in_window(run)


def test_playback_rebuilds():
    def run():
        for kind, (node, _attrs, _short) in NODE_LISTS.items():
            ob, _name = _make(kind)
            assert cmds.setKeyframe(node + ".radius", t=1) == 1
            assert cmds.setKeyframe(node + ".radius", t=10, v=2) == 1
            e1 = _extent(ob)
            bpy.context.scene.frame_set(10)
            e10 = _extent(ob)
            print(kind, e1, e10)
            assert cmds.getAttr(node + ".radius") == 2.0, kind
            # Radius 2 doubles the shape (the Gear's teeth keep their Gear Offset)
            assert max(e10) / max(e1) > (1.8 if kind == 'GEAR' else 1.999), (kind, e1, e10)
            bpy.context.scene.frame_set(1)
            assert _extent(ob) == e1, kind
        # an integer and a choice attribute keyed: the shape follows
        ob, _name = _make('DISC')
        n1 = len(ob.data.vertices)
        cmds.setKeyframe("polyDisc1.sides", t=1)
        cmds.setKeyframe("polyDisc1.sides", t=10, v=6)
        cmds.setKeyframe("polyDisc1.subdivisionMode", t=1)
        cmds.setKeyframe("polyDisc1.subdivisionMode", t=10, v=1)
        bpy.context.scene.frame_set(10)
        assert cmds.getAttr("polyDisc1.sides") == 6 and cmds.getAttr("polyDisc1.subdivisionMode") == 1
        assert len(ob.data.vertices) != n1
    _in_window(run)


def test_node_alone_attribute_flag():
    def run():
        for at, want in (("width", ["width"]), ("w", ["width"]), ("translateX", [])):
            ob, _name = _make('CUBE')
            cmds.select("polyCube1")
            n = cmds.setKeyframe(at=at)
            print(at, n, _curves(ob))
            assert n == len(want), (at, n)
            assert _curves(ob) == ([], want), (at, _curves(ob))
            assert not compat.id_fcurves(ob.data) or all(
                fc.data_path.startswith(creation_keys.PATH_HEAD) for fc in compat.id_fcurves(ob.data))
            if want:
                fc = cb.fcurve(ob, "ph:width")
                assert fc.group.name == "polyCube1" and [k.co.y for k in fc.keyframe_points] == [1.0]
        # no flag: the node's ten
        ob, _name = _make('CUBE')
        cmds.select("polyCube1")
        assert cmds.setKeyframe() == 10
        assert _curves(ob)[0] == []
    _in_window(run)


def _points(ob):
    u = units.maya_unit()
    # Blender (x, y, z) -> Maya (x, z, -y), in Maya units
    return [(round(v.co.x / u, 5), round(v.co.z / u, 5), round(-v.co.y / u, 5)) for v in ob.data.vertices]


def test_set_attr_rebuilds_like_the_channel_box():
    want = [(-1.5, -.5, .5), (1.5, -.5, .5), (-1.5, .5, .5), (1.5, .5, .5), (-1.5, .5, -.5), (1.5, .5, -.5),
            (-1.5, -.5, -.5), (1.5, -.5, -.5)]
    got = {}
    for entry in ("script setAttr", "script setAttr short name", "Channel Box Width row"):
        ob, _name = _make('CUBE')
        if entry == "script setAttr":
            assert cmds.setAttr("polyCube1.width", 3) is None
        elif entry == "script setAttr short name":
            cmds.setAttr("polyCube1.w", 3)
        else:
            assert cb.apply_entry("ph:width", "3", bpy.context) == 1
        got[entry] = _points(ob)
        print(entry, got[entry])
        assert got[entry] == want, (entry, got[entry])      # Maya's point order too
        assert cmds.getAttr("polyCube1.width") == 3.0 and cmds.getAttr("polyCube1.w") == 3.0
        assert prim_history.node_of(ob)[1] is not None     # the node stays live
    assert len({repr(v) for v in got.values()}) == 1, got

    ob, _name = _make('CUBE')
    cmds.setAttr("polyCube1.width", 3)
    cmds.setAttr("polyCube1.height", 2)
    cmds.setAttr("polyCube1.subdivisionsWidth", 2)
    pts = _points(ob)
    assert len(pts) == 12, len(pts)
    assert (0.0, -1.0, 0.5) in pts, pts
    xs, ys, zs = zip(*pts)
    assert (min(xs), min(ys), min(zs), max(xs), max(ys), max(zs)) == (-1.5, -1.0, -0.5, 1.5, 1.0, 0.5)
    assert cmds.getAttr("polyCube1.subdivisionsWidth") == 2

    # an axis attribute is Maya's (Y up): setAttr polyCube1.axisZ 1 lays the cube's Y axis along Maya Z
    ob, _name = _make('CUBE')
    cmds.setAttr("polyCube1.axisY", 0)
    cmds.setAttr("polyCube1.axisZ", 1)
    assert cmds.getAttr("polyCube1.axisZ") == 1.0 and cmds.getAttr("polyCube1.axisY") == 0.0
    # the Channel Box shows the scene axes: Axis Y row = -Maya axisZ, Axis Z row = Maya axisY
    assert abs(cb.get_value(ob, "ph:axisY") + 1.0) < 1e-9 and abs(cb.get_value(ob, "ph:axisZ")) < 1e-9

    # Auto Key: a typed setAttr on a keyed attribute keys it, like the Channel Box row
    ob, _name = _make('CUBE')
    cmds.setKeyframe("polyCube1.width", t=1)
    bpy.context.scene.frame_set(10)
    bpy.context.scene.allset_auto_key = True
    try:
        cmds.setAttr("polyCube1.width", 3)
    finally:
        bpy.context.scene.allset_auto_key = False
    fc = cb.fcurve(ob, "ph:width")
    assert [(round(k.co.x), round(k.co.y, 6)) for k in fc.keyframe_points] == [(1, 1.0), (10, 3.0)], \
        list(fc.keyframe_points)
