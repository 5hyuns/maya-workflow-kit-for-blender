"""A strip of eight unit faces seen from the front, picked components and a manipulator handle over them: the scene of
the GUI tests that click or drag a handle with Shift (gui_step26_smart_extrude, gui_handle_quick_clicks)."""

from importlib import import_module

import bmesh
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Vector

from sim import MODULE, scale, view3d, win

TOOLS = {'MOVE': "builtin.move", 'ROTATE': "builtin.rotate", 'SCALE': "builtin.scale"}
PICK_BEFORE = {'OBJECT': "square7", 'VERT': (7.0, 1.0), 'EDGE': (7.0, 0.5), 'FACE': (7.5, 0.5)}


_pushes = [0]


def v3d_override():
    area, region = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=region)


def clear_scene():
    if bpy.context.mode != 'OBJECT':
        with v3d_override():
            bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)


def link(name, verts, faces, x=0.0):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    ob = bpy.data.objects.new(name, me)
    ob.location.x = x
    bpy.context.scene.collection.objects.link(ob)
    return ob


def strip_scene(kind, picks):
    """The strip (or nine small squares in object mode), nothing picked yet, seen from the front."""
    clear_scene()
    if kind == 'OBJECT':
        half = [(-0.3, 0, -0.3), (0.3, 0, -0.3), (0.3, 0, 0.3), (-0.3, 0, 0.3)]
        for i in range(9):
            link(f"square{i}", half, [(0, 1, 2, 3)], float(i))
    else:
        verts = [(x, 0, z) for x in range(9) for z in (0, 1)]
        strip = link("strip", verts, [(2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1) for i in range(8)])
        link("other", [(8.7, 0, 0), (12, 0, 0), (12, 0, 1), (8.7, 0, 1)], [(0, 1, 2, 3)])
        bpy.context.view_layer.objects.active = strip
        strip.select_set(True)
        with v3d_override():
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_mode(type=kind)
    rv3d = view3d()[1].data
    rv3d.view_perspective = 'ORTHO'
    rv3d.view_rotation = (0.7071068, 0.7071068, 0.0, 0.0)
    rv3d.view_location = (4, 0, 0.5)
    _pushes[0] = 0
    pick(kind, (7,))


def component(bm, kind, i):
    """The strip's upright edge at x = i, its i-th face, or its upper vertex at x = i."""
    if kind == 'FACE':
        return min(bm.faces, key=lambda f: abs(f.calc_center_median().x - i - 0.5))
    v = [min(bm.verts, key=lambda v: (v.co - Vector((i, 0, z))).length) for z in (0, 1)]
    return bm.edges.get(v) if kind == 'EDGE' else v[1]


def pick(kind, picks):
    """Pick these components (objects) in this order, as one undo step."""
    if kind == 'OBJECT':
        for ob in bpy.data.objects:
            ob.select_set(False)
        for i in picks:
            bpy.data.objects[f"square{i}"].select_set(True)
            bpy.context.view_layer.objects.active = bpy.data.objects[f"square{i}"]
    else:
        ob = bpy.data.objects["strip"]
        bm = bmesh.from_edit_mesh(ob.data)
        for seq in (bm.verts, bm.edges, bm.faces):
            for c in seq:
                c.select = False
        bm.select_history.clear()
        for i in picks:
            c = component(bm, kind, i)
            c.select_set(True)
            bm.select_history.add(c)
        bm.select_flush_mode()
        bmesh.update_edit_mesh(ob.data)
    _pushes[0] += 1
    with v3d_override():
        bpy.ops.ed.undo_push(message=f"Pick {_pushes[0]}")


def found(kind):
    """What is there: the counts, what is picked, the pick order (objects: the active one)."""
    if kind == 'OBJECT':
        active = bpy.context.view_layer.objects.active
        return len(bpy.data.objects), sorted(o.name for o in bpy.context.selected_objects), active and active.name
    bm = bmesh.from_edit_mesh(bpy.data.objects["strip"].data)

    def place(c):
        co = c.co if kind == 'VERT' else sum((v.co for v in c.verts), Vector()) / len(c.verts)
        return round(co.x, 3), round(co.z, 3)
    seq = {'VERT': bm.verts, 'EDGE': bm.edges, 'FACE': bm.faces}[kind]
    return ((len(bm.verts), len(bm.edges), len(bm.faces)), sorted(place(c) for c in seq if c.select),
            [place(c) for c in bm.select_history])


def middle(kind, picks):
    x = sum((min(picks), max(picks))) / 2
    return Vector({'OBJECT': (x, 0, 0), 'VERT': (x, 0, 1), 'EDGE': (x, 0, 0.5), 'FACE': (x + 0.5, 0, 0.5)}[kind])


def handle_px(tool):
    m = import_module(f"{MODULE}.ui.manipulator")
    return {'MOVE': 0.9, 'SCALE': 1.0, 'ROTATE': m.ROTATE_RING_R}[tool] * m.ARROW_PX \
        * bpy.context.preferences.view.gizmo_size / 75.0 * scale() * m.SIZE[0]


def on_screen(co):
    _area, region = view3d()
    p = location_3d_to_region_2d(region, region.data, co)
    return Vector((region.x + p.x, region.y + p.y))


def aim(tool, kind, picks, reach):
    """Zoom so that the tool's handle lies ``reach`` units right of the middle of the pick."""
    rv3d = view3d()[1].data
    unit = (on_screen(Vector((1, 0, 0))) - on_screen(Vector((0, 0, 0)))).length
    rv3d.view_distance *= unit * reach / handle_px(tool)
    rv3d.update()
