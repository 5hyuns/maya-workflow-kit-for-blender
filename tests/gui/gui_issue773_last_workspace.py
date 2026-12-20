"""#773 in a real UI: a workspace the user saved is the one Blender starts in, New Scene keeps and a file opened in
another layout shows; also after a real restart; a default scene keeps its own workspace; deleting it goes back to
Maya Classic."""

import json
import os
import subprocess
import sys
from importlib import import_module
from pathlib import Path

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, load_maya_layout, run, screenshot, setup, step, win  # noqa: E402

GUI_TIMEOUT = 300
SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")
C = {}


def mod(name):
    return import_module(f"{MODULE}.{name}")


def wait(n=3):
    for i in range(n):
        def s_wait():
            pass
        s_wait.__name__ = f"s_wait_{i}"
        step(s_wait)


def mine():
    return mod("ui.user_workspaces").user_name(win().workspace)


def template():
    return mod("switch").template_of(win().workspace)


def start():
    """Blender starting: its startup file, then the start hook."""
    bpy.ops.wm.read_homefile()
    fs = mod("first_start")
    fs._armed[0] = True
    fs._on_load_post()


@step
def s_setup():
    setup()
    assert '/tmp/' in Path(bpy.utils.user_resource('CONFIG')).as_posix()
    C["folder"] = Path(bpy.utils.user_resource('CONFIG')).parent
    C["blend"] = str(C["folder"] / "other_layout773.blend")
    bpy.ops.wm.save_as_mainfile(filepath=C["blend"])
    bpy.ops.wm.read_homefile()
    mod("preferences").get().start_in_maya_layout = True
    load_maya_layout()


wait()


@step
def s_animation():
    mod("ui.workspaces").activate(bpy.context, win(), "Animation")


wait()


@step
def s_start_animation():
    check(f"Animation shows ({win().workspace.name})", template() == "Animation")
    start()


wait()


@step
def s_save():
    check(f"#773: Blender starts in the workspace used last ({win().workspace.name})", template() == "Animation")
    C["default"] = str(C["folder"] / "default773.blend")
    bpy.ops.wm.save_as_mainfile(filepath=C["default"], copy=True)
    with bpy.context.temp_override(window=win()):
        bpy.ops.allset.save_workspace_as('EXEC_DEFAULT', name="Mine")


wait()


@step
def s_start_mine():
    check(f"the saved workspace is the current one ({win().workspace.name})", mine() == "Mine")
    start()


wait()


@step
def s_mine():
    check(f"#773: Blender starts in the saved workspace ({win().workspace.name})", mine() == "Mine")
    if SHOTS:
        screenshot(os.path.join(SHOTS, "issue773_started.png"))
    mod("first_start").new_maya_scene()


wait()


@step
def s_new():
    check("New Scene keeps it", mine() == "Mine")
    bpy.ops.wm.open_mainfile(filepath=C["blend"], load_ui=True)


wait(5)


@step
def s_opened():
    check(f"a file opened in another layout shows it ({win().workspace.name})", mine() == "Mine" and bpy.data.filepath)
    ow = mod("operators.option_windows")
    window = ow.find_path("File/New Scene")
    ow.store(window.key, {**window.defaults(), "use_default_scene": True, "default_scene": C["default"]})
    start()


wait()


@step
def s_default():
    check(f"a default scene shows the workspace it was saved in ({win().workspace.name})", template() == "Animation")
    mod("operators.option_windows").store(mod("operators.option_windows").find_path("File/New Scene").key, None)
    check(f"the last one is still the saved one ({mod('switch').remembered_workspace()})",
          mod("switch").remembered_workspace() == "user:Mine")


@step
def s_restart():
    bpy.ops.wm.save_userpref()
    folder = C["folder"]
    result, script = folder / "restart773.json", folder / "restart773.py"
    script.write_text('''import bpy, json, os
from importlib import import_module
from pathlib import Path
def inspect():
    window = bpy.context.window_manager.windows[0]
    name = import_module(os.environ['ALLSET_MODULE'] + '.ui.user_workspaces').user_name(window.workspace)
    Path(os.environ['ALLSET_STARTUP_RESULT']).write_text(json.dumps([name, window.workspace.name]))
    bpy.ops.wm.quit_blender()
bpy.app.timers.register(inspect, first_interval=3.0, persistent=True)
''', encoding='utf-8')
    child = subprocess.run([bpy.app.binary_path, '--window-geometry', '0', '0', '1600', '900', '--python', str(script)],
                           env=dict(os.environ, ALLSET_STARTUP_RESULT=str(result)), stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
    data = json.loads(result.read_text()) if result.exists() else None
    check(f"#773: after a real restart too ({data}, exit {child.returncode})", data == ["Mine", "Mine"])
    mod("first_start").new_maya_scene()


wait()


@step
def s_delete():
    mod("ui.user_workspaces").activate(bpy.context, win(), "Mine")


wait()


@step
def s_deleted():
    with bpy.context.temp_override(window=win()):
        bpy.ops.allset.delete_workspace('EXEC_DEFAULT')


wait()


@step
def s_after_delete():
    check(f"Maya Classic after Delete ({win().workspace.name})", template() == "General")
    check("and at the next start", mod("switch").remembered_workspace() == "General")
    mod("preferences").get().property_unset("start_in_maya_layout")
    bpy.ops.wm.save_userpref()


run()
