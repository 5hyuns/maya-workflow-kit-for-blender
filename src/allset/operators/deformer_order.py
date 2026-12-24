# SPDX-License-Identifier: GPL-3.0-or-later
"""Deformer order (Maya ``reorderDeformers``) and Key > Set Blend Shape Target Weight Keys (L17 / L15b).

Maya 2026:
``reorderDeformers A B`` moves **B** to directly before A in evaluation order, so A then runs right after B; when B
already runs right before A, nothing moves and Maya warns "B and A are already in the specified order." With
three clusters (evaluation c1 c2 c3): (c3, c1) -> c2 c1 c3, (c1, c3) -> c3 c1 c2, (c1, c2) -> c2 c1 c3, (c2, c1) ->
warning. The kit's deformers are the object's modifiers (the stack = evaluation order); blend shapes are shape keys,
which Blender always evaluates first (= Maya's automatic Blend Shape placement before the skin) and can't move.
"""

import bpy
from bpy.props import StringProperty

from .. import results, undo_steps


class AlreadyInOrder(ValueError):
    pass


def reorder(order, a, b):
    """New evaluation order after ``reorderDeformers a b`` (``order`` = names, first evaluated first)."""
    order = list(order)
    ia, ib = order.index(a), order.index(b)
    if ia == ib:
        raise ValueError("same deformer")
    if ib + 1 == ia:
        raise AlreadyInOrder(f"{b} and {a} are already in the specified order.")
    order.remove(b)
    order.insert(order.index(a), b)
    return order


def movable(ob):
    """The modifiers the kit shows as Maya deformers / history nodes, in stack order (Channel Box INPUTS)."""
    from ..ui import channel_box
    own = [m for m in channel_box._inputs(ob) if m.id_data == ob]
    return own


# Blender modifier types that only move points (a new Hook goes after these, like Maya's new deformer after the
# others); a Geometry Nodes modifier is a kit deformer node or a part of one
DEFORM_TYPES = {'ARMATURE', 'CAST', 'CORRECTIVE_SMOOTH', 'CURVE', 'DISPLACE', 'HOOK', 'LAPLACIANDEFORM',
                'LAPLACIANSMOOTH', 'LATTICE', 'MESH_DEFORM', 'SHRINKWRAP', 'SIMPLE_DEFORM', 'SMOOTH', 'SURFACE_DEFORM',
                'WARP', 'WAVE', 'NODES'}


def _part_key(md, part):
    """Where ``part`` of node ``md`` sits: (side, rank); side -1 = before the node, 1 = after it."""
    tail = part.name[len(md.name):]
    if tail == "Rest":
        return (-1, 0)
    if tail == "Inside":
        return (-1, 1)
    if tail == "Base":                         # a lattice's base acts before it, a wrap's transform after it
        return (-1, 2) if md.type == 'LATTICE' else (1, 0)
    if tail.startswith("Influence"):           # wrap1Influence2, then its wrap1Influence2Base
        k = tail[len("Influence"):]
        base = k.endswith("Base")
        k = k[:-len("Base")] if base else k
        return (1, 1 + 2 * int(k) + int(base))
    if tail == "Envelope":
        return (1, 10 ** 6)
    return (1, 1)                              # a skin's Weight Blended half / weight sum: right after the skin


def node_block(ob, md):
    """``md`` and the modifiers that are parts of its node, in the order they act: a lattice's ffd1Inside and ffd1Base
    before it; a wrap's wrap1Base, its further influences (each with its Base) after it; a cluster's / softMod's
    cluster1Rest before it and cluster1Envelope after it; a skin's Weight Blended half and weight sum after it."""
    import re
    from . import deformers, skin_method, skin_normalize_weights
    part = re.compile(re.escape(md.name) + r"((Influence\d+)?(Base)?|Rest|Envelope|Inside)")
    parts = [m for m in ob.modifiers if m != md and deformers.is_base(m) and part.fullmatch(m.name)]
    parts += [m for m in ob.modifiers if m != md and (
        (skin_method.is_part(m) and m.name == md.name + skin_method.PART_SUFFIX)
        or (skin_normalize_weights.is_part(m) and m.name == md.name + skin_normalize_weights.SUM_SUFFIX))]
    keyed = sorted(((_part_key(md, m), ob.modifiers.find(m.name), m) for m in parts), key=lambda t: t[:2])
    return [m for k, _i, m in keyed if k[0] < 0] + [md] + [m for k, _i, m in keyed if k[0] > 0]


def apply_order(ob, names):
    """Move ``ob``'s modifiers so the nodes ``names`` (movable, see ``movable``) follow that order, each with its parts
    right around it (``node_block``); every other modifier keeps its stack slot. The one place that puts a node's
    parts with it: Reorder Deformers and every creator that adds a node or a part go through here."""
    mods = ob.modifiers
    blocks = [[m.name for m in node_block(ob, mods[n])] for n in names if mods.get(n) is not None]
    seq = [n for b in blocks for n in b]
    members = set(seq)
    target = [m.name for m in mods]
    slots = [i for i, n in enumerate(target) if n in members]
    for slot, name in zip(slots, seq):
        target[slot] = name
    for i, name in enumerate(target):
        cur = mods.find(name)
        if cur != i:
            mods.move(cur, i)


def tidy(ob):
    """Every node of ``ob`` keeps its place, its parts go right around it (after a part was added)."""
    apply_order(ob, [m.name for m in movable(ob)])


def place_new(ob, name):
    """Node ``name`` just made on ``ob`` acts after the deformers made before it, like Maya's new deformer, with its
    parts around it. Blender puts a new Hook before the first modifier that is not a plain point mover, which a
    kit node's Geometry Nodes part is: the node moves past every later deformer node, up to the first node that
    builds new geometry (a smooth, a bevel), which a Hook can't follow."""
    names = [m.name for m in movable(ob)]
    if name not in names:
        return
    names.remove(name)
    mods = ob.modifiers
    first = len(names)
    at = mods.find(name)
    for k, n in enumerate(names):
        if mods.find(n) > at and mods[n].type not in DEFORM_TYPES:
            first = k
            break
    names.insert(first, name)
    apply_order(ob, names)


def reorder_deformers(ob, a, b):
    """Maya ``reorderDeformers a b <ob>`` on modifier names ``a`` / ``b``. Raises AlreadyInOrder / ValueError."""
    names = [m.name for m in movable(ob)]
    if a not in names or b not in names:
        raise ValueError(f"{ob.name} has no deformer {a if a not in names else b}")
    new = reorder(names, a, b)
    apply_order(ob, new)
    return new


@undo_steps.no_redo_panel
class ALLSET_OT_reorder_deformers(bpy.types.Operator):
    """Change the order in which two deformers affect the object (Maya reorderDeformers: the first runs right after
    the second)"""
    bl_idname = "allset.reorder_deformers"
    bl_label = "Reorder Deformers"
    bl_options = {'REGISTER', 'UNDO'}

    object: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    first: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    second: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        ob = bpy.data.objects.get(self.object)
        if ob is None:
            return {'CANCELLED'}
        try:
            reorder_deformers(ob, self.first, self.second)
        except AlreadyInOrder as ex:
            self.report({'WARNING'}, str(ex))
            return {'CANCELLED'}
        except ValueError as ex:
            self.report({'ERROR'}, str(ex))
            return {'CANCELLED'}
        results.result(self, f"reorderDeformers {self.first} {self.second} {ob.name}")
        for area in context.screen.areas if context.screen else ():
            area.tag_redraw()
        return {'FINISHED'}


# --- Key > Set Blend Shape Target Weight Keys ------------------------------------------------------------------

# object types with a Maya shape node (mesh, NURBS curve / surface, lattice)
SHAPE_TYPES = {'MESH', 'CURVE', 'SURFACE', 'LATTICE'}


def set_target_weight_keys(objects):
    """Key > Set Blend Shape Target Weight Keys on ``objects``: Maya 2026's menu item sets no key, whatever is
    selected; with no shape selected it reports "No shape was selected." Returns that message, or None. (The
    Channel Box's Key Selected on a weight row keys the weight: cb_values.key_blend_weight.)"""
    if not any(ob.type in SHAPE_TYPES for ob in objects):
        from .maya_errors import NO_SHAPE
        return NO_SHAPE
    return None


@undo_steps.no_redo_panel
class ALLSET_OT_key_blend_shape_weights(bpy.types.Operator):
    """Sets no key, like Maya (to key a blend shape weight, use Key Selected on its Channel Box row)"""
    bl_idname = "allset.key_blend_shape_weights"
    bl_label = "Set Blend Shape Target Weight Keys"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        msg = set_target_weight_keys(list(context.selected_objects))
        if msg:
            self.report({'ERROR'}, msg)
            return {'CANCELLED'}
        return {'FINISHED'}


classes = (ALLSET_OT_reorder_deformers, ALLSET_OT_key_blend_shape_weights)
