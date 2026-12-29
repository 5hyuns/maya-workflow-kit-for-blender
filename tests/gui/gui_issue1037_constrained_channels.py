"""Issue #1037 in a real UI: a cube parent-constrained to a sphere (Constrain > Parent, the menu item), then the
sphere moved 2 along X. After the window has redrawn, the cube's Translate X reads 2 in the Channel Box field, in the
Attribute Editor field and through getAttr, like Maya: the value the constraint gives, not the cube's own value under
the constraint. A value then given to Translate X (the Channel Box field, the Attribute Editor field, setAttr)
becomes the cube's own value under the constraint: after a redraw every field still reads 2 and the cube has not moved.
At last a middle drag of 100
pixels in the view with Translate X picked, Auto Key on and a key from before the constraint at frame 1: a key at frame
10 that counts from the 2 it shows, the cube where its constraint puts it. Screenshots with ALLSET_GUI_SHOTS (or
--shots)."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, dock_area, ev, run, screenshot, setup, step, view3d, win  # noqa: E402

SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")


def shot(name):
    if SHOTS:
        screenshot(os.path.join(SHOTS, name))


def cb():
    return import_module(MODULE + ".ui.channel_box")


def cmds():
    return import_module(MODULE + ".command_line.cmds_shim")


def redraw():
    for a in win().screen.areas:
        a.tag_redraw()


def fields():
    cube = bpy.data.objects["pCube1"]
    store = bpy.context.scene.allset_cb
    return {"Channel Box": float(store.tx_text), "Attribute Editor": float(cube.allset_ae_tx_text),
            "Channel Box row": float(cb().cb_entry.format_value(cb().channel_value(cube, "tx"),
                                                               cb().entry_kind(cube, "tx"), bpy.context.scene))}


@step
def s_setup():
    setup()
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.mesh.primitive_uv_sphere_add()
        sphere = bpy.context.view_layer.objects.active
        sphere.name = "pSphere1"
        bpy.ops.mesh.primitive_cube_add()
        cube = bpy.context.view_layer.objects.active
        cube.name = "pCube1"
        dag = import_module(MODULE + ".operators.dag")
        bpy.context.scene.frame_set(1)
        cmds().setKeyframe("pCube1", at="translateX", t=1)
        dag.set_picked(bpy.context, [sphere, cube])       # the sphere, then the cube (the lead)
        bpy.context.view_layer.objects.active = cube
        check("Constrain > Parent runs", bpy.ops.allset.menu_item(item="Constrain/Parent") == {'FINISHED'})
        dag.set_picked(bpy.context, [cube])
        bpy.context.view_layer.objects.active = cube
    cb().set_selected_channels([])
    dock_area('CHANNEL_BOX')
    redraw()


@step
def s_constrained():
    cube = bpy.data.objects["pCube1"]
    check("Translate X is a constrained channel", "tx" in cb().constrained_keys(cube))
    lead = cb().lead(bpy.context)
    check(f"the cube is the lead ({getattr(lead, 'name', None)})", lead == cube)
    got = fields()
    check(f"before the target moves every field reads 0 ({got})", all(abs(v) < 1e-4 for v in got.values()))
    bpy.data.objects["pSphere1"].location.x = 2.0          # the target moves; nothing updates the scene by script
    redraw()


@step
def s_wait():
    redraw()


@step
def s_moved():
    cube = bpy.data.objects["pCube1"]
    shot("issue1037_channel_box.png")
    got = fields()
    check(f"the cube followed its target (world X {cube.matrix_world.translation.x:.4f})",
          abs(cube.matrix_world.translation.x - 2.0) < 1e-4)
    for name, value in got.items():
        check(f"{name}: Translate X reads 2 ({value})", abs(value - 2.0) < 1e-4)
    value = cmds().getAttr("pCube1.translateX")
    check(f"getAttr reads 2 ({value})", abs(value - 2.0) < 1e-4)
    check("the cube's own value under the constraint is still 0", abs(cube.location.x) < 1e-6)
    dock_area('ATTRIBUTE_EDITOR')
    redraw()


@step
def s_attribute_editor():
    shot("issue1037_attribute_editor.png")
    got = fields()
    for name, value in got.items():
        check(f"with the Attribute Editor open, {name}: Translate X reads 2 ({value})", abs(value - 2.0) < 1e-4)
    dock_area('CHANNEL_BOX')
    redraw()


def typed(name, give):
    """Two steps: ``give`` a value to the constrained Translate X, then (a redraw later) what shows has not changed."""
    def s_give():
        give()
        redraw()

    def s_kept():
        cube = bpy.data.objects["pCube1"]
        got = fields()
        for place, value in got.items():
            check(f"after {name} gave 5, {place}: Translate X still reads 2 ({value})", abs(value - 2.0) < 1e-4)
        check(f"after {name} the cube is where its constraint puts it (world X {cube.matrix_world.translation.x:.4f})",
              abs(cube.matrix_world.translation.x - 2.0) < 1e-4)
        check(f"after {name} the cube's own value under the constraint is 5 ({cube.location.x:.4f})",
              abs(cube.location.x - 5.0) < 1e-6)
        cube.location.x = 0.0

    s_give.__name__ = f"s_give_{name.replace(' ', '_')}"
    s_kept.__name__ = f"s_kept_{name.replace(' ', '_')}"
    step(s_give)
    step(s_kept)


typed("the Channel Box field", lambda: setattr(bpy.context.scene.allset_cb, "tx_text", "5"))
typed("the Attribute Editor field", lambda: setattr(bpy.data.objects["pCube1"], "allset_ae_tx_text", "5"))
typed("setAttr", lambda: cmds().setAttr("pCube1.translateX", 5.0))


def view_point(px=0):
    _area, region = view3d()
    return region.x + int(region.width * 0.3) + px, region.y + int(region.height * 0.3)


@step
def s_key():
    scene = bpy.context.scene
    scene.frame_set(10)
    scene.allset_auto_key = True
    cb().set_selected_channels(["tx"])
    x, y = view_point()
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
    redraw()


@step
def s_press():
    x, y = view_point()
    ev('MIDDLEMOUSE', 'PRESS', x=x, y=y)


for px in (20, 40, 60, 80, 100):
    def s_drag(px=px):
        x, y = view_point(px)
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
    s_drag.__name__ = f"s_drag_{px}"
    step(s_drag)


@step
def s_release():
    x, y = view_point(100)
    ev('MIDDLEMOUSE', 'RELEASE', x=x, y=y)


step(s_wait)


@step
def s_dragged():
    cube = bpy.data.objects["pCube1"]
    times = cmds().keyframe("pCube1", q=True, at="translateX", tc=True)
    keys = cmds().keyframe("pCube1", q=True, at="translateX", vc=True)
    # the drag itself is less than 2 long (100 pixels in this view), so a key counted from 0 stays below 2
    check(f"the middle drag set one key at frame 10, counted from 2 ({times} {keys})",
          list(times) == [1.0, 10.0] and abs(keys[0]) < 1e-4 and 3.0 < keys[1] < 4.0)
    check(f"after the middle drag the cube is where its constraint puts it ({cube.matrix_world.translation.x:.4f})",
          abs(cube.matrix_world.translation.x - 2.0) < 1e-4)
    bpy.context.scene.allset_auto_key = False

run()
