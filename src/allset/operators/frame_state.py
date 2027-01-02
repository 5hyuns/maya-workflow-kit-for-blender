# SPDX-License-Identifier: GPL-3.0-or-later
"""Which frame a handler works for: the one place where a kit handler that works a shape out from other objects gets
their state, and where the view gets its own frame back after a render.

Blender's view has one dependency graph; an animation render and an Alembic / USD export go through the frames in one
of their own, and the objects of the file (``bpy.data``) stay at the frame they were started from. The update handlers
run for each of them. So such a handler
- works inside ``reading(depsgraph)`` and reads through ``now(data-block)``: the state in the graph it was called for;
- writes to the data-blocks of the file, as before, and calls ``tag``: Blender evaluates the data-block once more in
  that graph, from the one of the file, so its own keys have to be read for that frame again. The view reads them too:
  the values its keyed channels had are remembered first and given back after (``_remember``, ``_give_back``);
- hands its function to ``follow``: when a render is over or was cancelled, it runs once more for the view's frame.
Outside ``reading`` (a command, a Channel Box row) ``now`` gives the data-block itself.
"""

import threading
from contextlib import contextmanager

import bpy
from bpy.app.handlers import persistent

from .. import compat

_here = threading.local()       # a render started from the window calls the handlers on a thread of its own
_followers = []
_written = set()                # ``session_uid`` of what was written while a render's frame was read (no reference: an
                                # undo makes new data; no name: it can be another one's by then)
_KINDS = ("objects", "curves", "lattices", "shape_keys")


def is_view(depsgraph):
    """``depsgraph`` is a view layer's own one; an export can make another in Viewport mode."""
    if depsgraph.mode != 'VIEWPORT':
        return False
    at = depsgraph.as_pointer()
    layers = depsgraph.scene.original.view_layers
    return any(vl.depsgraph is not None and vl.depsgraph.as_pointer() == at for vl in layers)


def _elsewhere():
    """A frame of a render or an export is being read, not the view's."""
    return getattr(_here, "elsewhere", False)


def _busy():
    """A render, or an export started from its window, runs beside the view."""
    return bpy.app.is_job_running('RENDER') or any(wm.is_interface_locked for wm in bpy.data.window_managers)


def waits(depsgraph):
    """``depsgraph`` is the view's while a render runs: its handlers wait, the render's frames are being written."""
    if depsgraph is None or not is_view(depsgraph):
        return False
    if _looking[0]:
        return True
    if _touched[0]:
        _look(depsgraph)
    if _busy():
        _wait()
        return True
    if _touched[0] and _frames.get(depsgraph.scene.name) == depsgraph.scene_eval.frame_current_final:
        _read_keys(depsgraph)
        if _give_back():
            _forget()
            depsgraph.update()              # the view with the values given back; its handlers have run by then
            return True
    _forget()                               # or the user went to another frame
    return False


@contextmanager
def reading(depsgraph):
    """``now`` gives the state in ``depsgraph`` (None: the data-blocks themselves)."""
    before = getattr(_here, "depsgraph", None), _elsewhere()
    _here.depsgraph, _here.elsewhere = depsgraph, depsgraph is not None and not is_view(depsgraph)
    if _here.elsewhere and not _touched[0] and not (_frames and _busy()):
        _remember()
    if _here.elsewhere and depsgraph.scene_eval.frame_current_final != _frames.get(depsgraph.scene.name):
        _moving[0] = True
    try:
        yield
    finally:
        _here.depsgraph, _here.elsewhere = before


def now(idb):
    """Data-block (or joint) ``idb`` as the graph being read has it."""
    depsgraph = getattr(_here, "depsgraph", None)
    if depsgraph is None or idb is None:
        return idb
    if isinstance(idb, bpy.types.PoseBone):
        return idb.id_data.evaluated_get(depsgraph).pose.bones.get(idb.name) or idb
    return idb.evaluated_get(depsgraph)


def modifier(md):
    """Modifier ``md`` as the graph being read has it: its values, and its objects in their state there."""
    return now(md.id_data).modifiers.get(md.name) or md


def _keyed(idb):
    """Object, curve or lattice ``idb`` and its shape keys, those with keys."""
    return [one for one in (idb, getattr(idb, "shape_keys", None))
            if one is not None and one.animation_data is not None
            and (one.animation_data.action is not None or len(one.animation_data.nla_tracks))]


def tag(idb):
    """Something was written to object, curve or lattice ``idb`` (or its shape keys). In a render or an export its
    keys are read again with it."""
    idb.update_tag()
    if not _elsewhere():
        return
    _written.add(idb.session_uid)
    _touched[0] = True
    for one in _keyed(idb):
        _unread.add(one.session_uid)
        ad = one.animation_data
        ad.action_influence = ad.action_influence       # the same value


# --- the keyed channels' values on the file's data ------------------------------------------------------------
#
# Reading the keys again reaches the view too: a channel changed by hand and not keyed yet would go back to its key.
# So the values are remembered before a render or an export writes anything, and given back once the view has read the
# keys: while a render runs the view shows the keys' values, its end brings the others back.

class _Values:
    def __init__(self, idb):
        self.want = values(idb)
        self.keys = _key_values(idb)
        self.seen = dict(self.want)         # in the view, last looked at


_kept = {}                      # ``session_uid`` of the data-block -> _Values
_frames = {}                    # scene name -> the frame its view was at
_unread = set()                 # their keys will be read again in the view
_asked = set()                  # those of the evaluation of the view that runs now
_touched = [False]              # something was written since the values were remembered
_looking = [False]              # the other windows' views are evaluated
_moving = [False]               # frames other than the view's are gone through: the view can read the keys at any time


def _strips(strips):
    for strip in strips:
        yield strip
        yield from _strips(strip.strips)


def _curves(idb):
    """Every curve of the action and the animation layers of ``idb``."""
    ad = idb.animation_data
    curves = compat.id_fcurves(idb)
    for track in ad.nla_tracks:
        for strip in _strips(track.strips):
            curves = curves + compat.action_fcurves(strip.action, strip.action_slot)
    return curves


def _key_values(idb):
    """{(path, index): what its curves give at the frames the views were at}."""
    out = {}
    for fc in _curves(idb):
        out.setdefault((fc.data_path, fc.array_index), []).extend(fc.evaluate(f) for f in _frames.values())
    return out


def _spot(idb, path):
    """(owner, attribute or key) of a channel's path."""
    if path.endswith('"]'):
        i = path.rfind('["')
        return (idb.path_resolve(path[:i]) if i else idb), path[i + 2:-2], True
    head, _dot, attr = path.rpartition(".")
    return (idb.path_resolve(head) if head else idb), attr, False


def _value(idb, path, index):
    owner, attr, custom = _spot(idb, path)
    have = owner[attr] if custom else getattr(owner, attr)
    return have if isinstance(have, str) or not hasattr(have, "__len__") else have[index]


def _give(idb, path, index, value):
    owner, attr, custom = _spot(idb, path)
    have = owner[attr] if custom else getattr(owner, attr)
    if not isinstance(have, str) and hasattr(have, "__len__"):
        have[index] = value
    elif custom:
        owner[attr] = value
    else:
        setattr(owner, attr, value)


_NO_CHANNEL = (AttributeError, IndexError, KeyError, RuntimeError, TypeError, ValueError)


def values(idb):
    """{(path, index): value} of the keyed channels of ``idb``."""
    out = {}
    for path, index in {(fc.data_path, fc.array_index) for fc in _curves(idb)}:
        try:
            out[path, index] = _value(idb, path, index)
        except _NO_CHANNEL:
            pass
    return out


def _by_uid():
    """{``session_uid``: data-block} of every one a handler can write to."""
    return {idb.session_uid: idb for kind in _KINDS for idb in getattr(bpy.data, kind)}


def _can_be_written(ob):
    return ob.library is None and (ob.type == 'LATTICE' or ob.type in ('MESH', 'CURVE', 'SURFACE') and (
        len(ob.modifiers) or getattr(ob.data, "shape_keys", None) is not None))


def _remember():
    _forget()
    kept = []
    for ob in bpy.data.objects:
        if _can_be_written(ob):
            for one in _keyed(ob) + ([] if ob.type == 'MESH' else _keyed(ob.data)):
                kept.append(one)
    for scene in bpy.data.scenes:
        for layer in scene.view_layers:
            if layer.depsgraph is not None:
                _frames[scene.name] = layer.depsgraph.scene_eval.frame_current_final
    _kept.update((one.session_uid, _Values(one)) for one in kept)
    if not bpy.app.background:
        _wait()


def _forget():
    for store in (_kept, _frames, _unread, _asked):
        store.clear()
    _touched[0] = _moving[0] = False


def _look(depsgraph):
    """The view was evaluated: what changed in a channel is its key's value, read again, or the user's while a still
    render runs, which counts from now on."""
    scene = depsgraph.scene.name
    if scene not in _frames:
        return
    moved = _moving[0] or depsgraph.scene_eval.frame_current_final != _frames[scene]
    found = _by_uid()
    for uid, kept in _kept.items():
        idb = found.get(uid)
        if idb is None or idb.animation_data is None:
            continue
        have = values(idb)
        if not moved and uid not in _asked:
            kept.want.update((k, v) for k, v in have.items() if v != kept.seen.get(k))
        kept.seen = have
    _unread.difference_update(_asked)
    _asked.clear()


def _read_keys(depsgraph):
    """The views of the other windows (another scene with the same objects) read the keys now, not later."""
    _looking[0] = True
    try:
        for window in getattr(bpy.context.window_manager, "windows", ()):
            other = window.view_layer.depsgraph
            if other is not None and other.as_pointer() != depsgraph.as_pointer():
                other.update()
    finally:
        _looking[0] = False


def _give_back():
    """Every channel that is not at the value to keep gets it, but one whose keys were changed meanwhile; True when one
    was not. No key comes of it: Auto Key compares with the values given back."""
    from . import auto_key
    done = False
    found = _by_uid()
    for uid, kept in _kept.items():
        idb = found.get(uid)
        if idb is None or idb.animation_data is None:
            continue
        have = values(idb)
        keys = _key_values(idb)
        off = [(k, v) for k, v in kept.want.items() if k in have and have[k] != v and keys.get(k) == kept.keys.get(k)]
        for (path, index), value in off:
            try:
                _give(idb, path, index, value)
            except _NO_CHANNEL:
                pass
        if off:
            from .. import update_summary
            update_summary.wrote()
            idb.update_tag()
            if isinstance(idb, bpy.types.Object):
                auto_key.remember(idb, {k for k, _v in off})
            done = True
    return done


@persistent
def _before(*_args):
    """The view is evaluated next (a render's frames come on a thread of their own, or before the view)."""
    if _kept and threading.current_thread() is threading.main_thread():
        _asked.update(_unread)


@persistent
def _before_frame(*_args):
    if _kept and threading.current_thread() is threading.main_thread():
        _asked.update(_kept)


def _view_graphs():
    """The dependency graph of every window, up to date."""
    out = []
    for window in getattr(bpy.context.window_manager, "windows", ()):
        with bpy.context.temp_override(window=window):
            out.append(bpy.context.evaluated_depsgraph_get())
    return out


def _put_right():
    """Every follower works its shapes out for the view's frame again. What the render wrote to is evaluated again in
    the view even when it has the right values by now."""
    found = _by_uid()
    for uid in _written:
        idb = found.get(uid)
        if idb is not None:
            idb.update_tag()
    _written.clear()
    with reading(None if bpy.app.background else next(iter(_view_graphs()), None)):
        for fn in list(_followers):
            fn()


def _when_over():
    if _busy():
        return 0.05
    graphs = _view_graphs()                 # the keys are read
    if _touched[0] and all(_frames.get(g.scene.name) in (None, g.scene_eval.frame_current_final) for g in graphs):
        _give_back()
    _forget()                               # also when the user went to another frame meanwhile
    _put_right()
    return None


def _wait():
    if _followers and not bpy.app.timers.is_registered(_when_over):
        bpy.app.timers.register(_when_over, first_interval=0.0)


@persistent
def _on_render(*_args):
    _remember()


@persistent
def _on_rendered(*_args):
    """A render started from the window ends on a thread of its own, before the view is back at its frame: the rest is
    done on the window's thread, once the render is over."""
    if bpy.app.background:
        _put_right()
    else:
        _wait()


@persistent
def _on_other_data(*_args):
    """An undo or another file: its values are the ones that count."""
    _forget()


def _handlers():
    h = bpy.app.handlers
    return ((h.render_init, _on_render), (h.render_complete, _on_rendered), (h.render_cancel, _on_rendered),
            (h.depsgraph_update_pre, _before), (h.frame_change_pre, _before_frame), (h.undo_post, _on_other_data),
            (h.redo_post, _on_other_data), (h.load_post, _on_other_data))


def follow(fn):
    """``fn()`` works everything out again from what ``now`` gives: at once, and whenever a render ended."""
    if fn not in _followers:
        _followers.append(fn)
    for lst, handler in _handlers():
        if handler not in lst:
            lst.append(handler)
    if hasattr(bpy.data, "objects"):   # not while Blender starts
        fn()


def leave(fn):
    if fn in _followers:
        _followers.remove(fn)
    if _followers:
        return
    for lst, handler in _handlers():
        if handler in lst:
            lst.remove(handler)
    if bpy.app.timers.is_registered(_when_over):
        bpy.app.timers.unregister(_when_over)
    _written.clear()
    _forget()
