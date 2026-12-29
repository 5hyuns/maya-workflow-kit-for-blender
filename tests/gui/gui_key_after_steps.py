"""A command run by its real key leaves the undo step's name (the "Undo: <name>" text) and the echoed command (Echo
All Commands) of its menu item, and leaves what G repeats (Edit > Repeat's label) as it was, like Maya.

Create > Polygon Primitives > Sphere from the menu, then real key events over the viewport: Shift+W (Set Key on
Translate), G (a second sphere, no new key), H (Toggle Show/Hide), Z, Ctrl+D; and the menu item Key > Set Key on
Translate, run like a click on its row, which G does repeat."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, load_maya_layout, run, setup, step, view3d, win  # noqa: E402

undo_text = import_module(MODULE + ".command_line.undo_text")
command_line = import_module(MODULE + ".command_line")
runner = import_module(MODULE + ".command_line.runner")
repeat_maya = import_module(MODULE + ".operators.repeat_maya")
ECHO = []


def key(type, **mods):
    names = {"ctrl": "LEFT_CTRL", "shift": "LEFT_SHIFT", "alt": "LEFT_ALT"}
    for m in mods:
        ev(names[m], 'PRESS')
    ev(type, 'PRESS', **mods)
    ev(type, 'RELEASE', **mods)
    for m in mods:
        ev(names[m], 'RELEASE')


def centre():
    _a, region = view3d()
    ev('MOUSEMOVE', 'NOTHING', x=region.x + region.width // 2, y=region.y + region.height // 2)


def override():
    area, region = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=region)


def left():
    """(undo step name, Edit > Repeat label, echoed lines since the last look)."""
    undo_text._scan()
    echo = list(ECHO)
    ECHO.clear()
    return undo_text._stack[-1] if undo_text._stack else None, repeat_maya.label(bpy.context), echo


def spheres():
    return sorted(o.name for o in bpy.context.scene.objects if o.name.startswith("pSphere"))


def pick(ob):
    for other in bpy.context.scene.objects:
        other.select_set(other is ob)
    bpy.context.view_layer.objects.active = ob


def frames(ob, path):
    return sorted({round(k.co.x) for fc in import_module(MODULE + ".compat").id_fcurves(ob)
                   if fc.data_path == path for k in fc.keyframe_points})


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_scene():
    bpy.ops.allset.keymap_activate()
    import_module(MODULE + ".preferences").get().se_echo_all = True
    runner.echo_command = lambda text: ECHO.append(text) or True
    with override():
        bpy.ops.allset.menu_item(item="Create/Polygon Primitives/Sphere", clicked=True)     # what G repeats now
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.mesh.primitive_cube_add(location=(4.0, 0.0, 0.0))
        bpy.context.object.name = "pCube1"
        pick(bpy.context.object)
        bpy.context.scene.frame_set(1)
        bpy.ops.ed.undo_push(message="start")
    ECHO.clear()
    centre()
    key('W', shift=True)


@step
def s_after_shift_w():
    ob = bpy.data.objects["pCube1"]
    name, g, echo = left()
    check(f"Shift+W keyed Translate only at 1 ({frames(ob, 'location')}, {frames(ob, 'scale')})",
          frames(ob, "location") == [1] and frames(ob, "scale") == [])
    check(f"Shift+W: undo step 'Set Key on Translate' ({name})", name == "Set Key on Translate")
    check(f"Shift+W leaves what G repeats as it was ({g}, {spheres()})",
          g == 'Repeat "Sphere"' and spheres() == ["pSphere1"])
    check(f"Shift+W: echo ({echo})", echo == ["bpy.ops.allset.set_key(channels='TRANSLATE')"])
    bpy.context.scene.frame_set(5)
    centre()
    key('G')


@step
def s_after_g():
    ob = bpy.data.objects["pCube1"]
    name, g, _echo = left()
    check(f"G after Shift+W made the second sphere ({spheres()})", spheres() == ["pSphere1", "pSphere2"])
    check(f"G after Shift+W set no key at 5 ({frames(ob, 'location')}, {frames(ob, 'scale')})",
          frames(ob, "location") == [1] and frames(ob, "scale") == [])
    check(f"G: the step and the record are the sphere's ({name}, {g})", name == "Sphere" and g == 'Repeat "Sphere"')
    with override():
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
    pick(ob)
    ECHO.clear()
    centre()
    key('H')


@step
def s_after_h():
    ob = bpy.data.objects["pCube1"]
    name, g, echo = left()
    check(f"H hid pCube1 ({ob.hide_viewport}, {ob.hide_get()})", ob.hide_viewport or ob.hide_get())
    check(f"H: undo step 'Toggle Show/Hide' ({name})", name == "Toggle Show/Hide")
    check(f"H leaves what G repeats as it was ({g})", g == 'Repeat "Sphere"')
    check(f"H: echo ({echo})", echo == ["bpy.ops.allset.visibility(action='TOGGLE')"])
    centre()
    key('Z')


@step
def s_after_undo():
    ob = bpy.data.objects["pCube1"]
    text = command_line._result["text"]
    check(f"Z: 'Undo: Toggle Show/Hide' ({text})", text == "Undo: Toggle Show/Hide")
    check("Z showed pCube1 again", not (ob.hide_viewport or ob.hide_get()))
    ECHO.clear()
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    with override():
        bpy.ops.allset.menu_item(item="Key/Set Key on Translate", clicked=True)     # a click on the menu row
    name, g, echo = left()
    check(f"menu item: the same step name, record and echo ({name}, {g}, {echo})",
          (name, g, echo) == ("Set Key on Translate", 'Repeat "Set Key on Translate"',
                              ["bpy.ops.allset.set_key(channels='TRANSLATE')"]))
    centre()
    key('D', ctrl=True)


@step
def s_after_duplicate():
    name, g, echo = left()
    meshes = sorted(o.name for o in bpy.context.scene.objects if o.type == 'MESH' and o.name not in spheres())
    check(f"Ctrl+D duplicated ({meshes})", len(meshes) == 2)
    check(f"Ctrl+D: undo step 'Duplicate' and echo ({name}, {echo})",
          name == "Duplicate" and echo == ["bpy.ops.allset.duplicate()"])
    check(f"Ctrl+D leaves what G repeats as it was ({g})", g == 'Repeat "Set Key on Translate"')


run()
