# SPDX-License-Identifier: GPL-3.0-or-later
"""Display layer data on collections: the excluded "Display Layers" collection and its layers (``layers``,
``display_order``, ``new_layer``, ``delete_layer``), objects and joints as members (``add_nodes``, ``remove_nodes``,
``layer_of``, ``selected_nodes``), the V / T / R override on members that never changes their own settings
(``apply_layer``, ``apply_display``, ``OWN``, ``INHERITED``) and the Playback (P) handlers. UI: ``layer_editor``.
"""

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, EnumProperty, IntProperty

from .. import compat
from . import layer_joints
from ..operators import naming

ROOT_NAME = "Display Layers"
TYPES = (("NORMAL", "Normal", "Selectable, normal display"),
         ("TEMPLATE", "Template", "Unselectable, wireframe (Maya T)"),
         ("REFERENCE", "Reference", "Unselectable (Maya R)"))
TYPE_LETTER = {"NORMAL": " ", "TEMPLATE": "T", "REFERENCE": "R"}


def _update(self, context):
    coll = self.id_data
    if self.is_layer:
        apply_layer(coll)


class ALLSET_PG_layer(bpy.types.PropertyGroup):
    is_layer: BoolProperty(options={'HIDDEN'})
    visible: BoolProperty(name="Visible", default=True, update=_update,
                          description="Show the layer's objects (Maya V)")
    playback: BoolProperty(name="Playback", default=True, update=_update,
                           description="Show the layer's objects during playback (Maya P)")
    display_type: EnumProperty(name="Display Type", items=TYPES, default="NORMAL", update=_update)
    # list position: Maya lists the newest layer on top and Move Up / Down reorders (Maya Layer Editor)
    order: IntProperty(options={'HIDDEN'})
    # the members carry ``HID`` (files from before #792 don't: there V on shows every member)
    noted: BoolProperty(options={'HIDDEN'})


# --- data helpers -------------------------------------------------------------------------------

def root(scene, create=False):
    coll = scene.collection.children.get(ROOT_NAME)
    if coll is None and create:
        coll = bpy.data.collections.new(ROOT_NAME)
        scene.collection.children.link(coll)
        for vl in scene.view_layers:
            lc = vl.layer_collection.children.get(coll.name)
            if lc is not None:
                lc.exclude = True
    return coll


def layers(scene):
    r = root(scene)
    return [c for c in r.children if c.allset_layer.is_layer] if r else []


def display_order(scene):
    """Layers top to bottom as Maya lists them: highest ``order`` (newest) first."""
    ls = layers(scene)
    return sorted(ls, key=lambda c: (-c.allset_layer.order, -ls.index(c)))


def move_layer(scene, coll, delta):
    """Move ``coll`` ``delta`` rows down the list (-1 = up)."""
    seq = display_order(scene)
    i = seq.index(coll)
    j = max(0, min(len(seq) - 1, i + delta))
    if i == j:
        return False
    seq.insert(j, seq.pop(i))
    for n, c in enumerate(reversed(seq)):
        c.allset_layer.order = n + 1
    return True


def layer_of(ob, scene):
    for coll in layers(scene):
        if ob.name in coll.objects:
            return coll
    return None


def next_layer_name():
    """Maya ``layer<N>``: one past the highest, gaps not filled."""
    return f"layer{naming.next_number('layer', {c.name for c in bpy.data.collections})}"


OWN = "allset_layer_own"   # the member's own display_type / hide_select while a layer overrides them
HID = "allset_layer_hid"   # view layers (names, one per line) where a layer's V off hid the member: V on shows only those
INHERITED = "allset_layer_inherited"   # TEMPLATE / REFERENCE an object takes from a layer above it


def _layer_hide(ob, hidden, legacy=False):
    """The layer's V / P: the view-layer flag, never the object's own visibility (hide_viewport). A member hidden with
    the Outliner's eye before V went off stays hidden when V comes back (``HID``, #792). ``legacy``: V went off before
    the kit noted that, every hidden member counts as hidden by the layer."""
    from ..operators import dag
    noted = ob.get(HID)
    if not hidden and noted is None and not legacy:
        return                             # no layer hid it: what hides it is the user's eye
    mine = set(noted.split("\n")) if noted else set()
    for vl in bpy.context.scene.view_layers if bpy.context.scene else ():
        try:
            off = ob.hide_get(view_layer=vl)
            if hidden:
                # a node the parent rule hid isn't hidden by the eye
                if not off or (noted is None and (legacy or ob.get(dag.MARK) == dag.BY_PARENT)):
                    mine.add(vl.name)
                if not off:
                    ob.hide_set(True, view_layer=vl)
            elif off and (vl.name in mine or noted is None):
                ob.hide_set(False, view_layer=vl)
        except RuntimeError:   # not in this view layer
            pass
    if hidden:
        value = "\n".join(sorted(mine))
        if noted != value:
            ob[HID] = value
    elif noted is not None:
        del ob[HID]


def note_shown(ob, view_layer):
    """The eye was clicked on a member its layer keeps hidden: it shows again when V comes back."""
    noted = ob.get(HID)
    if noted is None or view_layer.name not in noted.split("\n"):
        ob[HID] = "\n".join(sorted({*(noted.split("\n") if noted else ()), view_layer.name}))


def _legacy(coll):
    """``coll``'s V was switched by a kit that didn't note what it hid."""
    st = coll.allset_layer
    return not st.noted and st.is_property_set("visible")


def _override_display(ob, display_type, unselectable):
    if OWN not in ob:
        ob[OWN] = {"display_type": ob.display_type, "hide_select": bool(ob.hide_select)}
    if ob.display_type != display_type:
        ob.display_type = display_type
    if ob.hide_select != unselectable:
        ob.hide_select = unselectable


def own_display(ob, key):
    """The object's own ``display_type`` / ``hide_select`` (its Template, Maya's template attribute), also while a
    Template / Reference layer overrides it: a layer never changes it, like Maya."""
    own = ob.get(OWN)
    return own.get(key, getattr(ob, key)) if own is not None else getattr(ob, key)


def set_own_display(ob, **values):
    """Write the object's own ``display_type`` / ``hide_select`` (the one owner, Display > Object Display and the
    layers): while its layer overrides the display, the value waits for the layer to stop (it stays unselectable
    in a Template layer, like Maya)."""
    own = ob.get(OWN)
    for key, value in values.items():
        if own is not None:
            own[key] = value
        elif getattr(ob, key) != value:
            setattr(ob, key, value)


# Maya's template attribute of a node (Display > Object Display > Template, the Attribute Editor's Template check):
# the object's display type before it was templated, kept while it is templated.
TEMPLATE_PROP = "allset_template"


def is_template(ob):
    """The object's own template attribute (a Template display layer leaves it off, like Maya)."""
    return TEMPLATE_PROP in ob


def set_template(ob, on):
    """Template / untemplate the object: wireframe and unselectable, or its display back (the one writer: the menu,
    the right-click item and the Attribute Editor). A Template / Reference layer keeps overriding the display until
    it stops."""
    if on:
        if TEMPLATE_PROP not in ob:
            ob[TEMPLATE_PROP] = own_display(ob, "display_type")
        ob.select_set(False)
        set_own_display(ob, display_type='WIRE', hide_select=True)
    elif TEMPLATE_PROP in ob:
        set_own_display(ob, hide_select=False, display_type=ob.get(TEMPLATE_PROP) or 'TEXTURED')
        del ob[TEMPLATE_PROP]


BBOX_PROP = "allset_bbox_own"     # the object's own display before Bounding Box, kept while it is drawn as a box


def set_bounding_box(ob, on):
    """Bounding Box / No Bounding Box of the object's own display (the one writer: Display > Object Display and the
    right-click Actions item). A Template / Reference layer keeps overriding the display until it stops."""
    own = own_display(ob, "display_type")
    if on:
        if own != 'BOUNDS':
            ob[BBOX_PROP] = own
            set_own_display(ob, display_type='BOUNDS')
    elif own == 'BOUNDS':
        set_own_display(ob, display_type=ob.get(BBOX_PROP) or 'TEXTURED')
        if BBOX_PROP in ob:
            del ob[BBOX_PROP]


def _get_template(ob):
    return is_template(ob)


def _set_template(ob, value):
    if bool(value) != is_template(ob):
        set_template(ob, bool(value))


TEMPLATE_RNA = "allset_templated"     # Object property: the Attribute Editor's Template check


def template_property():
    return BoolProperty(name="Template", get=_get_template, set=_set_template,
                        description="Wireframe and unselectable in the viewport (Maya's template attribute)")


def _restore_display(ob):
    own = ob.get(OWN)
    if own is None:
        return
    ob.display_type = own.get("display_type", 'TEXTURED')
    ob.hide_select = bool(own.get("hide_select", False))
    del ob[OWN]


def display_kind(ob, scene):
    """TEMPLATE / REFERENCE of the object's own display layer, None for no layer or a Normal one."""
    coll = layer_of(ob, scene)
    kind = coll.allset_layer.display_type if coll is not None else "NORMAL"
    return None if kind == "NORMAL" else kind


def apply_display(ob, kind):
    """Template (wireframe, unselectable), Reference (unselectable) or, for None, the object's own display."""
    if kind is None:
        _restore_display(ob)
        return
    own = ob.get(OWN)
    own_type = own.get("display_type", ob.display_type) if own is not None else ob.display_type
    _override_display(ob, 'WIRE' if kind == "TEMPLATE" else own_type, True)


def apply_object(ob, layer, old=None):
    """Apply a layer's state to one member (None = back to the object's own state). Maya: a display layer is an
    override (drawOverride) that never changes the node's own attributes (#26). A Template / Reference from a layer
    above (``INHERITED``) wins over the member's own layer. ``old``: the layer it just left."""
    if layer is None:
        _layer_hide(ob, False, legacy=old is not None and not old.allset_layer.visible and _legacy(old))
        apply_display(ob, ob.get(INHERITED))
        return
    st = layer.allset_layer
    _layer_hide(ob, not st.visible, legacy=_legacy(layer) or (
        old is not None and not old.allset_layer.visible and _legacy(old)))
    apply_display(ob, ob.get(INHERITED) or (None if st.display_type == "NORMAL" else st.display_type))


def apply_layer(coll):
    for ob in coll.objects:
        apply_object(ob, coll)
    if not coll.allset_layer.noted:
        coll.allset_layer.noted = True
    layer_joints.bump()             # member joints and the joints below them (kit drawing / picking)
    from ..operators import dag
    dag.sync()                      # a hidden layer hides its members' children too (Maya)


def selected_nodes(context):
    """The selection as Maya nodes for a display layer: (objects, {skeleton: [joint names]}, skeletons picked as a
    whole). A joint picked in a view is a node (Pose Mode, or Edit Mode with the Move tool; in Object Mode the joints
    still picked on a skeleton selected with other objects). A kit skeleton picked as a whole stands for its root
    joints (Maya's top node of a skeleton is its root joint); another skeleton (a Rigify rig) is an object."""
    from ..operators import joint_selection
    from . import outliner_tree
    from .channel_box import bone_selected
    objects, joints, whole = [], {}, []
    for ob in context.selected_objects:
        if ob.type != 'ARMATURE' or ob.pose is None:
            objects.append(ob)
            continue
        pbs = ob.pose.bones
        if ob.mode == 'EDIT':
            names = [eb.name for eb in joint_selection._edit_picked(ob) if eb.name in pbs]
        else:
            names = [pb.name for pb in pbs if bone_selected(pb) and not compat.bone_hidden(pb)
                     and not joint_selection._collection_hidden(pb.bone)]
        if not names and ob.mode != 'EDIT':
            bones = outliner_tree._Bones(ob)
            if outliner_tree.is_kit_skeleton(ob, bones):
                names = [n for n in bones.roots if n in pbs]
                whole.append(ob)
        if names:
            joints[ob] = names
        else:
            objects.append(ob)
    return objects, joints, whole


def add_nodes(scene, coll, objects=(), joints=None, whole=()):
    """``add_objects`` for the objects; the joints move into ``coll`` (from any other layer). A kit skeleton picked
    as a whole is its root joints: an older file's layer holding the skeleton object lets it go."""
    add_objects(scene, coll, objects)
    for ob in whole if joints else ():
        old = layer_of(ob, scene)
        if old is not None:
            old.objects.unlink(ob)
            apply_object(ob, None, old)
    for ob, names in (joints or {}).items():
        for n in names:
            pb = ob.pose.bones.get(n)
            if pb is not None:
                layer_joints.set_layer(pb, coll)
    _members_changed()


def remove_nodes(scene, coll, objects=(), joints=None, whole=()):
    """``remove_objects`` for the objects; the joints of ``coll`` leave it (a skeleton picked as a whole: its root
    joints, and the skeleton object when an older file's layer holds it)."""
    remove_objects(scene, coll, [*objects, *(ob for ob in whole if ob.name in coll.objects)])
    for ob, names in (joints or {}).items():
        for n in names:
            pb = ob.pose.bones.get(n)
            if pb is not None and layer_joints.layer_of(pb) == coll:
                layer_joints.set_layer(pb, None)
    _members_changed()


def _members_changed():
    layer_joints.bump()
    from ..operators import dag
    dag.sync()                      # what is below the members follows them (Maya)


def new_layer(scene, objects=(), joints=None, whole=()):
    top = max((c.allset_layer.order for c in layers(scene)), default=0)
    coll = bpy.data.collections.new(next_layer_name())
    root(scene, create=True).children.link(coll)
    coll.allset_layer.is_layer = True
    coll.allset_layer.noted = True
    coll.allset_layer.order = top + 1
    add_nodes(scene, coll, objects, joints, whole)
    return coll


def add_objects(scene, coll, objects):
    for ob in objects:
        old = layer_of(ob, scene)
        if old is not None and old != coll:
            old.objects.unlink(ob)
        if ob.name not in coll.objects:
            coll.objects.link(ob)
        apply_object(ob, coll, old if old != coll else None)


def remove_objects(scene, coll, objects):
    for ob in objects:
        if ob.name in coll.objects:
            coll.objects.unlink(ob)
            apply_object(ob, None, coll)


def empty_layer(scene, coll):
    remove_objects(scene, coll, list(coll.objects))
    remove_nodes(scene, coll, joints=layer_joints.members(coll, scene))


def delete_layer(scene, coll):
    empty_layer(scene, coll)
    bpy.data.collections.remove(coll)


def active_layer(context):
    ls = layers(context.scene)
    i = context.scene.allset_layer_index
    return ls[i] if 0 <= i < len(ls) else None


# --- playback (P) -------------------------------------------------------------------------------

_hidden_for_playback = []


@persistent
def on_playback_pre(scene, *_args):
    _hidden_for_playback.clear()
    joints = False
    for coll in layers(scene):
        st = coll.allset_layer
        if st.visible and not st.playback:
            for ob in coll.objects:
                _layer_hide(ob, True)       # a member the eye hid stays hidden after the playback
                _hidden_for_playback.append(ob.name)
            joints = joints or bool(layer_joints.members(coll, scene))
    layer_joints.set_playing(True)  # member joints of a layer with Playback off: hidden while playing
    if joints:
        _playback_dag(scene)


@persistent
def on_playback_post(scene, *_args):
    for name in _hidden_for_playback:
        ob = bpy.data.objects.get(name)
        if ob is not None:
            _layer_hide(ob, False)
    _hidden_for_playback.clear()
    layer_joints.set_playing(False)
    if layer_joints.has_members(scene):
        _playback_dag(scene)


def _playback_dag(scene):
    """Objects under joints of a layer with Playback off follow them."""
    from ..operators import dag
    try:
        dag.sync(scene)
    except (ReferenceError, RuntimeError, AttributeError):
        pass
