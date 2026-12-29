"""Every rename entry follows one rule (naming.rename_object / follow_shape), like Maya: the Channel Box and
Attribute Editor name fields, the Status Line input, maya.cmds rename; Duplicate names its shapes the same way."""
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
il = import_module(kit.MODULE + ".ui.input_line")

# (objects, the one to rename, its shape name or None for the numbered one, typed name, transform, shape)
CASES = [
    (["pCube1", "pCube2"], "pCube2", None, "pCube1", "pCube2", "pCubeShape2"),
    (["ctrl"], "ctrl", "ctrlShape", "ctrl2", "ctrl2", "ctrl2Shape"),
    (["ctrl"], "ctrl", "ctrlMesh", "ctrl2", "ctrl2", "ctrl2Mesh"),
    (["pCube1"], "pCube1", None, "box01", "box01", "boxShape1"),
    (["pCube1"], "pCube1", None, "top", "top1", "topShape1"),
    (["pCube1"], "pCube1", None, "my-box 1", "my_box_1", "my_box_Shape1"),
]


def _clean():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for me in list(bpy.data.meshes):
        bpy.data.meshes.remove(me)


def _cube(name, shape=None):
    ob = bpy.data.objects.new(name, bpy.data.meshes.new(shape or name.replace("pCube", "pCubeShape")))
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _pick(ob):
    for o in bpy.context.scene.objects:
        o.select_set(o == ob)
    bpy.context.view_layer.objects.active = ob


def _rename(entry, case):
    _clean()
    names, target, shape, text = case[:4]
    obs = {n: _cube(n, shape if n == target else None) for n in names}
    ob = obs[target]
    _pick(ob)
    if entry == "channel_box":
        bpy.context.scene.allset_cb.lead_name = text
    elif entry == "attribute_editor":
        bpy.context.scene.allset_cb.ae_name = text
    elif entry == "input_line":
        il.rename(bpy.context, text)
    else:
        cmds.rename(target, text)
    return ob.name, ob.data.name


def test_every_entry_renames_alike():
    """(The Status Line input alone refuses a text that is no name as it stands, like Maya.)"""
    for case in CASES:
        for entry in ("channel_box", "attribute_editor", "input_line", "cmds"):
            got = _rename(entry, case)
            want = ("pCube1", "pCubeShape1") if entry == "input_line" and case[3] == "my-box 1" else case[4:]
            assert got == want, (entry, case, got)


def test_duplicate_names_the_shape_like_a_rename():
    for shape, want in (("boxMesh", ("box1", "box1Mesh")), (None, ("pCube2", "pCubeShape2"))):
        for entry in ("menu", "cmds"):
            _clean()
            ob = _cube("box" if shape else "pCube1", shape)
            _pick(ob)
            if entry == "menu":
                assert bpy.ops.allset.duplicate() == {'FINISHED'}
                new = bpy.context.view_layer.objects.active
            else:
                new = bpy.data.objects[cmds.duplicate(ob.name)[0]]
            assert (new.name, new.data.name) == want, (entry, shape, new.name, new.data.name)


def test_search_and_replace_numbers_like_a_rename():
    """Modify > Search and Replace Names: a taken name gets the next number (box1 exists: pCube1 -> box2), like
    Maya; Hierarchy / All rename the shapes as their own nodes, Selected lets them follow the transforms."""
    for scope, want in (('ALL', {"box2": "boxShape1", "box3": "boxShape2", "box4": "boxShape3"}),
                        ('SELECTED', {"box2": "boxShape2", "box3": "boxShape3"})):
        _clean()
        _cube("box1", "box1Shape")
        cubes = [_cube(f"pCube{i}") for i in (1, 2, 3)]
        for o in bpy.context.scene.objects:
            o.select_set(o in cubes[:2])
        bpy.context.view_layer.objects.active = cubes[0]
        assert bpy.ops.allset.search_replace_names(search="pCube", replace="box", scope=scope) == {'FINISHED'}
        got = {o.name: o.data.name for o in cubes if o.name.startswith("box")}
        assert got == want, (scope, got)


def test_prefix_numbers_like_a_rename():
    _clean()
    a = _cube("pCube1")
    _cube("L_pCube1", "L_pCubeShape9")
    _pick(a)
    assert bpy.ops.allset.prefix_hierarchy(prefix="L_") == {'FINISHED'}
    assert (a.name, a.data.name) == ("L_pCube2", "L_pCubeShape1"), (a.name, a.data.name)
