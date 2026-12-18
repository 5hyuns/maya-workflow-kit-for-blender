"""Discussion #790: Display > Polygons > Soft/Hard Edges, Hard Edges (color), Hard Edges and the marking menus' Toggle
Soft Edge Display. Maya layout, a 2 x 2 plane seen from the front (inner edges soft, border hard), read from the
screen in every view where the mesh's wire shows:
- Soft/Hard Edges: the soft edge dotted with the surface between the dots, the border solid;
- Hard Edges (color): the border in the hard-edge colour, the soft edge solid;
- Hard Edges: no soft edge at all;
- an unselected shaded mesh shows no wire whatever the display.
Shots: ALLSET_GUI_SHOTS."""

import os
import sys
import tempfile
from importlib import import_module

import bmesh
import bpy
import numpy as np
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Euler, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import check, ev, run, setup, step, view3d, win, load_maya_layout  # noqa: E402

SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "") or tempfile.mkdtemp()
C = {}
NEAR = 0.07


def mod(name):
    return import_module(sys.modules["sim"].MODULE + name)


def rgb(hex_str):
    return np.array([int(hex_str[k:k + 2], 16) / 255 for k in (1, 3, 5)])


def view(fn, *args, **kw):
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        return fn(*args, **kw)


def picture(name):
    path = os.path.join(SHOTS, f"gui_discussion790_{name}.png")
    with bpy.context.temp_override(window=win()):
        bpy.ops.screen.screenshot(filepath=path)
    img = bpy.data.images.load(path, check_existing=False)
    try:
        w, h = img.size
        px = np.empty(w * h * 4, np.float32)
        img.pixels.foreach_get(px)
    finally:
        bpy.data.images.remove(img)
    return px.reshape(h, w, 4)[:, :, :3]


def strip(px, a, b):
    """The 5 pixel rows around the horizontal edge from ``a`` to ``b`` (object space), without its ends, and the
    colours below and above the edge at each column: ((5, n, 3), ((n, 3), (n, 3)))."""
    _area, region = view3d()
    p, q = (location_3d_to_region_2d(region, region.data, C["ob"].matrix_world @ Vector(v)) for v in (a, b))
    x0, x1 = region.x + int(min(p.x, q.x)) + 12, region.x + int(max(p.x, q.x)) - 12
    y = region.y + int(round(p.y - 0.5))
    return px[y - 2:y + 3, x0:x1], (px[y - 9, x0:x1], px[y + 9, x0:x1])


def coverage(band, colour):
    """The part of the columns with a pixel of ``colour`` in the band."""
    return float((np.abs(band - colour).max(axis=2) < NEAR).any(axis=0).mean())


def thickness(band, colour):
    return float((np.abs(band - colour).max(axis=2) < NEAR).sum(axis=0).mean())


def linear(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def ink(band, surfaces, colour):
    """Pixels of ``colour`` in each column of an antialiased band: each pixel counts by its part of ``colour`` in the
    mix with what is below or above the edge (``surfaces``), and not at all when it is no such mix."""
    return np.max([_ink(band, surface, colour) for surface in surfaces], axis=0).sum(axis=0)


def _ink(band, surface, colour):
    px, bg, full = linear(band), linear(surface)[None], linear(colour)
    way = full - bg
    part = ((px - bg) * way).sum(axis=2) / (way ** 2).sum(axis=2)
    off = np.abs(px - (bg + part[:, :, None] * way)).max(axis=2)
    return np.where(off < NEAR, np.clip(part, 0.0, 1.0), 0.0)


def plain(band, surfaces):
    """The part of the columns where the whole band is the surface."""
    return float((np.abs(band - surfaces[0][None]).max(axis=2) < NEAR).all(axis=0).mean())


def look(tag, mode, wire, hard, has_wire=True):
    px = picture(f"{tag}_{mode.lower()}")
    soft_band, soft_bg = strip(px, (-1, 0, 0), (0, 0, 0))
    hard_band, hard_bg = strip(px, (-1, -1, 0), (0, -1, 0))
    name = f"{tag}, {mode}"
    if not has_wire:
        check(f"{name}: no wire {plain(soft_band, soft_bg):.2f}", plain(soft_band, soft_bg) > 0.95)
        return
    # Wireframe on Shaded draws with Blender's Smooth Wires: a thin line can be shared by two rows of pixels
    blended = tag.startswith("wos")

    def part(band, surfaces, colour):
        return float((ink(band, surfaces, colour) > 0.7).mean()) if blended else coverage(band, colour)

    soft, gap = part(soft_band, soft_bg, wire), plain(soft_band, soft_bg)
    if mode == 'STANDARD':
        if blended:       # Blender's own wire shows there: nothing of this display to check
            return
        got = coverage(hard_band, wire)
        check(f"{name}: every edge solid (soft {soft:.2f}, border {got:.2f})", min(soft, got) > 0.95)
        return
    if mode == 'SOFT_HARD':
        check(f"{name}: soft edge dotted (line {soft:.2f}, surface between {gap:.2f})",
              0.35 < soft < 0.75 and gap > 0.2)
        got = part(hard_band, hard_bg, wire)
        check(f"{name}: border solid {got:.2f}", got > 0.95)
    elif mode == 'HARD':
        check(f"{name}: no soft edge (surface {gap:.2f})", gap > 0.95)
    else:
        check(f"{name}: soft edge solid {soft:.2f}", soft > 0.95)
    if mode in {'HARD', 'HARD_COLOR'}:
        got = float(ink(hard_band, hard_bg, hard).mean()) if blended else thickness(hard_band, hard)
        check(f"{name}: border thick in the hard-edge colour ({got:.2f} px)", got >= 1.8)


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_scene():
    def make():
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob)
        bpy.ops.mesh.primitive_grid_add(x_subdivisions=2, y_subdivisions=2, size=2, location=(0.37, -3, 0.23),
                                        rotation=(1.5707963, 0, 0))
        ob = bpy.context.view_layer.objects.active
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.extrude_region_move(TRANSFORM_OT_translate={"value": (0, 1.5, 0)})     # a box, open in front
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.mesh.flip_normals()
        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.shade_smooth()
        for e in ob.data.edges:         # the outline of the front (and the back) is hard
            a, b = (ob.data.vertices[i].co for i in e.vertices)
            e.use_edge_sharp = any(abs(a[k]) > 0.99 and abs(a[k] - b[k]) < 1e-4 and abs(a.z - b.z) < 1e-4
                                   for k in (0, 1))
        bpy.ops.view3d.view_axis(type='FRONT')
        bpy.ops.view3d.view_all()
        return ob
    C["ob"] = view(make)
    _area, region = view3d()
    region.data.view_perspective = 'ORTHO'
    region.data.view_distance *= 1.6
    ev('MOUSEMOVE', 'NOTHING', x=region.x + 20, y=region.y + 40)


@step
def s_views():
    cc, sw, ed = mod(".ui.component_colors"), mod(".ui.selection_wire"), mod(".ui.edge_display")
    sel, dormant = rgb(ed.HARD_SEL), rgb(ed.HARD_DORMANT)
    theme = np.array(bpy.context.preferences.themes[0].view_3d.wire[:3])
    C["cases"] = [
        ("shaded_selected", dict(select=True), rgb(sw.LEAD), sel, True),
        ("shaded_unselected", dict(select=False), None, None, False),
        ("wos_selected", dict(select=True, wos=True), rgb(sw.LEAD), sel, True),
        ("wos_unselected", dict(select=False, wos=True), theme, dormant, True),
        ("wire_selected", dict(select=True, shading='WIREFRAME'), rgb(sw.LEAD), sel, True),
        ("wire_unselected", dict(select=False, shading='WIREFRAME'), rgb(sw.DORMANT), dormant, True),
        ("wire_no_xray", dict(select=False, shading='WIREFRAME', xray=False), rgb(sw.DORMANT), dormant, True),
        ("edge_mode", dict(select=True, edit='EDGE'), rgb(cc.HILITE), sel, True),
        ("vertex_mode", dict(select=True, edit='VERT'), rgb(cc.HILITE), sel, True),
        ("face_mode", dict(select=True, edit='FACE'), rgb(cc.HILITE), sel, True),
    ]


def arrange(select, wos=False, shading='SOLID', xray=True, edit=None):
    ob = C["ob"]
    area, _region = view3d()
    space = area.spaces.active
    space.overlay.show_wireframes = wos
    space.overlay.wireframe_threshold = 1.0
    space.shading.type = shading
    space.shading.show_xray_wireframe = xray
    if ob.mode != 'OBJECT':
        view(bpy.ops.object.mode_set, mode='OBJECT')
    ob.select_set(select)
    bpy.context.view_layer.objects.active = ob if select else None
    if edit:
        def enter():
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_mode(type=edit)
            bpy.ops.mesh.select_all(action='DESELECT')
        view(enter)


def add_case(k):
    for mode in ('STANDARD', 'SOFT_HARD', 'HARD_COLOR', 'HARD'):
        @step
        def s_arrange(mode=mode):
            _tag, how, _wire, _hard, _has = C["cases"][k]
            if mode == 'STANDARD':
                arrange(**how)
            C["ob"].allset_edge_display = mode

        @step
        def s_wait():
            view3d()[0].tag_redraw()

        @step
        def s_look(mode=mode):
            tag, _how, wire, hard, has_wire = C["cases"][k]
            look(tag, mode, wire, hard, has_wire)


for _k in range(10):
    add_case(_k)


@step
def s_selected_edge():
    """A selected soft edge is a solid line in the selected-edge colour."""
    arrange(select=True, edit='EDGE')
    ob = C["ob"]
    ob.allset_edge_display = 'SOFT_HARD'
    bm = bmesh.from_edit_mesh(ob.data)
    for e in bm.edges:
        if all(abs(v.co.y) < 1e-4 and v.co.x < 1e-4 for v in e.verts):
            e.select_set(True)
    bmesh.update_edit_mesh(ob.data)
    view3d()[0].tag_redraw()


@step
def s_wait_selected():
    view3d()[0].tag_redraw()


@step
def s_look_selected():
    band, _bg = strip(picture("edge_selected"), (-1, 0, 0), (0, 0, 0))
    got = coverage(band, rgb(mod(".ui.component_colors").EDGE_SEL))
    check(f"a selected soft edge is solid {got:.2f}", got > 0.95)


@step
def s_toggle():
    """The marking menu's item, then Ctrl-free repeat: dotted -> standard -> dotted, kept after leaving the mode."""
    ob = C["ob"]
    action = mod(".marking.menus").SOFT_EDGE_DISPLAY
    for want in ('STANDARD', 'SOFT_HARD', 'STANDARD'):
        view(mod(".marking.modal").run_action, bpy.context, action)
        check(f"Toggle Soft Edge Display -> {want} ({ob.allset_edge_display})", ob.allset_edge_display == want)


@step
def s_wait_standard():
    view3d()[0].tag_redraw()


@step
def s_look_standard():
    band, _bg = strip(picture("edge_mode_standard"), (0, 0, 0), (1, 0, 0))
    got = coverage(band, rgb(mod(".ui.component_colors").HILITE))
    check(f"Standard again: the soft edge is solid {got:.2f}", got > 0.95)


@step
def s_undo_set():
    """Object mode: Ctrl+Z takes the display back, on the screen too."""
    arrange(select=True)
    C["ob"].allset_edge_display = 'STANDARD'
    view(bpy.ops.ed.undo_push, message="before")
    view(bpy.ops.allset.poly_edge_display, 'EXEC_DEFAULT', True, mode='SOFT_HARD')
    view3d()[0].tag_redraw()


@step
def s_undo():
    check("the menu item set it", C["ob"].allset_edge_display == 'SOFT_HARD')
    name = C["ob"].name
    view(bpy.ops.ed.undo)
    C["ob"] = bpy.data.objects[name]
    check(f"undo: Standard again ({C['ob'].allset_edge_display})", C["ob"].allset_edge_display == 'STANDARD')
    view3d()[0].tag_redraw()


@step
def s_undo_wait():
    view3d()[0].tag_redraw()


@step
def s_undo_look():
    band, _bg = strip(picture("undone"), (-1, 0, 0), (0, 0, 0))
    got = coverage(band, rgb(mod(".ui.selection_wire").LEAD))
    check(f"undo: the soft edge is solid again {got:.2f}", got > 0.95)
    C["ob"].allset_edge_display = 'SOFT_HARD'
    view3d()[0].tag_redraw()


@step
def s_dotted_again():
    band, _bg = strip(picture("dotted_again"), (-1, 0, 0), (0, 0, 0))
    got = coverage(band, rgb(mod(".ui.selection_wire").LEAD))
    check(f"dotted before Shade Flat {got:.2f}", 0.35 < got < 0.75)
    view(bpy.ops.object.shade_flat)
    view3d()[0].tag_redraw()


@step
def s_flat_wait():
    view3d()[0].tag_redraw()


@step
def s_flat_look():
    band, _bg = strip(picture("flat"), (-1, 0, 0), (0, 0, 0))
    got = coverage(band, rgb(mod(".ui.selection_wire").LEAD))
    check(f"Shade Flat makes the edge hard, solid {got:.2f}", got > 0.95)
    view(bpy.ops.object.shade_smooth)


@step
def s_edit_undo():
    """Component mode: Ctrl+Z / Shift+Z take the display back and forward, from the menu item and the marking menu."""
    ob = C["ob"]
    arrange(select=True, edit='EDGE')
    ob.allset_edge_display = 'STANDARD'
    view(bpy.ops.ed.undo_push, message="before")
    action = mod(".marking.menus").SOFT_EDGE_DISPLAY
    runs = (("menu item", lambda: view(bpy.ops.allset.menu_item, 'EXEC_DEFAULT', True,
                                       item="Display/Polygons/Soft/Hard Edges")),
            ("marking menu", lambda: view(mod(".marking.modal").run_action, bpy.context, action)),
            ("operator", lambda: view(bpy.ops.allset.poly_edge_display, 'EXEC_DEFAULT', True, mode='SOFT_HARD')))

    def now():
        C["ob"] = bpy.context.view_layer.objects.active
        return C["ob"].allset_edge_display, C["ob"].mode

    for name, go in runs:
        go()
        check(f"component mode, {name}: set {now()}", now() == ('SOFT_HARD', 'EDIT'))
        view(bpy.ops.ed.undo)
        check(f"component mode, {name}: undo {now()}", now() == ('STANDARD', 'EDIT'))
        view(bpy.ops.ed.redo)
        check(f"component mode, {name}: redo {now()}", now() == ('SOFT_HARD', 'EDIT'))
        view(bpy.ops.ed.undo)
    now()           # the undo can make the object anew


@step
def s_standard_over_orange():
    """Standard Edges with Wireframe on Shaded, the face seen straight on: the selected wire covers Blender's own wire at
    every distance."""
    arrange(select=True, wos=True)
    C["ob"].allset_edge_display = 'STANDARD'
    rd = view3d()[1].data
    C["front"] = rd.view_distance, rd.view_perspective


def add_straight(perspective, factor):
    @step
    def s_place():
        rd = view3d()[1].data
        rd.view_perspective, rd.view_distance = perspective, C["front"][0] * factor

    @step
    def s_place_wait():
        view3d()[0].tag_redraw()

    @step
    def s_place_look():
        _area, region = view3d()
        px = picture(f"straight_{perspective}_{factor}")[region.y + 60:region.y + region.height - 60,
                                                         region.x + 60:region.x + region.width - 60]
        orange = int(((px[:, :, 0] - px[:, :, 2] > 0.08) & (px[:, :, 0] > px[:, :, 1] + 0.03)).sum())
        green = int((px[:, :, 1] - px[:, :, 0] > 0.1).sum())
        check(f"straight on, {perspective} x{factor}: {orange} orange, {green} green pixels", orange < 30 < green)


for _p in ('ORTHO', 'PERSP'):
    for _f in (0.3, 1.0, 10.0):
        add_straight(_p, _f)


@step
def s_straight_done():
    rd = view3d()[1].data
    rd.view_distance, rd.view_perspective = C["front"]


def add_slanted(tag, perspective, wos, edit=None):
    """Slanted views: the share of line pixels falls when the soft edges are dotted, and their colour is gone with Hard
    Edges."""
    for mode in ('STANDARD', 'SOFT_HARD', 'HARD'):
        @step
        def s_slant(mode=mode):
            if mode == 'STANDARD':
                arrange(select=True, wos=wos, edit=edit)
                _area, region = view3d()
                region.data.view_perspective = perspective
                region.data.view_rotation = Euler((1.1, 0.0, 0.5)).to_quaternion()
            C["ob"].allset_edge_display = mode
            view3d()[0].tag_redraw()

        @step
        def s_slant_wait():
            view3d()[0].tag_redraw()

        @step
        def s_slant_look(mode=mode):
            _area, region = view3d()
            px = picture(f"{tag}_{mode.lower()}")[region.y + 60:region.y + region.height - 60,
                                                  region.x + 60:region.x + region.width - 60]
            dark = int((px.max(axis=2) < 0.12).sum())
            check(f"{tag}, {mode}: no black beside the outline ({dark} px)", dark < 20)
            if edit:
                return
            lead = rgb(mod(".ui.selection_wire").LEAD)
            C[mode] = int(((px[:, :, 1] - px[:, :, 0] > 0.15) & (px[:, :, 1] > lead[1] * 0.6)).sum())
            if mode == 'HARD':
                std, dots, hard = (C[m] for m in ('STANDARD', 'SOFT_HARD', 'HARD'))
                check(f"{tag}: line pixels {std} standard, {dots} soft/hard, {hard} hard only",
                      (wos or 0.3 * std < dots < 0.95 * std) and dots > 200 and hard < 0.1 * dots)


add_slanted("slanted_persp", 'PERSP', False)
add_slanted("slanted_ortho", 'ORTHO', False)
add_slanted("slanted_persp_wos", 'PERSP', True)
add_slanted("slanted_ortho_wos", 'ORTHO', True)
add_slanted("slanted_edge_mode", 'PERSP', False, 'EDGE')
add_slanted("slanted_edge_mode_wos", 'PERSP', True, 'EDGE')


@step
def s_no_error():
    check("no draw error", not mod(".ui.edge_display")._reported)


run()
