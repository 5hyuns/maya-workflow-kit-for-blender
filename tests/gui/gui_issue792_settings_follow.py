"""#792 in a real UI: Blender tells the kit when a setting is changed in its own menus, and the kit's control follows:
mirror flags, Auto Keying, Grid Scale, Absolute Grid Snap; the Outliner's eye on a member of a layer with V off;
also after a file load."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, run, setup, step, view3d, win  # noqa: E402


def mod(name):
    return import_module(f"{MODULE}.{name}")


def ov():
    area, region = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=region)


def ts():
    return bpy.context.scene.tool_settings


def toggle(path):
    """The same change as a click on Blender's own check box."""
    with ov():
        bpy.ops.wm.context_toggle(data_path=path)


def wait(n=2):
    for i in range(n):
        def s_wait():
            pass
        s_wait.__name__ = f"s_wait_{i}"
        step(s_wait)


def settings_round(tag):
    """Every followed setting once; ``tag``: when."""
    sym = mod("operators.symmetry")

    @step
    def s_cube():
        sc = bpy.context.scene
        with ov():
            bpy.ops.mesh.primitive_cube_add()
            bpy.ops.wm.tool_set_by_id(name="builtin.move", space_type='VIEW_3D')
        sym.set_mode(sc.allset_symmetry, "OFF")
        sc.allset_auto_key = False
        snap = mod("operators.snap_align")
        snap.set_step_snap(ts(), 'TRANSLATE', 'RELATIVE')
        mod("operators.option_windows").store("grid_options", None)
        mod("ui.maya_grid").set_grid(view3d()[0].spaces.active, True)
        mod("operators.units").sync_grid()
    wait()

    @step
    def s_change():
        with ov():
            bpy.context.object.data.use_mirror_z = True
        toggle("tool_settings.use_keyframe_insert_auto")
        toggle("tool_settings.use_snap_grid_absolute")
        view3d()[0].spaces.active.overlay.grid_scale *= 2
    wait(3)

    @step
    def s_followed():
        sc = bpy.context.scene
        mode = sym.mode_of(sc.allset_symmetry)
        check(f"{tag}: Mirror Z in Object Data turns Symmetry on ({mode})", mode == "OBJECT_Z")
        check(f"{tag}: Blender's Auto Keying turns the kit's Auto Key on and goes off",
              sc.allset_auto_key and not ts().use_keyframe_insert_auto)
        snap = mod("operators.snap_align").step_snap_mode(ts(), 'TRANSLATE')
        check(f"{tag}: Absolute Grid Snap is the Move Tool's Step Snap ({snap})", snap == 'ABSOLUTE')
        g = mod("operators.option_windows_display").grid_settings()
        check(f"{tag}: Grid Scale doubles the Maya grid ({g['size']}, {g['spacing']})",
              (g["size"], g["spacing"]) == (24.0, 10.0))
        with ov():
            bpy.ops.object.mode_set(mode='EDIT')
    wait()

    @step
    def s_edit():
        check(f"{tag}: Edit Mode keeps the mirror", bpy.context.object.data.use_mirror_z)
        with ov():
            bpy.ops.object.mode_set(mode='OBJECT')
            bpy.ops.wm.tool_set_by_id(name="builtin.rotate", space_type='VIEW_3D')
    wait()

    @step
    def s_back_to_move():
        with ov():
            bpy.ops.wm.tool_set_by_id(name="builtin.move", space_type='VIEW_3D')
    wait(3)

    @step
    def s_kept():
        check(f"{tag}: Absolute Grid Snap is still on after a tool change", ts().use_snap_grid_absolute)
        mod("operators.option_windows").store("grid_options", None)
        mod("operators.units").sync_grid()
        bpy.context.scene.allset_auto_key = False


@step
def s_setup():
    setup()


settings_round("new scene")


@step
def s_layer():
    le = mod("ui.layer_editor")
    ob = bpy.context.object
    coll = le.new_layer(bpy.context.scene, [ob])
    coll.allset_layer.visible = False


wait()


@step
def s_eye():
    ob = next(o for o in bpy.context.scene.objects if mod("ui.layer_editor").layer_of(o, bpy.context.scene))
    check("V off hides the member", ob.hide_get())
    ob.hide_set(False)


wait()


@step
def s_eye_checked():
    ob = next(o for o in bpy.context.scene.objects if mod("ui.layer_editor").layer_of(o, bpy.context.scene))
    check("the eye can't show a member while V is off", ob.hide_get())


@step
def s_load():
    path = os.path.join(bpy.app.tempdir, "issue792.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
    with bpy.context.temp_override(window=win()):
        bpy.ops.wm.open_mainfile(filepath=path)


wait(12)
settings_round("after a file load")

run()
