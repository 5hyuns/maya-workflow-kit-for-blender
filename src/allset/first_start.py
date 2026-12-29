# SPDX-License-Identifier: GPL-3.0-or-later
"""The Maya layout as a new file, "Make Blender Maya" and starting Blender in the Maya layout.

- ``allset.new_maya_scene`` ("New Scene in Maya Layout"): a new untitled file read from the layout file bundled inside
  the extension (``app_template.STARTUP``) with ``wm.read_homefile(filepath=...)``. Unlike the app template of
  older versions nothing is copied into the user's scripts folder, and the preferences are kept.
- ``allset.make_maya``: "Start in Maya Layout" on (this add-on's own setting) and the Maya layout now: a new Maya
  scene when the open file is untouched, else the layout workspace appended to the open file
  (``switch_layout.enter_layout``). It writes none of Blender's preferences: the Maya theme, splash, density, font, wire,
  navigation, undo and panel presets of older versions are gone.
- New Scene Options > Enable default scene: the new file is read from the user's own .blend file instead (#793).
- Start in the Maya layout: armed on register, the first load_post (Blender's startup file, loaded right after the
  add-ons register) opens a new Maya scene when Blender started without a file; the first timer tick disarms it, so
  File > New later is left alone.

Operators never load a file themselves (Blender crashed reporting an operator whose class was re-registered
meanwhile): ``open_layout_later`` does it from a timer after the operator has returned.
"""

import os

import bpy
from bpy.app.handlers import persistent

from . import after_steps
from . import app_template, preferences

_armed = [False]


def _maya_workspace(window):
    """(saved workspace name, template name) of the Maya workspace ``window`` shows, or None for Maya Classic and
    Blender's own workspaces."""
    from . import switch
    from .ui import user_workspaces
    ws = window.workspace if window is not None else None
    user, template = user_workspaces.user_name(ws), switch.template_of(ws)
    if user is None and template in (None, switch.TEMPLATE_WORKSPACE):
        return None
    return user, template


def _show_workspace(window, user, template):
    """A new scene keeps the workspace you work in, like Maya (#773); the menu set and the dock tab stay too."""
    from . import switch
    from .ui import user_workspaces, workspaces
    first = window.workspace
    ws = None if user is not None else workspaces.find(template)      # the layout file has Maya's workspaces
    if ws is None:
        ws = user_workspaces.load(window, user) if user is not None else switch.append_workspace(window, template)
        if ws is None:           # its file is gone: Maya Classic
            return first
        if switch.PREV_KEY not in ws:
            ws[switch.PREV_KEY] = first.name
    window.workspace = ws        # window.workspace itself may read the new one only after the next event
    return ws


def _last_workspace(window):
    """(saved workspace name, template name) of the Maya workspace used last, for a window that shows one of Blender's
    (Blender starting): Maya starts in the last workspace too. None: Maya Classic."""
    from . import switch
    if window is None or switch.is_maya_workspace(window.workspace):
        return None
    name = switch.remembered_workspace()
    if name.startswith(switch.USER_PREFIX):
        return name[len(switch.USER_PREFIX):], None
    return (None, name) if name != switch.TEMPLATE_WORKSPACE else None


def default_scene(options):
    """The .blend file of New Scene Options > Default scene, or None when it is off or can't be used."""
    path = options.get("default_scene", "") if options.get("use_default_scene") else ""
    if not path:
        return None
    path = os.path.abspath(bpy.path.abspath(path))
    if path.lower().endswith(".blend") and os.path.isfile(path):
        return path
    _say(f"Default scene: no .blend file at {path}")
    return None


def _say(text):
    from . import command_line
    print("Maya Workflow Kit:", text)
    command_line.show_result(text, error=True)


def _read(window, path):
    if window is None:
        return bpy.ops.wm.read_homefile(filepath=path, load_ui=True)
    with bpy.context.temp_override(window=window, screen=window.screen):
        return bpy.ops.wm.read_homefile(filepath=path, load_ui=True)


def _absolute_paths(folder):
    """The new scene is untitled: paths relative to the default scene's file ("//") would point nowhere."""
    for name in ("images", "libraries", "sounds", "movieclips", "fonts", "volumes", "cache_files"):
        for block in getattr(bpy.data, name):
            if block.filepath.startswith("//") and (name == "libraries" or block.library is None):
                block.filepath = os.path.normpath(bpy.path.abspath(block.filepath, start=folder))


def new_scene_options(options=None):
    """The New Scene Options a new scene uses: ``options`` (the option window's values, all of them) or the saved
    ones with the New Scene Time. Returns (options, full)."""
    if options is None:
        from .operators import option_windows
        return option_windows.new_scene_values()
    return options, True


def load_new_scene(read, options, full, before):
    """The scene File > New Scene and maya.cmds ``file -new`` both make: the New Scene Options' default scene, else
    the layout file, read by ``read(path)``; then the options' units and time and Maya's startup cameras persp /
    top / front / side at the head of the DAG (#117). Returns (``read``'s result, the default scene or None)."""
    own = default_scene(options)
    res = None
    if own is not None:
        try:
            res = read(own)
            _absolute_paths(os.path.dirname(own))
        except RuntimeError as ex:
            _say(f"Default scene: {str(ex).strip().splitlines()[-1]}")
            own = None
    if own is None:
        res = read(app_template.STARTUP)
    from .operators import option_windows, startup_cameras
    scene = bpy.context.scene or (bpy.data.scenes[0] if bpy.data.scenes else None)
    if scene is not None:
        option_windows.apply_new_scene(scene, options, full, before)     # the unit first: the cameras stand in it
        startup_cameras.ensure(scene, scene.view_layers[0])
    return res, own


def new_scene_display():
    """The display preferences every new scene starts with."""
    from .operators import poly_display
    poly_display.new_scene_display()       # Preferences > Display > Polygons (#731)
    from .operators import key_batch3
    key_batch3.new_scene_background()      # Preferences > Display > View > Background, Alt+B (#738)


def new_maya_scene(options=None):
    """Replace the open file with a new untitled file in the Maya layout (not from inside an operator), with the
    New Scene Options: ``options`` (the option window's values) or the saved ones and the New Scene Time. With Enable
    default scene the new file holds that file's scene (its units and time ranges are the options', like Maya) and its
    workspaces (#793)."""
    _armed[0] = False      # this load is the Maya layout: the start hook must not load it again (#47)
    from .operators import option_windows
    options, full = new_scene_options(options)
    old = bpy.context.scene
    before = option_windows.scene_units(old) if old is not None else None
    win = _window()
    from . import switch
    kept = _maya_workspace(win)
    last = _last_workspace(win)
    if win is not None and win.workspace is not None:
        # shown again by a switch to Blender (#185); from the Maya layout: the workspace before it (#307)
        name = win.workspace.name if not switch.is_maya_workspace(win.workspace) else win.workspace.get(switch.PREV_KEY)
        prev = bpy.data.workspaces.get(name) if isinstance(name, str) else None
        if prev is not None and not switch.is_maya_workspace(prev):
            switch.START_WORKSPACE["name"] = prev.name
    res, own = load_new_scene(lambda path: _read(_window(), path), options, full, before)
    from .operators import units
    scene = bpy.context.scene or (bpy.data.scenes[0] if bpy.data.scenes else None)
    if scene is not None:
        if own is None and abs(units.maya_unit(scene) - 0.01) > 1e-9:    # the layout file is in centimetres (#773)
            for ws in bpy.data.workspaces:
                if switch.is_maya_workspace(ws):
                    switch._fit_views(ws, scene)
    win = _window()
    shown = win.workspace if win is not None else None
    if shown is not None and kept is not None:
        shown = _show_workspace(win, *kept)
    elif shown is not None and last is not None and own is None:     # a default scene comes with its own workspace
        shown = _show_workspace(win, *last)
        from .ui import workspaces
        workspaces.show_dock_tab(bpy.context, shown)
    if own is not None and shown is not None and not switch.is_maya_workspace(shown):
        # a default scene saved in another layout: the Maya layout, unless files keep their own layout
        if preferences.get().maya_layout_on_open:
            from .ui import scene_carry
            shown = scene_carry.show_maya_layout(win)
        else:
            shown = None
    if shown is not None:
        # sizes, shading, Outliner, icons final before the first frame, like a switch (else timers settle them
        # one after another over the first second)
        switch._prepare_layout(win, shown, fresh=True)
    new_scene_display()
    return res


def make(context, open_layout=True):
    """Everything "Make Blender Maya" does to the kit's own settings; ``open_layout`` also loads a new Maya scene
    (only outside an operator: use ``open_layout_later`` from one)."""
    prefs = preferences.get(context)
    prefs.start_in_maya_layout = True
    prefs.welcome_done = True
    # This add-on's own settings changed: marked for Blender's Auto-Save Preferences (never saved by the kit)
    context.preferences.is_dirty = True
    if open_layout:
        new_maya_scene()


def open_layout_later():
    """Open a new file with the Maya layout once the calling operator has finished."""
    if not bpy.app.timers.is_registered(_open_layout):
        bpy.app.timers.register(_open_layout, first_interval=0.01)


def show_layout(window):
    """The Maya layout in ``window`` now: a new Maya scene when the open file is untouched (later, from a timer),
    else its layout workspace appended to the open file."""
    if window is None or bpy.app.background:
        return
    if not bpy.data.is_dirty and not bpy.data.filepath:
        open_layout_later()
    else:
        from . import switch
        switch.enter_layout(window)


class ALLSET_OT_make_maya(bpy.types.Operator):
    """Start Blender in the Maya layout from now on and show the Maya layout: a new Maya scene when the open file
    is untouched, else the Maya layout added to this file. Blender's preferences are not changed"""
    bl_idname = "allset.make_maya"
    bl_label = "Make Blender Maya"
    bl_options = {'INTERNAL'}

    open_layout: bpy.props.BoolProperty(name="Open Maya Layout", default=True, options={'SKIP_SAVE'})

    def execute(self, context):
        make(context, open_layout=False)
        if self.open_layout:
            show_layout(context.window)
        return {'FINISHED'}


class ALLSET_OT_new_maya_scene(after_steps.RowEntry, bpy.types.Operator):
    """Start a new file in the Maya layout (centimetre scene, Maya views, Status Line, shelf, Channel Box).
    A modified scene asks first: Save / Don't Save / Cancel"""
    bl_idname = "allset.new_maya_scene"
    bl_label = "New Scene in Maya Layout"
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        # Maya's "Save changes?" dialog before File > New Scene / Ctrl+N (#57; ui/save_prompt.py)
        from .ui import save_prompt
        return save_prompt.ask(context, new_maya_scene)

    def execute(self, context):
        open_layout_later()
        return {'FINISHED'}


class ALLSET_OT_maya_layout_here(bpy.types.Operator):
    """Add the Maya layout to the open file as a workspace and show it (the scenes are not changed)"""
    bl_idname = "allset.maya_layout_here"
    bl_label = "Maya Layout in This File"
    bl_options = {'INTERNAL'}

    def execute(self, context):
        from . import switch
        if switch.enter_layout(context.window) is None and not switch.is_maya_workspace(context.window.workspace):
            return {'CANCELLED'}
        return {'FINISHED'}


def _window():
    wm = bpy.context.window_manager
    return wm.windows[0] if wm and wm.windows else None


@persistent
def _on_load_post(*_args):
    if not _armed[0]:
        return
    _armed[0] = False
    try:
        prefs = preferences.get()
    except KeyError:
        return
    if prefs.start_in_maya_layout and not bpy.data.filepath and not bpy.app.background:
        open_layout_later()


def _open_layout():
    if _window() is None:
        return 0.1
    new_maya_scene()
    return None


def _disarm():
    _armed[0] = False
    return None


classes = (ALLSET_OT_make_maya, ALLSET_OT_new_maya_scene, ALLSET_OT_maya_layout_here)
_timers = (_open_layout, _disarm)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.app.handlers.load_post.append(_on_load_post)
    if bpy.app.background:
        return
    _armed[0] = True
    bpy.app.timers.register(_disarm, first_interval=0.0)


def unregister():
    for fn in _timers:
        if bpy.app.timers.is_registered(fn):
            bpy.app.timers.unregister(fn)
    if _on_load_post in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load_post)
    _armed[0] = False
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
