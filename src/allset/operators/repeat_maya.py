# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya G / Edit > Repeat / Recent Commands for every Maya command, not only key operators.

Maya: a menu item run from the UI goes into ``repeatLast``
(Create > Polygon Primitives > Cube → "CreatePolygonCube", G makes the next cube); an option window's Apply records the
command with its options (label "PolyPrimitive"); commands run by a script are not
recorded; Edit > Repeat reads ``Repeat "<label>"``; Recent Commands lists the history.

Blender's G (``screen.repeat_last``) repeats the last *registered* operator, and the kit's menu / shelf / marking-menu
commands are never registered (``marking/modal.run_action`` calls operators from Python, undo_steps.py:4-6). So the kit
keeps its own record of Maya commands (``record``) next to Blender's operator list: G repeats whichever is newer —
the kit record unless a repeatable Blender operator was registered after it. A hotkey leaves what G repeats as it
was: G after it runs the menu item, shelf button or hotbox entry that came before. Extrude is the one command whose
key G repeats too (``KEY_REPEATS``); a kit menu row or a panel button that runs a command's operator itself is
repeated like a menu item. Selection, transform, view, undo and screen operators never
count: Maya's repeatLast doesn't take selection clicks or manipulator drags; a manipulator drag on a kit node (Ctrl+E then drag) is a node edit, so
G after it extrudes the new selection (like Maya; #184).
"""

import bpy

from .. import results

MAX = 30                     # history kept (Maya's Recent Commands list is a short history)
HISTORY = []                 # oldest first: {"label", "action", "path", "mark"}; mark may also hold a launched modal's pointer
# Blender operators Maya's repeatLast never records (selection, manipulator / transform, view, undo, UI).
SKIP_PREFIXES = ("TRANSFORM_OT_", "VIEW3D_OT_view", "VIEW3D_OT_zoom", "VIEW3D_OT_move", "VIEW3D_OT_rotate",
                 "VIEW3D_OT_dolly", "VIEW3D_OT_navigate", "VIEW3D_OT_walk", "VIEW3D_OT_fly", "VIEW3D_OT_localview",
                 "ED_OT_", "SCREEN_OT_", "WM_OT_", "OUTLINER_OT_", "UI_OT_", "IMAGE_OT_view", "GRAPH_OT_view",
                 "ACTION_OT_view", "ALLSET_OT_repeat", "ALLSET_OT_hotbox", "ALLSET_OT_mm_", "ALLSET_OT_smart_extrude",
                 "ALLSET_OT_inview_", "ALLSET_OT_attribute_field_", "ALLSET_OT_node_attribute_apply",
                 "ALLSET_OT_cb_virtual_slider", "ALLSET_OT_option_editor_", "ALLSET_OT_model_channel_entry")
NO_RECORD = {"Edit/Repeat", "Edit/Recent Commands List", "Edit/Undo", "Edit/Redo"}
# Commands G does not repeat from their menu item either, like Maya: G after them runs the command before.
MENU_NO_RECORD = frozenset({"Display/Show/Show Last Hidden", "Display/Show/All Components"})
# These kit operators implement selection/display or manipulator drags, just like
# the native operators excluded above. They are UI state, not another modeling command.
NON_COMMANDS = frozenset({
    "OBJECT_OT_mode_set", "OBJECT_OT_editmode_toggle",
    "ALLSET_OT_component_mode", "ALLSET_OT_component_mask", "ALLSET_OT_hb_mask", "ALLSET_OT_toggle_sel_mode",
    "ALLSET_OT_convert_selection", "ALLSET_OT_select_convert", "ALLSET_OT_uv_component",
    "ALLSET_OT_display_mode", "ALLSET_OT_smooth_preview", "ALLSET_OT_smooth_level",
    "ALLSET_OT_frame", "ALLSET_OT_frame_all_views", "ALLSET_OT_view_history", "ALLSET_OT_view_home",
    "ALLSET_OT_toggle_quad_view", "ALLSET_OT_tumble", "ALLSET_OT_tumble_drag", "ALLSET_OT_track_view", "ALLSET_OT_nav_chord",
    "ALLSET_OT_tumble_snap_watch",
    "ALLSET_OT_nav_shift_watch",
    "ALLSET_OT_dolly", "ALLSET_OT_dolly_2d", "ALLSET_OT_nav_2d",
    "ALLSET_OT_box_zoom", "ALLSET_OT_camera_mode_toggle",
    "ALLSET_OT_component_scale", "ALLSET_OT_live_translate",
    "ALLSET_OT_pivot_translate", "ALLSET_OT_pivot_rotate", "ALLSET_OT_pivot_pick",
    "ALLSET_OT_pivot_exit", "ALLSET_OT_pivot_option", "ALLSET_OT_menu_tool", "ALLSET_OT_last_tool",
    "ALLSET_OT_bridge_ramp", "ALLSET_OT_bridge_path",
    "ALLSET_OT_bridge_upgrade",
    "ALLSET_OT_history_rebind", "ALLSET_OT_history_rebind_apply",
    "ALLSET_OT_time_undo_step",      # the undo step of a time move: not its command
})


# A pick is never what G repeats, in whatever editor it is made (``selects``): operators named select, and these.
SELECT_WORDS = frozenset({"select", "deselect", "clickselect"})
SELECTION_CLICKS = frozenset({
    "ALLSET_OT_outliner_tree_click", "ALLSET_OT_outliner_tree_walk", "ALLSET_OT_pick_walk",
    "ALLSET_OT_pick_walk_component", "ALLSET_OT_pick_walk_joint", "ALLSET_OT_cb_make_lead", "ALLSET_OT_le_pick",
    "ALLSET_OT_loop_pick", "ALLSET_OT_uv_loop_pick", "ALLSET_OT_uv_shell_pick", "ALLSET_OT_graph_channel_click",
    "ALLSET_OT_hs_item", "ALLSET_OT_mm_node", "ALLSET_OT_mm_clear_selection", "ALLSET_OT_image_plane_attributes",
    "ALLSET_OT_ae_map_goto", "MESH_OT_shortest_path_pick", "UV_OT_shortest_path_pick", "ANIM_OT_channels_click",
})
NOT_A_PICK = frozenset({"ALLSET_OT_create_quick_select_set"})        # makes a set: a command


# Like Maya, a command's hotkey leaves what G repeats as it was (S, Ctrl+D, Ctrl+B, H ...): the menu item is repeated,
# the key is not. The commands whose key G repeats as well:
KEY_REPEATS = frozenset({"ALLSET_OT_extrude"})
ITEM_KEYS = frozenset({"ALLSET_OT_component_command", "ALLSET_OT_menu_whole_mesh"})    # they run the menu item ``item``
_read_inside = [False]       # the menu item that runs now has read a file
_MENU_OPS = set()            # class names of the kit operators a Maya menu item runs


def selects(idname):
    """This operator only picks: a click in a view or an editor, a pick walk, a Select command."""
    if idname in NOT_A_PICK:
        return False
    name = idname.partition("_OT_")[2]
    return idname in SELECTION_CLICKS or name.startswith("select") or not SELECT_WORDS.isdisjoint(name.split("_"))


def _node_edits():
    """bl_idnames of the operators that change a kit history node's values (manipulator, In-View Editor, Channel
    Box INPUTS). Maya's G runs the command again on the new selection, it never repeats a node edit (#184)."""
    from . import extrude
    return {"ALLSET_OT_" + spec.edit_op for spec in extrude.SPECS.values() if spec.edit_op}


def repeatable(idname):
    """Would Maya's G repeat this Blender operator (bl_idname 'MESH_OT_extrude' style)?"""
    return not (idname in NON_COMMANDS or selects(idname)
                or idname.startswith(SKIP_PREFIXES) or idname in _node_edits())


def _command(action):
    """Resolve item wrappers to their command, keeping tool/UI actions out.

    Resolve item wrappers so Select > All and RMB > Face do not replace an
    extrusion, while a wrapped modeling command still records its saved action.
    """
    from ..ui import menu_map
    seen = set()
    while True:
        spec = menu_map.normalize(action)
        if spec is None or spec[0] not in {"op", "v3d"}:
            return None
        _kind, target, props = spec
        if target not in {"allset.menu_item", "allset.component_command", "allset.menu_whole_mesh"}:
            break
        item = props.get("item")
        if item in seen:
            return None
        seen.add(item)
        action = menu_map.MAP.get(item)
    return target


def _recordable(action):
    """Apply the same command filter to menu/shelf actions as to key operators."""
    target = _command(action)
    if target is None:
        return False
    # Smart Extrude explicitly saves a completed operation with its final values;
    # its registered drag helper remains excluded from Blender's history.
    if target == "allset.smart_extrude":
        return True
    namespace, name = target.split(".", 1)
    return repeatable(namespace.upper() + "_OT_" + name)


def _class_of(action):
    """'ALLSET_OT_extrude' for the command ``action`` runs (item wrappers resolved), or None."""
    target = _command(action)
    if target is None or "." not in target:
        return None
    namespace, name = target.split(".", 1)
    return namespace.upper() + "_OT_" + name


def key_repeats(action):
    """Does G repeat the command of ``action`` when its hotkey ran it?"""
    return _class_of(action) in KEY_REPEATS


# Commands of the Create menu that work on what is selected or change what the file has: not kept over a file read.
NOT_ONLY_NEW = {
    "allset.create_set": "holds the selection",
    "allset.create_quick_select_set": "holds the selection",
    "allset.sweep_mesh": "works on the selected curves",
    "allset.dome_light": "replaces the World's image",
    "allset.stereo_camera": "turns the scene's stereoscopy on",
}


def outlives_load(action, path=None):
    """Does G still repeat the command ``action`` (its menu item ``path``) in the file read next? Only one of the
    Create menu that makes something new: any other would work on what the file has selected, or write a file."""
    from ..marking import modal
    from ..ui import menu_map
    item = (menu_map.normalize(action) or (None, None, {}))[2].get("item")       # an entry that runs a menu item
    return (any(p is not None and p.startswith("Create/") for p in (path, item, modal.menu_item_of(action)))
            and _command(action) not in NOT_ONLY_NEW)


def _menu_command(idname):
    """Does a Maya menu item run this kit operator (class name)?"""
    if not _MENU_OPS:
        from ..ui import menu_map
        for action in menu_map.MAP.values():
            try:
                spec = menu_map.normalize(action)
            except (TypeError, ValueError, IndexError, KeyError, AttributeError):
                continue
            if spec is not None and spec[0] in ("op", "v3d") and spec[1].startswith("allset."):
                _MENU_OPS.add("ALLSET_OT_" + spec[1].split(".", 1)[1])
    return idname in _MENU_OPS


def _operator_repeatable(op):
    """Would G repeat this operator of Blender's list? A menu command's operator is listed there when its key ran
    it (a menu, shelf, marking menu or hotbox run is never registered), and a key is repeated only for the
    commands of ``KEY_REPEATS``; or when a kit menu row or a button ran it and said so (``as_row``,
    ``after_steps.RowEntry``), which is repeated like a menu item. Operators no menu item runs count as before."""
    idname = op.bl_idname
    if not repeatable(idname):
        return False
    if idname in ITEM_KEYS:
        return key_repeats(("item", op.properties.item))
    if _menu_command(idname):
        return idname in KEY_REPEATS or bool(getattr(op.properties, "as_row", False))
    return True


def _mark(context=None):
    """(count, pointer) of Blender's newest registered operator: what was there when a kit record was made."""
    wm = (context or bpy.context).window_manager
    ops = wm.operators if wm is not None else ()
    return (len(ops), ops[-1].as_pointer()) if len(ops) else (0, 0)


def record(label, action, path=None, context=None, operator=None, key=False):
    """A Maya command finished or started a modal tool: remember it for G. ``operator``: the operator instance that
    ran it as its own entry (a key, a kit menu row, a button), which Blender lists as registered when it returns:
    that entry is this record, not a newer command. ``key``: its hotkey ran it: recorded only for the commands of
    ``KEY_REPEATS``."""
    read, _read_inside[0] = _read_inside[0], False
    item = path
    if item is None and isinstance(action, tuple) and len(action) == 2 and action[0] == "item":
        item = action[1]                     # a shelf or marking menu entry that runs the menu item
    if item in NO_RECORD or item in MENU_NO_RECORD or not _recordable(action):
        return
    if key and not key_repeats(action):
        return
    if read and not outlives_load(action, path):
        HISTORY.clear()                      # File > New Scene from its menu item: it read the file itself
        return
    entry = {"label": label or "Maya Command", "action": action, "path": path, "mark": _mark(context)}
    if operator is not None:
        entry["mark"] += (operator.as_pointer(),)
    # A modal command registers only when it ends; G must replay its invocation, not its EXEC-only history entry.
    window = (context or bpy.context).window
    idname = _class_of(action)
    if window is not None:
        from .. import live_refs
        entry["mark"] += tuple(op.as_pointer() for op in live_refs.running_modals(window) if op.bl_idname == idname)
    if HISTORY and HISTORY[-1]["action"] == action and HISTORY[-1]["path"] == path:
        live = {op.as_pointer() for op in (context or bpy.context).window_manager.operators if op.bl_idname == idname}
        entry["mark"] += tuple(ptr for ptr in HISTORY[-1]["mark"][2:]
                               if ptr in live and ptr not in entry["mark"][2:])
        HISTORY[-1] = entry          # the same command again: one row, newest position
    else:
        HISTORY.append(entry)
    del HISTORY[:-MAX]


def _blender_after(context, mark, action=None):
    """Newest repeatable Blender operator registered after ``mark`` (index in wm.operators), or None."""
    ops = context.window_manager.operators
    for i in range(len(ops) - 1, -1, -1):
        op = ops[i]
        if mark is not None and (op.as_pointer() == mark[1] or
                                 (op.as_pointer() in mark[2:] and
                                  op.bl_idname.replace("_OT_", ".").lower() == _command(action))):
            return None
        if _operator_repeatable(op):
            return i
    return None


def last(context):
    """("kit", entry) / ("blender", operator index) / None: what G repeats now."""
    entry = HISTORY[-1] if HISTORY else None
    idx = _blender_after(context, entry["mark"] if entry else None, entry["action"] if entry else None)
    if idx is not None:
        return ("blender", idx)
    return ("kit", entry) if entry else None


def label(context):
    """Edit > Repeat label: Maya 'Repeat "<label>"', plain "Repeat" when there is nothing to repeat."""
    what = last(context)
    if what is None:
        return "Repeat"
    if what[0] == "kit":
        return f'Repeat "{what[1]["label"]}"'
    return f'Repeat "{context.window_manager.operators[what[1]].bl_label}"'


def run_entry(context, entry):
    from ..marking.modal import run_action
    return run_action(context, entry["action"], path=entry["path"])


def run_blender(context, index, undo=True):
    """Repeat Blender's registered operator ``index`` (screen.repeat_history counts like wm.operators)."""
    ops = context.window_manager.operators
    if index == len(ops) - 1:
        bpy.ops.screen.repeat_last('EXEC_DEFAULT', undo)
    else:
        bpy.ops.screen.repeat_history('EXEC_DEFAULT', undo, index=index)
    # Blender's screen.repeat_last returns CANCELLED even after a successful
    # replay, to keep the wrapper itself out of the operator/undo history.
    return {'FINISHED'}


def repeat(context, inside_undo_op=False):
    """Maya G. ``inside_undo_op``: called from an UNDO operator (Shift+G), which makes the undo step itself."""
    what = last(context)
    if what is None:
        return None
    if what[0] == "kit":
        if inside_undo_op:
            from .. import undo_steps
            with undo_steps.nested():
                return run_entry(context, what[1])
        return run_entry(context, what[1])
    return run_blender(context, what[1], undo=not inside_undo_op)


def recent(context, limit=15):
    """Recent Commands rows, newest first: (kind, key, label) — kit records and repeatable Blender operators in the
    order they happened (a kit record sits after the Blender operator that was newest when it was made)."""
    ops = context.window_manager.operators
    by_ptr = {op.as_pointer(): i for i, op in enumerate(ops)}
    rows = []
    for k, entry in enumerate(HISTORY):
        pos = max((by_ptr.get(ptr, -1) for ptr in entry["mark"][1:]), default=-1)
        rows.append((pos + 0.5, ("kit", k, entry["label"])))
    modal_ptrs = {(ptr, _command(entry["action"])) for entry in HISTORY for ptr in entry["mark"][2:]}
    rows += [(i, ("blender", i, op.bl_label)) for i, op in enumerate(ops)
             if (op.as_pointer(), op.bl_idname.replace("_OT_", ".").lower()) not in modal_ptrs
             and _operator_repeatable(op)]
    rows.sort(key=lambda r: r[0], reverse=True)
    return [r[1] for r in rows[:limit]]


class ALLSET_OT_repeat_last(bpy.types.Operator):
    """Repeat the last command: menu, shelf and marking-menu items too (Maya G)"""
    bl_idname = "allset.repeat_last"
    bl_label = "Repeat Last"
    # neither REGISTER (G must not become the command G repeats) nor UNDO (the repeated command makes the step)
    bl_options = set()

    def execute(self, context):
        try:
            res = repeat(context)
        except RuntimeError as ex:
            from . import maya_errors
            maya_errors.report_nested(self, ex)       # a Maya Error stays an Error
            return {'CANCELLED'}
        if res is None:
            results.result(self, "Nothing to repeat")
            return {'CANCELLED'}
        # A repeated command may start its own modal handler. This wrapper does
        # not own that handler, so it finishes while the command keeps running.
        return {'CANCELLED'} if res == {'CANCELLED'} else {'FINISHED'}


class ALLSET_OT_repeat_item(bpy.types.Operator):
    """Run a Recent Commands entry again"""
    bl_idname = "allset.repeat_item"
    bl_label = "Repeat Command"
    bl_options = {'INTERNAL'}

    kind: bpy.props.StringProperty(options={'SKIP_SAVE'})
    index: bpy.props.IntProperty(options={'SKIP_SAVE'})

    def execute(self, context):
        try:
            if self.kind == "kit":
                if not 0 <= self.index < len(HISTORY):
                    return {'CANCELLED'}
                entry = HISTORY[self.index]
                res = run_entry(context, entry)
                if isinstance(res, set) and 'FINISHED' in res:
                    record(entry["label"], entry["action"], entry["path"], context)
            else:
                res = run_blender(context, self.index)
        except RuntimeError as ex:
            from . import maya_errors
            maya_errors.report_nested(self, ex)       # a Maya Error stays an Error
            return {'CANCELLED'}
        return {'FINISHED'} if isinstance(res, set) and 'FINISHED' in res else {'CANCELLED'}


class ALLSET_MT_recent_commands(bpy.types.Menu):
    """Maya Recent Commands: click one to run it again (newest first)"""
    bl_idname = "ALLSET_MT_recent_commands"
    bl_label = "Recent Commands"

    def draw(self, context):
        layout = self.layout
        rows = recent(context)
        if not rows:
            layout.label(text="No recent commands")
        for kind, key, text in rows:
            op = layout.operator(ALLSET_OT_repeat_item.bl_idname, text=text)
            op.kind, op.index = kind, key


classes = (ALLSET_OT_repeat_last, ALLSET_OT_repeat_item, ALLSET_MT_recent_commands)


@bpy.app.handlers.persistent
def _before_load(*_args):
    """G repeats a command of the Create menu in the file read next (``outlives_load``); after any other one, and after
    an operator of Blender's list, which the read empties, there is nothing to repeat, not an older command."""
    now = last(bpy.context)
    kept = now is not None and now[0] == "kit" and outlives_load(now[1]["action"], now[1]["path"])
    HISTORY[:] = [entry for entry in HISTORY if kept and outlives_load(entry["action"], entry["path"])]


@bpy.app.handlers.persistent
def _on_load(*_args):
    """Like Maya, a new scene and an opened file leave what G repeats as it was; G runs the command in the new file
    (but see ``outlives_load``)."""
    from .. import undo_steps
    _read_inside[0] = undo_steps.depth() > 0
    mark = _mark()           # the operators listed before the file was read are gone
    for entry in HISTORY:
        entry["mark"] = mark


def register_handlers():
    bpy.app.handlers.load_pre.append(_before_load)
    bpy.app.handlers.load_post.append(_on_load)


def unregister_handlers():
    if _before_load in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(_before_load)
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    _read_inside[0] = False
    HISTORY.clear()
