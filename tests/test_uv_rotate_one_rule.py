"""One UV rotate for every entry, like Maya: Modify > Rotate, its option box, the Shift+RMB Rotate items and the UV
Toolkit's Rotate buttons turn the selected UVs the same way: about the UV pivot (the 2D cursor once a pivot button
put it there, else the centre of the selection), whatever Blender's own pivot setting, and in the shown image's
pixels."""

import math
from importlib import import_module

import bmesh
import bpy

import kit

menus = import_module(kit.MODULE + ".marking.menus")
modal = import_module(kit.MODULE + ".marking.modal")
ow = import_module(kit.MODULE + ".operators.option_windows")
uvx = import_module(kit.MODULE + ".operators.uv_transform")


def _uv_area():
    area = next(a for a in bpy.context.screen.areas if a.type in ('VIEW_3D', 'IMAGE_EDITOR'))
    area.ui_type = 'UV'
    return area, next(r for r in area.regions if r.type == 'WINDOW')


def _scene(pivot_point='MEDIAN_POINT', image=None, cursor=None):
    """A plane whose one face has UVs (0.1, 0.1) - (0.5, 0.3) plus a stray UV corner pulled to (0.9, 0.3): the
    median and the box centre differ."""
    if bpy.context.active_object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.ops.mesh.primitive_plane_add(size=2)
    ob = bpy.context.active_object
    for d, (u, v) in zip(ob.data.uv_layers.active.data, ((0.1, 0.1), (0.9, 0.3), (0.5, 0.3), (0.1, 0.3))):
        d.uv = (u, v)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.context.scene.tool_settings.use_uv_select_sync = True
    bpy.ops.mesh.select_all(action='SELECT')
    area, _region = _uv_area()
    space = area.spaces.active
    space.pivot_point = pivot_point
    space.image = image
    if cursor is not None:
        uvx.set_cursor_uv(space, *cursor)
    return ob


def _uvs(ob):
    bm = bmesh.from_edit_mesh(ob.data)
    uv = bm.loops.layers.uv.active
    return [tuple(round(c, 5) for c in l[uv].uv) for f in bm.faces for l in f.loops]


def _in_uv(fn):
    def run():
        area, region = _uv_area()
        with bpy.context.temp_override(area=area, region=region, space_data=area.spaces.active):
            return fn()
    return run


ENTRIES = {
    "UV Editor > Modify > Rotate": _in_uv(lambda: bpy.ops.allset.uv_rotate(clockwise=False)),
    "Modify > Rotate option box (90)": _in_uv(lambda: ow.run(ow.find_path("UV Editor/Modify/Rotate"),
                                                             bpy.context, {"angle": 90.0})),
    "Shift+RMB Rotate Counterclockwise": _in_uv(lambda: modal.run_action(
        bpy.context, menus.SHIFT_UV.radial["S"][1].radial["W"][1])),
    "UV Toolkit Rotate counterclockwise": _in_uv(lambda: bpy.ops.allset.uv_rotate_step(clockwise=False, angle=90.0)),
}


def _results(**scene):
    out = {}
    for name, run in ENTRIES.items():
        ob = _scene(**scene)
        before = _uvs(ob)
        run()
        out[name] = _uvs(ob)
        assert out[name] != before, name
    return out


def test_shift_rmb_items_are_the_quarter_turns():
    sub = menus.SHIFT_UV.radial["S"][1].radial
    assert sub["W"][1] == ("allset.uv_rotate", {"clockwise": False}), sub["W"]
    assert sub["E"][1] == ("allset.uv_rotate", {"clockwise": True}), sub["E"]


def test_every_entry_turns_the_same_way():
    for scene in ({"pivot_point": 'MEDIAN_POINT'}, {"pivot_point": 'INDIVIDUAL_ORIGINS'},
                  {"pivot_point": 'BOUNDING_BOX_CENTER'}, {"pivot_point": 'CURSOR', "cursor": (0.0, 0.0)}):
        got = _results(**scene)
        first = next(iter(got.values()))
        for name, uvs in got.items():
            assert uvs == first, (scene, name, uvs, first)


def test_about_the_centre_of_the_selection():
    got = _results(pivot_point='MEDIAN_POINT')["UV Editor > Modify > Rotate"]
    # box (0.1, 0.1) - (0.9, 0.3), centre (0.5, 0.2): a quarter turn counterclockwise -> box (0.4, -0.2) - (0.6, 0.6)
    us, vs = [p[0] for p in got], [p[1] for p in got]
    assert (round(min(us), 4), round(min(vs), 4), round(max(us), 4), round(max(vs), 4)) == (0.4, -0.2, 0.6, 0.6), got


def test_a_wide_image_keeps_the_shape():
    img = bpy.data.images.new("wide", 512, 256)
    try:
        got = _results(pivot_point='BOUNDING_BOX_CENTER', image=img)
        first = next(iter(got.values()))
        for name, uvs in got.items():
            assert uvs == first, (name, uvs, first)
        # 0.8 wide in U on a 2:1 image = 0.8 * 2 in V after a quarter turn, about the centre (0.5, 0.2)
        vs = [p[1] for p in first]
        assert math.isclose(max(vs) - min(vs), 1.6, abs_tol=1e-4), first
    finally:
        bpy.data.images.remove(img)
