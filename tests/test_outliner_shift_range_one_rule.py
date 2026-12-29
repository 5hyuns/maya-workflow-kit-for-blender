"""One rule for the range of a Shift click in a Maya list. In the kit Outliner, Shift + click and Ctrl + Shift + click
on a row add the rows from the clicked row to the nearest row already picked, like Maya: the rows picked before stay
picked, a second Shift click takes nothing out, two picked rows equally near give the upper one, and with no row
picked only the clicked row is picked. The rows of the range go to the end of the selection order, the nearest picked
row first and the clicked row last, so the clicked row leads. The Graph Editor's channel list follows the same index
rule (``ui/list_range.nearest_picked``; its own sequences: test_step150_outliner).

The entry is the Outliner's row press (``allset.outliner_tree_click``), run here with a press event at the row; real
clicks: tests/gui/gui_outliner_shift_range.py."""

from importlib import import_module
from types import SimpleNamespace

import bpy

import kit

tree = import_module(kit.MODULE + ".ui.outliner_tree")
maya_outliner = import_module(kit.MODULE + ".ui.maya_outliner")
list_range = import_module(kit.MODULE + ".ui.list_range")
graph_outliner = import_module(kit.MODULE + ".ui.graph_outliner")
pick_order = import_module(kit.MODULE + ".operators.pick_order")
joints = import_module(kit.MODULE + ".operators.joints")
order = import_module(kit.MODULE + ".ui.outliner_order")

# clicks ("C+" = Ctrl, "S+" = Shift, "CS+" = Ctrl + Shift on that row) -> the selection in pick order
SEQUENCES = (
    ("a S+c", "a b c"),
    ("a C+f S+c", "f a b c"),
    ("d C+a S+c", "a d c"),
    ("a S+e S+c", "a d e b c"),
    ("a C+f CS+d", "a f e d"),
    ("a C+a S+d", "d"),
    ("c S+a", "c b a"),
    ("c S+e S+a", "d e c b a"),
    ("a C+c S+e", "a c d e"),
    ("a C+e S+c", "e a b c"),
    ("e C+a S+c", "e a b c"),
    ("a C+c CS+e", "a c d e"),
    ("a CS+c", "a b c"),
    ("b S+d C+c S+f", "b d e f"),
    ("a S+c C+e S+f", "a b c e f"),
    ("S+c", "c"),
    ("a S+a", "a"),
    ("a C+c S+c", "a b c"),
)
# the selection after each click of three of them
STEPS = (
    ("a S+e S+c", ("a", "a b c d e", "a d e b c")),
    ("c S+e S+a", ("c", "c d e", "d e c b a")),
    ("b S+d C+c S+f", ("b", "b c d", "b d", "b d e f")),
)


def _clear():
    if bpy.context.active_object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for data in (bpy.data.armatures, bpy.data.meshes):
        for d in list(data):
            data.remove(d)
    tree.ENABLED = True
    tree.EXPANDED.clear()


def _mesh(name, parent=None):
    ob = bpy.data.objects.new(name, bpy.data.meshes.new(name + "Shape"))
    bpy.context.scene.collection.objects.link(ob)
    ob.parent = parent
    order.number_new(list(bpy.context.scene.objects))
    return ob


def _six():
    _clear()
    return [_mesh(n) for n in "abcdef"]


class _Outliner:
    """The Layout screen's Outliner as a Maya Outliner showing the kit tree, the context of a press on its rows."""

    def __enter__(self):
        self.window = bpy.context.window_manager.windows[0]
        self.area = next(a for a in bpy.data.screens["Layout"].areas if a.type == 'OUTLINER')
        self.region = next(r for r in self.area.regions if r.type == 'WINDOW')
        self.space = self.area.spaces.active
        self.saved = (self.space.display_mode, self.space.use_filter_collection, self.space.show_mode_column,
                      self.space.use_filter_object)
        maya_outliner.setup(self.space)
        assert tree.is_tree(self.space)
        return self

    def __exit__(self, *_exc):
        tree.show_all()
        (self.space.display_mode, self.space.use_filter_collection, self.space.show_mode_column,
         self.space.use_filter_object) = self.saved

    def rows(self):
        bpy.context.view_layer.update()
        with bpy.context.temp_override(window=self.window, area=self.area, region=self.region):
            return tree.rows_for(bpy.context, self.space)

    def press(self, label, ctrl=False, shift=False, kind=None):
        """A left press on the row ``label`` through the click operator's invoke (the modal that follows a press, the
        drag over rows, needs a window event loop and is not started here)."""
        rows = self.rows()
        k = next(i for i, r in enumerate(rows) if r.label == label and (kind is None or r.kind == kind))
        with bpy.context.temp_override(window=self.window, area=self.area, region=self.region):
            u = tree.unit(bpy.context.preferences)
            y0, y1 = tree.row_rect(self.area, self.region, k, u, len(rows))
            assert 0 <= y0 and y1 <= tree.top(self.region, u), f"row {label} is outside the region ({y0}, {y1})"
            x = (rows[k].depth + 3) * u
            event = SimpleNamespace(type='LEFTMOUSE', value='PRESS', mouse_region_x=x, mouse_region_y=(y0 + y1) // 2,
                                    ctrl=ctrl, shift=shift, alt=False)
            op = SimpleNamespace()
            tree._click.update(key=None, time=0.0)      # never the second press of a double click
            try:
                tree.ALLSET_OT_outliner_tree_click.invoke(op, bpy.context, event)
            except TypeError:           # modal_handler_add wants the registered operator
                pass
            assert hasattr(op, "anchor"), f"the press on {label} reached no row"
            return op

    def empty(self):
        """A click on empty space below the rows: nothing is picked."""
        with bpy.context.temp_override(window=self.window, area=self.area, region=self.region):
            tree.deselect_all(bpy.context)

    def play(self, clicks):
        for click in clicks.split():
            mods, _plus, name = click.rpartition("+")
            self.press(name, ctrl="C" in mods, shift="S" in mods)
            yield _picked()


def _labels(rows):
    """Labels of the object and joint rows (the camera rows above them and the set rows below are left out)."""
    return [r.label for r in rows if r.kind in ('OBJECT', 'JOINT')]


def _picked():
    return " ".join(ob.name for ob in pick_order.ordered(bpy.context))


def test_region_fits_the_rows():
    """The press events below need every row inside the Outliner region."""
    _six()
    with _Outliner() as ol:
        rows = ol.rows()
        assert _labels(rows) == list("abcdef"), [r.label for r in rows]
        u = tree.unit(bpy.context.preferences)
        assert tree.row_rect(ol.area, ol.region, len(rows) - 1, u, len(rows))[0] >= 0, (ol.region.height, len(rows))


def test_shift_click_sequences_pick_like_maya():
    """The 18 sequences: the picked objects and their order, and the clicked row leads."""
    _six()
    wrong = []
    with _Outliner() as ol:
        for clicks, want in SEQUENCES:
            ol.empty()
            got = list(ol.play(clicks))[-1]
            last = clicks.split()[-1].rpartition("+")[2]
            lead = bpy.context.view_layer.objects.active
            if got != want:
                wrong.append(f"{clicks}: {got} (want {want})")
            elif want.endswith(last) and (lead is None or lead.name != last):
                wrong.append(f"{clicks}: the lead is {lead and lead.name} (want {last})")
    assert not wrong, "\n".join(wrong)
    assert len(SEQUENCES) == 18


def test_a_second_shift_click_takes_nothing_out():
    _six()
    wrong = []
    with _Outliner() as ol:
        for clicks, want in STEPS:
            ol.empty()
            got = tuple(ol.play(clicks))
            if got != want:
                wrong.append(f"{clicks}: {got} (want {want})")
    assert not wrong, "\n".join(wrong)


def test_the_range_starts_at_a_picked_row_not_at_the_active_object():
    """Hard scene: the active object is not in the selection. The range starts at the nearest picked row."""
    obs = _six()
    with _Outliner() as ol:
        ol.empty()
        ol.press("a")
        bpy.context.view_layer.objects.active = obs[5]          # f: active, not selected
        ol.press("c", shift=True)
        assert _picked() == "a b c", _picked()
        # nothing picked, an active object left behind: only the clicked row
        ol.empty()
        bpy.context.view_layer.objects.active = obs[5]
        ol.press("c", shift=True)
        assert _picked() == "c", _picked()
        ol.empty()
        bpy.context.view_layer.objects.active = obs[5]
        ol.press("c", ctrl=True, shift=True)
        assert _picked() == "c", _picked()


def test_range_function_is_the_one_both_lists_call():
    """``nearest_picked``: the row a Shift click ranges from, by row index."""
    near = list_range.nearest_picked
    assert near([], 3) is None
    assert near([3], 3) is None                    # the clicked row itself does not count
    assert near([1], 3) == 1
    assert near([1, 5], 3) == 1                    # equally near: the upper row
    assert near([1, 4], 3) == 4
    assert near([0, 5], 2) == 0
    assert near(iter([6, 8]), 7) == 6
    # both lists read it: the Outliner's start row and the channel list's range
    for fn in (tree.range_start, graph_outliner.row_range):
        assert "nearest_picked" in fn.__code__.co_names, fn.__name__


# --- rows of other kinds inside a range: the kit's own handling per kind ---------------------------------------

def test_range_over_a_hidden_object_keeps_it_picked():
    """The kit's own handling: a hidden object's row inside the range. The kit picks it the way a click on it does (it
    stays picked while hidden) and a later Shift click can range from its row."""
    obs = _six()
    with _Outliner() as ol:
        ol.empty()
        obs[2].hide_viewport = True                 # c
        bpy.context.view_layer.update()
        ol.press("a")
        ol.press("e", shift=True)
        assert _picked() == "a b d e", _picked()
        assert [o.name for o in tree.picked_unselectable(bpy.context)] == ["c"]
        ol.empty()
        ol.press("c")                               # the hidden row alone
        assert _picked() == "" and [o.name for o in tree.picked_unselectable(bpy.context)] == ["c"]
        ol.press("e", shift=True)                   # ranges from the hidden picked row
        assert _picked() == "d e", _picked()
        assert [o.name for o in tree.picked_unselectable(bpy.context)] == ["c"]


def test_range_over_a_child_row():
    """The kit's own handling: an expanded child row inside the range is picked with the rows around it."""
    _clear()
    a = _mesh("a")
    _mesh("x", parent=a)
    _mesh("b")
    _mesh("c")
    with _Outliner() as ol:
        tree.set_expanded([r.key for r in ol.rows() if r.label == "a"], True)
        assert _labels(ol.rows()) == ["a", "x", "b", "c"], [r.label for r in ol.rows()]
        ol.empty()
        ol.press("a")
        ol.press("c", shift=True)
        assert _picked() == "a x b c", _picked()
        ol.press("c")
        ol.press("a", ctrl=True)
        ol.press("x", shift=True)                   # a is the nearer picked row
        assert _picked() == "c a x", _picked()


def test_range_inside_a_skeleton_picks_joints():
    """The kit's own handling: joint rows. A range inside one skeleton adds its joints, from the nearest picked
    joint."""
    from mathutils import Vector
    _clear()
    sk = joints.new_skeleton(bpy.context)
    names = []
    for i in range(5):
        names.append(joints.add_joint(sk, Vector((0, 0, i)), names[-1] if names else None, length=0.5))
    bpy.ops.object.mode_set(mode='OBJECT')
    order.number_new(list(bpy.context.scene.objects))
    j1, j2, j3, j4, j5 = names

    def picked():
        if sk.mode == 'EDIT':
            return {eb.name for eb in sk.data.edit_bones if eb.select_head and not (
                eb.parent and eb.parent.select and eb.parent.select_head)}
        return {pb.name for pb in sk.pose.bones if pb.select}
    with _Outliner() as ol:
        while any(r.kids and not r.open for r in ol.rows()):
            tree.set_expanded([r.key for r in ol.rows() if r.kids], True)
        assert _labels(ol.rows()) == names, [r.label for r in ol.rows()]
        ol.press(j1)
        ol.press(j5, ctrl=True)
        assert picked() == {j1, j5}, picked()
        ol.press(j3, shift=True)                    # j1 and j5 equally near: the upper one
        assert picked() == {j1, j2, j3, j5}, picked()
        ol.press(j4, shift=True)                    # j3 and j5 equally near: j3; nothing drops out
        assert picked() == {j1, j2, j3, j4, j5}, picked()
        ol.press(j2)
        ol.press(j2, ctrl=True)
        assert picked() == set(), picked()
        ol.press(j4, shift=True)                    # nothing picked: only the clicked joint
        assert picked() == {j4}, picked()
        ol.empty()
