"""#714: under a theme whose Face Orientation front colour is not transparent, the Maya layout's 3D Views start with
Two Sided Lighting on (no Face Orientation overlay), so materials keep their colours; under Blender's own themes they
start with it off (#687). Lighting > Two Sided Lighting still turns it off on request."""

import os
from importlib import import_module

import bpy

import kit

app_template = import_module(kit.MODULE + ".app_template")
switch = import_module(kit.MODULE + ".switch")
state = import_module(kit.MODULE + ".ui.panel_state")
two_sided = import_module(kit.MODULE + ".ui.two_sided")

TEMPLATE = os.path.join(app_template.SOURCE_DIR, "startup.blend")


def _theme():
    return bpy.context.preferences.themes[0].view_3d


def _views(maya):
    return [sp for ws in bpy.data.workspaces if switch.is_maya_workspace(ws) == maya for sc in ws.screens
            for a in sc.areas for sp in a.spaces if sp.type == 'VIEW_3D']


def _open_template():
    bpy.ops.wm.open_mainfile(filepath=TEMPLATE)
    views = _views(True)
    assert views, "the template file has no Maya layout 3D Views"
    return views


def _with_front(alpha, fn):
    th = _theme()
    old = tuple(th.face_front)
    th.face_front = (*old[:3], alpha)
    try:
        fn()
    finally:
        th.face_front = old
        bpy.ops.wm.read_homefile()


def test_clear_front_keeps_two_sided_off():
    def check():
        assert not two_sided.front_tinted()
        views = _open_template()
        on = [sp for sp in views if not sp.overlay.show_face_orientation]
        assert not on, f"{len(on)} of {len(views)} views lost Two Sided Lighting off under a clear front colour"
    _with_front(0.0, check)


def test_tinted_front_starts_two_sided_on():
    def check():
        assert two_sided.front_tinted()
        views = _open_template()
        tinted = [sp for sp in views if sp.overlay.show_face_orientation]
        assert not tinted, f"{len(tinted)} of {len(views)} views would paint every front face the theme colour"
    _with_front(0.8, check)


def test_other_workspaces_left_alone():
    def check():
        bpy.ops.wm.read_homefile()
        views = _views(False)
        assert views
        for sp in views:
            sp.overlay.show_face_orientation = True
        assert two_sided.fit_file() == 0
        assert all(sp.overlay.show_face_orientation for sp in views)
    _with_front(0.8, check)


def test_menu_still_turns_two_sided_off():
    def check():
        space = _open_template()[0]
        ctx = type("C", (), {"space_data": space, "scene": bpy.context.scene, "region_data": space.region_3d,
                             "active_object": None, "object": None})()
        assert state.state(ctx, "TWO_SIDED") is True
        state.apply(ctx, "TWO_SIDED")
        assert state.state(ctx, "TWO_SIDED") is False
    _with_front(0.8, check)
