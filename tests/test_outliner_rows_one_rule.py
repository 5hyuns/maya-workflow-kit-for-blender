"""One rule for picking rows in the kit Outliner with the mouse: a click, Ctrl, Shift, Ctrl + Shift, and a drag over
rows with each of them, on rows of every kind (objects, hidden objects, a group and its children, joints, sets).
Like Maya:

- a Shift click ranges from the nearest picked row over every row shown between, whatever its kind: a hidden
  object, a joint, a set (the set itself is picked, not its members); children of a collapsed row are not shown and
  are not picked;
- a set row whose members are all picked is not a picked row: the range starts at the member's own row;
- an object picked while no row is shown for it (a child of a collapsed row) is no longer picked after a Shift click;
- a member row under an expanded set is a row like any other: it picks its object, a range starts or ends at it,
  and of an object's two rows only those clicked or ranged over light up (picked by a script command or a Ctrl
  click, both do), and so with a joint's two rows; the sets picked before stay picked through an added range;
- a plain drag over rows picks the rows dragged over in place of the selection; a Shift drag adds them to the rows
  the Shift press picked; a Ctrl drag and a Ctrl + Shift drag pick what their press picks and nothing more;
- after a drag the picked rows are in list order (the lowest one leads); after a Shift click they run from the
  start row to the clicked one.

The entry is the Outliner's row press and drag (``allset.outliner_tree_click``), run here with a press event at the
row and mouse moves over the rows; real clicks and drags: tests/gui/gui_outliner_rows.py. Each row of the tables
below gives the clicks, the rows drawn picked (in list order) and the selection order. The tables of
``BY_THE_RULE`` follow the rule above; their rows that are known limits are named in ``OPEN``. Lines that follow the
kit's own rule are named in ``KIT_RULE``, each with its reason, and that list may only get shorter."""

from importlib import import_module
from types import SimpleNamespace

import bpy

import kit
from test_outliner_shift_range_one_rule import _Outliner, _clear, _mesh

tree = import_module(kit.MODULE + ".ui.outliner_tree")
pick_order = import_module(kit.MODULE + ".operators.pick_order")
joints = import_module(kit.MODULE + ".operators.joints")
sets = import_module(kit.MODULE + ".operators.sets")
select = import_module(kit.MODULE + ".ui.outliner_tree_select")
order = import_module(kit.MODULE + ".ui.outliner_order")

# Clicks: "a" = click row a, "C+a" Ctrl, "S+a" Shift, "CS+a" Ctrl + Shift, "b>d" = press on b and drag to d (with
# the same prefixes; "b>d>c" = on to d, then back to c), "=c" / "=c,d" = picked by a script command, not by a row.
# "~" = everything unpicked in a view (not through the Outliner).
# Each row: (clicks, rows drawn picked in list order, selection order). The selection order names objects (a
# skeleton by its root joint), then " / " and the picked sets when there are any.

# six cubes a - f
DRAG = (
    ("b>d", "b c d", "b c d"),
    ("d>b", "b c d", "b c d"),
    ("S+b>d", "b c d", "b c d"),
    ("C+b>d", "b", "b"),
    ("f b>d", "b c d", "b c d"),
    ("f S+b>d", "b c d e f", "b c d e f"),
    ("f S+d>b", "b c d e f", "b c d e f"),
    ("a S+c>e", "a b c d e", "a b c d e"),
    ("c S+b>d", "b c d", "b c d"),
    ("f C+b>d", "b f", "f b"),
    ("c C+b>d", "b c", "c b"),
    ("a CS+c>e", "a b c", "a b c"),
    ("e S+a>c", "a b c d e", "a b c d e"),
    ("e S+a>c S+f", "a b c d e f", "a b c d e f"),
    ("f S+c", "c d e f", "f e d c"),
    # a Ctrl drag flips its pressed row and nothing more, wherever it ends
    ("c C+d C+b>e", "b c d", "c d b"),
    ("c C+c>e", "", ""),
    ("b>d C+c>e", "b d", "b d"),
    ("b>d C+d>f", "b c", "b c"),
    ("b>d C+e>f", "b c d e", "b c d e"),
    ("b>d C+c", "b d", "b d"),
    ("b C+d C+d>f", "b", "b"),
    ("c C+d C+d>b", "c", "c"),
    ("c C+d C+c", "d", "d"),
    # a Ctrl + Shift drag adds the rows from the nearest picked row to its pressed row, wherever it ends
    ("a CS+e>c", "a b c d e", "a b c d e"),
    ("c CS+b>d", "b c", "c b"),
    ("c CS+c>e", "c", "c"),
    ("f CS+d>b", "d e f", "f e d"),
    ("CS+b>d", "b", "b"),
    ("b C+d CS+c>f", "b c d", "d b c"),
    ("b C+e CS+c>d", "b c e", "e b c"),
    ("b>d CS+a>e", "a b c d", "c d b a"),
    ("b>d CS+c>f", "b c d", "d b c"),
    # a Shift drag adds up to where it ends
    ("b>d S+c>f", "b c d e f", "b c d e f"),
    ("b C+e S+c>d", "b c d e", "e b c d"),
    ("a CS+c CS+f", "a b c d e f", "a b c d e f"),
    # a plain drag that comes back picks fewer rows again; a Shift drag takes none out, and the rows it has left
    # come before the rows from the start of the range to where it ends
    ("b>d>c", "b c", "b c"),
    ("d>b>c", "c d", "c d"),
    ("b>d>b>a", "a b", "a b"),
    ("f S+b>d>c", "b c d e f", "b c d e f"),
    ("a S+c>e>d", "a b c d e", "e a b c d"),
    ("a S+c>e>c>b", "a b c d e", "e d c a b"),
    ("S+b>e>c", "b c d e", "e d b c"),
    ("a S+c S+d>f>e", "a b c d e f", "a b f c d e"),
    ("a S+e>c>d", "a b c d e", "e a b c d"),
    ("a C+c>e>d", "a c", "a c"),
    ("a CS+c>e>d", "a b c", "a b c"),
    # a picked row away from the range keeps its place in the order
    ("a C+f S+c>d", "a b c d f", "f a b c d"),
    ("a C+f S+d", "a d e f", "a f e d"),
    ("a C+f S+c", "a b c f", "f a b c"),
    ("a C+e S+b>c", "a b c e", "e a b c"),
    ("f C+a S+c>d", "a b c d f", "f a b c d"),
    ("a C+f S+d>c", "a c d e f", "a c d e f"),
    ("a C+f CS+c>d", "a b c f", "f a b c"),
    ("a C+f c>d", "c d", "c d"),
)
# a - f, c hidden
HIDDEN = (
    ("a S+e", "a b c d e", "a b d e"),
    ("e S+a", "a b c d e", "e d b a"),
    ("a CS+e", "a b c d e", "a b d e"),
    ("a S+c", "a b c", "a b"),
    ("c S+e", "c d e", "d e"),
)
# a b joint1 (> joint2 > joint3) c d e f, the skeleton collapsed
JOINT_CLOSED = (
    ("a S+d", "a b joint1 c d", "a b joint1 c d"),
    ("d S+a", "a b joint1 c d", "d c joint1 b a"),
    ("joint1 S+d", "joint1 c d", "joint1 c d"),
)
# the same, expanded
JOINT_OPEN = (
    ("a S+d", "a b joint1 c d", "a b joint1 c d"),
    ("d S+a", "a b joint1 c d", "d c joint1 b a"),
    ("joint2 S+c", "joint1 c", "joint1 c"),
    ("joint3 S+joint1", "joint1 joint2 joint3", "joint1"),
)
# a - f and set1 (a b), set2 (c), set3 (d); the set rows are below the objects, collapsed
SET_RANGE = (
    ("e S+set2", "e f set1 set2", "e f / set1 set2"),
    ("set2 S+e", "e f set1 set2", "f e / set2 set1"),
    ("set1 S+set3", "set1 set2 set3", " / set1 set2 set3"),
    ("f S+set1", "f set1", "f / set1"),
    ("f C+set2", "f set2", "f / set2"),
    # a Ctrl click on an object row keeps the picked set
    ("set2 C+e", "e set2", "e / set2"),
    ("set2 C+c", "c set2", "c / set2"),
    ("set2 C+e C+f", "e f set2", "e f / set2"),
    ("set2 C+e C+set2", "e", "e"),
)
# The same scene: a click that replaces the selection also drops the sets picked before.
PICKED_SETS = (
    ("f S+set1 f", "f", "f"),
    ("set2 e", "e", "e"),
)
# the same scene: every member of a set picked, the set itself not
SET_MEMBERS = (
    ("c S+set3", "c d e f set1 set2 set3", "c d e f / set1 set2 set3"),
    ("c S+set1", "c d e f set1", "c d e f / set1"),
    ("a C+b S+set3", "a b c d e f set1 set2 set3", "a b c d e f / set1 set2 set3"),
    ("d S+set1", "d e f set1", "d e f / set1"),
    ("set2 S+set3", "set2 set3", " / set2 set3"),
)
# the same scene with the three sets expanded. The rows: a b c d e f, set1, a@ b@ (the member rows of set1), set2,
# c@, set3, d@. "a@" = the row of a under its set, "a" = its own row. A click lights the clicked row alone; an
# object picked any other way (a script command, a Ctrl click) lights every row it has. A member row takes part in
# a range like any row and picks its object; a row's object listed twice in a range is ordered by its later row.
SET_OPEN = (
    ("a@", "a@", "a"),
    ("a@ S+b@", "a@ b@", "a b"),
    ("b@ S+a@", "a@ b@", "b a"),
    ("a@ S+set2", "a@ b@ set2", "a b / set2"),
    ("a@ S+c@", "a@ b@ set2 c@", "a b c / set2"),
    ("c@ S+a@", "a@ b@ set2 c@", "c b a / set2"),
    ("a@ S+d@", "a@ b@ set2 c@ set3 d@", "a b c d / set2 set3"),
    ("set1 S+b@", "set1 a@ b@", "a b / set1"),
    ("b@ S+set1", "set1 a@ b@", "b a / set1"),
    ("set2 S+a@", "a@ b@ set2", "b a / set2"),
    ("e S+a@", "e f set1 a@", "e f a / set1"),
    ("a@ S+e", "e f set1 a@", "a f e / set1"),
    ("f S+d@", "f set1 a@ b@ set2 c@ set3 d@", "f a b c d / set1 set2 set3"),
    ("d@ S+f", "f set1 a@ b@ set2 c@ set3 d@", "d c b a f / set3 set2 set1"),
    ("a@ S+c", "c d e f set1 a@", "a f e d c / set1"),
    ("a@ S+a", "a b c d e f set1 a@", "f e d c b a / set1"),
    ("c S+c@", "c d e f set1 a@ b@ set2 c@", "d e f a b c / set1 set2"),
    ("a S+b@", "a b c d e f set1 a@ b@", "c d e f a b / set1"),
    ("e S+set1", "e f set1", "e f / set1"),
    ("a@ C+c@", "a c a@ c@", "a c"),
    ("a@ C+c@ S+d@", "a c a@ c@ set3 d@", "a c d / set3"),
    ("f C+a@", "a f a@", "f a"),
    ("f C+a@ S+c@", "a f a@ b@ set2 c@", "f a b c / set2"),
    ("b@ CS+d@", "b@ set2 c@ set3 d@", "b c d / set2 set3"),
    ("b@ S+c@", "b@ set2 c@", "b c / set2"),
    ("b@ S+c@ S+a@", "a@ b@ set2 c@", "c b a / set2"),
    ("a@ C+a@", "", ""),
    ("a@ C+a", "a a@", "a"),
    ("=a", "a a@", "a"),
    ("=a S+set2", "a a@ b@ set2", "a b / set2"),
    ("=a S+b@", "a a@ b@", "a b"),
    ("=c S+a@", "c a@ b@ set2 c@", "c b a / set2"),
    ("=d S+e", "d e d@", "d e"),
    ("=d S+set2", "d set2 c@ set3 d@", "d c / set3 set2"),
    ("a@>c@", "a@ b@ set2 c@", "a b c / set2"),
    ("e>b@", "e f set1 a@ b@", "e f a b / set1"),
    ("e S+a@>b@", "e f set1 a@ b@", "e f a b / set1"),
    ("a@ S+c@>d@", "a@ b@ set2 c@ set3 d@", "a b c d / set2 set3"),
    ("f C+a@>c@", "a f a@", "f a"),
    # a plain drag from an object's own row to a member row
    ("a>b@", "a b c d e f set1 a@ b@", "c d e f a b / set1"),
    ("d>a@", "d e f set1 a@", "d e f a / set1"),
    ("c>c@", "c d e f set1 a@ b@ set2 c@", "d e f a b c / set1 set2"),
    # Ctrl on a row of an object that lights both rows unpicks it; on the unlit row of a clicked object it lights it
    ("=a C+a@", "", ""),
    ("=a C+a", "", ""),
    ("=a C+a C+a", "a a@", "a"),
    ("a C+a@", "a a@", "a"),
)
# The same scene: the lit rows are remembered for the selection they were clicked for. Once the selection has changed
# elsewhere, an object picked again lights every row it has and a range starts at the lit row nearest the click, as for
# any object picked outside the Outliner.
LIT_FORGOTTEN = (
    ("a@ ~ =a", "a a@", "a"),
    ("a@ ~ =a S+b", "a b a@", "a b"),
)
# a grp (> c d) b e f, the group collapsed
GROUP_CLOSED = (
    ("a S+e", "a grp b e", "a grp b e"),
    # a child picked while its row is not shown: no picked row is shown, the click picks its own row alone
    ("=c S+e", "e", "e"),
    ("=c S+a", "a", "a"),
    ("=c S+f", "f", "f"),
    ("=c CS+f", "f", "f"),
    ("=c S+grp", "grp", "grp"),
    ("=c,d S+f", "f", "f"),
    ("a =c S+f", "f", "f"),
    ("=c C+f", "f", "c f"),
    ("=c C+f S+a", "a grp b e f", "f e b grp a"),
    ("grp S+f", "grp b e f", "grp b e f"),
)
# the same, expanded
GROUP_OPEN = (
    ("a S+e", "a grp c d b e", "a grp c d b e"),
    ("c S+e", "c d b e", "c d b e"),
)

# Rows of the tables that are known limits, held as the kit has them: (table, reason) -> the clicks.
OPEN = {
    ("JOINT_OPEN", "joints and objects are not picked together: a joint row in a range with other rows stands for its "
                   "skeleton"): ("a S+d", "d S+a", "joint2 S+c"),
    ("JOINT_OPEN", "there is no order of picked joints: the selection order names the skeleton"): ("joint3 S+joint1",),
    ("HIDDEN", "a hidden object is picked (its row is lit) but has no place in the selection order"):
        ("a S+e", "e S+a", "a CS+e", "a S+c", "c S+e"),
    # the rows of defaultLightSet and defaultObjectSet are passed over; the order names the objects, then the sets
    ("SET_RANGE", "a range picks no default set, and the sets come after the objects"):
        ("e S+set2", "set2 S+e", "f S+set1"),
    ("SET_MEMBERS", "a range picks no default set, and the sets come after the objects"):
        ("c S+set3", "c S+set1", "a C+b S+set3", "d S+set1"),
    ("SET_OPEN", "a range picks no default set, and the sets come after the objects"):
        ("e S+a@", "a@ S+e", "f S+d@", "d@ S+f", "a@ S+c", "a@ S+a", "c S+c@", "a S+b@", "e S+set1", "e>b@",
         "e S+a@>b@", "a>b@", "d>a@", "c>c@"),
}


# The tables, and the lines outside the tables, that follow the rule at the top:
BY_THE_RULE = ("DRAG", "HIDDEN", "JOINT_CLOSED", "JOINT_OPEN", "SET_RANGE", "SET_MEMBERS", "SET_OPEN", "GROUP_CLOSED",
               "GROUP_OPEN", "SEARCH", "PICKED_SETS", "LIT_FORGOTTEN", "empty space / plain click",
               "empty space / Shift click", "empty space / Ctrl click", "empty space / Ctrl + Shift click",
               "joint member rows", "collapsed, other scene / =c CS+ea", "collapsed, other scene / =c C+ea S+eb",
               "search and collapsed / =c S+ea", "search and collapsed / =c CS+ea")
_OWN = "; the kit's own rule"
_LIT = ("the lit rows are held by the kit for the selection they were clicked for: once the selection changed "
        "elsewhere, a picked object lights every row it has" + _OWN)
_TYPE = "a picked object whose row a type filter hides is dropped" + _OWN
# The lines that follow the kit's own rule: "table / clicks" or "what / clicks" -> the reason.
KIT_RULE = {
    "lit rows / another file, Undo or Redo, the kit switched off": _LIT,
    "type filter, expanded / =c CS+ea": _TYPE,
    "type filter, expanded / =c C+ea S+eb": _TYPE,
    "search and type filter / =c CS+ea": _TYPE,
    "middle drag / a@ S+b@, from the unlit row a": "a drag from any row of a picked object takes every picked "
                                                    "object, whichever of its rows is lit" + _OWN,
}

# Known limits outside the tables, held as the kit has them: the line -> what the kit does.
OPEN_LINES = {
    "set range, then Delete / e S+set2": "Delete removes the picked objects e and f; the picked sets stay",
}


_RAN = set()        # the tables and the lines outside the tables that the tests above the list ran


def _named(*lines):
    """Each line outside the tables is in BY_THE_RULE, in KIT_RULE or in OPEN_LINES, and in one of them only."""
    for line in lines:
        _RAN.add(line)
        assert [line in lines for lines in (BY_THE_RULE, KIT_RULE, OPEN_LINES)].count(True) == 1, line


def _six():
    _clear()
    return {n: _mesh(n) for n in "abcdef"}


def _hidden():
    obs = _six()
    obs["c"].hide_viewport = True
    bpy.context.view_layer.update()
    return obs


def _skeleton():
    from mathutils import Vector
    _clear()
    _mesh("a")
    _mesh("b")
    sk = joints.new_skeleton(bpy.context)
    names = []
    for i in range(3):
        names.append(joints.add_joint(sk, Vector((0, 0, i)), names[-1] if names else None, length=0.5))
    bpy.ops.object.mode_set(mode='OBJECT')
    order.number_new(list(bpy.context.scene.objects))
    assert names == ["joint1", "joint2", "joint3"], names
    for n in "cdef":
        _mesh(n)
    return sk


def _sets():
    for coll in list(sets.all_sets()):
        sets.delete(coll)
    obs = _six()
    sets.create("set1", [obs["a"], obs["b"]])
    sets.create("set2", [obs["c"]])
    sets.create("set3", [obs["d"]])
    return obs


def _sets_open():
    obs = _sets()
    for coll in sets.all_sets():
        coll.allset_expanded = True
    return obs


def _group():
    _clear()
    _mesh("a")
    grp = bpy.data.objects.new("grp", None)
    bpy.context.scene.collection.objects.link(grp)
    order.number_new(list(bpy.context.scene.objects))
    _mesh("c", parent=grp)
    _mesh("d", parent=grp)
    for n in "bef":
        _mesh(n)
    return grp


class _Rows(_Outliner):
    """The Outliner with a drag over rows: the press, then a mouse move to each row on the way."""

    def index(self, name):
        """Index of the row ``name``: "a" = the first row labelled a, "a@" = its member row under a set."""
        label, kind = (name[:-1], 'MEMBER') if name.endswith("@") else (name, None)
        return next(i for i, r in enumerate(self.rows()) if r.label == label and kind in (None, r.kind))

    def press_name(self, name, ctrl=False, shift=False):
        if name.endswith("@"):
            return self.press(name[:-1], ctrl=ctrl, shift=shift, kind='MEMBER')
        return self.press(name, ctrl=ctrl, shift=shift)

    def point(self, k):
        rows = self.rows()
        with bpy.context.temp_override(window=self.window, area=self.area, region=self.region):
            u = tree.unit(bpy.context.preferences)
            y0, y1 = tree.row_rect(self.area, self.region, k, u, len(rows))
        assert 0 <= y0 and y1 <= tree.top(self.region, u), f"row {k} is outside the region ({y0}, {y1})"
        return k, (rows[k].depth + 3) * u, (y0 + y1) // 2

    def drag(self, start, *stops, ctrl=False, shift=False):
        """Press on row ``start`` and move over every row on the way to each of ``stops`` in turn."""
        way = [self.index(start)]
        for stop in stops:
            k1 = self.index(stop)
            step = 1 if k1 > way[-1] else -1
            way += range(way[-1] + step, k1 + step, step) if k1 != way[-1] else ()
        op = self.press_name(start, ctrl=ctrl, shift=shift)
        for k in way[1:]:
            _k, x, y = self.point(k)
            event = SimpleNamespace(type='MOUSEMOVE', value='NOTHING', mouse_region_x=x, mouse_region_y=y,
                                    ctrl=ctrl, shift=shift, alt=False)
            with bpy.context.temp_override(window=self.window, area=self.area, region=self.region):
                tree.ALLSET_OT_outliner_tree_click._drag(op, bpy.context, event)

    def expand(self, opened):
        for _i in range(8):
            keys = [r.key for r in self.rows() if r.kids and r.kind != 'SET' and r.open != opened]
            if not keys:
                break
            tree.set_expanded(keys, opened)

    def script_pick(self, names):
        """Pick objects the way a script command does: no row is pressed."""
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        obs = [bpy.data.objects[n] for n in names]
        for ob in bpy.context.view_layer.objects:
            ob.select_set(ob in obs)
        bpy.context.view_layer.objects.active = obs[-1]
        pick_order.set_order(bpy.context, obs)

    def unpick_in_a_view(self):
        """Everything unpicked outside the Outliner, and the scene brought up to date as after a click in a view."""
        for ob in bpy.context.view_layer.objects:
            ob.select_set(False)
        bpy.context.view_layer.update()

    def play(self, clicks):
        for token in clicks.split():
            if token == "~":
                self.unpick_in_a_view()
                continue
            if token.startswith("="):
                self.script_pick(token[1:].split(","))
                continue
            mods, _plus, name = token.rpartition("+")
            ctrl, shift = "C" in mods, "S" in mods
            if ">" in name:
                self.drag(*name.split(">"), ctrl=ctrl, shift=shift)
            else:
                self.press_name(name, ctrl=ctrl, shift=shift)

    def picked_rows(self):
        """Labels of the rows that are picked, in list order: object, joint and member rows ("a@") drawn picked,
        set rows whose set is picked."""
        out = []
        with bpy.context.temp_override(window=self.window, area=self.area, region=self.region):
            picked_sets = sets.picked(bpy.context)
            for r in self.rows():
                if r.kind in ('OBJECT', 'JOINT', 'MEMBER'):
                    if tree.row_state(bpy.context, r, ())[0]:
                        out.append(r.label + ("@" if r.kind == 'MEMBER' else ""))
                elif r.kind == 'SET' and sets.get(r.ob) in picked_sets:
                    out.append(r.label)
        return " ".join(out)

    def selection_order(self):
        names = ["joint1" if ob.type == 'ARMATURE' else ob.name for ob in pick_order.ordered(bpy.context)]
        picked_sets = [c.name for c in sets.picked(bpy.context)]
        return " ".join(names) + (" / " + " ".join(picked_sets) if picked_sets else "")


def _run(name, table, scene, opened=None):
    """Play each row of ``table`` in a fresh ``scene``; the rows that differ, as {clicks: (rows, order)}."""
    differ = {}
    _RAN.add(name)
    for clicks, want_rows, want_order in table:
        scene()
        with _Rows() as ol:
            if opened is not None:
                ol.expand(opened)
            ol.empty()
            ol.play(clicks)
            got = (ol.picked_rows(), ol.selection_order())
            ol.empty()
        if got != (want_rows, want_order):
            differ[clicks] = got
    return differ


def _judge(name, differ):
    """Every row matches, the known limits (``OPEN``) too."""
    known = {clicks for (table, _reason), rows in OPEN.items() if table == name for clicks in rows}
    new = {clicks: got for clicks, got in differ.items() if clicks not in known}
    changed = {clicks: got for clicks, got in differ.items() if clicks in known}
    assert not new, f"rows that differ in {name}: {new}"
    assert not changed, f"known limits in {name} that changed: {changed}"


def test_scene_rows():
    """The scenes list their rows as the tables expect."""
    def labels(ol):
        return " ".join(r.label for r in ol.rows() if r.kind in ('OBJECT', 'JOINT', 'SET'))
    _hidden()
    with _Rows() as ol:
        assert labels(ol) == "a b c d e f", labels(ol)
    _skeleton()
    with _Rows() as ol:
        ol.expand(False)
        assert labels(ol) == "a b joint1 c d e f", labels(ol)
        ol.expand(True)
        assert labels(ol) == "a b joint1 joint2 joint3 c d e f", labels(ol)
    _sets()
    with _Rows() as ol:
        assert labels(ol) == "a b c d e f set1 set2 set3", labels(ol)
    _sets_open()
    with _Rows() as ol:
        got = " ".join(r.label + ("@" if r.kind == 'MEMBER' else "") for r in ol.rows()
                       if r.kind in ('OBJECT', 'SET', 'MEMBER'))
        assert got == "a b c d e f set1 a@ b@ set2 c@ set3 d@", got
        ol.point(len(ol.rows()) - 1)            # the last row is inside the region
    for coll in list(sets.all_sets()):
        sets.delete(coll)
    _group()
    with _Rows() as ol:
        ol.expand(False)
        assert labels(ol) == "a grp b e f", labels(ol)
        ol.expand(True)
        assert labels(ol) == "a grp c d b e f", labels(ol)


def test_drag_over_rows():
    _judge("DRAG", _run("DRAG", DRAG, _six))
    assert len(DRAG) == 55


def test_range_over_a_hidden_row():
    _judge("HIDDEN", _run("HIDDEN", HIDDEN, _hidden))


def test_range_over_a_collapsed_skeleton():
    _judge("JOINT_CLOSED", _run("JOINT_CLOSED", JOINT_CLOSED, _skeleton, opened=False))


def test_range_over_joint_rows():
    _judge("JOINT_OPEN", _run("JOINT_OPEN", JOINT_OPEN, _skeleton, opened=True))


def test_range_over_set_rows():
    try:
        _judge("SET_RANGE", _run("SET_RANGE", SET_RANGE, _sets))
        _judge("PICKED_SETS", _run("PICKED_SETS", PICKED_SETS, _sets))
    finally:
        for coll in list(sets.all_sets()):
            sets.delete(coll)


def test_delete_after_a_range_over_set_rows_removes_the_picked_objects():
    """As released, a known limit (``OPEN_LINES``): after e, Shift + click set2 the objects e and f and the sets
    set1 and set2 are picked; Delete removes e and f, and the two sets and their members stay."""
    _named("set range, then Delete / e S+set2")
    edit = import_module(kit.MODULE + ".ui.outliner_tree_edit")
    try:
        _sets()
        with _Rows() as ol:
            ol.empty()
            ol.play("e S+set2")
            assert ol.selection_order() == "e f / set1 set2", ol.selection_order()
            with bpy.context.temp_override(window=ol.window, area=ol.area, region=ol.region):
                edit.delete_selected(bpy.context)
            left = " ".join(r.label for r in ol.rows() if r.kind in ('OBJECT', 'SET'))
            ol.empty()
        assert left == "a b c d set1 set2 set3", left
    finally:
        for coll in list(sets.all_sets()):
            sets.delete(coll)


def test_a_set_with_every_member_picked_starts_no_range():
    try:
        _judge("SET_MEMBERS", _run("SET_MEMBERS", SET_MEMBERS, _sets))
    finally:
        for coll in list(sets.all_sets()):
            sets.delete(coll)


def test_member_rows_of_expanded_sets():
    try:
        _judge("SET_OPEN", _run("SET_OPEN", SET_OPEN, _sets_open))
        assert len(SET_OPEN) == 46
        _judge("LIT_FORGOTTEN", _run("LIT_FORGOTTEN", LIT_FORGOTTEN, _sets_open))
    finally:
        for coll in list(sets.all_sets()):
            sets.delete(coll)


def _lit():
    return select._state.get("lit", (None, None))[1]


def test_lit_rows_are_forgotten_on_load_undo_and_unregister():
    """The rows lit by a click are kit-held: another file, Undo / Redo and switching the kit off leave none, and
    then every row of a picked object is lit."""
    _named("lit rows / another file, Undo or Redo, the kit switched off")
    try:
        for forget in (tree._on_load_post, tree._on_undo, None):
            _sets_open()
            with _Rows() as ol:
                ol.empty()
                ol.play("a@")
                assert ol.picked_rows() == "a@" and _lit() == {"a": {"set1"}}, (ol.picked_rows(), _lit())
                if forget is not None:
                    forget()
                    assert not _lit(), _lit()
                    assert ol.picked_rows() == "a a@", ol.picked_rows()
                    ol.empty()
        tree.unregister()               # the last pass: the Outliner tree unregistered and registered again
        try:
            assert not _lit(), _lit()
            assert tree._on_selection not in pick_order._selection_readers
        finally:
            tree.register()
        assert tree._on_selection in pick_order._selection_readers
        assert not [fn for fn in bpy.app.handlers.depsgraph_update_post if fn.__module__.endswith('.outliner_tree')]
    finally:
        for coll in list(sets.all_sets()):
            sets.delete(coll)


# ka kb xc xd ke kf, the list filtered by the search text k: xc and xd have no row
SEARCH = (
    ("=xc S+ke", "ke", "ke"),
    ("=xc ke", "ke", "ke"),
    ("=xc C+ke", "ke", "xc ke"),
    ("=xc CS+ke", "ke", "ke"),
    ("ka S+kf", "ka kb ke kf", "ka kb ke kf"),
    ("=xc,ka S+kf", "ka kb ke kf", "ka kb ke kf"),
)


def test_a_searched_out_row_is_dropped_by_a_shift_click():
    """Like Maya: with a search text filtering the list, a Shift or Ctrl + Shift click drops a picked object the
    search leaves out (a Ctrl click keeps it), and a range holds only the rows shown."""
    differ = {}
    _RAN.add("SEARCH")
    for clicks, want_rows, want_order in SEARCH:
        _clear()
        for name in ("ka", "kb", "xc", "xd", "ke", "kf"):
            _mesh(name)
        with _Rows() as ol:
            before = ol.space.filter_text
            ol.space.filter_text = "k"
            try:
                shown = " ".join(r.label for r in ol.rows() if r.kind == 'OBJECT')
                assert shown == "ka kb ke kf", shown
                ol.empty()
                ol.play(clicks)
                got = (ol.picked_rows(), ol.selection_order())
                ol.empty()
            finally:
                ol.space.filter_text = before
        if got != (want_rows, want_order):
            differ[clicks] = got
    assert not differ, differ


def test_a_type_filtered_child_is_dropped_by_a_shift_click():
    """A picked child whose row a type filter leaves out, under a row that is not collapsed, is no longer picked after
    a Shift click, as inside a collapsed row (``GROUP_CLOSED``)."""
    _named("type filter, expanded / =c CS+ea", "type filter, expanded / =c C+ea S+eb",
           "collapsed, other scene / =c CS+ea", "collapsed, other scene / =c C+ea S+eb")
    def scene():
        _clear()
        obs = {}
        for name in ("ea", "eg", "eb"):
            obs[name] = bpy.data.objects.new(name, None)
            bpy.context.scene.collection.objects.link(obs[name])
            order.number_new(list(bpy.context.scene.objects))
        obs["c"] = _mesh("c", parent=obs["eg"])
        return obs
    scene()
    with _Rows() as ol:
        ol.expand(True)
        ol.space.use_filter_object_mesh = False
        try:
            got = " ".join(r.label for r in ol.rows() if r.kind == 'OBJECT')
            assert got == "ea eg eb", got
            for clicks, want in (("=c CS+ea", "ea"), ("=c C+ea S+eb", "ea eg eb")):
                ol.empty()
                ol.play(clicks)
                assert ol.selection_order() == want, (clicks, ol.selection_order())
            ol.empty()
        finally:
            ol.space.use_filter_object_mesh = True
    scene()                             # the same clicks with the child's row inside the collapsed eg row
    with _Rows() as ol:
        ol.expand(False)
        for clicks, want in (("=c CS+ea", "ea"), ("=c C+ea S+eb", "ea eg eb")):
            ol.empty()
            ol.play(clicks)
            assert ol.selection_order() == want, (clicks, ol.selection_order())
        ol.empty()


def test_a_search_text_drops_every_picked_object_without_a_row():
    """Like Maya (the type filter's line is in ``KIT_RULE``): ea, eg (> c, a mesh) and eb, the search text e. c is
    picked by a script command and has no row, whether the mesh filter is off or eg is collapsed too: a Shift or Ctrl +
    Shift click on ea leaves ea alone picked."""
    _named("search and type filter / =c CS+ea", "search and collapsed / =c S+ea", "search and collapsed / =c CS+ea")
    got = {}
    for line, opened, meshes, clicks in (("search and type filter / =c CS+ea", True, False, "=c CS+ea"),
                                         ("search and collapsed / =c S+ea", False, True, "=c S+ea"),
                                         ("search and collapsed / =c CS+ea", False, True, "=c CS+ea")):
        _clear()
        obs = {}
        for name in ("ea", "eg", "eb"):
            obs[name] = bpy.data.objects.new(name, None)
            bpy.context.scene.collection.objects.link(obs[name])
            order.number_new(list(bpy.context.scene.objects))
        _mesh("c", parent=obs["eg"])
        with _Rows() as ol:
            ol.expand(opened)
            before = ol.space.filter_text
            ol.space.filter_text = "e"
            ol.space.use_filter_object_mesh = meshes
            try:
                shown = " ".join(r.label for r in ol.rows() if r.kind == 'OBJECT')
                ol.empty()
                ol.play(clicks)
                got[line] = (shown, ol.selection_order())
                ol.empty()
            finally:
                ol.space.filter_text = before
                ol.space.use_filter_object_mesh = True
    assert got == {"search and type filter / =c CS+ea": ("ea eg eb", "ea"),
                   "search and collapsed / =c S+ea": ("ea eg eb", "ea"),
                   "search and collapsed / =c CS+ea": ("ea eg eb", "ea")}, got


def test_a_click_on_empty_space_picks_nothing():
    """A click on empty space below the rows picks nothing, whichever of Ctrl and Shift is held."""
    _named("empty space / Shift click", "empty space / plain click", "empty space / Ctrl click",
           "empty space / Ctrl + Shift click")
    _six()
    with _Rows() as ol:
        rows = ol.rows()
        with bpy.context.temp_override(window=ol.window, area=ol.area, region=ol.region):
            u = tree.unit(bpy.context.preferences)
            y0, _y1 = tree.row_rect(ol.area, ol.region, len(rows) - 1, u, len(rows))
        assert y0 > 8, y0                # there is empty space below the last row
        for mods in ({"shift": True}, {"ctrl": True}, {"ctrl": True, "shift": True}, {}):
            ol.empty()
            ol.play("a S+c")
            event = SimpleNamespace(type='LEFTMOUSE', value='PRESS', mouse_region_x=3 * u, mouse_region_y=y0 // 2,
                                    ctrl=mods.get("ctrl", False), shift=mods.get("shift", False), alt=False)
            with bpy.context.temp_override(window=ol.window, area=ol.area, region=ol.region):
                tree.ALLSET_OT_outliner_tree_click.invoke(SimpleNamespace(), bpy.context, event)
            assert ol.selection_order() == "", (mods, ol.selection_order())
        ol.empty()


# a b joint1 (> joint2 > joint3) c d e f and setJ (joint2 joint3), all expanded: (clicks, joints picked, rows drawn
# picked, sets picked). "=joint2" = picked by the script command select.
JOINT_MEMBERS = [
    ["a joint2@", "joint2", "joint2@", ""],
    ["a joint2@ S+joint3@", "joint2 joint3", "joint2@ joint3@", ""],
    ["a joint2@ S+joint3@ joint3@", "joint3", "joint3@", ""],
    ["joint3@", "joint3", "joint3@", ""],
    ["joint2@ CS+joint3@", "joint2 joint3", "joint2@ joint3@", ""],
    ["joint2", "joint2", "joint2", ""],
    ["=joint2", "joint2", "joint2 joint2@", ""],
    ["=joint3", "joint3", "joint3 joint3@", ""],
    ["joint2 C+joint2@", "joint2", "joint2 joint2@", ""],
    ["setJ S+joint3@", "joint2 joint3", "setJ joint2@ joint3@", "setJ"],
]


def test_a_joint_member_row_picks_its_joint():
    """Like Maya: the member row of a joint under a set picks that joint, as the joint's own row does, and of the
    joint's two rows the clicked one lights alone; a joint picked by a script command or a Ctrl click lights both. A
    Shift range over joint member rows picks their joints."""
    _named("joint member rows")
    cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
    sk = _skeleton()
    coll = sets.create("setJ", joints={sk: ["joint2", "joint3"]})
    coll.allset_expanded = True

    def joints_picked():
        if sk.mode == 'EDIT':
            return sorted(eb.name for eb in sk.data.edit_bones if eb.select_head and not (
                eb.parent and eb.parent.select and eb.parent.select_head))
        return sorted(pb.name for pb in sk.pose.bones if pb.select) if sk.mode == 'POSE' else []
    try:
        with _Rows() as ol:
            ol.expand(True)
            got = " ".join(r.label + ("@" if r.kind == 'MEMBER' else "") for r in ol.rows()
                           if r.kind in ('OBJECT', 'JOINT', 'SET', 'MEMBER'))
            assert got == "a b joint1 joint2 joint3 c d e f setJ joint2@ joint3@", got
            differ = {}
            for clicks, *want in JOINT_MEMBERS:
                ol.empty()
                if clicks.startswith("="):
                    cmds.select(clicks[1:])
                else:
                    ol.play(clicks)
                got = [" ".join(joints_picked()), ol.picked_rows(), " ".join(c.name for c in sets.picked(bpy.context))]
                if got != want:
                    differ[clicks] = got
            ol.empty()
            assert not differ, differ
            assert len(JOINT_MEMBERS) == 10
            # the lit rows are held for the joints picked: once they changed elsewhere, both rows are lit again
            ol.play("joint2@")
            cmds.select("joint3")
            assert ol.picked_rows() == "joint3 joint3@", ol.picked_rows()
            cmds.select("joint2")
            assert ol.picked_rows() == "joint2 joint2@", ol.picked_rows()
            ol.empty()
    finally:
        sets.delete(coll)


def test_middle_drag_takes_every_picked_object_whichever_row_is_lit():
    """An object picked through its member row only: a middle-button drag that starts on its own (unlit) row
    still drags every picked object, as a drag from a picked row does (the kit's own handling)."""
    _named("middle drag / a@ S+b@, from the unlit row a")
    drag = import_module(kit.MODULE + ".operators.outliner_drag")
    try:
        _sets_open()
        with _Rows() as ol:
            ol.empty()
            ol.play("a@ S+b@")                  # a and b picked through their member rows
            assert ol.picked_rows() == "a@ b@", ol.picked_rows()
            for name, want in (("a", ["a", "b"]), ("a@", ["a", "b"]), ("f", ["f"])):
                _k, x, y = ol.point(ol.index(name))
                event = SimpleNamespace(type='MIDDLEMOUSE', value='PRESS', mouse_region_x=x, mouse_region_y=y,
                                        ctrl=False, shift=False, alt=False)
                op = SimpleNamespace()
                with bpy.context.temp_override(window=ol.window, area=ol.area, region=ol.region):
                    try:
                        drag.ALLSET_OT_outliner_drag._invoke_tree(op, bpy.context, event)
                    except TypeError:       # modal_handler_add wants the registered operator
                        pass
                    finally:
                        drag.remove_draw()
                assert sorted(op.dragged) == want, (name, op.dragged)
            ol.empty()
    finally:
        for coll in list(sets.all_sets()):
            sets.delete(coll)


def test_range_over_a_collapsed_group():
    _judge("GROUP_CLOSED", _run("GROUP_CLOSED", GROUP_CLOSED, _group, opened=False))


def test_range_over_an_expanded_group():
    _judge("GROUP_OPEN", _run("GROUP_OPEN", GROUP_OPEN, _group, opened=True))


def test_every_line_is_named_once():
    """Every table is in ``BY_THE_RULE`` or has each of its rows in ``KIT_RULE``; no line is in both, ``OPEN`` names
    rows of the tables of ``BY_THE_RULE`` only, and every line of ``KIT_RULE`` has its reason. The tables and the lines
    in the lists are the ones the tests above ran: a line whose test is gone fails here."""
    tables = {"DRAG": DRAG, "HIDDEN": HIDDEN, "JOINT_CLOSED": JOINT_CLOSED, "JOINT_OPEN": JOINT_OPEN,
              "SET_RANGE": SET_RANGE, "PICKED_SETS": PICKED_SETS, "SET_MEMBERS": SET_MEMBERS, "SET_OPEN": SET_OPEN,
              "LIT_FORGOTTEN": LIT_FORGOTTEN, "GROUP_CLOSED": GROUP_CLOSED, "GROUP_OPEN": GROUP_OPEN,
              "SEARCH": SEARCH}
    assert sorted(tables) == sorted(name for name, value in globals().items()
                                    if name.isupper() and isinstance(value, tuple) and value
                                    and isinstance(value[0], tuple) and len(value[0]) == 3)
    for name, table in tables.items():
        rows = [f"{name} / {row[0]}" for row in table]
        if name in BY_THE_RULE:
            assert not [row for row in rows if row in KIT_RULE], name
        else:
            assert not [row for row in rows if row not in KIT_RULE], name
    for line in KIT_RULE:
        name, clicks = line.split(" / ", 1)
        assert name not in BY_THE_RULE and (name not in tables or clicks in [row[0] for row in tables[name]]), line
    limits = [(table, clicks) for (table, _reason), rows in OPEN.items() for clicks in rows]
    assert len(limits) == len(set(limits)) == 30
    assert not [key for key in limits if key[0] not in BY_THE_RULE or key[1] not in [row[0] for row in tables[key[0]]]]
    assert all(KIT_RULE.values()) and len(KIT_RULE) == 5
    assert all(OPEN_LINES.values()) and len(OPEN_LINES) == 1
    listed = set(tables) | set(BY_THE_RULE) | set(OPEN_LINES) | {
        line for line in KIT_RULE if line.split(" / ", 1)[0] not in tables}
    assert _RAN == listed, (sorted(listed - _RAN), sorted(_RAN - listed))
    assert sum(len(tables[name]) for name in BY_THE_RULE if name in tables) == 150
