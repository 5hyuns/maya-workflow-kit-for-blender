"""The attributes of a polygon creation node (polyCube1) are keyed and played back the same way from every entry,
like Maya:

- polyCube1 opened in pCube1's Channel Box INPUTS (it joins the selection) + S, Key > Set Key or the script command
  setKeyframe with no names: 20 curves, pCube1's 10 (Translate / Rotate / Scale X Y Z, Visibility) and polyCube1's 10
  (Axis X / Y / Z, Height Baseline, Width, Height, Depth, Subdivisions Width / Height / Depth).
- Channels > Key All Keyable: 17, polyCube1's rows the Channel Box shows (no Axis). Create UVs is never keyed.
- Key Selected on the Width row and setKeyframe polyCube1.width: that one curve.
- The curves sit in a group named polyCube1; playback rebuilds the cube from them (Width 1 -> 3 and Subdivisions
  Width 1 -> 3 between frames 1 and 10), the Channel Box row reads the curve's value, getAttr -time and keyframe -query
  read the curve, and Delete History takes the curves away with the node.
"""

from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
compat = import_module(kit.MODULE + ".compat")
dag = import_module(kit.MODULE + ".operators.dag")
prim_history = import_module(kit.MODULE + ".operators.prim_history")

NODE_ATTRS = ["axisX", "axisY", "axisZ", "heightBaseline", "width", "height", "depth",
              "subdivisionsWidth", "subdivisionsHeight", "subdivisionsDepth"]
SHOWN_ATTRS = [a for a in NODE_ATTRS if not a.startswith("axis")]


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


def _cube(opened=True):
    _clean()
    ob = bpy.data.objects[cmds.polyCube()[0]]
    _pick(ob)
    if opened:
        res = bpy.ops.allset.cb_node_toggle(node="node:polyCube1")      # a click on polyCube1 in the INPUTS
        assert res == {'FINISHED'}, res
    return ob


def _curves(ob):
    """(object channel paths, creation node attributes keyed)."""
    obj = sorted(f"{fc.data_path}[{fc.array_index}]" for fc in compat.id_fcurves(ob))
    head = f'["{prim_history.KEY}"]["attrs"]["'
    node = sorted(fc.data_path[len(head):-2] for fc in compat.id_fcurves(ob.data) if fc.data_path.startswith(head))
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


def _width(ob):
    xs = [v.co.x for v in ob.data.vertices]
    return max(xs) - min(xs)


def _in_window(fn):
    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        return fn()


def test_keying_entries_agree():
    def run():
        got = {}
        entries = {
            "S": _s_key,
            "Key > Set Key": lambda: bpy.ops.allset.menu_item(item="Key/Set Key"),
            "script setKeyframe": lambda: cmds.setKeyframe(),
        }
        for name, entry in entries.items():
            ob = _cube()
            entry()
            got[name] = _curves(ob)
        for name, (obj, node) in got.items():
            print(name, len(obj), node)
            assert len(obj) == 10, (name, obj)
            assert node == sorted(NODE_ATTRS), (name, node)
        assert len({repr(v) for v in got.values()}) == 1, got

        ob = _cube()
        assert bpy.ops.allset.cb_key_all() == {'FINISHED'}
        obj, node = _curves(ob)
        print("Key All Keyable", len(obj), node)
        assert len(obj) == 10 and node == sorted(SHOWN_ATTRS), (obj, node)

        # closed polyCube1: S keys pCube1 only, like Maya
        ob = _cube(opened=False)
        _s_key()
        assert _curves(ob) == (got["S"][0], []), _curves(ob)
    _in_window(run)


def test_one_attribute_entries_agree():
    def run():
        got = {}
        for name in ("Key Selected", "setKeyframe polyCube1.width", "setKeyframe -at width polyCube1"):
            ob = _cube()
            if name == "Key Selected":
                cb.set_selected_channels(["ph:width"])
                assert bpy.ops.allset.cb_key_selected() == {'FINISHED'}
            elif name == "setKeyframe polyCube1.width":
                assert cmds.setKeyframe("polyCube1.width") == 1
            else:
                assert cmds.setKeyframe("polyCube1", at="width") == 1
            got[name] = _curves(ob)
            assert got[name] == ([], ["width"]), (name, got[name])
            fc = cb.fcurve(ob, "ph:width")
            assert fc is not None and fc.group is not None and fc.group.name == "polyCube1", (name, fc)
            assert cb.channel_state(ob, "ph:width") == 'KEYED'
        # Create UVs: shown, never keyed
        ob = _cube()
        assert not cb.is_keyable(ob, "ph:createUVs")
        cb.set_selected_channels(["ph:createUVs"])
        bpy.ops.allset.cb_key_selected()
        assert _curves(ob) == ([], []), _curves(ob)
    _in_window(run)


def test_playback_rebuilds():
    def run():
        ob = _cube()
        scene = bpy.context.scene
        assert cmds.setKeyframe("polyCube1.width", t=1) == 1
        assert cmds.setKeyframe("polyCube1.width", t=10, v=3) == 1
        assert cmds.setKeyframe("polyCube1.subdivisionsWidth", t=1) == 1
        assert cmds.setKeyframe("polyCube1.subdivisionsWidth", t=10, v=3) == 1
        w1, n1 = _width(ob), len(ob.data.vertices)
        assert n1 == 8, n1
        scene.frame_set(10)
        w10, n10 = _width(ob), len(ob.data.vertices)
        print("frame 1", w1, n1, "frame 10", w10, n10)
        assert abs(w10 / w1 - 3.0) < 1e-4, (w1, w10)
        assert n10 == 16, n10
        assert abs(cb.get_value(ob, "ph:width") / cb.get_value(ob, "ph:height") - 3.0) < 1e-4
        assert cmds.getAttr("polyCube1.width") == 3.0
        assert abs(cmds.getAttr("polyCube1.width", time=1) - 1.0) < 1e-6
        assert cmds.keyframe("polyCube1.width", q=True, vc=True) == [1.0, 3.0]
        assert cmds.keyframe("polyCube1.width", q=True, tc=True) == [1.0, 10.0]
        scene.frame_set(1)
        assert abs(_width(ob) - w1) < 1e-6 and len(ob.data.vertices) == 8
        # the node stays live through playback: its rows still show
        assert prim_history.node_of(ob)[1] is not None

        # a typed value at a keyed time with Auto Key keys it, like Maya
        scene.allset_auto_key = True
        scene.frame_set(10)
        assert cb.apply_entry("ph:width", "5", bpy.context) >= 1
        fc = cb.fcurve(ob, "ph:width")
        assert [round(k.co.y, 6) for k in fc.keyframe_points] == [1.0, 5.0], list(fc.keyframe_points)
        scene.allset_auto_key = False

        # Delete History: the node and its curves go
        assert cmds.delete("pCube1", ch=True) is None or True
        assert prim_history.owner_of(ob) is None
        assert _curves(ob)[1] == [], _curves(ob)
    _in_window(run)


def test_edited_mesh_keeps_its_edit():
    """A mesh edited after creation has no live creation node: its keys rebuild nothing (the edit stays)."""
    def run():
        ob = _cube()
        cmds.setKeyframe("polyCube1.width", t=1)
        cmds.setKeyframe("polyCube1.width", t=10, v=3)
        ob.data.vertices[0].co.z += 0.25
        moved = ob.data.vertices[0].co.copy()
        bpy.context.scene.frame_set(10)
        assert (ob.data.vertices[0].co - moved).length < 1e-6
        assert prim_history.node_of(ob)[1] is None
    _in_window(run)
