# SPDX-License-Identifier: GPL-3.0-or-later
"""Channel Box nodes: the objects or pose bones the Channel Box shows and edits (the lead first, then the other
selected nodes), the nodes picked by name beside the object selection, and the scene facts kept between redraws.
Entry points: lead, targets, target_count, selected_bones, field_lead, component_mode, picked_nodes,
set_picked_nodes, lead_deformer, shape_only, lead_shape, shape_picked, keep_through_click.
Related: cb_values.py, channel_box.py."""

import bpy

from .. import compat


# --- nodes: objects or pose bones -------------------------------------------------
# A Maya joint is a pose bone. Pose bones carry the
# same RNA names as objects (location / rotation_euler / scale / lock_* / rotation_mode / ID
# properties); only their animation lives on the armature object (``pose.bones["n"].<path>``).

def is_bone(node):
    return isinstance(node, bpy.types.PoseBone)


def is_root_joint(node):
    """A joint without a parent joint: a Maya root joint (its parent is the world)."""
    return is_bone(node) and node.parent is None


def root_translate(pb, location=None):
    """Translate X / Y / Z of a root joint = its position (a root joint at (3, 2, 1) shows Translate
    3 / 2 / 1): rest head + pose offset, through the skeleton object's own transform (its parent's space, where the
    skeleton's origin sits on the root joint), in the kit's Z-up axes like every object Translate
    (operators/joint_edit.joint_translate shows the same in Edit mode). Blender keeps a pose bone's offset in the
    bone's rest axes."""
    b = pb.bone
    loc = pb.location if location is None else location
    return pb.id_data.matrix_basis @ (b.head_local + b.matrix_local.to_3x3().normalized() @ loc)


def set_root_translate(pb, t):
    """Move root joint ``pb`` so ``root_translate`` reads ``t`` (Blender length)."""
    pb.location = joint_location(pb, t)


def edit_joint(pb):
    """(skeleton object, edit bone) of joint ``pb`` while its skeleton is in Edit mode, else None: there a joint's
    Translate is read and written on the joint itself (``operators/joint_edit``), the place the Channel Box's
    Translate fields of that mode and the Status Line input use."""
    arm = pb.id_data
    if arm.mode != 'EDIT':
        return None
    eb = arm.data.edit_bones.get(pb.name)
    return (arm, eb) if eb is not None else None


def joint_translate(pb, location=None):
    """Maya Translate X / Y / Z of joint ``pb`` (Blender length): a root joint's position (``root_translate``); a child
    joint's offset from its parent in the parent's Maya frame (``joint_frames.translate_frame``), with its pose offset
    (a joint the parent's X points at reads 3 0 0, like Maya's Joint Tool chain). ``joint_edit.joint_translate`` shows the same in Edit mode; posing
    the parent does not change it, like Maya. ``location``: the Translate the joint has with that bone location (a
    key's), instead of its location now. In skeleton Edit mode: the joint's Translate there (``edit_joint``)."""
    edit = edit_joint(pb) if location is None else None
    if edit is not None:
        from ..operators import joint_edit
        return joint_edit.joint_translate(edit[1], edit[0])
    if pb.parent is None:
        return root_translate(pb, location)
    from ..operators import joint_frames
    b, p = pb.bone, pb.bone.parent
    loc = pb.location if location is None else location
    offset = b.head_local - p.head_local + b.matrix_local.to_3x3().normalized() @ loc
    return joint_frames.translate_frame(p, pb.id_data).transposed() @ offset


def joint_location(pb, t):
    """The bone location of joint ``pb`` at which ``joint_translate`` reads ``t`` (Blender length)."""
    from mathutils import Vector
    b = pb.bone
    rest = b.matrix_local.to_3x3().normalized().transposed()
    if pb.parent is None:
        return rest @ (pb.id_data.matrix_basis.inverted_safe() @ Vector(t) - b.head_local)
    from ..operators import joint_frames
    p = b.parent
    return rest @ (joint_frames.translate_frame(p, pb.id_data) @ Vector(t) - (b.head_local - p.head_local))


def set_joint_translate(pb, t):
    """Move joint ``pb`` (its pose offset) so ``joint_translate`` reads ``t`` (Blender length). A child joint held at
    its parent's end is freed so the value moves it, like Maya (``joint_free``). In skeleton Edit mode the joint itself
    moves and the joints below follow (``joint_edit.set_joint_translate``, Preserve Children as set there)."""
    edit = edit_joint(pb)
    if edit is not None:
        from ..operators import joint_edit
        joint_edit.set_joint_translate(edit[0], edit[1], t, joint_edit.preserve_children())
        return
    pb.location = joint_location(pb, t)
    from ..operators import joint_free
    joint_free.request(pb)


def joint_translate_axes(pb):
    """The 3x3 matrix that turns joint ``pb``'s bone location into its Maya Translate (``joint_translate`` = this @
    ``pb.location`` + a fixed offset): row i says which bone location components Translate X / Y / Z reads."""
    rest = pb.bone.matrix_local.to_3x3().normalized()
    if pb.parent is None:
        return pb.id_data.matrix_basis.to_3x3() @ rest
    from ..operators import joint_frames
    return joint_frames.translate_frame(pb.bone.parent, pb.id_data).transposed() @ rest


def joint_location_indices(pb, axis):
    """The bone location components (0 - 2) Maya Translate ``axis`` (0 = X) of joint ``pb`` reads: one when the
    joint's Translate axes lie along the bone's axes (a root joint, a joint whose orient is a quarter turn), more
    when they don't. The one rule for which curves keying, cutting and reading one joint Translate channel touch,
    like Maya, where each of translateX / Y / Z has its own curve."""
    row = joint_translate_axes(pb)[axis]
    top = max(abs(v) for v in row)
    return tuple(j for j in range(3) if abs(row[j]) > top * 1e-5) if top > 0.0 else (axis,)


def joint_lock_index(pb, axis):
    """The bone location component that carries Maya Translate ``axis``'s lock: the one it reads most (one component
    per axis, never shared), so a lock on Translate X stops the move along that axis and keeps Y and Z free."""
    import itertools
    a = joint_translate_axes(pb)
    best = max(itertools.permutations(range(3)), key=lambda p: sum(abs(a[i][p[i]]) for i in range(3)))
    return best[axis]


MAYA_ROTATE_ORDERS = ('XYZ', 'YZX', 'ZXY', 'XZY', 'YXZ', 'ZYX')    # Maya's Rotate Order menu (rotateOrder 0 - 5)


# --- a joint's Rotate / Scale: one owner for the Channel Box, the Attribute Editor, getAttr / setAttr, keys, SDK ----
# Like Maya, a joint's Rotate and Scale turn and stretch it in its own rest axes (after its jointOrient), not in its
# parent's: a joint whose X runs down the bone turns about the bone with Rotate X and stretches along it with Scale X.
# Blender keeps the pose in the bone's own axes; the joint's Maya axes are its Translate frame for its children
# (``joint_frames.translate_frame``), so Rotate / Scale use the same axis names its children's Translate does.

AXIS_TOL = 1e-4


def joint_axes(pb):
    """Joint ``pb``'s Maya axes X, Y, Z (columns) in its bone's rest axes: the axes its Rotate and Scale turn and
    stretch about."""
    from ..operators import joint_frames
    rest = pb.bone.matrix_local.to_3x3().normalized()
    return rest.transposed() @ joint_frames.translate_frame(pb.bone, pb.id_data)


def joint_axis_map(pb):
    """((bone axis, sign) for Maya X, Y, Z, aligned) of joint ``pb``: the bone axis each Maya axis lies along (the
    nearest one, never shared) and its direction; ``aligned`` when every Maya axis lies on a bone axis (a joint
    oriented by the Joint Tool or Orient Joint, a script joint along a world axis)."""
    import itertools
    a = joint_axes(pb)
    best = max(itertools.permutations(range(3)), key=lambda p: sum(abs(a[p[i]][i]) for i in range(3)))
    pairs = tuple((best[i], 1.0 if a[best[i]][i] >= 0.0 else -1.0) for i in range(3))
    return pairs, all(abs(a[best[i]][i]) > 1.0 - AXIS_TOL for i in range(3))


def joint_rotate(pb, euler=None, near=None):
    """Maya Rotate X / Y / Z of joint ``pb`` (radians), the number the Channel Box, the Attribute Editor and getAttr
    show. When its Maya axes lie on the bone's axes (``joint_axis_map``) each Rotate is one bone Euler component
    (Rotate X of a joint whose X runs down the bone = the turn about the bone), so keys stay one curve per channel
    and turns past 180 keep their number; otherwise the bone's turn read about the joint's axes, in its Rotate Order.
    A Quaternion / Axis Angle joint shows its turn about the joint's axes (``rotation_display.shown_euler``).
    ``euler``: the bone Euler values to read (a key's) instead of the ones now; ``near``: Rotate values to read the
    turn nearest to (the key's before), where the joint's axes lie off the bone's."""
    from mathutils import Euler, Vector
    if pb.rotation_mode not in MAYA_ROTATE_ORDERS:
        from .. import rotation_display
        return Vector(rotation_display.shown_euler(pb, joint_axes(pb)))
    e = pb.rotation_euler if euler is None else euler
    pairs, aligned = joint_axis_map(pb)
    if aligned:
        return Vector([s * e[j] for j, s in pairs])
    a = joint_axes(pb)
    order = joint_rotate_order(pb)
    turn = a.transposed() @ Euler(e, pb.rotation_mode).to_matrix() @ a
    return Vector(turn.to_euler(order) if near is None else turn.to_euler(order, Euler(near, order)))


def joint_rotation(pb, r, current=None):
    """The bone Euler values (in the bone's rotation mode) at which ``joint_rotate`` reads ``r`` (radians), nearest to
    ``current`` (the bone's Euler values now, or a key's). Euler joints only (a Quaternion joint is written by
    ``set_joint_rotate``)."""
    from mathutils import Euler
    current = (pb.rotation_euler if current is None else Euler(current, pb.rotation_mode)).copy()
    pairs, aligned = joint_axis_map(pb)
    if aligned:
        for i, (j, s) in enumerate(pairs):
            current[j] = s * r[i]
        return current
    a = joint_axes(pb)
    turn = a @ Euler(r, joint_rotate_order(pb)).to_matrix() @ a.transposed()
    return turn.to_euler(pb.rotation_mode, current)


def set_joint_rotate(pb, axis, value):
    """Type ``value`` (radians) into joint ``pb``'s Maya Rotate ``axis`` (0 = X): its other Rotate values stay."""
    if pb.rotation_mode not in MAYA_ROTATE_ORDERS:
        from .. import rotation_display
        rotation_display.set_component(pb, axis, value, joint_axes(pb))
        return
    r = joint_rotate(pb)
    r[axis] = value
    pb.rotation_euler = joint_rotation(pb, r)


def joint_scale(pb, scale=None):
    """Maya Scale X / Y / Z of joint ``pb``: the bone's scale along the bone axis each Maya axis lies on
    (``joint_axis_map``), so Scale X of a joint whose X runs down the bone stretches it along the bone. ``scale``: the
    bone scale to read (a key's) instead of the one now."""
    from mathutils import Vector
    s = pb.scale if scale is None else scale
    return Vector([s[j] for j, _sign in joint_axis_map(pb)[0]])


def joint_bone_scale(pb, s, current=None):
    """The bone scale at which ``joint_scale`` reads ``s`` (``current``: the bone scale it starts from, a key's)."""
    out = (pb.scale if current is None else current).copy()
    for i, (j, _sign) in enumerate(joint_axis_map(pb)[0]):
        out[j] = s[i]
    return out


def joint_rotate_indices(pb, axis):
    """The bone rotation_euler components (0 - 2) Maya Rotate ``axis`` of joint ``pb`` reads: the one bone axis it
    lies on, all three when its axes don't lie on the bone's (``joint_rotate`` mixes them there); None for a
    Quaternion / Axis Angle joint (its rotation is one curve set)."""
    if pb.rotation_mode not in MAYA_ROTATE_ORDERS:
        return None
    pairs, aligned = joint_axis_map(pb)
    return (pairs[axis][0],) if aligned else (0, 1, 2)


def joint_channel_index(pb, kind, axis):
    """The one bone component (0 - 2) carrying Maya channel ``kind`` ('LOC', 'ROT', 'SCALE') ``axis`` of joint ``pb``:
    its lock, the curve the Channel Box colours it by, a driven key's component."""
    if kind == "LOC":
        return joint_lock_index(pb, axis)
    return joint_axis_map(pb)[0][axis][0]


def joint_curve_axis(pb, kind, index):
    """The Maya axis (0 - 2) whose channel keys bone component ``index`` of joint ``pb``'s ``kind`` curves (the
    inverse of ``joint_channel_index``): the name the Graph Editor gives the curve."""
    return next((i for i in range(3) if joint_channel_index(pb, kind, i) == index), index)


def joint_channel_sign(pb, kind, axis):
    """+1 / -1: the direction of the bone component (``joint_channel_index``) along Maya Rotate ``axis``."""
    return joint_axis_map(pb)[0][axis][1] if kind == "ROT" else 1.0


# --- a curve as a Maya channel: the animation clipboard copies and pastes channels, like Maya (rotateX onto rotateX)
# A joint's Translate / Rotate / Scale curve is the bone component its channel lies on (``joint_channel_index``); its
# values become the channel's by a turn (factor, offset): the direction of the component for Rotate, the way to the
# parent for Translate. Any other curve is its own channel. Where a channel reads several curves (``curves_mixed``) no
# one of them is a channel: their keys are read and written together (``cb_channel_groups``).

_CURVE_KINDS = {"location": "LOC", "rotation_euler": "ROT", "scale": "SCALE"}
SAME = (1.0, 0.0)           # the turn that changes nothing


def _channel_kind(node, path, index):
    kind = _CURVE_KINDS.get(path.rsplit(".", 1)[-1])
    if kind is None or not is_bone(node) or not 0 <= index < 3 or curves_mixed(node, path):
        return None
    if kind == "ROT" and node.rotation_mode not in MAYA_ROTATE_ORDERS:
        return None
    return kind


def curves_mixed(node, path):
    """True for a joint whose three bone curves ``path`` ("location" / "rotation_euler", or ending so) hold its three
    channels together: its Translate axes lie off its bone's axes (``joint_location_indices``), or it turns in an Euler
    mode and its Maya axes lie off them (``joint_axis_map`` not aligned)."""
    if not is_bone(node):
        return False
    leaf = path.rsplit(".", 1)[-1]
    if leaf == "location":
        return any(len(joint_location_indices(node, axis)) > 1 for axis in range(3))
    return (leaf == "rotation_euler" and node.rotation_mode in MAYA_ROTATE_ORDERS
            and not joint_axis_map(node)[1])


def _channel_turn(node, kind, axis, adds):
    """(factor, offset) of joint ``node``: channel ``kind`` ``axis`` = factor x its bone component + offset."""
    if kind != "LOC":
        return joint_channel_sign(node, kind, axis), 0.0
    from mathutils import Vector
    factor = joint_translate_axes(node)[axis][joint_lock_index(node, axis)]
    if abs(factor) < 1e-9:          # a skeleton scaled to nothing
        return SAME
    return factor, 0.0 if adds else joint_translate(node, Vector((0.0, 0.0, 0.0)))[axis]


def curves_are_channels(node, path, axes):
    """True when ``node``'s curves ``path`` ("location" / "rotation_euler" / "scale", or ending so) hold the values of
    its channels ``axes`` as they are, whatever component each lies on: an object, a joint whose axes run along its
    bone's (Translate: that lies at its parent too)."""
    if curves_mixed(node, path):
        return False
    return all(abs(factor - 1.0) < 1e-5 and abs(offset) < 1e-6
               for axis in axes for _index, (factor, offset) in [channel_curve(node, path, axis)])


def curve_channel(node, path, index, adds=False):
    """(channel axis, turn) of component ``index`` of ``node``'s curve ``path`` ("rotation_euler", or ending so): a
    joint's Translate / Rotate / Scale curve gives the Maya axis it keys and the (factor, offset) that turns its values
    into that channel's (Translate: Blender length); any other curve (index, ``SAME``). ``adds``: the curve is on an
    additive animation layer, its Translate a move from the one below it."""
    kind = _channel_kind(node, path, index)
    if kind is None:
        return index, SAME
    axis = joint_curve_axis(node, kind, index)
    return axis, _channel_turn(node, kind, axis, adds)


def channel_curve(node, path, axis, adds=False):
    """(component index, turn) of ``node``'s curve ``path`` that keys channel ``axis``: the inverse of
    ``curve_channel``, the turn makes the channel's values the curve's."""
    kind = _channel_kind(node, path, axis)
    if kind is None:
        return axis, SAME
    factor, offset = _channel_turn(node, kind, axis, adds)
    return joint_channel_index(node, kind, axis), (1.0 / factor, -offset / factor)


# --- Rotate Order: one owner for the Channel Box and Attribute Editor menus, setAttr / getAttr .rotateOrder, Reorder
# Rotation, new joints, Mirror Joints and rig FBX import ---------------------------------------------------------------
# Maya's rotate order xyz turns about X first, then Y, then Z: Blender's Euler mode 'XYZ' does the same, so an object's
# Rotate Order is its Euler mode of the same letters. A joint turns about its own Maya axes, which lie on its bone's
# axes in another order (a Joint Tool joint's X runs down the bone = bone Y), so its bone's Euler mode names the bone
# axes each Maya axis lies on, in the Maya order (``joint_axis_map``; a sign does not change the order). A joint whose
# axes are off the bone's (``joint_axis_map`` not aligned) takes the nearest bone axes; its Rotate values still compose
# exactly in its Maya order (``joint_rotate`` / ``joint_rotation`` read and write them about its own axes).

def joint_bone_rotation_mode(pb, order):
    """The bone Euler mode of joint ``pb`` that turns it in Maya rotate order ``order`` ('XYZ' ... 'ZYX')."""
    pairs = joint_axis_map(pb)[0]
    return "".join("XYZ"[pairs["XYZ".index(c)][0]] for c in order)


def joint_rotate_order(pb, mode=None):
    """The Maya rotate order of joint ``pb`` (the inverse of ``joint_bone_rotation_mode``): the order its bone Euler
    mode (``mode``, else its own) turns its Maya axes in."""
    inv = {j: i for i, (j, _s) in enumerate(joint_axis_map(pb)[0])}
    return "".join("XYZ"[inv["XYZ".index(c)]] for c in (pb.rotation_mode if mode is None else mode))


def rotate_order(node):
    """Maya Rotate Order ('XYZ' ... 'ZYX') of an object or joint; None for a Quaternion / Axis Angle node."""
    if node.rotation_mode not in MAYA_ROTATE_ORDERS:
        return None
    return joint_rotate_order(node) if is_bone(node) else node.rotation_mode


def euler_mode(node, order):
    """The Blender Euler mode that gives object or joint ``node`` Maya rotate order ``order``."""
    return joint_bone_rotation_mode(node, order) if is_bone(node) else order


def set_rotate_order(node, order):
    """Maya Rotate Order (one rule: the Attribute Editor menu, the Channel Box, setAttr .rotateOrder): the rotate
    values stay and the orientation changes, like Maya. A Quaternion / Axis Angle node becomes Euler keeping its
    orientation (Blender's conversion)."""
    mode = euler_mode(node, order)
    if node.rotation_mode not in MAYA_ROTATE_ORDERS:
        node.rotation_mode = mode
    elif is_bone(node):
        r = joint_rotate(node)
        node.rotation_mode = mode
        node.rotation_euler = joint_rotation(node, r)
    else:
        values = tuple(node.rotation_euler)
        node.rotation_mode = mode
        node.rotation_euler = values


# --- world placement: one owner for "put this node at a world point" (the Status Line input, the script commands
# move and xform -ws) -------------------------------------------------------------------------------------------------

def _shown(ob):
    try:
        return ob.visible_get()
    except RuntimeError:                # not in this view layer
        return False


def object_world(ob):
    """World matrix of an object as its values are now. Blender does not work out the matrix of an object whose
    Visibility is off, so ``matrix_world`` of a hidden node stays where it was when it was hidden: a hidden node's
    matrix is built from its own values and the nodes above it (an object parent, or a joint). One that a constraint
    moves, or that hangs on anything else (a vertex, a curve), keeps the matrix Blender has."""
    if _shown(ob) or any(not con.mute for con in ob.constraints):
        return ob.matrix_world
    parent = ob.parent
    if parent is None:
        return ob.matrix_basis.copy()
    if ob.parent_type == 'OBJECT':
        above = object_world(parent)
    elif ob.parent_type == 'BONE' and parent.pose is not None and ob.parent_bone in parent.pose.bones:
        from mathutils import Matrix
        joint = parent.pose.bones[ob.parent_bone]       # (a child of a bone hangs at the bone's end)
        above = object_world(parent) @ joint.matrix @ Matrix.Translation((0.0, joint.bone.length, 0.0))
    else:
        return ob.matrix_world
    return above @ ob.matrix_parent_inverse @ ob.matrix_basis


_TURNING_KEYS = ("rx", "ry", "rz", "sx", "sy", "sz")


def joint_above(pb):
    """What stands above joint ``pb``'s own bone values in its skeleton's space (4x4): its rest place, moved by the
    joints above it."""
    rest = pb.bone.matrix_local
    if pb.parent is None:
        return rest
    return pb.parent.matrix @ pb.parent.bone.matrix_local.inverted_safe() @ rest


def above(node):
    """World matrix (4x4) of everything above an object's or a joint's own Translate / Rotate / Scale, without what
    its constraints do: the parent and its parent inverse, or the skeleton and the joints above. None for an object
    that hangs on a joint, a vertex or a curve."""
    from mathutils import Matrix
    if is_bone(node):
        return object_world(node.id_data) @ joint_above(node)
    if node.parent is None:
        return Matrix.Identity(4)
    return object_world(node.parent) @ node.matrix_parent_inverse if node.parent_type == 'OBJECT' else None


def constraint_turns(node):
    """True when ``node`` shows the Rotate or Scale a constraint gives it: the axes its Translate runs along are those
    above it (``above``), not the ones it stands in. Not where the node's own values count too
    (``cb_values.own_value_enters``): there the constraint's turn stands above them."""
    from . import cb_values
    return any(cb_values.own_value_hidden(node, key) for key in _TURNING_KEYS)


def translate_frame(node):
    """The 3x3 matrix that takes a change of ``node``'s own location (an object's, a joint's bone location) to
    world space: everything above it (parent, parent inverse, the skeleton, the joints above). The turn or scale a
    constraint gives the node is the Rotate or Scale it shows and not above it, like Maya: a cube a parent constraint
    holds to a turned locator still moves along world X by its Translate X."""
    frame = above(node) if constraint_turns(node) else None
    if frame is not None:
        return frame.to_3x3()
    own = node.matrix_basis.inverted_safe()
    if is_bone(node):
        return (object_world(node.id_data) @ node.matrix @ own).to_3x3()
    return (object_world(node) @ own).to_3x3()


def world_position(node, pivot=False):
    """World position of ``node`` (Blender length): an object's Translate point (``pivot``: its pivot, the Translate
    point plus the kit's pivot offset), a joint's position. The view layer must be up to date; a hidden node is
    read from its own values (``object_world``)."""
    if is_bone(node):
        edit = edit_joint(node)
        if edit is not None:
            return object_world(edit[0]) @ edit[1].head
        return object_world(node.id_data) @ node.matrix.translation
    here = object_world(node).translation.copy()
    if not pivot:
        from mathutils import Vector
        here -= translate_frame(node) @ Vector(node.delta_location)
    return here


_UNMOVED = 1e-9     # Blender length: a Translate value a move leaves as it was
_UNFED = 1e-5       # of a channel's largest matrix number: a world axis below it does not reach the channel


def _fed_channels(axes, delta, placed):
    """Which Translate channels a move by the world vector ``delta`` changes, [(moved, placed)] for X Y Z. ``axes``:
    the 3x3 matrix from a world step to the channels. The matrices are single precision, so a quarter turn above the
    node leaves 4e-8 where a 0 belongs, and a move of 100 would seem to change every channel. The limit is on the
    matrix and not on the step's length: a real step of 0.0001 on one axis still counts beside 100 on another. Steps
    that cancel out (along a diagonal under a parent turned 45) leave rounding below 1e-6 of what went in."""
    out = []
    for row in axes:
        top = max(abs(v) for v in row)
        fed = [a for a in range(3) if abs(row[a]) > top * _UNFED]
        parts = [row[a] * delta[a] for a in fed]
        out.append((abs(sum(parts)) > max(_UNMOVED, 1e-6 * sum(map(abs, parts))), any(a in fed for a in placed)))
    return out


_TRANSLATE_KEYS = ("tx", "ty", "tz")


def moved_channels(node, delta, placed=(), own_axes=False):
    """{channel: value} (Blender length, the Channel Box values) of the Translate channels ``node`` takes once it is
    moved by the world vector ``delta`` (``own_axes``, an object: along the axes its shown Rotate gives it, in its
    parent's units): an object's, or a joint's (root or child, ``joint_translate``). The caller
    writes them with ``write_channel``, so a locked channel keeps its value and a child joint held at its parent's end
    is freed, like every other Translate entry. A Translate channel of an object or a joint that a constraint drives
    alone moves from the value it shows, like Maya, and is left out when the move does not change it; any other
    channel is always there. ``placed``: the world axes (0 1 2) ``delta`` puts the node at a given point of; there an
    unmoved constrained channel that has a key at the current frame is there with the value it shows, so the point given
    again corrects that key. The view layer must be up to date."""
    from mathutils import Vector
    from . import cb_values
    edit = edit_joint(node) if is_bone(node) else None
    if edit is not None:
        from ..operators import joint_edit
        return dict(zip(_TRANSLATE_KEYS, joint_edit.moved_translate(edit[0], edit[1], delta)))
    start = Vector(node.location)
    to_own = cb_values.shown_turn(node) if own_axes else translate_frame(node).inverted_safe()
    end = start + to_own @ Vector(delta)
    axes = to_own
    if is_bone(node):
        start, end = (Vector(joint_translate(node, loc)) for loc in (start, end))
        axes = joint_translate_axes(node) @ to_own
    step = end - start
    out = {}
    for i, (key, (moves, given)) in enumerate(zip(_TRANSLATE_KEYS, _fed_channels(axes, delta, placed))):
        if not cb_values.edited_as_shown(node, key):
            out[key] = end[i]
        elif moves or (given and cb_values.keyed_now(node, key)):
            # ``placed``: the step is the way from where the node stands
            out[key] = (cb_values.driven_value if placed else cb_values.start_value)(node, key) + step[i]
    return out


def bone_selected(pb):
    return pb.select                    # 5.x: the selection is on the pose bone (Bone.select is gone)


def set_bone_selected(pb, state):
    pb.select = state


def active_object(context=None):
    """``context.active_object``, else the view layer's: a depsgraph handler running while a File Browser or
    Preferences window has the context gets no ``active_object`` member."""
    context = context or bpy.context
    if hasattr(context, "active_object"):
        return context.active_object
    view_layer = getattr(context, "view_layer", None)
    return view_layer.objects.active if view_layer is not None else None


def pose_armature(context=None):
    """The active armature when it is in pose mode (= Maya: joints are being picked)."""
    ob = active_object(context)
    return ob if ob is not None and ob.type == 'ARMATURE' and ob.mode == 'POSE' else None


def placing_joints(context=None):
    ob = active_object(context)
    return ob is not None and ob.type == 'ARMATURE' and ob.mode == 'EDIT'


# --- scene facts kept between redraws -------------------------------------------------------------------------------
# The Channel Box asks who the lead is and what drives it many times per redraw (every value field's getter, the
# rename button's poll, the "+N" count, the 10 Hz value watch), so the two answers that need a walk over every object
# of the scene are kept: which objects are skeletons, and which kit deformers a handle drives. The skeletons are found
# again when objects may have come or gone (``outliner.objects_version``), the deformers after any depsgraph update
# that is not a pure move (adding, removing or linking objects and every modifier edit send the Scene in the update),
# an undo / redo and a file load (``_generation``). A kept answer is checked on use: Blender
# hands out one Python object per ID and makes it raise ReferenceError once the ID is removed, and a kept modifier is
# looked up by name on its object again (``bpy.data.objects.get`` would walk the whole list).

_generation = [0]

_skeletons = {}     # view layer pointer -> (objects version, its armature objects in its object order)


def layer_armatures(view_layer):
    """The armature objects of ``view_layer`` in its object order (an object never changes its type). Kept until
    objects may have come or gone (``outliner.objects_version``: a selection, a rename or a move keeps the list)."""
    from .outliner import objects_version
    version = objects_version()
    vkey = view_layer.as_pointer()
    got = _skeletons.get(vkey)
    if got is not None and got[0] == version:
        try:
            for ob in got[1]:
                ob.as_pointer()
            return list(got[1])
        except ReferenceError:
            pass
    obs = [o for o in view_layer.objects if o.type == 'ARMATURE']
    if len(_skeletons) > 8:
        _skeletons.clear()
    _skeletons[vkey] = (version, tuple(obs))
    return obs


def pose_objects(context=None):
    context = context or bpy.context
    arm = pose_armature(context)
    if arm is None:
        return []
    others = [o for o in layer_armatures(context.view_layer) if o is not arm and o.mode == 'POSE']
    return [arm] + others


def picked_indices(arm):
    """Indices of the picked pose bones of armature ``arm`` (``bone_selected``), read in one call: the Channel Box and
    the Time Slider ask on every redraw, a rig has hundreds of bones. A joint's Visibility doesn't change whether it
    is picked: like Maya, a hidden joint that is selected (its Visibility set to 0 in the Channel Box, by the script
    command setAttr or by a key) stays in the selection list, the Channel Box and Attribute Editor node. The one rule
    for which joints are picked; every reader of the joint selection asks it."""
    import numpy as np
    bones = arm.pose.bones
    sel = np.zeros(len(bones), dtype=bool)
    if len(bones):
        bones.foreach_get("select", sel)        # = bone_selected
    return np.flatnonzero(sel)


def picked_names(arm):
    """Names of the picked pose bones of ``arm`` (``picked_indices``), in bone order."""
    bones = arm.pose.bones
    return [bones[int(i)].name for i in picked_indices(arm)]


def _picked(context):
    """(pose bones, indices of the picked ones) per posed armature (``picked_indices``)."""
    for arm in pose_objects(context):
        idx = picked_indices(arm)
        if len(idx):
            yield arm.pose.bones, idx


def selected_bones(context=None):
    """The picked pose bones of the posed armatures (armature order, then bone order), hidden ones too."""
    return [bones[int(i)] for bones, idx in _picked(context) for i in idx]


_drawing_lead = []     # [the lead] while the Channel Box draws (ALLSET_PT_channel_box.body)
# [dock region pointer, _generation, the lead] from the Channel Box's draw until that region has drawn: Blender reads
# every value field again after the panel's draw returns (it ends and draws the block), each read asking for the lead
_field_lead = []
# channel key -> the text of its value field, for the reads of one Channel Box draw (the same span as the lead above:
# Blender reads each field two or three times per redraw, and nothing can change a value while a region draws)
_field_texts = {}


def _in_draw():
    """True inside the span of one Channel Box draw (``field_lead``'s draw-time lead)."""
    if _drawing_lead:
        return True
    if _field_lead and _field_lead[1] == _generation[0]:
        region = getattr(bpy.context, "region", None)
        return region is not None and region.as_pointer() == _field_lead[0]
    return False


def field_lead():
    """The lead for a Channel Box value field's getter. During the dock region's draw it is the one the Channel Box
    found when it drew (the selection can't change while a region draws); any other caller (Python, an operator,
    another region, after a scene change) finds it again."""
    if _drawing_lead:
        return _drawing_lead[0]
    if _in_draw():
        return _field_lead[2]
    return lead()


def _end_field_reads():
    _field_lead.clear()
    _field_texts.clear()


def region_drawn():
    """A Properties region finished drawing (ui/maya_dock.py's POST_PIXEL callback): the draw-time lead ends."""
    _end_field_reads()


# --- nodes picked by name -------------------------------------------------------------------------------------------
# Maya's selection list holds nodes the kit keeps outside Blender's object selection: a deformer node picked by name
# (select ffd1), a material made by shadingNode, a polyExtrudeFace node. They stay picked while the object selection
# is the one they were picked with: a click on an object in the viewport or the Outliner replaces Maya's selection,
# so it drops them.

# A shape picked by name (select cameraShape1) is one of these nodes too: its object is selected in Blender (the view
# draws it picked, W puts the manipulator on it) while the transform itself is not in Maya's selection list
# ("shapes" holds those objects' names).

_picked_nodes = {"items": [], "first": False, "sig": None, "shapes": (), "order": None}


def _object_signature(context=None):
    """The picked objects' names (``dag.picked``, the active one last when picked)."""
    from ..operators import dag
    context = context or bpy.context
    view_layer = getattr(context, "view_layer", None)
    if view_layer is None:
        return None
    sel = [o for o in dag.picked(context) if o is not None]
    active = view_layer.objects.active
    if active in sel:
        sel.remove(active)
        sel.append(active)
    return tuple(o.name for o in sel)


def set_picked_nodes(names, first=False, context=None, shapes=(), order=None):
    """Make ``names`` the nodes picked beside the object selection (``first``: before the objects, like Maya's
    select -addFirst and a click on a deformer node's name in the Channel Box INPUTS). ``shapes``: the selected
    objects whose shape is among ``names`` without the transform (select cameraShape1). ``order``: the whole
    selection list (objects and nodes) in Maya's order when the nodes sit between the objects (select "p*" =
    pCube1, pCubeShape1, pSphere1, pSphereShape1)."""
    _picked_nodes["items"] = list(names)
    _picked_nodes["first"] = bool(first) and bool(names)
    _picked_nodes["sig"] = _object_signature(context) if names else None
    _picked_nodes["shapes"] = tuple(shapes) if names else ()
    _picked_nodes["order"] = tuple(order) if names and order is not None and set(names) <= set(order) else None


def picked_nodes(context=None):
    """The nodes picked beside the object selection, in pick order ([] once the object selection changed)."""
    if not _picked_nodes["items"]:
        return []
    if _picked_nodes["sig"] != _object_signature(context):
        set_picked_nodes([])
        return []
    return list(_picked_nodes["items"])


def picked_order(context=None):
    """The whole selection list in the order ``set_picked_nodes`` was given it, None when it gave none or the
    selection changed since."""
    if not picked_nodes(context):
        return None
    order = _picked_nodes["order"]
    return None if order is None else list(order)


def picked_first(context=None):
    """True when the picked nodes come before the selected objects in the selection list."""
    return bool(picked_nodes(context)) and _picked_nodes["first"]


def shape_of(ob):
    """The Maya shape name under ``ob`` (``cmds_shim.shape_of``), None for a plain transform."""
    from ..command_line.cmds_shim import shape_of as name_of
    return name_of(ob)


def shape_only(context=None):
    """Names of the selected objects that stand for their shape alone: the shape picked by name, the transform not
    in the selection list (select cameraShape1 selects cameraShape1 only, like Maya)."""
    if not _picked_nodes["shapes"] or not picked_nodes(context):
        return ()
    return _picked_nodes["shapes"]


def lead_shape(context=None):
    """(object, shape name) when the lead is a shape picked by name without its transform (select cameraShape1):
    Maya's Channel Box then shows that shape where the object's name goes, its attribute rows, then INPUTS; the
    Attribute Editor has no transform tab; S keys nothing. None otherwise."""
    if not _picked_nodes["shapes"]:
        return None
    context = context or bpy.context
    ob = active_object(context)
    if ob is None or ob.mode != 'OBJECT' or ob.name not in shape_only(context):
        return None
    return ob, shape_of(ob)


def shape_picked(context, ob):
    """True when the shape of ``ob`` is in the selection list (select cameraShape1, an Outliner click on its row): the
    Outliner draws that shape row selected; a selected transform alone leaves its shape row unselected, like Maya."""
    if not _picked_nodes["items"]:
        return False
    name = shape_of(ob)
    return name is not None and name in picked_nodes(context)


_keeping = []


def in_kept_click():
    """True while ``keep_through_click`` runs its click."""
    return bool(_keeping)


def keep_through_click(context, pick):
    """A Shift, Ctrl or Ctrl+Shift click on an object (``pick`` changes Blender's object selection: the view's click,
    an Outliner row's Ctrl+click) keeps the nodes picked by name, like Maya: after select cameraShape1 a Shift+click
    on pCube1 gives cameraShape1, pCube1; after select ffd1 a Shift+click on pCube2 gives ffd1, pCube2; a Ctrl+click
    on an object not selected changes nothing. An object selected for its shape alone is out of Blender's selection
    while ``pick`` runs: when the click selects it, its transform joins the list after the shape (cameraShape1,
    camera1), else it stays its shape's. Returns what ``pick`` returned."""
    items = picked_nodes(context)
    if not items or _keeping:
        return pick()
    from ..operators import dag
    alone = [o for o in (bpy.data.objects.get(n) for n in shape_only(context)) if o is not None]
    before = [o for o in dag.picked(context) if o not in alone]
    first = _picked_nodes["first"]
    for o in alone:
        o.select_set(False)
    _keeping.append(True)
    try:
        return pick()
    finally:
        _keeping.pop()
        shapes = []
        for o in alone:
            if not o.select_get():
                try:
                    o.select_set(True)
                except RuntimeError:        # gone from the view layer
                    continue
                shapes.append(o.name)
        after = [o for o in dag.picked(context) if o.name not in shapes]
        # the nodes come first when the click added the first transforms after them ([ffd1, pCube2])
        set_picked_nodes(items, first if (before or not after) else True, context, shapes)


_node_found = {}     # node name -> (_generation, object): lead() asks on every call


def deformer_node(name):
    """``cb_inputs.input_node(name)``: its object kept until the scene changes (``_generation``), the modifier looked
    up on it again on use (a kept modifier could be gone)."""
    got = _node_found.get(name)
    if got is not None and got[0] == _generation[0]:
        try:
            md = got[1].modifiers.get(name)
        except ReferenceError:
            md = None
        if md is not None:
            return got[1], md
    from .cb_inputs import input_node
    hit = input_node(name)
    if hit is not None:
        if len(_node_found) > 16:
            _node_found.clear()
        _node_found[name] = (_generation[0], hit[0])
    return hit


def nodes_alone(context=None):
    """The nodes picked by name when they are the whole selection, no object selected (select ffd1, select
    polyCube1), in pick order; [] otherwise (and in edit / pose mode)."""
    if not _picked_nodes["items"] or _picked_nodes["first"]:
        return []
    context = context or bpy.context
    ob = active_object(context)
    if ob is not None and ob.mode != 'OBJECT':
        return []
    items = picked_nodes(context)
    if not items or _picked_nodes["sig"]:
        return []
    return items


def lead_deformer(context=None):
    """(object, modifier, node name) of the deformer node that is the whole selection's lead: a deformer picked by
    name with no object selected (select ffd1 with pCube1 selected selects ffd1 only, like Maya). The object is the
    active one when the node deforms it, else the first object the node deforms; it stands for the node in the
    Channel Box. None otherwise."""
    items = nodes_alone(context)
    if not items:
        return None
    context = context or bpy.context
    ob = active_object(context)
    name = items[-1]
    hit = deformer_node(name)
    if hit is None:
        return None
    from ..operators import deformers
    for md in deformers.node_modifiers(hit[1]):
        if md.id_data == ob:
            return ob, md, name
    return hit[0], hit[1], name


def lead(context=None):
    """The Maya lead: the active object, or in pose mode the active (selected) pose bone; with a deformer node picked
    by name and no object selected, the object standing for that node (``lead_deformer``)."""
    if context is None and _drawing_lead:
        return _drawing_lead[0]
    context = context or bpy.context
    if _picked_nodes["items"]:
        hit = lead_deformer(context)
        if hit is not None:
            return hit[0]
    arm = pose_armature(context)
    if arm is None:
        return active_object(context)
    act = arm.data.bones.active
    at = arm.pose.bones.find(act.name) if act is not None else -1
    if at >= 0 and at in picked_indices(arm):      # the active joint when it is picked (a hidden one too)
        return arm.pose.bones[at]
    # = selected_bones(context)[0], without a Python object for every picked bone
    for bones, idx in _picked(context):
        if len(idx):
            return bones[int(idx[0])]
    return None


def _hidden_picks(context):
    """The hidden objects that stay picked (``dag.hidden_picks``) beside ``context.selected_objects``."""
    from ..operators import dag
    view_layer = getattr(context, "view_layer", None)
    return dag.hidden_picks(context) if view_layer is not None else []


def targets(context=None):
    """Lead + selected objects / pose bones (lead first), like Maya's selection list: a hidden joint or object that
    is picked too (``picked_indices``, ``dag.hidden_picks``)."""
    context = context or bpy.context
    if pose_armature(context):
        nodes = selected_bones(context)
    else:
        nodes = list(context.selected_objects)
        nodes += [o for o in _hidden_picks(context) if o not in nodes]
    ld = lead(context)
    if ld is not None:
        nodes = [ld] + [n for n in nodes if n != ld]
    return nodes


def edit_joints(context=None, make=False):
    """The joints picked in skeleton Edit mode (``joint_selection.edit_picks``) as the nodes their channels live on
    (pose bones), the lead first; [] outside that mode. A joint placed in this Edit-mode session has no channels
    yet and is left out; ``make`` gives it them first (rotate order xyz, like every new joint)."""
    context = context or bpy.context
    active = active_object(context)
    if active is None or active.type != 'ARMATURE' or active.mode != 'EDIT':
        return []
    from ..operators import joint_selection
    arms = [active] + [ob for ob in getattr(context, "objects_in_mode_unique_data", None) or ()
                       if ob != active and ob.type == 'ARMATURE' and ob.mode == 'EDIT']
    out = []
    for arm in arms:
        names = joint_selection.edit_picks(arm)
        names = names[-1:] + names[:-1]                     # edit_picks has the lead last
        new = [n for n in names if n not in arm.pose.bones] if make else ()
        if new:
            arm.update_from_editmode()                      # the new joints get their pose bones, the mode stays
            for n in new:
                pb = arm.pose.bones.get(n)
                if pb is not None:
                    pb.rotation_mode = euler_mode(pb, 'XYZ')
        out += [arm.pose.bones[n] for n in names if n in arm.pose.bones]
    return out


def key_targets(context=None, make=False):
    """The nodes a key command keys, shows and edits, the lead first: ``targets`` and, in skeleton Edit mode, the
    joints picked there (``edit_joints``; none picked: no node), like Maya, where a key goes on the picked joints.
    The one rule every key entry asks (the S key and the Key menu through ``key_nodes.nodes``, the Channel Box's key
    commands, the script commands). ``make``: for a command that sets keys (``edit_joints``)."""
    context = context or bpy.context
    if placing_joints(context):
        return edit_joints(context, make)
    return targets(context)


def target_count(context=None):
    """``len(targets(context))`` without building the list (the Channel Box's "+N" on every redraw). In Pose Mode
    the lead is one of the picked bones; an active object that isn't selected is a target too."""
    context = context or bpy.context
    if pose_armature(context):
        return sum(len(idx) for _bones, idx in _picked(context))
    obs = context.selected_objects
    obs += [o for o in _hidden_picks(context) if o not in obs]
    ld = lead(context)
    return len(obs) + int(ld is not None and ld not in obs)


VISIBILITY_PATH = "hide_viewport"        # the Visibility channel's data path on an object (cb_keys.MAIN)


def channel_prop(node, path):
    """The property of ``node`` behind a channel's data path ``path``: a joint's Visibility is its pose bone's hide
    (``compat.BONE_HIDE``, the flag ``compat.bone_hidden`` reads), keyable like an object's ``hide_viewport``; both
    store hidden = 1, so a key value of 1 on the Visibility channel (Maya: shown) is 0 on the curve. Every other
    path is the property itself. The one rule for which property every Visibility entry keys, reads and writes."""
    return compat.BONE_HIDE if path == VISIBILITY_PATH and is_bone(node) else path


_SHOWN_KINDS = {"location": "LENGTH", "delta_location": "LENGTH",
                "rotation_euler": "ROTATION", "delta_rotation_euler": "ROTATION"}


def shown_turn(path, curve=None):
    """(factor, offset) that turns the values the F-curve of a channel holds into the numbers the Channel Box shows for
    that channel: Visibility is kept hidden = 1 (``channel_prop``) and shown on = 1, a length is shown in the scene's
    length unit, an angle in degrees, whatever else (an on / off attribute, a choice's number) as it is kept. ``path``:
    the channel's data path; ``curve``: its F-curve, which says the unit of an attribute that is not a transform's."""
    from . import cb_entry, graph_units
    leaf = path.rsplit(".", 1)[-1]
    if leaf in (VISIBILITY_PATH, compat.BONE_HIDE):
        return -1.0, 1.0
    kind = _SHOWN_KINDS.get(leaf)
    if kind is None:
        plain = curve is None or leaf in ("scale", "delta_scale") or leaf.endswith("]")
        kind = "NONE" if plain else graph_units.curve_unit(curve)
    return cb_entry.to_display(1.0, kind, bpy.context.scene), 0.0


def same_number(source, target):
    """The turn that makes the values of a channel with ``shown_turn`` ``source`` those of one with ``target`` that
    shows the same numbers."""
    return source[0] / target[0], (source[1] - target[1]) / target[0]


def on_off(path, curve=None):
    """True for a channel that is on or off: Visibility, a checkbox of the object or its data. ``path``, ``curve``: see
    ``shown_turn``."""
    leaf = path.rsplit(".", 1)[-1]
    if leaf in (VISIBILITY_PATH, compat.BONE_HIDE):
        return True
    if curve is None or leaf in _SHOWN_KINDS or leaf in ("scale", "delta_scale"):
        return False
    from . import graph_units
    return isinstance(graph_units.curve_value(curve), bool)


def on_off_value(path, number):
    """What the F-curve of the ``on_off`` channel ``path`` holds to show ``number`` the way Maya does: on from 0.5 up
    and from -0.5 down, off in between."""
    factor, offset = shown_turn(path)
    return (float(abs(number) >= 0.5 - 1e-5) - offset) / factor


def full_path(node, path):
    """Animation data path of ``path`` on the node's ID (the armature object for a bone; a joint's Visibility is its
    pose bone's hide flag, ``channel_prop``)."""
    if not is_bone(node):
        return path
    return node.path_from_id(channel_prop(node, path))


COMPONENT_TYPES = {'MESH', 'CURVE', 'SURFACE', 'LATTICE'}


def component_mode(ob):
    """Maya component mode on the lead: a mesh / curve / surface / lattice object in edit mode (armature edit mode is
    joint placement, PLACING_TEXT)."""
    return ob is not None and not is_bone(ob) and ob.type in COMPONENT_TYPES and ob.mode == 'EDIT'
