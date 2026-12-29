"""#1041 in a real UI: the Attribute Editor tab of a cache modifier (a cube reading an Alembic file) draws the cache
file's path with the button that reads the file again, and the Object Path search. The file gets a second object
outside Blender; a click on the button lists it. Shot: the tab."""

import os
import shutil
import sys
import tempfile
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import (MODULE, check, dock_area, dock_region, ev, find_button, load_maya_layout, run, screenshot,  # noqa: E402
                 setup, step, view3d, win)

SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")
C = {}


def mod(name):
    return import_module(MODULE + name)


def redraw():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            a.tag_redraw()


def paths():
    return sorted(p.path for p in C["cache"].object_paths)


def where():
    return dock_area(), dock_region()


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_scene():
    folder = tempfile.mkdtemp(prefix="allset_1041_")
    one, two, work = (os.path.join(folder, n + ".abc") for n in ("one", "two", "work"))
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.object.select_all(action='DESELECT')
        bpy.ops.mesh.primitive_cube_add()
        box = bpy.context.object
        box.name, box.data.name = "box", "boxShape"
        bpy.ops.wm.alembic_export(filepath=one, selected=True)
        bpy.ops.mesh.primitive_uv_sphere_add()
        ball = bpy.context.object
        ball.name, ball.data.name = "ball", "ballShape"
        box.select_set(True)
        bpy.ops.wm.alembic_export(filepath=two, selected=True)
        bpy.data.objects.remove(ball)
        shutil.copyfile(one, work)
        bpy.ops.cachefile.open(filepath=work)
        cache = bpy.data.cache_files[-1]
        md = box.modifiers.new("MeshSequenceCache", 'MESH_SEQUENCE_CACHE')
        md.cache_file = cache
        md.object_path = "/box/boxShape"
        box.select_set(True)
        bpy.context.view_layer.objects.active = box
    C.update(cache=cache, two=two, work=work, box=box.name)
    wm = bpy.context.window_manager
    wm.allset_dock = 'ATTRIBUTE_EDITOR'
    wm.allset_ae_tab = mod(".ui.ae_nodes").modifier_tab_key(box, md)
    wm.allset_ae_kind = wm.allset_ae_tab.split(":", 1)[0]
    redraw()


@step
def s_redraw():
    redraw()


step(find_button(where, lambda path, _cmd: path == "filepath", C, "file", x_frac=0.6))
step(find_button(where, lambda _path, cmd: "cachefile.reload" in cmd, C, "reload", y_from="file"))
step(find_button(where, lambda path, _cmd: path.endswith(".object_path"), C, "path", x_frac=0.6))


@step
def s_rows():
    if SHOTS:
        screenshot(os.path.join(SHOTS, "gui_issue1041_cache_tab.png"))
    check(f"the tab draws the cache file's path ({C.get('file')})", C.get("file") is not None)
    check(f"the row has the button that reads the file again ({C.get('reload')})", C.get("reload") is not None)
    check(f"the tab draws Object Path ({C.get('path')})", C.get("path") is not None)
    if C.get("file") and C.get("path"):
        check("Object Path sits under the file row", C["path"][1] < C["file"][1])
    check(f"the file lists one object ({paths()})", paths() == ["/box/boxShape"])
    shutil.copyfile(C["two"], C["work"])        # the file gets a second object outside Blender
    check("nothing changes until the file is read again", paths() == ["/box/boxShape"])
    if C.get("reload"):
        x, y = C["reload"]
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)    # the button lights up at the next tick; the click comes then


@step
def s_click():
    if C.get("reload"):
        x, y = C["reload"]
        ev('LEFTMOUSE', 'PRESS', x=x, y=y)
        ev('LEFTMOUSE', 'RELEASE', x=x, y=y)


@step
def s_wait():
    redraw()


@step
def s_wait_more():
    redraw()


@step
def s_wait_read():
    redraw()


@step
def s_reloaded():
    check(f"a click on the button lists the new object ({paths()})", paths() == ["/ball/ballShape", "/box/boxShape"])
    md = bpy.data.objects[C["box"]].modifiers["MeshSequenceCache"]
    check("the modifier keeps its object path", md.object_path == "/box/boxShape")
    bpy.context.window_manager.allset_dock = 'CHANNEL_BOX'


run(interval=0.3)
