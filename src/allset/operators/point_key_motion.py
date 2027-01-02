# SPDX-License-Identifier: GPL-3.0-or-later
"""How keyed vertices move, kept on the vertices themselves, so that a new vertex made from several moves like them.

Merge, Subdivide, Bevel ... place a new vertex as a mix of old ones and mix the vertices' float attributes with the same
shares. ``store`` writes what every vertex key adds to the vertex's first key into hidden point attributes (one per key
time, and two for the handles when they aren't flat); a vertex without keys has 0. After the edit a new vertex holds the
mixed motion, and ``make_curves`` turns it into F-curves. ``point_key_guard`` decides when.
"""

import numpy as np

from . import key_scope

NAME = ".allset_point_key"          # attributes: NAME.<key>, NAME.<key>l and NAME.<key>r (value, left, right handle)
TIMES = "allset_point_key_times"    # on the mesh: the key times the attributes are for
SAME_FRAME = 1e-3
MAX_KEYS = 64                       # more key times, or more numbers than MAX_SIZE, aren't kept
MAX_SIZE = 6_000_000
TINY = 1e-7


class Key:
    """What one key holds."""

    def __init__(self, kp):
        self.frame, self.value = kp.co
        self.left, self.right = tuple(kp.handle_left), tuple(kp.handle_right)
        self.look = {n: getattr(kp, n) for n in ("interpolation", "easing", "back", "amplitude", "period", "type",
                                                 "handle_left_type", "handle_right_type")}

    def handle(self, side, time):
        """The value of the handle ``side`` (0 left, 1 right) at ``time``: its line through the key."""
        t, v = self.left if side == 0 else self.right
        if abs(t - self.frame) < 1e-6:
            return self.value
        return self.value + (v - self.value) * (time - self.frame) / (t - self.frame)


def shift_curve(fc, offset):
    """Move the whole curve by ``offset``."""
    for kp in fc.keyframe_points:
        left, right = kp.handle_left[1], kp.handle_right[1]
        kp.co[1] += offset
        kp.handle_left[1], kp.handle_right[1] = left + offset, right + offset
    fc.update()


def copy_curve(fc, target, path):
    """A copy of ``fc`` for ``path`` in the F-curves ``target``."""
    new = target.new(path, index=fc.array_index)
    new.extrapolation, new.lock, new.mute = fc.extrapolation, fc.lock, fc.mute
    new.color_mode, new.color = fc.color_mode, fc.color
    new.keyframe_points.add(len(fc.keyframe_points))
    for a, b in zip(fc.keyframe_points, new.keyframe_points):
        for name in ("co", "interpolation", "easing", "back", "amplitude", "period", "type", "handle_left_type",
                     "handle_right_type", "handle_left", "handle_right"):
            setattr(b, name, getattr(a, name))
    new.update()
    key_scope.select_picks(new, None)
    return new


def _near(keys, time):
    """The Key at ``time`` of {rounded time: Key}."""
    return keys.get(round(time / SAME_FRAME))


def _keys(fc):
    return {round(kp.co[0] / SAME_FRAME): Key(kp) for kp in fc.keyframe_points}


def forget(me, bm=None):
    """Take the attributes off."""
    layers = bm.verts.layers.float_vector if bm is not None else me.attributes
    for k in range(len(me.get(TIMES, ()))):
        for part in ("", "l", "r"):
            layer = layers.get(f"{NAME}.{k}{part}")
            if layer is not None:
                layers.remove(layer)
    if TIMES in me:
        del me[TIMES]


def store(me, bm, curves):
    """Write the motion of the keyed vertices: ``curves`` = {vertex number: [F-curves]}; ``bm`` = the edit copy."""
    forget(me, bm)
    read = {i: {fc.array_index: (fc, _keys(fc)) for fc in fcs if len(fc.keyframe_points)} for i, fcs in curves.items()}
    looks = {}                      # {rounded time: the first Key there}: its handle times count for all
    for axes in read.values():
        for _fc, keys in axes.values():
            for t, key in keys.items():
                looks.setdefault(t, key)
    times = [looks[t] for t in sorted(looks)]
    total = len(bm.verts) if bm is not None else len(me.vertices)
    if not times or len(times) > MAX_KEYS or total * len(times) * 3 > MAX_SIZE:
        return
    numbers = sorted(read)
    data = np.zeros((len(times), 3, len(numbers), 3), np.float32)
    for n, i in enumerate(numbers):
        for axis, (fc, keys) in read[i].items():
            first = _near(keys, times[0].frame)
            start = first.value if first is not None else fc.evaluate(times[0].frame)
            for k, look in enumerate(times):
                key = _near(keys, look.frame)
                if key is not None:
                    row = (key.value, key.handle(0, look.left[0]), key.handle(1, look.right[0]))
                else:
                    row = [fc.evaluate(t) for t in (look.frame, look.left[0], look.right[0])]
                data[k, :, n, axis] = [v - start for v in row]
    me[TIMES] = [float(look.frame) for look in times]
    for k in range(len(times)):
        for part, rows in zip(("", "l", "r"), data[k]):
            if np.allclose(rows, data[k][0] if part else 0.0, rtol=0.0, atol=TINY):
                continue            # a flat handle, a key that adds nothing
            name = f"{NAME}.{k}{part}"
            if bm is not None:
                layer = bm.verts.layers.float_vector.new(name)
                bm.verts.ensure_lookup_table()
                for i, row in zip(numbers, rows.tolist()):
                    bm.verts[i][layer] = row
            else:
                full = np.zeros((total, 3), np.float32)
                full[numbers] = rows
                me.attributes.new(name, 'FLOAT_VECTOR', 'POINT').data.foreach_set("vector", full.ravel())


def _read(me, bm, number):
    """[(value, left, right)] of a vertex for every key time: what each adds to the first key."""
    out = []
    for k in range(len(me[TIMES])):
        row = []
        for part in ("", "l", "r"):
            name = f"{NAME}.{k}{part}"
            if bm is not None:
                layer = bm.verts.layers.float_vector.get(name)
                got = None if layer is None else tuple(bm.verts[number][layer])
            else:
                attr = me.attributes.get(name)
                got = None if attr is None else tuple(attr.data[number].vector)
            row.append(got if got is not None else row[0] if part else (0.0, 0.0, 0.0))
        out.append(row)
    return out


def make_curves(me, bm, numbers, curves, collection):
    """F-curves for the new vertices ``numbers`` from the motion they hold; their keys look like those of ``curves``
    (the keyed vertices' F-curves). The caller moves them to where the vertices are. Returns
    {vertex number: [(F-curve, the F-curve it looks like or None)]}."""
    times = list(me[TIMES])
    looks, like = [None] * len(times), None
    keyed = [fc for fc in curves if len(fc.keyframe_points)]
    axes = sorted({fc.array_index for fc in keyed})
    for fc in keyed:
        keys = _keys(fc)
        found = [_near(keys, t) for t in times]
        looks = [a or b for a, b in zip(looks, found)]
        if all(found):
            like = fc
            break
    if bm is not None:
        bm.verts.ensure_lookup_table()
    out = {}
    for i in numbers:
        rows = _read(me, bm, i)
        made = out[i] = []
        for axis in axes:
            fc = collection.new(f"vertices[{i}].co", index=axis)
            fc.extrapolation = keyed[0].extrapolation
            fc.keyframe_points.add(len(times))
            for kp, time, look, row in zip(fc.keyframe_points, times, looks, rows):
                value, left, right = (part[axis] for part in row)
                kp.co = (time, value)
                if look is not None:
                    for name, v in look.look.items():
                        setattr(kp, name, v)
                    kp.handle_left, kp.handle_right = (look.left[0], left), (look.right[0], right)
            fc.update()
            key_scope.select_picks(fc, None)
            made.append((fc, like))
    return out
