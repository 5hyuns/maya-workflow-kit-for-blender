# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya Delete History, Delete Non-Deformer History, Edit > Delete (All) by Type.

Maya history = upstream DG nodes; the closest
Blender equivalent is the modifier stack plus shape keys (blendShape). Delete
History (``cmds.delete(constructionHistory=True)``, Alt+Shift+D) bakes them; Non-Deformer History
(``BakeNonDefHistory``) bakes the modelling operations and keeps the deformers.
"""

import re

import bpy
from bpy.props import BoolProperty, EnumProperty

from .. import after_steps
from .. import results
from .. import undo_steps
from .display import is_preview

# Modifiers that play the part of Maya deformers (skinCluster, ffd, cluster, wrap,
# nonlinear, deltaMush, shrinkWrap, textureDeformer, wire, ...): kept by
# Delete Non-Deformer History.
DEFORMERS = {'ARMATURE', 'LATTICE', 'HOOK', 'MESH_DEFORM', 'SURFACE_DEFORM', 'CORRECTIVE_SMOOTH',
             'SIMPLE_DEFORM', 'WAVE', 'CAST', 'CURVE', 'SHRINKWRAP', 'DISPLACE', 'SMOOTH',
             'LAPLACIANSMOOTH', 'LAPLACIANDEFORM', 'WARP', 'MESH_CACHE', 'MESH_SEQUENCE_CACHE'}
CLUSTERS = {'HOOK'}
NONLINEARS = {'SIMPLE_DEFORM', 'WAVE', 'CAST'}


def is_deformer(md):
    """``md`` plays a Maya deformer: a DEFORMERS modifier, or a kit Geometry Nodes deformer — the wire
    (operators/wire_deformer.py, Maya wire) and the skin's weight sum (operators/skin_tools_199.py, part of the
    skinCluster). Non-Deformer History keeps both like Maya (#109)."""
    if md.type in DEFORMERS:
        return True
    if md.type != 'NODES':
        return False
    from . import ffd_inside, hook_envelope, skin_tools_199, wire_deformer
    if wire_deformer.is_wire(md) or skin_tools_199.is_part(md) or hook_envelope.is_part(md) or ffd_inside.is_part(md):
        return True
    from . import deformers, sweep_mesh           # every kit GN deformer of deformers.BASES (morph1, ...)
    if sweep_mesh.is_sweep(md):                   # sweepMeshCreator1 is creation history, not a deformer
        return False
    return deformers.base_of(md) is not None


# Kit deformer nodes whose handle / lattice object goes with the node (Maya deletes bend1Handle, cluster1Handle,
# softMod1Handle, ffd1Lattice + ffd1Base with their node; a wire's curves and a wrap's influence stay): node base ->
# (modifier property holding the object, object types)
_HELPERS = {"bend": ("origin", {'EMPTY'}), "twist": ("origin", {'EMPTY'}), "squash": ("origin", {'EMPTY'}),
            "flare": ("origin", {'EMPTY'}), "sine": ("start_position_object", {'EMPTY'}),
            "wave": ("start_position_object", {'EMPTY'}), "cluster": ("object", {'EMPTY'}),
            "softMod": ("object", {'EMPTY'}), "ffd": ("object", {'LATTICE'})}
_REFS = ("object", "origin", "start_position_object", "target", "texture_coords_object", "mirror_object",
         "offset_object", "auxiliary_target")


def _helper(md):
    """The handle / lattice object Maya deletes with kit deformer ``md``, or None."""
    from . import deformers
    rule = _HELPERS.get(deformers.base_of(md))
    if rule is None:
        return None
    ob = deformers.handle_of(md) if md.type == 'NODES' else getattr(md, rule[0], None)      # a mesh's bend: nodes
    return ob if ob is not None and ob.type in rule[1] else None


def _used(ob, scene):
    """Something still points at ``ob``: a modifier or a constraint, or it has children."""
    from . import deformers
    if ob.children:
        return True
    for o in scene.objects:
        if o == ob:
            continue
        for md in getattr(o, "modifiers", ()):
            if any(getattr(md, p, None) == ob for p in _REFS) or (md.type == 'NODES' and deformers.drives(md, ob)):
                return True
        cons = list(getattr(o, "constraints", ()))
        if o.type == 'ARMATURE' and o.pose is not None:
            cons += [c for pb in o.pose.bones for c in pb.constraints]
        if any(getattr(c, "target", None) == ob for c in cons):
            return True
    return False


def drop_modifier_curves(ob, names):
    """Delete ``ob``'s F-curves and drivers of the modifiers ``names`` (removed modifiers: Maya deletes the
    animation curves of the history nodes it deletes), then the channel groups left empty, and the object's action
    when nothing is left in it. Returns the number of curves deleted."""
    ad = ob.animation_data
    if ad is None or not names:
        return 0
    heads = tuple(f'modifiers["{bpy.utils.escape_identifier(n)}"]' for n in names)
    from .. import compat
    n = 0
    bags = []
    if ad.action is not None and ad.action_slot is not None:
        bags.append((ad.action, compat.channelbag(ad.action, ad.action_slot)))
    for track in ad.nla_tracks:          # animation layers keep their keys in strips
        for strip in track.strips:
            if strip.action is not None and strip.action_slot is not None:
                bags.append((strip.action, compat.channelbag(strip.action, strip.action_slot)))
    for _action, bag in bags:
        if bag is None:
            continue
        for fc in [f for f in bag.fcurves if f.data_path.startswith(heads)]:
            bag.fcurves.remove(fc)
            n += 1
        for group in [g for g in bag.groups if not g.channels]:
            bag.groups.remove(group)
    for fc in [d for d in ad.drivers if d.data_path.startswith(heads)]:
        ad.drivers.remove(fc)
    action = ad.action
    if n and action is not None and action.users == 1 and not action.use_fake_user \
            and not compat.action_fcurves(action):
        ad.action = None
        bpy.data.actions.remove(action)
        if not ad.drivers and not ad.nla_tracks:
            ob.animation_data_clear()
    return n


def _own_weights(ob, mds):
    """The vertex groups that hold the weights of kit deformers ``mds`` (named like the node)."""
    from . import deformers
    return [md.name for md in mds if (deformers.base_of(md) is not None or deformers.is_base(md))
            and md.name in getattr(ob, "vertex_groups", ())]        # a curve has none


def _drop_traces(ob, names, weights):
    """Delete what the removed modifiers ``names`` leave on ``ob``: their animation curves and the vertex groups
    ``weights`` no other modifier uses."""
    drop_modifier_curves(ob, names)
    for group in weights:
        if group in ob.vertex_groups and not any(getattr(md, "vertex_group", "") == group for md in ob.modifiers):
            ob.vertex_groups.remove(ob.vertex_groups[group])


def _drop_helpers(helpers, scene, keep=()):
    """Delete the handles / lattices ``helpers`` that nothing uses any more, not those in ``keep``."""
    for helper in dict.fromkeys(h for h in helpers if h not in keep):
        if helper.name in bpy.data.objects and not _used(helper, scene):
            bpy.data.objects.remove(helper)


def _node_parts(ob, md):
    """``md`` and the modifiers that belong to its node: a lattice's / wrap's Base, a lattice's Inside, a wrap's
    further influences, a cluster's / softMod's Envelope modifiers."""
    from . import deformers
    part = re.compile(re.escape(md.name) + r"((Influence\d+)?(Base)?|Rest|Envelope|Inside)")
    return [md] + [m for m in ob.modifiers if m != md and deformers.is_base(m) and part.fullmatch(m.name)]


def remove_nodes(scene, pairs, handles=(), keep=()):
    """Delete the nodes of ``pairs`` = [(object, modifier)] without baking them: every command that deletes a deformer
    node goes through here. Like Delete History it takes the modifier, its weights, its animation curves and the
    handle / lattice nothing else uses; a wire takes its base wire, the wire curve stays. ``handles``: further handle
    objects to delete once unused; ``keep``: handles the caller deletes itself."""
    from . import nonlinear_math, wire_deformer
    helpers, removed = list(handles), {}
    for ob, md in pairs:
        if wire_deformer.is_wire(md):
            wire_deformer.remove(md)
            continue
        helper = _helper(md)
        if helper is not None:
            helpers.append(helper)
        removed.setdefault(ob, []).extend(_node_parts(ob, md))
    for ob, mds in removed.items():
        names, weights = [md.name for md in mds], _own_weights(ob, mds)
        for md in mds:
            ob.modifiers.remove(md)
        _drop_traces(ob, names, weights)
        if ob.type in ('LATTICE', 'SURFACE', 'CURVE'):
            nonlinear_math.sync(ob)            # the shape key of a nonlinear node goes with it
    _drop_helpers(helpers, scene, set(keep))


def apply_node(context, ob, md):
    """Delete History of one node (the Attribute Editor): its effect stays in the shape and the node goes with what
    every node delete takes (``remove_nodes``): its parts, weights, animation curves and unused handle / lattice.
    Returns the result of Blender's apply."""
    parts = sorted(_node_parts(ob, md), key=lambda m: ob.modifiers.find(m.name))
    names = [m.name for m in parts]
    helpers = [h for h in (_helper(m) for m in parts) if h is not None]
    weights = _own_weights(ob, parts)
    done = {'CANCELLED'}
    for name in names:                     # in stack order: each part adds its share of the deformation
        with context.temp_override(object=ob, active_object=ob):
            done = bpy.ops.object.modifier_apply(modifier=name)
        if 'FINISHED' not in done:
            return done
    _drop_traces(ob, names, weights)
    _drop_helpers(helpers, context.scene)
    return done


def nodes_of_handles(objects):
    """[(object, modifier)] of the deformer nodes driven by one of ``objects`` as their handle / lattice, on the objects
    that are not in ``objects`` themselves."""
    from . import by_type
    gone = set(objects)
    out = []
    for ob in bpy.data.objects:
        if ob in gone:
            continue
        for md in getattr(ob, "modifiers", ()):
            helper = _helper(md)
            if helper is None and by_type.is_cluster(md) and md.object is not None and md.object.type == 'EMPTY':
                helper = md.object             # a Hook made in Blender is a cluster too
            if helper in gone:
                out.append((ob, md))
    return out


def release_handles(scene, objects):
    """``objects`` are about to be deleted: the deformer nodes they are the handle / lattice of go first, with their
    weights and keys, and the deformed objects take their undeformed shape back, like Maya. Every way to delete an
    object calls this before it removes ``objects`` (it leaves them alone itself). Returns the number of nodes."""
    objects = list(objects)
    pairs = nodes_of_handles(objects)
    remove_nodes(scene, pairs, keep=objects)
    return len(pairs)


_POINT_TYPES = {'CURVE', 'SURFACE', 'LATTICE'}


def move_control_points(ob, md):
    """Write what kit nonlinear node ``md`` makes of curve ``ob``'s control points into them (a Bezier point takes its
    handles along). False when ``md`` is no such node."""
    from . import bend_deformer, nonlinear_math, nonlinear_nodes
    if ob.type != 'CURVE' or not (bend_deformer.is_bend(md) or nonlinear_nodes.is_nonlinear(md)):
        return False
    for sp in ob.data.splines:
        bezier = sp.type == 'BEZIER'
        points = sp.bezier_points if bezier else sp.points
        old = [p.co.copy() if bezier else p.co.xyz for p in points]
        new = nonlinear_math.moved_by_nodes(ob, md, old)
        for p, a, b in zip(points, old, new):
            if bezier:
                left, right = p.handle_left + b - a, p.handle_right + b - a
                p.co, p.handle_left, p.handle_right = b, left, right
            else:
                p.co = (*b, p.co.w)
    ob.data.update_tag()
    return True


def _bake_points(context, ob, share=False):
    """Delete History on curve / surface / lattice ``ob``: its shape keys and deformers go into the control points, then
    the nodes go like in ``_bake`` (weights, animation curves, unused handles). A modifier that builds new geometry
    can't go into control points and stays. Returns the names of the modifiers that stayed. ``share``: see ``_bake``."""
    from . import nonlinear_math
    old, name = ob.data, ob.data.name
    sharers = [o for o in bpy.data.objects if o is not ob and o.data == old]
    if sharers or old.users > 1:
        ob.data = old.copy()
    context.view_layer.update()
    gone, stay, helpers, weights = [], [], [], _own_weights(ob, ob.modifiers)
    with context.temp_override(object=ob, active_object=ob, selected_objects=[ob], selected_editable_objects=[ob]):
        if ob.data.shape_keys is not None:
            nodes = [md.name for md in ob.modifiers if nonlinear_math.kind_of(md)]     # their shape is a shape key
            bpy.ops.object.shape_key_remove(all=True, apply_mix=True)
        else:
            nodes = []
        for md_name in [md.name for md in ob.modifiers]:
            md = ob.modifiers[md_name]
            helper = _helper(md)
            if md_name in nodes or not md.show_viewport or (md.type == 'NODES' and ob.type == 'CURVE'
                                                            and move_control_points(ob, md)):
                ob.modifiers.remove(md)
            elif md.type in DEFORMERS:
                try:
                    bpy.ops.object.modifier_apply(modifier=md_name)
                except RuntimeError:
                    pass
            if ob.modifiers.get(md_name) is not None:
                stay.append(md_name)
                continue
            gone.append(md_name)
            if helper is not None:
                helpers.append(helper)
    _drop_traces(ob, gone, [n for n in weights if n in gone])
    if share:
        for other in sharers:
            for md in [m for m in other.modifiers if m.name in gone]:
                other.modifiers.remove(md)
            other.data = ob.data
            drop_modifier_curves(other, gone)
    if ob.data != old and old.users == 0:
        bpy.data.batch_remove([old])
        ob.data.name = name
    _drop_helpers(helpers, context.scene)
    return stay


def _bake(context, ob, keep, share=False):
    """Replace ``ob``'s mesh with its evaluated result, with the modifiers in ``keep``
    (names) switched off for the evaluation and kept afterwards. The removed modifiers' animation curves go too, and
    so do the handles / lattices and the weights of the removed kit deformers (Maya deletes them with the node).
    ``share``: the other objects using the same mesh (instances) get the baked mesh too and lose the same modifiers,
    like the shared shape of Maya's instances losing its history."""
    sharers = [o for o in bpy.data.objects if o is not ob and o.data is ob.data] if share else []
    removed = [md for md in ob.modifiers if md.name not in keep]
    removed_names = [md.name for md in removed]
    helpers = [h for h in (_helper(md) for md in removed) if h is not None]
    weights = _own_weights(ob, removed)
    saved = {}
    for md in ob.modifiers:
        if md.name in keep:
            saved[md.name] = md.show_viewport
            md.show_viewport = False
    dg = context.evaluated_depsgraph_get()
    try:
        mesh = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), preserve_all_data_layers=True,
                                               depsgraph=dg)
    finally:
        for name, show in saved.items():
            ob.modifiers[name].show_viewport = show
    old = ob.data
    from . import mesh_maya
    inputs = [md.object for md in ob.modifiers if md.name not in keep and md.type == 'BOOLEAN'
              and md.object is not None and md.object.get(mesh_maya.BOOL_INPUT)]
    for md in [m for m in ob.modifiers if m.name not in keep]:
        ob.modifiers.remove(md)
    for operand in inputs:             # Maya: the Boolean's input objects go with its history
        if not mesh_maya.bool_users(operand):
            mesh_maya.delete_bool_input(operand)
    ob.data = mesh  # the evaluated copy has no shape keys: the mix is baked in
    mesh_maya.harden_cut_edges(mesh)
    for other in sharers:
        for md in [m for m in other.modifiers if m.name in removed_names]:
            other.modifiers.remove(md)
        other.data = mesh
        drop_modifier_curves(other, removed_names)
    name = old.name
    if old.users == 0:
        bpy.data.meshes.remove(old)
    mesh.name = name
    _drop_traces(ob, removed_names, weights)
    _drop_helpers(helpers, context.scene)


def _end_construction(ob, share):
    """A surface made from curves (Loft, Revolve, Planar ...) stops following them and keeps its shape; ``share``: so
    do the objects that share its shape. True when there was such a history."""
    from . import surfaces_maya
    obs = [ob] + ([o for o in bpy.data.objects if o is not ob and o.data == ob.data]
                  if share and ob.data is not None and ob.data.users > 1 else [])
    return any([surfaces_maya.end_history(o) for o in obs])


def delete_history(context, objects, non_deformer=False, before_only=False, share=False):
    """Bake history on ``objects``. Returns (baked, notes). ``share``: see ``_bake``.

    ``non_deformer``: Maya Delete Non-Deformer History keeps the deformers. Its option window:
    "All non-deformer history" (default, ``bakePartialHistory
    -prePostDeformers``) also removes the non-deformer nodes *after* a deformer — polyCube / extrude / bend / bevel
    keeps only bend — so every non-deformer modifier is baked into the mesh under the deformers;
    ``before_only`` = "History before deformers only" (``-preDeformers``) bakes only the modifiers above the first
    deformer (the kit's older rule)."""
    from . import extrude, interactive_create, prim_history
    baked, notes = 0, []
    # a primitive still being drawn is not in Maya's scene yet: its creation node stays (#577)
    objects = [ob for ob in objects if not interactive_create.drawing(ob)]
    for ob in objects:
        keys = ob.type in _POINT_TYPES | {'MESH'} and ob.data.shape_keys is not None
        # the node that made a surface from curves is history before any deformer: every kind of Delete History ends it
        ended = _end_construction(ob, share)
        # #124: the kit's polyExtrudeFace / polyBevel record is a non-deformer
        # history node too — Maya's Delete History (both kinds) removes it from the Channel Box INPUTS
        rec = extrude.park(ob.name)              # kept for Ctrl+Z
        if rec is not None:
            if not ob.modifiers and not keys and prim_history.owner_of(ob) is None:
                baked += 1
                continue
        # The primitive's creation node (polyCube1, makeNurbCircle1) is history too: both kinds drop it, the shape
        # stays as it is
        if prim_history.drop(ob) and not ob.modifiers and not keys:
            baked += 1
            continue
        # Smooth Mesh Preview (1/2/3) is a display attribute in Maya, not history
        # (Maya): never baked, always kept.
        preview = {md.name for md in ob.modifiers if is_preview(md)}
        history = [md for md in ob.modifiers if md.name not in preview]
        if not history and not keys:
            baked += ended
            continue
        if ob.type in _POINT_TYPES and not non_deformer:
            stay = _bake_points(context, ob, share)
            if stay:
                notes.append(f"{ob.name}: modifiers that make new geometry kept")
            baked += 1
            continue
        if ob.type != 'MESH':
            notes.append(f"{ob.name}: not a mesh, modifiers kept")
            baked += ended
            continue
        if not non_deformer:
            _bake(context, ob, share=share, keep=preview)
            from . import skin_follow
            skin_follow.detach(ob, keep_shape=True)      # the baked skin stays where it shows
            baked += 1
            continue
        if not before_only:
            deformers = {md.name for md in history if is_deformer(md)}
            if len(deformers) == len(history):
                baked += ended
                continue
            if ob.data.shape_keys:
                notes.append(f"{ob.name}: has shape keys, modelling modifiers kept")
                continue
            _bake(context, ob, share=share, keep=deformers | preview)
            baked += 1
            continue
        prefix = []
        for md in history:
            if is_deformer(md):
                break
            prefix.append(md.name)
        if not prefix:
            baked += ended
            continue
        if ob.data.shape_keys:
            notes.append(f"{ob.name}: has shape keys, modelling modifiers kept")
            continue
        rest = [md.name for md in history if md.name not in prefix]
        if any(not is_deformer(ob.modifiers[n]) for n in rest):
            notes.append(f"{ob.name}: modifiers after a deformer kept")
        _bake(context, ob, share=share, keep=set(rest) | preview)
        baked += 1
    return baked, notes


def _static(fcurve):
    pts = fcurve.keyframe_points
    return len(pts) > 0 and all(abs(k.co[1] - pts[0].co[1]) < 1e-6 for k in pts)


def _fcurve_owners(action):
    """Collections holding the action's F-curves (layered actions in 4.4+, legacy fallback)."""
    from .. import compat
    return compat.fcurve_owners(action)


def delete_static_channels(ob):
    ad = ob.animation_data
    if ad is None or ad.action is None:
        return 0
    n = 0
    for owner in _fcurve_owners(ad.action):
        for fc in [f for f in owner.fcurves if _static(f)]:
            owner.fcurves.remove(fc)
            n += 1
    return n


TYPES = (
    ('HISTORY', "History", "Bake modifiers and shape keys (Delete History)"),
    ('NON_DEFORMER_HISTORY', "Non-Deformer History", "Bake modelling modifiers, keep deformers"),
    ('CHANNELS', "Channels", "Remove animation"),
    ('STATIC_CHANNELS', "Static Channels", "Remove animation curves whose value never changes"),
    ('CONSTRAINTS', "Constraints", "Remove constraints"),
    ('MOTION_PATHS', "Motion Paths", "Remove motion paths"),
    ('RIGID_BODIES', "Rigid Bodies", "Remove rigid bodies"),
    ('JOINTS', "Joints", "Delete armatures"),
    ('LATTICES', "Lattices", "Delete lattices"),
    ('CAMERAS', "Cameras", "Delete cameras"),
    ('LIGHTS', "Lights", "Delete lights"),
    ('IMAGE_PLANES', "Image Planes", "Delete image empties"),
    ('CLUSTERS', "Clusters", "Remove the clusters (Hook modifiers) and their handles"),
    ('IK_HANDLES', "IK Handles", "Remove the IK constraints and their handle empties"),
    ('NONLINEARS', "Nonlinears", "Remove Simple Deform / Wave / Cast modifiers"),
    ('PARTICLES', "Particles", "Remove particle systems"),
    # #109: the kit's wire / nCloth / nParticle / nRigid nodes (operators/by_type.py)
    ('WIRES', "Wires", "Remove the kit wire deformers and their base wires (the curves stay)"),
    ('NCLOTHS', "nCloths", "Remove the cloth from the meshes (the meshes stay)"),
    ('NPARTICLES', "nParticles", "Remove the nParticle systems (the emitters stay)"),
    ('NRIGIDS', "nRigids", "Remove the passive colliders (the meshes stay)"),
)
_DELETE_OBJECTS = {'JOINTS': lambda o: o.type == 'ARMATURE', 'LATTICES': lambda o: o.type == 'LATTICE',
                   'CAMERAS': lambda o: o.type == 'CAMERA', 'LIGHTS': lambda o: o.type == 'LIGHT',
                   'IMAGE_PLANES': lambda o: o.type == 'EMPTY' and o.empty_display_type == 'IMAGE'}


def delete_history_command(context, objects, non_deformer=False, before_only=False):
    """Delete History's one rule (Edit > Delete by Type, its key, shelf and marking menu, the Channel Box's Edit menu,
    Delete All by Type and the script command delete -ch): like Maya an instance's shared mesh loses its history for
    every object that shares it; with the Unshare Instances preference an instance first gets its own data, so the
    original keeps its history. Returns (baked, notes, instances made plain objects)."""
    from .. import preferences
    from .duplicate import unshare
    unshare_first = preferences.get(context).unshare_instances
    copies = unshare(objects) if unshare_first else 0
    baked, notes = delete_history(context, objects, non_deformer, before_only, share=not unshare_first)
    return baked, notes, copies


def delete_by_type(context, kind, objects):
    """Delete ``kind`` from ``objects``. Returns (count, notes)."""
    objects = list(objects)
    if kind in ('HISTORY', 'NON_DEFORMER_HISTORY'):
        baked, notes, _copies = delete_history_command(context, objects, kind == 'NON_DEFORMER_HISTORY')
        return baked, notes
    n = 0
    if kind in ('CLUSTERS', 'IK_HANDLES'):     # the kit's cluster / IK handle nodes with their handles
        from . import by_type
        if kind == 'CLUSTERS':
            return by_type.delete_clusters(context.scene, objects), []
        return by_type.delete_ik_handles(context.scene), []
    if kind in ('WIRES', 'NCLOTHS', 'NPARTICLES', 'NRIGIDS'):
        from . import by_type
        return by_type.DELETERS[kind](objects), []
    if kind in _DELETE_OBJECTS:
        targets = [o for o in objects if _DELETE_OBJECTS[kind](o)]
        release_handles(context.scene, targets)
        for ob in targets:
            bpy.data.objects.remove(ob)
            n += 1
    elif kind == 'NONLINEARS':
        from . import bend_deformer, nonlinear_nodes
        pairs = [(ob, m) for ob in objects for m in ob.modifiers
                 if m.type in NONLINEARS or bend_deformer.is_bend(m) or nonlinear_nodes.is_nonlinear(m)]
        remove_nodes(context.scene, pairs)
        n = len(pairs)
    elif kind == 'PARTICLES':
        for ob in objects:
            for md in [m for m in ob.modifiers if m.type == 'PARTICLE_SYSTEM']:
                ob.modifiers.remove(md)
                n += 1
    elif kind == 'CHANNELS':
        for ob in objects:
            if ob.animation_data is not None:
                ob.animation_data_clear()
                n += 1
    elif kind == 'STATIC_CHANNELS':
        n = sum(delete_static_channels(ob) for ob in objects)
    elif kind == 'CONSTRAINTS':
        from . import constrain_199, constraint_nodes
        helpers = []
        for ob in objects:
            # a parent / point / orient / scale / aim node goes through its owner: like Maya, the channels it drove
            # keep their last value
            for node in constraint_nodes.nodes(ob):
                constraint_nodes.delete(context, node)
                n += 1
            # a kit Normal / Tangent constraint's hidden helper empty is part of the constraint node (#109)
            helpers += [h for h in (constrain_199.helper_of(c) for c in ob.constraints) if h is not None]
            n += len(ob.constraints)
            ob.constraints.clear()
        constrain_199.remove_helpers(helpers)
    elif kind == 'MOTION_PATHS':
        targets = [ob for ob in objects if ob.motion_path is not None]
        if targets:
            with context.temp_override(selected_objects=targets, selected_editable_objects=targets):
                bpy.ops.object.paths_clear(only_selected=True)
        n = len(targets)
    elif kind == 'RIGID_BODIES':
        targets = [ob for ob in objects if ob.rigid_body is not None]
        if targets:
            with context.temp_override(selected_objects=targets, object=targets[0],
                                       active_object=targets[0]):
                bpy.ops.rigidbody.objects_remove()
        n = len(targets)
    return n, []


@undo_steps.no_redo_panel      # no Adjust Last Operation (Maya has none)
class ALLSET_OT_delete_history(after_steps.RowEntry, bpy.types.Operator):
    """Bake the modifier stack and shape keys into the mesh (Maya Edit > Delete by
    Type > History, Alt+Shift+D)"""
    bl_idname = "allset.delete_history"
    bl_label = "Delete History"
    bl_options = {'REGISTER', 'UNDO'}

    non_deformer: BoolProperty(name="Non-Deformer Only",
                               description="Keep deformers (Armature, Lattice, ...) and shape keys")
    # Maya's option window "Delete: History before deformers only"; off = All non-deformer history
    before_only: BoolProperty(name="Before Deformers Only", options={'SKIP_SAVE'},
                              description="Bake only the modelling modifiers above the first deformer")

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT'

    def execute(self, context):
        from .group import selected_objects
        objects = selected_objects(context)   # with groups a 3D View hides by its Locators filter
        baked, notes, copies = delete_history_command(context, objects, self.non_deformer, self.before_only)
        for note in notes:
            self.report({'WARNING'}, note)
        msg = f"Deleted history on {baked} object(s)"
        if copies:
            msg += f"; {copies} instance(s) made plain objects"
        results.result(self, msg)
        return {'FINISHED'}


class ALLSET_OT_delete_by_type(bpy.types.Operator):
    """Delete one kind of node from the selection or the whole scene
    (Maya Edit > Delete by Type / Delete All by Type)"""
    bl_idname = "allset.delete_by_type"
    bl_label = "Delete by Type"
    bl_options = {'REGISTER', 'UNDO'}

    type: EnumProperty(name="Type", items=TYPES)
    all: BoolProperty(name="All", description="Whole scene instead of the selection")

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT'

    def execute(self, context):
        objects = context.scene.objects if self.all else context.selected_objects
        n, notes = delete_by_type(context, self.type, objects)
        for note in notes:
            self.report({'WARNING'}, note)
        results.result(self, f"{self.type.replace('_', ' ').title()}: {n}")
        return {'FINISHED'}


classes = (ALLSET_OT_delete_history, ALLSET_OT_delete_by_type)
