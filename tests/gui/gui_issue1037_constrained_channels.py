"""Issue #1037 in a real UI: a cube parent-constrained to a sphere (Constrain > Parent, the menu item), then the
sphere moved 2 along X. After the window has redrawn, the cube's Translate X reads 2 in the Channel Box field, in the
Attribute Editor field and through getAttr, like Maya: the value the constraint gives, not the cube's own value under
the constraint. Screenshots with ALLSET_GUI_SHOTS (or --shots)."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, dock_area, run, screenshot, setup, step, view3d, win  # noqa: E402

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


run()
