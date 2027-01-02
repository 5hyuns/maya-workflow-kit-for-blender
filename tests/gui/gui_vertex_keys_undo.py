"""Undo and redo after the vertices of a mesh with vertex keys changed (#798), in a file just opened, with Ctrl+Z: every
key is on its own vertex again after each step, and playing moves each vertex the way it was keyed. Blender brings the
mesh back from the file's first undo step here and leaves the Action, which a run without a window doesn't show."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vertex_keys as vk  # noqa: E402
from sim import load_maya_layout, run, setup, step  # noqa: E402

GUI_TIMEOUT = 420


def everything():
    vk.make_file()
    yield
    for name, edit in vk.EDITS:
        for object_mode in (False, True):
            yield from vk.scene(name, edit, object_mode)


@step
def s_setup():
    setup()
    load_maya_layout()


step(vk.run_steps(everything()))
run(interval=0.05)
