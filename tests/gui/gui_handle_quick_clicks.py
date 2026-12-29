"""Quick Shift+clicks on a Move, Rotate or Scale handle in component mode: two or three clicks leave the mesh, the
selection and the undo steps as they were, however soon the next press comes; a click and a quick Shift+drag after it
extrude once, and one Undo takes that back. The presses follow each other with no gap at all, 20 ms or 30 ms after
the release.

Hard scenes left out (here and in the single clicks of gui_step26_smart_extrude), each with its reason: a hidden
object, the active object outside the selection: component mode has neither; a moved pivot, a parent, a constraint,
quaternion rotation, a locked channel, an animation layer, a scene in another length unit: they move the handle or
the object, and the click neither reads nor writes a channel or a length; joints: the click picks the joint there, a
rule of its own (gui_joint_manip_drag).

OPEN, not run here because it depends on the timing: in object mode a second Shift+press 20 or 30 ms after a
Shift+click's release can leave one set of copies (none from 40 ms on). A click there goes on to the selection and is
undone together with the copies, which can't be done from inside the next press."""

import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from handle_strip import PICK_BEFORE, TOOLS, aim, found, middle, on_screen, pick, strip_scene, v3d_override  # noqa: E402
from sim import check, ev, run, setup, step, tap  # noqa: E402
from mathutils import Vector  # noqa: E402

GUI_TIMEOUT = 500
C = {}
HOLD = 0.03
PICKS = {'EDGE': (1, 5), 'FACE': (0, 4)}
EXTRUDED = {'EDGE': (22, 31, 10), 'FACE': (26, 41, 16)}
GAPS = (0.0, 0.02, 0.03)


@step
def s_setup():
    x, y = setup()
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
    tap('F11')


def quick(tool, kind, clicks, gap, drag):
    """Steps: ``clicks`` Shift+clicks ``gap`` seconds apart, with ``drag`` a Shift+drag after them; look; undo."""
    name = f"{tool} {kind}: {clicks} Shift+click(s){' and a drag' if drag else ''}, {round(gap * 1000)} ms apart"

    def s_scene():
        strip_scene(kind, PICKS[kind])
        with v3d_override():
            bpy.ops.wm.tool_set_by_id(name=TOOLS[tool])

    def s_pick():
        pick(kind, PICKS[kind])
        aim(tool, kind, PICKS[kind], 2.0)
        C["found"] = found(kind)

    def s_go():
        # Rotate: on the ring that faces the view, up and to the right, where no other ring crosses it
        out = Vector((2.0, 0, 0)) if tool != 'ROTATE' else Vector((2.0 * 0.5 ** 0.5, 0, 2.0 * 0.5 ** 0.5))
        at = on_screen(middle(kind, PICKS[kind]) + out)
        x, y = int(at.x), int(at.y)
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
        ev('MOUSEMOVE', 'NOTHING', x=x + 1, y=y)
        x += 1
        ev('LEFT_SHIFT', 'PRESS', shift=True)
        todo = []
        for _i in range(clicks):
            todo += [('PRESS', 0, HOLD), ('RELEASE', 0, gap)]
        if drag:
            todo.append(('PRESS', 0, HOLD))
            todo += [('MOVE', d, 0.03) for d in (6, 15, 30, 45, 60)]
            todo.append(('RELEASE', 60, 0.0))

        def fire():
            while todo:
                what, d, wait = todo.pop(0)
                # off along the handle, and for the Rotate ring round it
                here = (x - round(d * 0.7), y + round(d * 0.7)) if tool == 'ROTATE' else (x + d, y)
                if what == 'MOVE':
                    ev('MOUSEMOVE', 'NOTHING', x=here[0], y=here[1], shift=True)
                else:
                    ev('LEFTMOUSE', what, x=here[0], y=here[1], shift=True)
                if wait:
                    return wait
            return None
        bpy.app.timers.register(fire, first_interval=0.2)

    def s_wait():
        pass

    def s_look():
        ev('LEFT_SHIFT', 'RELEASE')
        now = found(kind)
        if drag:
            check(f"{name}: extruded once and moved ({now})", now[0] == EXTRUDED[kind] and now[1] != C["found"][1])
        else:
            check(f"{name}: nothing changes ({C['found']} -> {now})", now == C["found"])

    def s_undo():
        with v3d_override():
            bpy.ops.ed.undo()

    def s_undone():
        now = found(kind)
        if drag:
            check(f"{name}: one Undo takes the extrusion back ({now})", now[:2] == C["found"][:2])
        else:
            check(f"{name}: no undo step ({now})", now[:2] == ((18, 25, 8), [PICK_BEFORE[kind]]))
    for fn in (s_scene, s_pick, s_go, s_wait, s_wait, s_look, s_undo, s_undone):
        step(fn)


for a_tool in ('MOVE', 'SCALE', 'ROTATE'):
    for a_kind in ('EDGE', 'FACE'):
        for a_gap in GAPS:
            quick(a_tool, a_kind, 2, a_gap, False)
        quick(a_tool, a_kind, 3, 0.02, False)
        quick(a_tool, a_kind, 1, 0.0, True)
        quick(a_tool, a_kind, 1, 0.02, True)

run(interval=0.3)
