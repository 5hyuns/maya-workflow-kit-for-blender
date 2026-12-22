"""The Cut brush cuts on Cut UVs' line: a stroke that closes off part of a shell together with an earlier seam (whose
UVs were never split) splits that seam too, and the shell becomes two, like Cut UVs on the same edges."""

from test_uv_cut_one_rule import CUTS, N, WHOLE, _grids, _line, _state


def test_every_cut_completes_a_seam_whose_uvs_were_never_split():
    for name, cut in CUTS.items():
        if name == "Split":
            continue                # Split UVs splits only the edges it is given
        ob, = _grids()
        for e in _line(ob, -1.0, 0.0):
            e.seam = True
        cut(ob, _line(ob, 0.0, 1.0))
        assert _state(ob) == (WHOLE + N + 1, 2, N), (name, _state(ob))


def test_a_brush_cut_in_two_strokes_is_the_same_cut():
    for name in ("Cut brush", "Cut brush, closed"):
        ob, = _grids()
        CUTS[name](ob, _line(ob, -1.0, 0.0))
        CUTS[name](ob, _line(ob, 0.0, 1.0))
        assert _state(ob) == (WHOLE + N + 1, 2, N), (name, _state(ob))
