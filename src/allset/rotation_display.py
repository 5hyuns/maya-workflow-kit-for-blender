# SPDX-License-Identifier: GPL-3.0-or-later
"""Quaternion / axis-angle rotations shown as Rotate X / Y / Z (Issue #131).

A received rig keeps its rotation mode (Rigify / FBX bones are
QUATERNION) — the Channel Box *shows* Euler and *writes* the quaternion back. Maya's rotation channels are always
Rotate X / Y / Z. Shown values are converted compatible with the last value
shown for that node (``Quaternion.to_euler(order, compat)``): a typed 270 comes back as 270, not -90 (2000 random
inputs within 0.002 deg). The last shown Euler is kit state, never written to the file.

``euler_curve`` is the same compat chain over a sequence of quaternions — the rule the rig FBX export
uses to rebuild rotation curves.
"""

from mathutils import Euler, Quaternion

EULER_MODES = frozenset({'XYZ', 'XZY', 'YXZ', 'YZX', 'ZXY', 'ZYX'})
SHOWN_ORDER = 'XYZ'          # rotate order xyz by default, like Maya

_shown = {}                  # node key -> last Euler shown / typed (radians)


def is_euler(node):
    return node.rotation_mode in EULER_MODES


def _key(node):
    owner = node.id_data
    return (owner.as_pointer(), getattr(node, "name", "")) if node is not owner else (owner.as_pointer(), "")


def quaternion_of(node):
    """The node's rotation as a quaternion (QUATERNION or AXIS_ANGLE nodes)."""
    if node.rotation_mode == 'QUATERNION':
        return Quaternion(node.rotation_quaternion)
    angle, *axis = node.rotation_axis_angle
    return Quaternion(axis, angle) if any(axis) else Quaternion()


def write_quaternion(node, q):
    if node.rotation_mode == 'QUATERNION':
        cur = Quaternion(node.rotation_quaternion)
        if cur.dot(q) < 0.0:          # keep the stored sign continuous (no flip in the F-curves)
            q = -q
        node.rotation_quaternion = q
    else:
        axis, angle = q.to_axis_angle()
        node.rotation_axis_angle = (angle, *axis)


def _same(a, b, eps=2e-6):
    """Same rotation (q and -q too); compares components: an angle from acos is noise near 1 in float32."""
    return (max(abs(x - y) for x, y in zip(a, b)) < eps) or (max(abs(x + y) for x, y in zip(a, b)) < eps)


def euler_from(q, compat=None, order=SHOWN_ORDER):
    """Euler of quaternion ``q`` closest to ``compat`` (Maya-style continuous angles)."""
    return q.to_euler(order, compat) if compat is not None else q.to_euler(order)


def _in_axes(q, axes):
    """Quaternion ``q`` (in the node's own axes) read in the axes ``axes`` (columns, in the node's axes)."""
    return q if axes is None else (axes.transposed() @ q.to_matrix() @ axes).to_quaternion()


def shown_euler(node, axes=None):
    """Rotate X / Y / Z the Channel Box shows for a non-Euler node (radians). ``axes``: the turn read about these
    axes (a joint's own Maya axes in its bone's, ``cb_nodes.joint_axes``) instead of the node's."""
    q = _in_axes(quaternion_of(node), axes)
    prev = _shown.get(_key(node))
    if prev is not None and _same(prev.to_quaternion(), q):
        return prev.copy()                       # the user's own numbers stay exactly as typed
    e = euler_from(q, prev)
    _shown[_key(node)] = e.copy()
    return e


def set_component(node, index, value, axes=None):
    """Type ``value`` (radians) into Rotate X / Y / Z of a non-Euler node; writes the quaternion. ``axes``: as in
    ``shown_euler``."""
    e = shown_euler(node, axes)
    e[index] = value
    q = Euler(e, SHOWN_ORDER).to_quaternion()
    if axes is not None:
        q = (axes @ q.to_matrix() @ axes.transposed()).to_quaternion()
    write_quaternion(node, q)
    _shown[_key(node)] = Euler(e, SHOWN_ORDER)


def remembered(node):
    """The Rotate X / Y / Z last shown or typed for ``node`` (None: none yet), to put back with ``remember`` after a
    rotation that was only set for a moment."""
    e = _shown.get(_key(node))
    return None if e is None else e.copy()


def remember(node, euler):
    if euler is None:
        _shown.pop(_key(node), None)
    else:
        _shown[_key(node)] = euler.copy()


def curve_path(node):
    return "rotation_quaternion" if node.rotation_mode == 'QUATERNION' else "rotation_axis_angle"


def euler_curve(quats, order=SHOWN_ORDER, start=None):
    """Continuous Euler angles for a sequence of quaternions (each compat with the one before)."""
    out, prev = [], start
    for q in quats:
        prev = euler_from(Quaternion(q), prev, order)
        out.append(prev.copy())
    return out


def forget():
    _shown.clear()
