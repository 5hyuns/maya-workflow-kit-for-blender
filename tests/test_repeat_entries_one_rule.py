"""What G (Edit > Repeat) repeats after a command, by the entry that ran it. Like Maya: a menu item, a hotbox menu row,
a shelf button and a marking menu item that runs a command are what G repeats next; a hotkey leaves what G repeats as it was (only Extrude's key is repeated);
the Vertex / Edge / Face items of the view's marking menu and a script command leave it as it was too.

Every row starts the same way: Create > Polygon Primitives > Sphere from the menu (so G would make a second sphere),
then the scene of the command, the entry, and G. The numbers are the spheres after G and the command's own count
before and after G."""

from importlib import import_module

import bpy

import kit

modal = import_module(kit.MODULE + ".marking.modal")
menus = import_module(kit.MODULE + ".marking.menus")
repeat_maya = import_module(kit.MODULE + ".operators.repeat_maya")
after_steps = import_module(kit.MODULE + ".after_steps")
runner = import_module(kit.MODULE + ".command_line.runner")
shelf_data = import_module(kit.MODULE + ".ui.shelf_data")

SPHERE = "Create/Polygon Primitives/Sphere"


# --- entries --------------------------------------------------------------------------------------------------

def menu(path):
    return lambda: bpy.ops.allset.menu_item(item=path, hotkey=True)


def hotbox(path):
    """A hotbox menu name opens the main menu itself: the entry is a click on that menu's row."""
    return lambda: bpy.ops.allset.menu_item(item=path, clicked=True)


def shelf(name, label):
    def run():
        buttons = next(tab[2] for tab in shelf_data.SHELVES if tab[0] == name)
        index = next(i for i, button in enumerate(buttons) if button[0] == label)
        return bpy.ops.allset.shelf_button(shelf=name, index=index)
    return run


def marking(menu_name, slot):
    """The item at ``slot`` of marking menu ``menu_name``, run the way the marking menu runs it."""
    label, action = getattr(menus, menu_name).radial[slot]
    return lambda: modal.run_action(bpy.context, action, label=label)


def key(idname, **props):
    mod, name = idname.split(".")

    def run():
        with after_steps.as_key():        # the keymap's way: invoked, its own undo step, registered
            return getattr(getattr(bpy.ops, mod), name)('INVOKE_DEFAULT', True, **props)
    return run


def user_key(path):
    """A key the user bound to menu item ``path`` in the Hotkey Editor: the keymap item runs the menu item."""
    def run():
        with after_steps.as_key():
            return bpy.ops.allset.menu_item('INVOKE_DEFAULT', True, item=path, hotkey=True)
    return run


def script(line):
    return lambda: runner.run(line, remember=False)


# --- scenes and counts ----------------------------------------------------------------------------------------

def _object_mode():
    if bpy.context.object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')


def _pick(ob):
    for other in bpy.context.scene.objects:
        other.select_set(other is ob)
    bpy.context.view_layer.objects.active = ob


def _start():
    """An empty scene, then the menu's Sphere: what G repeats now."""
    _object_mode()
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.context.scene.frame_set(5)
    repeat_maya.HISTORY.clear()
    assert bpy.ops.allset.menu_item(item=SPHERE, hotkey=True) == {'FINISHED'}
    _object_mode()
    assert repeat_maya.label(bpy.context) == 'Repeat "Sphere"'


def _spheres():
    return sum(ob.name.startswith("pSphere") for ob in bpy.context.scene.objects)


def _box():
    """A cube named box, picked (made by a plain call: not a command of the scene's history)."""
    bpy.ops.mesh.primitive_cube_add(location=(5.0, 0.0, 0.0))
    ob = bpy.context.object
    ob.name = "box"
    _pick(ob)
    return ob


class Cube:
    """Create > Polygon Primitives > Cube: the count is the cubes."""
    @staticmethod
    def scene():
        pass

    @staticmethod
    def count():
        return sum(ob.name.startswith("pCube") for ob in bpy.context.scene.objects)

    before_g = staticmethod(_object_mode)


class SetKey:
    """Key > Set Key on box at frame 5, G at frame 7: the count is the frames with a Translate X key."""
    @staticmethod
    def scene():
        _box()

    @staticmethod
    def count():
        return sorted(round(k.co.x) for fc in kit.fcurves(bpy.data.objects["box"])
                      if (fc.data_path, fc.array_index) == ("location", 0) for k in fc.keyframe_points)

    @staticmethod
    def before_g():
        _pick(bpy.data.objects["box"])
        bpy.context.scene.frame_set(7)


class Extrude:
    """Edit Mesh > Extrude on one face of box: the count is box's faces."""
    @staticmethod
    def scene():
        ob = _box()
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='FACE')
        bpy.ops.mesh.select_all(action='DESELECT')
        bpy.ops.object.mode_set(mode='OBJECT')
        ob.data.polygons[0].select = True
        bpy.ops.object.mode_set(mode='EDIT')

    @staticmethod
    def count():
        ob = bpy.data.objects["box"]
        ob.update_from_editmode()
        return len(ob.data.polygons)

    @staticmethod
    def before_g():
        pass


class Face:
    """Select > Components > Face on box (back to object mode before G): the count is 1 in component mode."""
    @staticmethod
    def scene():
        _box()

    @staticmethod
    def count():
        return int(bpy.context.mode == 'EDIT_MESH')

    @staticmethod
    def before_g():
        _object_mode()
        _pick(bpy.data.objects["box"])


class ShowLastHidden:
    """Display > Show > Show Last Hidden with box hidden by H: the count is 1 when box is shown."""
    @staticmethod
    def scene():
        _box()
        bpy.ops.allset.visibility(action='HIDE')

    @staticmethod
    def count():
        ob = bpy.data.objects["box"]
        return int(not (ob.hide_viewport or ob.hide_get()))

    @staticmethod
    def before_g():
        pass


class ShowAllComponents:
    """Display > Show > All Components with one face of box hidden: the count is box's hidden faces."""
    @staticmethod
    def scene():
        ob = _box()
        ob.data.polygons[0].hide = True
        bpy.ops.object.mode_set(mode='EDIT')

    @staticmethod
    def count():
        ob = bpy.data.objects["box"]
        ob.update_from_editmode()
        return sum(p.hide for p in ob.data.polygons)

    @staticmethod
    def before_g():
        pass


class Duplicate:
    """Edit > Duplicate of box: the count is the objects that are not spheres."""
    @staticmethod
    def scene():
        _box()

    @staticmethod
    def count():
        return sum(not ob.name.startswith("pSphere") for ob in bpy.context.scene.objects)

    @staticmethod
    def before_g():
        pass


class Divide:
    """Edit Mesh > Add Divisions on box picked as an object (the whole mesh): the count is box's faces."""
    @staticmethod
    def scene():
        _box()

    @staticmethod
    def count():
        ob = bpy.data.objects["box"]
        ob.update_from_editmode()
        return len(ob.data.polygons)

    @staticmethod
    def before_g():
        pass


def after_g(command, entry):
    """(Edit > Repeat's text after the entry, spheres after G, the command's count after the entry, after G)."""
    _start()
    command.scene()
    res = entry()
    assert isinstance(res, set) and 'FINISHED' in res or getattr(res, "error", None) is False, res
    text = repeat_maya.label(bpy.context)
    first = command.count()
    command.before_g()
    if text == 'Repeat "Sphere"':
        _object_mode()                    # the sphere is made in object mode, as it was the first time
    assert bpy.ops.allset.repeat_last() == {'FINISHED'}
    second = command.count()
    _object_mode()
    return text, _spheres(), first, second


KEPT = 'Repeat "Sphere"'          # the entry left what G repeats as it was: G makes the second sphere

# (command, entry name, entry, (Edit > Repeat, spheres after G, count after the entry, count after G))
ROWS = (
    (Cube, "menu item", menu("Create/Polygon Primitives/Cube"), ('Repeat "Cube"', 1, 1, 2)),
    (Cube, "hotbox", hotbox("Create/Polygon Primitives/Cube"), ('Repeat "Cube"', 1, 1, 2)),
    (Cube, "shelf", shelf("Polygons", "Polygon Cube"), ('Repeat "Cube"', 1, 1, 2)),
    (Cube, "script", script("cmds.polyCube()"), (KEPT, 2, 1, 1)),
    (SetKey, "key S", key("allset.set_key"), (KEPT, 2, [5], [5])),
    (SetKey, "menu item", menu("Key/Set Key"), ('Repeat "Set Key"', 1, [5], [5, 7])),
    (SetKey, "hotbox", hotbox("Key/Set Key"), ('Repeat "Set Key"', 1, [5], [5, 7])),
    (SetKey, "shelf", shelf("Animation", "Set Key"), ('Repeat "Set Key"', 1, [5], [5, 7])),
    (SetKey, "script", script("cmds.setKeyframe()"), (KEPT, 2, [5], [5])),
    (Extrude, "key Ctrl+E", key("allset.extrude"), ('Repeat "Extrude"', 1, 10, 14)),
    (Extrude, "menu item", menu("Edit Mesh/Extrude"), ('Repeat "Extrude"', 1, 10, 14)),
    (Extrude, "hotbox", hotbox("Edit Mesh/Extrude"), ('Repeat "Extrude"', 1, 10, 14)),
    (Extrude, "shelf", shelf("Polygons", "Extrude"), ('Repeat "Extrude"', 1, 10, 14)),
    (Face, "key F11", key("allset.component_mode", type='FACE'), (KEPT, 2, 1, 0)),
    (Face, "marking menu", marking("RMB_MESH", "S"), (KEPT, 2, 1, 0)),
    (Duplicate, "key Ctrl+D", key("allset.duplicate"), (KEPT, 2, 2, 2)),
    (Duplicate, "menu item", menu("Edit/Duplicate"), ('Repeat "Duplicate"', 1, 2, 3)),
    (Duplicate, "hotbox", hotbox("Edit/Duplicate"), ('Repeat "Duplicate"', 1, 2, 3)),
    (Duplicate, "script", script("cmds.duplicate()"), (KEPT, 2, 2, 2)),
    # a key is a key, also one the user bound to a menu item that has no key of its own
    (Cube, "key bound by the user", user_key("Create/Polygon Primitives/Cube"), (KEPT, 2, 1, 1)),
    (Divide, "key bound by the user", user_key("Edit Mesh/Add Divisions"), (KEPT, 2, 24, 24)),
    # a marking menu item that runs a command
    (Cube, "marking menu", marking("SHIFT_DEFAULT", "S"), ('Repeat "Cube"', 1, 1, 2)),
    (Extrude, "marking menu", marking("SHIFT_FACE", "S"), ('Repeat "Extrude Face"', 1, 10, 14)),
    # a mesh command on a whole object: the menu row runs it by the item's object-mode rule
    (Divide, "menu item", menu("Edit Mesh/Add Divisions"), ('Repeat "Add Divisions"', 1, 24, 96)),
    (Divide, "hotbox", hotbox("Edit Mesh/Add Divisions"), ('Repeat "Add Divisions"', 1, 24, 96)),
    # two commands that G repeats from no entry
    (ShowLastHidden, "menu item", menu("Display/Show/Show Last Hidden"), (KEPT, 2, 1, 1)),
    (ShowLastHidden, "hotbox", hotbox("Display/Show/Show Last Hidden"), (KEPT, 2, 1, 1)),
    (ShowLastHidden, "key Ctrl+Shift+H", key("allset.visibility", action='SHOW_LAST'), (KEPT, 2, 1, 1)),
    (ShowAllComponents, "menu item", menu("Display/Show/All Components"), (KEPT, 2, 0, 0)),
    (ShowAllComponents, "hotbox", hotbox("Display/Show/All Components"), (KEPT, 2, 0, 0)),
    (ShowAllComponents, "key Ctrl+Alt+H", key("allset.show_all_components"), (KEPT, 2, 0, 0)),
)
# Known limits, held as the kit has them (G does not repeat the Select menu's Face item): the rows are checked so that
# a change shows here. The list may only get shorter.
AS_NOW = (
    (Face, "menu item", menu("Select/Components/Face"), (KEPT, 2, 1, 0)),
    (Face, "hotbox", hotbox("Select/Components/Face"), (KEPT, 2, 1, 0)),
)


def _check(rows):
    wrong = []
    for command, name, entry, want in rows:
        got = after_g(command, entry)
        print(command.__name__, name, got, flush=True)
        if got != want:
            wrong.append((command.__name__, name, got, want))
    assert not wrong, wrong


def test_g_after_each_entry():
    _check(ROWS)


def test_g_after_the_entries_left_as_they_are():
    _check(AS_NOW)


def test_every_entry_kind_is_in_the_table():
    kinds = {name.split()[0] for _c, name, _e, _w in ROWS + AS_NOW}
    assert kinds == {"menu", "hotbox", "shelf", "marking", "key", "script"}, kinds


def test_only_extrude_has_a_key_g_repeats():
    assert repeat_maya.KEY_REPEATS == {"ALLSET_OT_extrude"}, repeat_maya.KEY_REPEATS


def test_the_menu_items_g_does_not_repeat():
    assert repeat_maya.MENU_NO_RECORD == {"Display/Show/Show Last Hidden", "Display/Show/All Components"}
