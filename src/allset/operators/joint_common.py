# SPDX-License-Identifier: GPL-3.0-or-later
"""Helpers every joint command shares: joint and skeleton names (the lowest free ``jointN`` over the scene,
``next_joint_name``, ``taken_joint_names``), Maya child order (``CHILD_ORDER`` stamps, ``child_order_key``,
``stamp_last``), an armature edit-mode block (``_InEditMode``) and the Channel Box accessor ``_cb``.
Used by joint_frames, joint_tool, joint_pick_walk and joints (which re-exports these names).
"""

import bpy

from . import naming


JOINT_BASE = "joint"
SKELETON_BASE = "skeleton"


def _cb():
    from ..ui import channel_box
    return channel_box


def taken_joint_names():
    """Joint names of the skeletons that still exist. Maya names are unique among existing nodes: a deleted
    skeleton frees ``joint1`` again (#73) — its armature data stays in ``bpy.data`` with no users until a purge,
    so only armatures an object still uses count."""
    names = set()
    for ob in bpy.data.objects:
        if ob.type != 'ARMATURE' or ob.users == 0:
            continue
        names.update(b.name for b in ob.data.bones)
        if ob.mode == 'EDIT':
            names.update(eb.name for eb in ob.data.edit_bones)
    return names


def taken_node_names():
    """Every name a new joint must not take: the joints, every object and every constraint node (Maya node names are
    unique over the whole scene, so an object called ``joint1`` makes the next new joint ``joint2``)."""
    from . import constraint_nodes
    names = taken_joint_names() | {o.name for o in bpy.data.objects}
    return names | {n.name for n in constraint_nodes.all_nodes()}


def next_joint_name(base=JOINT_BASE, extra=()):
    """Lowest free ``jointN`` among every node name of the scene (``taken_node_names``): the one rule every way of
    making a joint (Joint Tool, the script command joint, Duplicate, Insert Joint) names it by."""
    return f"{base}{naming.next_number(base, taken_node_names() | set(extra))}"


# --- a joint's Rotate Order across a rest edit: one owner for every edit of a joint's rest axes ----------------------
# Maya keeps a joint's rotateOrder (and its Rotate values) when an edit changes its axes: Orient Joint, a move in Edit
# mode that keeps its jointOrient, Insert / Remove / Connect / Disconnect Joint, Reroot, the script joint command, the
# Joint Tool. The kit keeps the order as the bone's Euler mode through the joint's axes (ui/cb_nodes.euler_mode), so
# when an edit moves the joint's axes onto other bone axes the same bone mode would read (and turn) another order.
# ``begin_rest_edit`` remembers each joint's Maya order and Rotate before the bones change; ``end_rest_edit``, once
# Edit mode is left, gives every joint whose axes now lie on other bone axes its order and Rotate values back, and
# moves its keys so each Maya channel keeps its curves (joint_rest_curves.keep_curves).
# ``_InEditMode`` does both; entries that switch modes themselves call them, and joint_edit's Edit-mode watch catches
# an Edit-mode session of the user's own (Tab, the Move tool on joints). ``after_rest_edit`` runs a step that needs the
# new joints' pose (Mirror Joints giving its copies the source Rotate) at the same moment: now out of Edit mode, or when
# the session ends in it.

_rest_edits = {}        # armature session_uid -> (name, {joint: (Maya order, Maya Rotate, axis map, channel maps)},
                        # [after steps])


def _rest_key(ob):
    return getattr(ob, "session_uid", None) or ob.as_pointer()


def _rotate_orders(ob):
    from ..ui import cb_nodes
    from . import joint_rest_curves
    out = {}
    for pb in (ob.pose.bones if ob.pose is not None else ()):
        order = cb_nodes.rotate_order(pb)
        r = cb_nodes.joint_rotate(pb).copy() if order is not None else None
        out[pb.name] = (order, r, cb_nodes.joint_axis_map(pb)[0], joint_rest_curves.channel_maps(pb))
    return out


def begin_rest_edit(ob):
    """Remember the Maya rotate order and Rotate values of skeleton ``ob``'s joints before an edit of their rest. In
    Edit mode the bones keep their old rest until the mode ends, so a session already running keeps its first record;
    out of Edit mode a record left over is settled first."""
    if ob is None or ob.type != 'ARMATURE':
        return
    key = _rest_key(ob)
    if ob.mode == 'EDIT':
        if key not in _rest_edits:
            _rest_edits[key] = (ob.name, _rotate_orders(ob), [])
        return
    end_rest_edit(ob)
    _rest_edits[key] = (ob.name, _rotate_orders(ob), [])


def after_rest_edit(ob, step):
    """Run ``step()`` once skeleton ``ob``'s joints have their pose bones: now out of Edit mode, else when the Edit-mode
    session ends (``end_rest_edit``, after the joints there before got their order back)."""
    if ob.mode != 'EDIT':
        step()
        return
    begin_rest_edit(ob)
    _rest_edits[_rest_key(ob)][2].append(step)


def end_rest_edit(ob):
    """After the edit (out of Edit mode): each joint whose axes now lie on other bone axes gets its Maya rotate order
    and Rotate values back. Returns the joints given back."""
    if ob is None or ob.type != 'ARMATURE' or ob.mode == 'EDIT':
        return []
    entry = _rest_edits.pop(_rest_key(ob), None)
    if entry is None:
        return []
    from ..ui import cb_nodes
    from . import joint_rest_curves
    out = []
    for name, (order, r, pairs, maps) in entry[1].items():
        pb = ob.pose.bones.get(name)
        if pb is None:
            continue
        if order is None or cb_nodes.rotate_order(pb) is None:
            joint_rest_curves.keep_curves(pb, maps)     # each Maya channel keeps its keys and driven keys
            continue
        same = cb_nodes.rotate_order(pb) == order and cb_nodes.joint_axis_map(pb)[0] == pairs
        if not same:
            pb.rotation_mode = cb_nodes.euler_mode(pb, order)
        joint_rest_curves.keep_curves(pb, maps)         # in the joint's Euler mode for its order
        if same:
            continue
        pb.rotation_euler = cb_nodes.joint_rotation(pb, r)
        out.append(name)
    for step in entry[2]:
        step()
    return out


def end_rest_edits():
    """``end_rest_edit`` for every skeleton that has left Edit mode (joint_edit's watch, after the user's session)."""
    out = []
    for key, (name, *_kept) in list(_rest_edits.items()):
        ob = bpy.data.objects.get(name)
        if ob is None or ob.type != 'ARMATURE' or _rest_key(ob) != key:
            _rest_edits.pop(key, None)
        elif ob.mode != 'EDIT':
            out += end_rest_edit(ob)
    return out


class _InEditMode:
    """Run a block in armature edit mode and come back to the mode it started in (the joints keep their Maya rotate
    order, ``begin_rest_edit``)."""

    def __init__(self, ob):
        self.ob, self.mode = ob, ob.mode

    def __enter__(self):
        if self.mode != 'EDIT':
            begin_rest_edit(self.ob)
            bpy.ops.object.mode_set(mode='EDIT')
        return self.ob.data.edit_bones

    def __exit__(self, *exc):
        if self.mode != 'EDIT':
            bpy.ops.object.mode_set(mode=self.mode)
            end_rest_edit(self.ob)


# Issue #165: Maya's pickWalk goes down to the first child and sideways through the siblings in the
# parent's child order, wrapping at the ends (SELECT_PICK: spine's children L_arm, R_arm,
# neck — L_arm left -> neck, neck right -> L_arm). Maya's child order = creation order, a re-parented node goes last.
# Blender keeps bones in creation order (``arm.bones``, the edit-bone list); the kit stamps ``CHILD_ORDER`` on a bone
# it re-parents (P, Connect / Remove / Disconnect / Insert Joint) with the armature's next number, so it sorts last.
CHILD_ORDER = "allset_child_order"


def child_order_key(bone):
    """Sort key of a bone (Bone or EditBone) among its siblings: Maya child order."""
    stamp = bone.get(CHILD_ORDER)
    if stamp is not None:
        return float(stamp)
    bones = bone.id_data.edit_bones if isinstance(bone, bpy.types.EditBone) else bone.id_data.bones
    try:
        return float(bones.find(bone.name))
    except (AttributeError, ReferenceError):
        return 0.0


def stamp_last(eb):
    """Mark edit bone / bone ``eb`` as its parent's newest child (Maya parent puts a re-parented node last)."""
    arm = eb.id_data
    bones = arm.edit_bones if arm.is_editmode else arm.bones
    used = [float(b.get(CHILD_ORDER)) for b in bones if b.get(CHILD_ORDER) is not None]
    eb[CHILD_ORDER] = max([len(bones)] + used) + 1.0
