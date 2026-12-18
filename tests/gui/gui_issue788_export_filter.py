"""#788 in a real UI: File > Export All lists the files of the chosen Files of type, like Maya's dialog. It opens on
FBX and lists the .fbx file of the folder; changing Files of type to OBJ, then Alembic, lists that format's file
instead (the browser's own filter follows the menu). File > Import with Best Guess lists every format it reads, and
with OBJ only the .obj file."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, run, setup, step, win  # noqa: E402

GUI_TIMEOUT = 240
SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")
FILES = ("a_788.fbx", "b_788.obj", "c_788.abc", "d_788.txt")
C = {}


def file_browser():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            if a.type == 'FILE_BROWSER' and a.spaces.active.params is not None \
                    and a.spaces.active.active_operator is not None:
                return w, a
    return None, None


def steps():
    return sys.modules["sim"]._steps


def wait(fn, limit=40):
    """True while ``fn`` waits (it runs again next tick) for a browser shown for three ticks."""
    n = C.get("wait_" + fn.__name__, 0)
    shown = C.get("shown_" + fn.__name__, 0) + (file_browser()[0] is not None)
    if shown < 3 and n < limit:
        C["wait_" + fn.__name__], C["shown_" + fn.__name__] = n + 1, shown
        steps().insert(0, fn)
        return True
    return False


def listed(tag):
    """The test files the open browser lists."""
    w, a = file_browser()
    if SHOTS:
        with bpy.context.temp_override(window=w):
            bpy.ops.screen.screenshot(filepath=os.path.join(SHOTS, f"788_{tag}.png"))
    region = next(r for r in a.regions if r.type == 'WINDOW')
    with bpy.context.temp_override(window=w, area=a, region=region):
        bpy.ops.file.select_all(action='SELECT')
        names = sorted(f.relative_path for f in (getattr(bpy.context, "selected_files", None) or [])
                       if f.relative_path in FILES)
        bpy.ops.file.select_all(action='DESELECT')
    return names


def set_type(prop, value):
    """Files of type changed in the browser's side panel."""
    w, a = file_browser()
    with bpy.context.temp_override(window=w, area=a):
        setattr(a.spaces.active.active_operator, prop, value)


def close_browser():
    w, a = file_browser()
    region = next(r for r in a.regions if r.type == 'WINDOW')
    with bpy.context.temp_override(window=w, area=a, region=region):
        bpy.ops.file.cancel()


def closed(fn):
    """True while ``fn`` waits for the browser to close."""
    if file_browser()[0] is not None and C.setdefault("closing_" + fn.__name__, 0) < 20:
        C["closing_" + fn.__name__] += 1
        steps().insert(0, fn)
        return True
    return False


@step
def s_setup():
    setup()


@step
def s_open():
    fio = import_module(MODULE + ".operators.file_io")
    folder = fio.start_folder(bpy.context, 'FBX')
    for name in FILES:
        with open(os.path.join(folder, name), "w") as f:
            f.write("x")
    with bpy.context.temp_override(window=win()):
        bpy.ops.allset.file_export_all('INVOKE_DEFAULT', export_type='FBX')


@step
def s_fbx():
    if wait(s_fbx):
        return
    check("a browser is open", file_browser()[0] is not None)
    names = listed("fbx")
    check(f"Export All opens on FBX and lists the .fbx file ({names})", names == ["a_788.fbx"])
    set_type("export_type", 'OBJ')


@step
def s_obj():
    if wait(s_obj):
        return
    names = listed("obj")
    check(f"Files of type OBJ lists the .obj file ({names})", names == ["b_788.obj"])
    set_type("export_type", 'ABC')


@step
def s_abc():
    if wait(s_abc):
        return
    names = listed("abc")
    check(f"Files of type Alembic lists the .abc file ({names})", names == ["c_788.abc"])
    close_browser()


@step
def s_import():
    if closed(s_import):
        return
    check("the export browser closed", file_browser()[0] is None)
    with bpy.context.temp_override(window=win()):
        bpy.ops.allset.file_import('INVOKE_DEFAULT', import_type='AUTO')


@step
def s_import_list():
    if wait(s_import_list):
        return
    names = listed("import")
    check(f"Import with Best Guess lists every format it reads ({names})",
          names == ["a_788.fbx", "b_788.obj", "c_788.abc"])
    set_type("import_type", 'OBJ')


@step
def s_import_obj():
    if wait(s_import_obj):
        return
    names = listed("import_obj")
    check(f"Import with Files of type OBJ lists the .obj file ({names})", names == ["b_788.obj"])
    close_browser()


@step
def s_end():
    if closed(s_end):
        return
    check("the import browser closed", file_browser()[0] is None)


run(interval=0.15)
