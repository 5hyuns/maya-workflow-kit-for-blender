# SPDX-License-Identifier: GPL-3.0-or-later
"""The picked nodes, joints and objects alike, like Maya's selection list. Every command that works on "the selected
joints" asks here, so it does the same whichever tool or mode the joints were picked in.

A Maya joint is a bone, and Blender keeps the picked bones in three places:

- Pose Mode: the selected pose bones.
- Edit Mode (the Move tool on an unskinned skeleton, Move Skinned Joints): a picked joint's whole subtree is selected so
  that it moves along; the picked joints are the tops of those (``joint_selection.edit_picks``).
- Object Mode, after an object was picked on top of the joints: the skeleton stays selected and its bones keep their
  selection. The skeleton then stands for those joints (``snap_align.picked_bones``). A pick that replaces the
  selection clears them (``joint_selection.leave``), and a skeleton that is itself the last pick in Object Mode is the
  skeleton object, whatever its bones hold.

A node is (object, joint name), with "" for the object itself: names stay valid through a mode switch. Nodes come in
pick order, the lead last (``pick_order``); Blender keeps no pick order among the joints of one skeleton, so those
come in the skeleton's order, its lead joint last.

Entry points: ``nodes``, ``joints``, ``lead``, ``lead_and_others``, ``skeleton``, ``joint_names``, ``resolve``,
``to_pose``."""



def skeleton(context):
    """The active skeleton while its joints are being picked (Pose Mode or Edit Mode), else None."""
    from ..ui.cb_nodes import active_object
    ob = active_object(context)
    return ob if ob is not None and ob.type == 'ARMATURE' and ob.mode in {'POSE', 'EDIT'} else None


def joint_names(ob):
    """The picked joints of skeleton ``ob`` (in Pose / Object Mode ``cb_nodes.picked_names``: a joint hidden by its
    Visibility too, like Maya): its lead joint last, the others in the skeleton's order."""
    from . import joint_selection
    if ob.mode == 'EDIT':
        ebs = ob.data.edit_bones
        return [n for n in joint_selection.edit_picks(ob)
                if not ebs[n].hide and not joint_selection._collection_hidden(ebs[n])]
    if ob.pose is None:
        return []
    from ..ui.cb_nodes import picked_names
    bones = ob.data.bones
    names = [n for n in picked_names(ob) if not joint_selection._collection_hidden(bones[n])]
    active = ob.data.bones.active
    if active is not None and active.name in names:
        names.remove(active.name)
        names.append(active.name)
    return names


def nodes(context):
    """[(object, joint name or "")] of everything picked, in pick order, the lead last."""
    from . import pick_order
    from ..ui.cb_nodes import active_object, pose_objects
    active = active_object(context)
    obs = pick_order.ordered(context)
    obs += [ob for ob in pose_objects(context) if ob not in obs]
    posing = skeleton(context)
    if posing is not None and posing not in obs:
        obs.append(posing)
    if active in obs:
        obs.remove(active)
        obs.append(active)
    out = []
    for ob in obs:
        if ob.type == 'ARMATURE' and (ob.mode in {'POSE', 'EDIT'} or ob != active):
            names = joint_names(ob)
            out += [(ob, n) for n in names]
            if names or (posing is not None and ob.mode in {'POSE', 'EDIT'}):
                continue                    # joints are being picked and none is: the skeleton is no node by itself
        out.append((ob, ""))
    return out


def joints(context):
    """[(skeleton, joint name)] of the picked joints, the lead last."""
    return [(ob, name) for ob, name in nodes(context) if name]


def lead(context):
    """The node picked last (Maya's lead): the active skeleton's lead joint while joints are being picked, else the
    active object. None when there is none."""
    from ..ui.cb_nodes import active_object
    ob = skeleton(context)
    if ob is None:
        ob = active_object(context)
        return (ob, "") if ob is not None else None
    if ob.mode == 'POSE':
        active = ob.data.bones.active
        return (ob, active.name) if active is not None else None
    names = joint_names(ob)
    return (ob, names[-1]) if names else None


def lead_and_others(context):
    """(lead, [the nodes picked before it]): Maya's order for commands that take targets, then the driven node."""
    last = lead(context)
    return last, [n for n in nodes(context) if n != last]


def resolve(node):
    """The Object or PoseBone of a node."""
    ob, name = node
    return ob.pose.bones[name] if name else ob


def to_pose(context, stay=True):
    """Joints picked in Edit Mode: the same joints picked in Pose Mode, where constraints and IK live. ``stay``: the
    skeleton stays in Pose Mode with the Move tool on until another tool is picked, so it shows what they do."""
    from . import joint_selection
    ob = skeleton(context)
    if ob is None or ob.mode != 'EDIT':
        return False
    joint_selection.leave_edit(context, 'POSE')
    if ob.pop(joint_selection.AUTO_EDIT, None) and stay:
        ob[joint_selection.POSE_PIN] = True
    return True
