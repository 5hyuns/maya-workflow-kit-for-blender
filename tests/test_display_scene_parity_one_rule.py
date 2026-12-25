"""Display / scene commands give Maya's results, whichever entry runs them (the Display menu item, its key or the
script command reach one owner):

- Show Last Hidden (Ctrl+Shift+H) brings back what the last hide hid and leaves the selection as it is: the objects
  or joints that come back are not selected. After Hide > All it brings back everything, still with nothing selected.
- Show > All shows every object whose Visibility is off and keeps the "last hidden" set: an object hidden with Ctrl+H,
  shown by Show > All and hidden again through its Visibility comes back with Show Last Hidden. A display layer's V
  stays off.
- Ctrl+H on a joint hides it and the joints below it; its sibling branch stays; the hidden joint is deselected.
- Isolate Select with components: a cube vertex isolates its three faces, an edge the four faces using its two
  vertices, faces themselves; the isolated faces stay when the selection changes.
- Create > Locator and Create > Polygon Primitives > Cube from component mode: locator1 / pCube1 at the origin, the only
  selection, object mode.
- Playblast's picture is the view's size times Scale (Display Size From Window).
"""

from importlib import import_module

import bmesh
import bpy
from mathutils import Vector

import kit

joints = import_module(kit.MODULE + ".operators.joints")
iso = import_module(kit.MODULE + ".operators.isolate_parts")
playblast = import_module(kit.MODULE + ".operators.playblast")


def _clear():
    if bpy.context.active_object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for arm in list(bpy.data.armatures):
        bpy.data.armatures.remove(arm)


def _add(name, x=0.0):
    me = bpy.data.meshes.new(name)
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    ob.location.x = x
    return ob


def _select(*obs):
    for ob in bpy.context.view_layer.objects:
        if ob is not None:
            ob.select_set(False)
    for ob in obs:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = obs[0] if obs else None


def _vis(action, **kw):
    return bpy.ops.allset.visibility(action=action, **kw)


def _picked():
    return sorted(ob.name for ob in bpy.context.view_layer.objects if ob is not None and ob.select_get())


def test_show_last_hidden_keeps_the_selection():
    _clear()
    cube, sphere = _add("pCube1"), _add("pSphere1", 3.0)
    _select(cube)
    _vis('HIDE')
    assert cube.hide_viewport and _picked() == []
    _select(sphere)
    _vis('SHOW_LAST')
    assert not cube.hide_viewport
    assert _picked() == ["pSphere1"], "the object that comes back is not selected"
    _select(cube)
    _vis('HIDE')
    _vis('SHOW_LAST')                       # nothing selected: still nothing selected
    assert not cube.hide_viewport and _picked() == []


def test_hide_all_then_show_last_hidden():
    _clear()
    obs = [_add("pCube1"), _add("pSphere1", 3.0)]
    cam = bpy.data.objects.new("camera1", bpy.data.cameras.new("cameraShape1"))
    light = bpy.data.objects.new("pointLight1", bpy.data.lights.new("pointLightShape1", 'POINT'))
    loc = bpy.data.objects.new("locator1", None)
    for ob in (cam, light, loc):
        bpy.context.collection.objects.link(ob)
    obs += [cam, light, loc]
    _select(obs[1], cam)
    _vis('HIDE_ALL')
    assert all(ob.hide_viewport for ob in obs) and _picked() == []
    _vis('SHOW_LAST')
    assert not any(ob.hide_viewport for ob in obs) and _picked() == []


def test_show_all_keeps_the_last_hidden_set_and_the_selection():
    _clear()
    cube, torus, cone = _add("pCube1"), _add("pTorus1", 3.0), _add("pCone1", -3.0)
    cone.hide_viewport = True              # Visibility off (Channel Box / setAttr)
    _select(torus)
    _vis('HIDE')
    layered = _add("pLayered", 6.0)
    layered.hide_set(True)                 # what a display layer's V does
    _select(cube)
    _vis('SHOW_ALL')
    assert not torus.hide_viewport and not cone.hide_viewport
    assert layered.hide_get(), "a display layer's V stays off"
    assert _picked() == ["pCube1"], "Show All selects nothing new"
    torus.hide_viewport = True             # hidden again through its Visibility
    _vis('SHOW_LAST')
    assert not torus.hide_viewport, "Show All left the last hidden set as it was"


def _chain():
    """joint1 > joint2 > joint3, joint4 under joint1; Pose mode."""
    _clear()
    arm = joints.new_skeleton(bpy.context)
    names, parent = [], None
    for z in (0.0, 2.0, 4.0):
        parent = joints.add_joint(arm, Vector((0, 0, z)), parent, length=0.5)
        names.append(parent)
    joints.finish(bpy.context, arm, names)
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm.data.edit_bones.new("branch")
    eb.head, eb.tail = (2.0, 0, 1.0), (2.5, 0, 1.0)
    eb.parent = arm.data.edit_bones[names[0]]
    names.append(eb.name)
    bpy.ops.object.mode_set(mode='POSE')
    return arm, names


def _pick(arm, picked):
    for pb in arm.pose.bones:
        pb.select = pb.name in picked


def _bones_hidden(arm):
    return sorted(b.name for b in arm.data.bones if arm.pose.bones[b.name].hide)


def _bones_picked(arm):
    return sorted(pb.name for pb in arm.pose.bones if pb.select)


def test_joint_hide_and_show_last_hidden():
    arm, n = _chain()
    _pick(arm, [n[1]])
    _vis('HIDE')
    assert _bones_hidden(arm) == sorted([n[1], n[2]]), _bones_hidden(arm)      # joint2 and joint3, not the branch
    assert _bones_picked(arm) == []
    _pick(arm, [n[3]])
    _vis('SHOW_LAST')
    assert _bones_hidden(arm) == []
    assert _bones_picked(arm) == [n[3]], "the joints that come back are not selected"


def _cube_in_edit_mode():
    _clear()
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.active_object
    bpy.ops.object.mode_set(mode='EDIT')
    return ob


def _bm(ob):
    bm = bmesh.from_edit_mesh(ob.data)
    for seq in (bm.verts, bm.edges, bm.faces):
        seq.index_update()
        seq.ensure_lookup_table()
    return bm


def test_isolate_components_take_maya_faces():
    ob = _cube_in_edit_mode()
    bm = _bm(ob)
    for el in (*bm.verts, *bm.edges, *bm.faces):
        el.select_set(False)
    v = bm.verts[0]
    v.select_set(True)
    assert iso.picked_faces(bm, (True, False, False)) == {f.index for f in v.link_faces}
    assert len(iso.picked_faces(bm, (True, False, False))) == 3            # a cube corner: its three faces
    v.select_set(False)
    bm.select_flush(False)
    e = bm.edges[0]
    e.select_set(True)
    got = iso.picked_faces(bm, (False, True, False))
    assert got == {f.index for vv in e.verts for f in vv.link_faces} and len(got) == 4, got


def test_isolated_faces_stay_when_the_selection_changes():
    ob = _cube_in_edit_mode()
    iso._on.clear()
    bm = _bm(ob)
    keep = {0, 1}
    iso._apply(ob, bm, keep)
    iso._on[ob.name] = {"count": len(bm.faces), "keep": set(keep), "gone": 0}
    try:
        hidden = sorted(f.index for f in _bm(ob).faces if f.hide)
        assert hidden == [2, 3, 4, 5]
        bpy.ops.mesh.select_all(action='DESELECT')            # selection emptied, then another shown face picked
        bm = _bm(ob)
        bm.faces[1].select_set(True)
        bmesh.update_edit_mesh(ob.data)
        iso._reapply(ob, iso._on[ob.name])
        assert sorted(f.index for f in _bm(ob).faces if f.hide) == hidden
        assert iso.kept(ob) == [0, 1]
    finally:
        iso.stop()


def _create_from(item, mode):
    _clear()
    bpy.ops.mesh.primitive_uv_sphere_add(location=(4.0, 0, 0))
    sphere = bpy.context.active_object
    sphere.name = "pSphere1"
    if mode == 'EDIT':
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='VERT')
    bpy.context.scene.cursor.location = (1.0, 2.0, 3.0)      # Maya has no 3D cursor: creation ignores it
    assert bpy.ops.allset.menu_item(item=item) == {'FINISHED'}
    return sphere


def test_create_locator_and_cube_from_object_and_component_mode():
    for item, name in (("Create/Locator", "locator1"), ("Create/Polygon Primitives/Cube", "pCube1")):
        for mode in ('OBJECT', 'EDIT'):
            sphere = _create_from(item, mode)
            new = bpy.context.active_object
            assert new is not None and new.name == name, (item, mode, new and new.name)
            assert bpy.context.mode == 'OBJECT', (item, mode, bpy.context.mode)
            assert _picked() == [name] and not sphere.select_get(), (item, mode, _picked())
            assert tuple(new.location) == (0.0, 0.0, 0.0) and tuple(new.delta_location) == (0.0, 0.0, 0.0)
            if item == "Create/Locator":
                assert new.type == 'EMPTY' and new.empty_display_type == 'PLAIN_AXES'


def test_playblast_size_is_the_view_times_scale():
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1920, 1080, 100
    saved = playblast.save_settings(sc)
    try:
        playblast.apply_settings(sc, 'IMAGE', 70, 0.5, window=(1522, 1067))
        r = sc.render
        assert (r.resolution_x, r.resolution_y, r.resolution_percentage) == (760, 532, 100), \
            (r.resolution_x, r.resolution_y, r.resolution_percentage)
        assert playblast.window_size(800, 600, 1.0) == (800, 600)
    finally:
        playblast.restore_settings(sc, saved)
    assert (sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage) == (1920, 1080, 100)


def test_panel_show_menu_has_the_viewport_submenu():
    """The panel Show menu: Isolate Select, Viewport (the object types, in Maya's groups and order), All, None; the
    Shading menu's Wireframe on Shaded and X-Ray are this view's own switches (one panel, on / off)."""
    pmd = import_module(kit.MODULE + ".ui.panel_menu_data")
    labels = ["-" if r[0] == "sep" else r[1] if r[0] == "menu" else r[-1] for r in pmd.SHOW]
    assert labels == ["Isolate Select", "-", "Viewport", "All", "None"], labels
    assert ("menu", "Viewport", "ALLSET_MT_panel_show_viewport") in pmd.SHOW
    heads = [r[1] for r in pmd.SHOW_VIEWPORT if r[0] == "sep"]
    assert heads == ["Curves & Surfaces", "FX", "Rigging & Animation", "Lighting, Shading & Rendering",
                     "Viewport Utilities", "Plugins"], heads
    rows = [r[-1] for r in pmd.SHOW_VIEWPORT if r[0] != "sep"]
    assert rows[:8] == ["Construction Planes", "Dimensions", "NURBS Curves", "NURBS CVs", "NURBS Surfaces",
                        "NURBS Hulls", "Polygons", "Subdiv Surfaces"], rows[:8]
    assert ("prop", "space", "show_object_viewport_mesh", "Polygons") in pmd.SHOW_VIEWPORT
    assert ("set", "SHOW_JOINTS", "Joints") in pmd.SHOW_VIEWPORT
    assert ("prop", "overlay", "show_wireframes", "Wireframe on Shaded") in pmd.SHADING
    assert ("prop", "shading", "show_xray", "X-Ray") in pmd.SHADING
    assert hasattr(bpy.types, "ALLSET_MT_panel_show_viewport")


def test_shelf_tab_click_shows_that_shelf_and_keeps_it():
    """A click on a shelf tab shows that shelf; the choice is kept in the preferences (Maya keeps the selected shelf
    for the next start)."""
    from types import SimpleNamespace
    shelf = import_module(kit.MODULE + ".ui.shelf")
    paint = import_module(kit.MODULE + ".ui.shelf_paint")
    store = import_module(kit.MODULE + ".ui.shelf_store")
    ptr = 0x5E1F
    paint._tab_rects[ptr] = [(0, 0, 10, 10, "Curves"), (10, 0, 20, 10, "Polygons"), (20, 0, 30, 10, "Rigging")]
    region = SimpleNamespace(as_pointer=lambda: ptr, tag_redraw=lambda: None)
    ctx = SimpleNamespace(region=region, preferences=bpy.context.preferences,
                          window_manager=bpy.context.window_manager)
    before = store.current()
    try:
        for slot, want in ((1, "Polygons"), (2, "Rigging"), (0, "Curves")):
            res = shelf.ALLSET_OT_shelf_tab.invoke(SimpleNamespace(slot=slot), ctx,
                                                   SimpleNamespace(type='LEFTMOUSE', value='PRESS'))
            assert res == {'FINISHED'} and store.current() == want, (slot, res, store.current())
            assert bpy.context.preferences.addons[kit.MODULE].preferences.shelf_current == want
    finally:
        paint._tab_rects.pop(ptr, None)
        store.set_current(bpy.context, before)
