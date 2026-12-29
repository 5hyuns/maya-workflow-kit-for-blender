# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya DAG rules for a parent: what happens to a node's descendants.

Maya: a node is drawn only while it **and every ancestor** are visible —
hiding group1 (h, Ctrl+H, its Visibility channel, its display layer's V) hides pCube1 without touching pCube1's own
Visibility, and showing group1 again leaves a child that was hidden on its own hidden. Delete, Export Selection and
Isolate Select take the selected nodes with everything below them.

Blender: a parent's ``hide_viewport`` / ``hide_set`` never hides its children and
``object.delete`` leaves the children, unparented. So:

- ``sync``: an object whose ancestor is hidden (own Visibility = ``hide_viewport``, or its display layer's V; for an
  object under a joint also the joint's display layer, ``ui/layer_joints.py``) gets the view-layer flag
  (``hide_set``) marked ``MARK``; its own ``hide_viewport`` (Maya's Visibility channel) stays as it was. Objects the
  kit did not hide that way are never touched (a layer's or Blender's own ``hide_set`` stays, also when the parent
  comes back). A member of a display layer whose V is off stays hidden when the Outliner's eye shows it (Maya: the
  layer wins over the node, #792). A display layer's
  Template / Reference reaches every object below a member the same way (Maya: isTemplated / the drawing override
  are inherited): such objects are marked ``display_layers.INHERITED`` and drawn / locked like a member, the one
  nearest the root winning.
  Only a parent whose Visibility went off in the kit counts (``kit_hidden``: the Hide commands, the Channel Box, the
  Outliner, a script command; the object then carries ``VIS_OFF``). An object that is already hidden when a file
  made in Blender is opened, appended or linked, or when Maya mode is turned on, is left alone with everything below
  it: Blender files hide helper parents (a rig, a light group) whose children must stay visible.
  Run right after kit visibility edits, and from a depsgraph handler (only writes on change, so it settles). The
  handler walks the scene again only when an update can change what it reads (``_what_changed``): a click that
  selects or changes modes leaves it at a look at the update's few entries.
- ``hierarchy``: the selection with all descendants, for Delete (``allset.delete``), Export Selection
  (``selected_hierarchy``) and Isolate Select (``allset.isolate``).
"""

import bpy
from bpy.app.handlers import persistent

from .. import after_steps
from .. import depsgraph_filter
from .. import update_summary

MARK = "allset_hidden_by_parent"
# what ``MARK`` holds: shown before the parent rule hid it (shown again with the parent), or hidden with the eye
# already (stays hidden then)
BY_PARENT, BY_EYE = 1, 2
# a type filter of the panel Show menu hides only that node, never its children (ui/panel_state.SHOW_HIDDEN)
SHOW_FILTER = "allset_hidden_by_show"
# on an object whose Visibility went off in the kit: the parent rule hides what is below it (kept in the file)
VIS_OFF = "allset_visibility_off"
# session uids of the objects that were hidden already when the kit first saw them (a file read, Maya mode turned
# on) and carry no ``VIS_OFF``: hidden in Blender, so the parent rule leaves their children alone
_FOREIGN = set()


def note_hidden(ob):
    """The kit hid ``ob`` (a Hide command, a Visibility write): the parent rule applies below it from now on."""
    _FOREIGN.discard(ob.session_uid)
    if VIS_OFF not in ob:
        try:
            ob[VIS_OFF] = 1
        except (AttributeError, RuntimeError, TypeError):      # linked data can't be written
            return False
    return True


def kit_hidden(ob):
    """Is ``ob``'s Visibility off and was it turned off in the kit? An object found hidden by a file read or when
    Maya mode came on (``note_found``) is not; one that became hidden since then is, and gets ``VIS_OFF``."""
    if not ob.hide_viewport:
        return False
    if VIS_OFF in ob:
        return True
    if ob.session_uid in _FOREIGN:
        return False
    return note_hidden(ob)


def note_found(objects=None):
    """Remember the hidden objects of ``objects`` (default: every object of the file, starting over) that the kit
    did not hide as hidden in Blender. A hidden object with a child the parent rule already hid was hidden in an
    earlier version of the kit: it gets ``VIS_OFF``."""
    if objects is None:
        _FOREIGN.clear()
        objects = bpy.data.objects
    objects = [ob for ob in objects if ob.hide_viewport and VIS_OFF not in ob]
    if not objects:
        return
    ruled = {c.parent.session_uid for c in bpy.data.objects if c.parent is not None and MARK in c}
    for ob in objects:
        if ob.session_uid in ruled and note_hidden(ob):
            continue
        _FOREIGN.add(ob.session_uid)


def _below(ob, kids):
    """``Object.children_recursive`` of ``ob`` (depth first, children in ``bpy.data.objects`` order) from the
    parent -> children map ``kids``, without recursion (any depth)."""
    out, stack = [], [iter(kids.get(ob, ()))]
    while stack:
        child = next(stack[-1], None)
        if child is None:
            stack.pop()
            continue
        out.append(child)
        stack.append(iter(kids.get(child, ())))
    return out


def hierarchy(objects):
    """``objects`` plus everything below them, each once, parents first. The parent -> children map is read once for
    all of them (``Object.children_recursive`` reads every object of the file on each call)."""
    objects = list(objects)
    kids = {}
    if objects:
        for child in bpy.data.objects:
            if (parent := child.parent) is not None:
                kids.setdefault(parent, []).append(child)
    out, seen = [], set()
    for ob in objects:
        for o in (ob, *_below(ob, kids)):
            if o.session_uid not in seen:
                seen.add(o.session_uid)
                out.append(o)
    return out


def _layer_hidden(ob, scene):
    from ..ui import layer_editor
    coll = layer_editor.layer_of(ob, scene)
    return coll is not None and not coll.allset_layer.visible


def hidden_self(ob, scene, view_layer=None):
    """Maya: the node's own visibility off, or its display layer hidden (the node's drawOverride). Blender's own
    eye / H hide (``hide_set``) doesn't count: in Blender it never hides the children, and files made in Blender use
    it on helper objects (a hair surface mesh, a rig) whose children must stay visible. The kit's own Hide keys
    (also in the Outliner) set Visibility; a Visibility that was off already in a file made in Blender doesn't count
    either (``kit_hidden``)."""
    return bool(kit_hidden(ob) or _layer_hidden(ob, scene))


def hidden_by_ancestor(ob, scene, view_layer=None):
    from ..ui import layer_joints
    child, p = ob, ob.parent
    while p is not None:
        if hidden_self(p, scene, view_layer) or layer_joints.hidden_under(child):
            return True
        child, p = p, p.parent
    return False


class _Walk:
    """``hidden_by_ancestor`` / ``_layer_hidden`` for every object of one ``sync``: the display layers' members are
    read once and each object's answer is kept for the objects below it (a sync runs on every depsgraph update that
    isn't only motion, and walked every object's ancestors, listing the layers at each step)."""

    def __init__(self, scene):
        from ..ui import layer_editor, layer_joints
        self.hidden_under = layer_joints.hidden_under      # looked up once, not once per object
        self.first = {}                        # object name -> its display layer (the first that lists it)
        for coll in layer_editor.layers(scene):
            for o in coll.objects:
                self.first.setdefault(o.name, coll)
        self.memo = {}

    def layer_hidden(self, ob):
        coll = self.first.get(ob.name)
        return coll is not None and not coll.allset_layer.visible

    def by_ancestor(self, ob):
        hidden_under = self.hidden_under
        chain, got, o = [], False, ob
        while o.parent is not None:            # up to the root or to an object already answered
            known = self.memo.get(o.as_pointer())
            if known is not None:
                got = known
                break
            chain.append(o)
            o = o.parent
        for o in reversed(chain):              # then down: hidden above, or hidden by its parent / parent joint
            p = o.parent
            got = bool(got or (p.hide_viewport and kit_hidden(p)) or self.layer_hidden(p) or hidden_under(o))
            self.memo[o.as_pointer()] = got
        return got


def inherited_display(ob, scene, members=None):
    """TEMPLATE / REFERENCE that ``ob`` takes from a node above it: an ancestor object in such a display layer, or the
    joint it hangs from (``layer_joints.kind_under``); the one nearest the root wins. ``members`` = {object name:
    layer} (``display_layers.layer_of`` when None)."""
    from ..ui import layer_editor, layer_joints
    kind = None
    child, p = ob, ob.parent
    while p is not None:
        joint = layer_joints.kind_under(child)
        if joint is not None:
            kind = joint
        coll = members.get(p.name) if members is not None else layer_editor.layer_of(p, scene)
        own = coll.allset_layer.display_type if coll is not None else "NORMAL"
        if own != "NORMAL":
            kind = own
        child, p = p, p.parent
    return kind


def sync_display(scene, marked=None):
    """Template / Reference inherited from a layer above (``INHERITED``), only written on change. Returns the number
    of changes. ``marked``: the objects of ``scene`` that carry ``INHERITED`` (None: look at every object); while no
    layer is Template / Reference only they can change."""
    from ..ui import layer_editor, layer_joints
    ls = layer_editor.layers(scene)
    active = any(c.allset_layer.display_type != "NORMAL" for c in ls)
    members = {o.name: c for c in ls for o in c.objects} if active else {}
    changed, skeletons = 0, False
    for ob in (scene.objects if active or marked is None else marked):
        mark = ob.get(layer_editor.INHERITED)
        if not active and mark is None:
            continue
        kind = inherited_display(ob, scene, members) if active else None
        if kind != mark:
            if kind is None:
                del ob[layer_editor.INHERITED]
            else:
                ob[layer_editor.INHERITED] = kind
            coll = members.get(ob.name)
            own = coll.allset_layer.display_type if coll is not None else "NORMAL"
            layer_editor.apply_display(ob, kind or (None if own == "NORMAL" else own))
            changed += 1
            skeletons = skeletons or ob.type == 'ARMATURE'
    if skeletons:
        layer_joints.bump()        # the joints of a skeleton below a Template / Reference node take it too
    return changed


def sync(scene=None, view_layer=None):
    """Hide / show descendants of hidden nodes (view-layer flag + ``MARK``), then the inherited Template / Reference
    (``sync_display``). Returns the number of changes."""
    scene = scene or bpy.context.scene
    if scene is None:
        return 0
    view_layer = view_layer or bpy.context.view_layer
    if view_layer is None:
        return 0
    key = (scene.as_pointer(), view_layer.as_pointer())
    _SEEN.pop(key, None)              # a sync that stops half way leaves nothing to skip by
    rev = _joint_rev()                # the joint layer states this walk reads
    from ..ui import layer_editor
    inherited_key = layer_editor.INHERITED
    changed = 0
    walk = _Walk(scene)
    parents, held, inherited = {}, [], []
    for ob in scene.objects:
        if inherited_key in ob:
            inherited.append(ob)
        if not ob.hide_viewport:      # shown: the next time its Visibility goes off, the kit did it
            if _FOREIGN:
                _FOREIGN.discard(ob.session_uid)
            if VIS_OFF in ob:
                del ob[VIS_OFF]
        p = ob.parent
        if p is None:                 # a root: nothing above it can hide it
            by_layer = walk.layer_hidden(ob)
            if MARK not in ob and not by_layer:
                continue
            by_parent = False
        else:
            parents[ob.as_pointer()] = (p.as_pointer(), ob.parent_type, ob.parent_bone, ob.name)
            by_parent = walk.by_ancestor(ob)
            by_layer = walk.layer_hidden(ob)
            if not by_parent and MARK not in ob and not by_layer:
                continue
        mark = ob.get(MARK)
        try:
            off = ob.hide_get(view_layer=view_layer)
            want = by_parent or by_layer or (mark == BY_EYE and off)
            if by_layer and not off:
                layer_editor.note_shown(ob, view_layer)
            if off != want:
                ob.hide_set(want, view_layer=view_layer)
                changed += 1
        except RuntimeError:          # not in this view layer
            continue
        if by_parent or by_layer:
            held.append((ob.name, ob.session_uid))
        if by_parent:
            if mark is None:
                ob[MARK] = BY_EYE if off and not by_layer else BY_PARENT
            elif mark == BY_EYE and not off:       # shown since with the eye (or the Show menu): comes back
                ob[MARK] = BY_PARENT
        elif mark is not None:
            del ob[MARK]
    changed += sync_display(scene, inherited)
    if len(_SEEN) > 16:
        _SEEN.clear()
    _SEEN[key] = (rev, parents, held)
    return changed


# --- the handler: walk again only when an update can change the answer ---------------------------------------------
# What a sync reads and the depsgraph update each edit of it makes (Blender 5.2, ``depsgraph_filter``):
# - an object's parent (pointer, type, bone) or a child's name: the object's own entry (Python, Ctrl+P, Alt+P,
#   rename);
# - an object's own Visibility (``hide_viewport``), a link / unlink / add / delete, a display layer's members:
#   Collection entries;
# - a display layer's Visible / Template / Reference: the layer's update calls ``sync`` itself;
# - a joint's display layer or Visibility, a renamed or re-parented joint (objects under joints): ``layer_joints``
#   bumps its revision (its handler runs first);
# - Blender's eye / H (``hide_set``) on an object the parent rule hides: the Scene alone.
# A selection, an active object, a mode switch, a joint selection, a custom property, a material, a key are none of
# these: their updates hold the Scene, the objects with the same parents, and other data. Undo, redo and a file load
# start over.

_SEEN = {}          # (scene, view layer) pointers -> (joint revision, {child pointer: parent facts},
#                     [(name, session uid) of the objects a parent or their display layer keeps hidden])
_FULL, _MARKED = "FULL", "MARKED"
_FEW_MARKED = 4     # up to this many marked objects are found by name; more: one pass over the scene


def _joint_rev():
    from ..ui import layer_joints
    rev = getattr(layer_joints, "_REV", None)
    return rev[0] if rev else None


def _what_changed(scene, view_layer, depsgraph, me=None):
    """``_FULL``: walk the scene again; ``_MARKED``: only the objects the last walk hid (Blender's eye / H may have
    shown one); None: nothing a sync reads changed. Reads only the update's entries (those handler ``me``
    shares, ``update_summary``)."""
    if depsgraph is None or scene is None or view_layer is None:
        return _FULL
    seen = _SEEN.get((scene.as_pointer(), view_layer.as_pointer()))
    if seen is None:
        return _FULL
    rev, parents, _marked = seen
    if rev is None or rev != _joint_rev():
        return _FULL
    scene_entry = False
    for u in (depsgraph.updates if me is None else update_summary.updates(depsgraph, me)):
        id_ = u.id
        if isinstance(id_, bpy.types.Object):
            ob = id_.original
            p = ob.parent
            facts = 0 if p is None else (p.as_pointer(), ob.parent_type, ob.parent_bone, ob.name)
            if parents.get(ob.as_pointer(), 0) != facts:
                return _FULL
        elif isinstance(id_, bpy.types.Collection):
            return _FULL
        elif isinstance(id_, bpy.types.Scene):
            scene_entry = True
    return _MARKED if scene_entry else None


def _keep_marked_hidden(scene, view_layer):
    """Hide again what the last sync kept hidden (under a hidden node, in a display layer with V off) and was shown
    since (only ``hide_set`` changed: a Scene-only update). Returns the number of changes."""
    seen = _SEEN.get((scene.as_pointer(), view_layer.as_pointer()))
    if seen is None or not seen[2]:
        return 0
    from ..ui import layer_editor
    marked = seen[2]
    found = None
    if len(marked) <= _FEW_MARKED:
        found = [bpy.data.objects.get(name) for name, _uid in marked]
        if any(ob is None or ob.session_uid != uid for ob, (_name, uid) in zip(found, marked)):
            found = None              # renamed, or a linked object of the same name: look at every object instead
    if found is None:
        uids = {uid for _name, uid in marked}
        found = (ob for ob in scene.objects if ob.session_uid in uids)
    changed = 0
    for ob in found:
        if ob is None:
            continue
        try:
            if not ob.hide_get(view_layer=view_layer):
                by_layer = _layer_hidden(ob, scene)
                if MARK not in ob and not by_layer:
                    continue
                update_summary.wrote()
                if by_layer:
                    layer_editor.note_shown(ob, view_layer)
                ob.hide_set(True, view_layer=view_layer)
                if ob.get(MARK) == BY_EYE:
                    ob[MARK] = BY_PARENT      # the eye shows it: it comes back with its parent
                changed += 1
        except RuntimeError:          # not in this view layer
            continue
    return changed


_busy = []


@persistent
def _on_depsgraph(scene, _depsgraph=None):
    # #191: visibility only changes with a hide, a parent change or a new / removed node — never with a
    # move or a mesh edit; a sync walks every object's ancestors, so it runs only when the update can change them
    if _busy or depsgraph_filter.only_motion(_depsgraph, _on_depsgraph):
        return
    _busy.append(True)
    try:
        view_layer = bpy.context.view_layer
        try:
            what = _what_changed(scene, view_layer, _depsgraph, _on_depsgraph)
        except (AttributeError, ReferenceError, RuntimeError, TypeError):
            what = _FULL
        if what == _FULL:
            update_summary.wrote()
            sync(scene)
        elif what == _MARKED:
            _keep_marked_hidden(scene, view_layer)
    except Exception:          # never break the depsgraph update
        pass
    finally:
        _busy.clear()


@persistent
def _on_undo(*_args):
    _SEEN.clear()               # objects, parents and marks are the undone step's: the next update walks again


@persistent
def _on_import(lapp_context, *_args):
    """Append / Link: the objects that arrive hidden were hidden in their own file."""
    try:
        note_found([item.id for item in lapp_context.import_items if isinstance(item.id, bpy.types.Object)])
    except (AttributeError, ReferenceError, RuntimeError, TypeError):
        pass


@persistent
def _on_load(*_args):
    _SEEN.clear()
    note_found()
    for scene in bpy.data.scenes:
        for vl in scene.view_layers:
            try:
                sync(scene, vl)
            except Exception:
                pass


# --- the picked nodes, hidden ones too ----------------------------------------------------------------------------
# A hidden node stays selected in Maya and commands work on it. Blender can't select a hidden object: the kit's
# Outliner and h (Toggle Visibility) remember it as picked (ui/outliner_tree_select.py). Delete, Cut, Duplicate, Group,
# Parent and Show Selected Objects ask here.

def hidden_picks(context):
    """The picked objects Blender can't select (hidden, or selection-locked). None of them counts once something else
    was picked since: the active object is then an object that is neither one of them nor selected."""
    from ..ui import outliner_tree_select as rows
    from .visibility import KEPT
    active = context.view_layer.objects.active
    if active is None:
        return []
    active_selected = active.select_get()
    if not active_selected and not rows.unselectable(active):
        return []
    selected = set(context.view_layer.objects.selected)
    # (a file from an early version of the kit marks what h hid without saying with which selection: not a pick)
    obs = [ob for ob in rows.picked_objects(context) if ob not in selected and isinstance(ob.get(KEPT, ""), str)]
    return obs if active_selected or active in obs else []


def drop_hidden_picks(context):
    """A plain click or marquee in the view and Select All / Deselect All replace the whole selection: the hidden
    objects and the nodes picked by name (select ffd1, a click on a node's name in the Channel Box INPUTS) are no
    longer picked, like Maya (a click on empty space after select ffd1 selects nothing)."""
    from ..ui import cb_nodes
    cb_nodes.set_picked_nodes([])
    if hidden_picks(context):
        from ..ui import outliner_tree_select as rows
        rows._keep_hidden(context, (), True)


def picked(context):
    """Every picked object in Object Mode: the selection (with the groups a 3D View hides by its Locators filter) and
    the hidden ones; the active object last when it is a hidden one."""
    from .group import selected_objects
    obs, hidden = selected_objects(context), hidden_picks(context)
    active = context.view_layer.objects.active
    if active in hidden:
        hidden.remove(active)
        hidden.append(active)
        return obs + hidden
    return hidden + obs


def picked_in_order(context):
    """``picked`` in pick order, the first pick first (``pick_order``). Like Maya, a hidden one has its place among
    the others: where it was picked (``pick_order.with_hidden``). One whose place is not known (the kit keeps the
    places in memory until a file is loaded or an Undo or Redo) stays where ``picked`` puts it: first, or last when
    the lead is one of them."""
    from . import pick_order
    from ..ui import outliner_tree_select as rows
    obs = picked(context)
    place = {ob: i for i, ob in enumerate(pick_order.ordered(context))}
    hidden = [ob for ob in obs if ob not in place]
    if hidden:
        shown = sorted((ob for ob in obs if ob in place), key=place.get)
        merged, unknown = pick_order.with_hidden(context, shown, hidden, rows.visible_signature(context))
        if not unknown:
            return merged
        if len(unknown) < len(hidden):      # some places known: those among the shown ones, the others as below
            return merged + unknown if context.view_layer.objects.active in unknown else unknown + merged
    shown = iter(sorted((ob for ob in obs if ob in place), key=place.get))
    return [next(shown) if ob in place else ob for ob in obs]


def set_picked(context, objects):
    """Pick exactly ``objects`` (first pick first), the last one the lead; the hidden ones stay hidden and count as
    picked, each at its place in that order."""
    from ..ui import outliner_tree_select as rows
    view_layer = context.view_layer
    for ob in list(view_layer.objects.selected):     # also a group the Locators filter hides
        if ob is not None:                           # None right after objects were removed
            ob.select_set(False)
    hidden = []
    for ob in objects:
        try:
            ob.select_set(True)
        except RuntimeError:
            pass
        if ob.hide_viewport or not ob.select_get():
            hidden.append(ob)
    if objects:
        view_layer.objects.active = objects[-1]
    rows._keep_hidden(context, hidden, True, order=objects)


def set_visibility(context, ob, hidden):
    """Write object ``ob``'s Visibility (``hide_viewport``; the Channel Box, the script command setAttr and every
    entry that writes a value through ``cb_values.set_value``). Blender drops a hidden object from its selection and
    does not select it again when it is shown; like Maya the selection stays as it was: a picked object stays picked
    while hidden (``hidden_picks``) and when shown again. The one rule for an object's Visibility write."""
    if ob.hide_viewport == hidden:
        if hidden:
            note_hidden(ob)         # hidden already in a file made in Blender: now the kit's Visibility off
        return
    view_layer = getattr(context, "view_layer", None)
    before = picked_in_order(context) if view_layer is not None and context.mode == 'OBJECT' else []
    active = view_layer.objects.active if view_layer is not None else None
    ob.hide_viewport = hidden
    if hidden:
        note_hidden(ob)
    if ob not in before or active not in before:
        return
    view_layer.update()             # the selection Blender keeps after the write (a hidden object is dropped)
    set_picked(context, [o for o in before if o != active] + [active])


# --- Select Hierarchy ------------------------------------------------------------------------------------------

def select_hierarchy(context, objects, add=True):
    """Maya select -hierarchy: ``objects`` and everything below them, hidden ones too. ``add`` (Select > Hierarchy)
    keeps the other picks; without it (select -hi, the marking menu) they become the selection."""
    below = hierarchy(objects)
    keep = [o for o in picked(context) if o not in below] if add else []
    set_picked(context, keep + below)
    return below


def select_joint_hierarchy(context):
    """Select > Hierarchy on joints: the picked joints and every joint below them; the other picks stay."""
    from . import joint_selection, joints
    out = 0
    for ob in list(context.objects_in_mode or [context.object]):
        if ob is None or ob.type != 'ARMATURE':
            continue
        have = joints.selected_joint_names(ob)
        below = [c.name for n in have for c in ob.pose.bones[n].children_recursive]
        below = [n for n in dict.fromkeys(below) if n not in have]
        if below:
            joint_selection.select_many(context, ob, below, shift=True, ctrl=True)     # added, like a Shift+Ctrl pick
            out += len(below)
    return out


class ALLSET_OT_select_hierarchy(bpy.types.Operator):
    """Select the selected objects and everything below them, keeping the selection (Maya Select > Hierarchy)"""
    bl_idname = "allset.select_hierarchy"
    bl_label = "Hierarchy"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.view_layer is not None and context.mode in ('OBJECT', 'POSE')

    def execute(self, context):
        if context.mode == 'POSE':
            select_joint_hierarchy(context)
        else:
            select_hierarchy(context, picked(context))
        return {'FINISHED'}


# --- Delete / Export Selection / Isolate with the hierarchy -----------------------------------------------------

def delete_objects(op, context, objects):
    """The Delete command on ``objects`` and everything below them; ``op`` reports the nodes Maya refuses to delete."""
    from . import startup_cameras
    from ..ui import outliner_tree_select as rows
    for ob in objects:
        if startup_cameras.is_startup(ob):
            op.report({'WARNING'}, f"Non-deletable node '{ob.name}' cannot be deleted.")
    had_hidden = bool(hidden_picks(context))
    n = delete_hierarchy(context, objects)
    if had_hidden:          # the names left behind must not stand for later objects
        context.view_layer.update()         # the view layer still lists the deleted objects (as None) until then
        rows._keep_hidden(context, (), True)
    return n


def delete_hierarchy(context, objects):
    """Maya delete of transforms: the nodes and every descendant, with their now unused data. Returns the count."""
    from . import constrain_199, startup_cameras
    # Maya refuses to delete its startup cameras ("Non-deletable node 'persp' cannot be deleted.")
    obs = [ob for ob in hierarchy(objects) if not startup_cameras.is_startup(ob)]
    from . import distance_tool
    obs += distance_tool.dimensions_of(obs)  # a deleted locator takes its distance dimensions with it, like Maya
    # Maya's normal / tangent constraint node is a child of the constrained object: its kit helper empty goes too
    # (#109; the helper has no parent — constrain_199.update clears it — so hierarchy() misses it)
    helpers = [h for h in constrain_199.helpers_owned_by(obs) if h not in obs]
    from . import ik_rp
    poles = ik_rp.helpers_of(obs)          # a kit RP handle's pole helper goes with the handle
    from . import spline_twist
    spline_twist.release(obs)              # a kit Spline IK handle takes its twist drivers and constraint
    from . import sweep_mesh
    sweep_mesh.release(context, obs)       # a deleted curve leaves its sweeps as plain meshes, like Maya
    datas = {ob.data for ob in obs if ob.data is not None}
    inputs = bool_inputs_of(obs)           # a Boolean result's hidden inputs go with it, like Maya
    from . import history
    history.release_handles(context.scene, obs)     # a deformer's handle / lattice takes the deformer with it
    from . import sets
    gone = set(obs)
    # like Maya, a set whose members all go is deleted with them
    emptied = [c for c in sets.all_sets() if sets.has_members(c)
               and not [m for m in list(c.objects) + sets.part_objects(c) if m not in gone]
               and not sets.joint_members(c)]
    n = len(obs)
    for ob in reversed(obs):              # children first
        bpy.data.objects.remove(ob, do_unlink=True)
    for coll in emptied:
        sets.delete(coll)
    drop_bool_inputs(inputs)
    constrain_199.remove_helpers(helpers)
    ik_rp.drop_orphan_rotations()          # its 3+ bone chain's Copy Rotations and bone helpers too
    for h in poles:
        try:
            bpy.data.objects.remove(h, do_unlink=True)
        except ReferenceError:
            pass
    for data in datas:
        try:
            if data.users == 0:
                getattr(bpy.data, _DATA_COLLECTION.get(type(data).__name__, ""), None).remove(data)
        except (AttributeError, ReferenceError, RuntimeError):
            pass
    return n


def delete_joints(context, picks):
    """Maya delete of joints, for every entry (Edit > Delete, the Delete key, the script command delete): each joint
    in ``picks`` [(skeleton, joint name)] goes with the joints below it and the objects parented under any of them
    (nothing is re-parented), in every skeleton at once. Each skeleton keeps its mode and the other picks stay, so
    deleting what was picked leaves nothing picked. Returns the number of joints deleted."""
    from .joints import with_descendants
    by_arm = {}
    for arm, name in picks:
        if name and arm is not None and arm.type == 'ARMATURE':
            by_arm.setdefault(arm, []).append(name)
    if not by_arm:
        return 0
    vl = context.view_layer
    active = vl.objects.active
    selected = [o for o in vl.objects if o is not None and o.select_get()]
    modes = {arm: arm.mode for arm in by_arm}
    for ob in [active, *by_arm]:
        if ob is not None and ob.mode != 'OBJECT':
            with context.temp_override(active_object=ob, object=ob):
                bpy.ops.object.mode_set(mode='OBJECT')
    gone = {}
    for arm, names in by_arm.items():
        for o in vl.objects:
            if o is not None and o.select_get():
                o.select_set(False)
        try:
            arm.select_set(True)
        except RuntimeError:          # hidden / not in the view layer
            pass
        vl.objects.active = arm
        with context.temp_override(active_object=arm, object=arm):
            bpy.ops.object.mode_set(mode='EDIT')
            ebs = arm.data.edit_bones
            gone[arm] = set(with_descendants(ebs, names))
            for name in gone[arm]:
                ebs.remove(ebs[name])
            bpy.ops.object.mode_set(mode='OBJECT')
    below = [o for o in context.scene.objects
             if o.parent in gone and o.parent_type == 'BONE' and o.parent_bone in gone[o.parent]]
    if below:
        delete_hierarchy(context, below)
    _reselect(vl, selected)
    for arm, mode in modes.items():     # selected skeletons enter the mode together, like they left it
        if mode != 'OBJECT' and arm.mode != mode:
            vl.objects.active = arm
            with context.temp_override(active_object=arm, object=arm):
                bpy.ops.object.mode_set(mode=mode)
    _reselect(vl, selected)
    try:
        vl.objects.active = active if active is None or active.name in bpy.data.objects else None
    except ReferenceError:
        vl.objects.active = None
    return sum(len(g) for g in gone.values())


def _reselect(view_layer, objects):
    for o in view_layer.objects:
        if o is not None:
            o.select_set(False)
    for o in objects:
        try:
            o.select_set(True)
        except (RuntimeError, ReferenceError):        # deleted with a joint above it
            pass


_DATA_COLLECTION = {"Mesh": "meshes", "Curve": "curves", "SurfaceCurve": "curves", "TextCurve": "curves",
                    "Lattice": "lattices", "Armature": "armatures", "Camera": "cameras", "Light": "lights",
                    "SpotLight": "lights", "PointLight": "lights", "SunLight": "lights", "AreaLight": "lights",
                    "MetaBall": "metaballs", "GreasePencil": "grease_pencils"}


class selected_hierarchy:
    """``with selected_hierarchy(context):`` the descendants of the selection are selected too (Maya Export
    Selection), and the selection is put back afterwards."""

    def __init__(self, context):
        self.context = context
        self.added = []

    def __enter__(self):
        sel = list(self.context.selected_objects)
        for ob in hierarchy(sel):
            if not ob.select_get():
                try:
                    ob.select_set(True)
                    self.added.append(ob)
                except RuntimeError:      # hidden / not in the view layer
                    pass
        return self

    def __exit__(self, *_exc):
        for ob in self.added:
            try:
                ob.select_set(False)
            except (RuntimeError, ReferenceError):
                pass
        return False


def bool_inputs_of(objects):
    """The kit Boolean inputs (history) that ``objects`` keep and that are not among them."""
    from . import mesh_maya
    keep = {ob.session_uid for ob in objects}
    return [i for ob in objects for i in mesh_maya.bool_inputs(ob) if i.session_uid not in keep]


def drop_bool_inputs(inputs):
    """Delete Boolean inputs whose result is gone (with the inputs they keep themselves); an input another
    object still uses stays."""
    from . import mesh_maya
    for ob in inputs:
        try:
            if ob.name not in bpy.data.objects or mesh_maya.bool_users(ob):
                continue
        except ReferenceError:            # already removed with an earlier input
            continue
        mesh_maya.delete_bool_input(ob)


class ALLSET_OT_delete(after_steps.RowEntry, bpy.types.Operator):
    """Delete the selected objects and everything below them (Maya Edit > Delete)"""
    bl_idname = "allset.delete"
    bl_label = "Delete"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        from . import picked_nodes, sets
        return (picked_nodes.skeleton(context) is not None
                or (context.mode == 'OBJECT' and bool(context.selected_objects or hidden_picks(context)
                                                      or sets.picked(context))))

    def execute(self, context):
        from . import picked_nodes, sets
        if picked_nodes.skeleton(context) is not None:
            return ALLSET_OT_delete_joints.execute(self, context)     # joints picked: what the Delete key does there
        obs = picked(context)
        if not obs:
            # a set picked as a node (its Outliner row): like Maya only the set goes, its members stay
            for coll in sets.picked(context):
                sets.delete(coll)
            sets.unpick()
            return {'FINISHED'}
        delete_objects(self, context, obs)
        return {'FINISHED'}


class ALLSET_OT_delete_joints(bpy.types.Operator):
    """Delete the picked joints and the joints below them (Maya Edit > Delete with joints selected)"""
    bl_idname = "allset.delete_joints"
    bl_label = "Delete"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        ob = context.view_layer.objects.active if context.view_layer else None
        return ob is not None and ob.type == 'ARMATURE' and context.mode in {'POSE', 'EDIT_ARMATURE'}

    def execute(self, context):
        from . import picked_nodes
        return {'FINISHED'} if delete_joints(context, picked_nodes.joints(context)) else {'CANCELLED'}


def _isolate_nothing(context):
    """Isolate Select with nothing selected: an empty view (Maya). Blender's local view needs a selected object, so
    one visible object enters it and is taken out of it again; the view stays local and shows nothing."""
    space = context.space_data
    ob = next((o for o in context.visible_objects), None)
    if ob is None:
        return {'CANCELLED'}
    ob.select_set(True)
    try:
        result = bpy.ops.view3d.localview(frame_selected=False)
    finally:
        ob.select_set(False)
    if 'FINISHED' in result and space.local_view is not None:
        ob.local_view_set(space, False)
    return result


class ALLSET_OT_isolate(bpy.types.Operator):
    """Isolate Select: show only the selected objects and everything below them, or only the faces of the selected
    components (Maya Ctrl+1); again = back"""
    bl_idname = "allset.isolate"
    bl_label = "Isolate Select"
    bl_options = {'REGISTER'}

    @classmethod
    def poll(cls, context):
        return context.space_data is not None and context.space_data.type == 'VIEW_3D'

    def execute(self, context):
        from . import isolate_parts
        space = context.space_data
        if space.local_view is not None:
            isolate_parts.stop([n for n in isolate_parts.active()
                                if n in bpy.data.objects and isolate_parts.in_view(bpy.data.objects[n], space)])
            return bpy.ops.view3d.localview(frame_selected=False)
        if context.mode == 'OBJECT' and not context.selected_objects:
            return _isolate_nothing(context)
        with selected_hierarchy(context):
            result = bpy.ops.view3d.localview(frame_selected=False)
        if 'FINISHED' in result and context.mode == 'EDIT_MESH' and space.local_view is not None:
            isolate_parts.start(context, space)     # components selected: only their faces (Maya)
        return result


class ALLSET_OT_outliner_delete(bpy.types.Operator):
    """Delete the selected objects and everything below them (Maya Edit > Delete)"""
    bl_idname = "allset.outliner_delete"
    bl_label = "Delete"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.space_data is not None and context.space_data.type == 'OUTLINER'

    def execute(self, context):
        ids = list(getattr(context, "selected_ids", ()) or ())
        picked = [i for i in ids if isinstance(i, bpy.types.Object)]
        if picked:      # objects: the Delete command's own rules (startup cameras, helpers, Boolean inputs, ...)
            delete_objects(self, context, picked)
        if any(not isinstance(i, bpy.types.Object) for i in ids):   # collections and other rows: Blender's delete
            if 'FINISHED' in bpy.ops.outliner.delete(hierarchy=True):
                return {'FINISHED'}
        return {'FINISHED'} if picked else {'CANCELLED'}


classes = (ALLSET_OT_select_hierarchy, ALLSET_OT_delete, ALLSET_OT_delete_joints, ALLSET_OT_outliner_delete, ALLSET_OT_isolate)


def _handlers():
    h = bpy.app.handlers
    return ((h.depsgraph_update_post, _on_depsgraph), (h.load_post, _on_load), (h.undo_post, _on_undo),
            (h.redo_post, _on_undo), (h.blend_import_post, _on_import))


def register_handlers():
    _SEEN.clear()                   # while the handlers were off nothing was followed
    try:
        note_found()                # what is hidden now was not hidden in the kit (unless it says so)
    except (AttributeError, RuntimeError):      # no file data yet (the add-on is being enabled at start-up)
        pass
    for lst, fn in _handlers():
        if fn not in lst:
            lst.append(fn)


def release_all():
    """Disable: show again what only the kit's parent rule hid and give inherited Template / Reference objects their
    own display (the objects' own flags stay)."""
    from ..ui import layer_editor
    for scene in bpy.data.scenes:
        for ob in scene.objects:
            if layer_editor.INHERITED in ob:
                del ob[layer_editor.INHERITED]
                try:
                    layer_editor.apply_display(ob, layer_editor.display_kind(ob, scene))
                except (AttributeError, ReferenceError):       # the layer settings are gone already
                    layer_editor._restore_display(ob)
            if MARK not in ob:
                continue
            for vl in scene.view_layers:
                try:
                    if ob[MARK] != BY_EYE and not _layer_hidden(ob, scene):
                        ob.hide_set(False, view_layer=vl)
                except RuntimeError:
                    pass
            del ob[MARK]


def unregister_handlers():
    for lst, fn in _handlers():
        if fn in lst:
            lst.remove(fn)
    _SEEN.clear()
    _FOREIGN.clear()
    try:
        release_all()
    except Exception:          # restricted context while Blender quits
        pass
