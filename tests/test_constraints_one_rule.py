"""Constrain > Parent / Point and the script commands parentConstraint / pointConstraint make the same Maya node.

Scene (Maya Y-up): pCube1 at (1, 2, 3), A at (4, 0, 0), B at (0, 0, 4) turned 90 about Y; A, B, pCube1 selected in
that order. Like Maya:
- the menu's Parent keeps the offset (its start options), the command without flags doesn't; the menu's Point and the
  command have no offset;
- both entries make one node ``pCube1_parentConstraint1`` / ``pCube1_pointConstraint1`` with weights AW0 = 1,
  BW1 = 1, and leave the selection as it was;
- the result is the weighted average with the weights divided by their sum (AW0 0.25, BW1 1: 0.2 / 0.8);
- the script queries (target list, weight alias list, weights, getAttr / setAttr of a weight) read either node;
- deleting the node leaves the object at its last constrained values;
- the node keeps its name when the object is renamed.
"""

import math
from importlib import import_module

import bpy
from mathutils import Matrix, Vector

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cn = import_module(kit.MODULE + ".operators.constraint_nodes")
multi = import_module(kit.MODULE + ".operators.constrain_multi")
cb_inputs = import_module(kit.MODULE + ".ui.cb_inputs")
units = import_module(kit.MODULE + ".operators.units")

TOL = 1e-4


def _u():
    return units.maya_unit()


def _b(p):
    """Maya Y-up point -> Blender."""
    x, y, z = p
    return Vector((x, -z, y)) * _u()


def _m(v):
    """Blender point -> Maya Y-up."""
    v = Vector(v) / _u()
    return (v.x, v.z, -v.y)


def _clear():
    if bpy.context.active_object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    coll = bpy.data.collections.get(multi.HELPERS)
    if coll is not None:
        for ob in list(coll.objects):
            bpy.data.objects.remove(ob)


def _empty(name, maya_pos, maya_ry=0.0):
    ob = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = _b(maya_pos)
    ob.rotation_euler = (0.0, 0.0, math.radians(maya_ry))      # Maya Y = Blender Z
    return ob


def _scene():
    _clear()
    a = _empty("A", (4, 0, 0))
    b = _empty("B", (0, 0, 4), 90.0)
    cube = _empty("pCube1", (1, 2, 3))
    for o in bpy.context.scene.objects:
        o.select_set(False)
    for o in (a, b, cube):
        o.select_set(True)
    bpy.context.view_layer.objects.active = cube
    bpy.context.view_layer.update()
    return a, b, cube


def _close(got, want, what):
    assert all(abs(g - w) < TOL for g, w in zip(got, want)), f"{what}: {tuple(round(g, 5) for g in got)} != {want}"


def _maya_ry(ob):
    """Maya rotateY (degrees) of an object turned only about Maya Y."""
    return math.degrees(ob.matrix_world.to_euler('XYZ').z)


def _make(route, mtype):
    """Run one entry; returns the constrained object."""
    a, b, cube = _scene()
    if route == "menu":
        ctype = {"parentConstraint": 'CHILD_OF', "pointConstraint": 'COPY_LOCATION'}[mtype]
        assert bpy.ops.allset.constrain('EXEC_DEFAULT', type=ctype) == {'FINISHED'}
    else:
        res = getattr(cmds, mtype)("A", "B", "pCube1")
        assert res == [f"pCube1_{mtype}1"], res
    bpy.context.view_layer.update()
    # Maya: the selection stays A, B, pCube1
    assert {o.name for o in bpy.context.selected_objects} == {"A", "B", "pCube1"}
    assert bpy.context.view_layer.objects.active == cube
    return cube


def _same_node(cube, mtype):
    node_name = f"pCube1_{mtype}1"
    ns = cn.nodes(cube)
    assert [n.name for n in ns] == [node_name], ns
    # the Channel Box shows one INPUTS node with that name
    heads = [c for c in cb_inputs.constraints(cube) if multi.is_head(c, cube)]
    assert [cb_inputs.constraint_node_name(cube, c) for c in heads] == [node_name]
    # script queries read the node whichever entry made it
    assert getattr(cmds, mtype)("pCube1", q=True) == node_name
    assert getattr(cmds, mtype)(node_name, q=True, tl=True) == ["A", "B"]
    assert getattr(cmds, mtype)(node_name, q=True, wal=True) == ["AW0", "BW1"]
    assert getattr(cmds, mtype)(node_name, q=True, weight=True) == [1.0, 1.0]
    assert cmds.getAttr(node_name + ".AW0") == 1.0 and cmds.getAttr(node_name + ".BW1") == 1.0
    assert cmds.objExists(node_name + ".BW1") and cmds.nodeType(node_name) == mtype
    assert cmds.ls(type=mtype) == [node_name]
    return node_name


def test_parent_two_targets_menu_and_command():
    results = {}
    for route in ("menu", "cmds"):
        cube = _make(route, "parentConstraint")
        node = _same_node(cube, "parentConstraint")
        start = _m(cube.matrix_world.translation)
        if route == "menu":
            _close(start, (1, 2, 3), "menu Parent keeps the offset")           # parentConstraint -mo
        else:
            _close(start, (2, 0, 2), "command without -mo: on the targets' average")
            assert abs(_maya_ry(cube) - 45.0) < 1e-3, _maya_ry(cube)
        # AW0 0.25 (setAttr here; the Channel Box row writes the same weight)
        cmds.setAttr(node + ".AW0", 0.25)
        bpy.context.view_layer.update()
        assert cmds.parentConstraint(node, q=True, weight=True) == [0.25, 1.0]
        assert cmds.parentConstraint("A", "pCube1", q=True, weight=True) == 0.25
        if route == "cmds":
            _close(_m(cube.matrix_world.translation), (0.8, 0, 3.2), "weights 0.2 / 0.8")
            assert abs(_maya_ry(cube) - 72.9104) < 1e-2, _maya_ry(cube)
        else:
            _close(_m(cube.matrix_world.translation), (1, 2, 3), "offset kept after the weight change")
        before = _m(cube.matrix_world.translation)
        bpy.data.objects["A"].location += _b((4, 0, 0))
        bpy.context.view_layer.update()
        moved = _m(cube.matrix_world.translation)
        assert abs(moved[0] - before[0] - 0.8) < TOL, (route, before, moved)       # 0.2 of A's move
        results[route] = cube.matrix_world.copy()
        # renaming the object keeps the node name (fixed when it was made)
        cube.name = "hero"
        assert [n.name for n in cn.nodes(cube)] == [node]
        assert cmds.parentConstraint(node, q=True, tl=True) == ["A", "B"]
        # deleting the node leaves the object where the constraint had it
        last = cube.matrix_world.copy()
        cmds.delete(node)
        bpy.context.view_layer.update()
        assert not cn.nodes(cube) and not cube.constraints
        assert cmds.parentConstraint("hero", q=True) is None
        _close(cube.matrix_world.translation, last.translation, "kept after delete")
        _close(cube.matrix_world.to_euler(), last.to_euler(), "rotation kept after delete")


def test_point_two_targets_menu_and_command():
    worlds = {}
    for route in ("menu", "cmds"):
        cube = _make(route, "pointConstraint")
        node = _same_node(cube, "pointConstraint")
        _close(_m(cube.matrix_world.translation), (2, 0, 2), f"{route}: no offset, the average")
        # the weight through the command's edit flag
        cmds.pointConstraint("A", "pCube1", e=True, w=0.25)
        bpy.context.view_layer.update()
        assert cmds.getAttr(node + ".AW0") == 0.25
        _close(_m(cube.matrix_world.translation), (0.8, 0, 3.2), f"{route}: weights 0.2 / 0.8")
        worlds[route] = cube.matrix_world.copy()
        # removing a target keeps the node and the other target's weight name
        assert cmds.pointConstraint("B", "pCube1", rm=True) == [node]
        assert cmds.pointConstraint(node, q=True, tl=True) == ["A"]
        assert cmds.pointConstraint(node, q=True, wal=True) == ["AW0"]
        bpy.context.view_layer.update()
        _close(_m(cube.matrix_world.translation), (4, 0, 0), f"{route}: A alone")
    assert all(abs(worlds["menu"][i][j] - worlds["cmds"][i][j]) < TOL for i in range(4) for j in range(4))


def test_point_one_target_menu_and_command():
    for route in ("menu", "cmds"):
        a, b, cube = _scene()
        b.select_set(False)
        if route == "menu":
            assert bpy.ops.allset.constrain('EXEC_DEFAULT', type='COPY_LOCATION') == {'FINISHED'}
        else:
            assert cmds.pointConstraint("A", "pCube1") == ["pCube1_pointConstraint1"]
        bpy.context.view_layer.update()
        node = "pCube1_pointConstraint1"
        assert [n.name for n in cn.nodes(cube)] == [node]
        assert cmds.pointConstraint(node, q=True, tl=True) == ["A"]
        assert cmds.pointConstraint(node, q=True, wal=True) == ["AW0"]
        _close(_m(cube.matrix_world.translation), (4, 0, 0), f"{route}: on A")
        # a second target through the command joins the same node
        assert cmds.pointConstraint("B", "pCube1") == [node]
        assert cmds.pointConstraint(node, q=True, tl=True) == ["A", "B"]
        assert cmds.pointConstraint(node, q=True, wal=True) == ["AW0", "BW1"]
        bpy.context.view_layer.update()
        _close(_m(cube.matrix_world.translation), (2, 0, 2), f"{route}: the average")
        assert len(cn.nodes(cube)) == 1


def test_channel_box_weight_is_the_node_weight():
    for route in ("menu", "cmds"):
        cube = _make(route, "pointConstraint")
        node = cn.nodes(cube)[0]
        # the Channel Box / AE weight row of a multi-target node is the weight property the commands read
        prop = multi.weights(cube, node.group)[0][0]
        cube[prop] = 0.25
        cube.update_tag()
        bpy.context.view_layer.update()
        assert cmds.pointConstraint(node.name, q=True, weight=True) == [0.25, 1.0]
        _close(_m(cube.matrix_world.translation), (0.8, 0, 3.2), f"{route}: weights 0.2 / 0.8")


def test_copy_gets_its_own_node_name():
    """Duplicate Special with the input graph (menu and script command ``-un``): the copy's node is named after the
    copy, like Maya. A plain Duplicate leaves the copy without constraints and without their names."""
    for route in ("menu", "cmds", "plain"):
        cube = _make("cmds", "parentConstraint")
        for o in bpy.context.scene.objects:
            o.select_set(o == cube)
        bpy.context.view_layer.objects.active = cube
        if route == "menu":
            assert bpy.ops.allset.duplicate_special(input_graph=True) == {'FINISHED'}
            copy = bpy.context.active_object
        elif route == "cmds":
            copy = bpy.data.objects[cmds.duplicate("pCube1", un=True)[0]]
        else:
            copy = bpy.data.objects[cmds.duplicate("pCube1")[0]]
        assert copy is not cube and copy.name == "pCube2", copy.name
        assert [n.name for n in cn.nodes(cube)] == ["pCube1_parentConstraint1"]
        if route == "plain":
            assert not cn.nodes(copy) and cn.NAMES not in copy.keys()
            continue
        assert [n.name for n in cn.nodes(copy)] == ["pCube2_parentConstraint1"], [n.name for n in cn.nodes(copy)]
        assert sorted(cmds.ls(type="parentConstraint")) == ["pCube1_parentConstraint1", "pCube2_parentConstraint1"]
        assert cmds.parentConstraint("pCube2_parentConstraint1", q=True, wal=True) == ["AW0", "BW1"]


def test_older_script_node_list_becomes_one_node():
    """A scene saved with the older script-command node list (one Blender constraint per target) shows one node
    with its old name once loaded."""
    a, b, cube = _scene()
    first = cube.constraints.new('COPY_LOCATION')
    first.name, first.target = "pCube1_pointConstraint1", a
    second = cube.constraints.new('COPY_LOCATION')
    second.name, second.target, second.influence = "pCube1_pointConstraint1 1", b, 0.8
    cube[cn.LEGACY] = {"pCube1_pointConstraint1": {
        "type": "pointConstraint", "next": 2, "mo": False,
        "targets": {"pCube1_pointConstraint1": {"i": 0, "w": 0.25}, "pCube1_pointConstraint1 1": {"i": 1, "w": 1.0}}}}
    assert cn.convert_legacy() == 1
    bpy.context.view_layer.update()
    assert cn.LEGACY not in cube.keys()
    assert [n.name for n in cn.nodes(cube)] == ["pCube1_pointConstraint1"]
    assert cmds.pointConstraint("pCube1_pointConstraint1", q=True, tl=True) == ["A", "B"]
    assert cmds.pointConstraint("pCube1_pointConstraint1", q=True, weight=True) == [0.25, 1.0]
    _close(_m(cube.matrix_world.translation), (0.8, 0, 3.2), "weights 0.2 / 0.8")


def test_menu_one_target_like_the_command():
    """Constrain > Parent with one target: the offset kept, scale left alone (Maya's parentConstraint drives
    translate and rotate only); Point Options with Maintain offset keeps the object where it is."""
    a, b, cube = _scene()
    b.select_set(False)
    a.scale = (2.0, 2.0, 2.0)
    bpy.context.view_layer.update()
    assert bpy.ops.allset.constrain('EXEC_DEFAULT', type='CHILD_OF') == {'FINISHED'}
    bpy.context.view_layer.update()
    assert [n.name for n in cn.nodes(cube)] == ["pCube1_parentConstraint1"]
    _close(_m(cube.matrix_world.translation), (1, 2, 3), "Parent keeps the offset")
    _close(cube.matrix_world.to_scale(), (1, 1, 1), "Parent leaves scale alone")
    a.location += _b((1, 0, 0))
    bpy.context.view_layer.update()
    _close(_m(cube.matrix_world.translation), (2, 2, 3), "follows A's move (A's scale 2 doesn't stretch it)")
    # Point with Maintain offset (the option window's values): stays at 1 2 3, then follows A
    a, b, cube = _scene()
    b.select_set(False)
    assert bpy.ops.allset.constrain('EXEC_DEFAULT', type='COPY_LOCATION', maintain_offset='ON',
                                    skip="ty") == {'FINISHED'}
    bpy.context.view_layer.update()
    _close(_m(cube.matrix_world.translation), (1, 2, 3), "Point with offset stays")
    a.location += _b((1, 0, 0))
    bpy.context.view_layer.update()
    _close(_m(cube.matrix_world.translation), (2, 2, 3), "Point with offset follows")
    assert cmds.nodeType("pCube1_pointConstraint1") == "pointConstraint"


def test_remove_target_and_delete_by_type():
    """Constrain > Remove Target on a menu-made two-target node keeps the node and the other weight;
    Edit > Delete by Type > Constraints leaves the object at its last constrained values."""
    cube = _make("menu", "pointConstraint")
    node = "pCube1_pointConstraint1"
    for o in bpy.context.scene.objects:
        o.select_set(o.name in ("B", "pCube1"))
    bpy.context.view_layer.objects.active = cube
    assert bpy.ops.allset.remove_constraint_target() == {'FINISHED'}
    bpy.context.view_layer.update()
    assert [n.name for n in cn.nodes(cube)] == [node]
    assert cmds.pointConstraint(node, q=True, tl=True) == ["A"]
    assert cmds.pointConstraint(node, q=True, wal=True) == ["AW0"]
    _close(_m(cube.matrix_world.translation), (4, 0, 0), "A alone")
    for o in bpy.context.scene.objects:
        o.select_set(o == cube)
    assert bpy.ops.allset.delete_by_type(type='CONSTRAINTS') == {'FINISHED'}
    bpy.context.view_layer.update()
    assert not cube.constraints and not cn.nodes(cube)
    _close(_m(cube.matrix_world.translation), (4, 0, 0), "kept after Delete by Type")
