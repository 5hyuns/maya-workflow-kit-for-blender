# SPDX-License-Identifier: GPL-3.0-or-later
"""Navigating a view that looks through a camera is no undo step (#775), like Maya's camera moves.

A view that looks through a camera (Look Through Selected, a panel's own camera) moves that camera when it is
tumbled, tracked, dollied, zoomed or framed (#9). In Maya those moves are not undoable, and an undo of anything else
leaves the camera where the view put it. Here:

- the kit's own moves (Alt+RMB dolly, F / A) push no undo step, nor does Blender's mouse-wheel zoom / pan (noted by
  ``allset.camera_wheel_note`` in front of it);
- Blender's tumble / track push one when they end while the view's Lock Camera to View is on, so
  ``allset.camera_nav_watch`` sits in front of them and turns it off for the event that ends them (a timer of the
  same main-loop pass turns it back on before anything is drawn, like ``marquee.py``'s X-ray);
- an undo / redo brings back the camera as an older undo step saved it, which is where it was before the views
  moved it (they save nothing). So the kit keeps a short list of the view moves of each camera (where a run of moves
  began, where it ended), and after an undo / redo that brings a camera back to where such a run began, puts it where
  that run ended: an undo of anything else leaves the camera where the views put it, and an undo of an edit of the
  camera itself (moved like any object) puts it back where the views had left it before that edit. Runs follow
  each other (a run that began where another ended), as an undo step can hold a place between two runs.
"""

import bpy
from bpy.app.handlers import persistent
from mathutils import Matrix

from .. import live_refs

EPS = 1e-6
NAV_MODALS = {"VIEW3D_OT_rotate", "VIEW3D_OT_move", "VIEW3D_OT_zoom"}
END_EVENTS = {'LEFTMOUSE', 'MIDDLEMOUSE', 'RIGHTMOUSE'}
SHIFT_KEYS = {'LEFT_SHIFT', 'RIGHT_SHIFT'}

MAX_RUNS = 32
# camera name -> [[values when a run of view moves began, values the run left it at], ...] oldest first
_moves = {}


def target(cam):
    """The object a view move changes: the camera, or its top parent with Camera Parent Lock on."""
    ob = cam
    if getattr(cam, "use_camera_lock_parent", False):
        while ob.parent is not None:
            ob = ob.parent
    return ob


def values(cam):
    """(moved object name, its local matrix, lens, orthographic scale) of ``cam``."""
    ob = target(cam)
    data = cam.data if cam.type == 'CAMERA' else None
    return (ob.name, tuple(v for row in ob.matrix_basis for v in row),
            data.lens if data is not None else 0.0, data.ortho_scale if data is not None else 0.0)


def same(a, b):
    if a is None or b is None or a[0] != b[0]:
        return False
    return all(abs(x - y) <= EPS for x, y in zip(a[1], b[1])) and abs(a[2] - b[2]) <= EPS \
        and abs(a[3] - b[3]) <= EPS


def put(cam, vals):
    ob = bpy.data.objects.get(vals[0])
    if ob is None:
        return
    m = vals[1]
    ob.matrix_basis = Matrix([m[0:4], m[4:8], m[8:12], m[12:16]])
    if cam.type == 'CAMERA':
        cam.data.lens = vals[2]
        cam.data.ortho_scale = vals[3]


def begin(cam):
    """A view starts moving ``cam``: remember where it was (kept over a run of moves with nothing between)."""
    if cam is None:
        return
    now = values(cam)
    runs = _moves.setdefault(cam.name, [])
    if runs and same(runs[-1][0], now) and same(runs[-1][1], now):
        return                  # the last run did not move it: start this one there
    runs.append([now, now])
    del runs[:-MAX_RUNS]


def end(cam):
    """A view move of ``cam`` ended: remember where it left it."""
    if cam is None:
        return
    runs = _moves.get(cam.name)
    if runs:
        runs[-1][1] = values(cam)


def view_camera(context):
    """The camera the view of ``context`` looks through, or None (not a camera view)."""
    space, rv3d = context.space_data, context.region_data
    if space is None or space.type != 'VIEW_3D' or rv3d is None or rv3d.view_perspective != 'CAMERA':
        return None
    from .view_frame import view_camera as _cam
    return _cam(context, space)


# --- undo / redo -------------------------------------------------------------------------------------------------

@persistent
def _post(*_args):
    for name in list(_moves):
        cam = bpy.data.objects.get(name)
        if cam is None:
            continue           # not in this undo step: its runs stay for a step that has it
        now = values(cam)
        to, seen = now, [now]
        while True:             # follow the runs from the place the undo brought back to where the views left it
            nxt = next((e for b, e in reversed(_moves[name]) if same(to, b) and not same(e, to)), None)
            if nxt is None or any(same(nxt, v) for v in seen):
                break
            to = nxt
            seen.append(to)
        if not same(to, now):
            put(cam, to)


# --- Blender's tumble / track ------------------------------------------------------------------------------------

def watch(context):
    """Start ``allset.camera_nav_watch`` in front of the Blender navigation just started, in a view that looks
    through a camera with Lock Camera to View on."""
    space = context.space_data
    cam = view_camera(context)
    if cam is None or not space.lock_camera:
        return
    begin(cam)
    bpy.ops.allset.camera_nav_watch('INVOKE_DEFAULT', camera=cam.name)


def _relock(space_ptr, win_ptr, camera):
    space = live_refs.find_space(space_ptr, win_ptr or None)[2]
    if space is not None:
        try:
            space.lock_camera = True
        except ReferenceError:
            pass
    end(bpy.data.objects.get(camera))
    return None


class ALLSET_OT_camera_nav_watch(bpy.types.Operator):
    """Keep a tumble / track of a view that looks through a camera out of the undo history, like Maya"""
    bl_idname = "allset.camera_nav_watch"
    bl_label = "Camera Navigation Watch"
    bl_options = {'INTERNAL'}

    camera: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        self._space = context.space_data.as_pointer()
        self._window = live_refs.pointer(context.window)
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _unlock(self):
        space = live_refs.find_space(self._space, self._window or None)[2]
        if space is None:
            return
        space.lock_camera = False
        bpy.app.timers.register(lambda s=self._space, w=self._window, c=self.camera: _relock(s, w, c),
                                first_interval=0.0)

    def modal(self, context, event):
        window = live_refs.window(self._window)
        if window is None or not any(op.bl_idname in NAV_MODALS for op in live_refs.running_modals(window)):
            end(bpy.data.objects.get(self.camera))
            return {'FINISHED', 'PASS_THROUGH'}
        ends = (event.type in END_EVENTS and event.value == 'RELEASE') or \
            (event.type in SHIFT_KEYS and event.value == 'PRESS') or \
            (event.type in {'RET', 'NUMPAD_ENTER', 'SPACE'} and event.value == 'PRESS')
        if ends:
            self._unlock()      # Blender's navigation ends on this event: no undo step for its camera move
        return {'PASS_THROUGH'}


_wheel_pending = set()     # cameras whose wheel run waits for its timer (wheel events of one pass make one run)


def _wheel_end(camera):
    _wheel_pending.discard(camera)
    end(bpy.data.objects.get(camera))
    return None


class ALLSET_OT_camera_wheel_note(bpy.types.Operator):
    """Note a mouse-wheel move of a camera a view looks through, so an undo leaves the camera where it went"""
    bl_idname = "allset.camera_wheel_note"
    bl_label = "Camera Wheel Note"
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        cam = view_camera(context)
        if cam is not None and context.space_data.lock_camera and cam.name not in _wheel_pending:
            begin(cam)       # the wheel's zoom / pan (it pushes no undo step) runs next; a timer notes where it went
            _wheel_pending.add(cam.name)
            bpy.app.timers.register(lambda c=cam.name: _wheel_end(c), first_interval=0.0)
        return {'PASS_THROUGH'}


classes = (ALLSET_OT_camera_nav_watch, ALLSET_OT_camera_wheel_note)


@persistent
def _load(*_args):
    _moves.clear()
    _wheel_pending.clear()


_HANDLERS = (("undo_post", _post), ("redo_post", _post), ("load_post", _load))


def register():
    for attr, fn in _HANDLERS:
        handlers = getattr(bpy.app.handlers, attr)
        if fn not in handlers:
            handlers.append(fn)


def unregister():
    for attr, fn in _HANDLERS:
        handlers = getattr(bpy.app.handlers, attr)
        if fn in handlers:
            handlers.remove(fn)
    _moves.clear()
    _wheel_pending.clear()
