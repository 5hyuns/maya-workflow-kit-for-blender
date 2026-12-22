# SPDX-License-Identifier: GPL-3.0-or-later
"""The one way in and out of the component modes: every key, marking menu, Status Line button and the UV Editor go
through here, so a mode does the same thing whichever way it is entered.

Like Maya, each component type (Vertex, Edge, Face, UV) keeps its own selection on each mesh (#750): switching the
type shows what was picked in it before and converts nothing, also after a trip to Object Mode; a type entered for the
first time starts with nothing picked. The rest follows Maya too:

- A Convert Selection command makes its result the new type's selection; the type converted from keeps its own.
- UV Shell mode always starts with nothing picked; the faces picked in it are added to Face mode's selection.
- Multi-Component mode goes on with the selection shown; leaving it adds what was picked to each type's selection.
- A changed mesh (other element counts) keeps nothing for the other types.

Entry points: ``switch`` (a component type), ``toggle`` / ``enter_components`` / ``leave_components`` (F8, the Status
Line's buttons), ``current``, ``remember`` (a command that converts the selection itself), ``leave_uv``, ``forget``."""

import bmesh
import bpy

from .. import compat

KINDS = ("VERT", "EDGE", "FACE")
MASKS = {"VERT": (True, False, False), "EDGE": (False, True, False), "FACE": (False, False, True),
         "MULTI": (True, True, True)}
UV_KINDS = ("UV", "UV_EDGE", "UV_FACE", "ISLAND")      # one UV selection, UV Sync Selection off
_kept = {}      # mesh session_uid -> {"counts", "shown": the type shown last, "VERT" / "EDGE" / "FACE" / "UV": picks}
_before_uv = {}     # scene pointer -> the mesh component type shown before UV / UV Shell mode


def single_kind(select_mode):
    """'VERT' / 'EDGE' / 'FACE' when exactly one mesh select mode is on, else None."""
    on = [k for k, v in zip(KINDS, select_mode) if v]
    return on[0] if len(on) == 1 else None


def _mesh_kind(context):
    return single_kind(tuple(context.scene.tool_settings.mesh_select_mode)) or "MULTI"


def current(context):
    """The component type of the mode shown now: a KINDS name, 'MULTI', 'UV' or 'SHELL'."""
    from . import uv_shell_select
    from .uv_components import in_uv_mode
    if uv_shell_select.flag(context):
        return "SHELL"
    return "UV" if in_uv_mode(context.scene) else _mesh_kind(context)


# --- each type's own selection --------------------------------------------------------------------------------

def _counts(bm):
    return len(bm.verts), len(bm.edges), len(bm.faces)


def _seq(bm, kind):
    return {"VERT": bm.verts, "EDGE": bm.edges, "FACE": bm.faces}[kind]


def _edit_meshes(context):
    return [ob for ob in getattr(context, "objects_in_mode_unique_data", ()) or () if ob.type == 'MESH']


def _record(ob, bm):
    """What is kept for the mesh of ``ob``, emptied when its elements changed."""
    counts = _counts(bm)
    rec = _kept.get(ob.data.session_uid)
    if rec is None or rec["counts"] != counts:
        rec = _kept[ob.data.session_uid] = {"counts": counts}
    return rec


def _picked_uvs(bm):
    """((face index, corner), ...) of the picked UVs and of the picked UV edges."""
    uv = bm.loops.layers.uv.active
    if uv is None:
        return set(), set()
    verts, edges = set(), set()
    for f in bm.faces:
        if f.hide:
            continue
        for i, lp in enumerate(f.loops):
            if compat.uv_vert_selected(lp, uv):
                verts.add((f.index, i))
            if compat.uv_edge_selected(lp, uv):
                edges.add((f.index, i))
    return verts, edges


def _split(bm):
    """Multi-Component mode's selection by type: the faces, the edges and the vertices that belong to no picked face /
    edge."""
    faces = {f.index for f in bm.faces if f.select}
    edges = {e.index for e in bm.edges if e.select and not any(f.select for f in e.link_faces)}
    verts = {v.index for v in bm.verts if v.select and not any(e.select for e in v.link_edges)
             and not any(f.select for f in v.link_faces)}
    return {"VERT": verts, "EDGE": edges, "FACE": faces}


def _keep(ob, kind):
    bm = bmesh.from_edit_mesh(ob.data)
    rec = _record(ob, bm)
    rec["shown"] = kind
    if kind in KINDS:
        rec[kind] = {el.index for el in _seq(bm, kind) if el.select}
    elif kind == "UV":
        rec["UV"] = _picked_uvs(bm)
    elif kind == "SHELL":
        rec["FACE"] = rec.get("FACE", set()) | {f.index for f in bm.faces if f.select}
    else:
        for name, picked in _split(bm).items():
            rec[name] = rec.get(name, set()) | picked


def remember(context):
    """Keep the selection shown now for its component type. A command that converts the selection and changes the type
    itself calls this first."""
    if context.mode != 'EDIT_MESH':
        return
    kind = current(context)
    for ob in _edit_meshes(context):
        _keep(ob, kind)


def _write(ob, bm, kind, chosen, flush=True):
    """Exactly ``chosen`` (indices of ``kind``) picked on ``ob``."""
    for seq in (bm.verts, bm.edges, bm.faces):      # all off first: a face's ``select = False`` keeps no vertex
        for el in seq:
            el.select = False
    seq = _seq(bm, kind)
    seq.ensure_lookup_table()
    for i in chosen:
        if not seq[i].hide:
            seq[i].select_set(True)
    bm.select_history.clear()
    if flush:
        bm.select_mode = {kind}
        bm.select_flush_mode()
    compat.uv_sync_from_mesh(bm)
    bmesh.update_edit_mesh(ob.data, loop_triangles=False, destructive=False)


def _show(ob, kind, flush=True):
    bm = bmesh.from_edit_mesh(ob.data)
    rec = _record(ob, bm)
    rec["shown"] = kind
    if kind in KINDS:
        _write(ob, bm, kind, rec.get(kind, ()), flush)
    elif kind == "SHELL":
        _write(ob, bm, "FACE", ())
        rec["shown"] = kind
    elif kind == "UV" and "UV" in rec:
        uv = bm.loops.layers.uv.active
        if uv is None:
            return
        verts, edges = rec["UV"]
        for f in bm.faces:
            for i, lp in enumerate(f.loops):
                compat.set_uv_vert_selected(lp, uv, (f.index, i) in verts)
        for f in bm.faces:
            for i, lp in enumerate(f.loops):
                compat.set_uv_edge_selected(lp, uv, (f.index, i) in edges)
        bmesh.update_edit_mesh(ob.data, loop_triangles=False, destructive=False)


def forget():
    """After a file load: the meshes belong to another file."""
    _kept.clear()
    _before_uv.clear()


# --- in and out of the component modes --------------------------------------------------------------------------

def live_text(ob):
    return f"{ob.name} is live: turn off Make Live to edit its components."


def refused(op, context, ob):
    """Report on ``op`` why the components of ``ob`` can't be edited (hidden, live) and return True, else False."""
    from . import live, maya_errors
    if maya_errors.refuse_hidden(op, ob):        # Blender can't edit a hidden object (#187)
        return True
    if ob is not None and live.contains(context.scene, ob):
        op.report({'WARNING'}, live_text(ob))
        return True
    return False


def left_in_edit(context):
    """Objects in Edit Mode while the active object is not (#782): the view still shows their components."""
    vl = getattr(context, "view_layer", None)
    if vl is None or context.mode != 'OBJECT':
        return []
    return [o for o in vl.objects if o.mode == 'EDIT' and o is not vl.objects.active]


def leave_components(context):
    """Object Mode on every object that shows components; the active object stays the active one."""
    if current(context) != "MULTI":     # Multi-Component's picks stay on the mesh; the way out of that mode sorts them
        remember(context)
    left = left_in_edit(context)
    if not left:
        return context.mode == 'OBJECT' or 'FINISHED' in bpy.ops.object.mode_set(mode='OBJECT')
    vl = context.view_layer
    active = vl.objects.active
    vl.objects.active = left[0]
    try:
        return 'FINISHED' in bpy.ops.object.mode_set(mode='OBJECT')
    finally:
        vl.objects.active = active


def into_edit(context):
    """Edit Mode on the active mesh (and the selected ones), each with its own selection of the type shown."""
    result = (bpy.ops.object.editmode_toggle() if context.mode == 'OBJECT'
              else bpy.ops.object.mode_set(mode='EDIT'))
    if 'FINISHED' not in result:
        return False
    kind = current(context)
    for ob in _edit_meshes(context):
        rec = _kept.get(ob.data.session_uid)
        bm = bmesh.from_edit_mesh(ob.data)
        if rec is not None and rec.get("shown") == "MULTI" != kind:
            _keep(ob, "MULTI")
        if kind == "UV":
            if rec is None or rec.get("shown") != kind:
                _show_all_uvs(ob, True)
                _show(ob, kind)
        elif rec is None:
            # never shown with components: Blender leaves a new primitive with everything picked, Maya with nothing
            if kind in KINDS and bm.verts and all(v.select for v in bm.verts):
                _write(ob, bm, kind, ())
        elif kind == "SHELL" or (kind in KINDS and rec.get("shown") != kind):
            _show(ob, kind)         # another object changed the type meanwhile, or UV Shell (always empty)
        _record(ob, bmesh.from_edit_mesh(ob.data))["shown"] = kind
    return True


def enter_components(op, context):
    """Component mode on the active object in the type shown last (F8, the Component button, Shift+Q)."""
    ob = context.view_layer.objects.active
    if ob is None or refused(op, context, ob):
        return False
    if ob.type == 'MESH':
        return into_edit(context)
    return 'FINISHED' in bpy.ops.object.mode_set(mode='EDIT')


def _uv_on(context, kind, from_mesh):
    """UV Sync Selection off with every face's UVs shown (Blender draws only the picked faces' UVs then)."""
    from . import uv_components as uc
    ts = context.scene.tool_settings
    uc.sync_off(ts)
    uc._UV_MODE.add(context.scene.as_pointer())
    # the 3D View shows UVs as points now: Blender's face select mode would add its face centre dots (X-ray,
    # wireframe), which Maya's UV mode doesn't show. F9 / F10 / F11 set the mesh mode again on the way out.
    if ts.mesh_select_mode[2] and not ts.mesh_select_mode[0]:
        ts.mesh_select_mode = MASKS["VERT"]
    uv_type(ts, kind)
    for ob in _edit_meshes(context):
        _show_all_uvs(ob, from_mesh)


def _show_all_uvs(ob, none_picked):
    bm = bmesh.from_edit_mesh(ob.data)
    for f in bm.faces:
        if not f.hide:
            f.select_set(True)
        if none_picked:
            compat.set_uv_face_selected(f, None, False)
    bmesh.update_edit_mesh(ob.data)


def uv_type(ts, kind):
    """The UV component picked in UV mode: UV, UV Edge, UV Face or a whole island."""
    from .uv_components import UV_SELECT_MODES
    if compat.uv_island_mode(ts) != (kind == "ISLAND"):
        compat.set_uv_island_mode(ts, kind == "ISLAND")
    want = UV_SELECT_MODES.get(kind)
    if want is not None and ts.uv_select_mode != want:      # a write re-flushes the UV selection
        ts.uv_select_mode = want


def _uv_off(context):
    """UV Sync Selection on, UV and UV Shell mode ended."""
    from . import uv_components as uc, uv_shell_select
    uc._UV_MODE.discard(context.scene.as_pointer())
    uv_shell_select.set_flag(context, False)
    uc.sync_on(context.scene.tool_settings)


def leave_uv(context):
    """Out of UV / UV Shell mode for a command that sets the mesh select mode itself: the mesh selection from before
    it is back."""
    from_uv = current(context) in ("UV", "SHELL")
    if from_uv:
        remember(context)
    _uv_off(context)
    kind = _before_uv.pop(context.scene.as_pointer(), None)
    if from_uv and kind in KINDS and context.mode == 'EDIT_MESH':
        for ob in _edit_meshes(context):
            _show(ob, kind, flush=False)


def switch(context, kind, convert=False):
    """Show component type ``kind`` (KINDS, 'MULTI', UV_KINDS or 'SHELL') on the meshes in Edit Mode, entering it
    first when needed. ``convert``: the caller writes the selection itself (a Convert Selection command)."""
    from . import uv_shell_select, wedge_hinge
    if context.mode != 'EDIT_MESH' and not into_edit(context):
        return False
    ts = context.scene.tool_settings
    before = current(context)
    if kind in UV_KINDS and before == "UV":
        uv_type(ts, kind)
        return True
    if not kind == before == "MULTI":
        remember(context)
    key = context.scene.as_pointer()
    if kind in UV_KINDS or kind == "SHELL":
        if before not in ("UV", "SHELL"):
            _before_uv[key] = before
        if kind == "SHELL":
            from .uv_components import _UV_MODE
            _UV_MODE.discard(key)
            uv_shell_select.enter(context)
        else:
            # with UV Sync Selection already off the UVs picked there stay
            from_mesh = ts.use_uv_select_sync
            uv_shell_select.set_flag(context, False)
            _uv_on(context, kind, from_mesh)
            if from_mesh and not convert:
                for ob in _edit_meshes(context):
                    _show(ob, "UV")
        redraw(context)
        return True
    if before not in ("UV", "SHELL"):
        if kind == "FACE" and ts.mesh_select_mode[1] and not ts.mesh_select_mode[2]:
            # Maya keeps picked edges while faces are picked next (Wedge's hinge); Blender drops them
            wedge_hinge.remember(context)
        elif kind == "EDGE" and ts.mesh_select_mode[2]:
            # faces picked as faces stay told apart from faces made by picked edges (the hinge Wedge would use)
            wedge_hinge.remember_faces(context)
    was = _before_uv.pop(key, before) if before in ("UV", "SHELL") else before
    if before in ("UV", "SHELL") or not convert:      # converting a mesh selection leaves UV Sync Selection as it is
        _uv_off(context)
    ts.mesh_select_mode = MASKS[kind]
    from .uv_components import match_sticky
    match_sticky(ts)
    if not convert and kind != before:
        for ob in _edit_meshes(context):
            if kind != "MULTI":
                _show(ob, kind)
                if kind == "FACE" and ob.data.total_face_sel:
                    # #880: face mode came back with its own picks, which are not faces added after the edge: like
                    # a new face pick, they end the edge pick (no edge drawn, no Wedge hinge from it)
                    wedge_hinge.clear(ob)
            else:
                if before != was and was in KINDS:
                    _show(ob, was, flush=False)
                rec = _record(ob, bmesh.from_edit_mesh(ob.data))
                rec["shown"] = kind
                rec.pop(was, None)      # shown now: it is kept again, by type, on the way out
    redraw(context)
    return True


def redraw(context):
    """#749: a switch that changes no selection flag (e.g. to Vertex: the vertices of picked faces are picked already)
    gets no redraw from Blender; the views show the new mode at once, like Maya."""
    for window in context.window_manager.windows:
        for area in window.screen.areas:
            if area.type in {'VIEW_3D', 'IMAGE_EDITOR'}:
                area.tag_redraw()
