# SPDX-License-Identifier: GPL-3.0-or-later
"""A Maya global hotkey pressed outside the 3D View (#1048): ``allset.global_key`` runs the command that the key runs over
the 3D View, in the largest 3D View. ``keymap/global_keys.EVERYWHERE`` names the hotkeys and makes the items."""

import bpy
from bpy.props import StringProperty

# object mode -> its keymap
MODE_KEYMAPS = {'OBJECT': "Object Mode", 'EDIT_MESH': "Mesh", 'POSE': "Pose", 'EDIT_ARMATURE': "Armature",
                'EDIT_CURVE': "Curve", 'EDIT_SURFACE': "Curve", 'EDIT_LATTICE': "Lattice"}


def tool_box(context):
    from ..ui.toolbox_column import is_toolbox
    area = context.area
    return area is not None and area.type == 'VIEW_3D' and is_toolbox(area.spaces.active)


def _blender_properties(area):
    """Blender's own Properties editor, not a panel or a window of the kit in one."""
    from ..ui import marked_window
    from ..ui.maya_dock_roles import role
    return area.spaces.active.show_region_header and role(area) is None and marked_window.kind_of(area) is None


def acts(context, front, command=""):
    """Does the hotkey run for a key pressed here? ``front`` = the keymap of the item, "" for the one behind every
    editor's own keys."""
    from .typed_text import typing
    area, region = context.area, context.region
    if typing(context):
        return False
    if area is None:
        return True                     # the menu bar, the Status bar
    if front == "User Interface":
        # a button of the menu bars, the icon rows and the status bar has no key of its own; a field of a panel has
        from ..ui.shelf_strip import is_kit_row
        return (area.type in {'TOPBAR', 'STATUSBAR'}
                or (area.type == 'VIEW_3D' and region is not None and region.type in {'HEADER', 'TOOL_HEADER'})
                or (area.type == 'IMAGE_EDITOR' and is_kit_row(area.spaces.active)))
    if area.type == 'VIEW_3D':          # over a view the key's own item answers (or doesn't, in another mode)
        return tool_box(context) or region is None or region.type != 'WINDOW'
    if area.type == 'PROPERTIES':
        from ..ui import hypergraph
        if front and _blender_properties(area):
            return False                # the Properties editor's own hotkeys (Ctrl+D copies a modifier) come first
        return not hypergraph._poll(context)            # allset.hg_key is the Hypergraph's
    if front == "Dopesheet":
        from ..keymap import global_keys
        # the Time Slider; the Dope Sheet's own hotkeys give way to a key of the user's only
        return area.spaces.active.mode == 'TIMELINE' or global_keys.has_users_key(command)
    if front == "Image":
        from ..ui.shelf_strip import is_kit_row
        return is_kit_row(area.spaces.active)           # the Shelf and the Status Line, not the UV Editor
    if front == "View2D Buttons List":
        return False                                    # the side regions of the other editors
    return True


def a_part(context):
    """Is the mouse over a part of the window that has no hotkeys of its own (no editor, no window of the kit)?"""
    from ..ui import marked_window
    from ..ui.shelf_strip import is_kit_row
    area = context.area
    if area is None or area.type in {'TOPBAR', 'STATUSBAR', 'VIEW_3D', 'OUTLINER'}:
        return True
    space = area.spaces.active
    return ((area.type == 'PROPERTIES' and marked_window.kind_of(area) is None)
            or (area.type == 'DOPESHEET_EDITOR' and space.mode == 'TIMELINE')
            or (area.type == 'IMAGE_EDITOR' and is_kit_row(space)))


def find(context, command):
    """(keymap name, KeyMapItem) that ``command``'s key runs here, or None: the one of the Outliner, the one behind
    every editor (Set Key, Group...), else the 3D View's for the mode. Over the Tool Box, a 3D View without objects,
    the 3D View's own comes first."""
    from ..keymap import global_keys
    from ..ui import hotkey_editor
    home = next((h for c, h, _places in global_keys.EVERYWHERE if c == command), None)
    row = hotkey_editor.row_for(command, home) if home is not None else None
    if row is None:
        return None
    items = {}
    for km, kmi in hotkey_editor.row_items(context, row):
        items.setdefault(km.name, kmi)
    names = [MODE_KEYMAPS.get(context.mode), "Object Non-modal", "3D View"]
    if tool_box(context):
        names.append("Screen")
    else:
        names.insert(0, "Screen")
        if context.area is not None and context.area.type == 'OUTLINER':
            names.insert(0, "Outliner")
    return next(((n, items[n]) for n in names if n in items), None)


class ALLSET_OT_global_key(bpy.types.Operator):
    """Run a hotkey of the 3D View with the mouse over another part of the window"""
    bl_idname = "allset.global_key"
    bl_label = "Global Hotkey"
    bl_options = {'INTERNAL'}

    command: StringProperty(options={'SKIP_SAVE'})      # the Maya command
    front: StringProperty(options={'SKIP_SAVE'})        # the keymap of an item in front of its own keys

    def invoke(self, context, event):
        from ..keymap import global_keys
        if not acts(context, self.front, self.command) or (self.command in global_keys.PARTS_ONLY and not a_part(context)):
            return {'PASS_THROUGH'}
        if self.command == global_keys.DELETE:
            from ..ui.hypergraph import forward_item
            kmi = forward_item(context, event)
            found = ("", kmi) if kmi is not None else None
        else:
            found = find(context, self.command)
        if found is None or (self.command in global_keys.VIEW_KEYS and context.area is not None
                             and context.area.type == 'OUTLINER'):
            return {'PASS_THROUGH'}
        name, kmi = found
        module, op = kmi.idname.split(".", 1)
        run = getattr(getattr(bpy.ops, module), op)
        from ..ui.hypergraph import _item_props
        props = _item_props(kmi)
        if name in ("Outliner", "Screen"):
            return self._run(run, props)
        if self.command in global_keys.VIEW_KEYS:
            from .focus_view import key_view as view
        else:
            from ..ui.menu_item_ops import _view3d as view
        window, area, region = view(context)
        if area is None:
            return {'PASS_THROUGH'}
        held = kmi.idname in {"allset.hold", "allset.hotbox"}
        if held and window != context.window:
            return {'PASS_THROUGH'}     # the release of the key goes to the window it was pressed in
        # no ``screen``: Blender refuses to change it when a window has a maximised editor
        with context.temp_override(window=window, area=area, region=region):
            if kmi.idname == "allset.tap_hold":
                from .taphold import get_binding
                get_binding(kmi.properties.binding).tap(bpy.context)
                return {'FINISHED'}
            if kmi.idname == "allset.hotbox":
                props["tap"] = False        # a tap switches the layout over a pane only
            res = self._run(run, props)
            if res == {'CANCELLED'} and props.get("name") in {"pivot", "component_pivot"}:
                # D was let go before this ran: a tap, which leaves the pivot edit on or off
                bpy.ops.allset.pivot_toggle()
                return {'FINISHED'}
            return res

    def _run(self, run, props):
        if not run.poll():
            return {'PASS_THROUGH'}
        from .command_warnings import heard
        try:
            with heard():
                res = run('INVOKE_DEFAULT', True, **props)
        except RuntimeError as ex:
            from .maya_errors import report_nested
            report_nested(self, ex)
            return {'CANCELLED'}
        return {'PASS_THROUGH'} if 'PASS_THROUGH' in res else {'FINISHED'} if res & {'FINISHED', 'RUNNING_MODAL'} \
            else {'CANCELLED'}


classes = (ALLSET_OT_global_key,)
