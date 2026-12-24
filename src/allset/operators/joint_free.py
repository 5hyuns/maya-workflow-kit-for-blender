# SPDX-License-Identifier: GPL-3.0-or-later
"""A child joint's Translate is free, like Maya, where a joint's Translate is a plain channel (#979).

Blender glues a connected bone's head to its parent's tail: it ignores the bone's location (a value, keys, the Move
tool in Pose mode) and every location constraint. The kit's Joint Tool, the script command joint and Insert Joint make
connected chains (in Edit mode a moved joint then drags its parent's end along). A connected child joint is
disconnected (only that bone, rest pose unchanged, marked ``FREED``) as soon as it gets a Translate:

- a Translate value (Channel Box, Attribute Editor, the script commands setAttr / move / xform:
  ``cb_nodes.set_joint_translate``), a Translate key or curve (S, Key Selected, Auto Key, setKeyframe), a location
  constraint (``joints.free_location_constrained``);
- the Move tool picking it in Pose mode (a skinned or animated skeleton, ``joint_selection.sync_tool_mode``);
- a Translate curve that came another way (Graph Editor, an import, an older file): file load, undo / redo and an
  action change look for one.

``request`` only records the joint, so a value typed or dragged in a field keeps going; ``flush`` does the Edit-mode
round trip from a one-shot timer once no tool runs and no mouse button is held, and gives each joint the Translate it
had (a script command flushes when it returns). ``free_translate`` is the round trip itself. The trip pushes no undo
step: undo goes back over the action that asked for it in one step."""

import bpy
from bpy.app.handlers import persistent

FREED = "allset_freed_connect"
RETRY = 0.1

_pending = {}       # armature object name -> set of joint names
_seen_actions = {}  # action session_uid -> its F-curve count when last looked at


def connected_child(pb):
    """True when pose bone ``pb`` is a child joint Blender holds at its parent's tail."""
    try:
        return pb.parent is not None and pb.bone.use_connect
    except (AttributeError, ReferenceError):
        return False


def request(pb):
    """Free joint ``pb`` soon (``flush``) when it is a connected child joint. True when it was recorded."""
    if not connected_child(pb):
        return False
    _pending.setdefault(pb.id_data.name, set()).add(pb.name)
    if not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=0.0)
    return True


def request_names(arm, names):
    for name in names:
        pb = arm.pose.bones.get(name) if arm.pose is not None else None
        if pb is not None:
            request(pb)


def pending():
    return {k: set(v) for k, v in _pending.items()}


def _mouse_held():
    from . import keystate
    return any(keystate.is_down(b) for b in ("LEFTMOUSE", "MIDDLEMOUSE", "RIGHTMOUSE"))


def _busy(script=False):
    from .. import modal_listeners
    try:
        if modal_listeners.tool_running():
            return True
    except (AttributeError, ReferenceError, RuntimeError):
        return True
    return not script and _mouse_held()


def _editable(context, arm):
    """True when Blender can take ``arm`` into Edit mode now."""
    try:
        with context.temp_override(active_object=arm, object=arm):
            return bpy.ops.object.mode_set.poll()
    except (AttributeError, ReferenceError, RuntimeError, TypeError):
        return False


def free_translate(context, arm, names):
    """Disconnect the connected child joints ``names`` of skeleton ``arm`` now (an Edit-mode round trip, rest pose
    unchanged), each keeping its Translate. Returns the joints freed."""
    from ..ui import cb_nodes
    from .joint_common import _InEditMode
    names = [n for n in names if (pb := arm.pose.bones.get(n)) is not None and connected_child(pb)]
    if not names:
        return []
    kept = {n: cb_nodes.joint_translate(arm.pose.bones[n]).copy() for n in names}
    vl = context.view_layer
    prev = vl.objects.active
    vl.objects.active = arm
    try:
        with _InEditMode(arm) as ebs:
            for name in names:
                eb = ebs.get(name)
                if eb is not None:
                    eb.use_connect = False
                    eb[FREED] = True
    finally:
        if prev != arm:
            vl.objects.active = prev
    for name, t in kept.items():
        pb = arm.pose.bones.get(name)
        if pb is not None and (cb_nodes.joint_translate(pb) - t).length > 1e-6:
            cb_nodes.set_joint_translate(pb, t)
    return names


def flush(context=None, script=False):
    """Free the joints ``request`` recorded, when nothing is running (``script``: a script command, no mouse check).
    Returns True when nothing is left waiting."""
    if not _pending:
        return True
    context = context or bpy.context
    if _busy(script):
        return False
    for name in list(_pending):
        arm = bpy.data.objects.get(name)
        if arm is None or arm.type != 'ARMATURE' or arm.pose is None:
            _pending.pop(name, None)
            continue
        if arm.mode == 'EDIT' or context.mode not in {'OBJECT', 'POSE'}:
            continue                            # an Edit-mode session runs: free it once it ends
        if not _editable(context, arm):
            _pending.pop(name, None)            # Blender can't edit it (linked, disabled): nothing to free
            continue
        names = _pending.pop(name)
        try:
            free_translate(context, arm, sorted(names))
        except (AttributeError, ReferenceError, RuntimeError, TypeError):
            pass
    return not _pending


def _window_override():
    wm = bpy.context.window_manager
    win = next(iter(getattr(wm, "windows", ()) or ()), None)
    if win is None:
        return None
    return {"window": win, "screen": win.screen}


def _tick():
    try:
        over = _window_override() if bpy.context.window is None else None
        if over:
            with bpy.context.temp_override(**over):
                done = flush(bpy.context)
        else:
            done = flush(bpy.context)
    except (AttributeError, ReferenceError, RuntimeError):
        done = not _pending
    return None if done else RETRY


# --- Translate curves that came another way -------------------------------------------------------------------------

def curve_joints(arm):
    """Names of ``arm``'s connected child joints that have a location curve."""
    from .. import compat
    pose = arm.pose
    if pose is None:
        return []
    paths = {fc.data_path for fc in compat.id_fcurves(arm) if fc.data_path.endswith(".location")}
    if not paths:
        return []
    return [pb.name for pb in pose.bones if connected_child(pb) and pb.path_from_id("location") in paths]


def scan(objects=None):
    """Record every connected child joint with a location curve (file load, undo, an action change)."""
    for ob in (bpy.data.objects if objects is None else objects):
        if ob.type == 'ARMATURE' and ob.animation_data is not None and ob.library is None:
            request_names(ob, curve_joints(ob))


@persistent
def _on_load(_dummy=None):
    _seen_actions.clear()
    scan()


@persistent
def _on_depsgraph(_scene, depsgraph):
    if depsgraph is None or not depsgraph.id_type_updated('ACTION'):
        return
    from .. import update_summary
    changed = set()
    for u in update_summary.updates(depsgraph, _on_depsgraph):     # writes nothing in the round: a reader
        a = getattr(u.id, "original", u.id)
        if isinstance(a, bpy.types.Action):
            from .. import compat
            n = sum(len(owner.fcurves) for owner in compat.fcurve_owners(a))     # cheap: a new curve changes it
            key = a.session_uid        # a pointer can come back for a new action
            if _seen_actions.get(key) == n:
                continue
            _seen_actions[key] = n
            changed.add(key)
    if not changed:
        return
    scan([ob for ob in bpy.data.objects if ob.type == 'ARMATURE' and ob.animation_data is not None
          and ob.animation_data.action is not None and ob.animation_data.action.session_uid in changed])


_HANDLERS = (("load_post", _on_load), ("undo_post", _on_load), ("redo_post", _on_load),
             ("depsgraph_update_post", _on_depsgraph))


def register():
    for name, fn in _HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if fn not in handlers:
            handlers.append(fn)


def unregister():
    for name, fn in _HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if fn in handlers:
            handlers.remove(fn)
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)
    _pending.clear()
    _seen_actions.clear()
