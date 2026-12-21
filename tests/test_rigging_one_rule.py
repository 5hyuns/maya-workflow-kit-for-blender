"""A command on the picked joints does the same whichever way they were picked (Pose Mode, Edit Mode with the Move tool,
Object Mode after an object was picked on top of them) and whichever way it is run (key, menu, tool settings)."""

from importlib import import_module

import bpy
from mathutils import Vector

import kit

joints = import_module(kit.MODULE + ".operators.joints")
js = import_module(kit.MODULE + ".operators.joint_selection")
labels = import_module(kit.MODULE + ".operators.joint_labels")
marking = import_module(kit.MODULE + ".marking")
nodes = import_module(kit.MODULE + ".operators.picked_nodes")
norm = import_module(kit.MODULE + ".operators.skin_normalize_weights")
skin = import_module(kit.MODULE + ".operators.skin")
wps = import_module(kit.MODULE + ".operators.weight_paint_settings")

ROUTES = ("pose", "move")
MODE = {"pose": 'POSE', "move": 'EDIT'}


def scene():
    """A chain of four joints, a fifth joint below the first one, and a cube; nothing picked."""
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    bpy.context.window_manager.allset_mm_target = bpy.context.window_manager.allset_mm_joint = ""
    arm = joints.new_skeleton(bpy.context)
    names, parent = [], None
    for p in ((0, 0, 0), (1, 0, 1), (0, 0, 2), (0, 0, 3)):
        parent = joints.add_joint(arm, Vector(p), parent, length=0.5)
        names.append(parent)
    names.append(joints.add_joint(arm, Vector((-2, 0, 1)), names[0], length=0.5))
    joints.finish(bpy.context, arm, names)
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.mesh.primitive_cube_add(size=1, location=(3, 0, 0))
    cube = bpy.context.object
    js.clear(bpy.context)
    for ob in bpy.context.scene.objects:
        ob.select_set(False)
    bpy.context.view_layer.objects.active = None
    bpy.context.view_layer.update()
    return arm, names, cube


def empty(name, loc=(0, 0, 0)):
    ob = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    return ob


def pick_joints(route, arm, names, add=False):
    """Clicks on joints: the first replaces the selection (``add``: Shift), the others with Shift."""
    real = js.move_tool_active
    js.move_tool_active = lambda _context: route == "move"
    try:
        for i, name in enumerate(names):
            js.select(bpy.context, arm, name, add or i > 0)
    finally:
        js.move_tool_active = real
    bpy.context.view_layer.update()
    assert arm.mode == MODE[route], (route, arm.mode)


def pick_object(ob, add=True):
    js.leave(bpy.context, clear_selection=not add)
    if not add:
        for o in bpy.context.selected_objects:
            o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.context.view_layer.update()


def bones(arm):
    return {b.name: b.parent.name if b.parent else None
            for b in (arm.data.edit_bones if arm.mode == 'EDIT' else arm.data.bones)}


def test_every_route_picks_the_same_nodes():
    for route in ROUTES:
        arm, n, cube = scene()
        pick_joints(route, arm, [n[0]])
        assert nodes.nodes(bpy.context) == [(arm, n[0])], route
        pick_object(cube)
        assert nodes.nodes(bpy.context) == [(arm, n[0]), (cube, "")], (route, nodes.nodes(bpy.context))
        pick_joints(route, arm, [n[2]], add=True)
        got = nodes.nodes(bpy.context)
        assert got[-1] == (arm, n[2]) and sorted(x[1] for x in got) == sorted(["", n[0], n[2]]), (route, got)
        assert nodes.lead(bpy.context) == (arm, n[2])


def test_a_whole_chain_picked_joint_by_joint():
    for route in ROUTES:
        for order in ((0, 1, 2), (2, 1, 0)):
            arm, n, cube = scene()
            pick_joints(route, arm, [n[i] for i in order])
            got = nodes.joint_names(arm)
            assert sorted(got) == sorted(n[:3]) and got[-1] == n[order[-1]], (route, order, got)
            pick_object(cube)
            assert sorted(b for _ob, b in nodes.joints(bpy.context)) == sorted(n[:3]), (route, order)


def test_shift_click_takes_a_joint_off_again():
    for route in ROUTES:
        arm, n, _cube = scene()
        pick_joints(route, arm, [n[0], n[2]])
        assert nodes.joint_names(arm) == [n[0], n[2]], (route, nodes.joint_names(arm))
        pick_joints(route, arm, [n[2]], add=True)
        assert nodes.joint_names(arm) == [n[0]], (route, nodes.joint_names(arm))
    # the joint left picked still carries everything below it (this scene is in Edit Mode)
    assert all(eb.select for eb in arm.data.edit_bones)


def test_a_skeleton_picked_as_an_object_is_the_object():
    arm, n, cube = scene()
    pick_joints("pose", arm, [n[1]])
    bpy.ops.object.mode_set(mode='OBJECT')          # its bones keep their selection
    assert arm.pose.bones[n[1]].select
    assert nodes.nodes(bpy.context) == [(arm, "")] and nodes.lead(bpy.context) == (arm, "")
    pick_object(cube, add=False)
    pick_object(arm)
    assert nodes.nodes(bpy.context) == [(cube, ""), (arm, "")]


def test_constrain_an_object_to_a_joint():
    for route in ROUTES:
        for ctype in ('COPY_LOCATION', 'CHILD_OF'):
            arm, n, cube = scene()
            before = cube.matrix_world.copy()
            pick_joints(route, arm, [n[1]])
            pick_object(cube)
            assert bpy.ops.allset.constrain(type=ctype) == {'FINISHED'}
            con = cube.constraints[-1]
            assert (con.target, con.subtarget) == (arm, n[1]), (route, ctype, con.target, con.subtarget)
            bpy.context.view_layer.update()
            want = arm.matrix_world @ arm.pose.bones[n[1]].head if ctype == 'COPY_LOCATION' else before.translation
            assert (cube.matrix_world.translation - want).length < 1e-4, (route, ctype)


def test_constrain_a_joint_to_an_object():
    for route in ROUTES:
        arm, n, cube = scene()
        pick_object(cube, add=False)
        pick_joints(route, arm, [n[1]], add=True)
        assert bpy.ops.allset.constrain(type='COPY_LOCATION') == {'FINISHED'}, route
        assert not arm.constraints and arm.mode == 'POSE'
        assert {pb.name: [c.target for c in pb.constraints] for pb in arm.pose.bones if pb.constraints} == {
            n[1]: [cube]}, route
        assert nodes.joint_names(arm) == [n[1]], "the joint stays picked"
        # and off again with the same two picked
        assert bpy.ops.allset.remove_constraint_target() == {'FINISHED'}
        assert not arm.pose.bones[n[1]].constraints


def test_constraint_targets_come_in_pick_order():
    _arm, _n, cube = scene()
    late, early = empty("alpha", (1, 0, 0)), empty("zeta", (0, 1, 0))
    pick_object(early, add=False)
    pick_object(late)
    pick_object(cube)
    assert bpy.ops.allset.constrain(type='COPY_LOCATION') == {'FINISHED'}
    assert [c.name.split(":")[2] for c in cube.constraints] == ["zeta", "alpha"], [c.name for c in cube.constraints]


def test_ik_handle_from_the_two_picked_joints():
    for route in ROUTES:
        arm, n, _cube = scene()
        pick_joints(route, arm, [n[0], n[2]])
        assert bpy.ops.allset.ik_handle('EXEC_DEFAULT') == {'FINISHED'}, route
        ik = {pb.name: c.chain_count for pb in arm.pose.bones for c in pb.constraints if c.type == 'IK'}
        assert ik == {n[1]: 2}, (route, ik)


def test_bind_skin_to_the_selected_joints():
    for route in ROUTES:
        for mesh_last in (True, False):
            arm, n, cube = scene()
            if not mesh_last:
                pick_object(cube, add=False)
            pick_joints(route, arm, [n[0], n[1]], add=not mesh_last)
            if mesh_last:
                pick_object(cube)
            assert bpy.ops.allset.bind_skin(bind_to='SELECTED', remove_unused=False) == {'FINISHED'}
            got = sorted(vg.name for vg in skin.influences(cube))
            assert got == sorted(n[:2]), (route, "mesh last" if mesh_last else "joints last", got)


def test_joint_label_center_is_the_picked_joint_only():
    for route in ROUTES:
        arm, n, _cube = scene()
        for name in n:
            labels.set_label(labels.store(arm, name), side=1)
        pick_joints(route, arm, [n[0]])
        assert bpy.ops.allset.joint_label(side='CENTER') == {'FINISHED'}
        got = [labels.get_label(labels.store(arm, name))[0] for name in n]
        assert got == [labels.CENTER, 1, 1, 1, 1], (route, got)


def test_menu_does_what_the_keys_do_with_joints():
    pairs = (("parent", "parent_joint", (4, 2)), ("unparent", "unparent_joint", (2,)),
             ("delete", "delete_joints", (2,)))
    for route in ROUTES:
        for menu, key, picks in pairs:
            got = []
            for op in (menu, key):
                arm, n, cube = scene()
                pick_joints(route, arm, [n[i] for i in picks])
                before = bones(arm)
                assert getattr(bpy.ops.allset, op)() == {'FINISHED'}, (route, op)
                assert bones(arm) != before and cube.name in bpy.data.objects, (route, op)
                got.append(bones(arm))
            assert got[0] == got[1], (route, menu, got)


def test_right_click_opens_the_joint_menu():
    for route in ROUTES:
        arm, n, _cube = scene()
        pick_joints(route, arm, [n[1]])
        assert marking.resolve("RMB", bpy.context) == ("pie", marking.idname("RMB_JOINT")), route
        js.clear(bpy.context)
        assert marking.resolve("RMB", bpy.context) == ("pie", marking.idname("RMB_EMPTY")), route


def _bound(**options):
    arm, n, cube = scene()
    pick_joints("pose", arm, [n[0]])
    pick_object(cube)
    assert bpy.ops.allset.bind_skin(**options) == {'FINISHED'}
    pick_object(cube, add=False)
    return cube


def test_every_control_sets_the_normalize_mode_alike():
    def menu(mode):
        assert bpy.ops.allset.skin_normalize_mode(mode=mode) == {'FINISHED'}

    def panel(mode):
        wps.state(bpy.context).normalize_mode = mode

    def paint(mode):
        assert bpy.ops.allset.paint_skin_weights('EXEC_DEFAULT', settings=True, normalize=mode) == {'FINISHED'}
    for mode in ("NONE", "POST"):
        for route in (menu, panel, paint):
            cube = _bound()
            route(mode)
            assert skin.normalize_mode(cube) == mode, (route.__name__, mode)
            assert (norm.sum_modifier(cube) is not None) == (mode == "NONE"), (route.__name__, mode)
        cube = _bound(normalize=mode)
        assert skin.normalize_mode(cube) == mode and (norm.sum_modifier(cube) is not None) == (mode == "NONE"), mode
    cube = _bound()
    wps.state(bpy.context).auto_normalize = False
    assert skin.normalize_mode(cube) == "NONE" and norm.sum_modifier(cube) is not None
    # a plain bind is Interactive, its weights sum to 1: nothing added to the mesh
    cube = _bound()
    assert skin.normalize_mode(cube) == "INTERACTIVE" and norm.sum_modifier(cube) is None
