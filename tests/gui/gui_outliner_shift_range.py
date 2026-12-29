"""The kit Outliner's Shift range in a real UI, with real clicks on the rows of six cubes a - f. Shift + click and
Ctrl + Shift + click add the rows from the clicked row to the nearest row already picked, like Maya: picked rows
stay, a second Shift click takes nothing out, two picked rows equally near give the upper one, with nothing picked
only the clicked row is picked, and the rows of the range go to the end of the selection order with the clicked row
last (it leads). Headless: tests/test_outliner_shift_range_one_rule.py."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, run, setup, step, win, load_maya_layout  # noqa: E402

GUI_TIMEOUT = 300
NAMES = "abcdef"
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
GOT = {}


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


def row_point(label):
    area, region = outliner()
    rs = rows()
    t = tree()
    u = t.unit(bpy.context.preferences)
    k = next(i for i, r in enumerate(rs) if r.label == label and r.kind == 'OBJECT')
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


def picked():
    with bpy.context.temp_override(window=win()):
        return " ".join(ob.name for ob in mod(".operators.pick_order").ordered(bpy.context))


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
    with bpy.context.temp_override(window=win(), area=area, region=region):
        for i, name in enumerate(NAMES):
            bpy.ops.allset.create(kind='CUBE')
            ob = bpy.context.active_object
            ob.name = name
            ob.location.x = 3.0 * i
    for a in win().screen.areas:
        a.tag_redraw()


@step
def s_rows():
    rs = rows()
    got = [r.label for r in rs if r.kind == 'OBJECT' and r.label in NAMES]
    check(f"the Outliner lists the six cubes in order ({got})", got == list(NAMES))
    _area, region = outliner()
    check("there is empty space below the rows", empty_point()[1] < row_point("f")[1] - 8 and region.height > 0)


def sequence(clicks, want):
    def empty():
        click(*empty_point())

    def emptied():
        GOT[clicks] = []
        if picked():
            check(f"{clicks}: a click on empty space picks nothing ({picked()})", False)
    step(empty)
    step(emptied)
    for token in clicks.split():
        mods, _plus, name = token.rpartition("+")
        kw = {key: True for key, letter in (("ctrl", "C"), ("shift", "S")) if letter in mods}

        def press(name=name, kw=kw):
            click(*row_point(name), **kw)

        def read():
            GOT[clicks].append(picked())
        step(press)
        step(read)

    def judge():
        got = GOT[clicks][-1]
        lead = bpy.context.view_layer.objects.active
        last = clicks.split()[-1].rpartition("+")[2]
        check(f"{clicks} -> {want} (got {got}; after each click {GOT[clicks]})", got == want)
        check(f"{clicks}: the clicked row leads ({lead.name if lead else None})",
              lead is not None and lead.name == last and lead.select_get())
    step(judge)


for _clicks, _want in SEQUENCES:
    sequence(_clicks, _want)


@step
def s_undo_step():
    ops = [o.bl_idname for o in bpy.context.window_manager.operators][-1:]
    check(f"the clicks ran the kit's row click ({ops})", ops == ["ALLSET_OT_outliner_tree_click"])
    click(*empty_point())


@step
def s_one_undo_per_click():
    click(*row_point("a"))


@step
def s_undo_b():
    click(*row_point("e"), shift=True)


@step
def s_undo_c():
    check(f"a, Shift e -> a b c d e ({picked()})", picked() == "a b c d e")
    with bpy.context.temp_override(window=win()):
        bpy.ops.ed.undo()


@step
def s_undone():
    got = sorted(o.name for o in bpy.context.selected_objects)
    check(f"one Undo takes the Shift click back ({got})", got == ["a"])


run(interval=0.25)
