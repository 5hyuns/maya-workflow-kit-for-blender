"""Clicks, Outliner rows and wildcards with shape nodes and history nodes in the selection, like Maya (camera1 from
Create > Cameras at the origin, pCube1 from the Create menu at x 4):
- View: after select cameraShape1 a Shift+click on pCube1 gives cameraShape1, pCube1 (Ctrl+Shift the same), a
  Ctrl+click on pCube1 (not selected) changes nothing, a plain click gives pCube1. The Channel Box then shows pCube1
  (its rows, SHAPES pCubeShape1, INPUTS polyCube1). After select ffd1 (a lattice on pCube1) a Shift+click on pCube2
  gives ffd1, pCube2 and the Channel Box shows pCube2.
- Outliner with shapes shown: a click on the cameraShape1 row gives cameraShape1 (the shape row drawn selected,
  camera1 with the dim band); a Ctrl or Shift click on it with camera1 selected gives camera1, cameraShape1. A
  selected transform alone leaves its shape row unselected.
- Channel Box Key All Keyable on a selected cameraShape1 keys the camera shape's 8 attributes, nothing on camera1.
- Wildcards: select "camera*" gives camera1, cameraShape1; "*Shape1" cameraShape1, pCubeShape1; "camera1*" camera1;
  select "<pattern>" selects the list ls "<pattern>" gives, in name order, non-DAG nodes too (polyCube1, ffd1)."""

from importlib import import_module
from types import SimpleNamespace

import bpy
from bpy_extras import view3d_utils

import kit
import test_owner_routes as ro
import test_shape_select_one_rule as ss

cb_nodes = import_module(kit.MODULE + ".ui.cb_nodes")
cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
sp = import_module(kit.MODULE + ".operators.select_priority")
outliner_select = import_module(kit.MODULE + ".ui.outliner_tree_select")
outliner_tree = import_module(kit.MODULE + ".ui.outliner_tree")


def _two():
    """camera1 at the origin, pCube1 at x 4, nothing selected."""
    cam = ss._scene('CAMERA')
    assert bpy.ops.allset.create(kind='CUBE') == {'FINISHED'}
    cube = bpy.context.active_object
    cube.location.x = 4.0
    ro._pick()
    assert (cam.name, cube.name, cube.data.name) == ("camera1", "pCube1", "pCubeShape1"), (cube.name, cube.data.name)
    bpy.context.view_layer.update()
    return cam, cube


def _blender_pick(target):
    """A stand-in for Blender's object pick (``select_priority.native_pick``) with the click landing on ``target``:
    Shift = toggle, Ctrl = deselect, Ctrl+Shift = add, none = replace."""
    def pick(context, _mouse, shift, ctrl):
        vl = context.view_layer
        if not (shift or ctrl):
            for o in list(context.selected_objects):
                o.select_set(False)
        on = (not target.select_get()) if shift and not ctrl else not (ctrl and not shift)
        target.select_set(on)
        if on:
            vl.objects.active = target
        return {'FINISHED'}
    return pick


def _click(target, shift=False, ctrl=False):
    """A click in the 3D View on ``target``: the kit's click item, then (when it passes the click through) Blender's
    pick."""
    real = sp.native_pick
    sp.native_pick = _blender_pick(target)
    try:
        with ro._view3d():
            ctx = bpy.context
            point = view3d_utils.location_3d_to_region_2d(ctx.region, ctx.region_data, target.matrix_world.translation)
            x, y = (int(point.x), int(point.y)) if point is not None else (ctx.region.width // 2,
                                                                         ctx.region.height // 2)
            event = SimpleNamespace(mouse_region_x=x, mouse_region_y=y, mouse_x=x, mouse_y=y, shift=shift, ctrl=ctrl,
                                    alt=False, value='CLICK', type='LEFTMOUSE')
            res = sp.ALLSET_OT_select_priority._invoke(SimpleNamespace(), ctx, event)
            if 'PASS_THROUGH' in res:
                sp.native_pick(ctx, (x, y), shift, ctrl)
    finally:
        sp.native_pick = real


def _channel_box(ob):
    """(lead name, header name, labels) the Channel Box draws."""
    lead = cb_nodes.lead(bpy.context)
    head, _texts, labels = ss._drawn(lead)
    return lead.name, head, labels


def test_view_clicks_keep_the_picked_shape():
    with ss._win():
        got = {}
        for name, mods in {"Shift": (True, False), "Ctrl": (False, True), "Ctrl+Shift": (True, True),
                           "plain": (False, False)}.items():
            cam, cube = _two()
            cmds.select("cameraShape1")
            _click(cube, *mods)
            got[name] = cmds.ls(sl=True)
            if name in ("Shift", "Ctrl+Shift"):
                lead, head, labels = _channel_box(cube)
                assert (lead, head) == ("pCube1", "pCube1") and "SHAPES" in labels, (name, lead, head, labels)
                assert cb_nodes.lead_shape(bpy.context) is None, name
        assert got == {"Shift": ["cameraShape1", "pCube1"], "Ctrl": ["cameraShape1"],
                       "Ctrl+Shift": ["cameraShape1", "pCube1"], "plain": ["pCube1"]}, got


def test_view_shift_click_keeps_a_picked_deformer_node():
    with ss._win():
        for name, mods, want in (("Shift", (True, False), ["ffd1", "pCube2"]), ("plain", (False, False), ["pCube2"])):
            ob = ro._lattice_cube()
            other = ro._cube("pCube2", x=-4.0)
            bpy.context.view_layer.update()
            cmds.select("ffd1")
            assert cmds.ls(sl=True) == ["ffd1"], cmds.ls(sl=True)
            _click(other, *mods)
            assert cmds.ls(sl=True) == want, (name, cmds.ls(sl=True))
            assert cb_nodes.lead(bpy.context) == other and cb_nodes.lead_deformer(bpy.context) is None, name
            assert ob.name == "pCube1"


def _rows():
    return [SimpleNamespace(kind='OBJECT', ob="camera1", sub="", label="camera1", key=None),
            SimpleNamespace(kind='SHAPE', ob="camera1", sub="", label="cameraShape1", key=None),
            SimpleNamespace(kind='OBJECT', ob="pCube1", sub="", label="pCube1", key=None)]


def _row_selected(rows, i):
    return outliner_tree.row_state(bpy.context, rows[i], set())[0]


def test_outliner_shape_row():
    with ss._win():
        rows = _rows()
        cam, _cube = _two()
        outliner_select.select_row(bpy.context, rows, 1, 'REPLACE')
        assert cmds.ls(sl=True) == ["cameraShape1"], cmds.ls(sl=True)
        assert cb_nodes.lead_shape(bpy.context) == (cam, "cameraShape1")
        assert _row_selected(rows, 1) and cam.name in cb_nodes.shape_only(bpy.context)   # camera1: the dim band
        cmds.select("cameraShape1")
        by_command = (cmds.ls(sl=True), cb_nodes.lead_shape(bpy.context))
        outliner_select.select_row(bpy.context, rows, 1, 'REPLACE')
        assert (cmds.ls(sl=True), cb_nodes.lead_shape(bpy.context)) == by_command
        for name, ctrl, shift in (("Ctrl", True, False), ("Shift", False, True), ("Ctrl+Shift", True, True)):
            cam, _cube = _two()
            outliner_tree.press_row(bpy.context, rows, 0)
            assert cmds.ls(sl=True) == ["camera1"] and not _row_selected(rows, 1), (name, cmds.ls(sl=True))
            outliner_tree.press_row(bpy.context, rows, 1, ctrl=ctrl, shift=shift)
            assert cmds.ls(sl=True) == ["camera1", "cameraShape1"], (name, cmds.ls(sl=True))
            assert _row_selected(rows, 0) and _row_selected(rows, 1), name
            lead, head, labels = _channel_box(cam)
            assert (lead, head) == ("camera1", "camera1") and "SHAPES" in labels, (name, lead, head, labels)


def test_outliner_ctrl_click_keeps_the_picked_shape():
    with ss._win():
        rows = _rows()
        _two()
        cmds.select("cameraShape1")
        outliner_select.select_row(bpy.context, rows, 2, 'TOGGLE')
        assert cmds.ls(sl=True) == ["cameraShape1", "pCube1"], cmds.ls(sl=True)
        outliner_select.select_row(bpy.context, rows, 0, 'TOGGLE')
        assert cmds.ls(sl=True) == ["cameraShape1", "pCube1", "camera1"], cmds.ls(sl=True)


def test_key_all_keyable_on_a_camera_shape():
    with ss._win():
        ob = ss._scene('CAMERA')
        cmds.select("cameraShape1")
        assert bpy.ops.allset.cb_key_all() == {'FINISHED'}
        assert ss._keyed(ob) == ss.CAMERA_KEYS, ss._keyed(ob)
        assert "locatorScale" not in ss._keyed(ob)
        assert cmds.ls(sl=True) == ["cameraShape1"], cmds.ls(sl=True)


def test_wildcards():
    with ss._win():
        _two()
        for pattern, want in (("camera*", ["camera1", "cameraShape1"]), ("*Shape1", ["cameraShape1", "pCubeShape1"]),
                              ("camera1*", ["camera1"]), ("polyCube*", ["polyCube1"])):
            assert cmds.ls(pattern) == want, (pattern, cmds.ls(pattern), want)
            cmds.select(cl=True)
            cmds.select(pattern)
            assert cmds.ls(sl=True) == want, (pattern, cmds.ls(sl=True), want)
        ro._lattice_cube()
        listed = cmds.ls("ffd*")
        assert "ffd1" in listed and "ffd1Lattice" in listed, listed
        cmds.select("ff?1")
        assert cmds.ls(sl=True) == ["ffd1"] == cmds.ls("ff?1"), cmds.ls(sl=True)
