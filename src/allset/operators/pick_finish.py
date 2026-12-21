# SPDX-License-Identifier: GPL-3.0-or-later
"""The end of a component pick in the 3D View: UV Shell, Selection Constraint > Angle and Symmetry change what a pick
takes, and they do it here, the same for every click, marquee and lasso.

``finish`` gets the selection before the pick, the components under the click or inside the marquee and Maya's
modifier (``mode``: SET plain, XOR Shift, SUB Ctrl, ADD Ctrl+Shift), and writes the selection:

1. Symmetry adds the mirror partners of the picked components (``symmetry_select.partners``).
2. The modifier decides which components turn on and which turn off (``result``).
3. UV Shell grows them to their UV shells, else the Angle constraint to the connected components within the angle.

Who calls it: ``click`` (``allset.select_priority``), ``select_priority.xray_face_pick``, ``edge_marquee.apply_rect``,
``symmetry_select.region_pick`` (every other marquee and lasso) and ``symmetry_select.after_pick`` (double-click: the
partners only). ``uv_shell_select`` uses ``result`` for its own click and the UV Editor. With all three off (``needed``)
nothing here runs and the pick stays Blender's or the marquee's own. The Tweak tool's press takes the mirror partners
only.
"""

import bmesh
import bpy

from .. import compat
from . import symmetry_select


def grows(context):
    """UV Shell or the Angle constraint makes a pick larger."""
    from . import sel_constraint, uv_shell_select
    return uv_shell_select.active(context) or sel_constraint.active(context)


def needed(context, constrain=True):
    """A mesh pick in this 3D View has to be finished here. ``constrain`` False: only Symmetry counts."""
    space = context.space_data
    if context.mode != 'EDIT_MESH' or space is None or space.type != 'VIEW_3D':
        return False
    return symmetry_select.applies(context) or (constrain and grows(context))


def result(before, hits, mode, grow=None, whole=False, box=False):
    """The selected set after a pick of ``hits`` on ``before``; ``grow`` turns a set of picked components into the set
    they take. ``whole`` (UV shells): adding or removing takes the whole shell whatever part of it was selected, and a
    Shift marquee (``box``) adds. Otherwise only the components the pick turns on or off grow."""
    if grow is None:
        return symmetry_select.combine(before, hits, mode)
    if mode == 'SET':
        return set(grow(hits))
    if whole and (mode != 'XOR' or box):
        on, off = (set(), hits) if mode == 'SUB' else (hits, set())
    else:
        on = hits - before if mode != 'SUB' else set()
        off = hits & before if mode != 'ADD' else set()
    out = set(before)
    if on:
        out |= grow(on)
    if off:
        out -= grow(off)
    return out


def _grower(context, ob, bm, kind):
    """(grow, whole) for ``result`` on this mesh; (None, False) when neither UV Shell nor the constraint is on."""
    from . import sel_constraint, uv_shell_select
    if uv_shell_select.active(context):
        return uv_shell_select.shell_grow(uv_shell_select.labels(context, ob)), True
    if sel_constraint.active(context):
        degrees = sel_constraint.tolerance(context)
        return (lambda picked: sel_constraint.grow(bm, kind, picked, degrees)), False
    return None, False


def finish(context, kind, before, picked, mode, active=None, box=False, constrain=True, mirrored=False):
    """Write the selection of a pick. ``before``: ``symmetry_select.snapshot``; ``picked``: {object name: indices};
    ``active``: {object name: element} the pick made active; ``mirrored``: ``picked`` holds the mirror partners
    already. Returns True when some selection changed. No undo step of its own."""
    partners = {}
    if not mirrored and symmetry_select.applies(context):
        partners = symmetry_select.partners(context, kind, picked)
    changed = False
    for ob in symmetry_select._meshes(context):
        sel, hist = before.get(ob.name, (set(), []))
        hits = set(picked.get(ob.name, ())) | partners.get(ob.name, set())
        bm = bmesh.from_edit_mesh(ob.data)
        seq = symmetry_select._seq(bm, kind)
        seq.index_update()
        grow, whole = _grower(context, ob, bm, kind) if constrain else (None, False)
        final = result(sel, hits, mode, grow, whole, box)
        symmetry_select._write_set(bm, seq, final)
        final_now = {i for i, el in enumerate(seq) if el.select}
        lead = (active or {}).get(ob.name)
        keep = [] if mode == 'SET' else [h for h in hist if h.is_valid and h.select]
        bm.select_history.clear()
        for h in keep:
            if h is not lead:
                bm.select_history.add(h)
        if lead is not None and lead.is_valid and lead.select:
            bm.select_history.add(lead)
        if kind == 'FACE':
            compat.uv_sync_from_mesh(bm)
        bmesh.update_edit_mesh(ob.data, loop_triangles=False, destructive=False)
        changed = changed or final_now != sel
    return changed


def click(context, event, constrain=True):
    """A click whose pick is finished here: Blender finds the component under the mouse. Returns True when the
    selection changed."""
    kind = symmetry_select.domain(context.tool_settings.mesh_select_mode)
    before = symmetry_select.snapshot(context, kind)
    try:
        bpy.ops.view3d.select(deselect_all=True, location=(event.mouse_region_x, event.mouse_region_y))
    except RuntimeError:
        return False
    picked = symmetry_select.selected(context, kind)
    mode = symmetry_select.pick_mode(event.shift, event.ctrl)
    active = {} if mode == 'SUB' else symmetry_select.active_elements(context)
    return finish(context, kind, before, picked, mode, active, constrain=constrain)
