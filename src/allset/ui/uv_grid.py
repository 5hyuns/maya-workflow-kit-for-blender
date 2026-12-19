# SPDX-License-Identifier: GPL-3.0-or-later
"""UV Editor grid over the whole view, like Maya (#674).

While the UV Editor's grid is on (``overlay.show_grid_background``: View > Grid and the grid icon), the kit draws the
grid from -10 to 10 in U and V, not only inside 0-1: a faint line every 0.1 (left out where the lines would be closer
than ``FINE_MIN_PX``), a dark line at every whole tile, the U and V axes blue, the first half unit of the U axis red
and of the V axis green, and the values written along the axes. The value step follows the zoom (0.1, 0.5, 1, 5, 10)
so the numbers never run into each other; the numbers stay next to their axis (an axis outside the view shows none).

Drawn first in the UV Editor's pixel overlays, so the distortion fill, the kit's UVs and its manipulator lie over it.
The lines are partly see-through so the image under them still shows.

Blender draws a grid of its own inside 0-1, on the same switch and much clearer, whose dynamic lines (every 1/8 at
first) lie beside the 0.1 lines and the steps X and grid snapping take (#795, #796). While the kit's grid shows, that
grid gets the kit's spacing (``follow``: a fixed 10 x 10, editor data written from a timer, never inside the draw).
Only an untouched dynamic grid is changed, and only the kit's own change is undone: when the grid goes off, on
unregister, and in a saved file.
"""

import blf
import bpy
import gpu
import numpy as np
from gpu_extras.batch import batch_for_shader

from .. import live_refs

EXTENT = 10.0                       # the grid runs from -EXTENT to EXTENT in U and V
FINE = 0.1                          # faint line spacing
DIVISIONS = 2                       # X snaps the UV pivot every FINE / DIVISIONS (see snap_step)
FINE_MIN_PX = 4.0                   # faint lines only while at least this many pixels apart (x UI scale)
HALF = 0.5                          # the red / green part of the axes, from the origin
LABEL_STEPS = (0.1, 0.5, 1.0, 5.0, 10.0)
LABEL_GAP_PX = 6.0                  # free space between two numbers (x UI scale)
LABEL_PX = 10.0                     # number size (x UI scale)

FINE_RGBA = (0.0, 0.0, 0.0, 0.10)
WHOLE_RGBA = (0.0, 0.0, 0.0, 0.55)
AXIS_RGBA = (0.0, 0.0, 0.85, 1.0)
U_RGBA = (0.96, 0.0, 0.0, 1.0)
V_RGBA = (0.0, 0.85, 0.0, 1.0)
LABEL_RGBA = (0.8, 0.8, 0.8, 0.85)            # light: the editor background stays Blender's dark one
LINE_PX = 1.0

_handle = []
LAST = {}                           # region pointer -> {"fine": n, "whole": n, "labels": n} of the last draw (tests)


# --- pure helpers (tests/test_issue674_uv_grid.py) ---------------------------------------------------------------

def values(lo, hi, step, extent=EXTENT):
    """Multiples of ``step`` inside [lo, hi] and [-extent, extent], as rounded floats."""
    lo, hi = max(lo, -extent), min(hi, extent)
    if hi < lo:
        return np.zeros(0)
    i0, i1 = int(np.ceil(lo / step - 1e-9)), int(np.floor(hi / step + 1e-9))
    if i1 < i0:
        return np.zeros(0)
    return np.round(np.arange(i0, i1 + 1) * step, 6)


def snap_step():
    """The UV grid step that X snaps the UV pivot to (the faint lines and the halves between them)."""
    return FINE / DIVISIONS


def fine_values(lo, hi):
    """The 0.1 lines in [lo, hi] that are not on a whole tile."""
    v = values(lo, hi, FINE)
    return v[np.abs(v - np.round(v)) > 1e-6]


def label_step(px_per_unit, widest_px, gap_px=LABEL_GAP_PX):
    """The smallest of LABEL_STEPS whose numbers are at least ``widest_px + gap_px`` apart (the last one if none)."""
    for step in LABEL_STEPS:
        if step * px_per_unit >= widest_px + gap_px:
            return step
    return LABEL_STEPS[-1]


def label_text(value, step):
    """0.1 / 0.5 steps write one decimal, whole steps none: '0.5', '-1', '10'."""
    if step < 1.0:
        return f"{value:.1f}".replace("-0.0", "0.0")
    return f"{int(round(value))}"


def segments(view, px_per_unit, fine_min_px=FINE_MIN_PX):
    """Line segments in UV units for the view ``(u0, v0, u1, v1)``: dict of name -> (n, 2, 2) arrays."""
    u0, v0, u1, v1 = view
    lo_u, hi_u = max(u0, -EXTENT), min(u1, EXTENT)
    lo_v, hi_v = max(v0, -EXTENT), min(v1, EXTENT)
    out = {k: np.zeros((0, 2, 2)) for k in ("fine", "whole", "axis", "u", "v")}
    if hi_u < lo_u or hi_v < lo_v:
        return out

    def vertical(us):
        return np.array([((u, lo_v), (u, hi_v)) for u in us]).reshape(-1, 2, 2)

    def horizontal(vs):
        return np.array([((lo_u, v), (hi_u, v)) for v in vs]).reshape(-1, 2, 2)

    if FINE * min(px_per_unit) >= fine_min_px:
        out["fine"] = np.concatenate((vertical(fine_values(lo_u, hi_u)), horizontal(fine_values(lo_v, hi_v))))
    whole_u = values(lo_u, hi_u, 1.0)
    whole_v = values(lo_v, hi_v, 1.0)
    out["whole"] = np.concatenate((vertical(whole_u[whole_u != 0.0]), horizontal(whole_v[whole_v != 0.0])))
    out["axis"] = np.concatenate((vertical([0.0] if lo_u <= 0.0 <= hi_u else []),
                                  horizontal([0.0] if lo_v <= 0.0 <= hi_v else [])))
    if lo_v <= 0.0 <= hi_v and hi_u >= 0.0 and lo_u <= HALF:
        out["u"] = np.array([((max(lo_u, 0.0), 0.0), (min(hi_u, HALF), 0.0))])
    if lo_u <= 0.0 <= hi_u and hi_v >= 0.0 and lo_v <= HALF:
        out["v"] = np.array([((0.0, max(lo_v, 0.0)), (0.0, min(hi_v, HALF)))])
    return out


# --- Blender's own grid on the same lines -------------------------------------------------------------------------

LINES = (round(1.0 / FINE),) * 2      # Blender's fixed grid with the kit's spacing
_ours = {}                            # SpaceImageEditor pointer -> the fixed subdivisions it had before
_pending = {}                         # SpaceImageEditor pointer -> follow the kit (True) / give back (False)


def shape_action(source, lines, ours, on):
    """What to do with an editor's grid: True = give it the kit's lines, False = give back, None = leave it.
    ``ours``: the kit changed it earlier; a grid the user (or Move Step Snap) set since is left alone."""
    if not ours:
        return True if on and source == 'DYNAMIC' else None
    return False if not on and source == 'FIXED' and tuple(lines) == LINES else None


def _take(key, space):
    ed = space.uv_editor
    _ours[key] = tuple(ed.custom_grid_subdivisions)
    ed.custom_grid_subdivisions = LINES
    ed.grid_shape_source = 'FIXED'


def _give_back(space, lines):
    ed = space.uv_editor
    if ed.grid_shape_source == 'FIXED' and tuple(ed.custom_grid_subdivisions) == LINES:
        ed.custom_grid_subdivisions = lines
        ed.grid_shape_source = 'DYNAMIC'


def _editor(key):
    _w, area, space = live_refs.find_space(key)
    return (area, space) if space is not None and space.type == 'IMAGE_EDITOR' else (None, None)


def _apply_pending():
    todo = dict(_pending)
    _pending.clear()
    for key, on in todo.items():
        area, space = _editor(key)
        if space is None:
            _ours.pop(key, None)
        elif on and key not in _ours and space.uv_editor.grid_shape_source == 'DYNAMIC':
            _take(key, space)
            area.tag_redraw()
        elif not on and key in _ours:
            _give_back(space, _ours.pop(key))
            area.tag_redraw()
    return None


def follow(space, on):
    """Keep Blender's grid in ``space`` on the kit's lines while the kit's grid shows (``on``)."""
    key = space.as_pointer()
    ed = space.uv_editor
    do = shape_action(ed.grid_shape_source, ed.custom_grid_subdivisions, key in _ours, on)
    if do is None or _pending.get(key) == do:
        return
    _pending[key] = do
    if not bpy.app.timers.is_registered(_apply_pending):
        bpy.app.timers.register(_apply_pending, first_interval=0.0)


@bpy.app.handlers.persistent
def save_pre(*_args):
    """A saved file keeps Blender's own grid: opened later without the kit its UV Editors look as before."""
    _saving.clear()
    for key, lines in _ours.items():
        _area, space = _editor(key)
        if space is not None and shape_action(space.uv_editor.grid_shape_source,
                                              space.uv_editor.custom_grid_subdivisions, True, False) is False:
            _give_back(space, lines)
            _saving.append(key)


_saving = []


@bpy.app.handlers.persistent
def save_post(*_args):
    for key in _saving:
        _area, space = _editor(key)
        if space is not None:
            _take(key, space)
    _saving.clear()


@bpy.app.handlers.persistent
def load_pre(*_args):
    _ours.clear()             # the editors of the file that goes away
    _pending.clear()


def restore():
    """Blender's own grid again in every UV Editor the kit changed (unregister)."""
    if bpy.app.timers.is_registered(_apply_pending):
        bpy.app.timers.unregister(_apply_pending)
    _pending.clear()
    _pending.update(dict.fromkeys(_ours, False))
    _apply_pending()


# --- drawing -----------------------------------------------------------------------------------------------------

def enabled(space):
    from . import shelf
    return (space is not None and space.type == 'IMAGE_EDITOR' and space.mode == 'UV'
            and not shelf.is_kit_row(space) and space.overlay.show_overlays
            and space.overlay.show_grid_background)


def snap_px(pts, width):
    """Line points (region px) on whole pixels for a ``width`` px line: an odd width on pixel centres, an even one on
    pixel edges, so a 1 px grid line covers one pixel row, not half of two (pure rule)."""
    w = max(1, round(width))
    return np.floor(pts) + 0.5 if w % 2 else np.round(pts)


def _lines(region, seg, p0, scale, rgba, width):
    if not len(seg):
        return
    shader = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
    shader.uniform_float("viewportSize", (region.width, region.height))
    shader.uniform_float("lineWidth", width)
    shader.uniform_float("color", rgba)
    pts = snap_px(seg.reshape(-1, 2) * scale + p0, width).astype(np.float32)
    batch_for_shader(shader, 'LINES', {"pos": pts.tolist()}).draw(shader)


def _labels(view, p0, scale, ui):
    """The numbers along the axes; returns how many were written."""
    u0, v0, u1, v1 = view
    font = 0
    blf.size(font, LABEL_PX * ui)
    blf.color(font, *LABEL_RGBA)
    widest = max(blf.dimensions(font, t)[0] for t in ("-10", "-0.5", "10"))
    height = blf.dimensions(font, "0")[1]
    pad = 3.0 * ui
    n = 0
    if v0 <= 0.0 <= v1:                                   # U values, under the U axis
        step = label_step(scale[0], widest)
        for u in values(u0, u1, step):
            t = label_text(u, step)
            x = p0[0] + u * scale[0] - blf.dimensions(font, t)[0] * 0.5
            blf.position(font, x, p0[1] - height - pad, 0)
            blf.draw(font, t)
            n += 1
    if u0 <= 0.0 <= u1:                                   # V values, right of the V axis
        step = label_step(scale[1], height * 2.0)
        for v in values(v0, v1, step):
            if v == 0.0 and v0 <= 0.0 <= v1:
                continue                                  # the origin is written once, on the U axis
            t = label_text(v, step)
            blf.position(font, p0[0] + pad, p0[1] + v * scale[1] - height * 0.5, 0)
            blf.draw(font, t)
            n += 1
    return n


def _draw():
    context = bpy.context
    region = context.region
    if region is None:
        return
    LAST.pop(region.as_pointer(), None)
    try:
        space = context.space_data
        on = enabled(space)
        if space is not None and space.type == 'IMAGE_EDITOR' and space.mode == 'UV':
            follow(space, on)
        if not on:
            return
        v2d = region.view2d
        # region_to_view gives floats (view_to_region whole pixels, whose rounding moves far lines off their UV)
        view = (*v2d.region_to_view(0, 0), *v2d.region_to_view(region.width, region.height))
        span = np.array((view[2] - view[0], view[3] - view[1]), dtype=np.float64)
        if span[0] <= 0.0 or span[1] <= 0.0:
            return
        scale = np.array((region.width, region.height), dtype=np.float64) / span
        p0 = -np.array(view[:2], dtype=np.float64) * scale
        ui = context.preferences.system.ui_scale or 1.0
        seg = segments(view, scale, FINE_MIN_PX * ui)
        gpu.state.blend_set('ALPHA')
        width = LINE_PX * ui
        _lines(region, seg["fine"], p0, scale, FINE_RGBA, width)
        _lines(region, seg["whole"], p0, scale, WHOLE_RGBA, width)
        _lines(region, seg["axis"], p0, scale, AXIS_RGBA, width)
        _lines(region, seg["u"], p0, scale, U_RGBA, width * 2.0)
        _lines(region, seg["v"], p0, scale, V_RGBA, width * 2.0)
        n = _labels(view, p0, scale, ui)
        gpu.state.blend_set('NONE')
        LAST[region.as_pointer()] = {"fine": len(seg["fine"]), "whole": len(seg["whole"]), "labels": n}
    except (ReferenceError, AttributeError, ValueError, RuntimeError):
        pass


_HANDLERS = (("save_pre", save_pre), ("save_post", save_post), ("load_pre", load_pre))


def register():
    _handle.append(bpy.types.SpaceImageEditor.draw_handler_add(_draw, (), 'WINDOW', 'POST_PIXEL'))
    for name, fn in _HANDLERS:
        getattr(bpy.app.handlers, name).append(fn)


def unregister():
    while _handle:
        bpy.types.SpaceImageEditor.draw_handler_remove(_handle.pop(), 'WINDOW')
    for name, fn in _HANDLERS:
        if fn in getattr(bpy.app.handlers, name):
            getattr(bpy.app.handlers, name).remove(fn)
    restore()
    LAST.clear()
