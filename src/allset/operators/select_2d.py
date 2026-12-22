# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya click / marquee modifiers in the Graph Editor, Dope Sheet and UV Editor.

Maya (Graph Editor / Dope Sheet / Outliner clicks): marquee Shift = toggle (XOR), Ctrl =
deselect, Ctrl+Shift = add, in all three; a click: Shift = toggle, Ctrl+Shift = add (never removes); Ctrl =
deselect in the Dope Sheet and UV Editor, but in the Graph Editor Ctrl+click acts like a plain click, and a plain
click on an already selected key keeps the selection (so several keys drag together).

Graph Editor click on a curve line away from its keys picks the whole curve, like Maya: a curve counts as selected
when any of its keys is. Plain = all its keys (a selected curve keeps the selection), Shift = all its keys, or none
when all were selected, Ctrl+Shift = add all its keys to an unselected curve, Ctrl = no change (``segment_rule``).
The curve is the one Pre-Select Highlight would show (``graph_hover.pick``); a key under the mouse wins.

Blender has toggle / SUB / ADD but no XOR box in these editors and no "add only" / "deselect" click there, so a
first-place operator per variant snapshots the selection, lets Blender's own selection run (clicks: called from here
with Blender's toggle; boxes: the keymap's own item runs after this one passes through, as mode SET) and then writes
the Maya result from the before / after states. The rules are pure set functions (``RULES``) so tests check them
without a mouse.

A marquee's kit rules (keys, tangent ends, driven keys, Prefer Selected Curves / Region Keys) all go through
``watch_marquee``: one timer waits for Blender's box to end, ``finish_marquee`` writes every rule's result in order and
makes them one undo step with Blender's box (``keep_in_undo``).
"""

from functools import partial

import bpy
from bpy.props import EnumProperty

from .. import compat, live_refs

EDITORS = {   # editor -> (area type, click operator, box operator bl_idname as listed in Window.modal_operators)
    'OUTLINER': ('OUTLINER', "outliner.item_activate", "OUTLINER_OT_select_box"),
    'GRAPH': ('GRAPH_EDITOR', "graph.clickselect", "GRAPH_OT_select_box"),
    'DOPE': ('DOPESHEET_EDITOR', "action.clickselect", "ACTION_OT_select_box"),
    'UV': ('IMAGE_EDITOR', "uv.select", "UV_OT_select_box"),
}


# --- the Maya rules on before / after selections -------------------------------------------------------------------

def rule_xor(before, after):
    """Marquee Shift: Blender ran the box as SET, so ``after`` = what the box caught; Maya toggles those."""
    return before ^ after


def rule_add(before, after):
    """Ctrl+Shift click: Blender toggled the clicked item; Maya only ever adds."""
    return before | after


def rule_deselect(before, after):
    """Ctrl click: Blender toggled the clicked item (the one that changed); Maya deselects it."""
    return before - (before ^ after)


def rule_keep(before, after):
    """Graph Editor plain / Ctrl click: Blender replaced the selection with the clicked key; on a key that was already
    selected Maya keeps the whole selection, elsewhere the replace stands."""
    if after and after <= before:
        return before
    return after


RULES = {'XOR': rule_xor, 'ADD': rule_add, 'DESELECT': rule_deselect, 'KEEP': rule_keep}


def rule_outliner_toggle(before, after, clicked):
    """Outliner Ctrl+click (Maya: a Qt toggle). Blender's extend click deselects only the active item; on a selected
    item that isn't active it just makes it active — Maya deselects it."""
    if clicked is not None and clicked in before and clicked in after:
        return after - {clicked}
    return after


# --- object selection (Outliner) -----------------------------------------------------------------------------------

def object_state():
    vl = bpy.context.view_layer
    return frozenset(o.name for o in vl.objects if o is not None and o.select_get())


def set_object_state(selected):
    for o in bpy.context.view_layer.objects:
        if o is not None and o.select_get() != (o.name in selected):
            o.select_set(o.name in selected)


# --- keyframe selection (Graph Editor / Dope Sheet) ----------------------------------------------------------------

_ANIM_COLLECTIONS = ("objects", "meshes", "shape_keys", "materials", "cameras", "lights", "scenes", "worlds",
                     "node_groups", "armatures", "curves", "lattices", "textures")


def _fcurves():
    seen = set()
    for name in _ANIM_COLLECTIONS:
        for idb in getattr(bpy.data, name, ()):
            for fc in compat.id_fcurves(idb):
                if fc.as_pointer() not in seen:
                    seen.add(fc.as_pointer())
                    yield fc


def key_items():
    """{(fcurve pointer, key index): keyframe point} for every key of the file's animation."""
    return {(fc.as_pointer(), i): kp for fc in _fcurves() for i, kp in enumerate(fc.keyframe_points)}


def key_state(items=None):
    items = key_items() if items is None else items
    return frozenset(k for k, kp in items.items() if kp.select_control_point)


def set_key_state(selected, items=None):
    items = key_items() if items is None else items
    for k, kp in items.items():
        on = k in selected
        if kp.select_control_point != on:
            kp.select_control_point = on
        if not on:
            kp.select_left_handle = kp.select_right_handle = False


# --- UV selection (UV Editor) ---------------------------------------------------------------------------------------

def _edit_meshes():
    for ob in bpy.context.scene.objects if bpy.context.scene else ():
        if ob.type == 'MESH' and ob.mode == 'EDIT':
            yield ob


def _bmesh(ob):
    import bmesh
    return bmesh.from_edit_mesh(ob.data)


def uv_sync():
    ts = bpy.context.scene.tool_settings if bpy.context.scene else None
    return bool(ts and ts.use_uv_select_sync)


def _uv_domain():
    """What one selection item is in the UV Editor: with UV sync on the mesh select mode's element ('VERT', 'EDGE',
    'FACE'); with it off the UV select mode's ('UV', 'UV_EDGE', 'UV_FACE'; shells = faces)."""
    ts = bpy.context.scene.tool_settings
    if ts.use_uv_select_sync:
        vert, edge, _face = ts.mesh_select_mode
        return 'VERT' if vert else 'EDGE' if edge else 'FACE'
    if compat.uv_island_mode(ts) or ts.uv_select_mode == 'FACE':
        return 'UV_FACE'
    return 'UV_EDGE' if ts.uv_select_mode == 'EDGE' else 'UV'


def _uv_key(name, loop, uv):
    """One UV (Maya): the corners of a mesh vertex that share a UV position move and select together."""
    p = loop[uv].uv
    return (name, loop.vert.index, round(p.x, 6), round(p.y, 6))


def uv_state():
    """UV Editor selection as items of the current select mode (``_uv_domain``): mesh vertices / edges / faces with
    UV sync on; UVs (shared position), UV edges or faces with it off. Toggling works on what the user sees picked."""
    domain = _uv_domain()
    out = set()
    for ob in _edit_meshes():
        bm = _bmesh(ob)
        if domain == 'VERT':
            out.update(('V', ob.name, v.index) for v in bm.verts if v.select)
            continue
        if domain == 'EDGE':
            out.update(('E', ob.name, e.index) for e in bm.edges if e.select)
            continue
        if domain == 'FACE':
            out.update(('F', ob.name, f.index) for f in bm.faces if f.select)
            continue
        uv = bm.loops.layers.uv.active
        if uv is None:
            continue
        for f in bm.faces:
            if domain == 'UV_FACE':
                if all(compat.uv_vert_selected(lp, uv) for lp in f.loops):
                    out.add(('F', ob.name, f.index))
                continue
            for loop in f.loops:
                if domain == 'UV':
                    if compat.uv_vert_selected(loop, uv):
                        out.add(_uv_key(ob.name, loop, uv))
                elif compat.uv_edge_selected(loop, uv):
                    out.add(frozenset((_uv_key(ob.name, loop, uv), _uv_key(ob.name, loop.link_loop_next, uv))))
    return frozenset(out)


def _set_mesh_items(bm, domain, name, selected):
    for seq in (bm.verts, bm.edges, bm.faces):
        for el in seq:
            el.select = False
    tag, seq = {'VERT': ('V', bm.verts), 'EDGE': ('E', bm.edges), 'FACE': ('F', bm.faces)}[domain]
    for el in seq:
        if (tag, name, el.index) in selected:
            el.select = True
    bm.select_flush_mode()
    compat.uv_sync_from_mesh(bm)             # 5.x: the UV Editor draws its own copy of the synced selection


def _set_uv_items(bm, uv, domain, name, selected):
    loops = [lp for f in bm.faces for lp in f.loops]
    if domain == 'UV_FACE':
        for f in bm.faces:
            compat.set_uv_face_selected(f, uv, False)
        for f in bm.faces:
            if ('F', name, f.index) in selected:
                compat.set_uv_face_selected(f, uv, True)
        return
    if domain == 'UV':
        on = {lp: _uv_key(name, lp, uv) in selected for lp in loops}
    else:                                       # a UV is picked when a picked UV edge ends on it
        edges = {lp: frozenset((_uv_key(name, lp, uv), _uv_key(name, lp.link_loop_next, uv))) in selected
                 for lp in loops}
        ends = {k for lp, picked in edges.items() if picked
                for k in (_uv_key(name, lp, uv), _uv_key(name, lp.link_loop_next, uv))}
        on = {lp: _uv_key(name, lp, uv) in ends for lp in loops}
    for lp in loops:
        compat.set_uv_vert_selected(lp, uv, on[lp])
    for lp in loops:
        picked = edges[lp] if domain == 'UV_EDGE' else (on[lp] and on[lp.link_loop_next])
        compat.set_uv_edge_selected(lp, uv, picked)
    for f in bm.faces:
        if hasattr(f, "uv_select"):
            f.uv_select = all(compat.uv_edge_selected(lp, uv) for lp in f.loops)


def set_uv_state(selected):
    import bmesh
    domain = _uv_domain()
    for ob in _edit_meshes():
        bm = _bmesh(ob)
        if domain in ('VERT', 'EDGE', 'FACE'):
            _set_mesh_items(bm, domain, ob.name, selected)
        else:
            uv = bm.loops.layers.uv.active
            if uv is None:
                continue
            _set_uv_items(bm, uv, domain, ob.name, selected)
        bmesh.update_edit_mesh(ob.data, loop_triangles=False, destructive=False)


def state(editor):
    if editor == 'OUTLINER':
        return object_state()
    return uv_state() if editor == 'UV' else key_state()


def set_state(editor, selected):
    if editor == 'OUTLINER':
        set_object_state(selected)
    elif editor == 'UV':
        set_uv_state(selected)
    else:
        set_key_state(selected)


def _redraw(context):
    for win in context.window_manager.windows:
        for area in win.screen.areas:
            if area.type in ('GRAPH_EDITOR', 'DOPESHEET_EDITOR', 'IMAGE_EDITOR', 'VIEW_3D'):
                area.tag_redraw()


# --- clicks ------------------------------------------------------------------------------------------------------------

_EDITOR_ITEMS = [(k, k.title(), "") for k in EDITORS]
_RULE_ITEMS = [(k, k.title(), "") for k in ('ADD', 'DESELECT', 'KEEP', 'CTRL', 'TOGGLE', 'SHIFT')]


def rule_ctrl(before, after):
    """Graph Editor Ctrl click: like a plain click on a key; on empty space the selection stays."""
    return before if not after else rule_keep(before, after)


RULES['CTRL'] = rule_ctrl
RULES['SHIFT'] = lambda before, after: after       # Graph Editor Shift click on a key: Blender's toggle as it is


def segment_missed(rule, before, after):
    """True when Blender's click hit no key: a plain / Ctrl click (deselect others) left nothing selected, a Shift /
    Ctrl+Shift click (extend) changed nothing."""
    return not after if rule in ('KEEP', 'CTRL') else after == before


def segment_rule(rule, before, curve):
    """Maya Graph Editor click on a curve line: ``curve`` = all keys of the clicked curve."""
    picked = bool(before & curve)
    if rule == 'KEEP':
        return before if picked else curve
    if rule == 'SHIFT':
        return before - curve if curve <= before else before | curve
    if rule == 'ADD':
        return before if picked else before | curve
    return before


def _curve_under_mouse(context, event):
    """Keys {(curve pointer, index)} of the Graph Editor curve whose line is under the mouse, empty if none."""
    from . import graph_hover
    region = context.region
    if region is None or region.type != 'WINDOW':
        return frozenset()
    ptr = graph_hover.pick(context, event.mouse_x - region.x, event.mouse_y - region.y)
    if ptr is None:
        return frozenset()
    fc = next((f for f in (getattr(context, "visible_fcurves", None) or ()) if f.as_pointer() == ptr), None)
    return frozenset((ptr, i) for i in range(len(fc.keyframe_points))) if fc is not None else frozenset()


def _select_curves(selected):
    """Curves with a selected key are selected, the others not (after a curve-line click)."""
    on = {ptr for ptr, _i in selected}
    for fc in _fcurves():
        fc.select = fc.as_pointer() in on


def _finish_click():
    p = _PENDING.pop("click", None)
    if p is None:
        return None
    # every rule leaves an unchanged selection alone, so a press nothing selected with needs no check
    after = state(p["editor"])
    if p["rule"] == 'TOGGLE':
        active = bpy.context.view_layer.objects.active
        final = rule_outliner_toggle(p["before"], after, active.name if active is not None else None)
    else:
        final = RULES[p["rule"]](p["before"], after)
    curve = p.get("curve")
    if curve and segment_missed(p["rule"], p["before"], after):
        final = segment_rule(p["rule"], p["before"], curve)
        _select_curves(final)
    if final != after:
        set_state(p["editor"], final)
        try:
            _redraw(bpy.context)
        except AttributeError:
            pass
    return None


class ALLSET_OT_select_2d_click(bpy.types.Operator):
    """Maya click modifiers in this editor (Ctrl+Shift adds, Ctrl deselects; a Graph Editor click on a selected key
    keeps the selection): remembers the selection, lets Blender's click run (the press stays free for a drag), then
    writes Maya's result"""
    bl_idname = "allset.select_2d_click"
    bl_label = "Maya Click Select"
    bl_options = {'INTERNAL'}

    editor: EnumProperty(items=_EDITOR_ITEMS, options={'SKIP_SAVE'})
    rule: EnumProperty(items=_RULE_ITEMS, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        area_type, _click, _box = EDITORS[self.editor]
        if context.area is None or context.area.type != area_type:
            return {'PASS_THROUGH'}
        _PENDING["click"] = {"editor": self.editor, "rule": self.rule, "before": state(self.editor)}
        if self.editor == 'GRAPH':
            _PENDING["click"]["curve"] = _curve_under_mouse(context, event)
        if not bpy.app.timers.is_registered(_finish_click):
            bpy.app.timers.register(_finish_click, first_interval=0.0)
        return {'PASS_THROUGH'}


# --- boxes (Shift = XOR) ------------------------------------------------------------------------------------------------

_PENDING = {}


def _last_pointer(wm):
    return wm.operators[-1].as_pointer() if len(wm.operators) else 0


def _modal_running(wm, idname):
    return any(op.bl_idname == idname for win in wm.windows for op in live_refs.running_modals(win))


# The kit rules one marquee can have, in the order their results are written: the keys (Shift toggle; it clears the
# tangents of keys it deselects), the tangent ends inside, the driven keys inside, Prefer Selected Curves / Region Keys.
MARQUEE_PARTS = ('KEYS', 'TANGENTS', 'DRIVEN', 'CURVES')
POLL = 0.02
START_TICKS = 40          # a drag that started no box by then was no marquee


def watch_marquee(context, event, idname, part, finish, ticks=START_TICKS, stale=None):
    """Run ``finish(context, props)`` (returns how much it changed) once Blender's box ``idname`` this drag starts has
    ended; ``props`` = the box operator's properties. The watchers of one drag share one entry, ``part`` (of
    ``MARQUEE_PARTS``) is this one's place. Without a box it is dropped after ``ticks`` or when ``stale()``."""
    wm = context.window_manager
    drag = (idname, context.area.as_pointer(), _last_pointer(wm), event.mouse_x, event.mouse_y,
            getattr(event, "mouse_prev_press_x", 0), getattr(event, "mouse_prev_press_y", 0))
    p = _PENDING.get("box")
    if p is None or p["drag"] != drag or p["started"]:
        p = _PENDING["box"] = {"drag": drag, "idname": idname, "last": _last_pointer(wm), "started": False, "ticks": 0,
                               "window": context.window.as_pointer(), "area": context.area.as_pointer(), "parts": {}}
    p["parts"][part] = {"finish": finish, "ticks": ticks, "stale": stale}
    if not bpy.app.timers.is_registered(_finish_box):
        bpy.app.timers.register(_finish_box, first_interval=POLL)


def _waits(part, ticks):
    return ticks < part["ticks"] and not (part["stale"] is not None and part["stale"]())


def _finish_box():
    p = _PENDING.get("box")
    if p is None:
        return None
    wm = bpy.context.window_manager
    running = _modal_running(wm, p["idname"])
    if not p["started"]:
        p["started"] = running or _last_pointer(wm) != p["last"]
        p["ticks"] += 1
        if not p["started"]:
            p["parts"] = {name: part for name, part in p["parts"].items() if _waits(part, p["ticks"])}
            if p["parts"]:
                return POLL
    if running:
        return POLL
    _PENDING.pop("box", None)
    last = wm.operators[-1] if len(wm.operators) else None
    if last is None or last.as_pointer() == p["last"] or last.bl_idname != p["idname"]:
        return None                                     # cancelled / a tweak moved keys instead: leave it
    win, area = live_refs.find_area(p["area"], p["window"])
    region = next((r for r in area.regions if r.type == 'WINDOW'), None) if area is not None else None
    if region is None:
        return None
    with bpy.context.temp_override(window=win, area=area, region=region, space_data=area.spaces.active):
        finish_marquee(bpy.context, p["parts"], last.properties)
    return None


def finish_marquee(context, parts, props):
    """Write the kit rules' results after Blender's box and keep them in its undo step. Returns how much changed."""
    changed = 0
    for name in MARQUEE_PARTS:
        if name not in parts:
            continue
        try:
            changed += int(parts[name]["finish"](context, props) or 0)
        except (AttributeError, ReferenceError, RuntimeError, TypeError, IndexError):
            continue
    if changed:
        _redraw(context)
        keep_in_undo(context)
    return changed


def keep_in_undo(context):
    """The selection the kit wrote after Blender's box, as one undo step with the box: Undo after a later command
    returns to it, one more Undo to the selection before the marquee. Edit-mode undo steps hold no keys: none there."""
    if context.mode.startswith('EDIT') or context.mode == 'PARTICLE':
        return
    from . import undo_pairs
    undo_pairs.push(context.scene, "Box Select")


def toggle_box(editor, before, context, props):
    """Shift+marquee: what Blender's box (mode Set) left selected toggles against ``before``."""
    after = state(editor)
    final = rule_xor(before, after)
    if final == after:
        return 0
    set_state(editor, final)
    return 1


class ALLSET_OT_select_2d_box(bpy.types.Operator):
    """Maya Shift+marquee = toggle: remembers the selection, Blender's box (mode Set) runs, then the box's items are
    toggled against what was selected"""
    bl_idname = "allset.select_2d_box"
    bl_label = "Maya Marquee Toggle"
    bl_options = {'INTERNAL'}

    editor: EnumProperty(items=_EDITOR_ITEMS, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        area_type, _click, box = EDITORS[self.editor]
        if context.area is None or context.area.type != area_type:
            return {'PASS_THROUGH'}
        if self.editor == 'UV' and getattr(context.space_data, "mode", 'UV') != 'UV':
            return {'PASS_THROUGH'}
        watch_marquee(context, event, box, 'KEYS', partial(toggle_box, self.editor, state(self.editor)))
        return {'PASS_THROUGH'}


def click_pending():
    """A click's Maya rule is still to be written (Outliner Ctrl+click toggle and the like)."""
    return "click" in _PENDING


classes = (ALLSET_OT_select_2d_click, ALLSET_OT_select_2d_box)


def unregister_timers():
    _PENDING.clear()
    for fn in (_finish_box, _finish_click):
        if bpy.app.timers.is_registered(fn):
            bpy.app.timers.unregister(fn)
