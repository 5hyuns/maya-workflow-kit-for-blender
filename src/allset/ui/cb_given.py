# SPDX-License-Identifier: GPL-3.0-or-later
"""The values given to constrained channels at the current time.

Like Maya, a value given to a channel a constraint drives counts until the scene is evaluated at another time:
until then ``+=1`` goes on from the given value, and after going to another frame and back it starts from the value
the constraint gives. The kit's constraints evaluate at once, so the value is kept here, per node and channel.
``cb_values.write_attr`` puts it in and ``cb_values.start_value`` is the only reader. Kept while Blender runs, never in
the file.

Gone after a frame change, an undo or a redo, a file load, when the constraint gives the channel another value (its
target was moved), when the node's own value is not the one left by the edit any more, and for the other channels of a
node once a value is given without them."""

import bpy
from bpy.app.handlers import persistent

_given = {}     # node -> {channel: (value given, value the constraint shows then, the node's own value then)}


def _name(node):
    ob = node.id_data
    return ob.session_uid, "" if node == ob else node.name


def _same(a, b):
    return abs(a - b) <= 1e-4 * max(1.0, abs(b))


def keep(node, key, value, shown, own, together=()):
    """Channel ``key`` of ``node`` was given ``value`` while its constraint shows ``shown``. ``own``: a function that
    reads the node's own value of a channel; ``together``: the channels given a value in the same edit."""
    name = _name(node)
    now = {k: v for k, v in _given.get(name, {}).items() if k in together}
    now[key] = (float(value), shown, None)
    _given[name] = {k: (v, s, float(own(k))) for k, (v, s, _own) in now.items()}


def value(node, key, shown, own):
    """The value given to channel ``key`` of ``node`` that still counts, else ``shown``. ``shown`` / ``own``: what the
    constraint shows and the node's own value now."""
    kept = _given.get(_name(node), {}).get(key)
    if kept is None or not _same(shown, kept[1]) or not _same(own, kept[2]):
        return shown
    return kept[0]


@persistent
def _clear(*_args):
    _given.clear()


_HANDLERS = ("frame_change_post", "undo_post", "redo_post", "load_post")


def register():
    for name in _HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if _clear not in handlers:
            handlers.append(_clear)


def unregister():
    for name in _HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        while _clear in handlers:
            handlers.remove(_clear)
    _given.clear()
