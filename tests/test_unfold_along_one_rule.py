"""Unfold Along U / V, one owner (uv_toolkit_ops.unfold_along) for the UV Toolkit button, the UV marking menu and the
hotkey command: Along U keeps every V exactly and solves only U (not plain Unfold's U, which moves V too); Along V
keeps every U exactly."""
from importlib import import_module

import bpy

import kit
from test_issue557_unfold_along import _grid, _select_faces, _uvs

menus = import_module(kit.MODULE + ".marking.menus")
modal = import_module(kit.MODULE + ".marking.modal")
hotkey_kit = import_module(kit.MODULE + ".keymap.hotkey_kit")

ROWS = (0.0, 0.08, 0.45, 0.62, 1.0)
SHIFT = {1: 0.03, 2: -0.02, 3: 0.04}


def _plane():
    """A flat 4 x 4 grid, UV rows at uneven V, inner columns' U moved a little; every face selected."""
    ob = _grid("pPlane1", 1.0, 1.0, 4, 4,
               lambda x, y: (x + SHIFT.get(round(x * 4), 0.0) * (1 + round(y * 4)) / 5, ROWS[round(y * 4)]))
    _select_faces(ob)
    return ob


def _hotkey(name):
    row = next(r for r in hotkey_kit.COMMANDS if r[0] == name)
    return lambda: bpy.ops.allset.uv_unfold_along(**row[4])


def _entries(axis):
    where = "NW" if axis == 'U' else "SW"
    action = menus._UNFOLD.radial[where][1]
    return {
        "UV Toolkit Unfold Along": lambda: bpy.ops.allset.uv_unfold_along(axis=axis),
        "UV marking menu Unfold Along": lambda: modal.run_action(bpy.context, action),
        "hotkey UVToolkitUnfoldAlong": _hotkey(f"UVToolkitUnfoldAlong{axis}"),
    }


def _run_all(axis):
    got = {}
    for name, run in _entries(axis).items():
        ob = _plane()
        before = _uvs(ob)
        assert run() & {'FINISHED'}, name
        got[name] = (before, _uvs(ob))
    return got


def test_along_u_keeps_every_v_and_moves_u():
    got = _run_all('U')
    results = []
    for name, (before, after) in got.items():
        assert all(after[i][1] == before[i][1] for i in after), (name, "V moved")
        assert max(abs(after[i][0] - before[i][0]) for i in after) > 1e-3, (name, "U did not move")
        results.append(after)
    first = results[0]
    for name, after in zip(got, results):
        assert all(abs(after[i][0] - first[i][0]) < 1e-9 for i in after), (name, "entries differ")


def test_along_v_keeps_every_u():
    got = _run_all('V')
    for name, (before, after) in got.items():
        assert all(after[i][0] == before[i][0] for i in after), (name, "U moved")
        assert max(abs(after[i][1] - before[i][1]) for i in after) > 1e-3, (name, "V did not move")


def test_along_u_is_not_plain_unfolds_u():
    ob = _plane()
    assert bpy.ops.allset.uv_unfold_along(axis='U') == {'FINISHED'}
    along = _uvs(ob)
    ob = _plane()
    before = _uvs(ob)
    assert bpy.ops.allset.uv_unfold() == {'FINISHED'}
    plain = _uvs(ob)
    assert max(abs(plain[i][1] - before[i][1]) for i in plain) > 1e-4, "plain Unfold keeps V"
    assert max(abs(plain[i][0] - along[i][0]) for i in plain) > 1e-4, "Along U copied plain Unfold's U"
