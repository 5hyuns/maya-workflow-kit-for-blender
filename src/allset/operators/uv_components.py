# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya UV components on Blender's UV Editor: ``allset.uv_component`` (open the UV Editor, Vertex / Edge / Face / UV /
UV Edge / UV Face / UV Shell), the kit's UV component mode per scene (``in_uv_mode``), ``find_uv_editor`` /
``prepare`` and ``mesh_selection_wanted`` (which selection a UV edge command reads). The mode switch itself, with each
type's own selection, is operators/mode_selection.py; the UV Shell mask is operators/uv_shell_select.py.
"""

import bmesh
import bpy
from bpy.app.handlers import persistent
from bpy.props import EnumProperty

from .. import after_steps
from .. import compat, update_summary
from .uv_islands import _edit_meshes, picked_anywhere, sync


def _in_uv_editor(context):
    from ..ui import shelf          # the Status Line / Shelf strips are Image Editors too, never the UV Editor
    area = getattr(context, "area", None)
    return area is not None and area.ui_type == 'UV' and not shelf.is_kit_row(area.spaces.active)


def mesh_selection_wanted(context):
    """True when a UV edge / UV command reads the mesh selection (else the per-corner UV selection). Maya has one
    component selection for the viewport and the UV Editor: with UV Sync Selection off, a command run outside the
    UV Editor and outside the kit's UV component mode (the main UV menu or the hotbox in the 3D View) takes the
    edges / vertices the 3D View shows selected when no UV is picked."""
    if sync(context):
        return True
    if in_uv_mode(context.scene) or _in_uv_editor(context):
        return False
    return not picked_anywhere(context, synced=False)


# --- UV Editor and UV components --------------------------------------------------------------------

COMPONENTS = (('VERTEX', "Vertex", "Mesh vertices (UV Sync Selection on)"),
              ('EDGE', "Edge", "Mesh edges (UV Sync Selection on)"),
              ('FACE', "Face", "Mesh faces (UV Sync Selection on)"),
              ('UV', "UV", "UVs picked apart from the mesh (UV Sync Selection off)"),
              ('UV_EDGE', "UV Edge", "UV edges picked apart from the mesh (UV Sync Selection off)"),
              ('UV_FACE', "UV Face", "UV faces picked apart from the mesh (UV Sync Selection off)"),
              ('SHELL', "UV Shell", "Maya UV Shell mask: a click / box picks whole UV shells (faces), 3D View and UV Editor"),
              ('OPEN', "Open", "Only open the UV Editor"))

# UV-only components: Blender's UV select mode with UV Sync Selection off
UV_SELECT_MODES = {'UV': 'VERTEX', 'UV_EDGE': 'EDGE', 'UV_FACE': 'FACE'}



def find_uv_editor(context):
    from ..ui import shelf          # the Status Line / Shelf strips are Image Editors too, never the UV Editor
    for win in context.window_manager.windows:
        for area in win.screen.areas:
            if area.ui_type == 'UV' and not shelf.is_kit_row(area.spaces.active):
                return win, area
    return None, None


def in_uv_editor(context):
    from ..ui import shelf
    area = context.area
    return area is not None and area.ui_type == 'UV' and not shelf.is_kit_row(area.spaces.active)


def set_uv_editor_tool(context, idname, tries=20):
    """Pick the UV Editor tool ``idname`` from anywhere (a menu run over the 3D View, the shelf): the tool is set in
    the open UV Editor, which opens first when there is none (the UV tool works in the UV Editor)."""
    win, area = find_uv_editor(context)
    if area is None:
        res = bpy.ops.allset.open_editor(ui_type='UV')
        if 'FINISHED' not in res:
            return res
        win, area = find_uv_editor(context)
    if area is None:
        # the new window opens on a later tick: set the tool once it is there
        def later(left=[tries]):
            w, a = find_uv_editor(bpy.context)
            if a is not None:
                _tool_set_in(w, a, idname)
                return None
            left[0] -= 1
            return 0.1 if left[0] > 0 else None
        bpy.app.timers.register(later, first_interval=0.1)
        return {'FINISHED'}
    return _tool_set_in(win, area, idname)


def _tool_set_in(win, area, idname):
    region = next((r for r in area.regions if r.type == 'WINDOW'), None)
    with bpy.context.temp_override(window=win, screen=win.screen, area=area, region=region):
        return bpy.ops.wm.tool_set_by_id(name=idname, space_type='IMAGE_EDITOR')


def prepare(context):
    """Edit mode on the active mesh with UV Sync Selection on (the UVs show in the UV Editor at once); UV and UV Shell
    mode show them already and stay."""
    from . import mode_selection
    ob = context.view_layer.objects.active
    if ob is None or ob.type != 'MESH':
        return False
    if ob.mode != 'EDIT':
        if not ob.visible_get():
            return False        # a hidden mesh can't enter Edit Mode: the UV Editor just opens
        if not ob.select_get():
            ob.select_set(True)
        if not mode_selection.into_edit(context):
            return False
    if mode_selection.current(context) not in ('UV', 'SHELL'):
        sync_on(context.scene.tool_settings)
    return True


def sync_on(ts):
    """UV Sync Selection on, the UV selection drawn the way the component takes UVs (``match_sticky``)."""
    ts.use_uv_select_sync = True
    match_sticky(ts)


def match_sticky(ts):
    """With UV Sync Selection on, the UVs a pick shows as selected, like Maya's components: a picked vertex / edge is
    drawn (and used) on every shell that has it (sticky Shared Vertex), a picked face shows only its own UVs
    (Blender's sticky Shared Location, which keeps the clicked shell's UVs apart). Call after a mesh select mode
    change; nothing while UV Sync Selection is off."""
    want = _sticky_wanted(ts)
    if want is not None:
        ts.uv_sticky_select_mode = want


def _sticky_wanted(ts):
    """The sticky mode ``match_sticky`` sets, None when it would set nothing (UV Sync Selection off, or already
    set: a write is an update; or a move in the UV Editor holds it)."""
    from .uv_selection import HELD
    if not ts.use_uv_select_sync or HELD:
        return None
    vert, edge, _face = ts.mesh_select_mode
    want = 'SHARED_VERTEX' if vert or edge else 'SHARED_LOCATION'
    return want if ts.uv_sticky_select_mode != want else None


# Blender's own ways of changing the select mode (header buttons, keys in Blender mode, a script) keep the sticky
# mode matched too. A script's write reaches the message bus; Blender's Select Mode operator (the header buttons,
# its keys) doesn't, but it updates the mesh: the depsgraph handler catches that one (#684: Face mode with the
# vertex sticky mode moved the UVs of the neighbouring faces with the picked face).
_WATCH = object()
_SEEN = {}          # scene pointer -> (mesh select mode, UV Sync Selection) the handler saw last


@persistent
def _on_depsgraph(scene, _depsgraph=None):
    # only on a select mode change: a sticky mode picked by hand in the header stays
    try:
        ts = scene.tool_settings
        now = (tuple(ts.mesh_select_mode), ts.use_uv_select_sync)
        key = scene.as_pointer()
        before = _SEEN.get(key)
        if before != now:
            _SEEN[key] = now
            if before is not None and before[1] and not now[1]:
                _sticky_after_sync_off(ts)
            elif _sticky_wanted(ts) is not None:
                update_summary.wrote()
                match_sticky(ts)
    except (AttributeError, ReferenceError, RuntimeError):
        pass


def _sticky_after_sync_off(ts):
    """UV Sync Selection turned off (the header button, a script): the sticky mode ``sync_off`` sets, so a click picks
    only the UVs at that place, not the same vertex's UVs on the other shells."""
    if ts.uv_sticky_select_mode != 'SHARED_LOCATION':
        update_summary.wrote()
        ts.uv_sticky_select_mode = 'SHARED_LOCATION'


def _on_select_mode():
    try:
        match_sticky(bpy.context.scene.tool_settings)
    except (AttributeError, ReferenceError):
        pass


def _on_sync():
    try:
        ts = bpy.context.scene.tool_settings
        if ts.use_uv_select_sync:
            match_sticky(ts)
        else:
            _sticky_after_sync_off(ts)
    except (AttributeError, ReferenceError):
        pass


def _subscribe():
    bpy.msgbus.clear_by_owner(_WATCH)
    bpy.msgbus.subscribe_rna(key=(bpy.types.ToolSettings, "mesh_select_mode"), owner=_WATCH, args=(),
                             notify=_on_select_mode)
    bpy.msgbus.subscribe_rna(key=(bpy.types.ToolSettings, "use_uv_select_sync"), owner=_WATCH, args=(),
                             notify=_on_sync)


@persistent
def _on_load(*_args):
    _subscribe()


def register_sticky_watch():
    _subscribe()
    bpy.app.handlers.load_post.append(_on_load)
    bpy.app.handlers.depsgraph_update_post.append(_on_depsgraph)


def unregister_sticky_watch():
    bpy.msgbus.clear_by_owner(_WATCH)
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    if _on_depsgraph in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_depsgraph)
    _SEEN.clear()


def sync_off(ts):
    """UV Sync Selection off for the kit's UV components; sticky back to Blender's Shared Location (UVs at one place
    of one vertex are picked together)."""
    ts.use_uv_select_sync = False
    ts.uv_sticky_select_mode = 'SHARED_LOCATION'


# Scenes the kit's UV component (F12, the UV / UV Edge / UV Face / island modes) put in UV mode: the 3D View then
# shows the UV selection. UV Sync Selection off alone doesn't mean UV mode (the Maya layout scene starts with it off).
_UV_MODE = set()         # scene pointers


def in_uv_mode(scene):
    """The kit's UV component mode is on in ``scene`` (and UV Sync Selection is still off)."""
    return (scene is not None and scene.as_pointer() in _UV_MODE
            and not scene.tool_settings.use_uv_select_sync)


def forget_uv_mode():
    """After a file load: scene pointers may be reused."""
    _UV_MODE.clear()


def leave_uv_mode(context):
    """UV Sync Selection back on and the mesh selection from before UV / UV Shell mode back."""
    from . import mode_selection
    mode_selection.leave_uv(context)


def set_component(context, mode, convert=False):
    """The component type ``mode`` (COMPONENTS, or 'ISLAND' = Blender's UV island selection for Move UV Shell);
    ``convert``: the caller writes the selection itself."""
    from . import mode_selection
    return mode_selection.switch(context, {'VERTEX': 'VERT'}.get(mode, mode), convert)


class ALLSET_OT_uv_component(after_steps.RowEntry, bpy.types.Operator):
    """Maya UV components: open the UV Editor (once) and pick Vertex / Edge / Face / UV / UV Shell there.
    Blender picks UVs in the UV Editor only"""
    bl_idname = "allset.uv_component"
    bl_label = "UV Component"
    bl_options = {'UNDO'}

    mode: EnumProperty(items=COMPONENTS, name="Component", default='UV')
    # a key in the Image Editor's keymap: only with the mouse over the UV Editor (Maya's F9 - F12 there), other Image
    # Editors keep the key
    editor_only: bpy.props.BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        ob = context.view_layer.objects.active if context.view_layer else None
        target = getattr(context.window_manager, "allset_mm_target", "")
        return (ob is not None and ob.type == 'MESH') or bool(target)

    def invoke(self, context, event):
        if self.editor_only and not _in_uv_editor(context):
            return {'PASS_THROUGH'}
        return self.execute(context)

    def execute(self, context):
        target = bpy.data.objects.get(getattr(context.window_manager, "allset_mm_target", "") or "")
        if target is not None and target.type == 'MESH' and context.mode == 'OBJECT':
            for o in context.selected_objects:
                if o is not target:
                    o.select_set(False)
            target.select_set(True)
            context.view_layer.objects.active = target
        from . import mode_selection
        ob = context.view_layer.objects.active
        if self.mode != 'OPEN' and ob is not None and ob.type == 'MESH' and ob.mode != 'EDIT' \
                and mode_selection.refused(self, context, ob):
            return {'CANCELLED'}
        if not prepare(context):
            self.report({'WARNING'}, "Select a mesh")
            return {'CANCELLED'}
        # Maya's UV Shell mask picks shells in the 3D View too: no UV Editor needed
        if (self.mode != 'SHELL' and find_uv_editor(context)[1] is None and context.window is not None
                and not bpy.app.background):
            bpy.ops.allset.open_editor(ui_type='UV')
        if self.mode != 'OPEN':
            set_component(context, self.mode)
        return {'FINISHED'}
