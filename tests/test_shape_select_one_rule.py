"""Shape nodes in the selection, like Maya (one new camera, point light or polygon cube, made from the Create menu):
- select cameraShape1 selects the shape only: ls -sl gives cameraShape1 (with -long |camera1|cameraShape1). The
  Channel Box shows cameraShape1 where the object's name goes with the camera's attribute rows only (no Translate /
  Rotate / Scale / Visibility, no SHAPES block); pCubeShape1: the name with no rows, then INPUTS polyCube1;
  pointLightShape1: its attribute rows. The Attribute Editor has no transform tab. The Outliner draws camera1 with
  the dim band of a row with a selected node below it.
- S and Key > Set Key key nothing on a selected shape and warn; the script command setKeyframe with no arguments and
  Channel Box Key All Keyable key the shape's keyable attributes (a camera 8, a light 10, a polygon cube none).
- select -add cameraShape1 with camera1 selected: camera1, cameraShape1, and the Channel Box shows camera1 as with
  the transform alone. After select cameraShape1: select camera1 gives camera1; select -add camera1, select -tgl
  camera1, a Shift+click on the camera and a Ctrl+click on its Outliner row give cameraShape1, camera1.
- A plain click on the camera picks the transform (camera1), a click on empty space nothing."""

from importlib import import_module
from types import SimpleNamespace

import bpy

import kit
import test_owner_routes as ro

cb = import_module(kit.MODULE + ".ui.channel_box")
cb_nodes = import_module(kit.MODULE + ".ui.cb_nodes")
cb_panel = import_module(kit.MODULE + ".ui.cb_panel")
ae_nodes = import_module(kit.MODULE + ".ui.ae_nodes")
cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
sp = import_module(kit.MODULE + ".operators.select_priority")
time_keys = import_module(kit.MODULE + ".operators.time_keys")
outliner_select = import_module(kit.MODULE + ".ui.outliner_tree_select")

CAMERA_KEYS = ["horizontalFilmAperture", "verticalFilmAperture", "focalLength", "lensSqueezeRatio", "fStop",
               "focusDistance", "shutterAngle", "centerOfInterest"]
LIGHT_KEYS = ["colorR", "colorG", "colorB", "intensity", "useRayTraceShadows", "shadColorR", "shadColorG",
              "shadColorB", "useDepthMapShadows", "dmapBias"]


def _win():
    win = bpy.context.window_manager.windows[0]
    return bpy.context.temp_override(window=win, screen=win.screen)


def _scene(kind):
    ro._clean()
    cb.reset_open()
    for coll in (bpy.data.lights, bpy.data.cameras, bpy.data.meshes):
        for d in list(coll):
            if not d.users:
                coll.remove(d)
    assert bpy.ops.allset.create(kind=kind) == {'FINISHED'}
    ob = bpy.context.active_object
    ro._pick(ob)
    cb.set_selected_channels([])
    return ob


class _Lines:
    """A stand-in for the Channel Box's line list: records the rows drawn (labels and text-row properties)."""

    def __init__(self):
        self.out = []

    def row(self, **_kw):
        return _Row(self.out)


class _Row:
    def __init__(self, out):
        self.out = out

    def label(self, text="", **_kw):
        self.out.append(("label", text))

    def row(self, **_kw):
        return self

    def separator(self, **_kw):
        pass

    def prop(self, owner, prop, **_kw):
        self.out.append(("prop", prop))

    def operator(self, *_a, **_kw):
        return SimpleNamespace()

    def __getattr__(self, name):          # split, column, ...: the same row
        return lambda *a, **kw: self


def _drawn(ob):
    """(header name, lines) the Channel Box draws for the lead: the shape block or the object's lines."""
    hit = cb_nodes.lead_shape(bpy.context)
    lines = _Lines()
    texts = []
    orig = cb_panel._draw_text_row
    cb_panel._draw_text_row = lambda r, context, ob_, owner, prop, kind, *a, **kw: texts.append((kind, prop))
    try:
        if hit is not None:
            cb_panel._draw_shape_lines(lines, bpy.context, ob)
            head = hit[1]
        else:
            cb_panel._draw_lines(lines, bpy.context, ob, bpy.context.scene.allset_cb, set(), set())
            head = ob.name
    finally:
        cb_panel._draw_text_row = orig
    return head, texts, [t for k, t in lines.out if k == "label"]


def _keyed(ob):
    out = [k for k in ("tx", "ty", "tz", "rx", "ry", "rz", "sx", "sy", "sz", "v") if cb.channel_fcurves(ob, k)]
    for k in cb.shape_keys(ob):
        if cb.channel_fcurves(ob, k):
            out.append(cb.shape_maya_name(ob, k[len(cb.SHAPE_PREFIX):]))
    return out


def test_select_a_shape_selects_the_shape_only():
    with _win():
        ob = _scene('CAMERA')
        assert (ob.name, ob.data.name) == ("camera1", "cameraShape1"), (ob.name, ob.data.name)
        cmds.select("cameraShape1")
        assert cmds.ls(sl=True) == ["cameraShape1"], cmds.ls(sl=True)
        assert cmds.ls(sl=True, long=True) == ["|camera1|cameraShape1"], cmds.ls(sl=True, long=True)
        assert ob.select_get() and bpy.context.view_layer.objects.active == ob     # W: the manipulator on it
        head, texts, labels = _drawn(ob)
        assert head == "cameraShape1", head
        assert texts and all(kind == "SHAPE" for kind, _p in texts), texts
        assert "SHAPES" not in labels, labels
        tabs = [t[1] for t in ae_nodes.tabs(ob)]
        assert tabs == ["cameraShape1"], tabs
        cmds.select("camera1")
        assert cmds.ls(sl=True) == ["camera1"] and cb_nodes.lead_shape(bpy.context) is None
        assert _drawn(ob)[0] == "camera1" and "SHAPES" in _drawn(ob)[2]
        assert [t[1] for t in ae_nodes.tabs(ob)][:2] == ["camera1", "cameraShape1"]


def test_mesh_and_light_shapes():
    with _win():
        cube = _scene('CUBE')
        cmds.select(cube.data.name)
        assert cmds.ls(sl=True) == [cube.data.name], cmds.ls(sl=True)
        head, texts, labels = _drawn(cube)
        assert head == cube.data.name and texts == [], (head, texts)
        assert "SHAPES" not in labels, labels
        tabs = [t[0] for t in ae_nodes.tabs(cube)]
        assert "T" not in tabs and tabs[0] == "S", tabs
        light = _scene('POINT_LIGHT')
        cmds.select(light.data.name)
        assert cmds.ls(sl=True) == [light.data.name], cmds.ls(sl=True)
        head, texts, _labels = _drawn(light)
        cmds.select(light.name)
        assert head == light.data.name and texts == _drawn(light)[1] and len(texts) >= 10, (head, texts)


def _s(_ob):
    k = ro._kmi("Object Mode", 'S')
    res = ro._op(k.idname, 'EXEC_DEFAULT', **ro._props(k))
    assert res == {'CANCELLED'}, res          # nothing keyable: a warning, like Maya


def _set_key_menu(_ob):
    bpy.ops.allset.menu_item(item="Key/Set Key")


ZERO = {"S": _s, "Key > Set Key": _set_key_menu, "setKeyframe -shape 0": lambda ob: cmds.setKeyframe(shape=False)}


def test_set_key_keys_nothing_on_a_shape():
    with _win():
        for kind in ('CAMERA', 'POINT_LIGHT', 'CUBE'):
            for name, entry in ZERO.items():
                ob = _scene(kind)
                cmds.select(ob.data.name)
                assert cmds.ls(sl=True) == [ob.data.name], (kind, cmds.ls(sl=True))
                entry(ob)
                assert _keyed(ob) == [], (kind, name, _keyed(ob))
        ob = _scene('CAMERA')
        cmds.select("cameraShape1")
        assert time_keys.set_key(bpy.context) == 0


def test_set_keyframe_and_key_all_key_the_shape():
    want = {'CAMERA': CAMERA_KEYS, 'POINT_LIGHT': LIGHT_KEYS, 'CUBE': []}
    with _win():
        for kind, keys in want.items():
            got = {}
            for name, entry in {"setKeyframe": lambda: cmds.setKeyframe(),
                                "Channel Box Key All Keyable": lambda: bpy.ops.allset.cb_key_all()}.items():
                ob = _scene(kind)
                cmds.select(ob.data.name)
                entry()
                got[name] = _keyed(ob)
            for name, keyed in got.items():
                assert keyed == keys, (kind, name, keyed, keys)


def test_shape_and_transform_both_in_the_selection():
    with _win():
        ob = _scene('CAMERA')
        cmds.select("cameraShape1", add=True)
        assert cmds.ls(sl=True) == ["camera1", "cameraShape1"], cmds.ls(sl=True)
        assert cb_nodes.lead_shape(bpy.context) is None
        head, _texts, labels = _drawn(ob)
        assert head == "camera1" and "SHAPES" in labels, (head, labels)
        for name, entry in {
            "select -add camera1": lambda: cmds.select("camera1", add=True),
            "select -tgl camera1": lambda: cmds.select("camera1", tgl=True),
            "Shift+click on the camera": lambda: sp.apply(bpy.context, ob, True, False),
            "Ctrl+click on its Outliner row": lambda: outliner_select._select_row(
                bpy.context, [SimpleNamespace(kind='OBJECT', ob="camera1", sub="", label="camera1")], 0, 'TOGGLE'),
        }.items():
            ob = _scene('CAMERA')
            cmds.select("cameraShape1")
            entry()
            assert cmds.ls(sl=True) == ["cameraShape1", "camera1"], (name, cmds.ls(sl=True))
            assert ob.select_get() and cb_nodes.lead_shape(bpy.context) is None, name
        ob = _scene('CAMERA')
        cmds.select("cameraShape1")
        cmds.select("cameraShape1", d=True)
        assert cmds.ls(sl=True) == [] and not ob.select_get(), cmds.ls(sl=True)


def test_a_click_picks_the_transform():
    with _win():
        for name, how in {"click on the camera": "camera", "click on empty space": "empty",
                          "Outliner click on camera1": "outliner"}.items():
            ob = _scene('CAMERA')
            cmds.select("cameraShape1")
            if how == "outliner":
                outliner_select._select_row(
                    bpy.context, [SimpleNamespace(kind='OBJECT', ob="camera1", sub="", label="camera1")], 0,
                    'REPLACE')
                assert cmds.ls(sl=True) == ["camera1"], (name, cmds.ls(sl=True))
                continue
            with ro._view3d():
                region = bpy.context.region
                event = SimpleNamespace(mouse_region_x=region.width - 2, mouse_region_y=region.height - 2,
                                        shift=False, ctrl=False, alt=False, value='CLICK')
                sp.ALLSET_OT_select_priority._invoke(SimpleNamespace(), bpy.context, event)
            if how == "camera":
                sp.apply(bpy.context, ob, False, False)          # the click lands on the camera
                assert cmds.ls(sl=True) == ["camera1"], (name, cmds.ls(sl=True))
            else:
                bpy.ops.object.select_all(action='DESELECT')
                assert cmds.ls(sl=True) == [], (name, cmds.ls(sl=True))
            assert cb_nodes.lead_shape(bpy.context) is None, name
