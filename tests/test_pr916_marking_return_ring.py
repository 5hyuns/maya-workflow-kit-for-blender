"""#916: the Submenu Return Ring option's ring is small and bold (radius 15 px, line 3 px), its rest trigger is 24 px
from the centre the submenu opened from, and that menu's buttons are drawn while the pointer is inside the trigger.
With the option off the menus draw and behave as before: the centre circle and a hidden mark's route dots keep their
sizes and their 1.5 px line, the menu shows 0.15 s after the press also when the pointer left the centre before
that, a submenu opens after a rest and where the pointer is, and a stroke that keeps moving goes over a radial
submenu item to the list beyond it, with the option on too. Engine and drawing code, no GPU (the line, arc and
menu drawing calls are recorded)."""

import contextlib
import math
from importlib import import_module

import kit

draw = import_module(kit.MODULE + ".marking.draw")
engine = import_module(kit.MODULE + ".marking.engine")
mm = import_module(kit.MODULE + ".marking.menus")

B = (0.0, 0.0, 1400.0, 1200.0)
O = (700.0, 600.0)
SUB = (700.0, 660.0)          # where the rest on Merge/Collapse Edges opens its submenu: 60 px above the press point
INSIDE = (700.0, 577.0)       # 23 px under the press point: inside the 24 px trigger
OUTSIDE = (700.0, 570.0)      # 30 px under it: outside the trigger


def measure(text):
    return 7.0 * len(text)


def _params(quick=False, guides=False):
    p = engine.Params()
    p.quick_gestures, p.submenu_guides = quick, guides
    return p


def _in_submenu(guides, at, params=None, k=1.0):
    """Shift+RMB edge menu, Merge/Collapse Edges opened by a rest above the press point, the pointer then ``at``."""
    p = params or _params(guides=guides)
    s = engine.Session(mm.SHIFT_EDGE, (O[0] * k, O[1] * k), 0.0, measure, p, None,
                       tuple(v * k for v in B))
    s.move(SUB[0] * k, SUB[1] * k, 0.2)
    s.tick(0.31)
    assert len(s.stack) == 2 and s.stack[1][1] == (SUB[0] * k, SUB[1] * k), s.stack[-1][1]
    s.move(at[0] * k, at[1] * k, 0.35)
    assert len(s.stack) == 2 and s.hover[0].label == "Target Weld Tool", "still in the submenu, its south item"
    return s


@contextlib.contextmanager
def _recorded():
    """The drawing calls of ``draw_session`` recorded instead of drawn: circles (centre x, centre y, radius, segments,
    line width, colour), other lines (points, width), arcs (centre, radius) and the menus drawn (layout, centre,
    hovered item)."""
    rec = {"circles": [], "lines": [], "arcs": [], "menus": [], "order": []}

    def line(pts, color, width=1.0):
        n = len(pts) - 1
        if n >= 12 and pts[0] == pts[-1]:
            cx = sum(p[0] for p in pts[:-1]) / n
            cy = sum(p[1] for p in pts[:-1]) / n
            rec["circles"].append((round(cx, 3), round(cy, 3), round(pts[0][0] - cx, 3), n, width, color))
            rec["order"].append(("circle", round(pts[0][0] - cx, 3)))
        else:
            rec["lines"].append(([tuple(p) for p in pts], width))
            rec["order"].append(("line", [tuple(p) for p in pts]))

    def menu(lay, cx, cy, hover):
        rec["menus"].append((lay, (cx, cy), hover[0]))
        rec["order"].append(("menu", (cx, cy)))

    def arc(cx, cy, r, progress, color, segments=48):
        rec["arcs"].append((cx, cy, r))
        rec["order"].append(("arc", r))

    fakes = {"_line": line,
             "_arc": arc, "_draw_layout": menu,
             "_quad": lambda: None, "_rect": lambda *a, **k: None, "_outline": lambda *a, **k: None,
             "_text": lambda *a, **k: None, "ui_scale": lambda: 1.0}
    saved = {name: getattr(draw, name) for name in fakes}
    try:
        for name, fake in fakes.items():
            setattr(draw, name, fake)
        yield rec
    finally:
        for name, value in saved.items():
            setattr(draw, name, value)


def _draw(s, now):
    with _recorded() as rec:
        draw.draw_session(s, now)
    return rec


def _sizes(circles):
    return [c[:5] for c in circles]


# --- option off: as before --------------------------------------------------------------------------------------

def test_option_off_centre_circle_and_no_ring():
    s = _in_submenu(False, INSIDE)
    rec = _draw(s, 0.36)
    assert _sizes(rec["circles"]) == [(700.0, 660.0, 12.0, 24, 1.5)], rec["circles"]
    assert rec["arcs"] == []
    assert [(m[1], m[2].label) for m in rec["menus"]] == [(SUB, "Target Weld Tool")], "only the submenu is drawn"
    assert rec["lines"] == [([SUB, INSIDE], 1.5)], rec["lines"]


def test_option_off_top_menu_centre_circle():
    s = engine.Session(mm.SHIFT_EDGE, O, 0.0, measure, _params(), None, B)
    s.move(O[0] + 30, O[1], 0.3)
    rec = _draw(s, 0.3)
    assert _sizes(rec["circles"]) == [(700.0, 600.0, 12.0, 24, 1.5)], rec["circles"]
    assert len(rec["menus"]) == 1 and rec["menus"][0][1] == O


def test_option_on_keeps_the_centre_circle():
    for at in (INSIDE, OUTSIDE):
        circles = _sizes(_draw(_in_submenu(True, at), 0.36)["circles"])
        assert (700.0, 660.0, 12.0, 24, 1.5) in circles and len(circles) == 2, circles


def test_route_dots_of_a_hidden_mark_keep_their_sizes():
    """Quick Gestures, a hidden mark that entered a submenu: a 3.5 px ring at each menu it passed and a 7 px one at
    the last name, a 1.5 px dot in each, a 5 px ring at the pointer, all with a 1.5 px line."""
    for guides in (False, True):
        s = engine.Session(mm.SHIFT_EDGE, O, 0.0, measure, _params(quick=True, guides=guides), None, B)
        u = engine._UNIT["NE"]
        for i in range(1, 8):
            s.move(O[0] + u[0] * 9 * i, O[1] + u[1] * 9 * i, 0.01 * i)
        assert len(s.stack) == 2 and not s.visible(0.08)
        rec = _draw(s, 0.08)
        assert rec["menus"] == [], "hidden: no menu"
        got = [(c[2], c[3], c[4]) for c in rec["circles"]]
        assert got[-1] == (5.0, 20, 1.5), got
        dots = got[:-1]
        assert len(dots) >= 4 and len(dots) % 2 == 0, got
        assert dots[1::2] == [(1.5, 12, 1.5)] * (len(dots) // 2), got
        assert dots[0:-2:2] == [(3.5, 20, 1.5)] * (len(dots) // 2 - 1) and dots[-2] == (7.0, 20, 1.5), got
        assert [w for _p, w in rec["lines"]] == [4.0, 2.0], rec["lines"]


def test_option_off_rest_inside_the_ring_changes_nothing():
    s = _in_submenu(False, INSIDE)
    assert s.tick(2.0) is False and s.dwell_progress(2.0) is None and len(s.stack) == 2
    s.move(*INSIDE, 2.5)
    assert len(s.stack) == 2
    res = s.release(*INSIDE, 2.6)
    assert res[0] == "RUN" and res[1].label == "Target Weld Tool", res


def test_the_menu_shows_after_the_press_delay_also_when_the_pointer_left_first():
    """The pointer leaves the centre before the menu is drawn and stays held: the menu shows 0.15 s after the press
    and stays, at any pointer speed."""
    assert engine.Params.show_delay == 0.15 and engine.Params.open_dwell == 0.1
    for guides in (False, True):
        s = engine.Session(mm.SHIFT_EDGE, O, 0.0, measure, _params(guides=guides), None, B)
        s.move(O[0] - 20, O[1] - 30, 0.03)
        s.move(O[0] - 70, O[1] - 110, 0.06)                 # far outside the ring, 3,000 px a second
        assert not s.visible(0.14)
        assert s.visible(0.16), "shown 0.15 s after the press"
        s.move(O[0] - 190, O[1] - 290, 0.2)                 # still as fast
        assert s.visible(0.2) and len(s.stack) == 1
        rec = _draw(s, 0.2)
        assert len(rec["menus"]) == 1 and rec["menus"][0][0] is s.stack[0][0], "the menu is drawn while it moves fast"


def test_a_fast_stroke_draws_the_open_submenu():
    """A fast move in an open submenu draws that submenu, not the menu it opened from."""
    for guides in (False, True):
        s = _in_submenu(guides, OUTSIDE)
        s.move(OUTSIDE[0] + 300, OUTSIDE[1], 0.36)          # 300 px in 0.01 s
        rec = _draw(s, 0.36)
        assert len(s.stack) == 2 and [m[0] for m in rec["menus"]] == [s.stack[1][0]], rec["menus"]


def test_a_rested_submenu_opens_where_the_pointer_is():
    for guides in (False, True):
        for at in ((700.0, 660.0), (700.0, 700.0), (700.0, 790.0)):     # 60, 100 and 190 px above the press point
            s = engine.Session(mm.SHIFT_EDGE, O, 0.0, measure, _params(guides=guides), None, B)
            s.move(*at, 0.2)
            assert len(s.stack) == 1, "not at once"
            s.tick(0.31)
            assert len(s.stack) == 2 and s.stack[1][1] == at, (at, s.stack[-1][1])


# --- option on: the ring ------------------------------------------------------------------------------------------

def test_ring_radius_and_width():
    s = _in_submenu(True, OUTSIDE)
    rec = _draw(s, 0.36)
    assert _sizes(rec["circles"]) == [(700.0, 600.0, 15.0, 32, 3.0), (700.0, 660.0, 12.0, 24, 1.5)], rec["circles"]
    assert rec["circles"][0][5] == draw.LINE and rec["arcs"] == []
    assert ([O, SUB], 1.5) in rec["lines"], "the line back to the centre it opened from"


def test_ring_while_resting():
    s = _in_submenu(True, INSIDE)
    rec = _draw(s, 0.5)
    assert rec["circles"][0][:5] == (700.0, 600.0, 15.0, 32, 3.0) and rec["circles"][0][5] == draw.RETURN
    assert rec["arcs"] == [(700.0, 600.0, 18.0)], rec["arcs"]


def test_ring_and_trigger_follow_the_interface_scale():
    p = _params(guides=True).scaled(2.0)
    assert p.anchor_r == 48.0 and p.dead == 24.0
    s = _in_submenu(True, OUTSIDE, params=p, k=2.0)
    rec = _draw(s, 0.36)
    assert _sizes(rec["circles"]) == [(1400.0, 1200.0, 30.0, 32, 3.0), (1400.0, 1320.0, 24.0, 24, 1.5)], rec["circles"]


def test_trigger_radius_is_24():
    assert engine.Params.anchor_r == 24.0
    s = _in_submenu(True, INSIDE)                       # 23 px: the rest counts
    assert s._dwell is not None and s.tick(0.6) is True and len(s.stack) == 2
    assert s.tick(1.06) is True and len(s.stack) == 1, "0.7 s of rest goes back"
    s = _in_submenu(True, OUTSIDE)                      # 30 px: no rest, however long
    assert s._dwell is None and s.dwell_progress(0.4) is None
    assert s.tick(3.0) is False and len(s.stack) == 2
    s.move(*OUTSIDE, 3.5)
    assert len(s.stack) == 2 and s._dwell is None
    s = _in_submenu(True, (700.0, 575.0))               # 25 px: just outside
    assert s._dwell is None
    s = _in_submenu(True, (700.0, 576.0))               # 24 px: on it
    assert s._dwell is not None


def test_parent_buttons_show_only_inside_the_ring():
    s = _in_submenu(True, INSIDE)
    parent, sub = s.stack[0][0], s.stack[1][0]
    rec = _draw(s, 0.36)
    assert [(m[0], m[1]) for m in rec["menus"]] == [(parent, O), (sub, SUB)], "the parent's buttons, under the submenu"
    assert rec["menus"][0][2] is None, "none of them highlighted"
    assert rec["menus"][1][2].label == "Target Weld Tool", "picking stays with the submenu"
    for at in ((700.0, 576.0), (712.0, 594.0), (688.0, 594.0)):          # 24, 13.4 and 13.4 px from the centre
        s = _in_submenu(True, at)
        assert [m[0] for m in _draw(s, 0.36)["menus"]] == [s.stack[0][0], s.stack[1][0]], at
    for at in ((700.0, 575.0), OUTSIDE, (700.0, 560.0)):                 # 25, 30 and 40 px
        s = _in_submenu(True, at)
        assert [m[0] for m in _draw(s, 0.36)["menus"]] == [s.stack[1][0]], at
    s = _in_submenu(True, INSIDE)
    res = s.release(*INSIDE, 0.4)
    assert res[0] == "RUN" and res[1].label == "Target Weld Tool", "a release there runs the submenu's item"


def test_parent_buttons_are_drawn_first():
    """Inside the ring the parent's buttons are drawn before everything else, so the ring, the arc of the rest, the
    line between the two centres, the submenu's centre circle, the line to the pointer and the submenu's buttons
    all stay on top of them."""
    rec = _draw(_in_submenu(True, INSIDE), 0.5)
    assert rec["order"] == [("menu", O), ("line", [O, SUB]), ("circle", 15.0), ("arc", 18.0), ("circle", 12.0),
                            ("line", [SUB, INSIDE]), ("menu", SUB)], rec["order"]
    rec = _draw(_in_submenu(True, OUTSIDE), 0.36)       # outside the ring: as before, nothing of the parent
    assert rec["order"] == [("line", [O, SUB]), ("circle", 15.0), ("circle", 12.0), ("line", [SUB, OUTSIDE]),
                            ("menu", SUB)], rec["order"]
    rec = _draw(_in_submenu(False, INSIDE), 0.36)       # option off
    assert rec["order"] == [("circle", 12.0), ("line", [SUB, INSIDE]), ("menu", SUB)], rec["order"]


def test_no_parent_buttons_on_the_top_menu_or_beside_a_list_submenu():
    s = engine.Session(mm.SHIFT_EDGE, O, 0.0, measure, _params(guides=True), None, B)
    s.move(O[0] + 5, O[1] + 5, 0.3)
    rec = _draw(s, 0.3)
    assert len(rec["menus"]) == 1 and len(rec["circles"]) == 1, "the top menu: no ring, one menu"
    assert draw._ring_parent(s) is None
    s = engine.Session(mm.RMB_MESH, O, 0.0, measure, _params(guides=True), None, B)
    lay = s.stack[0][0]
    paint = next(i for i in lay.items if i.label == "Paint")
    s.move(O[0] + (paint.rect[0] + paint.rect[2]) / 2, O[1] + (paint.rect[1] + paint.rect[3]) / 2, 0.5)
    assert len(s.stack) == 2 and s.openers[-1] is paint, "the Paint row's submenu is open beside it"
    s.pos = O                                           # the pointer as if at the press point
    rec = _draw(s, 0.5)
    assert [m[0] for m in rec["menus"]] == [s.stack[0][0], s.stack[1][0]], "the list and its submenu, once each"
    assert _sizes(rec["circles"]) == [(700.0, 600.0, 12.0, 24, 1.5)], "a list row's submenu has no ring"


# --- #387 with the option on and off -------------------------------------------------------------------------------

def _stroke(s, a, b, t, px=4.0, dt=0.016):
    n = max(1, int(math.hypot(b[0] - a[0], b[1] - a[1]) // px))
    for k in range(1, n + 1):
        t += dt
        s.move(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n, t)
        s.tick(t)
    return t


def test_a_moving_stroke_passes_over_to_faces_option_on_and_off():
    """Ctrl+RMB Convert Selection: a stroke down across the To Faces box (a radial submenu item) to To Shell in the
    list under it, slow (250 px a second) and fast (2,500 px a second): To Faces doesn't open on the way and To Shell runs."""
    for guides in (False, True):
        for px in (4.0, 40.0):
            s = engine.Session(mm.CTRL_CONVERT, O, 0.0, measure, _params(guides=guides), None, B)
            lay = s.stack[0][0]
            row = next(i for i in lay.items if i.label == "To Shell")
            shell = (O[0] + (row.rect[0] + row.rect[2]) / 2, O[1] + (row.rect[1] + row.rect[3]) / 2)
            box = (O[0], O[1] - 55.0)                       # the middle of the To Faces box, on the ring
            assert lay.radial["S"].label == "To Faces" and shell[1] < box[1] - 10
            t = _stroke(s, O, box, 0.2, px=px)
            assert len(s.stack) == 1 and s.hover[0].label == "To Faces", (guides, px, len(s.stack))
            t = _stroke(s, box, shell, t, px=px)
            assert len(s.stack) == 1 and s.hover[0].label == "To Shell", (guides, px, len(s.stack))
            res = s.release(*shell, t + 0.01)
            assert res[0] == "RUN" and res[1].label == "To Shell", (guides, px, res)
