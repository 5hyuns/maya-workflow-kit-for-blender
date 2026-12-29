"""Commands on the picked nodes, and what a pick or a repeat does, are the same whichever way they are started, like
Maya: Extrude on objects, Delete Edge/Vertex, Parent with joints and objects, commands on a hidden picked object, what G
repeats, and what a drag selection adds or removes."""

from importlib import import_module

import bmesh
import bpy
from mathutils import Vector

import kit


def mod(name):
    return import_module(kit.MODULE + "." + name)


dag = mod("operators.dag")
drag = mod("operators.drag_select")
joints = mod("operators.joints")
js = mod("operators.joint_selection")
modal = mod("marking.modal")
menu_map = mod("ui.menu_map")
rep = mod("operators.repeat_maya")


def clear():
    if bpy.context.active_object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    bpy.ops.allset.select_all(action='DESELECT')
    rep.HISTORY.clear()


def cube(name="pCube1", loc=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    ob = bpy.context.object
    ob.name = name
    return ob


def select(*obs):
    for ob in list(bpy.context.selected_objects):
        ob.select_set(False)
    for ob in obs:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = obs[-1] if obs else None
    bpy.context.view_layer.update()


def menu(path):
    return modal.run_action(bpy.context, menu_map.MAP[path], path=path)


def counts(ob):
    if ob.mode == 'EDIT':
        bm = bmesh.from_edit_mesh(ob.data)
        return len(bm.verts), len(bm.edges), len(bm.faces)
    return len(ob.data.vertices), len(ob.data.edges), len(ob.data.polygons)


def close(a, b):
    return all(abs(a[i][j] - b[i][j]) < 1e-4 for i in range(4) for j in range(4))


# --- Extrude on objects ---------------------------------------------------------------------------------------------

EXTRUDE = {"key": lambda: bpy.ops.allset.extrude('INVOKE_DEFAULT'),
           "menu": lambda: bpy.ops.allset.menu_item(item="Edit Mesh/Extrude")}


def test_extrude_on_one_object_ends_in_face_mode():
    for route, run in EXTRUDE.items():
        clear()
        ob = cube()
        assert run() == {'FINISHED'}, route
        assert bpy.context.mode == 'EDIT_MESH', (route, bpy.context.mode)
        assert tuple(bpy.context.tool_settings.mesh_select_mode) == (False, False, True), route
        assert counts(ob) == (16, 24, 12), (route, counts(ob))
        assert sum(f.select for f in bmesh.from_edit_mesh(ob.data).faces) == 6, route


def test_extrude_on_two_objects_stays_in_object_mode():
    got = {}
    for route, run in EXTRUDE.items():
        clear()
        a, b = cube("a"), cube("b", (3, 0, 0))
        select(a, b)
        assert run() == {'FINISHED'}, route
        assert bpy.context.mode == 'OBJECT', route
        assert counts(a) == counts(b) and counts(a)[0] == 16, (route, counts(a), counts(b))
        got[route] = counts(a)
    assert got["key"] == got["menu"], got


# --- Delete Edge/Vertex ---------------------------------------------------------------------------------------------

def grid_with_vertex(kind):
    """A 4 x 4 grid (25 / 40 / 16) with one inner vertex, or one edge at it, picked."""
    clear()
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=4, y_subdivisions=4, size=4)
    ob = bpy.context.object
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type=kind)
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = bmesh.from_edit_mesh(ob.data)
    v = min(bm.verts, key=lambda v: v.co.length)
    (v if kind == 'VERT' else v.link_edges[0]).select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data)
    assert counts(ob) == (25, 40, 16)
    return ob


def test_delete_edge_vertex_from_menu_and_key():
    for kind, want in (('VERT', (24, 36, 13)), ('EDGE', (25, 39, 15))):
        for route, run in (("menu", lambda: bpy.ops.allset.menu_item(
                                item="Edit Mesh/Delete Edge/Vertex")),
                           ("Ctrl+Delete", bpy.ops.allset.delete_edge_vertex)):
            ob = grid_with_vertex(kind)
            assert 'FINISHED' in run(), (kind, route)
            assert counts(ob) == want, (kind, route, counts(ob))


# --- Parent ---------------------------------------------------------------------------------------------------------

def skeleton():
    """A chain of three joints and a cube beside it, nothing picked."""
    clear()
    bpy.context.window_manager.allset_mm_target = bpy.context.window_manager.allset_mm_joint = ""
    arm = joints.new_skeleton(bpy.context)
    names, parent = [], None
    for p in ((0, 0, 0), (0, 0, 1), (0, 0, 2)):
        parent = joints.add_joint(arm, Vector(p), parent, length=0.5)
        names.append(parent)
    joints.finish(bpy.context, arm, names)
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    ob = cube("box", (3, 1, 0))
    js.clear(bpy.context)
    select()
    return arm, names, ob


def pick_joint(route, arm, name, add=False):
    real = js.move_tool_active
    js.move_tool_active = lambda _context: route == "move"
    try:
        js.select(bpy.context, arm, name, add)
    finally:
        js.move_tool_active = real
    bpy.context.view_layer.update()


def pick_object(ob, add=True):
    js.leave(bpy.context, clear_selection=not add)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.context.view_layer.update()


def test_parent_an_object_under_the_joint_picked_last():
    for route in ("pose", "move"):
        arm, names, ob = skeleton()
        before = ob.matrix_world.copy()
        pick_object(ob, add=False)
        pick_joint(route, arm, names[1], add=True)
        mode = arm.mode
        assert bpy.ops.allset.parent() == {'FINISHED'}, route
        bpy.context.view_layer.update()
        assert (ob.parent, ob.parent_type, ob.parent_bone) == (arm, 'BONE', names[1]), route
        assert close(ob.matrix_world, before) and arm.mode == mode, route


def test_parent_a_skeleton_by_its_root_joint_under_the_object_picked_last():
    for route in ("pose", "move"):
        arm, names, ob = skeleton()
        before = arm.matrix_world.copy()
        pick_joint(route, arm, names[0])
        pick_object(ob)
        assert bpy.ops.allset.parent() == {'FINISHED'}, route
        bpy.context.view_layer.update()
        assert arm.parent == ob and close(arm.matrix_world, before), route
        # a joint inside the skeleton stays where it is and leaves the skeleton alone
        arm, names, ob = skeleton()
        pick_joint(route, arm, names[1])
        pick_object(ob)
        assert bpy.ops.allset.parent() == {'CANCELLED'}, route
        assert arm.parent is None, route


# --- a hidden picked object -----------------------------------------------------------------------------------------

def hidden_pick(name="hid", loc=(5, 0, 0)):
    """An object hidden with h: still picked, like Maya."""
    ob = cube(name, loc)
    select(ob)
    assert bpy.ops.allset.visibility(action='TOGGLE') == {'FINISHED'}
    assert ob.hide_viewport and dag.picked(bpy.context) == [ob]
    return ob


def test_commands_work_on_a_hidden_picked_object():
    clear()
    hidden_pick()
    assert bpy.ops.allset.delete() == {'FINISHED'} and "hid" not in bpy.data.objects

    clear()
    ob = hidden_pick()
    assert bpy.ops.allset.duplicate() == {'FINISHED'}
    copy = bpy.context.view_layer.objects.active
    assert copy is not ob and copy.hide_viewport and dag.picked(bpy.context) == [copy]
    assert bpy.ops.allset.delete() == {'FINISHED'} and "hid" in bpy.data.objects, "only the copy was picked"

    clear()
    ob = hidden_pick()
    assert bpy.ops.allset.group() == {'FINISHED'}
    assert ob.parent is not None and ob.hide_viewport
    assert bpy.context.selected_objects == [ob.parent] and dag.picked(bpy.context) == [ob.parent]


def test_parent_takes_a_hidden_picked_child():
    clear()
    a, b = cube("a"), cube("b", (3, 0, 0))
    a.hide_viewport = True
    bpy.context.view_layer.update()
    select(b)
    dag.set_picked(bpy.context, [a, b])
    assert dag.picked(bpy.context) == [a, b]
    assert bpy.ops.allset.parent() == {'FINISHED'} and a.parent == b and a.hide_viewport
    assert bpy.ops.allset.unparent() == {'FINISHED'} and a.parent is None


def test_a_new_selection_drops_the_hidden_pick():
    clear()
    other = cube("other")
    hid = hidden_pick()
    select(other)
    assert dag.picked(bpy.context) == [other]
    other.select_set(False)
    assert dag.picked(bpy.context) == [], "the other object was picked since"

    clear()
    hid = hidden_pick()
    assert bpy.ops.allset.select_all(action='DESELECT') is not None
    assert dag.picked(bpy.context) == [] and not bpy.ops.allset.delete.poll()
    assert hid.name in bpy.data.objects


def test_show_selected_shows_only_the_picked_object():
    clear()
    b = cube("b")
    a = hidden_pick("a")
    select(b)
    bpy.ops.allset.visibility(action='SHOW_SELECTED')
    assert a.hide_viewport, "another object is selected"
    dag.set_picked(bpy.context, [a])
    bpy.ops.allset.visibility(action='SHOW_SELECTED')
    assert not a.hide_viewport and a.select_get()


# --- what G repeats -------------------------------------------------------------------------------------------------

def test_keys_that_g_does_not_repeat():
    clear()
    ob = cube()
    assert menu("Create/Polygon Primitives/Cube") == {'FINISHED'}
    before = rep.label(bpy.context)
    select(ob)
    assert bpy.ops.allset.duplicate('EXEC_DEFAULT', True) == {'FINISHED'}
    assert rep.label(bpy.context) == before
    assert bpy.ops.allset.group('EXEC_DEFAULT', True) == {'FINISHED'}
    assert rep.label(bpy.context) == before
    assert menu("Edit/Group") == {'FINISHED'}
    assert rep.label(bpy.context) != before and "Group" in rep.label(bpy.context)
    for idname in ("ALLSET_OT_grow_selection", "ALLSET_OT_shrink_selection", "ALLSET_OT_duplicate",
                   "ALLSET_OT_group"):
        assert rep.repeatable(idname), (idname, "from the menu it is a command")


# --- drag selection -------------------------------------------------------------------------------------------------

def stroke(style, shift, ctrl, faces):
    """The selection after a stroke over ``faces`` with the faces 1 - 3 selected."""
    before = {1, 2, 3}
    mode = drag.stroke_mode(style, shift, ctrl, faces[0] in before)
    touched = set(faces)
    return {'SET': touched, 'ADD': before | touched, 'SUB': before - touched}[mode]


def test_what_a_stroke_does():
    on, off = (3, 4, 5, 6), (5, 6, 7)           # from a selected face, from a face that isn't
    add_on, add_off, less = {1, 2, 3, 4, 5, 6}, {1, 2, 3, 5, 6, 7}, {1, 2}
    keep = {1, 2, 3}
    plain, shift, ctrl, both = (False, False), (True, False), (False, True), (True, True)
    want = {
        'TAB': {plain: (less, add_off), shift: (less, add_off), ctrl: (add_on, add_off), both: (add_on, add_off)},
        'DRAG': {plain: (set(on), set(off)), shift: (less, add_off), ctrl: (less, keep), both: (add_on, add_off)},
        'PAINT': {plain: (add_on, add_off), shift: (add_on, add_off), ctrl: (less, keep), both: (less, keep)},
    }
    for style, rows in want.items():
        for mods, (from_on, from_off) in rows.items():
            assert stroke(style, *mods, on) == from_on, (style, mods)
            assert stroke(style, *mods, off) == from_off, (style, mods)


def test_paint_operations_set_the_plain_paint_stroke():
    class Options:
        mode = 'SUB'

        def is_property_set(self, name):
            return name == "mode"

    assert drag.circle_mode(Options(), 'PAINT', False, False, False) == 'SUB'
    assert drag.circle_mode(Options(), 'PAINT', True, False, False) == 'ADD'
    assert drag.circle_mode(Options(), 'DRAG', False, False, False) == 'SET'
    assert drag.circle_mode(None, 'PAINT', False, False, False) == 'ADD'
