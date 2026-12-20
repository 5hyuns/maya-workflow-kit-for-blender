# SPDX-License-Identifier: GPL-3.0-or-later
"""Point keys when a command moves the points of an object's data.

A point key (``vertices[3].co``, ``splines[0].bezier_points[1].handle_left`` ...) is a place in the object's own space.
Freeze Transformations, Center Pivot, Separate and Combine write another space into the points, so the keys go into it
as well (``transform``): the object looks the same on every frame, like in Maya. Combine also gives the new mesh the
vertex keys of every mesh it was made of (``bring``).
"""

from mathutils import Vector

from .. import compat
from . import point_key_guard as guard

SAME_FRAME = 1e-3


def _groups(data):
    """{data path: {axis: F-curve}} of the point curves of ``data``."""
    from .point_keys import is_point_path
    out = {}
    for fc in compat.id_fcurves(data):
        if fc.array_index < 3 and is_point_path(fc.data_path) and len(fc.keyframe_points):
            out.setdefault(fc.data_path, {})[fc.array_index] = fc
    return out


def _rest(data, path):
    """The point itself, for the axes without keys."""
    try:
        return Vector(tuple(data.path_resolve(path))[:3])
    except (ValueError, TypeError, IndexError):
        return Vector((0.0, 0.0, 0.0))


def _scale(fc, factor, offset):
    for kp in fc.keyframe_points:
        left, right = kp.handle_left[1], kp.handle_right[1]
        kp.co[1] = kp.co[1] * factor + offset
        kp.handle_left[1], kp.handle_right[1] = left * factor + offset, right * factor + offset
    fc.update()


class _Key:
    """What one key holds, read before any curve changes."""

    def __init__(self, kp):
        self.frame, self.value = kp.co
        self.left, self.right = tuple(kp.handle_left), tuple(kp.handle_right)
        self.look = {n: getattr(kp, n) for n in ("interpolation", "easing", "back", "amplitude", "period", "type",
                                                 "handle_left_type", "handle_right_type")}

    def handle(self, side, time):
        """The value of the handle ``side`` at ``time``: its line through the key."""
        t, v = self.left if side == 0 else self.right
        if abs(t - self.frame) < 1e-6:
            return self.value
        return self.value + (v - self.value) * (time - self.frame) / (t - self.frame)


def _mix(collection, path, curves, matrix, rest):
    """The axes depend on each other (a rotation): every axis gets a key wherever one of them has one."""
    keys = {axis: [_Key(kp) for kp in fc.keyframe_points] for axis, fc in curves.items()}
    frames = []
    for frame in sorted(k.frame for ks in keys.values() for k in ks):
        if not frames or frame - frames[-1] > SAME_FRAME:
            frames.append(frame)
    rows = []           # (the key that gives the look, values, left handle, right handle) of every frame
    for frame in frames:
        here = {a: next((k for k in ks if abs(k.frame - frame) <= SAME_FRAME), None) for a, ks in keys.items()}
        lead = next(k for k in here.values() if k is not None)
        points = []
        for side, time in ((None, frame), (0, lead.left[0]), (1, lead.right[0])):
            p = rest.copy()
            for axis, k in here.items():
                if k is None:
                    p[axis] = curves[axis].evaluate(time)
                else:
                    p[axis] = k.value if side is None else k.handle(side, time)
            points.append((time, matrix @ p))
        rows.append((lead, points))
    template = next(iter(curves.values()))
    for axis in range(3):
        if axis not in curves and all(abs(matrix[axis][a]) < 1e-9 for a in curves):
            continue                        # nothing animated reaches this axis
        fc = curves.get(axis)
        if fc is None:
            fc = collection.new(path, index=axis)
            fc.mute, fc.extrapolation = template.mute, template.extrapolation
        have = fc.keyframe_points
        if len(have) != len(rows):
            have.clear()
            have.add(len(rows))
        for kp, (lead, points) in zip(have, rows):
            for name, value in lead.look.items():
                setattr(kp, name, value)
            (t, v), (lt, lv), (rt, rv) = points
            kp.co = (t, v[axis])
            kp.handle_left, kp.handle_right = (lt, lv[axis]), (rt, rv[axis])
        fc.update()


def transform(data, matrix):
    """The points of ``data`` are about to be moved by ``matrix``: their keys too. The action becomes its own."""
    ad = getattr(data, "animation_data", None)
    if ad is None or ad.action is None or not _groups(data) or not guard.own_action(data):
        return
    collection = compat.id_fcurve_collection(data)
    straight = all(abs(matrix[i][j]) < 1e-9 for i in range(3) for j in range(3) if i != j)
    for path, curves in _groups(data).items():
        if straight:
            for axis, fc in curves.items():
                _scale(fc, matrix[axis][axis], matrix[axis][3])
        else:
            _mix(collection, path, curves, matrix, _rest(data, path))


# --- Combine --------------------------------------------------------------------------------------------------------

def _curves_for(data):
    """The F-curve collection of ``data``, made when it has none."""
    import bpy
    ad = data.animation_data or data.animation_data_create()
    if ad.action is None:
        ad.action = bpy.data.actions.new(f"{data.name}Action")
    action = ad.action
    if ad.action_slot is None:
        ad.action_slot = action.slots.new('MESH', data.name)
    layer = action.layers[0] if action.layers else action.layers.new("Layer")
    strip = layer.strips[0] if layer.strips else layer.strips.new(type='KEYFRAME')
    return strip.channelbag(ad.action_slot, ensure=True).fcurves


def bring(lead, others):
    """The mesh objects ``others`` are about to be joined into ``lead``: their vertex keys go with them. They wait on
    the mesh of ``lead`` like the curves of vertices that are gone, until the vertices are there."""
    if lead.data.library is None and not guard.stale(lead.data) and guard.vertex_curves(lead.data):
        guard.number_vertices(lead.data)        # keyed by one of Blender's own commands: no numbers yet
        lead.data[guard.COUNT] = guard.vertex_count(lead.data)
    for ob in others:
        me = ob.data
        if me is lead.data or me.library is not None or guard.stale(me) or not guard.vertex_curves(me):
            continue
        if me.users > 1:
            me = ob.data = me.copy()        # other objects keep theirs
        transform(me, lead.matrix_world.inverted_safe() @ ob.matrix_world)
        guard.number_vertices(me, anew=True)
        guard.hand_over(me, lead.data, _curves_for)
