"""Set Key with several nodes selected gives Maya's result from every entry.

S, Key > Set Key and the script command setKeyframe() key every selected node's ten channels, objects and joints
picked together alike (pCube1 + pSphere1 + joint1: 30 curves; pCube1 + joint2 of a chain: the cube and joint2 only),
whichever was picked last. The Time Slider then shows and edits the keys of all of them."""
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
time_keys = import_module(kit.MODULE + ".operators.time_keys")
key_nodes = import_module(kit.MODULE + ".operators.key_nodes")
joint_selection = import_module(kit.MODULE + ".operators.joint_selection")
time_slider = import_module(kit.MODULE + ".ui.time_slider")

TEN = sorted([("hide", 0)] + [(p, i) for p in ("location", "rotation_euler", "scale") for i in range(3)])


def _clean():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    bpy.context.scene.frame_set(1)


def _keyed():
    """{node name: [(channel, index)]}: an object's curves and each joint's own pose.bones["n"] curves."""
    out = {}
    for ob in bpy.data.objects:
        for fc in kit.fcurves(ob) or ():
            path = fc.data_path
            if path.startswith('pose.bones["'):
                name, path = path[len('pose.bones["'):].split('"].', 1)
            else:
                name = ob.name
            path = "hide" if path in ("hide", "hide_viewport") else path
            out.setdefault(name, []).append((path, fc.array_index))
    return {k: sorted(v) for k, v in out.items()}


def _rig():
    _clean()
    cmds.polyCube(n="pCube1")
    cmds.polySphere(n="pSphere1")
    cmds.select(clear=True)
    cmds.joint(p=(0, 0, 0))
    cmds.joint(p=(0, 3, 0))
    cmds.select(clear=True)


def _skeleton():
    return next(o for o in bpy.data.objects if o.type == 'ARMATURE')


def _pick_objects_then(names, joint=None):
    """``names`` selected, then (``joint``) Shift+click on that joint in the view: the skeleton goes to Pose Mode."""
    def pick():
        cmds.select(names, r=True)
        if joint is not None:
            joint_selection.clear(bpy.context)      # no joint picked from before
            cmds.select(names, r=True)
            joint_selection.select(bpy.context, _skeleton(), joint, shift=True)
    pick.__name__ = "+".join(names) + (f"+click {joint}" if joint else "")
    return pick


SCENES = (
    # selection, nodes keyed
    (_pick_objects_then(["pCube1", "pSphere1", "joint1"]), {"pCube1", "pSphere1", "joint1"}),
    (_pick_objects_then(["joint1", "pCube1", "pSphere1"]), {"pCube1", "pSphere1", "joint1"}),
    (_pick_objects_then(["pCube1", "joint2"]), {"pCube1", "joint2"}),
    (_pick_objects_then(["pCube1", "pSphere1"], "joint1"), {"pCube1", "pSphere1", "joint1"}),
)


def _ok(result):
    assert result == {'FINISHED'}, result


ENTRIES = {
    "S": lambda: _ok(bpy.ops.allset.set_key()),
    "Key > Set Key": lambda: _ok(bpy.ops.allset.menu_item(item="Key/Set Key")),
    "setKeyframe()": lambda: cmds.setKeyframe(),
}


def test_set_key_keys_every_selected_node():
    for pick, want in SCENES:
        for entry, run in ENTRIES.items():
            _rig()
            pick()
            assert not _keyed()
            run()
            got = _keyed()
            assert set(got) == want, (pick.__name__, entry, got)
            for name in want:
                assert got[name] == TEN, (pick.__name__, entry, name, got[name])


def test_set_keyframe_counts_every_node():
    for pick, want in SCENES:
        _rig()
        pick()
        assert cmds.setKeyframe() == 10 * len(want), pick.__name__


def test_time_slider_shows_and_deletes_the_keys_of_every_selected_node():
    for pick, want in SCENES:
        _rig()
        pick()
        time_keys.set_key(bpy.context)
        names = {n.name for n in time_slider.tick_nodes(bpy.context)}
        assert names == want, (pick.__name__, names)
        assert {f for f, _bd in time_slider.key_frames(time_slider.tick_nodes(bpy.context))} == {1.0}
        time_keys.delete_keys(bpy.context, 1, 1)
        assert not any(len(fc.keyframe_points) for ob in bpy.data.objects for fc in kit.fcurves(ob) or ()), \
            pick.__name__


def test_one_kind_alone_keeps_its_nodes():
    """Objects alone and joints alone: the nodes are the Channel Box's, as before."""
    _rig()
    cmds.select(["pCube1", "pSphere1"], r=True)
    assert key_nodes.nodes(bpy.context) == key_nodes._cb().targets(bpy.context)
    joint_selection.select(bpy.context, _skeleton(), "joint2")
    assert bpy.context.mode == 'POSE'
    assert [n.name for n in key_nodes.nodes(bpy.context)] == ["joint2"]
