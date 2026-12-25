"""Display results like Maya: Isolate Select keeps its view set when the selection changes afterwards (cleared, or
another object picked by the script command select); a display layer's V / P: V off hides the members (Show > All
does not bring them back), P off hides them only while playing; Display > Grid hides or shows the grid of every view
at once and keeps each view's own Show > Grid (a view whose own grid is off stays without one)."""
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
dag = import_module(kit.MODULE + ".operators.dag")
display_layers = import_module(kit.MODULE + ".ui.display_layers")


def _scene():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    out = []
    for name, x in (("pCube1", 0.0), ("pSphere1", 3.0)):
        me = bpy.data.meshes.new(name)
        ob = bpy.data.objects.new(name, me)
        ob.location.x = x
        bpy.context.scene.collection.objects.link(ob)
        out.append(ob)
    bpy.context.view_layer.update()
    return out


def _view3d():
    win = bpy.context.window_manager.windows[0]
    for area in win.screen.areas:
        if area.type == 'VIEW_3D':
            region = next(r for r in area.regions if r.type == 'WINDOW')
            return win, area, region
    raise kit.Skip("no 3D View in the factory screen")


def _shown(space):
    return sorted(o.name for o in bpy.context.scene.objects if o.local_view_get(space))


def _isolate(win, area, region):
    with bpy.context.temp_override(window=win, area=area, region=region, space_data=area.spaces.active):
        return bpy.ops.allset.isolate()


def test_isolate_keeps_its_set_when_the_selection_changes():
    cube, sphere = _scene()
    win, area, region = _view3d()
    space = area.spaces.active
    dag.set_picked(bpy.context, [cube])
    result = _isolate(win, area, region)
    if space.local_view is None:
        raise kit.Skip(f"no local view in the background ({result})")
    try:
        assert _shown(space) == ["pCube1"], _shown(space)
        dag.set_picked(bpy.context, [])                       # select nothing: pCube1 stays shown
        assert space.local_view is not None and _shown(space) == ["pCube1"], _shown(space)
        cmds.select("pSphere1")                               # another object picked: the view set does not grow
        assert [o.name for o in bpy.context.selected_objects] == ["pSphere1"]
        assert space.local_view is not None and _shown(space) == ["pCube1"], _shown(space)
        cmds.select("pCube1", "pSphere1")
        assert _shown(space) == ["pCube1"], _shown(space)
    finally:
        if space.local_view is not None:
            _isolate(win, area, region)
    assert space.local_view is None


def _layer_with(ob):
    coll = display_layers.new_layer(bpy.context.scene, objects=[ob])
    return coll, coll.allset_layer


def test_layer_v_off_hides_and_show_all_keeps_it_hidden():
    cube, sphere = _scene()
    coll, st = _layer_with(cube)
    vl = bpy.context.view_layer
    assert cube.visible_get(view_layer=vl)
    st.visible = False
    assert not cube.visible_get(view_layer=vl)
    assert not cube.hide_viewport, "V never writes the member's own Visibility"
    cmds.select("pCube1")                                     # the script command still picks it
    assert cmds.ls(sl=True) == ["pCube1"], cmds.ls(sl=True)
    cmds.select(clear=True)
    win, area, region = _view3d()
    with bpy.context.temp_override(window=win, area=area, region=region):
        bpy.ops.allset.visibility(action='SHOW_ALL')
    assert not cube.visible_get(view_layer=vl), "Show > All leaves a member of a V-off layer hidden"
    assert sphere.visible_get(view_layer=vl)
    st.visible = True
    assert cube.visible_get(view_layer=vl)


def test_layer_p_off_hides_only_while_playing():
    cube, sphere = _scene()
    coll, st = _layer_with(cube)
    vl = bpy.context.view_layer
    st.playback = False
    assert cube.visible_get(view_layer=vl), "P off: shown while not playing"
    display_layers.on_playback_pre(bpy.context.scene)
    try:
        assert not cube.visible_get(view_layer=vl), "P off: hidden while playing"
        assert sphere.visible_get(view_layer=vl)
    finally:
        display_layers.on_playback_post(bpy.context.scene)
    assert cube.visible_get(view_layer=vl)


# --- Display > Grid and the view's own Show > Grid ---------------------------------------------------------------

grid = import_module(kit.MODULE + ".ui.maya_grid")
menu_map = import_module(kit.MODULE + ".ui.menu_map")
modal = import_module(kit.MODULE + ".marking.modal")


def _two_views():
    """The factory 3D View split in two: (window, [(area, region), ...]), both with the Maya grid on."""
    win, area, region = _view3d()
    views = [a for a in win.screen.areas if a.type == 'VIEW_3D']
    if len(views) < 2:
        with bpy.context.temp_override(window=win, screen=win.screen, area=area, region=region):
            bpy.ops.screen.area_split(direction='VERTICAL', factor=0.5)
        views = [a for a in win.screen.areas if a.type == 'VIEW_3D']
    if len(views) < 2:
        raise kit.Skip("the 3D View could not be split in the background")
    for s in grid.all_views():
        grid.set_grid(s, True)
    return win, [(a, next(r for r in a.regions if r.type == 'WINDOW')) for a in views]


def _display_grid(win, area, region):
    with bpy.context.temp_override(window=win, area=area, region=region):
        modal.run_action(bpy.context, menu_map.MAP["Display/Grid"], path="Display/Grid")


def _panel_grid(win, area, region):
    with bpy.context.temp_override(window=win, area=area, region=region, space_data=area.spaces.active):
        assert bpy.ops.allset.panel_set(key='GRID') == {'FINISHED'}


def _state(views):
    return [(grid.visible(a.spaces.active), grid.panel_on(a.spaces.active)) for a, _r in views]


def test_display_grid_hides_and_shows_every_view():
    win, views = _two_views()
    a, b = views
    _display_grid(win, *a)
    assert _state(views) == [(False, True), (False, True)], _state(views)     # every view, each Show > Grid kept
    _display_grid(win, *a)
    assert _state(views) == [(True, True), (True, True)], _state(views)


def test_display_grid_keeps_a_view_whose_own_grid_is_off():
    win, views = _two_views()
    a, b = views
    _panel_grid(win, *b)                                   # Show > Grid off in the second view only
    assert _state(views) == [(True, True), (False, False)], _state(views)
    _display_grid(win, *a)
    assert _state(views) == [(False, True), (False, False)], _state(views)
    _display_grid(win, *a)                                 # back on where the view's own grid is on
    assert _state(views) == [(True, True), (False, False)], _state(views)


def test_show_grid_while_display_grid_is_off():
    win, views = _two_views()
    a, b = views
    _display_grid(win, *a)
    _panel_grid(win, *b)                                   # the view's own grid off: still hidden, unchecked
    assert _state(views) == [(False, True), (False, False)], _state(views)
    _panel_grid(win, *b)                                   # checked again, still hidden by Display > Grid
    assert _state(views) == [(False, True), (False, True)], _state(views)
    _display_grid(win, *a)
    assert _state(views) == [(True, True), (True, True)], _state(views)

