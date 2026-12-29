"""A click on a kit menu row that runs a menu command's operator itself is what G repeats next.

The Channel Box's Channels > Freeze menu, opened at the pointer, with a cube at Translate X 3: a click on the row under
the pointer freezes X to 0 as a row's run; with X back at 3, the G key freezes it again and makes no sphere.

The Time Slider's
Set Range to menu, opened at the pointer: a click on the row under the pointer runs Set Range to with the row's mark
(a row's run, not a hotkey's), and Edit > Repeat names Set Range to; before the click it named the Sphere made from
the menu."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, run, setup, step, tap, view3d, win  # noqa: E402

C = {"ran": []}


def mod(name):
    return import_module(MODULE + name)


def override():
    area, region = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=region)


@step
def s_setup():
    C["x"], C["y"] = setup()
    bpy.context.preferences.view.show_tooltips = False
    cls = mod(".operators.time_keys").ALLSET_OT_time_set_range
    real = cls.execute

    def execute(self, context):
        C["ran"].append((self.mode, bool(self.as_row)))
        return real(self, context)
    cls.execute = execute
    C["restore"] = (cls, real)
    with override():
        bpy.ops.allset.menu_item(item="Create/Polygon Primitives/Sphere", clicked=True)
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1, 120
    ev('MOUSEMOVE', 'NOTHING', x=C["x"], y=C["y"])


@step
def s_open():
    C["before"] = mod(".operators.repeat_maya").label(bpy.context)
    with override():
        bpy.ops.wm.call_menu(name="ALLSET_MT_time_slider_range")


@step
def s_hover():
    ev('MOUSEMOVE', 'NOTHING', x=C["x"] + 2, y=C["y"])


@step
def s_wait():
    pass


@step
def s_click():
    ev('LEFTMOUSE', 'PRESS', x=C["x"] + 2, y=C["y"])
    ev('LEFTMOUSE', 'RELEASE', x=C["x"] + 2, y=C["y"])


@step
def s_wait2():
    pass


@step
def s_check():
    cls, real = C["restore"]
    cls.execute = real
    check(f"before the click G names the Sphere ({C['before']})", C["before"] == 'Repeat "Sphere"')
    check(f"the click ran one row of Set Range to ({C['ran']})", len(C["ran"]) == 1)
    if len(C["ran"]) != 1:
        tap('ESC')
        return
    mode, marked = C["ran"][0]
    check("... as a row's run (the row's mark is set)", marked)
    label = mod(".operators.repeat_maya").label(bpy.context)
    check(f"G names the row's command now ({label})", label == 'Repeat "Set Range to"')
    check(f"the row under the pointer is the first one ({mode})", mode == "START_END")


# --- the Channel Box's Freeze menu ----------------------------------------------------------------------------

F = {"ran": []}


def spheres():
    return sum(ob.name.startswith("pSphere") for ob in bpy.context.scene.objects)


def pick(ob):
    for other in bpy.context.scene.objects:
        other.select_set(other is ob)
    bpy.context.view_layer.objects.active = ob


@step
def f_setup():
    with override():
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.allset.menu_item('INVOKE_DEFAULT', True, item="Create/Polygon Primitives/Sphere", clicked=True)
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.mesh.primitive_cube_add()
        cube = bpy.context.object
        cube.name = "frozen"
        cube.location.x = 3.0
        mod(".undo_steps").push("cube")
    pick(cube)
    cls = mod(".operators.freeze").ALLSET_OT_freeze_transform
    real = cls.execute

    def execute(self, context):
        F["ran"].append(bool(self.as_row))
        return real(self, context)
    execute._after_steps = getattr(real, "_after_steps", None)
    cls.execute = execute
    F["restore"] = (cls, real)
    F["spheres"], F["before"] = spheres(), mod(".operators.repeat_maya").label(bpy.context)
    ev('MOUSEMOVE', 'NOTHING', x=C["x"], y=C["y"])


@step
def f_open():
    with override():
        bpy.ops.wm.call_menu(name="ALLSET_MT_cb_freeze")


@step
def f_hover():
    ev('MOUSEMOVE', 'NOTHING', x=C["x"] + 2, y=C["y"])


@step
def f_wait():
    pass


@step
def f_click():
    ev('LEFTMOUSE', 'PRESS', x=C["x"] + 2, y=C["y"])
    ev('LEFTMOUSE', 'RELEASE', x=C["x"] + 2, y=C["y"])


@step
def f_wait2():
    pass


@step
def f_after_click():
    cls, real = F["restore"]
    cls.execute = real
    cube = bpy.data.objects["frozen"]
    F["x"], F["label"] = round(cube.location.x, 4), mod(".operators.repeat_maya").label(bpy.context)
    if not F["ran"]:
        tap('ESC')
    cube.location.x = 3.0
    pick(cube)
    ev('MOUSEMOVE', 'NOTHING', x=C["x"], y=C["y"])
    tap('G')


@step
def f_check():
    cube = bpy.data.objects["frozen"]
    check(f"Freeze: before the click G names the Sphere ({F['before']})", F["before"] == 'Repeat "Sphere"')
    check(f"Freeze: the click ran one row as a row's run ({F['ran']})", F["ran"] == [True])
    check(f"Freeze: the row froze X 3 to 0 ({F['x']})", F["x"] == 0.0)
    check(f"Freeze: G names the freeze now ({F['label']})", F["label"] == 'Repeat "Freeze Transformations"')
    check(f"Freeze: with X back at 3 the G key freezes again ({round(cube.location.x, 4)})",
          round(cube.location.x, 4) == 0.0)
    check(f"Freeze: G made no sphere ({F['spheres']} -> {spheres()})", spheres() == F["spheres"] == 2)


run()
