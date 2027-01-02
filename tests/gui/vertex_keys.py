"""The scene of the vertex key GUI tests (#798): a saved file with a grid of 49 keyed vertices, the edits that change
its vertices, and what tells whether every key is on its own vertex."""

import os
import tempfile
from importlib import import_module

import bmesh
import bpy
from sim import MODULE, _steps, check, ev, view3d


def guard():
    return import_module(MODULE + ".operators.point_key_guard")


BASE = os.path.join(tempfile.mkdtemp(), "keyed.blend")


def cloth(name="cloth"):
    return bpy.data.objects[name].data


def verts(name="cloth"):
    me = cloth(name)
    return bmesh.from_edit_mesh(me).verts if me.is_editmode else me.vertices


def push(op, **kw):
    """Run a Blender operator the way a menu does, with its own undo step."""
    return op('EXEC_DEFAULT', True, **kw)


def pick(*numbers):
    me = cloth()
    if not me.is_editmode:
        push(bpy.ops.object.mode_set, mode='EDIT')
        me = cloth()
    bpy.context.tool_settings.mesh_select_mode = (True, False, False)
    bm = bmesh.from_edit_mesh(me)
    for v in bm.verts:
        v.select_set(v.index in numbers)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(me)
    bpy.ops.ed.undo_push(message="Select")


def make_file():
    """A grid of 49 vertices: at frame 1 flat, at frame 10 every vertex 2 + its x high."""
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.context.scene.frame_set(1)
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=6, y_subdivisions=6, size=2)
    ob = bpy.context.view_layer.objects.active
    ob.name = ob.data.name = "cloth"
    pick(*range(49))
    assert bpy.ops.allset.set_key() == {'FINISHED'}
    bpy.context.scene.frame_set(10)
    bm = bmesh.from_edit_mesh(ob.data)
    for v in bm.verts:
        v.co.z = 2 + v.co.x
    bmesh.update_edit_mesh(ob.data)
    assert bpy.ops.allset.set_key() == {'FINISHED'}
    bpy.context.scene.frame_set(1)
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.wm.save_as_mainfile(filepath=BASE)


def wrong(name="cloth"):
    """How many vertices (at frame 1) don't have three playing curves that hold them there and take them to 2 + x."""
    curves = {}
    for fc in guard().vertex_curves(cloth(name)):
        if not fc.mute:
            curves.setdefault(guard().vertex_number(fc), {})[fc.array_index] = fc
    bad = 0
    for i, v in enumerate(verts(name)):
        have = curves.pop(i, {})
        ends = [(v.co.x, v.co.x), (v.co.y, v.co.y), (0.0, 2 + v.co.x)]
        off = len(have) != 3 or abs(v.co.z) > 1e-4 or any(
            abs(have[k].evaluate(f) - want) > 1e-4 for k, pair in enumerate(ends) for f, want in zip((1, 10), pair))
        if off:
            print("  vertex", i, "at", tuple(v.co), "its curves:", {k: (fc.evaluate(1), fc.evaluate(10))
                                                                     for k, fc in have.items()})
        bad += off
    return bad + len(curves)


def played():
    """How many vertices don't come back to their place, or aren't 2 + x high at frame 10."""
    scene = bpy.context.scene
    was = [v.co.copy() for v in verts()]
    scene.frame_set(5)
    scene.frame_set(10)
    up = [v.co.copy() for v in verts()]
    scene.frame_set(1)
    return sum((v.co - a).length > 1e-4 or abs(b.z - 2 - a.x) > 1e-4 for v, a, b in zip(verts(), was, up))


def key(shift=False):
    _area, r = view3d()
    ev('MOUSEMOVE', 'NOTHING', x=r.x + r.width // 2, y=r.y + r.height // 2)
    yield
    ev('Z', 'PRESS', ctrl=True, shift=shift)
    ev('Z', 'RELEASE', ctrl=True, shift=shift)
    yield
    yield


def delete():
    pick(*range(8))
    push(bpy.ops.mesh.delete, type='VERT')
    yield


def delete_key():
    pick(*range(8))
    yield
    _area, r = view3d()
    ev('MOUSEMOVE', 'NOTHING', x=r.x + r.width // 2, y=r.y + r.height // 2)
    yield
    ev('DEL', 'PRESS')
    ev('DEL', 'RELEASE')
    yield


def merge():
    pick(*range(8))
    push(bpy.ops.mesh.merge, type='CENTER')
    yield


def extrude():
    pick(0, 1, 2)
    push(bpy.ops.mesh.extrude_region_move, TRANSFORM_OT_translate={"value": (0, -0.3, 0)})
    yield


def swap():
    """One vertex less and one more: as many as before."""
    pick(3)
    push(bpy.ops.mesh.delete, type='VERT')
    yield
    pick(47)
    push(bpy.ops.mesh.extrude_region_move, TRANSFORM_OT_translate={"value": (0, 0.3, 0)})
    yield


EDITS = (("delete", delete), ("Delete key", delete_key), ("merge", merge), ("extrude", extrude),
         ("delete one, extrude one", swap))


def scene(name, edit, object_mode):
    bpy.ops.wm.open_mainfile(filepath=BASE)
    yield
    yield
    pick()
    yield
    first = len(verts())
    yield from edit()
    yield
    if object_mode:
        push(bpy.ops.object.mode_set, mode='OBJECT')
        yield
    tag = f"{name}, {'object' if object_mode else 'component'} mode"
    after = len(verts())
    edited = [v.co.copy() for v in verts()]
    # the merged vertex moves as the mean of the ones it was made of, which is 2 + its x as well
    check(f"{tag}: the keys are on their vertices", first == 49 and (after != 49 or edit is swap) and not wrong())
    steps, off = 0, 0
    while steps < 6 and (len(verts()) != 49 or not steps or (edit is swap and steps < 3 + object_mode)):
        yield from key()
        steps += 1
        off += wrong()
    check(f"{tag}: after each Ctrl+Z ({steps}) too", len(verts()) == 49 and not off)
    check(f"{tag}: undone, playing moves every vertex as keyed", not played())
    check(f"{tag}: no curve is left over or off", len(guard().all_curves(cloth())) == 147)
    off = 0
    for _ in range(steps):
        yield from key(shift=True)
        off += wrong()
    same = len(verts()) == after and all((v.co - co).length < 1e-4 for v, co in zip(verts(), edited))
    check(f"{tag}: redone, the keys are on their vertices ({off} off)", same and not off)
    check(f"{tag}: redone, playing moves every vertex as keyed", not played())


def run_steps(generator):
    """A step that runs ``generator`` one ``yield`` per tick."""
    def tick():
        try:
            next(generator)
        except StopIteration:
            return
        _steps.insert(0, tick)
    return tick
