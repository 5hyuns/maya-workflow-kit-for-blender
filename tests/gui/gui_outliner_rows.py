"""The kit Outliner's rows in a real UI, with real clicks and drags on six cubes a - f and three sets (set1 = a b,
set2 = c, set3 = d), like Maya: a plain drag over rows picks the rows dragged over in place of the selection, a
Shift drag adds them to the rows the Shift press picked, a Ctrl drag and a Ctrl + Shift drag pick what their press
picks; after a drag the picked rows are in list order. A Shift click ranges over set rows too (the sets themselves
are picked), and a set whose members are all picked is not a row the range starts from. With the sets expanded, a
member row is a row like any other: it picks its object, and only the rows clicked or ranged over light up.
Headless: tests/test_outliner_rows_one_rule.py."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, run, setup, step, win, load_maya_layout  # noqa: E402

GUI_TIMEOUT = 600
C = {"room": True}
NAMES = "abcdef"
# The values are what the kit holds: a range over the rows of defaultLightSet and defaultObjectSet passes them over
# (a known limit; the headless test lists those rows as open).
# Clicks: "a" = click row a, "C+a" Ctrl, "S+a" Shift, "CS+a" Ctrl + Shift, "b>d" = press on b and drag to d (with
# the same prefixes; "b>d>c" = on to d, then back to c), "~" = everything unpicked by a script, "=a" = a picked by a
# script -> the rows picked in list order, the selection order (objects, then " / " and the picked sets)
SEQUENCES = (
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
    ("c C+d C+b>e", "b c d", "c d b"),
    ("c C+c>e", "", ""),
    ("b>d C+c>e", "b d", "b d"),
    ("b>d C+d>f", "b c", "b c"),
    ("b>d C+e>f", "b c d e", "b c d e"),
    ("b>d C+c", "b d", "b d"),
    ("b C+d C+d>f", "b", "b"),
    ("c C+d C+d>b", "c", "c"),
    ("c C+d C+c", "d", "d"),
    ("a CS+e>c", "a b c d e", "a b c d e"),
    ("c CS+b>d", "b c", "c b"),
    ("c CS+c>e", "c", "c"),
    ("f CS+d>b", "d e f", "f e d"),
    ("CS+b>d", "b", "b"),
    ("b C+d CS+c>f", "b c d", "d b c"),
    ("b C+e CS+c>d", "b c e", "e b c"),
    ("b>d CS+a>e", "a b c d", "c d b a"),
    ("b>d CS+c>f", "b c d", "d b c"),
    ("b>d S+c>f", "b c d e f", "b c d e f"),
    ("b C+e S+c>d", "b c d e", "e b c d"),
    ("a CS+c CS+f", "a b c d e f", "a b c d e f"),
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
    ("a C+f S+c>d", "a b c d f", "f a b c d"),
    ("a C+f S+d", "a d e f", "a f e d"),
    ("a C+f S+c", "a b c f", "f a b c"),
    ("a C+e S+b>c", "a b c e", "e a b c"),
    ("f C+a S+c>d", "a b c d f", "f a b c d"),
    ("a C+f S+d>c", "a c d e f", "a c d e f"),
    ("a C+f CS+c>d", "a b c f", "f a b c"),
    ("a C+f c>d", "c d", "c d"),
    ("e S+set2", "e f set1 set2", "e f / set1 set2"),
    ("set2 S+e", "e f set1 set2", "f e / set2 set1"),
    ("set1 S+set3", "set1 set2 set3", " / set1 set2 set3"),
    ("f S+set1", "f set1", "f / set1"),
    ("f C+set2", "f set2", "f / set2"),
    ("set2 C+e", "e set2", "e / set2"),
    ("set2 C+c", "c set2", "c / set2"),
    ("set2 C+e C+f", "e f set2", "e f / set2"),
    ("set2 C+e C+set2", "e", "e"),
    ("f S+set1 f", "f", "f"),
    ("set2 e", "e", "e"),
    ("c S+set3", "c d e f set1 set2 set3", "c d e f / set1 set2 set3"),
    ("c S+set1", "c d e f set1", "c d e f / set1"),
    ("a C+b S+set3", "a b c d e f set1 set2 set3", "a b c d e f / set1 set2 set3"),
    ("d S+set1", "d e f set1", "d e f / set1"),
    ("set2 S+set3", "set2 set3", " / set2 set3"),
)
# The three sets expanded: the rows are a b c d e f, set1, a@ b@ (the member rows of set1), set2, c@, set3, d@.
# "a@" = the row of a under its set, "=a" = a picked by a script command. A click lights the clicked row alone; an
# object picked any other way lights every row it has; a member row takes part in a range like any row.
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
    ("a>b@", "a b c d e f set1 a@ b@", "c d e f a b / set1"),
    ("d>a@", "d e f set1 a@", "d e f a / set1"),
    ("c>c@", "c d e f set1 a@ b@ set2 c@", "d e f a b c / set1 set2"),
    ("=a C+a@", "", ""),
    ("=a C+a", "", ""),
    ("=a C+a C+a", "a a@", "a"),
    ("a C+a@", "a a@", "a"),
    ("a@ ~ =a", "a a@", "a"),
    ("a@ ~ =a S+b", "a b a@", "a b"),
)


def mod(name):
    return import_module(MODULE + name)


def tree():
    return mod(".ui.outliner_tree")


def outliner():
    area = next(a for a in win().screen.areas if a.type == 'OUTLINER')
    return area, next(r for r in area.regions if r.type == 'WINDOW')


def rows():
    area, region = outliner()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        return tree().rows_for(bpy.context, area.spaces.active)


def row_index(name):
    """Index of the row ``name``: "a" = the cube's own row or a set's row, "a@" = the cube's row under its set."""
    kinds = ('MEMBER',) if name.endswith("@") else ('OBJECT', 'SET')
    return next(i for i, r in enumerate(rows()) if r.label == name.rstrip("@") and r.kind in kinds)


def row_point(name):
    area, region = outliner()
    rs = rows()
    t = tree()
    u = t.unit(bpy.context.preferences)
    k = name if isinstance(name, int) else row_index(name)
    y0, y1 = t.row_rect(area, region, k, u, len(rs))
    return region.x + int((rs[k].depth + 3.0) * u), region.y + int((y0 + y1) / 2)


def empty_point():
    """A point below the last row."""
    area, region = outliner()
    rs = rows()
    t = tree()
    u = t.unit(bpy.context.preferences)
    y0, _y1 = t.row_rect(area, region, len(rs) - 1, u, len(rs))
    return region.x + 3 * u, region.y + max(4, int(y0 / 2))


def click(x, y, **mods):
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
    ev('LEFTMOUSE', 'PRESS', x=x, y=y, **mods)
    ev('LEFTMOUSE', 'RELEASE', x=x, y=y, **mods)


def drag(start, *stops, **mods):
    """Press on row ``start``, move over every row on the way to each of ``stops`` in turn, release at the last."""
    way = [row_index(start)]
    for stop in stops:
        k1 = row_index(stop)
        step_ = 1 if k1 > way[-1] else -1
        way += range(way[-1] + step_, k1 + step_, step_) if k1 != way[-1] else ()
    x, y = row_point(way[0])
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
    ev('LEFTMOUSE', 'PRESS', x=x, y=y, **mods)
    for k in way[1:]:
        x, y = row_point(k)
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y, **mods)
    ev('LEFTMOUSE', 'RELEASE', x=x, y=y, **mods)


def picked_rows():
    area, region = outliner()
    sets = mod(".operators.sets")
    out = []
    with bpy.context.temp_override(window=win(), area=area, region=region):
        picked_sets = sets.picked(bpy.context)
        for r in rows():
            if r.kind in ('OBJECT', 'MEMBER') and r.label in NAMES:
                if tree().row_state(bpy.context, r, ())[0]:
                    out.append(r.label + ("@" if r.kind == 'MEMBER' else ""))
            elif r.kind == 'SET' and sets.get(r.ob) in picked_sets:
                out.append(r.label)
    return " ".join(out)


def script_pick(names):
    """Pick objects the way a script command does: no row is pressed. No names: everything unpicked ("~")."""
    obs = [bpy.data.objects[n] for n in names]
    with bpy.context.temp_override(window=win()):
        for ob in bpy.context.view_layer.objects:
            ob.select_set(ob in obs)
        if obs:
            bpy.context.view_layer.objects.active = obs[-1]
            mod(".operators.pick_order").set_order(bpy.context, obs)
    for a in win().screen.areas:
        a.tag_redraw()


def selection_order():
    with bpy.context.temp_override(window=win()):
        names = [ob.name for ob in mod(".operators.pick_order").ordered(bpy.context)]
        picked_sets = [c.name for c in mod(".operators.sets").picked(bpy.context)]
    return " ".join(names) + (" / " + " ".join(picked_sets) if picked_sets else "")


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_scene():
    tree().ENABLED = True
    tree().hide_all()
    bpy.ops.allset.keymap_activate()
    area = max((a for a in win().screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    obs = {}
    with bpy.context.temp_override(window=win(), area=area, region=region):
        for i, name in enumerate(NAMES):
            bpy.ops.allset.create(kind='CUBE')
            ob = bpy.context.active_object
            ob.name = name
            ob.location.x = 3.0 * i
            obs[name] = ob
    sets = mod(".operators.sets")
    sets.create("set1", [obs["a"], obs["b"]])
    sets.create("set2", [obs["c"]])
    sets.create("set3", [obs["d"]])
    for a in win().screen.areas:
        a.tag_redraw()


@step
def s_rows():
    rs = rows()
    got = [r.label for r in rs if (r.kind == 'OBJECT' and r.label in NAMES) or r.kind == 'SET']
    check(f"the Outliner lists the six cubes, then the three sets ({got})",
          got == list(NAMES) + ["set1", "set2", "set3"])
    _area, region = outliner()
    check("there is empty space below the rows", empty_point()[1] < row_point("set3")[1] - 8 and region.height > 0)
    check("every row is inside the Outliner", row_point("set3")[1] > region.y + 4)


def sequence(clicks, want_rows, want_order):
    def empty():
        if C["room"]:
            click(*empty_point())
        else:               # no space below the rows: the same step without the click
            area, region = outliner()
            with bpy.context.temp_override(window=win(), area=area, region=region):
                tree().deselect_all(bpy.context)
            area.tag_redraw()

    def emptied():
        if picked_rows():
            check(f"{clicks}: a click on empty space picks nothing ({picked_rows()})", False)
    step(empty)
    step(emptied)
    for token in clicks.split():
        mods, _plus, name = token.rpartition("+")
        kw = {key: True for key, letter in (("ctrl", "C"), ("shift", "S")) if letter in mods}

        def press(name=name, kw=kw):
            if name == "~":
                script_pick(())
            elif name.startswith("="):
                script_pick(name[1:].split(","))
            elif ">" in name:
                drag(*name.split(">"), **kw)
            else:
                click(*row_point(name), **kw)
        step(press)

    def judge():
        got = (picked_rows(), selection_order())
        check(f"{clicks} -> rows {want_rows}, order {want_order} (got {got})", got == (want_rows, want_order))
        if ">" in clicks.split()[-1] and "C" not in clicks.split()[-1].rpartition("+")[0] and "/" not in want_order:
            lead = bpy.context.view_layer.objects.active
            check(f"{clicks}: the lowest row dragged over leads ({lead.name if lead else None})",
                  lead is not None and lead.name == want_order.split()[-1] and lead.select_get())
    step(judge)


for _clicks, _rows, _order in SEQUENCES:
    sequence(_clicks, _rows, _order)


@step
def s_expand_sets():
    for coll in mod(".operators.sets").all_sets():
        coll.allset_expanded = True
    for a in win().screen.areas:
        a.tag_redraw()


@step
def s_member_rows():
    got = " ".join(r.label + ("@" if r.kind == 'MEMBER' else "") for r in rows()
                   if (r.kind in ('OBJECT', 'MEMBER') and r.label in NAMES) or r.kind == 'SET')
    check(f"the expanded sets list their members ({got})", got == "a b c d e f set1 a@ b@ set2 c@ set3 d@")
    _area, region = outliner()
    last = row_point("d@")[1]
    check("every row is inside the Outliner", last > region.y + 4)
    C["room"] = empty_point()[1] < last - 8


for _clicks, _rows, _order in SET_OPEN:
    sequence(_clicks, _rows, _order)


@step
def s_undo_step():
    ops = [o.bl_idname for o in bpy.context.window_manager.operators][-1:]
    check(f"the clicks and drags ran the kit's row click ({ops})", ops == ["ALLSET_OT_outliner_tree_click"])
    click(*empty_point())


@step
def s_pick_for_empty():
    click(*row_point("a"))


@step
def s_ctrl_empty():
    check(f"a is picked ({selection_order()})", selection_order() == "a")
    click(*empty_point(), ctrl=True)


@step
def s_one_undo_per_drag():
    check(f"a Ctrl click on empty space picks nothing ({selection_order()})", selection_order() == "")
    click(*row_point("f"))


@step
def s_undo_b():
    drag("b", "d", shift=True)


@step
def s_undo_c():
    check(f"f, Shift drag b to d -> b c d e f ({selection_order()})", selection_order() == "b c d e f")
    with bpy.context.temp_override(window=win()):
        bpy.ops.ed.undo()


@step
def s_undone():
    got = sorted(o.name for o in bpy.context.selected_objects)
    check(f"one Undo takes the press and its drag back ({got})", got == ["f"])


@step
def s_cleanup():
    sets = mod(".operators.sets")
    for coll in list(sets.all_sets()):
        sets.delete(coll)


run(interval=0.25)
