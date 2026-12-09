# SPDX-License-Identifier: GPL-3.0-or-later
"""Two Sided Lighting off under a theme that colours front faces (#714).

The Maya layout's 3D Views start with Two Sided Lighting off, like Maya: faces whose normals point away from the
camera stand out. The kit shows that with Blender's Face Orientation overlay (``ui/panel_state.py``), which marks back
faces in the theme's back colour and draws front faces in the theme's front colour. Blender's own themes leave the
front colour transparent, so only back faces change. A theme whose front colour is not transparent paints every front
face over its material, and the whole scene turns that colour.

The kit writes no theme, so under such a theme the Maya layout's views start with Two Sided Lighting on instead:
materials keep their colours. Lighting > Two Sided Lighting still turns it off on request.
"""

import bpy
from bpy.app.handlers import persistent


def front_tinted(context=None):
    """True when the theme's Face Orientation front colour is not transparent."""
    try:
        return (context or bpy.context).preferences.themes[0].view_3d.face_front[3] > 0.0
    except (AttributeError, IndexError):
        return False


def fit(workspaces):
    """Turn the Face Orientation overlay off in the 3D Views of ``workspaces`` when the theme colours front faces.
    Returns the number of views changed."""
    if not front_tinted():
        return 0
    changed = 0
    for ws in workspaces:
        for screen in ws.screens:
            for area in screen.areas:
                for space in area.spaces:
                    if space.type == 'VIEW_3D' and space.overlay.show_face_orientation:
                        space.overlay.show_face_orientation = False
                        changed += 1
    return changed


def fit_file():
    """``fit`` for every Maya layout workspace of the open file."""
    from .. import switch
    return fit([ws for ws in bpy.data.workspaces if switch.is_maya_workspace(ws)])


@persistent     # a load_post handler that isn't persistent is gone before the load ends
def _on_load(*_args):
    fit_file()


def register():
    bpy.app.handlers.load_post.append(_on_load)


def unregister():
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
