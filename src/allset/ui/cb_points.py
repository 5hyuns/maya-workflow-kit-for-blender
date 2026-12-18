# SPDX-License-Identifier: GPL-3.0-or-later
"""Channel Box in component mode: the selected points' rows.

Maya: with
points selected the Channel Box shows the shape's name, a ``CVs (click to show)`` line and INPUTS; a click on that
line shows a table — one row per selected point (its index, X, Y, Z) — and the line reads ``CVs (click to hide)``.
The table stays open for the next selection. Edges / faces selected: no CVs line.

Maya's values are the point tweaks (``pnts``, 0 on an untweaked cube); Blender keeps no tweak layer, so the rows
show the vertex positions in object space, in display units, and typing moves the vertex (relative entry ``+=1``
works like Maya's).

A lattice in edit mode shows its selected points the same way, by their point number, with their positions in the
lattice's own space (a unit cube, -0.5 .. 0.5: plain numbers, not lengths).

Like Maya, the table's cells are picked like the Channel Box values (#789): a click, a drag over a block of cells,
Ctrl adds / toggles, Shift picks the block from the last clicked cell; a typed value goes into every picked cell
(``+=`` per cell), so a column of points is flattened by picking it and typing 0. ``allset.cb_channel_drag`` takes
the mouse; a cell's key is ``PT:<point>:<axis>``.
"""

import re

import bmesh
import bpy
from bpy.props import BoolProperty, StringProperty

from . import cb_entry

MAX_POINTS = 64      # rows with text fields; more selected points get a "+N" line
AXES = "xyz"

_state = {"points": []}     # the drawn point indices, in vertex order (getters read them; module state, not ID data)

# --- picked cells (#789) ---------------------------------------------------------------------------------------------

POINT_PREFIX = "PT:"
_PATH = re.compile(r"^allset_cb_points\.p(\d+)_([xyz])(?:_on)?$")
_cells = {"picked": [], "anchor": None}      # (point, axis) picked; the last clicked cell


def point_key(point, axis):
    return f"{POINT_PREFIX}{point}:{axis}"


def is_point_key(key):
    return bool(key) and key.startswith(POINT_PREFIX)


def parse_key(key):
    """(point, axis) of a cell key, or None."""
    if not is_point_key(key):
        return None
    point, _sep, axis = key[len(POINT_PREFIX):].partition(":")
    return (int(point), axis) if point.isdigit() and axis in AXES else None


def hovered_key(path):
    """The cell key of a table field from its data path (``context.property``), or None."""
    m = _PATH.match(path or "")
    if m is None:
        return None
    slot = int(m.group(1))
    pts = _state["points"]
    return point_key(pts[slot], m.group(2)) if slot < len(pts) else None


def picked_cells():
    """The picked cells of the drawn points."""
    shown = set(_state["points"])
    return [c for c in _cells["picked"] if c[0] in shown]


def set_picked(cells):
    _cells["picked"] = list(dict.fromkeys(cells))


def anchor():
    return _cells["anchor"]


def set_anchor(cell):
    _cells["anchor"] = cell


def block(first, last):
    """The cells from ``first`` to ``last`` (either corner): the drawn rows between them × the axes between them."""
    pts = _state["points"]
    if first is None or last is None or first[0] not in pts or last[0] not in pts:
        return [c for c in (first, last) if c is not None]
    r0, r1 = sorted((pts.index(first[0]), pts.index(last[0])))
    a0, a1 = sorted((AXES.index(first[1]), AXES.index(last[1])))
    return [(pts[r], AXES[a]) for r in range(r0, r1 + 1) for a in range(a0, a1 + 1)]


def field_of(key):
    """(owner, property) of a cell's text field, or (None, None)."""
    cell = parse_key(key)
    if cell is None or cell[0] not in _state["points"]:
        return None, None
    return bpy.context.scene.allset_cb_points, f"p{_state['points'].index(cell[0])}_{cell[1]}"


def apply_entry(key, text, context=None):
    """Typed text on cell ``key``: into every picked cell when ``key`` is one of them (Maya), else into ``key``;
    relative entry (``+=1``) per cell. Returns how many values changed."""
    context = context or bpy.context
    cell = parse_key(key)
    if cell is None:
        return 0
    picked = picked_cells()
    cells = picked if cell in picked else [cell]
    pts = _state["points"]
    changed = 0
    ob = None
    for point, axis in cells:
        if point not in pts:
            continue
        ob, co, kind = _value(pts.index(point), axis)
        if co is None:
            continue
        i = AXES.index(axis)
        try:
            co[i] = cb_entry.parse_entry(text, co[i], kind, context.scene)
        except (ValueError, TypeError, SyntaxError, NameError):
            continue
        changed += 1
    if changed and ob is not None:
        _update(ob)
    return changed


def _update(ob):
    if ob.type == 'LATTICE':
        ob.data.update_tag()
        ob.update_tag()
    else:
        bmesh.update_edit_mesh(ob.data, loop_triangles=True, destructive=False)


def edit_mesh(ob):
    if ob is None or ob.type != 'MESH' or ob.mode != 'EDIT':
        return None
    try:
        return bmesh.from_edit_mesh(ob.data)
    except (ValueError, RuntimeError, ReferenceError):
        return None


def edit_lattice(ob):
    if ob is None or ob.type != 'LATTICE' or ob.mode != 'EDIT':
        return None
    return ob.data


def selected_points(ob):
    """Indices of the selected vertices of ``ob``'s edit mesh / selected points of its edit lattice ([] when
    neither is in edit mode)."""
    lt = edit_lattice(ob)
    if lt is not None:
        return [i for i, p in enumerate(lt.points) if p.select]
    bm = edit_mesh(ob)
    if bm is None:
        return []
    return [v.index for v in bm.verts if v.select]


def points_shown(ob):
    """Maya's CVs line: points (vertex mode) are selected — not edges / faces."""
    if edit_lattice(ob) is not None:
        return any(p.select for p in ob.data.points)
    if ob is None or ob.type != 'MESH':
        return False
    vert, _edge, _face = bpy.context.tool_settings.mesh_select_mode
    return vert and _count(ob) > 0


def _count(ob):
    # Mesh.total_vert_sel reads the edit BMesh's count in edit mode: no Python loop over the vertices per redraw
    return ob.data.total_vert_sel if ob.mode == 'EDIT' else 0


def has_selection(ob):
    """Something selected in component mode (Maya: nothing selected = the empty Channel Box)."""
    if ob is None:
        return False
    if ob.type == 'MESH':
        return _count(ob) > 0
    data = ob.data
    if ob.type in {'CURVE', 'SURFACE'}:
        return any(p.select for s in data.splines for p in s.points) or any(
            p.select_control_point for s in data.splines for p in s.bezier_points)
    if ob.type == 'LATTICE':
        return any(p.select for p in data.points)
    return True


def _value(slot, axis):
    """(object, point coordinates (a vector), value kind) of the table row ``slot``, or (None, None, None)."""
    from . import channel_box
    ob = channel_box.lead()
    pts = _state["points"]
    if slot >= len(pts):
        return None, None, None
    lt = edit_lattice(ob)
    if lt is not None:
        if pts[slot] >= len(lt.points):
            return None, None, None
        return ob, lt.points[pts[slot]].co_deform, "NONE"
    bm = edit_mesh(ob)
    if bm is None:
        return None, None, None
    bm.verts.ensure_lookup_table()
    if pts[slot] >= len(bm.verts):
        return None, None, None
    return ob, bm.verts[pts[slot]].co, "LENGTH"


def _get(slot, axis):
    def get(_self):
        _ob, co, kind = _value(slot, axis)
        if co is None:
            return ""
        return cb_entry.format_value(co[AXES.index(axis)], kind, bpy.context.scene)
    return get


def _set(slot, axis):
    def set_(_self, text):
        ob, co, kind = _value(slot, axis)
        if co is None:
            return
        i = AXES.index(axis)
        try:
            value = cb_entry.parse_entry(text, co[i], kind, bpy.context.scene)
        except (ValueError, TypeError, SyntaxError, NameError):
            return
        co[i] = value
        _update(ob)
    return set_


def _annotations():
    ann = {}
    for slot in range(MAX_POINTS):
        for axis in AXES:
            ann[f"p{slot}_{axis}"] = StringProperty(name=axis.upper(), get=_get(slot, axis), set=_set(slot, axis),
                                                    options={'SKIP_SAVE'})
            # a picked cell draws this pressed toggle (Maya's blue value cell; a text field can't be coloured)
            ann[f"p{slot}_{axis}_on"] = BoolProperty(name=axis.upper(), get=lambda _self: True,
                                                     set=lambda _self, _value: None, options={'SKIP_SAVE'},
                                                     description="Picked: a typed value goes into every picked cell")
    return ann


class ALLSET_PG_cb_points(bpy.types.PropertyGroup):
    __annotations__ = _annotations()


class ALLSET_OT_cb_points_toggle(bpy.types.Operator):
    """Show or hide the selected points' values (Maya: click the CVs line)"""
    bl_idname = "allset.cb_points_toggle"
    bl_label = "CVs"
    bl_options = {'INTERNAL'}       # UI state, no undo step (Maya)

    def execute(self, context):
        wm = context.window_manager
        wm.allset_cb_points = not wm.allset_cb_points
        for window in wm.windows:
            for area in window.screen.areas:
                if area.type == 'PROPERTIES':
                    area.tag_redraw()
        return {'FINISHED'}


def draw(lines, context, ob):
    """The CVs line and, when open, the table (header + one line per selected point)."""
    if not points_shown(ob):
        return
    wm = context.window_manager
    opened = wm.allset_cb_points
    r = lines.row()
    if r is not None:
        name = r.row(align=True)
        name.alignment = 'LEFT'
        name.operator(ALLSET_OT_cb_points_toggle.bl_idname,
                      text="CVs (click to hide)" if opened else "CVs (click to show)", emboss=False)
    if not opened:
        return
    pts = selected_points(ob)
    _state["points"] = pts[:MAX_POINTS]
    r = lines.row()
    if r is not None:
        split = r.split(factor=0.16, align=True)
        split.label(text="")
        cols = split.row(align=True)
        for axis in AXES:
            cols.label(text=axis.upper())
        r.label(text="", icon='BLANK1')
    props = context.scene.allset_cb_points
    from . import channel_box
    from ..operators import point_keys
    base = "points[{}].co_deform" if edit_lattice(ob) is not None else "vertices[{}].co"
    from . import cb_selection
    picked = set(picked_cells())
    states = point_keys.point_states(ob, [(base.format(i), a) for i in _state["points"] for a in range(3)],
                                     context.scene.frame_current)
    for slot, index in enumerate(_state["points"]):
        r = lines.row()
        if r is None:
            continue
        split = r.split(factor=0.16, align=True)
        split.label(text=str(index))
        cols = split.row(align=True)
        row_states = [states.get((base.format(index), a)) for a in range(3)]
        for a, axis in enumerate(AXES):
            # keyed / animated points draw in the key colour, like channel rows
            cell = cols.row(align=True)
            cell.alert = channel_box.state_alert(row_states[a])
            cb_selection.value_cell(cell, props, f"p{slot}_{axis}", (index, axis) in picked,
                                    column=False)
        shown = next((s for s in ('KEYED', 'ANIMATED', 'MUTED') if s in row_states), None)
        r.label(text="", icon=channel_box._STATE_ICON.get(shown, 'BLANK1'))
    if len(pts) > MAX_POINTS:
        r = lines.row()
        if r is not None:
            r.active = False
            r.label(text=f"+{len(pts) - MAX_POINTS}")


classes = (ALLSET_PG_cb_points, ALLSET_OT_cb_points_toggle)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    # Scene, not WindowManager: UI edits of WM properties push no undo step
    bpy.types.Scene.allset_cb_points = bpy.props.PointerProperty(type=ALLSET_PG_cb_points)
    bpy.types.WindowManager.allset_cb_points = BoolProperty(name="CVs Shown", options={'SKIP_SAVE'})


def unregister():
    _state["points"] = []
    _cells.update(picked=[], anchor=None)
    del bpy.types.WindowManager.allset_cb_points
    del bpy.types.Scene.allset_cb_points
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
