# SPDX-License-Identifier: GPL-3.0-or-later
"""What ends the kit's click tools (Joint, IK Handle, IK Spline Handle, curve and distance tools): they run over the
whole window until they are done, and like in Maya choosing another tool ends them, with its key or in the Tool Box."""

TOOL_KEYS = {'Q', 'W', 'E', 'R', 'Y', 'T'}


def over_tools(window, x, y):
    """Window position x, y is over a 3D View's tool buttons (the Tool Box column or a view's own toolbar)."""
    if window is None:
        return False
    return any(r.type == 'TOOLS' and r.width > 1 and r.height > 1
               and r.x <= x < r.x + r.width and r.y <= y < r.y + r.height
               for a in window.screen.areas if a.type == 'VIEW_3D' for r in a.regions)


def pressed_tools(context, event):
    """A left press on the tool buttons: the tool ends and the button gets the press."""
    return (event.type == 'LEFTMOUSE' and event.value == 'PRESS'
            and over_tools(context.window, event.mouse_x, event.mouse_y))


def another_tool(context, event):
    """The event chooses another tool: a plain tool key, or a press on the tool buttons."""
    if event.type in TOOL_KEYS and event.value == 'PRESS':
        return not (event.ctrl or event.alt or event.shift or event.oskey)
    return pressed_tools(context, event)
