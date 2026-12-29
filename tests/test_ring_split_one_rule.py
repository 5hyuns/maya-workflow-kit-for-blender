"""Edge Ring Utilities > To Edge Ring and Split: what is split, what stays selected, one Undo.

Every line (a scene and the edges picked in it) is in one of two tables: ``BY_THE_RULE`` (one ring is split) or
``KIT_RULE`` (the kit's own rule: open grids, and more than one ring). The command has one entry, the Ctrl + right
button marking menu; the lines run through that menu's own action, on picked components and, with the menu opened on an object in object
mode, through the menu's own finish.

Of several picked edges the kit takes the ring of the lowest numbered one, whatever order they were picked in.

Hard scenes left out, each with its reason:
- a hidden object in the selection: component mode holds no hidden object, and the menu on a hidden object in object
  mode is refused before any command runs;
- the active object not in the selection: component mode always holds the active object;
- a moved pivot, a parent, a constraint, quaternion rotation, a locked channel, an animation layer: the command reads
  and writes only the mesh's points and faces in the object's own space, no channel of the object;
- a scene in another length unit: the cut is half way along each edge, no length is read;
- joints: they have no edges."""

import contextlib
import io
import math
import types
from importlib import import_module

import bmesh
import bpy

import kit

menus = import_module(kit.MODULE + ".marking.menus")
modal = import_module(kit.MODULE + ".marking.modal")

CUBE = ([(-.5, -.5, .5), (.5, -.5, .5), (-.5, .5, .5), (.5, .5, .5), (-.5, .5, -.5), (.5, .5, -.5), (-.5, -.5, -.5),
         (.5, -.5, -.5)],
        [(0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3), (2, 4), (3, 5), (4, 6), (5, 7), (6, 0), (7, 1)],
        [(0, 1, 3, 2), (2, 3, 5, 4), (4, 5, 7, 6), (6, 7, 1, 0), (1, 7, 5, 3), (6, 0, 2, 4)])
GRID = ([(x, y, 0) for y in range(5) for x in range(5)], [],
        [(y * 5 + x, y * 5 + x + 1, y * 5 + x + 6, y * 5 + x + 5) for y in range(4) for x in range(4)])


def _cylinder(rows, n=20):
    """Points row by row from the bottom, then the bottom and the top middle point; caps of triangles."""
    points = [(math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n), 2 * r / rows - 1)
              for r in range(rows + 1) for i in range(n)]
    faces = [(r * n + i, r * n + (i + 1) % n, (r + 1) * n + (i + 1) % n, (r + 1) * n + i)
             for r in range(rows) for i in range(n)]
    bottom, top = len(points), len(points) + 1
    for i in range(n):
        faces += [((i + 1) % n, i, bottom), (rows * n + i, rows * n + (i + 1) % n, top)]
    return points + [(0, 0, -1), (0, 0, 1)], [], faces


TALL = _cylinder(3)
# scene: (mesh, component, picked (the points of each edge), counts after, selected edges after)
BY_THE_RULE = {
    "cube, one edge": (CUBE, 'EDGE', [(0, 2)], (12, 20, 10), 4),
    "cube, two edges of one ring": (CUBE, 'EDGE', [(0, 2), (1, 3)], (12, 20, 10), 4),
    "cube, four edges of one ring": (CUBE, 'EDGE', [(0, 2), (1, 3), (4, 6), (5, 7)], (12, 20, 10), 4),
    "cube, edges of two rings": (CUBE, 'EDGE', [(0, 1), (0, 2)], (12, 20, 10), 4),
    "cube, edges of three rings": (CUBE, 'EDGE', [(0, 1), (0, 2), (2, 4)], (12, 20, 10), 4),
    "cylinder, one side edge": (_cylinder(1), 'EDGE', [(0, 20)], (62, 140, 80), 20),
    "tall cylinder, one middle side edge": (TALL, 'EDGE', [(20, 40)], (102, 220, 120), 20),
    "tall cylinder, two edges of one ring": (TALL, 'EDGE', [(20, 40), (25, 45)], (102, 220, 120), 20),
    "tall cylinder, a middle and an upper side edge": (TALL, 'EDGE', [(20, 40), (40, 60)], (102, 220, 120), 20),
    "tall cylinder, one edge of a circle": (TALL, 'EDGE', [(20, 21)], (86, 187, 103), 3),
}
KIT_RULE = {
    # the ring rule of the lines above on an open grid
    "grid, one border edge": (GRID, 'EDGE', [(0, 5)], (30, 49, 20), 4),
    "grid, edges of two rows": (GRID, 'EDGE', [(0, 5), (10, 15)], (30, 49, 20), 4),
    # every edge picked: every ring is split
    "cube, every edge": (CUBE, 'EDGE', CUBE[1], (26, 48, 24), 24),
    # no quad next to the edge: it is halved and the halves stay selected
    "cylinder cap, one spoke": (TALL, 'EDGE', [(0, 80)], (83, 181, 100), 2),
    # vertices picked: the rings of all their edges are split and all stay selected
    "cube, two vertices": (CUBE, 'VERT', [(0, 2)], (26, 48, 24), 48),
}


def _object(mesh, name="ring"):
    me = bpy.data.meshes.new(name)
    me.from_pydata(*mesh)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    return ob


def _clear():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)


def _pick(ob, kind, picks):
    bm = bmesh.from_edit_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    for seq in (bm.faces, bm.edges, bm.verts):
        for c in seq:
            c.select = False
    for pair in picks:
        points = [bm.verts[i] for i in pair]
        for c in ([bm.edges.get(points)] if kind == 'EDGE' else points):
            c.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data)


def _scene(mesh, kind, picks):
    _clear()
    ob = _object(mesh)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type=kind)
    _pick(ob, kind, picks)
    return ob


def _found(ob):
    """(counts, number of selected edges, their points)."""
    bm = bmesh.from_edit_mesh(ob.data)
    edges = [e for e in bm.edges if e.select]
    return (len(bm.verts), len(bm.edges), len(bm.faces)), len(edges), \
        sorted({tuple(round(c, 4) + 0.0 for c in v.co) for e in edges for v in e.verts})


def _action():
    """The action of the marking menu item."""
    found = []

    def walk(entry):
        label, action = entry[0], entry[1]
        if label == "To Edge Ring and Split":
            found.append(action)
        for sub in (getattr(action, "radial", None) or {}).values():
            walk(sub)
    for menu in vars(menus).values():
        if isinstance(menu, menus.MarkingMenu):
            for entry in (menu.radial or {}).values():
                walk(entry)
    assert found, "no marking menu has To Edge Ring and Split"
    return found[0]


def _split():
    res = modal.run_action(bpy.context, _action(), label="To Edge Ring and Split")
    assert res in ({'FINISHED'}, None), res


def _check(lines):
    wrong = []
    for name, (mesh, kind, picks, counts, selected) in lines.items():
        ob = _scene(mesh, kind, picks)
        _split()
        got = _found(ob)
        if got[:2] != (counts, selected):
            wrong.append((name, got[:2], (counts, selected)))
    _clear()
    assert not wrong, wrong


def test_by_the_rule():
    _check(BY_THE_RULE)


def test_kit_rule():
    _check(KIT_RULE)


def test_which_ring_is_split():
    """The new loop is the one through the middle of this ring. On the cube the edges 0-1, 2-3, 4-5, 6-7 run along X
    and have the lowest numbers, the edge 0-2 runs along Y and the edge 4-6 too, 2-4 along Z. With edges of several
    rings picked the kit splits the ring of the lowest numbered edge, so the one along X when the edge 0-1 is picked."""
    along_x = [(0.0, -0.5, -0.5), (0.0, -0.5, 0.5), (0.0, 0.5, -0.5), (0.0, 0.5, 0.5)]
    along_y = [(-0.5, 0.0, -0.5), (-0.5, 0.0, 0.5), (0.5, 0.0, -0.5), (0.5, 0.0, 0.5)]
    for picks, want in (([(0, 1)], along_x), ([(0, 2)], along_y), ([(0, 2), (1, 3)], along_y),
                        ([(0, 1), (0, 2)], along_x), ([(0, 2), (0, 1)], along_x),
                        ([(0, 1), (0, 2), (2, 4)], along_x), ([(2, 4), (0, 2), (0, 1)], along_x)):
        ob = _scene(CUBE, 'EDGE', picks)
        _split()
        assert _found(ob)[2] == want, (picks, _found(ob))
    for order in ([(20, 40), (40, 60)], [(40, 60), (20, 40)]):       # the middle row of the cylinder, not the upper
        ob = _scene(TALL, 'EDGE', order)
        _split()
        assert {p[2] for p in _found(ob)[2]} == {0.0}, _found(ob)
    _clear()


def test_one_undo_brings_back_mesh_and_selection():
    for picks in ([(0, 2)], [(0, 1), (0, 2)]):
        ob = _scene(CUBE, 'EDGE', picks)
        name = ob.name
        bpy.ops.ed.undo_push(message="Pick")
        before = _found(ob)
        assert before[0] == (8, 12, 6) and before[1] == len(picks), before
        _split()
        assert _found(ob)[:2] == ((12, 20, 10), 4), _found(ob)
        bpy.ops.ed.undo()
        assert _found(bpy.data.objects[name]) == before, _found(bpy.data.objects[name])
    _clear()


def test_two_meshes_in_component_mode():
    """One ring in each mesh, the new loops selected (the kit's own rule)."""
    _clear()
    obs = [_object(CUBE, "ring_a"), _object(CUBE, "ring_b")]
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='EDGE')
    for ob in obs:
        _pick(ob, 'EDGE', [(0, 2)])
    _split()
    assert [_found(ob)[:2] for ob in obs] == [((12, 20, 10), 4)] * 2, [_found(ob)[:2] for ob in obs]
    _clear()


def test_warns_when_only_one_of_the_picked_edges_counts():
    """With several edges picked in a mesh the Help Line and the Script Editor say that one ring was split, like
    Maya; with one edge they say nothing."""
    help_line = import_module(kit.MODULE + ".ui.help_line")
    items = import_module(kit.MODULE + ".marking.rmb_items")
    for picks, warns in (([(0, 2)], False), ([(0, 2), (1, 3)], True), ([(0, 1), (0, 2)], True), (CUBE[1], False)):
        _scene(CUBE, 'EDGE', picks)
        help_line.show("")
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            _split()
        assert (help_line.current() == items.ONE_RING) is warns, (picks, help_line.current())
        assert (f"# Warning: {items.ONE_RING} #" in printed.getvalue()) is warns, (picks, printed.getvalue())
    _clear()


class _Menu:
    """The marking menu opened on the object, at its end: ``_finish`` with the picked item, no window needed."""
    _from_object = True

    def _cleanup(self, _context):
        pass

    def report(self, kind, text):
        raise AssertionError((kind, text))


# The menu opened on a cube in object mode picks everything first: every ring is split, whatever component mode was
# used last. How many edges stay picked follows the rule of that mode: only those between new points in edge mode, all
# of them in vertex and face mode. The kit's own rule.
OBJECT_MODE_KIT_RULE = {"last vertex mode": ((True, False, False), 48),
                        "last edge mode": ((False, True, False), 24),
                        "last face mode": ((False, False, True), 48)}


def test_menu_on_the_object():
    for name, (mode, picked) in OBJECT_MODE_KIT_RULE.items():
        _clear()
        ob = _object(CUBE)
        bpy.context.scene.tool_settings.mesh_select_mode = mode
        item = types.SimpleNamespace(action=_action(), label="To Edge Ring and Split")
        modal.ALLSET_OT_mm_engine._finish(_Menu(), bpy.context, ("RUN", item, False))
        assert bpy.context.mode == 'EDIT_MESH', name
        assert _found(ob)[:2] == ((26, 48, 24), picked), (name, _found(ob)[:2])
    _clear()
