# SPDX-License-Identifier: GPL-3.0-or-later
"""maya.cmds look-alike: blendShape and copySkinWeights, through the owners the menus use
(``operators/blend_targets.py``, ``operators/skin_copy_mirror.copy_weights``).

- ``blendShape [targets...] base`` (or the selection, base last): a blendShape node on the base with the targets
  (named after their transforms); the base alone gets an empty node. ``-tc`` Check topology (on: a target with
  another point count is refused and no node is made), ``-n`` the node name, ``-o local|world``.
  ``-e -t (base, index, target, weight)`` adds a target to the base's node.
- ``copySkinWeights -noMirror``: from the first selected skinned mesh (or ``-ss <skinCluster>``) onto the other
  selected meshes (or ``-ds <skinCluster>``); a destination without a skin is an error and nothing is made.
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


# --- copySkinWeights --------------------------------------------------------------------------------------------

_SURFACE = {"closestPoint": "CLOSEST_POINT", "rayCast": "RAY_CAST", "closestComponent": "CLOSEST_COMPONENT"}
_INFLUENCE = {"closestJoint": "CLOSEST_JOINT", "closestBone": "CLOSEST_BONE", "oneToOne": "ONE_TO_ONE",
              "name": "NAME", "label": "NAME"}


def _skin_mesh(skin):
    """The mesh whose skin (Armature modifier) is called ``skin``, else None."""
    from ..operators.skin_cluster import armature_modifiers
    return next((ob for ob in bpy.data.objects if ob.type == 'MESH'
                 and any(m.name == skin for m in armature_modifiers(ob))), None)


def copySkinWeights(*args, **kwargs):
    """``copySkinWeights -noMirror [-ss skinCluster1 -ds skinCluster2] [-sa closestPoint] [-ia closestJoint]``."""
    from ..operators import skin_copy_mirror
    from ..operators.skin_cluster import armature_modifier
    f = _Flags("copySkinWeights", kwargs)
    no_mirror = f.get("noMirror", "nm", False)
    src_skin = f.get("sourceSkin", "ss")
    dst_skin = f.get("destinationSkin", "ds")
    surface = f.get("surfaceAssociation", "sa", "closestPoint")
    influence = f.get("influenceAssociation", "ia", "closestJoint")
    normalize = f.get("normalize", "nr", False)
    f.done()
    if not no_mirror:
        raise RuntimeError("copySkinWeights: only -noMirror is supported (Skin > Mirror Skin Weights mirrors)")
    if surface not in _SURFACE:
        raise RuntimeError(f"copySkinWeights: Invalid surfaceAssociation '{surface}'")
    modes = [influence] if isinstance(influence, str) else list(influence)
    if any(m not in _INFLUENCE for m in modes):
        raise RuntimeError(f"copySkinWeights: Invalid influenceAssociation '{influence}'")
    modes = [_INFLUENCE[m] for m in modes]
    picked = [_object(n) for n in _flatten(args)] or _selection()
    if src_skin is not None:
        src = _skin_mesh(str(src_skin))
        if src is None:
            raise RuntimeError("No matches to source skin value.")
        rest = [o for o in picked if o is not src]
    else:
        skinned = [o for o in picked if o.type == 'MESH' and armature_modifier(o) is not None]
        if not skinned:
            raise RuntimeError("No skins selected to copy.")
        src = skinned[0]
        rest = [o for o in picked if o is not src]
    if dst_skin is not None:
        dst = _skin_mesh(str(dst_skin)) if dst_skin else None
        if dst is None:
            if dst_skin and bpy.data.objects.get(str(dst_skin).rsplit("|", 1)[-1]) is not None:
                raise RuntimeError("A skinCluster node should be specified with the -destinationSkin/-ds flag.")
            raise RuntimeError("No matches to destination skin value.")
        rest = [dst]
    dsts = [o for o in rest if o.type == 'MESH']
    if not dsts:
        raise RuntimeError("No destination selected to copy to.")
    for dst in dsts:
        try:
            skin_copy_mirror.copy_weights(bpy.context, src, dst, _SURFACE[surface], modes, bool(normalize))
        except skin_copy_mirror.NotSkinned as ex:
            raise RuntimeError(str(ex)) from None
    return None
