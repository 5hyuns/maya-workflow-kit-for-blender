"""Sets are one rule, like Maya: Create > Sets > Set and the script command sets take the same members from the
selection (joints as joints, the same member order), and selecting a set's members (the Outliner's Select Set
Members, Quick Select Sets, the script command select on the set) picks the same objects, hidden and Template
ones too, with add and toggle alike."""
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
dag = import_module(kit.MODULE + ".operators.dag")
sets = import_module(kit.MODULE + ".operators.sets")


def _clean():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for coll in list(bpy.data.collections):
        if sets.is_set(coll):
            bpy.data.collections.remove(coll)


def _cubes():
    _clean()
    obs = []
    for i in range(4):
        bpy.ops.mesh.primitive_cube_add(size=1, location=(i * 2, 0, 0))
        bpy.context.object.name = f"pCube{i + 1}"
        obs.append(bpy.context.object)
    return obs


def _joints():
    _clean()
    cmds.select(cl=True)
    for z in (0, 2, 4):
        cmds.joint(p=(0, 0, z))
    arm = bpy.context.object
    if bpy.context.mode != 'POSE':
        bpy.ops.object.mode_set(mode='POSE')
    for pb in arm.pose.bones:
        pb.select = pb.name in ("joint2", "joint3")
    arm.data.bones.active = arm.data.bones["joint3"]
    return arm


def _new_set(entry):
    if entry == "menu":
        assert bpy.ops.allset.menu_item(item="Create/Sets/Set") == {'FINISHED'}
        return sets.all_sets()[-1]
    return bpy.data.collections[cmds.sets()]


def _members(coll):
    return ([o.name for o in coll.objects],
            {o.name: names for o, names in sets.joint_members(coll, bpy.context.scene).items()})


def test_create_set_takes_the_same_members():
    got = {}
    for entry in ("menu", "script"):
        obs = _cubes()
        dag.set_picked(bpy.context, obs[:3])
        cubes = _members(_new_set(entry))
        arm = _joints()
        joints = _members(_new_set(entry))
        got[entry] = (cubes, joints, arm.name)
    assert got["menu"] == got["script"], got
    assert sorted(got["menu"][0][0]) == ["pCube1", "pCube2", "pCube3"], got
    assert got["menu"][1] == ([], {got["menu"][2]: ["joint2", "joint3"]}), got


def _set_scene():
    obs = _cubes()
    coll = sets.create("set1", obs[:3])
    obs[1].hide_set(True)            # hidden
    obs[2].hide_select = True        # unselectable (a Template's look)
    dag.set_picked(bpy.context, [obs[3]])
    return coll


def _picks():
    return sorted(o.name for o in dag.picked(bpy.context))


SELECT = {
    "REPLACE": {"Select Set Members": lambda c: bpy.ops.allset.select_set_members(name=c.name, mode='REPLACE'),
                "script select": lambda c: cmds.select(c.name)},
    "ADD": {"Select Set Members": lambda c: bpy.ops.allset.select_set_members(name=c.name, mode='ADD'),
            "script select -add": lambda c: cmds.select(c.name, add=True)},
    "TOGGLE": {"Select Set Members": lambda c: bpy.ops.allset.select_set_members(name=c.name, mode='TOGGLE'),
               "script select -toggle": lambda c: cmds.select(c.name, tgl=True)},
}
WANT = {"REPLACE": ["pCube1", "pCube2", "pCube3"], "ADD": ["pCube1", "pCube2", "pCube3", "pCube4"],
        "TOGGLE": ["pCube1", "pCube2", "pCube3", "pCube4"]}


def test_select_set_members_alike():
    for mode, entries in SELECT.items():
        got = {}
        for name, entry in entries.items():
            coll = _set_scene()
            entry(coll)
            got[name] = _picks()
        assert all(v == WANT[mode] for v in got.values()), (mode, got)


def test_toggle_twice_drops_the_hidden_members_too():
    for name, entry in SELECT["TOGGLE"].items():
        coll = _set_scene()
        entry(coll)
        entry(coll)
        assert _picks() == ["pCube4"], (name, _picks())
