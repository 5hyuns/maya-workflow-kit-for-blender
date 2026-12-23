"""cluster1 and softMod1 Envelope take -2..2 like every Maya deformer, and softMod1 Falloff Radius takes any value,
whichever way they are reached: the Channel Box INPUTS row, the Attribute Editor field and the script commands
setAttr / getAttr (long or short name) give the same value and move the same points; Channel Box Key Selected and
setKeyframe key the same curve.

- Envelope: each point moves by Envelope x its weight x the full offset of the handle (the handle moved 1 along X:
  1.5 moves every point of a cluster 1.5, -0.5 moves them -0.5, 2 moves them 2). A softMod the same, times its
  falloff. setAttr past -2..2 is the error and the value stays.
- Falloff Radius: a negative radius acts as its size (-1 moves the points like 1); 0 moves no point, not even one at
  the falloff centre."""

from importlib import import_module

import bpy
from mathutils import Vector

import kit
import test_deformer_attrs_one_rule as da
import test_deformer_rows_more_one_rule as more

cb = import_module(kit.MODULE + ".ui.channel_box")
cb_inputs = import_module(kit.MODULE + ".ui.cb_inputs")
cb_keys = import_module(kit.MODULE + ".ui.cb_keys")
cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
compat = import_module(kit.MODULE + ".compat")
deformers = import_module(kit.MODULE + ".operators.deformers")
deformer_order = import_module(kit.MODULE + ".operators.deformer_order")
hook_envelope = import_module(kit.MODULE + ".operators.hook_envelope")
history = import_module(kit.MODULE + ".operators.history")

X = Vector((1.0, 0.0, 0.0))


def _cluster():
    ob, md = da._scene("cluster")
    return ob, md


def _soft_mod():
    return da._scene("softMod")


def _offsets(ob, rest):
    return [p - r for p, r in zip(more._points(ob), rest)]


def _moved(make, node, entry, value):
    """(points moved by the handle going 1 along X after ``entry`` set Envelope ``value``, points at Envelope 1)."""
    ob, md = make()
    rest = more._points(ob)
    handle = bpy.data.objects[f"{node}Handle"]
    handle.location += X
    full = _offsets(ob, rest)
    entry(ob, md, value)
    return _offsets(ob, rest), full, ob, md


def test_rows_and_parts():
    for make, node in ((_cluster, "cluster1"), (_soft_mod, "softMod1")):
        ob, md = make()
        assert [a.key for a in deformers.attrs(md)][0] == "envelope"
        assert cmds.listAttr(node, k=True)[0] == "envelope"
        assert abs(cmds.getAttr(f"{node}.envelope") - 1.0) < 1e-6
        assert hook_envelope.has_parts(md), [m.name for m in ob.modifiers]
        names = [m.name for m in ob.modifiers]
        i = names.index(node)
        assert names[i - 1:i + 2] == [node + "Rest", node, node + "Envelope"], names
        shown = [m.name for m in cb_inputs._inputs(ob)]
        assert node in shown and node + "Rest" not in shown and node + "Envelope" not in shown, shown


def test_cluster_envelope_moves_the_points_like_maya():
    for v in (1.5, -0.5, 2.0, 0.0, 1.0):
        for how, entry in more._entries("cluster1", "envelope", "en").items():
            got, _full, ob, md = _moved(_cluster, "cluster1", entry, v)
            assert abs(cmds.getAttr("cluster1.envelope") - v) < 1e-6, (how, v)
            assert abs(cmds.getAttr("cluster1.en") - v) < 1e-6, (how, v)
            assert all((g - X * v).length < 1e-5 for g in got), (how, v, got[:2])


def test_soft_mod_envelope_moves_the_points_like_maya():
    cmds_radius = 1.5          # Blender units: the far corners stay out of the falloff
    for v in (1.5, -0.5, 2.0):
        for how, entry in more._entries("softMod1", "envelope", "en").items():
            def make():
                ob, md = _soft_mod()
                cmds.setAttr("softMod1.falloffRadius", more._display(cmds_radius))
                return ob, md
            got, full, ob, md = _moved(make, "softMod1", entry, v)
            assert abs(cmds.getAttr("softMod1.envelope") - v) < 1e-6, (how, v)
            assert all((g - f * v).length < 1e-5 for g, f in zip(got, full)), (how, v)


def test_envelope_hard_limits():
    for make, node in ((_cluster, "cluster1"), (_soft_mod, "softMod1")):
        make()
        cmds.setAttr(f"{node}.envelope", 1.5)
        more._raises(lambda: cmds.setAttr(f"{node}.envelope", 2.5),
                     f"setAttr: Cannot set the attribute '{node}.envelope' past its maximum value of 2.")
        more._raises(lambda: cmds.setAttr(f"{node}.en", -3),
                     f"setAttr: Cannot set the attribute '{node}.envelope' below its minimum value of -2.")
        assert abs(cmds.getAttr(f"{node}.envelope") - 1.5) < 1e-6


def _handle_curve(handle):
    fcs = compat.id_fcurve_collection(handle)
    path = f'["{hook_envelope.PROP}"]'
    fc = fcs.find(path) if fcs is not None else None
    return None if fc is None else [(round(k.co.x, 4), round(k.co.y, 5)) for k in fc.keyframe_points]


def test_envelope_keys():
    for make, node in ((_cluster, "cluster1"), (_soft_mod, "softMod1")):
        got = {}
        for how in ("Channel Box Key Selected", "setKeyframe node.attr", "setKeyframe -at short"):
            for a in list(bpy.data.actions):
                bpy.data.actions.remove(a)
            ob, md = make()
            scene = bpy.context.scene
            for frame, v in ((1, 0.5), (10, 2.0)):
                scene.frame_set(frame)
                cmds.setAttr(f"{node}.envelope", v)
                if how == "Channel Box Key Selected":
                    ch = cb_keys.input_key(md.type, cb_inputs._nth_of_type(ob, md), deformers.PREFIX + "envelope")
                    cb.set_open(ob, cb.mod_node(md))
                    assert cb.has_channel(ob, ch), ch
                    cb.set_selected_channels([ch])
                    assert bpy.ops.allset.cb_key_selected() & {'FINISHED'}
                elif how == "setKeyframe node.attr":
                    assert cmds.setKeyframe(f"{node}.envelope") == 1
                else:
                    assert cmds.setKeyframe(node, at="en") == 1
            got[how] = _handle_curve(bpy.data.objects[f"{node}Handle"])
            assert got[how] == [(1.0, 0.5), (10.0, 2.0)], (node, how, got[how])
            # the curve drives the points: frame 10 = twice the offset
            scene.frame_set(1)
            rest_ob = more._points(ob)
            handle = bpy.data.objects[f"{node}Handle"]
            handle.location += X
            at1 = _offsets(ob, rest_ob)
            scene.frame_set(10)
            at10 = _offsets(ob, rest_ob)
            assert all((b - a * 4.0).length < 1e-5 for a, b in zip(at1, at10)), (node, how)
            assert abs(cmds.getAttr(f"{node}.envelope") - 2.0) < 1e-6
            scene.frame_set(1)
        assert len({str(g) for g in got.values()}) == 1, got


def test_one_cluster_on_two_objects():
    da._clean()
    a, b = da._cube("pCube1"), da._cube("pCube2", x=4.0)
    da._pick(a, b)
    assert bpy.ops.allset.cluster() == {'FINISHED'}
    rest = [more._points(o) for o in (a, b)]
    bpy.data.objects["cluster1Handle"].location += X
    md = a.modifiers["cluster1"]
    more._entries("cluster1", "envelope", "en")["Channel Box INPUTS row"](a, md, 1.5)
    for o, r in zip((a, b), rest):
        assert all((d - X * 1.5).length < 1e-5 for d in _offsets(o, r)), o.name


def test_reorder_and_delete_keep_the_parts_with_their_node():
    da._clean()
    ob = da._cube()
    da._pick(ob)
    assert bpy.ops.allset.cluster() == {'FINISHED'}
    da._pick(ob)
    assert bpy.ops.allset.cluster() == {'FINISHED'}
    rest = more._points(ob)
    bpy.data.objects["cluster1Handle"].location += X
    cmds.setAttr("cluster1.envelope", 1.5)
    cmds.setAttr("cluster2.envelope", -0.5)
    before = _offsets(ob, rest)
    deformer_order.reorder_deformers(ob, "cluster1", "cluster2")
    names = [m.name for m in ob.modifiers]
    assert names == ["cluster2Rest", "cluster2", "cluster2Envelope", "cluster1Rest", "cluster1",
                     "cluster1Envelope"], names
    assert all((p - q).length < 1e-5 for p, q in zip(_offsets(ob, rest), before))
    history.remove_nodes(bpy.context.scene, [(ob, ob.modifiers["cluster1"])])
    assert [m.name for m in ob.modifiers] == ["cluster2Rest", "cluster2", "cluster2Envelope"], ob.modifiers[:]


def test_a_cluster_made_by_earlier_versions():
    """A cluster with no Envelope modifiers (strength = Envelope) gets them on the first Envelope written."""
    ob, md = _cluster()
    for m in hook_envelope.parts(md):
        ob.modifiers.remove(m)
    handle = md.object
    del handle[hook_envelope.PROP]
    md.strength = 0.5
    assert not hook_envelope.has_parts(md)
    assert abs(cmds.getAttr("cluster1.envelope") - 0.5) < 1e-6
    rest = more._points(ob)
    handle.location += X
    cmds.setAttr("cluster1.envelope", 1.5)
    assert hook_envelope.has_parts(md)
    assert all((d - X * 1.5).length < 1e-5 for d in _offsets(ob, rest))


# --- softMod1 Falloff Radius ---------------------------------------------------------------------------------------

def test_soft_mod_negative_radius_acts_as_its_size():
    for how, entry in more._entries("softMod1", "falloffRadius", "fr").items():
        ob, md = _soft_mod()
        rest = more._points(ob)
        handle = bpy.data.objects["softMod1Handle"]
        entry(ob, md, more._display(1.5))
        handle.location += X
        want = _offsets(ob, rest)
        entry(ob, md, -more._display(1.5))
        assert abs(cmds.getAttr("softMod1.falloffRadius") + more._display(1.5)) < 1e-4, how
        assert abs(cmds.getAttr("softMod1.fr") + more._display(1.5)) < 1e-4, how
        assert all((a - b).length < 1e-5 for a, b in zip(_offsets(ob, rest), want)), how


def test_soft_mod_radius_zero_moves_nothing():
    da._clean()
    ob = da._cube()
    da._pick(ob)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='DESELECT')
    bpy.ops.object.mode_set(mode='OBJECT')
    ob.data.vertices[0].select = True
    bpy.ops.object.mode_set(mode='EDIT')
    assert bpy.ops.allset.soft_mod() == {'FINISHED'}
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    md = ob.modifiers["softMod1"]
    corner = ob.matrix_world @ ob.data.vertices[0].co
    assert (ob.matrix_world @ md.center - corner).length < 1e-5      # the centre on a point
    for how, entry in more._entries("softMod1", "falloffRadius", "fr").items():
        entry(ob, md, 0.0)
        rest = more._points(ob)
        handle = bpy.data.objects["softMod1Handle"]
        handle.location += X
        assert all(d.length < 1e-6 for d in _offsets(ob, rest)), how
        handle.location -= X
        entry(ob, md, more._display(1.0))
        handle.location += X
        assert any(d.length > 0.5 for d in _offsets(ob, rest)), how
        handle.location -= X
        assert abs(cmds.getAttr("softMod1.falloffRadius") - more._display(1.0)) < 1e-4
