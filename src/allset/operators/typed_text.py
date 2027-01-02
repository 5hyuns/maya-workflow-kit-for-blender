# SPDX-License-Identifier: GPL-3.0-or-later
"""Letters typed where text is written run no hotkey (#1048).

Blender sends a key to the editor under the mouse, not to the text with the cursor: with the mouse over the Script
Editor's history the letters of a script would be hotkeys. ``typing`` is the one rule for where that holds;
``allset.typed_text`` takes such keys there before the window's hotkeys. A text field that is being edited, a Text Editor
and a Python Console under the mouse take their keys themselves."""

import bpy
from bpy.props import BoolProperty

# editors where a key press is typing
WRITTEN = frozenset({'TEXT_EDITOR', 'CONSOLE'})          # text is written in these
TEXT_EDITORS = WRITTEN | {'INFO', 'FILE_BROWSER', 'PREFERENCES'}


def _types(window):
    return {kind(a) for a in window.screen.areas} if window is not None and window.screen is not None else set()


def kind(area):
    """The area's type; the Content Browser, a File Browser of assets, is 'ASSETS': nothing is written there."""
    space = area.spaces.active
    return 'ASSETS' if area.type == 'FILE_BROWSER' and getattr(space, "browse_mode", "") == 'ASSETS' else area.type


def typing(context):
    """Is a key pressed here text? Over a text editor, or anywhere in a window for text: one that shows a text editor and
    no 3D View (the Script Editor, a File Browser, a window with a Text Editor or a Python Console). The Shelf and the
    panels of a window with a 3D View are no text, also with a Text Editor next to them."""
    types = _types(context.window)
    return ((context.area is not None and kind(context.area) in TEXT_EDITORS)
            or (bool(types & TEXT_EDITORS) and 'VIEW_3D' not in types))


def writing(context):
    """In a window with a Text Editor or a Python Console and no 3D View: the letters are for the text, also over the
    parts of it that have hotkeys of their own (the history, the Outliner)."""
    types = _types(context.window)
    return bool(types & WRITTEN) and 'VIEW_3D' not in types


class ALLSET_OT_typed_text(bpy.types.Operator):
    """Keep typed letters from running hotkeys where text is written"""
    bl_idname = "allset.typed_text"
    bl_label = "Typed Text"
    bl_options = {'INTERNAL'}

    # an item in front of an editor's own hotkeys, which stay the editor's outside a window for writing
    front: BoolProperty(options={'SKIP_SAVE'})

    def invoke(self, context, event):
        if event.alt or not (writing if self.front else typing)(context):
            return {'PASS_THROUGH'}
        return {'CANCELLED'}


OWNER = "typed_text"
# every key that types a character, and the keys that edit text. Not Ctrl+Z: Blender's undo is the undo of a text too
KEYS = ((('TEXTINPUT', 'ANY', {"any": True, "repeat": True}),)
        + tuple((key, 'PRESS', {"repeat": True}) for key in ('BACK_SPACE', 'DEL'))
        + tuple((key, 'PRESS', {"ctrl": True, "repeat": True}) for key in "XCVDG"))


def overlay():
    # the history keeps its Ctrl+C (copy the lines) and Delete
    places = (("Window", 'EMPTY', False, KEYS), ("Outliner", 'OUTLINER', True, KEYS), ("Info", 'INFO', True, KEYS[:1]))
    return [(name, space, ALLSET_OT_typed_text.bl_idname, key, value, how, {"front": front})
            for name, space, front, keys in places for key, value, how in keys]


classes = (ALLSET_OT_typed_text,)
