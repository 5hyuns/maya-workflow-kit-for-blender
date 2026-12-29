"""What G repeats in the file read next: a command of the Create menu that makes something new, through whatever entry it
ran. A sphere is like Maya; for the other items of the Create menu it is the kit's own rule. Every other command leaves
nothing to repeat (the kit's own rule; ``OPEN`` names the known limits)."""

from importlib import import_module

import bpy

import kit

repeat_maya = import_module(kit.MODULE + ".operators.repeat_maya")
menu_map = import_module(kit.MODULE + ".ui.menu_map")

# Known limits, held as the kit has them: a file brings the objects that were picked when it was saved.
OPEN = {
    "Delete, then the Status Line's Open button": "G has nothing to repeat.",
    "any command, then File > Open Scene": "G has nothing to repeat.",
}
# The Create menu's commands that G does not repeat there, by menu item.
LEFT_OUT = {
    "Create/Sets/Set": "holds the selection",
    "Create/Sets/Quick Select Set...": "holds the selection",
    "Create/Sweep Mesh": "works on the selected curves",
    "Create/Lights/Dome Light": "replaces the World's image",
    "Create/Cameras/Stereo Camera": "turns the scene's stereoscopy on",
}
# Kept, but not run here: they wait for clicks in a view or for a file window.
NEEDS_A_USER = {"Create/Curve Tools/CV Curve Tool", "Create/Curve Tools/EP Curve Tool",
                "Create/Curve Tools/Three Point Circular Arc", "Create/Curve Tools/Two Point Circular Arc", "Create/SVG"}


def _items():
    return {path: action for path, action in menu_map.MAP.items() if repeat_maya._recordable(action)}


def _create():
    return {path: action for path, action in _items().items() if path.startswith("Create/")}


def test_the_create_menu_is_kept_but_for_the_named_items():
    create = _create()
    assert len(create) > 35, len(create)
    left_out = {path for path, action in create.items() if not repeat_maya.outlives_load(action, path)}
    assert left_out == set(LEFT_OUT), left_out ^ set(LEFT_OUT)
    for path, action in create.items():             # a shelf or marking menu entry of the item, the bare operator
        for entry in ((("item", path), None), (action, None)):
            assert repeat_maya.outlives_load(*entry) == (path not in LEFT_OUT), (path, entry)


def test_no_other_menu_item_is_kept():
    """An item of another menu is kept only when it runs the very command of a Create item."""
    create = [menu_map.normalize(action) for action in _create().values()]
    kept = {path for path, action in _items().items()
            if not path.startswith("Create/") and repeat_maya.outlives_load(action, path)}
    assert not {path for path in kept if menu_map.normalize(menu_map.MAP[path]) not in create}, kept
    for path in ("Edit/Delete", "Render/Batch Render", "Render/Render Sequence", "Script Editor/Edit/Clear Input",
                 "Modify/Convert/NURBS to Polygons", "Trax Editor/Edit/Trim Before", "Deform/Lattice#2/Reset Lattice",
                 "File/Save Scene", "File/New Scene", "Windows/Playblast", "Edit/Duplicate", "Mesh/Combine"):
        assert path in menu_map.MAP and path not in kept, path


def _there():
    """What the scene has: its objects with data, place, parent, modifiers and collections, its World and settings."""
    scene = bpy.context.scene
    render = scene.render
    return ({ob.name: (ob.data and ob.data.name, tuple(map(tuple, ob.matrix_world)), ob.parent and ob.parent.name,
                       tuple(m.name for m in ob.modifiers), tuple(c.name for c in ob.users_collection),
                       len(ob.data.vertices) if ob.type == 'MESH' else 0) for ob in bpy.data.objects},
            (scene.world and scene.world.name, scene.world and len(scene.world.node_tree.nodes),
             scene.frame_start, scene.frame_end, render.use_multiview, render.resolution_x, render.resolution_y))


def test_a_kept_create_item_changes_nothing_that_is_there():
    changed, nothing_new, ran = [], [], 0
    for path, action in _create().items():
        if path in LEFT_OUT or path in NEEDS_A_USER:
            continue
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob)
        bpy.ops.mesh.primitive_cube_add(size=2)
        cube = bpy.context.object
        cube.name = "there"
        cube.modifiers.new("Bevel", 'BEVEL')
        objects, settings = _there()
        with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
            bpy.ops.allset.menu_item(item=path)
        now, settings_now = _there()
        ran += 1
        if now.get("there") != objects["there"] or settings_now != settings:
            changed.append((path, now.get("there"), settings_now))
        if len(now) < 2:
            nothing_new.append(path)
    assert ran > 30, ran
    assert not changed and not nothing_new, (changed, nothing_new)
