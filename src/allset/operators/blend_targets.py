# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya blendShape node and targets, one rule for every entry (Deform > Blend Shape, the Shape Editor's Create Blend
Shape and Add Selection as Target, the script command blendShape): the node (``node``: the base's shape keys,
named blendShapeN), Check topology (``matches``: the point count only, like Maya) and adding a target
(``add_target``: the target's points in the base's space, a free name, weight 0).
"""

import bpy

from .. import i18n

NO_DEFORMABLE = i18n.mark("No deformable objects selected.")


class TopologyMismatch(ValueError):
    """A target whose point count differs from the base's while Check topology is on."""

    def __init__(self, target, base):
        super().__init__(f"Target {target} does not match with base {base}.")
        self.target, self.base = target, base

    def shown(self):
        """The message in the interface language."""
        return i18n.compose("Target {target} does not match with base {base}.", target=self.target, base=self.base)


def shape_name(ob):
    """The Maya shape name of a mesh (pCubeShape1)."""
    from .deformer_weights import maya_shape_name
    return maya_shape_name(ob)


def matches(base, target):
    """Maya Check topology: the same number of points (faces and their order are not compared)."""
    return len(base.data.vertices) == len(target.data.vertices)


def check(base, targets, topology=True):
    """Raises ``TopologyMismatch`` for the first target that fails Check topology (when on)."""
    if not topology:
        return
    for t in targets:
        if not matches(base, t):
            raise TopologyMismatch(shape_name(t), shape_name(base))


def node(base, name=""):
    """The base's blendShape node (its shape keys): made when missing (a Basis, named ``name`` or blendShapeN, one
    past the highest), like Maya's empty blendShape1. Returns the Key."""
    from . import naming
    from ..ui import shape_editor
    key = base.data.shape_keys
    if key is None:
        with shape_editor._object_mode(base):
            base.shape_key_add(name="Basis", from_mix=False)
        key = base.data.shape_keys
        taken = {k.name for k in bpy.data.shape_keys if k != key}
        key.name = name or f"blendShape{naming.next_number('blendShape', taken)}"
    elif name:
        key.name = name
    return key


def target_points(base, target, world=False):
    """``target``'s points in ``base``'s object space (Origin World: with both placements); a target with another
    point count gives the base's own point past its last one."""
    m = (base.matrix_world.inverted() @ target.matrix_world) if world else None
    out = [v.co.copy() for v in base.data.vertices]
    for i, v in enumerate(target.data.vertices[:len(out)]):
        out[i] = m @ v.co if m is not None else v.co.copy()
    return out


def target_name(key, name):
    """``name``, else its base with one more than the highest number among the node's targets (pCubeShape2 taken ->
    pCubeShape3)."""
    from . import naming
    return naming.free_name(name, {kb.name for kb in key.key_blocks})


def add_target(base, target, name, topology=True, world=False, weight=0.0):
    """A new target of ``base``'s blendShape node from the mesh ``target`` named ``name`` (made free on the node);
    the same mesh may be added again. Check topology on: ``TopologyMismatch`` when the point counts differ, nothing
    added. Returns the new shape key."""
    from ..ui import shape_editor
    check(base, [target], topology)
    key = node(base)
    pts = target_points(base, target, world)
    with shape_editor._object_mode(base):
        kb = base.shape_key_add(name=target_name(key, name), from_mix=False)
        kb.data.foreach_set("co", [c for p in pts for c in p])
        kb.value = weight
    return kb
