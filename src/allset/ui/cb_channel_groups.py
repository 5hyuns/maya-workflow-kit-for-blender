# SPDX-License-Identifier: GPL-3.0-or-later
"""Translate or Rotate X / Y / Z of a node whose curves hold the three channels together, so no one curve is a channel:

- a joint whose Maya axes lie off its bone's axes (``cb_nodes.curves_mixed``: a script joint chain off the world axes,
  a Mirror Joints copy made with Orientation), its three rotation_euler or location curves;
- an object or joint in Quaternion mode, its four rotation_quaternion curves.

Maya keeps one curve per channel. ``channel_records`` reads the keys of a group's curves as keys of its channels,
``curve_records`` turns keys of the channels back into keys of the curves: at every key time the values are exact, and
the tangents take the slope the turned values have there. Used by key_scope (the animation clipboard).

A key record: (time, value, key type, interpolation, left and right handle type, left and right handle offset
and, not in every one, the easing)."""

from math import ceil

from mathutils import Euler, Quaternion, Vector

from . import cb_nodes

EPS = 1e-4
_STEP = 0.01            # how far (radians, Blender length) a slope is read over
_SWEEP = 1.0            # radians a turn is followed in one go
_WILD = 20.0            # a turn's slope this many times steeper than its curves': at a gimbal lock, none to keep


class Group:
    """``rel``: the channels' path ("location" / "rotation_euler"); ``path``: the curves' path; ``size``: how many
    curves; ``keys``: the channels' Channel Box keys; ``adds``: the curves are on an additive animation layer, their
    values a change of the ones below it."""

    def __init__(self, node, rel, path, adds=False):
        self.node, self.rel, self.path, self.adds = node, rel, path, adds
        self.size = 4 if path == "rotation_quaternion" else 3
        self.keys = ("tx", "ty", "tz") if rel == "location" else ("rx", "ry", "rz")
        self.axes = cb_nodes.joint_axes(node) if self.size == 4 and cb_nodes.is_bone(node) else None

    def now(self):
        """The values of the curves' properties now (no change on an additive layer)."""
        if self.adds:
            return Vector((1.0, 0.0, 0.0, 0.0) if self.size == 4 else (0.0, 0.0, 0.0))
        return Vector(getattr(self.node, self.path))

    def read(self, values, near=None):
        """X / Y / Z the channels show with the curves at ``values`` (Rotate: the numbers nearest to ``near``)."""
        if self.rel == "location":
            return (cb_nodes.joint_translate_axes(self.node) @ Vector(values) if self.adds
                    else cb_nodes.joint_translate(self.node, Vector(values)))
        if self.size == 3:
            return cb_nodes.joint_rotate(self.node, values, near)
        from .. import rotation_display
        q = Quaternion(values)
        q = rotation_display._in_axes(q.normalized() if q.magnitude > 1e-9 else Quaternion(), self.axes)
        order = rotation_display.SHOWN_ORDER
        return Vector(rotation_display.euler_from(q, None if near is None else Euler(near, order)))

    def write(self, channels, near):
        """The curves' values at which ``read`` gives ``channels``, nearest to ``near``."""
        if self.rel == "location":
            return (cb_nodes.joint_translate_axes(self.node).inverted_safe() @ Vector(channels) if self.adds
                    else cb_nodes.joint_location(self.node, Vector(channels)))
        if self.size == 3:
            return Vector(cb_nodes.joint_rotation(self.node, channels, near))
        from .. import rotation_display
        q = Euler(channels, rotation_display.SHOWN_ORDER).to_quaternion()
        if self.axes is not None:
            q = rotation_display._in_axes(q, self.axes.transposed())
        return Vector(-q if q.dot(Quaternion(near)) < 0.0 else q)

    def component(self, axis):
        """The curve named after channel ``axis`` (``cb_nodes.joint_channel_index``); None for a quaternion's."""
        if self.size == 4:
            return None
        return cb_nodes.joint_channel_index(self.node, "LOC" if self.rel == "location" else "ROT", axis)

    def same_curves(self, other):
        """True when the curves of ``other`` with the same values show the same channels (``mark`` of both)."""
        a, b = self.mark(), other
        return a[0] == b[0] and all(abs(x - y) < 1e-5 for x, y in zip(a[1], b[1]))

    def mark(self):
        """(names, numbers) that say how the curves make the channels."""
        n = self.node
        if self.rel == "location":
            rows = [*cb_nodes.joint_translate_axes(n), self.read((0.0, 0.0, 0.0))]
        else:
            rows = list(cb_nodes.joint_axes(n)) if cb_nodes.is_bone(n) else [(1, 0, 0), (0, 1, 0), (0, 0, 1)]
        return (self.path, n.rotation_mode if self.rel != "location" else ""), [v for row in rows for v in row]


def of_channels(node, rel, adds=False):
    """The ``Group`` that carries ``node``'s channels ``rel`` ("location" / "rotation_euler", or ending so), None when
    each has a curve of its own. ``adds``: see ``Group``."""
    rel = rel.rsplit(".", 1)[-1]
    if rel == "rotation_euler" and getattr(node, "rotation_mode", "") == 'QUATERNION':
        return Group(node, rel, "rotation_quaternion", adds)
    return Group(node, rel, rel, adds) if cb_nodes.curves_mixed(node, rel) else None


def of_curve(node, path, adds=False):
    """The ``Group`` whose curves are ``node``'s ``path`` curves (or None)."""
    leaf = path.rsplit(".", 1)[-1]
    group = of_channels(node, "rotation_euler" if leaf == "rotation_quaternion" else leaf, adds)
    return group if group is not None and group.path == leaf else None


class Shown:
    """Channel ``axis`` of ``group`` as its curves ``curves`` show it: a curve to read, without keys of its own.
    ``near(t)``: three numbers the shown ones are the nearest to (of the many that are the same turn)."""
    keyframe_points = ()

    def __init__(self, group, curves, axis, near):
        self.group, self.curves, self.axis, self.near = group, curves, axis, near

    def evaluate(self, t):
        now = self.group.now()
        return self.group.read([_value(fc, t, now[i]) for i, fc in enumerate(self.curves)], self.near(t))[self.axis]


def _key_at(fc, t):
    return next((kp for kp in fc.keyframe_points if abs(kp.co.x - t) <= EPS), None) if fc is not None else None


def _value(fc, t, rest):
    return fc.evaluate(t) if fc is not None and (len(fc.keyframe_points) or isinstance(fc, Shown)) else rest


def _slope(fc, t, right):
    """The slope (value per frame) curve ``fc`` leaves (``right``) or reaches time ``t`` with."""
    if fc is None or not (len(fc.keyframe_points) or isinstance(fc, Shown)):
        return 0.0
    kp = _key_at(fc, t)
    if kp is not None:
        handle = kp.handle_right if right else kp.handle_left
        dx = handle.x - kp.co.x
        return (handle.y - kp.co.y) / dx if abs(dx) > 1e-6 else 0.0
    return (fc.evaluate(t + 0.05) - fc.evaluate(t - 0.05)) / 0.1


def _turned_slope(turn, e, slope, near, size, wild):
    """The slopes of the ``size`` turned values where the values are ``e`` and move by ``slope``."""
    speed = slope.length
    if speed < 1e-9:
        return Vector([0.0] * size)
    h = _STEP / speed
    d = (Vector(turn(e + h * slope, near)) - Vector(turn(e - h * slope, near))) / (2.0 * h)
    return d if d.length <= wild * speed else Vector([0.0] * size)


def _followed(turn, e0, e, near):
    """The turned values at ``e`` when they are ``near`` at ``e0`` and the values go straight from one to the other:
    a turn of more than 180 degrees, or several, stays one."""
    steps = min(ceil(max(abs(b - a) for a, b in zip(e0, e)) / _SWEEP), 1000)
    for i in range(1, steps):
        near = Vector(turn(e0.lerp(e, i / steps), near))
    return Vector(turn(e, near))


def _turned(curves, rest, turn, plan, origin, near, wild, follows):
    """Keys of the curves ``turn(values, near)`` makes of ``curves`` (F-curves or None, ``rest`` = the value where
    there is none). ``plan`` = {index: {time from ``origin``: the record its key takes its type, interpolation and
    handle types from}}; the values stay near the ones at the key before (``near`` at the first), with ``follows``
    through every turn between the two (``_followed``). ``near`` can be a function: ``near(time, the values at the key
    before or None)`` -> (the values to follow on from, their time or None = only stay near them)."""
    out, last, start, before = {index: [] for index in plan}, None, near, None

    def at_time(t):
        return Vector([_value(fc, t + origin, rest[i]) for i, fc in enumerate(curves)])
    for t in sorted({t for keys in plan.values() for t in keys}):
        at = t + origin
        if callable(start):
            near, before = start(t, last)
        e = at_time(t)
        near = last = (Vector(turn(e, near)) if before is None or not follows
                       else _followed(turn, at_time(before), e, near))
        before = t
        slopes = [_turned_slope(turn, e, Vector([_slope(fc, at, right) for fc in curves]), near, len(near), wild)
                  for right in (False, True)]
        for index, keys in plan.items():
            rec = keys.get(t)
            if rec is not None:
                left, right = rec[6][0], rec[7][0]
                out[index].append((t, near[index]) + tuple(rec[2:6])
                                  + ((left, slopes[0][index] * left), (right, slopes[1][index] * right))
                                  + tuple(rec[8:]))
    return out


def _follows(group):
    """Rotate on three curves can turn more than once; a quaternion can't, and Translate doesn't turn."""
    return group.rel != "location" and group.size == 3


def _wild(group):
    return float("inf") if group.rel == "location" else _WILD


def channel_records(group, curves, plan, origin=0.0):
    """{channel axis: key records} of ``group`` from its curves (None = no curve)."""
    return _turned(curves, group.now(), group.read, plan, origin, None, _wild(group), _follows(group))


def curve_records(group, channels, plan, near):
    """{curve index: key records} of ``group`` from its three channels' curves (a channel without keys: its value now;
    ``near``: the curve values the first key stays near, or a function: ``_turned``)."""
    return _turned(channels, group.read(group.now()), group.write, plan, 0.0, near, _wild(group),
                   _follows(group))


def copy_plan(group, curves, picked, axes=None, origin=0.0):
    """``plan`` of ``channel_records`` for a copy of ``picked`` = {curve index: key records} of ``curves``. ``axes``:
    the channel axes copied, with a key at every copied time. None = keys picked in a key editor, where a curve stands
    for the channel it is named after: the picked curves' axes and those that have no curve to pick, without the times
    at which the axis' own curve has a key that was not picked."""
    times = {}
    for recs in picked.values():
        for rec in recs:
            times.setdefault(rec[0], rec)
    plan = {}
    for axis in range(3) if axes is None else sorted(axes):
        index = group.component(axis)
        fc = curves[index] if index is not None else None
        if axes is None and fc is not None and index not in picked:
            continue
        own = {rec[0]: rec for rec in picked.get(index, ())}
        plan[axis] = {t: own.get(t, rec) for t, rec in times.items()
                      if t in own or axes is not None or _key_at(fc, t + origin) is None}
    return plan
