"""#971: Edit Mesh > Duplicate and Edit Mesh > Extract with Separate duplicated faces on, in a real UI: one mesh of
three loose cubes in edit mode, two faces of the first cube picked. The item is clicked in the Edit Mesh menu (opened
at the pointer, the way the hotbox opens it) and picked in the Shift+RMB marking menu. Like Maya, the whole command is
one undo step: one Ctrl+Z gives back the one mesh with its name, in edit mode, the same two faces picked (a second
Ctrl+Z is not needed for that), and Ctrl+Shift+Z gives the separated pieces back. The same with the faces picked by
F11 and clicks on a mesh with a Mask modifier, and on a mesh of 153 shells."""

import os
import sys
from importlib import import_module

import bmesh
import bpy
from bpy_extras import view3d_utils
from mathutils import Matrix

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, load_maya_layout, run, setup, step, view3d, win  # noqa: E402

GUI_TIMEOUT = 900
NAME = "Human"
C = {}


def mod(name):
    return import_module(MODULE + name)


def in_3d(fn):
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region, space_data=area.spaces.active):
        return fn()


def picked():
    ob = bpy.data.objects.get(NAME)
    if ob is None or ob.mode != 'EDIT':
        return None
    bm = bmesh.from_edit_mesh(ob.data)
    return sorted(tuple(round(c, 3) for c in f.calc_center_median()) for f in bm.faces if f.select)


def state():
    """(mesh objects, the start mesh there, mode, its picked faces)."""
    meshes = sorted(o.name for o in bpy.data.objects if o.type == 'MESH')
    return meshes, NAME in bpy.data.objects, bpy.context.mode, picked()


def scene(clicked=False, many=False):
    """One mesh ``Human`` of three loose cubes; the +X and +Z faces of the first one picked in face mode.
    ``clicked``: the third cube hidden by a Mask modifier, the mesh left in object mode for F11 and clicks.
    ``many``: 150 more small shells behind the cubes, 50 of them hidden by the Mask modifier."""
    if bpy.context.mode != 'OBJECT':
        in_3d(lambda: bpy.ops.object.mode_set(mode='OBJECT'))
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for me in list(bpy.data.meshes):
        bpy.data.meshes.remove(me)
    me = bpy.data.meshes.new(NAME + "Shape")
    bm = bmesh.new()
    for x in (0.0, 3.0, -3.0):
        bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((x, 0.0, 0.0)))
    for i in range(150 if many else 0):
        bmesh.ops.create_cube(bm, size=0.2, matrix=Matrix.Translation((-6.0 + (i % 15) * 0.8, 4.0, (i // 15) * 0.8)))
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(NAME, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    area, region = view3d()
    rv3d = area.spaces.active.region_3d
    rv3d.view_perspective = 'PERSP'
    rv3d.view_location = (0.0, 0.0, 0.0)
    rv3d.view_distance = 14.0
    p = view3d_utils.location_3d_to_region_2d(region, rv3d, ob.matrix_world.translation)
    C["pt"] = (region.x + round(p.x), region.y + round(p.y))
    if clicked:
        keep = ob.vertex_groups.new(name="keep")
        keep.add([v.index for v in me.vertices if v.co.x > -2.0 and not (v.co.y > 3.0 and v.co.z < 2.2)], 1.0,
                 'REPLACE')
        mask = ob.modifiers.new("Mask", 'MASK')
        mask.vertex_group = "keep"
        bpy.context.tool_settings.mesh_select_mode = (False, False, True)
        in_3d(lambda: bpy.ops.ed.undo_push(message="make mesh"))
        return
    in_3d(lambda: bpy.ops.object.mode_set(mode='EDIT'))
    bpy.context.tool_settings.mesh_select_mode = (False, False, True)
    bm = bmesh.from_edit_mesh(me)
    for el in (*bm.verts, *bm.edges, *bm.faces):
        el.select = False
    for f in bm.faces:
        c = f.calc_center_median()
        if abs(c.x) < 1.0 and (c.x > 0.4 or c.z > 0.4):
            f.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(me)
    in_3d(lambda: bpy.ops.ed.undo_push(message="pick faces"))      # the user's own pick is an undo step
    C["start"] = state()


def face_point(center):
    area, region = view3d()
    ob = bpy.data.objects[NAME]
    p = view3d_utils.location_3d_to_region_2d(region, area.spaces.active.region_3d, ob.matrix_world @ center)
    return region.x + round(p.x), region.y + round(p.y)


def clicked_pick():
    """F11 (face mode) over the mesh, a click on the cube's +Z face, Shift+click on its +X face."""
    from mathutils import Vector

    def s_f11():
        ev('MOUSEMOVE', 'NOTHING', x=C["pt"][0], y=C["pt"][1])
        ev('F11', 'PRESS')
        ev('F11', 'RELEASE')

    def click(center, shift):
        def s_click():
            x, y = face_point(Vector(center))
            ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
            if shift:
                ev('LEFT_SHIFT', 'PRESS', shift=True)
            ev('LEFTMOUSE', 'PRESS', x=x, y=y, shift=shift)
            ev('LEFTMOUSE', 'RELEASE', x=x, y=y, shift=shift)
            if shift:
                ev('LEFT_SHIFT', 'RELEASE')
        return s_click

    def s_record():
        C["start"] = state()
        print("GUI971 clicked pick", C["start"], flush=True)
    return (s_f11, lambda: None, click((0.0, 0.0, 0.45), False), lambda: None, click((0.45, 0.0, 0.0), True),
            lambda: None, s_record)


def undo_keys(redo=False):
    if redo:
        ev('LEFT_SHIFT', 'PRESS', shift=True)
    ev('LEFT_CTRL', 'PRESS', ctrl=True, shift=redo)
    ev('Z', 'PRESS', ctrl=True, shift=redo)
    ev('Z', 'RELEASE', ctrl=True, shift=redo)
    ev('LEFT_CTRL', 'RELEASE', shift=redo)
    if redo:
        ev('LEFT_SHIFT', 'RELEASE')


def via_menu(item):
    """Open the Edit Mesh menu at the pointer, find ``item``'s row (Ctrl+C over a row copies the command it
    runs), click it."""
    want = f'item="Edit Mesh/{item}"'
    probe = {}

    def s_open():
        _area, region = view3d()
        C["mx"], C["my"] = region.x + region.width // 3, region.y + region.height - 40
        ev('MOUSEMOVE', 'NOTHING', x=C["mx"], y=C["my"])
        in_3d(lambda: bpy.ops.wm.call_menu(name=mod(".ui.menu_tree").menu_idname("mainEditMeshMenu")))
        probe["ys"] = [C["my"] - d for d in range(0, 1400, 5)] + [C["my"] + d for d in range(5, 400, 5)]
        probe["hit"] = None
        if os.environ.get("ALLSET_GUI_FIND_DEBUG"):
            print("FIND971 open", C["mx"], C["my"], win().height, flush=True)

    def s_sweep():
        if probe["hit"] is not None or not probe["ys"]:
            return
        wm = bpy.context.window_manager
        if os.environ.get("ALLSET_GUI_FIND_DEBUG") and "y" in probe:
            print("FIND971", probe["y"], repr(wm.clipboard), flush=True)
        if "y" in probe and want in wm.clipboard:
            probe["hit"] = probe["y"]
            return
        wm.clipboard = ""
        y = probe["ys"].pop(0)
        while y < 2 and probe["ys"]:
            y = probe["ys"].pop(0)
        probe["y"] = y
        x = C["mx"] + 30
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
        ev('LEFT_CTRL', 'PRESS', ctrl=True)
        ev('C', 'PRESS', ctrl=True)
        ev('C', 'RELEASE', ctrl=True)
        ev('LEFT_CTRL', 'RELEASE')
        mod_steps().insert(0, s_sweep)

    def s_click():
        C["route_found"] = probe["hit"] is not None
        if probe["hit"] is None:
            ev('ESC', 'PRESS')
            ev('ESC', 'RELEASE')
            return
        x, y = C["mx"] + 30, probe["hit"]
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
        ev('LEFTMOUSE', 'PRESS', x=x, y=y)
        ev('LEFTMOUSE', 'RELEASE', x=x, y=y)
    return (s_open, lambda: None, s_sweep, s_click)


def via_marking(label):
    """Shift+RMB over the mesh, let go over the marking menu's ``label`` item."""
    def s_press():
        ev('MOUSEMOVE', 'NOTHING', x=C["pt"][0], y=C["pt"][1])
        ev('RIGHTMOUSE', 'PRESS', x=C["pt"][0], y=C["pt"][1], shift=True)

    def s_move():
        s = mod(".marking.draw").ACTIVE.get("session")
        target = None
        if s is not None:
            lay, (cx, cy) = s.stack[-1]
            ox, oy = mod(".marking.draw").ACTIVE["origin"]
            it = next((it for it in lay.items if it.label == label), None)
            if it is not None:
                x0, y0, x1, y1 = it.rect
                target = (ox + round(cx + x0 + (x1 - x0) * 0.3), oy + round(cy + (y0 + y1) / 2))
        C["route_found"] = target is not None
        C["at"] = target or C["pt"]
        ev('MOUSEMOVE', 'NOTHING', x=C["at"][0] - 2, y=C["at"][1], shift=True)
        ev('MOUSEMOVE', 'NOTHING', x=C["at"][0], y=C["at"][1], shift=True)

    def s_release():
        ev('RIGHTMOUSE', 'RELEASE', x=C["at"][0], y=C["at"][1], shift=True)
    return (s_press, s_move, s_release)


def mod_steps():
    return __import__("sim")._steps


def case(tag, route, clicked=False, many=False):
    def s_scene():
        scene(clicked, many)

    def s_ran():
        after = state()
        C[tag + "_after"] = after
        print("GUI971", tag, "start", C["start"], "after", len(after[0]), "meshes", after[2:], flush=True)
        check(f"{tag}: the item was found and ran: pieces, object mode ({len(after[0])} meshes, {after[2]})",
              C.get("route_found") and after[2] == 'OBJECT' and len(after[0]) > 1)
        ev('MOUSEMOVE', 'NOTHING', x=C["pt"][0], y=C["pt"][1])
        undo_keys()

    def s_undone():
        got = state()
        print("GUI971", tag, "after one Ctrl+Z", got, flush=True)
        check(f"{tag}: one Ctrl+Z gives back the one mesh {NAME!r} in edit mode with its two faces picked ({got})",
              got == C["start"])
        undo_keys(redo=True)

    def s_redone():
        got = state()
        print("GUI971", tag, "after Ctrl+Shift+Z", len(got[0]), "meshes", got[2:], flush=True)
        check(f"{tag}: Ctrl+Shift+Z gives the separated pieces back ({len(got[0])} meshes, {got[2]})",
              got[0] == C[tag + "_after"][0] and got[2] == 'OBJECT')
    for f in (s_scene, lambda: None, *(clicked_pick() if clicked else ()), *route, lambda: None, lambda: None, s_ran, lambda: None, s_undone, lambda: None,
              s_redone):
        step(f)


@step
def s_setup():
    setup()
    bpy.ops.allset.keymap_activate()
    load_maya_layout()
    bpy.context.preferences.view.show_tooltips = False
    C["clipboard"] = bpy.context.window_manager.clipboard
    ow = mod(".operators.option_windows")
    C["old"] = ow.saved("duplicate_face")
    ow.store("duplicate_face", {"separate": True, "offset": 0.0})


case("menu Duplicate", via_menu("Duplicate"))
case("menu Extract", via_menu("Extract"))
case("marking Duplicate Face", via_marking("Duplicate Face"))
case("marking Extract Faces", via_marking("Extract Faces"))
case("F11 and clicks, menu Duplicate", via_menu("Duplicate"), clicked=True)
case("F11 and clicks, marking Extract Faces", via_marking("Extract Faces"), clicked=True)
case("153 shells, F11 and clicks, menu Duplicate", via_menu("Duplicate"), clicked=True, many=True)


@step
def s_restore():
    mod(".operators.option_windows").store("duplicate_face", C["old"])
    bpy.context.window_manager.clipboard = C["clipboard"]


run(interval=0.25)
