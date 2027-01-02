# SPDX-License-Identifier: GPL-3.0-or-later
"""The Channel Box menu bar (Channels, Edit, Object, Show, Settings, Freeze) and the Channels menu commands (key,
breakdown, mute, delete, break connections, lock, hide, keyable, duplicate values).
Entry points: MENU_BAR, CHANNEL_OPS, ALLSET_MT_cb_channels, ALLSET_OT_cb_make_lead.
Related: cb_channels.py (more Channels commands)."""

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty

from .. import after_steps
from .. import i18n, results
from . import chrome

from .cb_nodes import (MAYA_ROTATE_ORDERS, key_targets, lead, pose_armature, pose_objects, set_bone_selected,
                       set_rotate_order, targets)
from .cb_keys import HIDDEN_PROP, _flag_list, is_locked, set_channel_flags, takes_row_key
from .cb_values import (LockedChannel, break_connection, channel_fcurves, channel_value, has_channel,
                        keyframe, remove_channel_curves, write_channel)
from .cb_selection import selected_channels


class _ChannelAction:
    """Base: acts on selected channels of all target objects."""
    bl_options = {'REGISTER', 'UNDO'}
    use_all = False  # True: every keyable attribute, picked channels or not (Key All Keyable)
    keys = None      # a key command: 'SET' (it sets keys) / 'EDIT'; its nodes are ``cb_nodes.key_targets``

    @classmethod
    def poll(cls, context):
        return lead(context) is not None

    def channel_keys(self, context, ob):
        if self.use_all:
            # Key All Keyable: what the script command setKeyframe keys on the node (its shape's keyable attributes
            # too), whatever channels are picked, like Maya
            from ..operators import time_keys
            led = time_keys.lead_node_keys(context)
            if led is not None and led[0] == ob:    # a deformer node picked by name: its keyable attributes
                return led[1]
            from .cb_nodes import shape_only
            if isinstance(ob, bpy.types.Object) and ob.name in shape_only(context):
                # a shape picked by name (select cameraShape1): its keyable attributes, like setKeyframe
                return time_keys.keyable_shape_channels(ob)
            # the shape's keyable attributes, the weights shown under an open blendShape or constraint node, and a
            # deformer or creation node picked beside the object (its INPUTS name clicked open): its keyable
            # attributes (of a creation node the shown rows: polyCube1 without Axis), like Maya
            return time_keys.selection_keys(ob, context, shape=True, deformers=False, constraints=True,
                                            shown_only=True)
        return [k for k in selected_channels(context) if has_channel(ob, k)]

    def execute(self, context):
        count = 0
        nodes = key_targets(context, make=self.keys == 'SET') if self.keys else targets(context)
        from ..operators import key_scope
        with key_scope.selection_kept(nodes):
            for ob in nodes:
                for key in self.channel_keys(context, ob):
                    count += bool(self.act(context, ob, key))
        results.result(self, f"{self.bl_label}: {count} channel(s)")
        return {'FINISHED'}


def _op(idname, label, doc, act, use_all=False, keys=None, **props):
    cls = type(f"ALLSET_OT_{idname}", (_ChannelAction, bpy.types.Operator), {
        "bl_idname": f"allset.{idname}", "bl_label": label, "__doc__": doc,
        "act": act, "use_all": use_all, "keys": keys, "__annotations__": props})
    return cls


def _act_key(self, context, ob, key):
    # Key All Keyable: its list is keyable already; Key Selected: a picked row shown nonkeyable is keyed too, like Maya
    return takes_row_key(ob, key) and keyframe(ob, key)


def _act_breakdown(self, context, ob, key):
    return takes_row_key(ob, key) and keyframe(ob, key, 'BREAKDOWN')


def _act_mute(self, context, ob, key):
    curves = channel_fcurves(ob, key)
    for fc in curves:
        fc.mute = self.mute
    return bool(curves)


def _act_delete(self, context, ob, key):
    """Delete Selected = Maya cutKey -clear on the channel (``key_scope.cut_channels``: a locked channel keeps its
    keys, an emptied curve goes, the other channels keep their values)."""
    from ..operators import key_scope
    return bool(key_scope.cut_channels(context, [(ob, channel_fcurves(ob, key))]))


def _act_break(self, context, ob, key):
    try:
        return break_connection(ob, key)
    except LockedChannel as ex:
        self.report({'WARNING'}, i18n.compose(
            "Skipping '{plug}'. Connections to a locked attribute cannot be broken.", plug=ex.plug))
        return False


# Lock / Hide / Keyable write the channel flags like Maya (cb_keys.set_channel_flags, the same writer as setAttr
# -lock / -keyable / -channelBox): Hide Selected = keyable 0 channelBox 0, Lock and Hide = also lock 1, Make Selected
# Nonkeyable = keyable 0 channelBox 1 (shown grey), Make Selected Keyable = keyable 1.
def _act_lock(self, context, ob, key):
    return set_channel_flags(ob, key, locked=self.lock)


def _act_hide(self, context, ob, key):
    return set_channel_flags(ob, key, locked=True if self.lock else None, keyable=False, channel_box=False)


def _act_keyable(self, context, ob, key):
    return set_channel_flags(ob, key, keyable=self.keyable, channel_box=None if self.keyable else True)


# Duplicate Values and Paste Selected Attribute Values give the values a channel shows to the value owner
# (cb_values.write_channel); Auto Key keys what changed by its own look at the changed nodes (auto_key._on_depsgraph)
def _act_duplicate(self, context, ob, key):
    ld = lead(context)
    if ob == ld or not has_channel(ld, key) or is_locked(ob, key):
        return False
    given = {k: channel_value(ld, k) for k in self.channel_keys(context, ob) if has_channel(ld, k)}
    return write_channel(ob, key, given[key], given)


CHANNEL_OPS = (
    _op("cb_key_selected", "Key Selected", "Set a key on the selected channels", _act_key, keys='SET'),
    _op("cb_key_all", "Key All Keyable", "Set a key on every keyable channel", _act_key, use_all=True,
        keys='SET'),
    _op("cb_breakdown_selected", "Breakdown Selected", "Set a breakdown key on the selected channels",
        _act_breakdown, keys='SET'),
    _op("cb_mute", "Mute Selected", "Mute or unmute the animation of the selected channels", _act_mute,
        keys='EDIT', mute=BoolProperty(default=True)),
    _op("cb_delete_keys", "Delete Selected", "Delete the animation curves of the selected channels",
        _act_delete, keys='EDIT'),
    _op("cb_break_connections", "Break Connections",
        "Remove the animation curve or driver feeding the selected channels", _act_break),
    _op("cb_lock", "Lock Selected", "Lock or unlock the selected channels", _act_lock,
        lock=BoolProperty(default=True)),
    _op("cb_hide", "Hide Selected", "Hide the selected channels from the Channel Box", _act_hide,
        lock=BoolProperty(default=False)),
    _op("cb_keyable", "Make Selected Keyable", "Make the selected channels keyable or nonkeyable",
        _act_keyable, keyable=BoolProperty(default=True)),
    _op("cb_duplicate_values", "Duplicate Values",
        "Copy the lead object's values of the selected channels to the other selected objects",
        _act_duplicate),
)


# Copy / Paste Selected Attribute Values: {channel key: value} of the lead's selected channels
_values_clipboard = {}


class ALLSET_OT_cb_copy_attr_values(bpy.types.Operator):
    """Copy the values of the selected channels of the lead object"""
    bl_idname = "allset.cb_copy_attr_values"
    bl_label = "Copy Selected Attribute Values"
    bl_options = {'REGISTER'}

    @classmethod
    def poll(cls, context):
        return lead(context) is not None and bool(selected_channels(context))

    def execute(self, context):
        ld = lead(context)
        values = {}
        for key in selected_channels(context):
            if has_channel(ld, key):
                value = channel_value(ld, key)
                values[key] = tuple(value) if hasattr(value, "__len__") and not isinstance(value, str) else value
        _values_clipboard.clear()
        _values_clipboard.update(values)
        results.result(self, f"Copied {len(values)} attribute value(s)")
        return {'FINISHED'}


class ALLSET_OT_cb_paste_attr_values(bpy.types.Operator):
    """Paste the copied attribute values onto every selected object that has those attributes (like Maya, the channels
    selected now don't matter)"""
    bl_idname = "allset.cb_paste_attr_values"
    bl_label = "Paste Selected Attribute Values"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return bool(_values_clipboard) and lead(context) is not None

    def execute(self, context):
        count = 0
        for ob in targets(context):
            for key, value in _values_clipboard.items():
                if has_channel(ob, key) and not is_locked(ob, key):
                    count += write_channel(ob, key, value, _values_clipboard)
        results.result(self, f"Pasted {count} attribute value(s)")
        return {'FINISHED'}


class ALLSET_OT_cb_settings_reset(bpy.types.Operator):
    """Put the Channel Box settings (slider speed, Hyperbolic, manipulators) back to their start values"""
    bl_idname = "allset.cb_settings_reset"
    bl_label = "Reset to Default"
    bl_options = {'REGISTER'}

    def execute(self, context):
        from .. import preferences
        prefs = preferences.get(context)
        for name in ("cb_speed", "cb_hyperbolic", "cb_manipulators"):
            prefs.property_unset(name)
        return {'FINISHED'}


class ALLSET_OT_cb_show_all(bpy.types.Operator):
    """Show every hidden channel again"""
    bl_idname = "allset.cb_show_all"
    bl_label = "Show All Channels"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        for ob in targets(context):
            for key in _flag_list(ob, HIDDEN_PROP):
                # back as keyable, the lock kept (what Maya's Channel Control "<< Move" does for a hidden channel)
                set_channel_flags(ob, key, keyable=True)
        return {'FINISHED'}


# --- menus -------------------------------------------------------------------------------------------

class ALLSET_MT_cb_channels(bpy.types.Menu):
    """Maya Channel Box Channels menu (RMB anywhere in the Channel Box)"""
    bl_label = "Channels"

    def draw(self, context):
        from .. import preferences
        lay = self.layout
        lay.operator("allset.cb_key_selected")
        lay.operator("allset.cb_key_all")
        lay.operator("allset.cb_breakdown_selected")
        lay.operator("allset.cb_breakdown_all")
        lay.operator("allset.cb_mute", text="Mute Selected").mute = True
        lay.operator("allset.cb_mute_all", text="Mute All").mute = True
        lay.operator("allset.cb_mute", text="Unmute Selected").mute = False
        lay.operator("allset.cb_mute_all", text="Unmute All").mute = False
        lay.separator()
        prefs = preferences.get(context)
        lay.prop(prefs, "cb_sync_graph", text="Sync Selection in Graph Editor")
        lay.prop(prefs, "cb_sync_timeline", text="Sync Timeline Display")
        lay.separator()
        lay.operator("allset.cb_clipboard", text="Cut Selected").action = "CUT"
        lay.operator("allset.cb_clipboard", text="Copy Selected").action = "COPY"
        lay.operator("allset.cb_clipboard", text="Paste Selected").action = "PASTE"
        lay.operator("allset.cb_delete_keys")
        lay.separator()
        lay.operator("allset.cb_copy_attr_values")
        lay.operator("allset.cb_paste_attr_values")
        lay.separator()
        lay.operator("allset.cb_duplicate_values")
        lay.menu(ALLSET_MT_cb_freeze.__name__)
        lay.separator()
        lay.operator("allset.cb_break_connections")
        lay.operator("allset.cb_select_connection")
        lay.separator()
        lay.operator("allset.cb_lock", text="Lock Selected").lock = True
        lay.operator("allset.cb_lock", text="Unlock Selected").lock = False
        lay.operator("allset.cb_hide", text="Hide Selected").lock = False
        lay.operator("allset.cb_hide", text="Lock and Hide Selected").lock = True
        lay.operator("allset.cb_keyable", text="Make Selected Nonkeyable").keyable = False
        lay.operator("allset.cb_keyable", text="Make Selected Keyable").keyable = True
        lay.separator()
        # the selected animation layer's attributes (operators/anim_layers.py, Maya animLayer -attribute)
        lay.operator("allset.anim_layer_attrs", text="Add to Selected Layers").add = True
        lay.operator("allset.anim_layer_attrs", text="Remove From Selected Layers").add = False
        lay.separator()
        lay.operator("allset.cb_deselect_channels")


class ALLSET_MT_cb_freeze(bpy.types.Menu):
    """Maya Channels > Freeze (makeIdentity -apply on the chosen channels)"""
    bl_label = "Freeze"

    def draw(self, context):
        lay = self.layout
        for text, t, r, sc in (("Translate", True, False, False), ("Rotate", False, True, False),
                               ("Scale", False, False, True), ("All", True, True, True)):
            op = after_steps.mark_row(lay.operator("allset.freeze_transform", text=text))
            op.translate, op.rotate, op.scale = t, r, sc


class ALLSET_MT_cb_settings(bpy.types.Menu):
    bl_label = "Settings"

    def draw(self, context):
        from .. import preferences
        prefs = preferences.get(context)
        lay = self.layout
        # Maya's order: slider speed, Hyperbolic, Show Namespace, manipulators, precision / reset
        for value in ('SLOWEST', 'SLOW', 'MEDIUM', 'FAST'):
            lay.prop_enum(prefs, "cb_speed", value)
        lay.separator()
        lay.prop(prefs, "cb_hyperbolic")
        lay.separator()
        chrome.grey(lay, i18n.mark("Show Namespace"))
        lay.separator()
        for value in ('NONE', 'INVISIBLE', 'STANDARD'):
            lay.prop_enum(prefs, "cb_manipulators", value)
        lay.separator()
        chrome.grey(lay, "Change Precision...")
        lay.operator("allset.cb_settings_reset")
        lay.separator()
        lay.prop(prefs, "cb_radius_hierarchy")


class ALLSET_MT_cb_channel_names(bpy.types.Menu):
    """Maya Channel Box Edit > Channel Names: the kit's rows always show nice names"""
    bl_label = "Channel Names"

    def draw(self, context):
        lay = self.layout
        row = lay.row()
        row.enabled = False
        row.label(text="Nice", icon='CHECKMARK')
        chrome.grey(lay, "Long")
        chrome.grey(lay, "Short")


class ALLSET_MT_cb_edit(bpy.types.Menu):
    """Maya Channel Box Edit menu"""
    bl_label = "Edit"

    def draw(self, context):
        lay = self.layout
        chrome.grey(lay, "Expressions...")
        after_steps.mark_row(lay.operator("allset.sdk_window", text="Set Driven Key..."))
        after_steps.mark_row(lay.operator("allset.open_editor", text="Graph Editor")).ui_type = 'FCURVES'
        chrome.grey(lay, "Channel Control")
        chrome.grey(lay, "Connection Editor")
        after_steps.mark_row(lay.operator("allset.dock_show", text="Attribute Editor")).dock = 'ATTRIBUTE_EDITOR'
        after_steps.mark_row(lay.operator("allset.material_attributes", text="Material Attributes..."))
        lay.separator()
        after_steps.mark_row(lay.operator("allset.add_attribute", text="Add Attribute..."))
        after_steps.mark_row(lay.operator("allset.edit_attribute", text="Edit Attribute..."))
        chrome.grey(lay, "Duplicate Attribute")
        after_steps.mark_row(lay.operator("allset.delete_attribute", text="Delete Attributes"))
        for label in (i18n.mark("Publish to Asset"), i18n.mark("Unpublish from Asset"), "Lock Unpublished Attributes",
                      "Unlock Unpublished Attributes"):
            chrome.grey(lay, label)
        lay.separator()
        lay.operator(ALLSET_OT_cb_make_lead.bl_idname, text="Select Node").only = True
        after_steps.mark_row(lay.operator("allset.delete", text="Delete Node"))
        after_steps.mark_row(lay.operator("allset.delete_history", text="Delete History"))
        lay.separator()
        lay.menu("ALLSET_MT_cb_settings", text="Settings")
        lay.separator()
        lay.menu("ALLSET_MT_cb_channel_names", text="Channel Names")


class ALLSET_OT_cb_make_lead(bpy.types.Operator):
    """Make this object the lead (Maya Channel Box Object menu: select -add)"""
    bl_idname = "allset.cb_make_lead"
    bl_label = "Lead Object"
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    name: StringProperty(options={'SKIP_SAVE'})
    only: BoolProperty(name="Only", description="Select only this object", options={'SKIP_SAVE'})

    def execute(self, context):
        if pose_armature(context):
            return self._bone(context)
        ob = context.scene.objects.get(self.name) if self.name else context.active_object
        if ob is None:
            return {'CANCELLED'}
        if self.only:
            for other in context.selected_objects:
                other.select_set(False)
        ob.select_set(True)
        context.view_layer.objects.active = ob
        return {'FINISHED'}

    def _bone(self, context):
        bones = [pb for arm in pose_objects(context) for pb in arm.pose.bones]
        pb = next((b for b in bones if b.name == self.name), None) if self.name else lead(context)
        if pb is None:
            return {'CANCELLED'}
        if self.only:
            for other in bones:
                set_bone_selected(other, False)
        set_bone_selected(pb, True)
        pb.id_data.data.bones.active = pb.bone
        return {'FINISHED'}


class ALLSET_OT_cb_rotate_order(bpy.types.Operator):
    """Set the rotate order: the rotate values stay (a Quaternion / Axis Angle node becomes Euler keeping its pose)"""
    bl_idname = "allset.cb_rotate_order"
    bl_label = "Rotate Order"
    bl_options = {'REGISTER', 'UNDO'}

    order: EnumProperty(name="Rotate Order", items=[(m, m.lower(), "") for m in MAYA_ROTATE_ORDERS])

    @classmethod
    def poll(cls, context):
        return lead(context) is not None

    def execute(self, context):
        for node in targets(context):
            set_rotate_order(node, self.order)
        return {'FINISHED'}


class ALLSET_MT_cb_object(bpy.types.Menu):
    """Maya Channel Box Object menu: the selected objects (joints in pose mode), picking one makes it
    the lead"""
    bl_label = "Object"

    def draw(self, context):
        lay = self.layout
        obs = targets(context)
        if not obs:
            chrome.grey(lay, "Nothing selected")
        ld = lead(context)
        for ob in obs[:10]:
            lay.operator(ALLSET_OT_cb_make_lead.bl_idname, text=ob.name,
                         icon='LAYER_ACTIVE' if ob == ld else 'BLANK1').name = ob.name


class ALLSET_MT_cb_show(bpy.types.Menu):
    """Maya Channel Box Show menu"""
    bl_label = "Show"

    def draw(self, context):
        lay = self.layout
        # Maya's rows; the kit's Show All also brings back hidden channels (in Maya only Channel Control does)
        for label in ("Assets", "Attributes", "-", "Invert Shown"):
            lay.separator() if label == "-" else chrome.grey(lay, label)
        lay.operator("allset.cb_show_all", text="Show All")
        lay.separator()
        for label in ("Show Selected Type(s)", "Select Attributes...", "Create Entry...", "Delete Entry..."):
            chrome.grey(lay, label)


# Maya Channel Box menu bar, left to right.
MENU_BAR = (("Channels", "ALLSET_MT_cb_channels"), ("Edit", "ALLSET_MT_cb_edit"),
            ("Object", "ALLSET_MT_cb_object"), ("Show", "ALLSET_MT_cb_show"))
