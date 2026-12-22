# SPDX-License-Identifier: GPL-3.0-or-later
"""maya.cmds look-alike: blendShape, through the owner the menus use (``operators/blend_targets.py``).

- ``blendShape [targets...] base`` (or the selection, base last): a blendShape node on the base with the targets
  (named after their transforms); the base alone gets an empty node. ``-tc`` Check topology (on: a target with
  another point count is refused and no node is made), ``-n`` the node name, ``-o local|world``.
  ``-e -t (base, index, target, weight)`` adds a target to the base's node.
"""

import bpy

from .cmds_shim import _Flags, _flatten, _object, _selection, _view_layer


# --- blendShape -------------------------------------------------------------------------------------------------

def _meshes(names):
    obs = [_object(n) for n in names] if names else _selection()
    for ob in obs:
        if ob.type != 'MESH':
            raise RuntimeError(f"blendShape: '{ob.name}' is not a mesh")
    return obs


def blendShape(*args, **kwargs):
    """``blendShape t1 t2 base -n name -tc 1 -o local``; ``blendShape -e -t base 0 target 1.0 node``."""
    from ..operators import blend_targets
    f = _Flags("blendShape", kwargs)
    edit = f.get("edit", "e", False)
    name = f.get("name", "n", "")
    topology = bool(f.get("topologyCheck", "tc", True))
    origin = str(f.get("origin", "o", "local")).lower()
    target = f.get("target", "t")
    f.get("automatic", "automatic", False)
    f.get("frontOfChain", "foc", False)
    f.done()
    if origin not in ("local", "world"):
        raise RuntimeError(f"blendShape: Invalid origin '{origin}' (local, world)")
    _view_layer()
    if edit:
        if not target:
            raise RuntimeError("blendShape: -edit needs -target (base, index, target, weight)")
        items = [target] if not isinstance(target[0], (list, tuple)) else list(target)
        for base_name, _index, target_name, _weight in items:
            base, t = _object(base_name), _object(target_name)
            try:
                blend_targets.add_target(base, t, t.name, topology=topology, world=origin == "world")
            except blend_targets.TopologyMismatch as ex:
                raise RuntimeError(str(ex)) from None
        return None
    obs = _meshes(list(_flatten(args)))
    if not obs:
        raise RuntimeError("No deformable objects selected.")
    base, targets = obs[-1], obs[:-1]
    try:
        blend_targets.check(base, targets, topology)
    except blend_targets.TopologyMismatch as ex:
        from .runner import message
        message("ERROR", str(ex))
        raise RuntimeError("No deformable objects selected.") from None
    key = blend_targets.node(base, name)
    for t in targets:
        blend_targets.add_target(base, t, t.name, topology=False, world=origin == "world")
    return [key.name]
