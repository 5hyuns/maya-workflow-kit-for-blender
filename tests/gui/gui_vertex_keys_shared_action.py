"""A mesh with vertex keys whose object has keys in the same Action, and two meshes on one slot of an Action (#798):
vertices go in two steps, before or after switching to Blender, then real Ctrl+Z and Ctrl+Shift+Z over all of it,
twice. The keys are on their vertices after every step (of two meshes on one slot the cut one plays nothing
until it is whole again) and no Action is made."""

import os
import sys
from importlib import import_module

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import vertex_keys as vk  # noqa: E402
from sim import MODULE, check, load_maya_layout, run, setup, step  # noqa: E402

GUI_TIMEOUT = 600


def maya(on):
    import_module(MODULE + ".switch").request(on, layout=False)
    yield
    yield


def make_file(kind):
    vk.make_file()
    ob = bpy.data.objects["cloth"]
    if kind == "object":
        for frame, x in ((1, 0.0), (10, 3.0)):
            bpy.context.scene.frame_set(frame)
            ob.location.x = x
            assert bpy.ops.allset.set_key() == {'FINISHED'}
        bpy.context.scene.frame_set(1)
        assert ob.animation_data.action == ob.data.animation_data.action
    else:
        other = ob.copy()
        other.data = ob.data.copy()
        other.name = other.data.name = "twin"
        bpy.context.scene.collection.objects.link(other)
        other.select_set(False)
    path = vk.BASE.replace("keyed.blend", f"{kind}.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    return path


def right(kind, actions):
    if len(bpy.data.actions) != actions:
        return False
    if kind == "object" or len(vk.verts()) == 49:
        return not vk.wrong()
    guard = vk.guard()
    return guard.stale(vk.cloth()) and not guard.vertex_curves(vk.cloth()) and not any(
        fc.mute for fc in guard.vertex_curves(bpy.data.objects["twin"].data))


def scene(kind, path, object_mode, changed_in):
    bpy.ops.wm.open_mainfile(filepath=path)
    yield
    yield
    actions = len(bpy.data.actions)
    if changed_in == "Blender":
        yield from maya(False)
    steps = 0
    for numbers in (range(8), (3, 20)):
        vk.pick(*numbers)
        yield
        vk.push(bpy.ops.mesh.delete, type='VERT')
        yield
        steps += 2
        if object_mode:
            vk.push(bpy.ops.object.mode_set, mode='OBJECT')
            yield
            steps += 1
    if changed_in == "Blender":
        yield from maya(True)
    tag = f"{kind}, cut in {changed_in} mode, {'object' if object_mode else 'component'} mode"
    check(f"{tag}: the keys are on their vertices", len(vk.verts()) == 39 and right(kind, actions))
    for turn in (1, 2):
        for shift in (False, True):
            wrong = []
            for n in range(steps):
                yield from vk.key(shift=shift)
                if not right(kind, actions):
                    wrong.append(n + 1)
            check(f"{tag}: {'Ctrl+Shift+Z' if shift else 'Ctrl+Z'} x {steps}, turn {turn}, wrong after {wrong}",
                  not wrong and len(vk.verts()) == (39 if shift else 49))
            if kind == "object" or not shift:
                check(f"{tag}: playing moves every vertex as keyed", not vk.played())
    if kind == "object":
        bpy.context.scene.frame_set(10)
        check(f"{tag}: the object still moves", abs(bpy.data.objects["cloth"].location.x - 3) < 1e-4)


def everything():
    for kind in ("object", "one slot"):
        path = make_file(kind)
        yield
        for changed_in in ("Maya", "Blender"):
            for object_mode in (False, True):
                yield from scene(kind, path, object_mode, changed_in)


@step
def s_setup():
    setup()
    load_maya_layout()


step(vk.run_steps(everything()))
run(interval=0.05)
