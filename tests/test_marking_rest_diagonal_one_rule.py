"""Where a rest opens a radial submenu on the diagonals and next to them, in every marking menu that has a submenu
there (Ctrl+RMB Convert Selection, the tool menus, the UV menus, a submenu inside a submenu), with the button held and
after a click, at every UI scale. The diagonal line leads exactly to the corner of a diagonal box: SW, NE and NW open
there, SE does not, as in Maya. A little toward the horizontal all four open, a little toward the vertical none does;
a rest farther toward the vertical on the S / N box opens that one.
A stroke that never stops opens nothing on its way: it runs what lies where it ends (a list row), or nothing.
Engine only. GUI: tests/gui/gui_marking_rest_diagonal.py."""

import math
from importlib import import_module

import kit

engine = import_module(kit.MODULE + ".marking.engine")
mm = import_module(kit.MODULE + ".marking.menus")

O = (1000, 1000)
B = (0, 0, 2000, 2000)
WIDTH = {"To Edges": 47, "To Faces": 45, "To Vertices": 55, "To UVs": 37, "Shrink Selection": 85, "Grow Selection": 81,
         "Edge Ring Utilities": 97, "Edge Loop Utilities": 99}

SW, SE, NE, NW = "Edge Ring Utilities", "Edge Loop Utilities", "Grow Selection", "Shrink Selection"
# (x, y up) from the press -> the submenu a rest opens; whole pixels, as the mouse gives them
RESTS = {
    (-42, -42): SW, (-43, -42): SW, (-42, -43): None, (-44, -41): SW, (-41, -44): None, (-46, -39): SW,
    (-39, -46): "To Faces",
    (-71, -71): SW, (-72, -69): SW, (-69, -72): None, (-73, -68): SW, (-68, -73): None, (-77, -64): SW,
    (-64, -77): None,
    (42, -42): None, (43, -42): SE, (42, -43): None, (44, -41): SE, (41, -44): None, (46, -39): SE,
    (39, -46): "To Faces",
    (71, -71): None, (72, -69): SE, (69, -72): None, (73, -68): SE, (68, -73): None, (77, -64): SE, (64, -77): None,
    (42, 42): NE, (43, 42): NE, (42, 43): None, (44, 41): NE, (41, 44): None, (46, 39): NE, (39, 46): "To Edges",
    (71, 71): NE, (72, 69): NE, (69, 72): None, (73, 68): NE, (68, 73): None, (77, 64): NE, (64, 77): None,
    (-42, 42): NW, (-43, 42): NW, (-42, 43): None, (-44, 41): NW, (-41, 44): None, (-46, 39): NW,
    (-39, 46): "To Edges",
    (-71, 71): NW, (-72, 69): NW, (-69, 72): None, (-73, 68): NW, (-68, 73): None, (-77, 64): NW, (-64, 77): None,
}
# Strokes from the press to SW (or SE) and on to the other side, never stopping: (leg px, px a second, start in s
# after the press, rest at the end in s) -> the list row it runs, or None.
STROKES = {(100, v, t0, rest): "To Shell" for v in (300, 600, 1200, 2500) for t0 in (0.016, 0.5) for rest in (0.0, 0.4)}
STROKES.update({(leg, v, 0.5, rest): None for leg in (40, 60, 200) for v in (300, 1200) for rest in (0.0, 0.4)})
STROKES[(100, 2500, 0.016, 0.0)] = None
# Released before the menu is drawn. Maya runs nothing; the kit takes the stroke for a zig-zag mark (#586: a quick
# flick always runs its item).
OPEN = {(100, 2500, 0.016, 0.0): {"SW": "To Edge Ring and Split", "SE": "To Edge Loop and Duplicate"}}


def measure(text):
    return float(WIDTH.get(text, 6 * len(text)))


def _session(menu, scale=1.0):
    return engine.Session(menu, O, 0.0, measure, engine.Params().scaled(scale), None, B)


def _rest(s, dx, dy, t=0.5):
    """A stroke of ten moves from the menu centre to (dx, dy), then a rest: the submenu that opened, or None."""
    cx, cy = s.center
    depth = len(s.stack)
    for k in range(1, 11):
        t += 0.01
        s.move(cx + dx * k / 10, cy + dy * k / 10, t)
        s.tick(t)
        if len(s.stack) > depth:
            break       # a list row's own submenu, which opens as the pointer comes to it
    else:
        s.tick(t + 0.9)
    return s.via[-1].label if len(s.stack) > depth else None


def _menus():
    """[(name, menu)]: every marking menu and submenu with a submenu on a diagonal."""
    out, todo = [], [(n, m) for n, m in vars(mm).items() if isinstance(m, mm.MarkingMenu)]
    while todo:
        name, menu = todo.pop(0)
        if any(isinstance(menu.radial.get(k, (0, 0))[1], mm.Sub) for k in ("NE", "SE", "SW", "NW")):
            out.append((name, menu))
        todo += [(name + " > " + label, a) for label, a in menu.radial.values() if isinstance(a, mm.Sub)]
    return out


def test_convert_selection_opens_like_maya_on_and_beside_the_diagonals():
    got = {p: _rest(_session(mm.CTRL_CONVERT), *p) for p in RESTS}
    bad = {p: (got[p], want) for p, want in RESTS.items() if got[p] != want}
    assert not bad, bad


def test_the_same_after_a_click():
    bad = {}
    for p, want in RESTS.items():
        s = _session(mm.CTRL_CONVERT)
        assert s.release(*O, 0.1) is None and s.mode == "CLICK"
        got = _rest(s, *p)
        if got != want:
            bad[p] = (got, want)
    assert not bad, bad


def test_every_menu_with_a_submenu_on_a_diagonal():
    menus = _menus()
    names = [n for n, _m in menus]
    assert {"CTRL_CONVERT", "SHIFT_VERTEX", "OPT_MOVE", "OPT_MOVE > Axis", "UV_CONVERT"} <= set(names), names
    sign = {"NE": (1, 1), "SE": (1, -1), "SW": (-1, -1), "NW": (-1, 1)}
    bad, seen = [], set()
    for name, menu in menus:
        for scale in (1.0, 1.25, 1.5, 2.0):
            for key, (sx, sy) in sign.items():
                label, action = menu.radial.get(key, (None, None))
                if not isinstance(action, mm.Sub):
                    continue
                for n in (52, 64, 76, 150):
                    n = round(n * scale)
                    for (x, y), opens in (((n, n), key != "SE"), ((n + 4, n - 4), True), ((n - 4, n + 4), False)):
                        s = _session(menu, scale)
                        s.move(O[0] + sx * x, O[1] + sy * y, 0.5)
                        if s.hover[0] is not s.layout.radial[key]:
                            continue        # on a wide box or a list row beside the diagonal
                        seen.add((name, key, x == y))
                        got = _rest(_session(menu, scale), sx * x, sy * y)
                        if (got == label) != opens:
                            bad.append((name, scale, key, (sx * x, sy * y), got))
    assert not bad, (len(bad), bad[:10])
    missing = [(name, key) for name, menu in menus for key in sign
               if isinstance(menu.radial.get(key, (0, 0))[1], mm.Sub) and (name, key, True) not in seen]
    assert not missing, missing


def test_a_submenu_inside_a_submenu():
    s = _session(mm.OPT_MOVE)
    assert _rest(s, -60, -60) == "Axis" and s.center == (940, 940)
    assert _rest(s, -60, -60, 2.0) == "Custom" and s.center == (880, 880)


def _stroke(way, leg, speed, start, rest):
    s = _session(mm.CTRL_CONVERT)
    side = -1 if way == "SW" else 1

    def at(d):
        across = min(d, leg) - max(0.0, d - leg)
        return O[0] + round(side * across * math.sqrt(0.5)), O[1] - round(d * math.sqrt(0.5))
    length, t = 2.0 * leg / speed, 0.0
    while t < length:
        t = min(t + 0.008, length)
        s.move(*at(speed * t), start + t)
        s.tick(start + t)
        assert len(s.stack) == 1, "nothing opens on the way"
    for k in range(int(rest / 0.02)):
        s.tick(start + length + 0.02 * (k + 1))
    res = s.release(*at(2.0 * leg), start + length + rest + 0.002)
    return res[1].label if res is not None and res[0] == "RUN" else None


def test_a_stroke_that_never_stops_runs_what_lies_where_it_ends():
    bad = []
    for key, want in STROKES.items():
        for way in ("SW", "SE"):
            got = _stroke(way, *key)
            expected = OPEN[key][way] if key in OPEN else want
            if got != expected:
                bad.append((way, key, got, expected))
    assert not bad, bad
    assert len(OPEN) == 1 and all(STROKES[k] is None for k in OPEN)
