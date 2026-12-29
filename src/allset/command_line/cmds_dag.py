# SPDX-License-Identifier: GPL-3.0-or-later
"""``maya.cmds`` scene / DAG commands of the kit's look-alike (Issue #115): delete, rename, objExists,
listRelatives, parent, group, duplicate, spaceLocator.

Maya's behaviour: return
values, names, selection after each command, world positions kept. They go through the kit's own operations —
``parenting``, ``group``, ``duplicate``, ``dag.delete_hierarchy``, ``create`` — so a script
gives what the menus give.
"""

import re

import bpy
from mathutils import Matrix, Vector

from .cmds_shim import (_Flags, _flatten, _object, _objects, _selection, _select_only, _is_shape_name,
                        _long_name, _view_layer, channel_keys, set_name, shape_of, type_matches,
                        unique_name, _to_bu)


# --- delete / rename / objExists -----------------------------------------------------------------------------------

def _history_owner(name):
    """(object, owner) whose kit creation node is called ``name`` (polyCube1, makeNurbCircle1), else None."""
    from ..operators import prim_history
    for ob in bpy.context.scene.objects:
        owner = prim_history.owner_of(ob)
        if owner is not None and prim_history.node_dict(owner).get("name") == name:
            return ob, owner
    return None


_MESH_COMPONENT = re.compile(r"^(.+)\.(f|e|vtx)\[(\d+|\*)(?::(\d+))?\]$")


def _delete_components(names):
    """``delete pCube1.f[1]`` / ``.e[7]`` / ``.vtx[0]``: what the Delete key does with those components picked
    (``component.delete_components``): faces go with their unused edges and points, edges between two faces go,
    two-edge points go. Returns the names that are not mesh components."""
    import bmesh
    from ..operators import component
    picked, rest = {}, []
    for n in names:
        m = _MESH_COMPONENT.match(str(n)) if isinstance(n, str) else None
        if m is None:
            rest.append(n)
            continue
        ob = _object(m.group(1))
        if ob.type != 'MESH':
            raise RuntimeError(f"delete: {n} is not a mesh component")
        ids = None if m.group(3) == "*" else range(int(m.group(3)), int(m.group(4) or m.group(3)) + 1)
        picked.setdefault(ob, []).append(({"f": 'FACE', "e": 'EDGE', "vtx": 'VERT'}[m.group(2)], ids))
    for ob, parts in picked.items():
        in_edit = ob.mode == 'EDIT'
        bm = bmesh.from_edit_mesh(ob.data) if in_edit else bmesh.new()
        if not in_edit:
            bm.from_mesh(ob.data)
        seqs = {'FACE': bm.faces, 'EDGE': bm.edges, 'VERT': bm.verts}
        for seq in seqs.values():
            seq.ensure_lookup_table()
        # every named element first: the ids are the mesh's before anything goes
        found = {}
        for mode, ids in parts:
            seq = seqs[mode]
            found.setdefault(mode, []).extend(seq if ids is None else [seq[i] for i in ids if 0 <= i < len(seq)])
        for mode in ('FACE', 'EDGE', 'VERT'):
            elements = [el for el in found.get(mode, ()) if el.is_valid]
            if not elements:
                continue
            for seq in seqs.values():
                for el in seq:
                    el.select = False
            for el in elements:
                el.select = True
            component.delete_components(bm, mode)
        for seq in (bm.verts, bm.edges, bm.faces):
            for el in seq:
                el.select = False
        if in_edit:
            bmesh.update_edit_mesh(ob.data)
        else:
            bm.to_mesh(ob.data)
            bm.free()
            ob.data.update()
    return rest


def delete(*args, **kwargs):
    """``delete`` = the nodes and everything below them (Maya DAG rule); ``-ch`` = Edit > Delete by Type >
    History (the object stays); a creation node's name (polyCube1) deletes only that history; mesh components
    (pCube1.f[1]) go the way the Delete key deletes them. Returns None."""
    f = _Flags("delete", kwargs)
    ch = f.get("constructionHistory", "ch", False)
    f.done()
    context = bpy.context
    names = list(_flatten(args))
    if not ch and any(isinstance(n, str) and _MESH_COMPONENT.match(n) for n in names):
        names = _delete_components(names)
        if not names:
            return None
    nodes = [n for n in names if not isinstance(n, bpy.types.Object) and _history_owner(str(n)) is not None
             and bpy.data.objects.get(str(n)) is None]
    if nodes:
        from ..operators import prim_history
        for n in nodes:
            prim_history.drop(_history_owner(str(n))[0])
        names = [n for n in names if n not in nodes]
        if not names:
            return None
    from ..operators import sets
    set_names = [n for n in names if isinstance(n, str) and bpy.data.objects.get(n) is None and sets.get(n)]
    if set_names and not ch:
        for n in set_names:
            sets.delete(sets.get(n))            # like Maya, only the set goes; its members stay
        names = [n for n in names if n not in set_names]
        if not names:
            return None
    obs = _objects(names)
    if ch:
        from ..operators import history
        history.delete_history_command(context, obs)          # Edit > Delete by Type > History's rule
        return None
    from ..operators import dag
    dag.delete_objects(_Errors(), context, obs)     # the Delete command's owner: a startup camera stays, like Maya
    _view_layer()
    return None


class _Errors:
    """``op.report`` for a kit owner run by a script command: Maya prints a refused node as an error line and goes on
    with the rest."""

    def report(self, _kind, text):
        from .runner import message
        message("ERROR", text)


def _rename_joint(joint, new):
    """rename on a joint: the joint rename of the Channel Box name field (a pose bone) or of the Outliner row (the
    joint in skeleton Edit mode), so a script renames a joint the way those entries do."""
    from ..ui import input_line
    if input_line.clean_name(str(new)) is None:
        raise RuntimeError(f"New name has no legal characters: {new}")
    if isinstance(joint, bpy.types.PoseBone):
        from ..ui import channel_box
        channel_box.rename_lead(joint, str(new))
        return joint.name
    from ..ui import outliner_tree_edit
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and o.data == joint.id_data and o.mode == 'EDIT')
    return outliner_tree_edit.rename(('JOINT', arm.name, joint.name), str(new), elsewhere='KEEP') or joint.name


def _named_joint(name):
    """The joint called ``name`` (no object has the name): its pose bone, in skeleton Edit mode its edit bone."""
    short = str(name).rsplit("|", 1)[-1]
    if bpy.data.objects.get(short) is not None:
        return None
    from .cmds_rig_common import find_joint
    hit = find_joint(short)
    if hit is None:
        return None
    arm, bone = hit
    if arm.mode == 'EDIT':
        return arm.data.edit_bones.get(bone.name)
    return arm.pose.bones.get(bone.name)


def rename(*args, **kwargs):
    """``rename [object] newName``: Maya increments a taken name (hero -> hero1) and renames the shape with it
    (pCube1 -> box10 gives boxShape10, -> hero gives heroShape). A joint (named, or picked) is renamed by the same
    rule. With no node named and several picked, only the first pick is renamed, like Maya. Returns the new name."""
    f = _Flags("rename", kwargs)
    ignore_shape = f.get("ignoreShape", "is", False)
    f.done()
    names = list(_flatten(args))
    if len(names) == 1:
        from ..ui import input_line
        joints = input_line.picked_joints(bpy.context)
        if joints:
            return _rename_joint((joints[1:] + joints[:1])[0], names[0])     # (the lead comes first in that list)
        _view_layer()
        sel = input_line.rename_objects(bpy.context)
        if not sel:
            raise RuntimeError("rename: Nothing selected")
        ob, new = sel[0], names[0]
    elif len(names) == 2:
        from ..operators import sets
        found = sets.get(str(names[0])) if bpy.data.objects.get(str(names[0])) is None else None
        if found is not None:           # a set: the set's rename rule (Outliner, its right-click Rename...)
            return sets.rename(found, str(names[1])) or found.name
        joint = _named_joint(names[0])
        if joint is not None:
            return _rename_joint(joint, names[1])
        ob, new = _object(names[0]), names[1]
    else:
        raise ValueError("rename: expected [object] newName")
    return set_name(ob, new, shape=not ignore_shape)


def objExists(name, **kwargs):
    """True for an object, a shape, a kit creation node (polyCube1) or an attribute (``pCube1.tx``)."""
    _Flags("objExists", kwargs).done()
    name = str(name)
    if "." in name.rsplit("|", 1)[-1]:
        node, attr = name.rsplit("|", 1)[-1].split(".", 1)
        try:
            ob = _object(node)
        except (ValueError, RuntimeError):
            return False
        return channel_keys(ob, attr) is not None or attr in ("rotateOrder", "ro", "worldMatrix", "matrix")
    try:
        _object(name)
    except (ValueError, RuntimeError):
        return _history_owner(name) is not None
    return True


# --- listRelatives ---------------------------------------------------------------------------------------------------

def _children(ob):
    """Maya children of a transform: its shape first, then the child transforms."""
    out = [('S', ob)] if shape_of(ob) else []
    return out + [('T', c) for c in ob.children]


def _branch(item):
    """``item`` after everything under it (the order of Maya's ``listRelatives -ad``)."""
    kind, ob = item
    if kind == 'S':
        return [item]
    out = []
    for c in _children(ob):
        out += _branch(c)
    return out + [item]


def _name(item, full):
    kind, ob = item
    if kind == 'S':
        return f"{_long_name(ob)}|{shape_of(ob)}" if full else shape_of(ob)
    return _long_name(ob) if full else ob.name


def listRelatives(*args, **kwargs):
    f = _Flags("listRelatives", kwargs)
    parent_ = f.get("parent", "p", False)
    all_parents = f.get("allParents", "ap", False)
    all_desc = f.get("allDescendents", "ad", False)
    f.get("children", "c", False)
    shapes = f.get("shapes", "s", False)
    full = f.get("fullPath", "f", False)
    f.get("path", "pa", False)
    f.get("noIntermediate", "ni", False)
    typ = f.get("type", "typ")
    f.done()
    names = list(_flatten(args))
    if names:
        items = [('S' if _is_shape_name(n) else 'T', _object(n)) for n in names]
    else:
        items = [('T', o) for o in _selection()]
    out = []
    for kind, ob in items:
        if parent_ or all_parents:
            if kind == 'S':                      # a shape's parent is its transform
                rel = [('T', ob)]
            else:
                rel = [('T', ob.parent)] if ob.parent is not None else []
        elif kind == 'S':
            rel = []
        elif shapes:
            rel = [('S', ob)] if shape_of(ob) else []
        elif all_desc:
            rel = [it for c in _children(ob) for it in _branch(c)]
        else:
            rel = _children(ob)
        if typ is not None:
            types = typ if isinstance(typ, (list, tuple)) else [typ]
            rel = [it for it in rel if any(type_matches(t, it[0], it[1]) for t in types)]
        for it in rel:
            n = _name(it, full)
            if n not in out:
                out.append(n)
    return out or None  # Maya returns None when there is nothing


# --- parent / group ------------------------------------------------------------------------------------------------

def parent(*args, **kwargs):
    """``parent child... parent`` / ``parent -w child...``: world positions kept (``-r``: local values kept), the
    children end up selected; returns their names."""
    from ..operators import parenting
    f = _Flags("parent", kwargs)
    world = f.get("world", "w", False)
    relative = f.get("relative", "r", False)
    f.get("absolute", "a", False)
    shape = f.get("shape", "s", False)
    f.done()
    names = list(_flatten(args))
    if shape:
        return _parent_shape(names, relative)
    from . import cmds_rig_common
    hit = cmds_rig_common.find_joint(names[-1]) if len(names) > 1 and not world else None
    if hit is not None and bpy.data.objects.get(str(names[-1])) is None:
        # under a joint: the Parent command's owner (parenting.parent_under_joint), like P with the joint last
        arm, bone = hit
        _view_layer()
        done = parenting.parent_under_joint(bpy.context, [_object(n) for n in names[:-1]], arm, bone.name,
                                            preserve=not relative)
        return [o.name for o in done]
    obs = [_object(n) for n in names] if names else _selection()
    if world:
        if not obs:
            raise RuntimeError("parent: Nothing selected")
        parenting.unparent(obs, preserve=not relative)
        children = obs
    else:
        if len(obs) < 2:
            raise RuntimeError("parent: Not enough objects or values.")
        children, target = obs[:-1], obs[-1]
        _view_layer()
        done, cycles = parenting.parent_maya(children, target, preserve=not relative)
        if cycles:
            raise RuntimeError(f"Cannot parent components or objects in the underworld: '{cycles[0].name}' is "
                               f"above '{target.name}'.")
        children = done
    _view_layer()
    parenting.select_children(bpy.context, children)     # the Parent command's rule: the children are the selection
    return [o.name for o in children]


def _shape_target(name):
    """A joint (pose bone) or an object for ``parent -s``'s last argument."""
    if isinstance(name, bpy.types.Object):
        return name
    short = str(name).rsplit("|", 1)[-1]
    if bpy.data.objects.get(short) is None:
        from .cmds_rig import find_joint
        found = find_joint(short)
        if found is not None:
            arm, bone = found
            return arm.pose.bones[bone.name]
    return _object(name)


def _parent_shape(names, relative):
    """``parent -s [-r] curveShape... joint|curve``: the curve
    shapes become the joint's control shape (bone Custom Shape) or join the target curve. Returns the shape names."""
    from ..operators import control_shapes
    if names:
        sources, target = [_object(n) for n in names[:-1]], _shape_target(names[-1]) if len(names) > 1 else None
    else:
        sel = _selection()
        sources, target = sel[:-1], sel[-1] if sel else None
        if target is not None and target.type == 'ARMATURE' and target.mode == 'POSE' and target.data.bones.active:
            target = target.pose.bones[target.data.bones.active.name]      # the selected joint
    if target is None or not sources:
        raise RuntimeError("parent: Not enough objects or values.")
    out = []
    for ob in sources:
        if ob.type != 'CURVE':
            raise RuntimeError(f"parent: {ob.name} has no curve shape to move.")
        out.append(ob.data.name)
        try:
            control_shapes.parent_shape(ob, target, relative=bool(relative))
        except ValueError as ex:
            raise RuntimeError(str(ex))
    _view_layer()
    return out


def _empty(context, kind, name):
    from ..operators import create
    ob = create.create(context, kind)
    if name:
        set_name(ob, name, shape=False)
    return ob


def group(*args, **kwargs):
    """``group`` = Ctrl+G: a new transform at the origin of the common parent (``-w`` world, ``-p`` under a given
    node), the objects under it keeping their world positions; ``-em`` = an empty group ``nullN``; nothing given or
    selected is an error. The group is selected; returns its name."""
    from ..operators.group import common_parent
    f = _Flags("group", kwargs)
    empty = f.get("empty", "em", False)
    name = f.get("name", "n")
    world = f.get("world", "w", False)
    under = f.get("parent", "p")
    f.get("absolute", "a", False)
    f.get("relative", "r", False)
    f.done()
    context = bpy.context
    obs = [] if empty else ([_object(n) for n in _flatten(args)] or _selection())
    if not empty and not obs:
        raise RuntimeError("group: Not enough objects or values.")      # like Maya; Ctrl+G makes an empty nullN
    target = _object(under) if under else None if world else (common_parent(obs) if obs else None)
    from ..operators import group as group_ops
    if empty:                   # Create > Empty Group's rule
        grp = group_ops.empty_group(context, under=target)
    else:
        # Edit > Group's rule (group.make_group); the command centres the pivot on the group's bounding box, like Maya
        grp = group_ops.make_group(context, obs, under=target, center=True)
    if name:
        set_name(grp, name, shape=False)
    _view_layer()
    _select_only([grp])
    return grp.name


# --- duplicate / spaceLocator ---------------------------------------------------------------------------------------

def _preorder(ob):
    out = []
    for c in ob.children:
        out += [c] + _preorder(c)
    return out


def duplicate(*args, **kwargs):
    """``duplicate`` = Ctrl+D: each root with everything under it, as it shows now, without its creation node,
    deformers, shape keys or animation, Maya names (one past the highest number; a shape not named
    ``<base>Shape<N>`` becomes ``<copy>Shape``). ``-un`` gives the copies their own copies of the inputs, ``-ic``
    lets them share the original's (Duplicate Special's input graph / input connections). Returns the copies' roots
    and, without ``-rr``, the transforms under them; they end up selected. Maya allows the same child name
    under two parents, Blender doesn't: copied children get new numbers (pCube1 under rig1 -> pCube2)."""
    from ..operators import duplicate as dup
    import re
    f = _Flags("duplicate", kwargs)
    name = f.get("name", "n")
    roots_only = f.get("returnRootsOnly", "rr", False)
    f.get("renameChildren", "rc", False)
    connections = f.get("inputConnections", "ic", False)
    upstream = f.get("upstreamNodes", "un", False)
    f.done()
    inputs = dup.INPUT_GRAPH if upstream else dup.INPUT_CONNECTIONS if connections else dup.PLAIN
    obs = _objects(args)
    out, made = [], []
    for root in dup.selected_roots(obs):
        new = dup.copy_subtree(root, inputs=inputs)     # names and shapes: the rename rule (naming.follow_shape)
        if name:
            set_name(new, name)
        made.append(new)
        out.append(new.name)
        if not roots_only:
            out += [c.name for c in _preorder(new)]
    _view_layer()
    _select_only(made)
    return out


def spaceLocator(*args, **kwargs):
    """``spaceLocator`` = Create > Locator (``locatorN`` / ``locatorShapeN``, selected). ``-p`` is the shape's
    local position: the kit puts it into the pivot offset (``delta_location``), so translate stays 0 and the
    locator draws there (Maya rotates it about the transform's origin, the kit about the locator)."""
    f = _Flags("spaceLocator", kwargs)
    name = f.get("name", "n")
    pos = f.get("position", "p")
    f.get("absolute", "a", False)
    f.get("relative", "r", False)
    f.done()
    if args:
        raise TypeError("spaceLocator takes no objects")
    ob = _empty(bpy.context, 'LOCATOR', name)
    if pos is not None:
        ob.delta_location = Vector([_to_bu(float(x)) for x in pos])
    _view_layer()
    _select_only([ob])
    return [ob.name]


__all__ = ["delete", "rename", "objExists", "listRelatives", "parent", "group", "duplicate", "spaceLocator",
           "unique_name"]
