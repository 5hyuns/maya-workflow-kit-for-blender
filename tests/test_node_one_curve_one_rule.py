"""A deformer node on two objects has one animation curve per attribute, like Maya: Deform > Lattice on pCube1 and
pCube2 makes one ffd1, and its keyed Envelope is one curve. The Graph Editor shows it whether pCube1 or pCube2 is
picked; editing a key on it with pCube2 picked (its value, its time, a deleted key, every key deleted, the curve
muted) changes ffd1 on both cubes; Copy Selected on the Envelope row copies one curve; Paste Selected onto it pastes
onto both; and deleting pCube1 leaves pCube2 with the node's animation."""

from importlib import import_module
from types import SimpleNamespace

import bpy

import kit
import test_node_key_two_objects_one_rule as nk

compat = import_module(kit.MODULE + ".compat")
graph_channels = import_module(kit.MODULE + ".ui.graph_channels")
graph_key_edits = import_module(kit.MODULE + ".operators.graph_key_edits")
key_scope = import_module(kit.MODULE + ".operators.key_scope")
node_curves = import_module(kit.MODULE + ".operators.node_curves")

PATH = nk.PATH


def _update():
    bpy.context.view_layer.update()


def _keyed():
    """ffd1 Envelope keyed (1, 1.0) (10, 0.2) on both cubes by Channel Box Key Selected; the editors have seen it."""
    cubes, lat, key = nk._keyed_both()
    _update()
    return cubes, lat, key


def _pairs(fc):
    return [(round(kp.co.x, 4), round(kp.co.y, 5)) for kp in fc.keyframe_points]


def _graph(curves):
    """A Graph Editor showing ``curves`` (pCube2 picked: its curves)."""
    space = SimpleNamespace(type='GRAPH_EDITOR', mode='FCURVES', use_normalization=False)
    return SimpleNamespace(visible_fcurves=list(curves), editable_fcurves=list(curves), space_data=space,
                           scene=bpy.context.scene, view_layer=bpy.context.view_layer,
                           preferences=bpy.context.preferences,
                           window_manager=bpy.context.window_manager, area=None, region=None)


def _envelopes(cubes, frame):
    bpy.context.scene.frame_set(frame)
    return [round(c.modifiers["ffd1"].strength, 4) for c in cubes]


def test_pcube2_picked_shows_the_curve():
    cubes, _lat, _key = _keyed()
    for ob in cubes:
        paths = [fc.data_path for fc in graph_channels.object_curves(ob)]
        assert PATH in paths, (ob.name, paths)


def test_a_key_edited_on_pcube2_changes_both():
    cubes, _lat, _key = _keyed()
    fc = nk._curves(cubes)[1]
    kp = fc.keyframe_points[1]                       # the Graph Editor move of key (10, 0.2): value and time
    kp.co = (12.0, 0.6)
    kp.handle_left.x += 2.0
    kp.handle_right.x += 2.0
    kp.handle_left.y += 0.4
    kp.handle_right.y += 0.4
    fc.update()
    _update()
    got = nk._same_on_both(cubes, "moved key")
    assert [k[:2] for k in got] == [(1.0, 1.0), (12.0, 0.6)], got
    assert _envelopes(cubes, 12) == [0.6, 0.6]


def test_tangents_and_mute_follow():
    cubes, _lat, _key = _keyed()
    fc = nk._curves(cubes)[1]
    fc.keyframe_points[0].interpolation = 'LINEAR'
    fc.keyframe_points[1].handle_left_type = 'FREE'
    fc.keyframe_points[1].handle_left.y += 0.3
    fc.update()
    _update()
    nk._same_on_both(cubes, "tangents")
    fc.mute = True
    _update()
    assert [c.mute for c in nk._curves(cubes)] == [True, True]


def test_graph_editor_delete_key_on_pcube2_deletes_it_on_both():
    cubes, _lat, _key = _keyed()
    fc = nk._curves(cubes)[1]
    for kp in fc.keyframe_points:
        kp.select_control_point = kp.co.x > 5
    assert graph_key_edits.delete_selected(_graph([fc])) == 1
    _update()
    got = nk._same_on_both(cubes, "deleted key")
    assert [k[:2] for k in got] == [(1.0, 1.0)], got
    # every key deleted: the curve goes on both
    for kp in fc.keyframe_points:
        kp.select_control_point = True
    assert graph_key_edits.delete_selected(_graph([fc])) == 1
    _update()
    assert nk._curves(cubes) == [None, None], nk._curves(cubes)


def test_copy_selected_copies_one_curve():
    for picked in ("pCube1", "both"):
        cubes, _lat, _key = _keyed()
        if picked == "both":
            nk.lt._pick(*cubes)
        nk._ok(bpy.ops.allset.cb_clipboard(action="COPY"))
        nodes = key_scope.clipboard_nodes()
        curves = [c for node in nodes for c in node]
        assert len(curves) == 1, (picked, nodes)


def test_paste_selected_pastes_onto_both():
    cubes, _lat, _key = _keyed()
    nk._ok(bpy.ops.allset.cb_clipboard(action="COPY"))
    nk._ok(bpy.ops.allset.cb_delete_keys())
    assert nk._curves(cubes) == [None, None]
    _update()
    bpy.context.scene.frame_set(1)
    nk._ok(bpy.ops.allset.cb_clipboard(action="PASTE"))
    got = nk._same_on_both(cubes, "pasted")
    assert [k[:2] for k in got] == [(1.0, 1.0), (10.0, 0.2)], got


def test_cut_selected_cuts_both():
    cubes, _lat, _key = _keyed()
    nk._ok(bpy.ops.allset.cb_clipboard(action="CUT"))
    assert nk._curves(cubes) == [None, None], nk._curves(cubes)
    assert len([c for node in key_scope.clipboard_nodes() for c in node]) == 1


def test_deleting_pcube1_keeps_the_animation_on_pcube2():
    cubes, _lat, _key = _keyed()
    name = cubes[1].name
    bpy.data.objects.remove(cubes[0])
    _update()
    ob = bpy.data.objects[name]
    fcs = compat.id_fcurve_collection(ob)
    fc = fcs.find(PATH) if fcs is not None else None
    assert fc is not None and _pairs(fc) == [(1.0, 1.0), (10.0, 0.2)], fc
    fc.keyframe_points[1].co.y = 0.5                 # still editable on its own
    _update()
    assert _pairs(fc) == [(1.0, 1.0), (10.0, 0.5)]


def test_a_curve_made_on_one_object_reaches_the_other():
    """A key set on one cube's ffd1 by Blender's own keying (not a kit entry) is the node's curve on both once the
    owner looks at that cube."""
    cubes, _lat, _key = nk._scene()
    _update()
    cubes[1].keyframe_insert(PATH, frame=3)
    node_curves.sync([cubes[1]])
    got = nk._same_on_both(cubes, "made on pCube2")
    assert [k[0] for k in got] == [3.0], got


def test_a_curve_on_another_node_is_left_alone():
    """Only one node's copies follow each other: a lattice on one object keeps its own curve."""
    cubes, _lat, _key = _keyed()
    fc = nk._curves(cubes)[0]
    assert node_curves.copies(fc)[0] == fc and len(node_curves.copies(fc)) == 2
    loc = cubes[0].keyframe_insert("location", index=0, frame=1) and \
        compat.id_fcurve_collection(cubes[0]).find("location", index=0)
    assert node_curves.copies(loc) == [loc]
