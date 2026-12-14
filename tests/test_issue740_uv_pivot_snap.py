"""#740: snapping of the UV Editor's pivot edit (D / Insert), like Maya: X puts the pivot on the UV grid every 0.05
(the 0.1 lines and the halves between them) at any zoom, C (no pivot snapping in the UV Editor) keeps the tool and
the pivot edit, and the middle drag of the UV Move / Rotate / Scale tools is the kit's drag, which drags the
pivot while it is edited. GUI: tests/gui/gui_issue641_uv_pivot.py."""

from importlib import import_module

import kit

uv_grid = import_module(kit.MODULE + ".ui.uv_grid")


def _kmis(km, key, **mods):
    kc = kit.maya_kc()
    return [k for k in kc.keymaps[km].keymap_items if k.active and k.type == key and k.value == 'PRESS'
            and all(bool(getattr(k, m)) == bool(mods.get(m)) for m in ("shift", "ctrl", "alt"))]


def test_grid_snap_step_of_the_pivot():
    assert abs(uv_grid.snap_step() - 0.05) < 1e-12
    assert abs(uv_grid.FINE / uv_grid.snap_step() - 2) < 1e-12, "half of the drawn 0.1 lines"


def test_c_does_not_switch_the_uv_editor_tool():
    got = [(k.idname, getattr(k.properties, "name", "")) for k in _kmis("UV Editor", "C")]
    assert ("wm.tool_set_by_id", "builtin.cursor") not in got, got
    # the D / Insert pivot edit stays
    d = _kmis("UV Editor", "D")
    assert [k.idname for k in d] == ["allset.hold"] and d[0].properties.name == "uv_pivot", d


def test_middle_drag_is_the_kit_drag():
    for tool in ("Move", "Rotate", "Scale"):
        km = "Image Editor Tool: Uv, " + tool
        mm = [k for k in kit.maya_kc().keymaps[km].keymap_items if k.active and k.type == 'MIDDLEMOUSE'
              and not (k.shift or k.ctrl or k.alt)]
        assert [k.idname for k in mm] == ["allset.uv_manip_drag"], (km, [k.idname for k in mm])
