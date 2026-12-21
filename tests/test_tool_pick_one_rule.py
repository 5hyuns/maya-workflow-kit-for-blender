"""Picking a 3D View tool does the same from its key, a menu, the last-tool key and a Tool Box button, like Maya: the
extrude manipulator goes away, a pivot edit left on ends and the channels picked for a middle drag are let go."""

from contextlib import contextmanager
from importlib import import_module

import bpy

import kit

marking = import_module(kit.MODULE + ".marking")
extrude = import_module(kit.MODULE + ".operators.extrude")
hold = import_module(kit.MODULE + ".operators.hold")
channel_box = import_module(kit.MODULE + ".ui.channel_box")
toolbox = import_module(kit.MODULE + ".ui.toolbox")

KEYS = {b.tool: b for b in marking.TOOL_BINDINGS}


@contextmanager
def _view():
    window = bpy.context.window_manager.windows[0]
    area = next(a for a in window.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with bpy.context.temp_override(window=window, area=area, region=region):
        yield area


def by_key(tool):
    KEYS[tool]().tap(bpy.context)


def by_menu(tool):
    assert bpy.ops.allset.menu_tool(tool=tool, space_type='VIEW_3D') == {'FINISHED'}


def by_button(tool):
    from bl_ui import space_toolsystem_common as common
    with bpy.context.temp_override(**{toolbox.TOOLBAR_MEMBER: bpy.context.area.spaces.active}):
        common.activate_by_id(bpy.context, 'VIEW_3D', tool)


ROUTES = {"key": by_key, "menu": by_menu, "button": by_button}


def _tool():
    return bpy.context.workspace.tools.from_space_view3d_mode(bpy.context.mode, create=False).idname


def _extruded_cube():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    bpy.ops.mesh.primitive_cube_add()
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.context.scene.tool_settings.mesh_select_mode = (False, False, True)
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.wm.tool_set_by_id(name="builtin.move", space_type='VIEW_3D')
    assert bpy.ops.allset.extrude() == {'FINISHED'}
    record = extrude.active(bpy.context)[1]
    assert record is not None and not record.dismissed
    return record


def test_every_route_puts_the_extrude_manipulator_away():
    with _view():
        for route, pick in ROUTES.items():
            for tool in ("builtin.move", "builtin.rotate", "builtin.select_box"):      # Move is the active one
                _extruded_cube()
                pick(tool)
                assert extrude.active(bpy.context)[1].dismissed, (route, tool)
                assert _tool() == tool, (route, tool, _tool())


def test_every_route_ends_a_pivot_edit_and_the_channel_drag():
    ended = []
    real = hold.end_pivot_edit, channel_box.disarm_slider
    hold.end_pivot_edit = lambda _context: ended.append("pivot")
    channel_box.disarm_slider = lambda: ended.append("channels")
    try:
        with _view():
            for route, pick in ROUTES.items():
                ended.clear()
                pick("builtin.rotate")
                assert sorted(ended) == ["channels", "pivot"], (route, ended)
    finally:
        hold.end_pivot_edit, channel_box.disarm_slider = real


def test_a_tool_set_by_a_command_keeps_the_extrude_manipulator():
    with _view():
        record = _extruded_cube()
        bpy.ops.wm.tool_set_by_id(name="builtin.move", space_type='VIEW_3D')
        assert not record.dismissed
