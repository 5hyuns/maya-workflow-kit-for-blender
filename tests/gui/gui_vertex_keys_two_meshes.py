"""Two meshes that play the same vertex keys (#798), with real S, Ctrl+Z and Ctrl+Shift+Z: one is cut and keyed again
(also when the object has keys), both are cut in one step, one is made whole again in Blender mode, and random edits of
either or both. Keying a mesh whose keys are off never changes the other's keys, and undone all the way both play."""

import os
import random
import sys
from importlib import import_module

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bmesh  # noqa: E402
import bpy  # noqa: E402
import vertex_keys as vk  # noqa: E402
from sim import MODULE, check, ev, load_maya_layout, run, setup, step, view3d  # noqa: E402

GUI_TIMEOUT = 600
BOTH = ("cloth", "twin")


def maya(on):
    import_module(MODULE + ".switch").request(on, layout=False)
    yield
    yield


def make_file(object_keys):
    vk.make_file()
    ob = bpy.data.objects["cloth"]
    if object_keys:
        assert bpy.ops.allset.set_key() == {'FINISHED'}
        assert ob.animation_data.action == ob.data.animation_data.action
    other = ob.copy()
    other.data = ob.data.copy()
    other.name = other.data.name = "twin"
    other.location.x = 4
    bpy.context.scene.collection.objects.link(other)
    other.select_set(False)
    path = vk.BASE.replace("keyed.blend", f"twins{int(object_keys)}.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    return path


def open_file(path):
    bpy.ops.wm.open_mainfile(filepath=path)
    yield
    yield


def pick(names, numbers):
    """Component mode on these meshes with these vertices selected."""
    if {ob.name for ob in bpy.data.objects if ob.mode == 'EDIT'} != set(names):
        if bpy.context.mode != 'OBJECT':
            vk.push(bpy.ops.object.mode_set, mode='OBJECT')
        for ob in bpy.data.objects:
            ob.select_set(ob.name in names)
        bpy.context.view_layer.objects.active = bpy.data.objects[names[0]]
        bpy.ops.ed.undo_push(message="Select objects")
        vk.push(bpy.ops.object.mode_set, mode='EDIT')
    bpy.context.tool_settings.mesh_select_mode = (True, False, False)
    for name in names:
        bm = bmesh.from_edit_mesh(vk.cloth(name))
        for v in bm.verts:
            v.select_set(v.index in numbers)
        bm.select_flush_mode()
        bmesh.update_edit_mesh(vk.cloth(name))
    bpy.ops.ed.undo_push(message="Select")


def press(key):
    _area, r = view3d()
    ev('MOUSEMOVE', 'NOTHING', x=r.x + r.width // 2, y=r.y + r.height // 2)
    yield
    ev(key, 'PRESS')
    ev(key, 'RELEASE')
    yield
    yield


def keys(name):
    return {(fc.data_path, fc.array_index, fc.mute): [tuple(round(x, 5) for x in kp.co) for kp in fc.keyframe_points]
            for fc in vk.guard().vertex_curves(vk.cloth(name))}


def off(name):
    """Its keys are off: nothing plays."""
    return vk.guard().stale(vk.cloth(name)) and not any(not mute for _path, _axis, mute in keys(name))


def whole():
    return all(len(vk.verts(name)) == 49 and not vk.wrong(name) for name in BOTH)


def undo_all(limit=60):
    """Ctrl+Z until the scene is as opened; how many it took."""
    for n in range(limit):
        if bpy.context.mode == 'OBJECT' and all(len(vk.verts(name)) == 49 for name in BOTH) and n and whole():
            return n
        yield from vk.key()
    return limit


def keyed_again(path, object_keys):
    tag = f"object keys {object_keys}, one cut"
    yield from open_file(path)
    pick(("cloth",), (0, 8, 9))
    yield
    yield from press('DEL')
    left = len(vk.verts())
    check(f"{tag}: {left} vertices, its keys are off, the other's play", 46 <= left < 49 and off("cloth") and
          not vk.wrong("twin"))
    pick(("cloth",), range(4))
    yield
    before = keys("twin")
    yield from press('S')
    mine = keys("cloth")
    check(f"{tag}, S: four vertices have keys of its own", len(mine) == 12 and not off("cloth"))
    check(f"{tag}, S: the other's keys are as before", keys("twin") == before)
    changed = 0
    for _turn in range(2):
        for shift in (False, True):
            for _ in range(4):
                yield from vk.key(shift=shift)
                changed += keys("twin") != before
        check(f"{tag}, S: redone, it has its keys", keys("cloth") == mine)
    check(f"{tag}, S: the other's keys stay over Ctrl+Z and Ctrl+Shift+Z ({changed})", not changed)
    yield from undo_all()
    check(f"{tag}: undone all the way both play", whole())
    bpy.context.scene.frame_set(10)
    bpy.context.scene.frame_set(1)
    check(f"{tag}: and after playing", whole())


def both_cut(path, cut_in, played):
    tag = f"both cut in {cut_in} mode, played {played}"
    yield from open_file(path)
    if cut_in == "Blender":
        yield from maya(False)
    pick(BOTH, (0, 8, 9))
    yield
    vk.push(bpy.ops.mesh.delete, type='VERT')
    yield
    if cut_in == "Blender":
        yield from maya(True)
    check(f"{tag}: the keys of both are on their vertices", all(
        len(vk.verts(name)) == 46 and not vk.wrong(name) for name in BOTH))
    if played:
        bpy.context.scene.frame_set(10)
        yield
        bpy.context.scene.frame_set(1)
        yield
    for turn in (1, 2):
        yield from vk.key()
        check(f"{tag}: Ctrl+Z, turn {turn}", whole())
        yield from vk.key(shift=True)
        check(f"{tag}: Ctrl+Shift+Z, turn {turn}", all(
            len(vk.verts(name)) == 46 and not vk.wrong(name) for name in BOTH))
    yield from vk.key()
    vk.push(bpy.ops.object.mode_set, mode='OBJECT')
    yield
    check(f"{tag}: undone, then Object Mode", whole())
    saved = path.replace("twins", "saved")
    bpy.ops.wm.save_as_mainfile(filepath=saved)
    yield from open_file(saved)
    check(f"{tag}: undone, saved and opened", whole())


def whole_in_blender_mode(path):
    for object_mode in (False, True):
        tag = f"cut, undone in Blender mode, {'object' if object_mode else 'component'} mode"
        yield from open_file(path)
        pick(("cloth",), (0, 8, 9))
        yield
        vk.push(bpy.ops.mesh.delete, type='VERT')
        yield
        if object_mode:
            vk.push(bpy.ops.object.mode_set, mode='OBJECT')
            yield
        check(f"{tag}: off before", off("cloth"))
        yield from maya(False)
        for _ in range(1 + object_mode):
            yield from vk.key()
        yield from maya(True)
        check(f"{tag}: on with Maya mode", whole())


def shuffled(path, seed, switching):
    r = random.Random(seed)
    yield from open_file(path)
    log, bad, on = [], [], True

    def look():
        for name in BOTH:
            moved = [fc for fc in vk.guard().vertex_curves(vk.cloth(name)) if not fc.mute]
            if moved and not vk.guard().stale(vk.cloth(name)) and name not in keyed and vk.wrong(name):
                bad.append((list(log), name))
    keyed = set()           # meshes that got keys of their own: ``wrong`` asks for keys on every vertex
    for _ in range(9):
        c = r.random()
        names = r.choice((("cloth",), ("twin",), BOTH))
        if c < 0.45 or not log:
            numbers = r.sample(range(min(len(vk.verts(n)) for n in names)), 3)
            pick(names, numbers)
            yield
            vk.push(bpy.ops.mesh.delete, type='VERT')
            yield
            log.append(("delete", names, numbers))
        elif c < 0.65 and on:
            name = names[0]
            other = BOTH[name == "cloth"]
            pick((name,), range(4))
            yield
            was_off, before = off(name), keys(other)
            yield from press('S')
            log.append(("S", name, was_off))
            if was_off:
                keyed.add(name)
                if keys(other) != before:
                    bad.append((list(log), "the other's keys changed"))
        elif c < 0.9 or not switching:
            back = r.random() < 0.6
            for _ in range(r.randint(1, 4)):
                yield from vk.key(shift=not back)
            log.append("Ctrl+Z" if back else "Ctrl+Shift+Z")
        else:
            on = not on
            yield from maya(on)
            log.append("Maya mode" if on else "Blender mode")
        if on:
            look()
    if not on:
        yield from maya(True)
        look()
    yield from undo_all()
    check(f"random edits {seed}, modes switched {switching}: right at every step {bad[:2]}", not bad)
    check(f"random edits {seed}, modes switched {switching}: undone all the way both play {log if not whole() else ''}",
          whole())


def everything():
    for object_keys in (True, False):
        path = make_file(object_keys)
        yield
        yield from keyed_again(path, object_keys)
    for cut_in in ("Maya", "Blender"):
        for played in (False, True):
            yield from both_cut(path, cut_in, played)
    yield from whole_in_blender_mode(path)
    for seed in range(6):
        for switching in (False, True):
            yield from shuffled(path, seed, switching)


@step
def s_setup():
    setup()
    load_maya_layout()
    bpy.context.preferences.edit.undo_steps = 256       # every step can be undone


step(vk.run_steps(everything()))
run(interval=0.05)
