"""The vertices of a mesh with vertex keys changed while the kit was switched to Blender (#798): switched back, every key
is on its own vertex, and Ctrl+Z over the change, back past the switch, leaves them there. Also a change made before
switching off, undone after switching back or while switched off."""

import os
import sys
from importlib import import_module

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import vertex_keys as vk  # noqa: E402
from sim import MODULE, check, load_maya_layout, run, setup, step  # noqa: E402

GUI_TIMEOUT = 600
OLDER = vk.BASE.replace("keyed.blend", "older.blend")


def maya(on):
    import_module(MODULE + ".switch").request(on, layout=True)
    for _ in range(4):
        yield


def places():
    return [v.co.copy() for v in vk.verts()]


def same(a, b):
    return len(a) == len(b) and all((x - y).length < 1e-4 for x, y in zip(a, b))


def older_file():
    """The scene as the last version saved it: the notes about the curves are on the mesh only."""
    bpy.ops.wm.open_mainfile(filepath=vk.BASE)
    yield
    yield from maya(False)
    action = vk.cloth().animation_data.action
    for key in [key for key in action.keys() if key.startswith("allset_point_key")]:
        del action[key]
    bpy.ops.wm.save_as_mainfile(filepath=OLDER)
    yield
    yield from maya(True)


def scene(name, edit, object_mode, changed_in, undone_in, older=False):
    if older:
        yield from maya(False)
    bpy.ops.wm.open_mainfile(filepath=OLDER if older else vk.BASE)
    yield
    yield
    flat = places()
    if changed_in == "Blender" and not older:
        yield from maya(False)
    yield from edit()
    yield
    if object_mode:
        vk.push(bpy.ops.object.mode_set, mode='OBJECT')
        yield
    edited = places()
    if changed_in == "Maya":
        yield from maya(False)
    tag = f"{'older file, ' if older else ''}{name} in {changed_in} mode, {'object' if object_mode else 'component'} mode"
    steps = 0
    if undone_in == "Blender":
        while steps < 16 and not same(places(), flat):
            yield from vk.key()
            steps += 1
        yield from maya(True)
        check(f"{tag}, undone in Blender mode: Maya mode on, the keys are on their vertices", not vk.wrong())
        check(f"{tag}, undone in Blender mode: playing moves every vertex as keyed",
              same(places(), flat) and not vk.played())
        return
    yield from maya(True)
    check(f"{tag}: Maya mode on, the keys are on their vertices", same(places(), edited) and not vk.wrong())
    off = 0
    while steps < 16 and not same(places(), flat):
        yield from vk.key()
        steps += 1
        off += vk.wrong()
    check(f"{tag}: after each Ctrl+Z ({steps}) too ({off} off)", same(places(), flat) and not off)
    check(f"{tag}: undone, playing moves every vertex as keyed", not vk.played())
    for _ in range(steps):
        yield from vk.key(shift=True)
    check(f"{tag}: redone, the keys are on their vertices", same(places(), edited) and not vk.wrong())
    check(f"{tag}: redone, playing moves every vertex as keyed", not vk.played())


def everything():
    vk.make_file()
    yield
    for name, edit in vk.EDITS:
        if edit is vk.delete_key:
            continue
        for object_mode in (False, True):
            yield from scene(name, edit, object_mode, "Blender", "Maya")
    yield from older_file()
    for name, edit in (("delete", vk.delete), ("merge", vk.merge)):
        for object_mode in (False, True):
            yield from scene(name, edit, object_mode, "Blender", "Maya", older=True)
    for object_mode in (False, True):
        yield from scene("delete", vk.delete, object_mode, "Maya", "Maya")
        yield from scene("delete", vk.delete, object_mode, "Maya", "Blender")


@step
def s_setup():
    setup()
    load_maya_layout()


step(vk.run_steps(everything()))
run(interval=0.05)
