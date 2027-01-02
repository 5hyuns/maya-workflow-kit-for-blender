"""With the mouse over the Tool Box, "is it hidden" is asked of the main 3D View: the Tool Box is a 3D View that draws
no object type, so every object counted as hidden there and Object/Component, the component keys and the visibility
keys did nothing (#1048)."""

from importlib import import_module

import bpy

import kit


def m(name):
    return import_module(f"{kit.MODULE}.{name}")


def _views():
    """(main 3D View, Tool Box) areas of the screen; the second made from another editor."""
    screen = bpy.context.window_manager.windows[0].screen
    areas = sorted(screen.areas, key=lambda a: a.width * a.height)
    main = next(a for a in reversed(areas) if a.type == 'VIEW_3D')
    box = next(a for a in areas if a != main)
    box.type = 'VIEW_3D'
    space = box.spaces.active
    space.show_region_toolbar, space.show_region_header, space.show_region_ui = True, False, False
    for name in dir(space):
        if name.startswith("show_object_viewport_"):
            setattr(space, name, False)
    assert m("ui.toolbox_column").is_toolbox(space) and not m("ui.toolbox_column").is_toolbox(main.spaces.active)
    return main, box


def _over(area):
    window = bpy.context.window_manager.windows[0]
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return bpy.context.temp_override(window=window, screen=window.screen, area=area, region=region)


def _scene():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for name in ("box2", "box1"):
        bpy.ops.mesh.primitive_cube_add(size=1)
        bpy.context.object.name = name


def _hidden():
    return [bpy.data.objects[n].hide_viewport for n in ("box1", "box2")]


def _result(area, run):
    _scene()
    with _over(area):
        res = run()
        mode = bpy.context.mode
    return sorted(res), mode, _hidden()


def _twice(first, second):
    def run():
        first()
        return second()
    return run


def test_commands_over_the_tool_box():
    main, box = _views()
    vis = bpy.ops.allset.visibility
    cases = {
        "F8": (bpy.ops.allset.toggle_sel_mode, 'EDIT_MESH', [False, False]),
        "F9": (lambda: bpy.ops.allset.component_mode(type='VERT'), 'EDIT_MESH', [False, False]),
        "H": (lambda: vis(action='TOGGLE'), 'OBJECT', [True, False]),
        "H H": (_twice(lambda: vis(action='TOGGLE'), lambda: vis(action='TOGGLE')), 'OBJECT', [False, False]),
        "Ctrl+H": (lambda: vis(action='HIDE'), 'OBJECT', [True, False]),
        "Alt+H": (lambda: vis(action='HIDE_UNSELECTED'), 'OBJECT', [False, True]),
        "Ctrl+H Ctrl+Shift+H": (_twice(lambda: vis(action='HIDE'), lambda: vis(action='SHOW_LAST')), 'OBJECT',
                                [False, False]),
    }
    for name, (run, mode, hidden) in cases.items():
        for place, area in (("3D View", main), ("Tool Box", box)):
            got = _result(area, run)
            assert got == (['FINISHED'], mode, hidden), (name, place, got)


def test_the_selection_over_the_tool_box():
    """Duplicate and Group take what is selected in the main 3D View (the Tool Box shows no selected object): Duplicate
    cleared the selection there and Group made an empty group."""
    main, box = _views()
    for place, area in (("3D View", main), ("Tool Box", box)):
        res, _mode, _hidden_now = _result(area, bpy.ops.allset.duplicate)
        names = {ob.name for ob in bpy.data.objects}
        assert res == ['FINISHED'] and len(names) == 3 and {"box1", "box2"} < names, (place, res, names)
        assert [ob.name for ob in bpy.context.view_layer.objects.selected] == sorted(names - {"box1", "box2"}), place
        res, _mode, _hidden_now = _result(area, bpy.ops.allset.group)
        one, two = bpy.data.objects["box1"], bpy.data.objects["box2"]
        assert res == ['FINISHED'] and one.parent is not None and two.parent is None, (place, res, one.parent)


def test_a_hidden_object_is_hidden_over_the_tool_box():
    main, box = _views()
    hidden = m("operators.maya_errors").is_hidden
    _scene()
    ob = bpy.data.objects["box1"]
    for off, want in ((False, False), (True, True)):
        ob.hide_viewport = off
        for area in (main, box):
            with _over(area):
                assert hidden(ob) is want, (off, area.type, area.width)
    ob.hide_viewport = False
    main.spaces.active.show_object_viewport_mesh = False        # Show > Polygons off in the main view
    try:
        for area in (main, box):
            with _over(area):
                assert hidden(ob) is True, area.width
    finally:
        main.spaces.active.show_object_viewport_mesh = True
