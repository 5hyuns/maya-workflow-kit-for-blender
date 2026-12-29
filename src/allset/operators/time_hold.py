# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya Time Slider MMB: move the time without updating the scene.

In Maya a middle-mouse click or drag on the Time Slider changes the current time but leaves every animated
attribute at the value it had, so the pose can be keyed at another frame with S. Blender always evaluates the
animation when the frame changes, so the kit takes a snapshot of every animated channel when the button goes
down and writes it back after each frame change. The values then stay until the next ordinary time change,
like Maya's.

The same hold serves the key commands that delete, cut or paste keys (``values_kept``): the channels whose keys
changed read their curves and the others keep the values they had.
"""
from contextlib import contextmanager

import bpy

from .. import compat

# bpy.data collections whose IDs can carry animation
ID_COLLECTIONS = ("scenes", "worlds", "objects", "meshes", "curves", "armatures", "cameras", "lights",
                  "materials", "shape_keys", "lattices", "node_groups", "textures", "metaballs", "speakers",
                  "lightprobes", "grease_pencils", "hair_curves", "pointclouds", "volumes", "particles")


def split_path(path):
    """(parent path, kind, name) of an RNA data path: kind 'attr' (name = attribute), 'key' (string key, e.g. an
    ID property or a named collection item) or 'index' (int). The parent path is '' for the ID itself."""
    quote, depth, dot, bracket = None, 0, -1, -1
    i = 0
    while i < len(path):
        c = path[i]
        if quote:
            if c == "\\":
                i += 1
            elif c == quote:
                quote = None
        elif c in "\"'":
            quote = c
        elif c == "[":
            if depth == 0:
                bracket = i
            depth += 1
        elif c == "]":
            depth -= 1
        elif c == "." and depth == 0:
            dot = i
        i += 1
    if path.endswith("]") and bracket > dot:
        inner = path[bracket + 1:-1]
        if inner[:1] in "\"'":
            name = inner[1:-1].replace('\\"', '"').replace("\\'", "'").replace("\\\\", "\\")
            return path[:bracket], "key", name
        return path[:bracket], "index", int(inner)
    return path[:dot] if dot >= 0 else "", "attr", path[dot + 1:]


def _curves(anim_id):
    """Every F-curve that animates the ID: its action's and its NLA strips' (the animation layers), a muted one not."""
    ad = getattr(anim_id, "animation_data", None)
    if ad is None:
        return []
    fcs = list(compat.id_fcurves(anim_id))
    for track in ad.nla_tracks:
        if track.mute:
            continue
        for strip in track.strips:
            if strip.action is not None:
                fcs.extend(compat.action_fcurves(strip.action, getattr(strip, "action_slot", None)))
    return [fc for fc in fcs if not fc.mute]


def _channels(anim_id):
    """{(data path, array index)} of ``_curves``."""
    return {(fc.data_path, fc.array_index) for fc in _curves(anim_id)}


def owners_of(curves):
    """The IDs that ``curves`` animate, on whatever animation layer (a driver's curve: the ID the driver is on)."""
    return _playing({fc.id_data.as_pointer() for fc in curves})


def _actions(ad):
    return [ad.action] + [strip.action for track in ad.nla_tracks for strip in track.strips]


def _playing(ids):
    """The IDs whose animation plays one of the actions with the pointers ``ids`` (or that are among them)."""
    out = []
    for attr in ID_COLLECTIONS:
        for anim_id in getattr(bpy.data, attr, ()):
            ad = getattr(anim_id, "animation_data", None)
            if ad is None:
                continue
            if anim_id.as_pointer() in ids or any(a is not None and a.as_pointer() in ids for a in _actions(ad)):
                out.append(anim_id)
    return out


def _read(anim_id, path, index):
    try:
        value = anim_id.path_resolve(path)
    except (ValueError, AttributeError, TypeError):
        return None
    if isinstance(value, (bool, int, float)):
        return value
    try:
        return value[index]
    except (TypeError, IndexError, KeyError):
        return None


def _write(anim_id, path, index, value):
    if _read(anim_id, path, index) == value:
        return False
    try:
        current = anim_id.path_resolve(path)
        if not isinstance(current, (bool, int, float)):
            current[index] = value          # a live array (location, rotation, colour ...)
            return True
        parent, kind, name = split_path(path)
        owner = anim_id.path_resolve(parent) if parent else anim_id
        if kind == "attr":
            setattr(owner, name, value)
        else:
            owner[name] = value
        return True
    except (ValueError, AttributeError, TypeError, KeyError, IndexError):
        return False


def snapshot():
    """Every animated channel's current value: [(id, data path, index, value)]."""
    return curve_values(anim_id for attr in ID_COLLECTIONS for anim_id in getattr(bpy.data, attr, ()))


def curve_values(owners):
    """The current value of every animated channel of the IDs ``owners``: [(id, data path, index, value)]."""
    out = []
    for anim_id in owners:
        for path, index in sorted(_channels(anim_id)):
            value = _read(anim_id, path, index)
            if value is not None:
                out.append((anim_id, path, index, value))
    return out


def restore(snap):
    """Write the snapshot back (only values that changed). Count of channels written."""
    n = 0
    for anim_id, path, index, value in snap:
        try:
            n += _write(anim_id, path, index, value)
        except ReferenceError:      # the ID was removed meanwhile
            pass
    return n


@contextmanager
def values_kept(context, owners):
    """Around a command that deletes, cuts or pastes keys, the one rule of every entry, like Maya: a value set with no
    key on a channel of the IDs ``owners`` stays until the time changes when the command leaves that channel's own keys
    alone (Translate Y 5 after Translate X's keys went). A channel whose keys changed reads its curve at once, the next
    line of a script too (what the curve gives without the key that went); one whose last key went keeps the value it
    has.
    Gives ``touch``: the command calls it with each F-curve it changes, while that curve is there (before its last key
    goes, or once it is made). Auto Key keys none of the kept values."""
    from . import auto_key
    owners = list(owners)
    shared = {a.as_pointer() for anim_id in owners if anim_id.animation_data is not None
              for a in _actions(anim_id.animation_data) if a is not None and a.users > 1}
    if shared:          # an object not selected that plays the same action reads the curves again as well
        owners = list(dict.fromkeys(owners + _playing(shared)))
    rows = curve_values(owners)
    channels = {}
    for anim_id in owners:
        for fc in _curves(anim_id):
            channels.setdefault(fc.as_pointer(), set()).add((anim_id.as_pointer(), fc.data_path, fc.array_index))
    touched = set()

    def touch(fc):
        ptr = fc.as_pointer()
        if ptr in channels:
            touched.update(channels[ptr])
        else:                   # made by the command
            touched.update((anim_id.as_pointer(), fc.data_path, fc.array_index) for anim_id in owners
                           if any(other.as_pointer() == ptr for other in _curves(anim_id)))

    with auto_key.held(rows, touched):
        yield touch
        context.view_layer.update()
        restore([row for row in rows if (row[0].as_pointer(), row[1], row[2]) not in touched])


def move_time(scene, frame, snap):
    """Go to ``frame`` without changing the scene: evaluate the frame, then put the held values back."""
    from . import auto_key
    scene.frame_set(int(frame))
    restore(snap)
    auto_key.keep_held(scene)           # Auto Key: no channel change (#801)
