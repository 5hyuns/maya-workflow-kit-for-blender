# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya Outliner selection in the kit tree: ``select_row`` (click, Ctrl toggle, a range that replaces or adds) on
object, joint, camera and set rows, ``deselect_all``, the row of the active node (``active_row``), and hidden or
selection-locked objects that stay picked while the visible selection stays the same (``unselectable``,
``is_picked``, ``picked_unselectable``). The mouse operators: outliner_tree.
"""

import bpy

from .outliner_tree_rows import ALL_TYPES, _state, default_set_members, type_group

def visible_signature(context):
    """The visible selection as text (``visibility._signature``) from the context's selection."""
    return "\n".join(sorted(o.name for o in context.selected_objects if o.visible_get()))


def _kept(ob, signature):
    """A hidden object that still counts as selected (Maya: hidden by h while selected, or picked hidden in the
    Outliner; ``visibility.KEPT``)."""
    from ..operators import visibility
    return ob.hide_viewport and visibility.KEPT in ob and visibility._kept(ob, signature)


# --- selection -----------------------------------------------------------------------------------------------------

def _select(ob, state=True):
    try:
        ob.select_set(state)
        return True
    except RuntimeError:      # not in the view layer
        return False


def _object_mode(context, clear):
    from ..operators import joint_selection
    if context.mode != 'OBJECT' and context.view_layer.objects.active is not None:
        try:
            joint_selection.leave(context, clear_selection=clear)
        except RuntimeError:
            pass


def _keep_hidden(context, obs, replace, order=None, again=()):
    """Objects Blender can't select (hidden, or selection-locked like a live surface) stay picked when their row is
    picked: a hidden one gets the visibility module's kept mark for the visible selection left now, so h / Shift+H
    act on it like on Maya's hidden-but-selected nodes, and every one is remembered with that visible selection
    (``picked``: Delete, the live list). ``replace`` drops every other pick first. Their place in the pick order
    is remembered too (``pick_order.keep_hidden``): ``order`` = every picked object, first pick first, where the
    caller picks a list; ``again`` = the ones that were picked already and only stay picked."""
    from ..operators import pick_order, visibility
    if replace:
        visibility._clear(list(context.view_layer.objects), visibility.KEPT)
    signature = visible_signature(context)
    names = set() if replace or _state.get("picks", ("", set()))[0] != signature else set(_state["picks"][1])
    for ob in obs:
        if ob.hide_viewport:
            ob[visibility.KEPT] = signature
        names.add(ob.name)
    _state["picks"] = (signature, names)
    pick_order.keep_hidden(context, list(obs), signature, order=order, replace=replace, again=again)


def pick(context, obs, replace=True):
    """Maya ``select`` of a list of objects (set or layer members): every one is picked, also those Blender can't
    select (hidden, Template / Reference: kept the way the kit Outliner keeps them, ``_keep_hidden``); the last one
    becomes the lead (the last selectable one when Blender can't make it active). ``obs`` = in member order. The
    objects picked."""
    vl = context.view_layer
    if replace:
        for ob in vl.objects:
            if ob.select_get():
                ob.select_set(False)
    locked = [ob for ob in obs if unselectable(ob)]
    last = None
    for ob in obs:
        if ob not in locked and _select(ob):
            last = ob
    vl.objects.active = last if last is not None else (locked[-1] if locked else (None if replace else vl.objects.active))
    _keep_hidden(context, locked, replace=replace, order=obs if replace else None)
    return [ob for ob in obs if ob in locked or ob.select_get()]


def forget_picks():
    """Another file: the hidden objects and the nodes picked beside the selection, kept here by name, are not picked
    there (an object of the same name would be deleted with what is selected)."""
    from . import cb_nodes
    _state["picks"] = ("", set())
    cb_nodes.set_picked_nodes([])


def _drop_kept(obs):
    from ..operators import visibility
    visibility._clear(obs, visibility.KEPT)
    sig, names = _state.get("picks", ("", set()))
    _state["picks"] = (sig, names - {ob.name for ob in obs})


def unselectable(ob):
    """Blender can't select this object (hidden or selection-locked): its row is picked through ``_keep_hidden``."""
    try:
        return not ob.visible_get() or ob.hide_select
    except RuntimeError:
        return True


def is_picked(ob, signature):
    """An unselectable object picked in the Outliner while the visible selection is still ``signature``."""
    if _kept(ob, signature):
        return True
    sig, names = _state.get("picks", ("", set()))
    return sig == signature and ob.name in names


def picked_unselectable(context):
    """The unselectable objects picked in a kit Outliner tree (Blender's Outliner keeps such rows highlighted; the
    kit's tree keeps them here while the visible selection stays the same)."""
    signature = visible_signature(context)
    sig, names = _state.get("picks", ("", set()))
    if sig != signature:
        return []
    return [ob for ob in (bpy.data.objects.get(n) for n in sorted(names)) if ob is not None]


def picked_objects(context):
    """The objects whose rows are picked: the selection, then the hidden or selection-locked ones that stay picked
    (``is_picked``), so a middle-drag of picked rows takes hidden objects along like Maya (#724)."""
    picked = list(context.selected_objects)
    signature = visible_signature(context)
    have = set(picked)
    picked += [ob for ob in context.view_layer.objects
               if ob not in have and unselectable(ob) and is_picked(ob, signature)]
    return picked


def deselect_all(context):
    """Maya: a click on empty Outliner space selects nothing."""
    _object_mode(context, True)
    for ob in context.selected_objects:
        _select(ob, False)
    _keep_hidden(context, (), True)
    _state["camera"] = ""
    forget_lit()
    from ..operators import sets
    sets.unpick()


def drop_unshown(context, rows, searching=False, types=ALL_TYPES):
    """Maya: a Shift click keeps the picked rows, not a picked object whose row is inside a collapsed row (a child
    picked in a view while its parent's row is collapsed) or left out of the list by a search text (``searching``)
    or by a type filter (``types``: the types the list shows): it is no longer picked. The sets and the hidden
    objects picked in the Outliner stay picked."""
    from ..operators import sets
    shown = {r.ob for r in rows if r.kind in ('OBJECT', 'SHAPE', 'MEMBER', 'JOINT')}
    collapsed = {r.ob for r in rows
                 if r.kind == 'OBJECT' and getattr(r, "kids", False) and not getattr(r, "open", False)}

    def in_a_collapsed_row(ob):
        while ob.parent is not None:        # the nearest ancestor with a row decides
            ob = ob.parent
            if ob.name in shown:
                return ob.name in collapsed
        return False
    gone = [ob for ob in context.selected_objects
            if ob.name not in shown and (searching or type_group(ob) not in types or in_a_collapsed_row(ob))]
    if not gone:
        return
    picked_sets, kept = sets.picked(context), picked_unselectable(context)
    for ob in gone:
        _select(ob, False)
    _keep_hidden(context, kept, False, again=kept)
    sets.repick(context, picked_sets)


def active_row(context, rows):
    """Index of the row of the active object / joint, or None."""
    ob = context.view_layer.objects.active
    if ob is None:
        return None
    bone = None
    if ob.type == 'ARMATURE' and ob.mode == 'POSE' and ob.data.bones.active is not None:
        bone = ob.data.bones.active.name
    elif ob.type == 'ARMATURE' and ob.mode == 'EDIT' and ob.data.edit_bones.active is not None:
        bone = ob.data.edit_bones.active.name
    for i, r in enumerate(rows):
        if r.ob != ob.name:
            continue
        if bone is not None and r.kind == 'JOINT' and r.sub == bone:
            return i
        if bone is None and (r.kind == 'OBJECT' or (r.kind == 'JOINT' and r.top)):   # a kit skeleton = its root row
            return i
    return None


def _pick_joint(context, ob, name, add):
    """Pick joint ``name`` the way a viewport click does (Pose Mode, or Edit Mode with the Move tool on an unskinned
    skeleton); ``add`` keeps the joints already picked."""
    from ..operators import joint_selection
    try:
        joint_selection.select(context, ob, name, shift=add, ctrl=add)
        return True
    except (RuntimeError, KeyError):
        return False


# --- the lit rows of an object or a joint listed twice ---------------------------------------------------------------
# Maya: an object or a joint with two rows (its own row and a member row under an expanded set) lights only the rows
# that were clicked or ranged over; picked any other way (in a view, by a script command, by a Ctrl click) it lights every row
# it has. Kept with the selection the rows were clicked for: the moment the selection is seen to differ (a click, a
# redraw, a scene update, Undo / Redo, another file) it is forgotten, and every row of a picked object is lit.

def _joint_member(row):
    """The member row of a joint under a set (its object is the skeleton, its label the joint)."""
    return row.kind == 'MEMBER' and getattr(row, "icon", None) == 'JOINT'


def _selection(context):
    """What is picked, as ``_node`` names it: the objects, and the joints of the skeletons picked or being posed (a
    skeleton picked in Object Mode: its root joints)."""
    from ..operators import joint_selection, picked_nodes
    obs = list(context.selected_objects)
    out = {o.name for o in obs}
    active = context.view_layer.objects.active
    if active is not None and active not in obs and active.mode in ('POSE', 'EDIT'):
        obs.append(active)
    for ob in obs:
        if ob.type != 'ARMATURE':
            continue
        if ob.mode in ('POSE', 'EDIT'):
            out |= {(ob.name, name) for name in picked_nodes.joint_names(ob)}
        elif ob.pose is not None:
            out |= {(ob.name, pb.name) for pb in joint_selection.root_joints(ob)}
    return frozenset(out)


def _node(row):
    """What the row picks, for the rows of a kind a node can have two of (its own row, its member row under a set):
    the object's name, or (skeleton, joint). None for the other rows."""
    if row.kind == 'JOINT':
        return row.ob, row.sub
    if _joint_member(row):
        return row.ob, row.label
    if row.kind == 'OBJECT' or (row.kind == 'MEMBER' and row.label == row.ob):
        return row.ob
    return None


def _lit_key(row):
    return row.sub if row.kind == 'MEMBER' else ""


def _lit_rows(context):
    """{node (``_node``): its lit rows ("" = its own row, a set's name = its member row there)} for the objects and
    joints that light only some of their rows, while the selection is the one the rows were clicked for."""
    sig, lit = _state.get("lit", (None, None))
    if not lit:
        return {}
    if sig != _selection(context):
        forget_lit()
        return {}
    return lit


def forget_lit():
    """Every row of a picked object is lit again (the selection changed elsewhere, Undo / Redo, another file)."""
    _state["lit"] = (None, {})


def check_lit(context):
    """Forget the lit rows when the selection is no longer the one they were clicked for."""
    if _state.get("lit", (None, None))[1]:
        _lit_rows(context)


def row_lit(context, row):
    """False for the row of a picked object or joint that is picked through another of its rows only."""
    lit = _state.get("lit", (None, None))[1]
    if not lit or _node(row) not in lit:
        return True
    keys = _lit_rows(context).get(_node(row))
    return keys is None or _lit_key(row) in keys


def _light(context, rows, span, mode, lit, before):
    """After a click or a range over the rows ``span``: those rows are the lit ones of their objects and joints. A
    Ctrl click lights every row of all that is picked; an added range leaves a node that lit every row as it is.
    ``lit`` / ``before``: the lit rows and the selection before the click."""
    count = {}
    for r in rows:
        node = _node(r)
        if node is not None:
            count[node] = count.get(node, 0) + 1
    new = {name: set(keys) for name, keys in lit.items()} if mode == 'RANGE_ADD' else {}
    for r in span if mode != 'TOGGLE' else ():
        node = _node(r)
        if count.get(node, 0) < 2:
            continue
        if mode == 'RANGE_ADD' and node in before and node not in lit:
            continue
        new.setdefault(node, set()).add(_lit_key(r))
    _state["lit"] = (_selection(context), new)


def select_row(context, rows, index, mode, anchor=None):
    """Maya Outliner selection of row ``index``: 'REPLACE' (click), 'TOGGLE' (Ctrl), 'RANGE' (the rows from
    ``anchor`` to this one replace the selection: a drag over rows), 'RANGE_ADD' (those rows are added: a Shift
    click, which ranges from the nearest picked row; a Shift drag: ``drag_rows``). The pick order
    (``operators/pick_order``: the order of the picks, the last one leads) is brought up to date before and after,
    like after one of Blender's own Outliner clicks; the rows of an added range go to its end, from the anchor row
    to this one, like Maya (an object with two rows in the range: by its later row). The sets picked before stay
    picked through a Ctrl click and an added range, and the rows clicked or ranged over become the lit rows of
    their objects and joints (``row_lit``)."""
    from ..operators import pick_order, sets
    ranged = mode in ('RANGE', 'RANGE_ADD') and anchor is not None and 0 <= anchor < len(rows)
    step = 1 if not ranged or index >= anchor else -1
    span = [rows[i] for i in range(anchor, index + step, step)] if ranged else [rows[index]]
    shown, row = rows, rows[index]
    if any(_joint_member(r) for r in span):
        # a joint's member row under a set picks the joint, like the joint's own row
        rows = [r._replace(kind='JOINT', sub=r.label, top=False) if _joint_member(r) else r for r in rows]
    lit, before, picked_sets = dict(_lit_rows(context)), _selection(context), sets.picked(context)
    pick_order.ordered(context)
    try:
        # Ctrl on the unlit row of a picked object or joint lights it: the node stays picked
        if not (mode == 'TOGGLE' and _node(row) in before and not row_lit(context, row)):
            _select_row(context, rows, index, mode, anchor)
    finally:
        picked = pick_order.ordered(context)
        if mode == 'RANGE_ADD' and ranged and anchor != index:
            _range_last(context, rows, anchor, index, picked)
        if mode in ('RANGE_ADD', 'TOGGLE') and not any(r.kind == 'SET' for r in span):
            sets.repick(context, picked_sets)       # the sets picked before stay picked
        _light(context, shown, span, mode, lit, before)


def drag_rows(context, rows, pressed, index, mode, start=None):
    """A drag over rows from the row ``pressed`` to row ``index``, like Maya: 'RANGE' picks the rows dragged over in
    place of the selection, 'RANGE_ADD' (a Shift drag) adds them and takes none out when the drag comes back.
    ``start``: the row the Shift press ranged from (``press_row``). The rows from there to row ``index`` are then in
    list order at the end of the pick order, so the lowest of them leads; the rows a Shift drag has left come
    before them, in the order it left them."""
    from ..operators import pick_order
    select_row(context, rows, index, mode, anchor=pressed)
    ends = [start if start is not None and 0 <= start < len(rows) else pressed, index]
    picked = pick_order.ordered(context)
    span = []
    for r in rows[min(ends):max(ends) + 1]:
        ob = bpy.data.objects.get(r.ob) if r.kind in ('OBJECT', 'SHAPE', 'MEMBER', 'JOINT') else None
        if ob is not None and ob in picked:
            if ob in span:
                span.remove(ob)
            span.append(ob)
    if span:
        if context.mode == 'OBJECT':
            context.view_layer.objects.active = span[-1]
        pick_order.set_order(context, [ob for ob in picked if ob not in span] + span)


def _range_last(context, rows, anchor, index, picked):
    """Move the picked objects of the rows from ``anchor`` to ``index`` to the end of the pick order, in that
    direction (``picked``: the selection in pick order)."""
    from ..operators import pick_order
    step = 1 if index > anchor else -1
    span = []
    for i in range(anchor, index + step, step):
        ob = bpy.data.objects.get(rows[i].ob) if rows[i].kind in ('OBJECT', 'SHAPE', 'MEMBER', 'JOINT') else None
        if ob is not None and ob in picked:
            if ob in span:
                span.remove(ob)
            span.append(ob)
    if span:
        pick_order.set_order(context, [ob for ob in picked if ob not in span] + span)


def _range_with_sets(context, rows, index, mode, anchor):
    """A range that holds set rows, like Maya: every row shown from row ``anchor`` to row ``index`` is picked, a set
    row as the set itself (not its members), the object, member and joint rows as in a range without set rows. The
    sets picked before stay picked when the range adds; the sets of the range follow them, from the anchor's side.
    The rows of defaultLightSet and defaultObjectSet are passed over (the kit has no node to pick for them)."""
    from ..operators import sets
    step = 1 if index > anchor else -1
    span = [rows[i] for i in range(anchor, index + step, step)]
    keep = sets.picked(context) if mode == 'RANGE_ADD' else []
    nodes = [r for r in span if r.kind in ('OBJECT', 'SHAPE', 'MEMBER', 'JOINT')]
    if nodes:
        _select_row(context, nodes, len(nodes) - 1, mode, 0)
    elif mode == 'RANGE':
        deselect_all(context)
    ranged = [c for c in (sets.get(r.ob) for r in span if r.kind == 'SET') if c is not None]
    sets.repick(context, [c for c in keep if c not in ranged] + ranged)


def _select_row(context, rows, index, mode, anchor=None):
    from ..operators import sets
    row = rows[index]
    vl = context.view_layer
    kind = row.kind
    if mode in ('REPLACE', 'RANGE'):
        sets.unpick()       # the selection is replaced: the sets picked as nodes too
    if kind == 'CAMERA':
        _object_mode(context, mode == 'REPLACE')
        if mode == 'REPLACE':
            for o in context.selected_objects:
                _select(o, False)
        _state["camera"] = row.ob
        return
    _state["camera"] = ""
    ranged = mode in ('RANGE', 'RANGE_ADD') and anchor is not None and 0 <= anchor < len(rows)
    if ranged and anchor != index and any(
            r.kind in ('SET', 'DEFAULT_SET') for r in rows[min(anchor, index):max(anchor, index) + 1]):
        _range_with_sets(context, rows, index, mode, anchor)
        return
    if kind == 'DEFAULT_SET':
        _object_mode(context, mode == 'REPLACE')
        mem = [o for o in default_set_members(row.ob, context.scene) if sets._selectable(o)]
        if mode == 'REPLACE':
            for o in context.selected_objects:
                _select(o, False)
        for o in mem:
            _select(o, not o.select_get() if mode == 'TOGGLE' else True)
        if mem and mem[-1].select_get():
            vl.objects.active = mem[-1]
        return
    if kind == 'SET':
        # like Maya, the click picks the set node itself, not its members (Delete then deletes only the set)
        coll = sets.get(row.ob)
        if coll is not None:
            _object_mode(context, mode == 'REPLACE')
            sets.pick(context, coll, {'TOGGLE': 'TOGGLE', 'RANGE': 'ADD', 'RANGE_ADD': 'ADD'}.get(mode, 'REPLACE'))
        return
    if kind == 'MEMBER' and row.label != row.ob:        # a component member row (pCube1.vtx[0:3])
        coll, ob = sets.get(row.sub), bpy.data.objects.get(row.ob)
        if coll is not None and ob is not None:
            sets.select_members(context, coll, {'TOGGLE': 'TOGGLE', 'RANGE': 'ADD', 'RANGE_ADD': 'ADD'}.get(
                mode, 'REPLACE'), only=ob)
        return
    span = rows[min(anchor, index):max(anchor, index) + 1] if ranged else ()
    # a range over joints of one skeleton picks those joints; a range that also holds other rows picks objects (a
    # joint row then stands for its skeleton: Blender can't pick joints and objects together)
    joints_only = ranged and all(r.kind == 'JOINT' and r.ob == row.ob for r in span)
    if kind == 'JOINT' and (not ranged or joints_only):
        ob = bpy.data.objects.get(row.ob)
        if ob is None or ob.type != 'ARMATURE':
            return
        if mode == 'TOGGLE':
            from ..operators import joint_selection
            try:
                joint_selection.select(context, ob, row.sub, shift=True, ctrl=False)
            except (RuntimeError, KeyError):
                pass
            return
        if ranged:
            names = [r.sub for r in span if r.sub != row.sub]
            add = mode == 'RANGE_ADD'
            for name in names:
                add = _pick_joint(context, ob, name, add) or add
            _pick_joint(context, ob, row.sub, add)
            return
        _pick_joint(context, ob, row.sub, mode == 'RANGE_ADD')
        return
    if kind == 'SHAPE' or (ranged and any(r.kind == 'SHAPE' for r in span)):
        # a shape row picks the shape node, like select cameraShape1 (the script command's selection list rule:
        # cmds_misc.select_names); a range over a shape row picks each row's node
        _object_mode(context, mode in ('REPLACE', 'RANGE'))
        from ..command_line import cmds_misc
        names = [r.label if r.kind == 'SHAPE' else r.ob for r in (span or (row,))
                 if r.kind in ('OBJECT', 'SHAPE', 'MEMBER', 'JOINT') and bpy.data.objects.get(r.ob) is not None]
        flags = {'TOGGLE': {"tgl"}, 'RANGE_ADD': {"add"}}.get(mode, set())
        if names:
            cmds_misc.select_names(names, flags)
        return
    # OBJECT / MEMBER rows pick their object
    ob = bpy.data.objects.get(row.ob)
    if ob is None:
        return
    _object_mode(context, mode in ('REPLACE', 'RANGE'))
    from . import cb_nodes
    if mode in ('TOGGLE', 'RANGE_ADD') and not cb_nodes.in_kept_click() and cb_nodes.picked_nodes(context):
        # the nodes picked by name stay picked (select cameraShape1, then Ctrl+click on camera1 = [cameraShape1,
        # camera1]), like Maya
        cb_nodes.keep_through_click(context, lambda: _select_row(context, rows, index, mode, anchor))
        return
    hidden = unselectable(ob)
    if mode in ('REPLACE', 'RANGE'):
        cb_nodes.set_picked_nodes([])       # a click replaces the selection: the nodes picked by name too
    if mode == 'TOGGLE':
        if hidden:          # a hidden / locked row: picked / unpicked through the kept mark
            if is_picked(ob, visible_signature(context)):
                _drop_kept([ob])
            else:
                _keep_hidden(context, [ob], False)
                vl.objects.active = ob
            return
        kept = picked_unselectable(context)
        if _select(ob, not ob.select_get()) and ob.select_get():
            vl.objects.active = ob
        _keep_hidden(context, kept, False, again=kept)      # the visible selection changed: they stay picked
        return
    if ranged:
        if mode == 'RANGE':
            for o in context.selected_objects:
                _select(o, False)
        else:
            kept = picked_unselectable(context)
        picked_hidden = []
        for r in span:
            if r.kind in ('OBJECT', 'SHAPE', 'MEMBER', 'JOINT'):
                o = bpy.data.objects.get(r.ob)
                if o is None:
                    continue
                if unselectable(o):
                    picked_hidden.append(o)
                else:
                    _select(o)
        kept = kept if mode == 'RANGE_ADD' else []
        _keep_hidden(context, [o for o in kept if o not in picked_hidden] + picked_hidden, mode == 'RANGE',
                     again=[o for o in kept if o not in picked_hidden])
        if ob.select_get() or hidden:
            vl.objects.active = ob
        return
    if mode != 'RANGE_ADD':
        for o in context.selected_objects:
            if o != ob:
                _select(o, False)
    if hidden:
        _keep_hidden(context, [ob], mode != 'RANGE_ADD')
        vl.objects.active = ob
        return
    if mode != 'RANGE_ADD':
        _keep_hidden(context, (), True)
    if _select(ob):
        vl.objects.active = ob
